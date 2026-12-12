import argparse
import hmac
import html
import ipaddress
import json
import logging
import os
import secrets
import sqlite3
import subprocess
import sys
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlsplit

from fovea.catalog import CatalogDiscovery, CatalogError
from fovea.catalog.models import CatalogConnection
from fovea.catalog.captions import validate_caption_schema
from fovea.catalog.locations import CatalogAlbum, CollectionLocation, catalog_locations
from fovea.catalog.reader import catalog_connection
from fovea.analysis import AnalysisController
from fovea.models import AnalysisCapability, ModelProviderError
from fovea.models.settings import ProviderSettings

LOGGER = logging.getLogger("fovea.connection")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_FORM_BYTES = 16_384
ANALYSIS_URL = "/settings#analysis-run"
MACOS_CATALOG_PICKER_AVAILABLE = sys.platform == "darwin"
CATALOG_PICKER_LOCK = Lock()
MACOS_CATALOG_PICKER_SCRIPT = """
try
    set catalogFile to choose file with prompt "Choose the digiKam database file (digikam4.db)"
    return POSIX path of catalogFile
on error number -128
    return ""
end try
"""


def validate_loopback_host(host: str) -> str:
    if host == "localhost":
        return host
    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError(
            "Fovea settings may only bind to localhost or a loopback address."
        ) from error
    if not address.is_loopback:
        raise ValueError("Fovea settings may only bind to a loopback address.")
    return host


def choose_catalog_file() -> Optional[Path]:
    choice = subprocess.run(
        ["/usr/bin/osascript", "-e", MACOS_CATALOG_PICKER_SCRIPT],
        capture_output=True,
        check=True,
        timeout=120,
    )
    path = os.fsdecode(choice.stdout.removesuffix(b"\n"))
    return Path(path) if path else None


def choose_collection_folder() -> Optional[Path]:
    script = """
try
    set collectionFolder to choose folder with prompt "Choose the digiKam collection root folder"
    return POSIX path of collectionFolder
on error number -128
    return ""
end try
"""
    choice = subprocess.run(
        ["/usr/bin/osascript", "-e", script], capture_output=True, check=True, timeout=120,
    )
    path = os.fsdecode(choice.stdout.removesuffix(b"\n"))
    return Path(path) if path else None


def check_catalog_connection(database_path: Path) -> Dict[str, Any]:
    started = time.monotonic()
    try:
        details = CatalogDiscovery.from_connection_path(Path(database_path))
    except CatalogError as error:
        result = {
            "ok": False,
            "error": error.to_public_dict(),
        }
    else:
        result = {
            "ok": True,
            "connection": details.to_public_dict(),
        }

    duration_ms = round((time.monotonic() - started) * 1000, 2)
    event = {
        "event": "catalog_connection_check",
        "status": "readable" if result["ok"] else "error",
        "duration_ms": duration_ms,
    }
    if result["ok"]:
        connection: Dict[str, Any] = result["connection"]
        event.update(
            {
                "category": None,
                "schema": connection["schema"],
                "database_version": connection["database_version"],
                "album_root_count": connection["album_root_count"],
                "album_count": connection["album_count"],
                "photo_count": connection["photo_count"],
            }
        )
    else:
        event.update(
            {
                "category": result["error"]["category"],
                "schema": None,
                "album_root_count": 0,
                "album_count": 0,
                "photo_count": 0,
            }
        )
    LOGGER.info(json.dumps(event, sort_keys=True))
    return result


class FoveaHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, state_directory=None):
        self.settings_lock = Lock()
        self.csrf_token = secrets.token_urlsafe(32)
        self.database_path: Optional[Path] = None
        self.connection_result: Optional[Dict[str, Any]] = None
        self.catalog_token = ""
        self.collections: tuple[CollectionLocation, ...] = ()
        self.albums: tuple[CatalogAlbum, ...] = ()
        self.analysis = AnalysisController(state_directory)
        self.providers = ProviderSettings(
            self.analysis.directory / "provider-settings.json",
            legacy_path=(
                Path.home() / ".local" / "share" / "fovea" / "provider-settings.json"
                if state_directory is None else None
            ),
        )
        super().__init__(address, handler)

    def server_close(self) -> None:
        self.analysis.close()
        super().server_close()


