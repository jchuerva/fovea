# Fovea REST contract

REST is Fovea's initial interface. The endpoint inventory below is illustrative and has not been implemented or published as an OpenAPI contract.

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
| Search | `POST /search/semantic` | Search by query embedding. |
| Search | `POST /search/hybrid` | Combine vector and structured constraints. |
| Search | `POST /search/similar` | Find media similar to a supplied reference. |
| Operations | `GET /analysis/status` | Report analysis processing status. |
| Operations | `GET /index/status` | Report derived-index status. |
| Operations | `POST /index/rebuild` | Request an index rebuild with administrative authorization. |

Endpoint names, request bodies, response schemas, pagination, filtering, and error formats are open.

## Contract rules

- `{id}` must resolve to a stable Fovea media reference; callers must not depend on native numeric catalog IDs.
- Media delivery occurs only through authorized endpoints. Never return arbitrary filesystem paths.
- Queries use bounded page and result sizes.
- Filters are typed and validated before they reach catalog or index code.
- Long-running analysis and rebuild operations expose explicit job status.
- A standard error contract is defined before implementation; its categories and envelope remain open.
- Successful search results contain enough metadata to display current catalog state without exposing database access.
- The API does not expose raw SQL, connection strings, database paths, tokens, or provider credentials.

## Security

Authenticated HTTPS over private connectivity is proposed for remote access. Separate ordinary catalog/search access from administrative analysis and index controls.

The authentication mechanism, authorization model, transport binding, TLS termination, rate limits, and audit policy are still open. None of them should be inferred from the illustrative routes.

## Open questions

- What exact stable-media reference should `{id}` contain?
- Which filters and sort modes are supported?
- How are thumbnails and original media authorized and delivered?
- What is the standard success, error, pagination, and job-status envelope?
- Which operations require asynchronous jobs?
- What compatibility and versioning policy should govern the public API?
