"""Offline unit tests for the Socrata London UK Views Scraper triage CLI."""
from __future__ import annotations

import csv
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CLI_PATH = REPO_ROOT / "python" / "triage_london_views.py"
SAMPLE_EXPORT = REPO_ROOT / "examples" / "sample-export.json"
ACTOR_URL = "https://apify.com/benthepythondev/socrata-london-uk-views-scraper"

sys.path.insert(0, str(REPO_ROOT / "python"))
import triage_london_views as cli  # noqa: E402


EXPECTED_SUMMARY = "\n".join(
    [
        "Socrata London UK Views Triage (min_score=75)",
        "Input rows: 5 | Unique: 4 | Duplicates removed: 1 | Invalid: 0",
        "Matched: 4 | Ready: 2 | Review: 2",
        "- [READY 100] id=00412-gla-air-quality | title=London Atmospheric Emissions Inventory | blockers=none",
        "- [READY  75] id=10845-tfl-bus-usage | title=TfL Bus Network Demand | blockers=none",
        "- [REVIEW  85] id=20319-housing-starts | title=GLA Affordable Housing Programme Starts | blockers=missing_resources_id",
        "- [REVIEW  80] id=30502-borough-profiles | title=London Borough Profiles | blockers=invalid_url",
    ]
)


def make_row(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "00100-base",
        "organization_id": "00101",
        "groups_id": "00201",
        "resources_id": "00901",
        "name": "base-dataset",
        "organization_name": "greater-london-authority",
        "groups_name": "environment",
        "resources_name": "Base CSV",
        "title": "Base London Dataset",
        "organization_title": "Greater London Authority",
        "groups_title": "Environment",
        "url": "https://data.london.gov.uk/download/base-dataset/00901/base.csv",
        "description": "Base dataset description.",
        "resources_description": "Base CSV resource.",
        "source": "London Datastore",
        "scraped_at": "2026-12-25T07:00:00+00:00",
    }
    base.update(overrides)
    return base


