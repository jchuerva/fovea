import argparse
import html
import ipaddress
import json
import logging
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlsplit

from fovea.catalog import CatalogDiscovery, CatalogError
from fovea.catalog.models import CatalogConnection

LOGGER = logging.getLogger("fovea.connection")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_FORM_BYTES = 16_384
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


class SettingsHandler(BaseHTTPRequestHandler):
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
        self._send_html(_settings_page())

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
        if form.get("action") == ["choose_catalog"]:
            self._test_chosen_catalog()
            return
        database_path = form.get("database_path", [""])[0].strip()
        result = check_catalog_connection(Path(database_path) if database_path else Path())
        self._send_html(_settings_page(result))

    def _test_chosen_catalog(self) -> None:
        if not MACOS_CATALOG_PICKER_AVAILABLE:
            self.send_error(404)
            return

        address, port = self.server.server_address
        suffix = f":{port}" if port != 80 else ""
        host = self.headers.get("Host")
        # A local page must be the one requesting the native dialog.
        if host not in {f"{address}{suffix}", f"localhost{suffix}"} or (
            self.headers.get("Origin") != f"http://{host}"
        ):
            self.send_error(403)
            return

        if not CATALOG_PICKER_LOCK.acquire(blocking=False):
            self._send_html(_settings_page(picker_error="Another catalog picker is already open."))
            return
        try:
            path = choose_catalog_file()
        except (OSError, subprocess.SubprocessError):
            self._send_html(_settings_page(
                picker_error="The macOS file picker could not complete. "
                "Try again or enter a path manually."
            ))
            return
        finally:
            CATALOG_PICKER_LOCK.release()

        result = check_catalog_connection(path) if path is not None else None
        self._send_html(_settings_page(result))

    def log_message(self, format_: str, *args: Any) -> None:
        return

    def _redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_html(self, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def create_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> FoveaHTTPServer:
    bind_host = validate_loopback_host(host)
    return FoveaHTTPServer((bind_host, port), SettingsHandler)


def _settings_page(
    result: Optional[Dict[str, Any]] = None, *, picker_error: Optional[str] = None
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
        The path is used for this request only and is never saved or displayed again.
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
    except ValueError as error:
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
