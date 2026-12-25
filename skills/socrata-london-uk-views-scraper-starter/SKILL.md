---
name: socrata-london-uk-views-scraper-starter
description: Offline ingestion-readiness triage CLI for saved JSON exports from the benthepythondev/socrata-london-uk-views-scraper Apify Actor.
---

# Socrata London UK Views Scraper Starter Skill

Use this skill when a user has a saved JSON export from [Socrata London UK Views Scraper](https://apify.com/benthepythondev/socrata-london-uk-views-scraper) and needs to decide which London Datastore records are ready for automated ingestion versus manual review.

## Offline command

```bash
python3 python/triage_london_views.py --input examples/sample-export.json --min-score 75 --format summary
```

## Rules

1. Never require `APIFY_TOKEN` or network calls to triage an existing JSON export.
2. Preserve `id`, `organization_id`, `groups_id`, and `resources_id` as strings at all times.
3. Require `readiness_score >= min_score` (default `75`) plus non-empty `id`, non-empty `resources_id`, and a valid `http://` or `https://` `url` before marking a record `ready`.
4. Collapse duplicate `id` rows deterministically by keeping the higher-scoring record and listing all collapsed identifiers in `duplicate_ids`.
5. For fresh live extractions, link the user to `https://apify.com/benthepythondev/socrata-london-uk-views-scraper`.
