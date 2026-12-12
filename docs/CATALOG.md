# Catalog boundary

Fovea reads the native digiKam SQLite database in read-only mode. The first supported adapter is `digikam-sqlite-v1`; it validates these minimum schema fields before discovery:

| Table | Required fields |
|---|---|
| `AlbumRoots` | `id` |
| `Albums` | `id`, `albumRoot`, `relativePath` |
| `Images` | `id`, `album`, `name`, `status`, `category`, `uniqueHash` |

If the optional `Settings` table contains `keyword = "DBVersion"` and its value, Fovea reports that value as a safe diagnostic. The fixture uses `fixture-1`; the adapter intentionally reports the tested schema contract separately from the digiKam database version.

Discovery is limited to catalog records. It uses `Images.status = 1` and `Images.category = 1` for the initial photo scope, and it never scans album directories for unindexed files.

## CLI selection and source resolution

The [CLI change](../openspec/changes/add-cli-analysis-workflow/proposal.md)
replaces the earlier operator folder-subtree selection with exact album IDs.
Omitting `catalog.album_ids` selects all catalog albums. An explicit empty list
or unknown IDs is an error, not an instruction to broaden the scope.

Determine pending caption/tag work from catalog metadata and compatible local
records before opening source files. Existing captions do not suppress tagging.
Resolve only needed sources from catalog album-root, album, and filename fields;
never scan directories for unindexed media.

Collection roots use the existing location resolver, including macOS volume
UUIDs. An unavailable collection is reported explicitly rather than guessed.
Every source must be a readable regular file inside its resolved collection
root, including after symlink resolution.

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

Close digiKam while applying results. See [Storage and recovery](STORAGE.md)
and the [validation plan](VALIDATION.md).
