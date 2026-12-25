# Socrata London UK Views Scraper: Offline Export Triage CLI

Triage saved JSON exports from the [Socrata London UK Views Scraper Apify Actor](https://apify.com/benthepythondev/socrata-london-uk-views-scraper) offline with zero third-party dependencies and no API credentials. This Python 3.9+ CLI answers one concrete buyer decision before you load London Datastore views into a warehouse, BI table, or retrieval pipeline: **which exported rows are `ready` for automated ingestion and which rows require manual `review`?**

Every identifier (`id`, `organization_id`, `groups_id`, `resources_id`) is preserved as a string so leading zeros and opaque publisher IDs never corrupt joins. Duplicate dataset IDs are collapsed deterministically to the highest-scoring row, malformed or missing fields are quarantined, and every valid view is scored from 0 to 100 across the Actor's real 16-field schema.

Maintained by `benthepythondev`. Last verified: 2026-12-25 against live Apify Actor `T97UHYpVp4RMOvzYB` (`benthepythondev/socrata-london-uk-views-scraper`, build `1.0.1`).

## Copyable offline command and expected output

Run the CLI directly against the included synthetic London Datastore export (`examples/sample-export.json`, matching the real 16-field Actor schema) with no credentials or network access:

```bash
python3 python/triage_london_views.py --input examples/sample-export.json --min-score 75 --format summary
```

Expected output:

```text
Socrata London UK Views Triage (min_score=75)
Input rows: 5 | Unique: 4 | Duplicates removed: 1 | Invalid: 0
Matched: 4 | Ready: 2 | Review: 2
- [READY 100] id=00412-gla-air-quality | title=London Atmospheric Emissions Inventory | blockers=none
- [READY  75] id=10845-tfl-bus-usage | title=TfL Bus Network Demand | blockers=none
- [REVIEW  85] id=20319-housing-starts | title=GLA Affordable Housing Programme Starts | blockers=missing_resources_id
- [REVIEW  80] id=30502-borough-profiles | title=London Borough Profiles | blockers=invalid_url
```

To inspect the full structured JSON report or write a flat CSV for a spreadsheet or database:

```bash
python3 python/triage_london_views.py --input examples/sample-export.json --min-score 75 --csv triaged.csv
```

Raise the threshold by one point (`--min-score 76`) to see the decision boundary flip `10845-tfl-bus-usage` (score `75`) from `ready` to `review`:

```bash
python3 python/triage_london_views.py --input examples/sample-export.json --min-score 76 --format summary
```

## Ingestion readiness decision rubric

Each valid row with a non-empty string `id` is scored from 0 to 100 using the real fields exported by [Socrata London UK Views Scraper](https://apify.com/benthepythondev/socrata-london-uk-views-scraper):

| Criterion | Export fields checked | Points | Hard blocker if missing/invalid |
| --- | --- | ---: | --- |
| Dataset identifier | `id` | 15 | Yes (row quarantined in `invalid_rows`) |
| Dataset identity | `title` or `name` | 15 | No |
| Downloadable resource URL | `url` (valid `http://` or `https://` URL with host) | 20 | Yes (`missing_url` or `invalid_url`) |
| Resource revision identifier | `resources_id` | 15 | Yes (`missing_resources_id`) |
| Publisher attribution | `organization_id` plus `organization_title` or `organization_name` | 15 | No |
| Topic taxonomy | `groups_id` plus `groups_title` or `groups_name` | 10 | No |
| Human-readable context | `resources_name`, `description`, or `resources_description` | 10 | No |
| **Total** | | **100** | |

Decision rule:
- **`ready`**: `readiness_score >= min_score` (default `75`) AND zero hard blockers (`id`, `resources_id`, valid HTTP(S) `url`).
- **`review`**: valid row with `id`, where either `readiness_score < min_score` OR one or more hard blockers are present.
- **Duplicate `id` rows**: collapsed into one unique record. The CLI keeps the higher-scoring row (tie-breaking on fewer blockers, then earlier input position) and reports all collapsed IDs in `duplicate_ids`.
- **String ID preservation**: `id`, `organization_id`, `groups_id`, and `resources_id` are always stored as strings so numeric-looking values such as `"00101"` never lose leading zeros.

## Real Actor export schema supported

| Field | Type | Used for |
| --- | --- | --- |
| `id` | string | Primary deduplication key (preserved as string) |
| `organization_id` | string | Publisher attribution and `--organization` filter |
| `groups_id` | string | Topic taxonomy and `--group` filter |
| `resources_id` | string | Hard blocker check for repeatable resource upserts |
| `name` | string | Dataset slug identity fallback |
| `organization_name` | string | Publisher slug attribution and `--organization` filter |
| `groups_name` | string | Group slug taxonomy and `--group` filter |
| `resources_name` | string | File/resource label context |
| `title` | string | Primary human-readable dataset title |
| `organization_title` | string | Publisher display name and `--organization` filter |
| `groups_title` | string | Group display name and `--group` filter |
| `url` | string (URI) | Hard blocker check (valid `http://` or `https://` URL) |
| `description` | string | Group/dataset description context |
| `resources_description` | string | Resource-level description context |
| `source` | string | Source label (`London Datastore`) |
| `scraped_at` | string (ISO 8601) | Extraction timestamp |

## CLI options

| Flag | Default | Description |
| --- | --- | --- |
| `--input <path>` | required | Path to a saved JSON export (array of rows or `{"items": [...]}`). |
| `--min-score <0-100>` | `75` | Minimum readiness score required for `decision = "ready"`. |
| `--organization <text>` | none | Case-insensitive filter on `organization_id`, `organization_name`, or `organization_title`. |
| `--group <text>` | none | Case-insensitive filter on `groups_id`, `groups_name`, or `groups_title`. |
| `--decision <all\|ready\|review>` | `all` | Filter output records by triage decision. |
| `--format <json\|summary>` | `json` | Output either full JSON or a compact text summary. |
| `--output <path>` | none | Optional file path to save the JSON report. |
| `--csv <path>` | none | Optional file path to save a flat CSV table. |

## Generating fresh exports with the Apify Actor

When you are ready to run live extractions from London Datastore, use the [Socrata London UK Views Scraper on Apify](https://apify.com/benthepythondev/socrata-london-uk-views-scraper). Download the default dataset as JSON or call the synchronous endpoint:

```bash
curl -sS -X POST "https://api.apify.com/v2/acts/benthepythondev~socrata-london-uk-views-scraper/run-sync-get-dataset-items?maxTotalChargeUsd=0.00755&memory=512" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"maxResults":3}' > london-views.json

python3 python/triage_london_views.py --input london-views.json --format summary
```

### Live Apify Actor pricing (verified 2026-12-25)

| Event | Free | Bronze | Silver | Gold |
| --- | ---: | ---: | ---: | ---: |
| `apify-actor-start` | $0.00005 | $0.000045 | $0.0000425 | $0.00004 |
| `apify-default-dataset-item` | $0.0025 | $0.00225 | $0.002125 | $0.002 |

A default 3-row run on the Free plan has a worst-case charge cap of `$0.00755` (`$0.00005 + 3 * $0.0025`).

## Repository contents

| Path | Purpose |
| --- | --- |
| `python/triage_london_views.py` | Zero-dependency Python 3.9+ offline triage CLI |
| `examples/sample-export.json` | Synthetic 5-row JSON export matching all 16 Actor fields (including duplicate ID, boundary row, and blockers) |
| `examples/sample-input.json` | Sample Actor input (`{"maxResults": 3}`) |
| `tests/test_triage_cli.py` | Offline unit test suite (exact output, duplicates, malformed fields, empty result, decision boundary, string IDs) |
| `docs/offline-triage-comparison.md` | Factual comparison of raw export vs offline triage CLI vs ad-hoc scripts |
| `schema/` | Official Actor input, dataset, output, snapshot, OpenAPI 3.0.3, and Postman v2.1 schemas |
| `skills/socrata-london-uk-views-scraper-starter/SKILL.md` | Agent skill instructions |
| `llms.txt`, `context7.json`, `apis.json` | Machine-readable repository and API discovery metadata |

## Running the offline test suite

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## FAQ

### Does the CLI require an Apify token or internet access?

No. `python/triage_london_views.py` runs completely offline against any saved JSON export from [Socrata London UK Views Scraper](https://apify.com/benthepythondev/socrata-london-uk-views-scraper) using only the Python standard library.

### Why are `resources_id` and `url` hard blockers even when a row scores 80 or 85?

An automated ingestion job needs both a valid `http://` or `https://` download URL and a stable `resources_id` so downstream upserts can detect changed files without duplicating records. Rows missing either field are routed to `review` with explicit blocker tags (`missing_resources_id`, `missing_url`, `invalid_url`) instead of breaking a scheduled loader.

### How does the CLI handle duplicate dataset IDs?

It tracks `id` as an exact string, collapses duplicate rows to the single highest-scoring record (tie-breaking on fewer blockers, then earlier input order), and lists every collapsed identifier in `duplicate_ids`.

### Is this an official Greater London Authority or Apify project?

No. This is an independent MIT-licensed utility built for exports from the [Socrata London UK Views Scraper Apify Actor](https://apify.com/benthepythondev/socrata-london-uk-views-scraper). Verify upstream terms and dataset licenses at `https://data.london.gov.uk/` before redistributing public records.
