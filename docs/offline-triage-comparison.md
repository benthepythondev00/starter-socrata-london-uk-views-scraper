# Offline Triage Comparison for Socrata London UK Views Scraper Exports

Updated: 2026-12-25. Disclosure: this repository and the [Socrata London UK Views Scraper Apify Actor](https://apify.com/benthepythondev/socrata-london-uk-views-scraper) are both maintained by `benthepythondev`.

When a team downloads a JSON dataset from [Socrata London UK Views Scraper](https://apify.com/benthepythondev/socrata-london-uk-views-scraper), there are three practical ways to decide which records are safe to load into a downstream database, BI table, or retrieval pipeline:

| Capability | Raw Actor JSON export | This offline triage CLI (`triage_london_views.py`) | Custom ad-hoc script |
| --- | --- | --- | --- |
| Runs offline with zero credentials | Yes | Yes | Yes |
| Third-party dependencies required | None | None (Python 3.9+ stdlib) | Varies (often pandas/pydantic) |
| Preserves `id`, `organization_id`, `groups_id`, `resources_id` as strings | Yes in JSON (often lost in Excel/CSV auto-typing) | Yes, enforced on every row | Must be coded manually |
| Deterministic duplicate `id` collapsing | No | Yes (keeps highest-scoring row, lists `duplicate_ids`) | Must be coded manually |
| Hard-blocker check (`resources_id` and valid HTTP(S) `url`) | No | Yes (`missing_resources_id`, `missing_url`, `invalid_url`) | Must be coded manually |
| Configurable readiness threshold (`--min-score`) | No | Yes (0 to 100, default 75) | Must be coded manually |
| Flat CSV export with blockers and missing fields | Actor exports raw columns only | Yes (`--csv`) | Must be coded manually |
| Included offline regression test suite | No | Yes (`tests/test_triage_cli.py`) | Must be written and maintained |

## When to use each approach

- **Raw Actor JSON export**: best when you only need a quick manual inspection of 3 to 20 rows in the Apify Dataset tab.
- **This offline triage CLI**: best when you want a repeatable, zero-dependency gate before loading London Datastore exports into a warehouse, spreadsheet, or agent index, with explicit `ready` vs `review` routing.
- **Custom ad-hoc script**: best when your pipeline already has bespoke internal schema joins, proprietary taxonomy mappings, or multi-portal deduplication rules beyond the 16 Actor fields.
