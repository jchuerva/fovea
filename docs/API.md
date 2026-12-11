# Fovea REST contract

REST is Fovea's initial interface. The endpoint inventory below is illustrative and has not been implemented or published as an OpenAPI contract.

The API serves both search clients and the local-only operator web UI in the initial release. The UI is expected to configure the catalog location, catalog folders in scope, worker concurrency, and discovery interval, and to control and monitor analysis jobs. Remote access is out of scope until its authentication and transport-security requirements are designed. Exact configuration and operations routes remain open.

## Proposed endpoints

| Area | Method and path | Purpose |
|---|---|---|
| Catalog | `GET /media` | List media with bounded filters and pagination. |
| Catalog | `GET /media/{id}` | Get one media record. |
| Catalog | `GET /albums` | List albums. |
| Catalog | `GET /tags` | List tags. |
| Catalog | `GET /people` | List known people. |
| Media | `GET /media/{id}/thumbnail` | Return an authorized thumbnail. |
| Analysis | `GET /media/{id}/analysis` | Return stored Fovea analysis. |
| Search | `POST /search/structured` | Search catalog metadata with typed filters. |
| Search | `POST /search/semantic` | Search photos and videos using compatible MobileCLIP text and photo/frame embeddings. |
| Search | `POST /search/hybrid` | Combine vector and structured constraints. |
| Search | `POST /search/similar` | Find media similar to a supplied reference. |
| Operations | `GET /analysis/status` | Report analysis processing status. |
| Operations | `GET /analysis/summary` | Report counts and timing for pending, running, completed, skipped, and failed analysis. |
| Operations | `GET /analysis/logs` | Read bounded, redacted operational errors. |
| Operations | `POST /analysis/pause` | Stop scheduling new work and reach the defined paused state. |
| Operations | `POST /analysis/resume` | Resume eligible pending work. |
| Operations | `POST /analysis/stop` | Request a safe stop of analysis work. |
| Operations | `POST /analysis/jobs/{id}/skip` | Mark a selected job as skipped. |
| Operations | `GET /index/status` | Report derived-index status. |
| Operations | `POST /index/rebuild` | Request an index rebuild with administrative authorization. |

Configuration routes for the database location, folder scope, worker concurrency, scan interval, and provider selection are also expected. Endpoint names, request bodies, response schemas, pagination, filtering, control semantics, and error formats are open.

## Contract rules

- `{id}` must resolve to a stable Fovea media reference; callers must not depend on native numeric catalog IDs.
- Media delivery occurs only through authorized endpoints. Never return arbitrary filesystem paths.
- Queries use bounded page and result sizes.
- Filters are typed and validated before they reach catalog or index code.
- Long-running analysis and rebuild operations expose explicit job status.
- A standard error contract is defined before implementation; its categories and envelope remain open.
- Successful search results contain enough metadata to display current catalog state without exposing database access.
- The API does not expose raw SQL, connection strings, database paths, tokens, or provider credentials.
- Administrative configuration accepts only paths the local service is authorized to access; responses and logs must not disclose raw database or media paths to ordinary clients.
- Analysis status and summaries distinguish each configured provider/model revision and do not treat a visible catalog tag alone as proof of current analysis.
- Florence-2 captions are integrated first, followed by MobileCLIP embeddings. Semantic search must use matching image/text model revisions, return cataloged photo or video references, and retain matched-frame timestamps for video results; exact payloads and video ranking remain open.

## Security

Authenticated HTTPS over private connectivity is proposed for remote access. Separate ordinary catalog/search access from administrative analysis and index controls.

The authentication mechanism, authorization model, transport binding, TLS termination, rate limits, and audit policy are still open. None of them should be inferred from the illustrative routes.

The web UI needs to submit a local database path and folder selection, but those settings are privileged local configuration. How the UI is exposed and authenticated, particularly if accessed remotely, must be designed before implementation.

## Open questions

- What exact stable-media reference should `{id}` contain?
- Which filters and sort modes are supported?
- How are thumbnails and original media authorized and delivered?
- What is the standard success, error, pagination, and job-status envelope?
- Which operations require asynchronous jobs?
- Which job controls are immediate versus graceful, and what state survives pause, stop, or service restart?
- How should the UI select local database and folder paths without exposing them through search responses or logs?
- Which provider and model revision are configured for each capability, and which changes invalidate prior results?
- What compatibility and versioning policy should govern the public API?