class SettingsHandler(BaseHTTPRequestHandler):
    server: FoveaHTTPServer
    protocol_version = "HTTP/1.1"
    server_version = "Fovea"
    sys_version = ""

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/":
            self._redirect("/settings")
            return
        if path != "/settings":
            self.send_error(404)
            return
        self._send_settings()

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/settings":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400, "Invalid form length")
            return
        if length <= 0 or length > MAX_FORM_BYTES:
            self.send_error(400, "Invalid form size")
            return
        body = self.rfile.read(length)
        try:
            form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
        except UnicodeDecodeError:
            self.send_error(400, "Invalid form encoding")
            return
        action = form.get("action", [""])[0]
        if not action and "choose_collection" in form:
            action = "choose_collection"
        if action in {"enable_provider", "disable_provider", "run_analysis", "choose_collection"}:
            if not self._trusted_origin() or not hmac.compare_digest(
                form.get("csrf_token", [""])[0], self.server.csrf_token
            ):
                self.send_error(403)
                return
            if action == "choose_collection":
                self._choose_collection(form)
            else:
                self._analysis_action(action, form)
            return
        if action not in {"", "choose_catalog"}:
            self.send_error(400, "Unknown settings action")
            return
        if self.server.analysis.active:
            self._send_settings(
                analysis_error="Wait for analysis to finish before changing the catalog."
            )
            return
        if form.get("action") == ["choose_catalog"]:
            self._test_chosen_catalog()
            return
        database_path = form.get("database_path", [""])[0].strip()
        self._check_and_select(Path(database_path) if database_path else Path())

    def _trusted_origin(self) -> bool:
        address, port = self.server.server_address
        address = f"[{address}]" if ":" in address else address
        suffix = f":{port}" if port != 80 else ""
        host = self.headers.get("Host")
        return (
            host in {f"{address}{suffix}", f"localhost{suffix}"}
            and self.headers.get("Origin") == f"http://{host}"
        )

    def _check_and_select(self, path: Path) -> None:
        with self.server.settings_lock:
            if self.server.analysis.active:
                error = "Wait for analysis to finish before changing the catalog."
            else:
                result = check_catalog_connection(path)
                self.server.analysis.reset_status()
                self.server.connection_result = result
                self.server.database_path = path.resolve() if result["ok"] else None
                self.server.catalog_token = secrets.token_urlsafe(16)
                self.server.collections = ()
                self.server.albums = ()
                error = None
                if result["ok"]:
                    try:
                        self.server.collections, self.server.albums = catalog_locations(path)
                    except CatalogError as failure:
                        error = failure.message
                    except (sqlite3.Error, OSError):
                        error = "Albums could not be read. Test the catalog connection again."
        self._send_settings(analysis_error=error)

    def _analysis_action(self, action, form) -> None:
        error = None
        with self.server.settings_lock:
            path = self.server.database_path
            if self.server.analysis.active:
                error = "Analysis is already running. Wait for it to finish."
            elif path is None:
                error = "Select and test a readable catalog first."
            elif action in {"enable_provider", "disable_provider"}:
                try:
                    capability = AnalysisCapability(form.get("capability", [""])[0])
                    if action == "enable_provider":
                        with catalog_connection(path) as connection:
                            validate_caption_schema(connection)
                    self.server.providers.set_enabled(capability, action == "enable_provider")
                except (CatalogError, ValueError) as failure:
                    error = str(failure)
                except (sqlite3.Error, OSError):
                    error = "Provider settings could not be saved. Check catalog and file access."
            elif not self.server.providers.enabled_configuration().assignments:
                error = "Enable a provider first."
            elif form.get("catalog_token") != [self.server.catalog_token]:
                error = "The selected catalog changed. Choose albums from the current catalog."
                form = {}
            else:
                error = self._start_analysis(path, form)
        if action == "run_analysis" and error is None:
            self._redirect(ANALYSIS_URL)
            return
        self._send_settings(
            analysis_error=error, run_form=form if action == "run_analysis" else None,
        )

    def _start_analysis(self, path: Path, form: dict[str, list[str]]) -> Optional[str]:
        selected = set(form.get("album_id", []))
        if not selected:
            return "Select at least one album to analyze."
        albums = [album for album in self.server.albums if str(album.album_id) in selected]
        if len(albums) != len(selected):
            return "An album selection is not in this catalog. Select albums from the current list."
        if form.get("catalog_closed") != ["yes"]:
            return "Close digiKam and confirm it is closed before running analysis."
        if form.get("overwrite_existing", []) not in ([], ["yes"]):
            return "The overwrite option is invalid. Select it using the checkbox."

        collections = {location.root_id: location for location in self.server.collections}
        roots = {}
        for root_id in sorted({album.root_id for album in albums}):
            location = collections[root_id]
            value = form.get(f"root_{root_id}", [""])[0].strip()
            root = Path(value) if value else location.path
            try:
                if root is not None and root.is_absolute() and root.is_dir():
                    roots[root_id] = root.resolve()
                    continue
            except (OSError, RuntimeError, ValueError):
                pass  # Unavailable locations all require the same correction.
            return (
                f"Choose an accessible collection folder for Collection {root_id}: "
                f"{location.label}."
            )

        try:
            with catalog_connection(path) as connection:
                validate_caption_schema(connection)
            started = self.server.analysis.start(
                path, roots, self.server.providers.enabled_configuration(),
                album_ids=tuple(album.album_id for album in albums),
                overwrite_existing=form.get("overwrite_existing") == ["yes"],
            )
        except (CatalogError, ModelProviderError) as error:
            return error.message
        except ValueError as error:
            return str(error)
        except sqlite3.Error:
            return "The catalog could not be read. Close digiKam and check its schema."
        except OSError:
            return "Fovea could not create analysis files. Check disk space and access."
        return None if started else "Analysis is already running."

    def _choose_collection(self, form) -> None:
        if not MACOS_CATALOG_PICKER_AVAILABLE:
            self.send_error(404)
            return
        try:
            root_id = int(form.get("choose_collection", [""])[0])
        except ValueError:
            self.send_error(400)
            return
        with self.server.settings_lock:
            valid = any(location.root_id == root_id for location in self.server.collections)
            catalog_token = self.server.catalog_token
            valid = valid and form.get("catalog_token") == [catalog_token]
        if not valid or self.server.analysis.active:
            self._send_settings(
                analysis_error="Choose a folder from the current catalog when analysis is stopped.",
            )
            return
        if not CATALOG_PICKER_LOCK.acquire(blocking=False):
            self._send_settings(
                analysis_error="Another file picker is already open.", run_form=form,
            )
            return
        error = None
        try:
            folder = choose_collection_folder()
            with self.server.settings_lock:
                if self.server.analysis.active or catalog_token != self.server.catalog_token:
                    error = "The catalog changed while choosing a folder. Choose again."
                    form = {}
                elif folder is not None:
                    self.server.collections = tuple(
                        replace(location, path=folder) if location.root_id == root_id else location
                        for location in self.server.collections
                    )
        except (OSError, subprocess.SubprocessError):
            error = "The collection picker could not complete. Try again or enter its path."
        finally:
            CATALOG_PICKER_LOCK.release()
        self._send_settings(analysis_error=error, run_form=form)

    def _send_settings(
        self, *, picker_error=None, analysis_error=None, run_form=None,
    ) -> None:
        with self.server.settings_lock:
            active = self.server.analysis.active
            markup = _analysis_markup(
                self.server.providers, self.server.database_path is not None,
                self.server.collections, self.server.albums,
                self.server.csrf_token, self.server.catalog_token,
                self.server.analysis.snapshot(), active, analysis_error, run_form,
            )
            result = self.server.connection_result
        self._send_html(_settings_page(
            result, picker_error=picker_error, analysis_markup=markup,
        ), refresh=active)

    def _test_chosen_catalog(self) -> None:
        if not MACOS_CATALOG_PICKER_AVAILABLE:
            self.send_error(404)
            return

        # A local page must be the one requesting the native dialog.
        if not self._trusted_origin():
            self.send_error(403)
            return

        if not CATALOG_PICKER_LOCK.acquire(blocking=False):
            self._send_settings(picker_error="Another catalog picker is already open.")
            return
        try:
            path = choose_catalog_file()
        except (OSError, subprocess.SubprocessError):
            self._send_settings(
                picker_error="The macOS file picker could not complete. "
                "Try again or enter a path manually."
            )
            return
        finally:
            CATALOG_PICKER_LOCK.release()

        if path is not None:
            self._check_and_select(path)
        else:
            self._send_settings()

    def log_message(self, format_: str, *args: Any) -> None:
        return

    def _redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_html(self, body: str, *, refresh: bool = False) -> None:
        payload = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        self.send_header("Cache-Control", "no-store")
        if refresh:
            self.send_header("Refresh", f"3; url={ANALYSIS_URL}")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def create_server(
    host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, *, state_directory=None,
) -> FoveaHTTPServer:
    bind_host = validate_loopback_host(host)
    return FoveaHTTPServer((bind_host, port), SettingsHandler, state_directory)


