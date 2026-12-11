# Metadata attribution

The exercise catalog records text metadata enrichment from these sources:

- [hasaneyldrm/exercises-dataset](https://github.com/hasaneyldrm/exercises-dataset): Target muscle taxonomy and search aliases. [Upstream license and media exception](exercises-dataset-LICENSE.txt).
- [yuhonas/free-exercise-db](https://github.com/yuhonas/free-exercise-db): Exercise mechanics and synonyms. [Upstream Unlicense notice](free-exercise-db-LICENSE.txt).

These notices are preserved in `internal/android-app/app/src/main/assets/licenses/` for APK distribution. Catalog ZIP releases include this directory. The catalog also includes a `metadataAttribution` field.

No images or videos from these datasets are imported in this change. The metadata lookup helper requests the JSON datasets and removes media fields from its cache and output. Exercise media comes from the supplied Obsidian Fit project, with Blender rendering source under `internal/blender/`.

The imported mannequin assets still require the complete provenance review described in [distribution requirements](../docs/distribution.md).
