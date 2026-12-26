# POI source import and verification queue

The source workbook `data/raw/Sai_Gon_Places.xlsx` is registered in the database as an admin-only import batch. Its rows are stored in `place_import_candidates`, not `pois`; they do not appear in customer search or itinerary planning until independently enriched and verified.

To preview a future workbook import, run from `apps/api`:

```powershell
.\.venv\Scripts\python.exe -m scripts.import_place_candidates --source ..\..\data\raw\Sai_Gon_Places.xlsx --dry-run
```

To stage it in the admin queue, omit `--dry-run`. Imports are idempotent by SHA-256. The script does not create POIs, experiences, prices, opening hours, or slots.

## Facts from official pages

Two edited copies of the workbook were removed on 2026-12-26: they contradicted each other on ticket prices. The 15 central places they marked as verified were read again on official pages. The result, with a URL and a reading date for each fact, is in [data/official](../data/official/README.md). Preview it from `apps/api`:

```powershell
.\.venv\Scripts\python.exe -m scripts.import_official_places ..\..\data\official\places.json --dry-run
```

Without `--dry-run`, the sources wait for an administrator to approve them. Nothing is approved by the import.

## Review rules

The bundled `dataset_v1/scripts/import_dataset.py` is not the project importer:
it hard-codes paths from another machine, writes directly to a separate
SQLite database, creates a synthetic provider, and inserts source claims as
approved evidence. Do not run it against the application database.

Review the batch in Admin → Imported POIs. A POI needs current evidence for its name, address, latitude, longitude, and category. Price, pricing basis, intent, hands-on status, and duration belong to a separately submitted experience. Start/end times and capacity belong to provider-confirmed slots. A `verified` flag in a spreadsheet is retained as source data but is not accepted as verification evidence.

The original workbook at `data/raw/Sai_Gon_Places.xlsx` has 177 rows. Its earlier dry-run found address text and source-file values but marked the addresses `reverse_geocoded_needs_POI_confirmation`, prices `source_file_value_unverified`, and field-level evidence pending. No row from the workbook is promoted to the live catalog by import.

The admin import queue also shows deterministic POI-label suggestions from the supplied `kind`, `tags`, `description`, and `outdoor` fields. Suggestions include a broad place type, supported intent/topic tags, and indoor/outdoor labeling. Hands-on is marked only when the source text explicitly describes visitor participation; otherwise it remains unknown at POI level. The labels are versioned as `poi-label-suggestions-v2`, are computed at read time, and do not alter the source workbook, promote a candidate, verify evidence, or create a human post-trip relevance grade.

Dataset validation reports only structural checks. It does not establish that a
live URL supports the listed fields, that a source or photo license permits
reuse, or that an experience has current prices or capacity. Review those
claims directly before approving evidence.

`apps/api/scripts/seed_saigon_places.py` is disabled. It previously filled missing facts and generated POI/experience/slot evidence under fabricated URLs; running that loader would create records that look operational without provider confirmation. Use the candidate import and review flow above. Do not publish a POI before its required fields have current approved evidence. Do not create availability until a provider has confirmed the slot and capacity.