def _settings_page(
    result: Optional[Dict[str, Any]] = None, *, picker_error: Optional[str] = None,
    analysis_markup: str = "",
) -> str:
    status = _status_markup(result) if picker_error is None else f"""
    <section class="status error" role="alert">
      <h2>File picker unavailable</h2>
      <p>{html.escape(picker_error)}</p>
    </section>"""
    return f"""<!doctype html>
<!--
THESIS: A single local diagnostic task, with no dashboard chrome competing with the result.
OWN-WORLD: paper-white field, charcoal type, cobalt actions, and a narrow amber attention rail.
STORY: The operator chooses a digiKam database, tests it read-only, and understands the
result immediately.
FIRST VIEWPORT: A focused settings sheet with the primary test action and status below.
-->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fovea · Catalog settings</title>
  <style>
    :root {{
      color-scheme: light;
      --paper: #f7f5ef;
      --surface: #fffefb;
      --ink: #17201d;
      --muted: #59625e;
      --line: #cbd0ca;
      --accent: #175cd3;
      --accent-dark: #0f47a6;
      --amber: #d48a00;
      --success: #087443;
      --danger: #ad2e24;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      background: var(--paper);
      color: var(--ink);
      font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    main {{
      width: min(100% - 2rem, 46rem);
      margin: clamp(2rem, 10vh, 7rem) auto;
      background: var(--surface);
      border: 1px solid var(--line);
      border-top: 5px solid var(--amber);
      padding: clamp(1.5rem, 5vw, 3rem);
      box-shadow: 0 1.25rem 3rem rgba(23, 32, 29, 0.12);
    }}
    h1 {{
      margin: 0;
      font-size: clamp(2rem, 6vw, 3.4rem);
      line-height: 1.02;
      letter-spacing: -0.035em;
      max-width: 12ch;
    }}
    .intro {{
      margin: 1rem 0 2.25rem;
      max-width: 62ch;
      color: var(--muted);
    }}
    label {{
      display: block;
      margin-bottom: 0.5rem;
      font-weight: 700;
    }}
    input {{
      width: 100%;
      min-height: 3rem;
      border: 1px solid #8e9791;
      border-radius: 0.3rem;
      background: #fff;
      color: var(--ink);
      padding: 0.7rem 0.8rem;
      font: inherit;
    }}
    input:focus-visible, button:focus-visible, summary:focus-visible {{
      outline: 3px solid #7db0ff;
      outline-offset: 3px;
    }}
    .help {{
      margin: 0.55rem 0 1.1rem;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    button {{
      min-height: 2.8rem;
      border: 0;
      border-radius: 0.3rem;
      background: var(--accent);
      color: #fff;
      padding: 0.65rem 1.15rem;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }}
    button:hover {{ background: var(--accent-dark); }}
    button:disabled {{ background: #89938e; cursor: not-allowed; }}
    input[type="checkbox"] {{ width: auto; min-height: auto; margin-right: 0.5rem; }}
    .album-list {{
      border: 1px solid var(--line);
      max-height: 18rem;
      overflow: auto;
      padding: 0.75rem;
    }}
    .album-list label {{ font-weight: 400; overflow-wrap: anywhere; }}
    .album-list p strong {{ color: var(--ink); }}
    summary {{
      width: fit-content;
      color: var(--accent);
      cursor: pointer;
    }}
    details form {{ margin-top: 1rem; }}
    .status {{
      margin-top: 2rem;
      padding-top: 1.35rem;
      border-top: 1px solid var(--line);
    }}
    .status h2 {{
      margin: 0 0 0.45rem;
      font-size: 1.15rem;
    }}
    .success h2 {{ color: var(--success); }}
    .error h2 {{ color: var(--danger); }}
    .status p {{
      margin: 0.35rem 0;
      color: var(--muted);
    }}
    #analysis-run {{ scroll-margin-top: 1rem; }}
    .run-feedback {{
      margin-top: 0.75rem;
      padding: 0.65rem 1rem;
      border-left: 4px solid var(--accent);
      background: var(--paper);
    }}
    .run-feedback.error {{ border-color: var(--danger); }}
    .run-feedback.error strong {{ color: var(--danger); }}
    .run-feedback progress {{ width: min(100%, 24rem); accent-color: var(--accent); }}
    dl {{
      display: grid;
      grid-template-columns: minmax(8rem, 1fr) 2fr;
      gap: 0.45rem 1.5rem;
      margin: 1.2rem 0 0;
    }}
    dt {{ font-weight: 650; }}
    dd {{ margin: 0; overflow-wrap: anywhere; }}
    .code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.9rem;
    }}
    @media (max-width: 32rem) {{
      main {{ margin: 1rem auto; width: calc(100% - 1rem); padding: 1.3rem; }}
      dl {{ grid-template-columns: 1fr; gap: 0.15rem; }}
      dd {{ margin-bottom: 0.65rem; }}
    }}
  </style>
</head>
<body>
  <main>
    <h1>Catalog settings</h1>
    <p class="intro">
      Check whether Fovea can read a digiKam SQLite catalog without changing the
      catalog or any original media.
    </p>
    {_catalog_form(show_manual=picker_error is not None)}
    {status}
    {analysis_markup}
  </main>
</body>
</html>
"""


