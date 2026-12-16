# Catalog boundary

Fovea reads the native digiKam SQLite database in read-only mode. The first supported adapter is `digikam-sqlite-v1`; it validates these minimum schema fields before discovery:

| Table | Required fields |
|---|---|
| `AlbumRoots` | `id` |
| `Albums` | `id`, `albumRoot`, `relativePath` |
| `Images` | `id`, `album`, `name`, `status`, `category`, `uniqueHash` |

If the optional `Settings` table contains `keyword = "DBVersion"` and its value, Fovea reports that value as a safe diagnostic. The fixture uses `fixture-1`; the adapter intentionally reports the tested schema contract separately from the digiKam database version.

Catalog-mode `run` discovery is limited to catalog records. It uses
`Images.status = 1` and `Images.category = 1` for the initial photo scope, and
never scans album directories for unindexed files. Direct-input `analyze` and
path-based `run` recursively scan supplied files and folders; analysis does not
read catalog metadata, while `run` later uses the catalog for safe application.

## CLI selection and source resolution

The [CLI change](../openspec/changes/add-cli-analysis-workflow/proposal.md)
replaces the earlier operator folder-subtree selection with exact album IDs.
Omitting `catalog.album_ids` selects all catalog albums. `run --all-albums`
also explicitly selects all albums, overriding a configured `catalog.album_ids`
subset. An explicit empty list or unknown IDs is an error, not an instruction to
broaden the scope.

For `run`, determine pending caption/tag work from catalog metadata before
opening source files. Existing captions do not suppress tagging.
Resolve only needed sources from catalog album-root, album, and filename fields;
catalog-scope discovery never scans directories for unindexed media.

Collection roots use the existing location resolver, including macOS volume
UUIDs. An unavailable collection is reported explicitly rather than guessed.
Every source must be a readable regular file inside its resolved collection
root, including after symlink resolution. This containment rule applies to
catalog-resolved sources, not to independent direct-input selection.

## Approved writes

Only `apply` and automatic `run` write metadata. They additionally validate
native `ImageComments`, `Tags`, `ImageTags`, `TagsTree`, and the tag-hierarchy
trigger. No tables, indexes, or triggers are added.

- Captions target `ImageComments` with `type=1` and `language='x-default'`.
- Semantic labels become native hierarchical `florence/<label>` tags.
- Completion markers are `fovea/florence/caption_applied` and
  `fovea/florence/tags_applied`.
- Missing mode preserves existing captions and tag assignments. Replacement
  affects only the targeted default caption or Florence-owned assignments,
  including the legacy `florence-2/` namespace.

Application uses a consistent backup, verifies the saved source and target
identity, and compares relevant metadata inside the transaction. A changed
target is a conflict, not permission to overwrite. Titles, other-language
captions, unrelated tags, other photos, and originals remain unchanged.

For direct-input results, `apply --run ID --database /absolute/path/to/digikam4.db`
resolves the saved canonical source path to exactly one catalog photo, verifies
identity and SHA-256, and captures preconditions at apply time. It must not
guess by filename, hash, or ID. Missing or ambiguous matches and changed sources
are not written. Already existing metadata can cause a safe skip rather than a
write. Direct-input application preserves nonempty captions of unknown
ownership and never removes existing tags.

Close digiKam while applying results. See [Storage and recovery](STORAGE.md)
and the [validation plan](VALIDATION.md).