class TestTriageLondonViews(unittest.TestCase):
    def test_exact_result_on_sample_export(self) -> None:
        raw_rows = cli.load_export(SAMPLE_EXPORT)
        report = cli.triage_rows(raw_rows, min_score=75)

        self.assertEqual(report["actor_url"], ACTOR_URL)
        self.assertEqual(report["min_score"], 75)
        self.assertEqual(report["total_input_rows"], 5)
        self.assertEqual(report["unique_rows"], 4)
        self.assertEqual(report["duplicates_removed"], 1)
        self.assertEqual(report["duplicate_ids"], ["00412-gla-air-quality"])
        self.assertEqual(report["invalid_row_count"], 0)
        self.assertEqual(report["matched_rows"], 4)
        self.assertEqual(report["ready_count"], 2)
        self.assertEqual(report["review_count"], 2)

        ordered = [
            (r["id"], r["decision"], r["readiness_score"], r["blockers"])
            for r in report["records"]
        ]
        self.assertEqual(
            ordered,
            [
                ("00412-gla-air-quality", "ready", 100, []),
                ("10845-tfl-bus-usage", "ready", 75, []),
                ("20319-housing-starts", "review", 85, ["missing_resources_id"]),
                ("30502-borough-profiles", "review", 80, ["invalid_url"]),
            ],
        )

    def test_copyable_cli_command_offline_no_credentials(self) -> None:
        env = {k: v for k, v in os.environ.items() if "APIFY" not in k.upper()}
        proc = subprocess.run(
            [
                sys.executable,
                str(CLI_PATH),
                "--input",
                str(SAMPLE_EXPORT),
                "--min-score",
                "75",
                "--format",
                "summary",
            ],
            cwd=REPO_ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stdout.strip(), EXPECTED_SUMMARY)
        self.assertIn(EXPECTED_SUMMARY, (REPO_ROOT / "README.md").read_text(encoding="utf-8"))

    def test_duplicate_ids_keep_highest_score_and_break_ties_deterministically(self) -> None:
        weaker_first = make_row(id="00777", organization_id=None, groups_id=None)
        stronger_second = make_row(id="00777", title="Complete Winner")
        tied_third = make_row(id="00777", title="Tied Later Row")

        report = cli.triage_rows([weaker_first, stronger_second, tied_third], min_score=75)
        self.assertEqual(report["total_input_rows"], 3)
        self.assertEqual(report["unique_rows"], 1)
        self.assertEqual(report["duplicates_removed"], 2)
        self.assertEqual(report["duplicate_ids"], ["00777"])
        self.assertEqual(report["records"][0]["id"], "00777")
        self.assertEqual(report["records"][0]["title"], "Complete Winner")
        self.assertEqual(report["records"][0]["readiness_score"], 100)

    def test_preserves_identifiers_as_strings_including_leading_zeros(self) -> None:
        rows = [
            make_row(
                id="00042",
                organization_id="00101",
                groups_id="00201",
                resources_id="00901",
            ),
            make_row(
                id=9001,
                organization_id=102,
                groups_id=202,
                resources_id=902,
            ),
        ]
        report = cli.triage_rows(rows, min_score=75)
        by_id = {record["id"]: record for record in report["records"]}

        self.assertIn("00042", by_id)
        self.assertIn("9001", by_id)
        for record in report["records"]:
            for field in ("id", "organization_id", "groups_id", "resources_id"):
                self.assertIsInstance(record[field], str)
        self.assertEqual(by_id["00042"]["organization_id"], "00101")
        self.assertEqual(by_id["00042"]["groups_id"], "00201")
        self.assertEqual(by_id["00042"]["resources_id"], "00901")
        self.assertEqual(by_id["9001"]["organization_id"], "102")
        self.assertEqual(by_id["9001"]["resources_id"], "902")

    def test_decision_boundary_exact_threshold_and_hard_blockers(self) -> None:
        # Score = 15 (id) + 15 (title) + 20 (url) + 15 (resources_id) + 10 (resources_name) = 75
        boundary_row = make_row(
            id="boundary-75",
            organization_id=None,
            organization_name=None,
            organization_title=None,
            groups_id=None,
            groups_name=None,
            groups_title=None,
            description=None,
            resources_description=None,
        )
        at_75 = cli.triage_rows([boundary_row], min_score=75)
        self.assertEqual(at_75["records"][0]["readiness_score"], 75)
        self.assertEqual(at_75["records"][0]["decision"], "ready")
        self.assertEqual(at_75["ready_count"], 1)

        at_76 = cli.triage_rows([boundary_row], min_score=76)
        self.assertEqual(at_76["records"][0]["readiness_score"], 75)
        self.assertEqual(at_76["records"][0]["decision"], "review")
        self.assertEqual(at_76["ready_count"], 0)
        self.assertEqual(at_76["review_count"], 1)

        # High score (85) still forced to review when resources_id is missing
        missing_resource = make_row(id="blocked-res", resources_id=None)
        blocked = cli.triage_rows([missing_resource], min_score=50)
        self.assertEqual(blocked["records"][0]["readiness_score"], 85)
        self.assertEqual(blocked["records"][0]["decision"], "review")
        self.assertEqual(blocked["records"][0]["blockers"], ["missing_resources_id"])

        # High score (80) still forced to review when url is malformed
        bad_url = make_row(id="blocked-url", url="ftp://invalid-scheme/file.csv")
        blocked_url = cli.triage_rows([bad_url], min_score=50)
        self.assertEqual(blocked_url["records"][0]["readiness_score"], 80)
        self.assertEqual(blocked_url["records"][0]["decision"], "review")
        self.assertEqual(blocked_url["records"][0]["blockers"], ["invalid_url"])

    def test_missing_and_malformed_fields_and_invalid_rows(self) -> None:
        raw_rows = [
            "not-a-dict",
            42,
            {"title": "Missing ID row"},
            {"id": "   ", "title": "Blank ID row"},
            {"id": True, "title": "Boolean ID row"},
            {
                "id": "malformed-fields-row",
                "organization_id": ["bad-list"],
                "groups_id": {"nested": "bad"},
                "resources_id": "",
                "title": "   ",
                "name": None,
                "url": "",
            },
        ]
        report = cli.triage_rows(raw_rows, min_score=75)
        self.assertEqual(report["total_input_rows"], 6)
        self.assertEqual(report["invalid_row_count"], 5)
        self.assertEqual(report["unique_rows"], 1)
        rec = report["records"][0]
        self.assertEqual(rec["id"], "malformed-fields-row")
        self.assertIsNone(rec["organization_id"])
        self.assertIsNone(rec["groups_id"])
        self.assertIsNone(rec["resources_id"])
        self.assertEqual(rec["readiness_score"], 15)
        self.assertEqual(rec["decision"], "review")
        self.assertEqual(rec["blockers"], ["missing_url", "missing_resources_id"])

    def test_empty_result_and_empty_filter_match(self) -> None:
        empty_report = cli.triage_rows([], min_score=75)
        self.assertEqual(empty_report["total_input_rows"], 0)
        self.assertEqual(empty_report["unique_rows"], 0)
        self.assertEqual(empty_report["matched_rows"], 0)
        self.assertEqual(empty_report["ready_count"], 0)
        self.assertEqual(empty_report["review_count"], 0)
        self.assertEqual(empty_report["records"], [])

        raw_rows = cli.load_export(SAMPLE_EXPORT)
        no_match = cli.triage_rows(raw_rows, organization="nonexistent-org")
        self.assertEqual(no_match["unique_rows"], 4)
        self.assertEqual(no_match["matched_rows"], 0)
        self.assertEqual(no_match["records"], [])

    def test_malformed_json_file_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_json = pathlib.Path(tmp) / "broken.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(CLI_PATH), "--input", str(bad_json)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("Malformed JSON", proc.stderr)

    def test_csv_and_json_output_files_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            out_json = tmp_path / "report.json"
            out_csv = tmp_path / "report.csv"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(CLI_PATH),
                    "--input",
                    str(SAMPLE_EXPORT),
                    "--organization",
                    "greater-london-authority",
                    "--decision",
                    "ready",
                    "--output",
                    str(out_json),
                    "--csv",
                    str(out_csv),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            saved = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(saved["matched_rows"], 1)
            self.assertEqual(saved["records"][0]["id"], "00412-gla-air-quality")

            with out_csv.open(encoding="utf-8", newline="") as handle:
                csv_rows = list(csv.DictReader(handle))
            self.assertEqual(len(csv_rows), 1)
            self.assertEqual(csv_rows[0]["id"], "00412-gla-air-quality")
            self.assertEqual(csv_rows[0]["organization_id"], "00101")
            self.assertEqual(csv_rows[0]["decision"], "ready")

    def test_repository_contract_and_no_ui_files(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(ACTOR_URL, readme)
        self.assertNotIn("\u2014", readme)
        self.assertNotIn("\u2013", readme)

        forbidden_suffixes = {".html", ".htm", ".css", ".scss", ".jsx", ".tsx", ".vue", ".svelte", ".astro", ".woff", ".woff2"}
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            self.assertNotIn(path.suffix.lower(), forbidden_suffixes, msg=f"Disallowed UI file: {path}")
            if path.suffix == ".json":
                json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