def _catalog_form(*, show_manual: bool) -> str:
    manual = """
    <form method="post" action="/settings">
      <label for="database_path">digiKam database file</label>
      <input
        id="database_path"
        name="database_path"
        type="text"
        autocomplete="off"
        autocapitalize="none"
        spellcheck="false"
        required
        placeholder="/path/to/digikam4.db"
      >
      <p class="help">
        The path is kept by Fovea for analysis and is never included in public logs.
      </p>
      <button type="submit">Test catalog connection</button>
    </form>"""
    if not MACOS_CATALOG_PICKER_AVAILABLE:
        return manual
    return f"""
    <form method="post" action="/settings">
      <button type="submit" name="action" value="choose_catalog">Choose and test catalog</button>
    </form>
    <p class="help">
      Choose <code>digikam4.db</code> in the macOS file picker. The file is not uploaded.
    </p>
    <details{" open" if show_manual else ""}>
      <summary>Enter a path manually</summary>
      {manual}
    </details>"""


def _analysis_markup(
    providers, catalog_ready, collections, albums, token, catalog_token, progress, active, error,
    run_form: Optional[Dict[str, list[str]]],
) -> str:
    token_input = f'<input type="hidden" name="csrf_token" value="{html.escape(token)}">'
    disabled = " disabled" if active or not catalog_ready else ""
    enabled = bool(providers.enabled_configuration().assignments)
    toggles = ""
    for capability, selection in providers.configuration.assignments.items():
        provider_enabled = providers.is_enabled(capability)
        action = "disable_provider" if provider_enabled else "enable_provider"
        verb = "Disable" if provider_enabled else "Enable"
        name = "Florence analysis" if selection.provider == "florence-2" else selection.provider
        toggles += f"""
      <form method="post" action="/settings">
        {token_input}
        <input type="hidden" name="capability" value="{html.escape(capability.value)}">
        <p>{html.escape(selection.model_id)} · {html.escape(capability.value)} ·
          {"Enabled" if provider_enabled else "Disabled"}</p>
        <button name="action" value="{action}"{disabled}>{verb} {html.escape(name)}</button>
      </form>"""
    fields = ""
    submitted = run_form or {}
    selected = set(submitted.get("album_id", ()))
    album_groups: dict[int, list[CatalogAlbum]] = {}
    for album in albums:
        album_groups.setdefault(album.root_id, []).append(album)
    choices = ""
    run_disabled = " disabled" if active or not enabled or not albums else ""
    catalog_input = f'<input type="hidden" name="catalog_token" value="{catalog_token}">'
    for location in collections:
        group = album_groups.get(location.root_id)
        if not group:
            continue
        choices += f"<p><strong>{html.escape(location.label)}</strong></p>"
        for album in group:
            label = "Collection root (/)" if album.relative_path == "/" else album.relative_path
            checked = " checked" if str(album.album_id) in selected else ""
            choices += f"""
          <label>
            <input type="checkbox" name="album_id" value="{album.album_id}"{checked}{run_disabled}>
            {html.escape(label)}
          </label>"""
        if location.path is None:
            label = html.escape(location.label)
            field = f"root_{location.root_id}"
            value = html.escape(submitted.get(field, [""])[0])
            fields += f"""
      <p class="help">Fovea could not locate {label}. Set its folder only if you select one
        of its albums.</p>"""
            if MACOS_CATALOG_PICKER_AVAILABLE:
                fields += f"""
      <button name="choose_collection" value="{location.root_id}"{run_disabled} formnovalidate>
        Choose collection {location.root_id} folder
      </button>"""
            fields += f"""
      <label for="{field}">
        Collection {location.root_id}: {label} — local folder
      </label>
      <input id="{field}" name="{field}" value="{value}"
        placeholder="/path/to/collection"{run_disabled}>"""
        else:
            fields += f"<p>Collection {location.root_id}: location ready.</p>"
    album_picker = f"""
        <fieldset class="album-list">
          <legend>Albums to analyze</legend>
          <p class="help">Select each album you want. Subalbums are selected separately.</p>
          {choices}
        </fieldset>""" if choices else ""
    checked = " checked" if submitted.get("catalog_closed") == ["yes"] else ""
    overwrite_checked = (
        " checked" if submitted.get("overwrite_existing") == ["yes"] else ""
    )
    if progress["state"] == "idle" and not error:
        if not catalog_ready:
            progress = dict(progress, message="Select and test a readable catalog first.")
        elif not albums:
            progress = dict(progress, message="No albums are available for analysis.")
        elif not enabled:
            progress = dict(progress, message="Enable Florence analysis to run.")
        else:
            progress = dict(progress, message="Select the albums you want to analyze.")
    return f"""
    <section class="status">
      <h2>Analysis providers</h2>
      <p>Caption photos and tag detected objects in the albums you select.</p>
      {toggles}
      <form method="post" action="{ANALYSIS_URL}">
        {token_input}
        {catalog_input}
        {album_picker}
        <p class="help">
          Run installs missing Florence dependencies in a separate Fovea environment and
          downloads the pinned model. Photos stay local and unchanged. A database backup
          is saved before writing digiKam captions and tags such as florence/car.
          Photos with existing captions are skipped unless you enable replacement below.
        </p>
        <label>
          <input type="checkbox" name="overwrite_existing" value="yes"{overwrite_checked}
            {run_disabled}>
          Replace existing default captions and Florence tags
        </label>
        <p class="help">
          Reanalyzes selected photos and replaces the x-default caption and florence tags,
          including old florence-2 tag assignments. Other-language captions, titles,
          manual tags, and other providers' tags are preserved.
        </p>
        <label>
          <input type="checkbox" name="catalog_closed" value="yes" required{checked}{run_disabled}>
          I have closed digiKam and allow Fovea to add captions and Florence tags.
        </label>
        <div id="analysis-run">
          <button name="action" value="run_analysis"{run_disabled} formnovalidate>
            Run analysis
          </button>
          {_analysis_feedback(progress, error)}
        </div>
        {fields}
      </form>
      <p class="help">While running, this page refreshes every 3 seconds.
        Provider choices are saved in .fovea/provider-settings.json in the repository.
        Backups and per-photo details are stored under .fovea/runs/.
        The .fovea directory is ignored by Git.</p>
    </section>"""


