# Catalog discovery contract

Fovea reads the native digiKam SQLite database in read-only mode. The first supported adapter is `digikam-sqlite-v1`; it validates these minimum schema fields before discovery:

| Table | Required fields |
|---|---|
| `AlbumRoots` | `id` |
| `Albums` | `id`, `albumRoot`, `relativePath` |
| `Images` | `id`, `album`, `name`, `status`, `category`, `uniqueHash` |

If the optional `Settings` table contains `keyword = "DBVersion"` and its value, Fovea reports that value as a safe diagnostic. The fixture uses `fixture-1`; the adapter intentionally reports the tested schema contract separately from the digiKam database version.

Discovery is limited to catalog records. It uses `Images.status = 1` and `Images.category = 1` for the initial photo scope, and it never scans album directories for unindexed files.

Each configured album root maps a native `AlbumRoots.id` to an authorized local directory. Selected folders are catalog `relativePath` values. Every resolved source must remain inside its mapped album root after symlink resolution.