def _analysis_feedback(progress: Dict[str, Any], error: Optional[str]) -> str:
    if error:
        return f"""
        <div class="run-feedback error" role="alert">
          <p><strong>Action needed:</strong> {html.escape(error)}</p>
        </div>"""
    state = progress["state"]
    failed = state == "error"
    total = progress.get("total")
    counts = ""
    bar = ""
    value = ""
    if total is not None:
        completed, skipped, failures = (progress[key] for key in ("completed", "skipped", "failed"))
        processed = completed + skipped + failures
        counts = (
            f"<p><strong>{processed} of {total} photos processed</strong></p>"
            f"<p>{completed} OK · {failures} failed · {skipped} skipped (existing captions)</p>"
        )
        if total:
            value = f' max="{total}" value="{processed}"'
    if state in {"installing", "running"} or (state == "completed" and total):
        bar = f'<progress aria-label="Catalog analysis progress"{value}></progress>'
    caption = (
        f"<p><strong>Latest caption:</strong> {html.escape(progress['caption'])}</p>"
        if progress.get("caption") else ""
    )
    feedback_class, role = ("run-feedback error", "alert") if failed else ("run-feedback", "status")
    return f"""
        <div class="{feedback_class}" role="{role}">
          <p><strong>{html.escape(state.capitalize())}:</strong>
            {html.escape(progress["message"])}</p>
          {bar}
          {counts}
          {caption}
        </div>"""


def _status_markup(result: Optional[Dict[str, Any]]) -> str:
    if result is None:
        return """
    <section class="status" aria-live="polite">
      <h2>Ready to test</h2>
      <p>Select a local digiKam database to run a read-only compatibility check.</p>
    </section>"""

    if not result["ok"]:
        error = result["error"]
        return f"""
    <section class="status error" aria-live="polite" role="alert">
      <h2>Catalog could not be read</h2>
      <p>{html.escape(error["message"])}</p>
      <p><strong>Next step:</strong> {html.escape(error["action"])}</p>
      <p class="code">Category: {html.escape(error["category"])}</p>
    </section>"""

    details: CatalogConnection
    details = CatalogConnection(**result["connection"])
    return f"""
    <section class="status success" aria-live="polite" role="status">
      <h2>Catalog is readable</h2>
      <p>Fovea opened it read-only and completed the catalog compatibility query.</p>
      <dl>
        <dt>Schema</dt><dd class="code">{html.escape(details.schema)}</dd>
        <dt>digiKam DB version</dt><dd>{html.escape(details.database_version)}</dd>
        <dt>Album roots</dt><dd>{details.album_root_count}</dd>
        <dt>Catalog albums</dt><dd>{details.album_count}</dd>
        <dt>Cataloged photos</dt><dd>{details.photo_count}</dd>
      </dl>
    </section>"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Fovea's local settings service.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        server = create_server(args.host, args.port)
    except (ValueError, ModelProviderError, OSError) as error:
        parser.error(str(error))
    host, port = server.server_address
    print(f"Fovea settings: http://{host}:{port}/settings", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
