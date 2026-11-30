"""
Tests for v2 additions. Run:  uv run --python 3.11 --with openpyxl --with python-docx --with python-dotenv --with requests tests/test_v2.py
(from the "source v2" folder)
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE / "src"), str(HERE / "original_pyc")]

import openpyxl  # noqa: E402
from output_writer import AnalysisRow, ComplianceRow, write_merged_compliance_xlsx  # noqa: E402
from report_dedupe import dedupe_analysis_rows, dedupe_compliance_rows, drop_tickets  # noqa: E402


def row(key, result="Pass", reason="", sender="S", email="s@x.com", verb="v"):
    return ComplianceRow(issue_key=key, sender=sender, sender_email=email,
                         result=result, verbiage=verb, reason=reason)


def test_keeps_latest_email_date():
    rows = [
        row("A-1", reason="present in the email dated 2026-11-03 17:38:10."),
        row("A-1", reason="present in the email dated 2026-11-16 15:23:07."),
        row("B-2"),
    ]
    out = dedupe_compliance_rows(rows)
    assert [r["issue_key"] for r in out] == ["A-1", "B-2"], out
    assert "2026-11-16" in out[0]["reason"]


def test_latest_wins_regardless_of_order():
    rows = [
        row("A-1", reason="email dated 2026-11-16 15:23:07"),
        row("A-1", reason="email dated 2026-11-03 17:38:10"),
    ]
    assert "2026-11-16" in dedupe_compliance_rows(rows)[0]["reason"]


def test_failed_or_partial_is_never_hidden():
    rows = [
        row("A-1", "Failed", "email dated 2026-11-03 10:00:00"),
        row("A-1", "Pass", "email dated 2026-11-16 10:00:00"),
    ]
    out = dedupe_compliance_rows(rows)
    assert len(out) == 1 and out[0]["result"] == "Failed"

    rows = [
        row("A-1", "Partial", "email dated 2026-11-03 10:00:00"),
        row("A-1", "Pass", "email dated 2026-11-16 10:00:00"),
        row("A-1", "Failed", "email dated 2026-11-10 10:00:00"),
    ]
    out = dedupe_compliance_rows(rows)
    assert len(out) == 1 and out[0]["result"] == "Failed"  # latest among non-compliant


def test_no_dates_last_row_wins_and_case_insensitive_key():
    out = dedupe_compliance_rows([row("a-1", verb="first"), row("A-1", verb="second")])
    assert len(out) == 1 and out[0]["verbiage"] == "second"


def test_blank_ticket_ids_are_kept_and_order_preserved():
    out = dedupe_compliance_rows([row("B"), row(""), row("A"), row("B"), row("")])
    assert [r["issue_key"] for r in out] == ["B", "", "A", ""]


def test_analysis_only_exact_duplicates_removed():
    a = AnalysisRow(issue_key="A-1", issue_category="c", short_description="d",
                    email_content="one", sentiment_level="s", sender="x", recipient="y")
    b = AnalysisRow(issue_key="A-1", issue_category="c", short_description="d",
                    email_content="two", sentiment_level="s", sender="x", recipient="y")
    out = dedupe_analysis_rows([a, b, a])
    assert out == [a, b]


def test_drop_tickets():
    out = drop_tickets([row("A-1"), row("B-2"), row("a-1")], ["A-1"])
    assert [r["issue_key"] for r in out] == ["B-2"]


def test_real_sample_report_has_no_duplicate_after_dedupe():
    """The 11/17 report that had HDACOGL1-74508 twice."""
    sample = HERE.parent / "extracted" / "sample" / "Compliance_Consolidated_Report-11172026.xlsx"
    if not sample.exists():
        print("  (sample report not found, skipped)")
        return
    ws = openpyxl.load_workbook(sample, data_only=True).active
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        rows.append(ComplianceRow(issue_key=r[0], sender=r[1], sender_email=r[3],
                                  result=r[5], verbiage=r[6], reason=r[7]))
    keys = [r["issue_key"] for r in rows]
    assert len(keys) != len(set(keys)), "sample should contain the duplicate"
    out = dedupe_compliance_rows(rows)
    out_keys = [r["issue_key"] for r in out]
    assert len(out_keys) == len(set(out_keys))
    assert len(out) == len(rows) - 1
    kept = next(r for r in out if r["issue_key"] == "HDACOGL1-74508")
    assert "2026-11-16" in kept["reason"]

    # and the real writer produces a sheet with one row per ticket
    tmp = Path(tempfile.mkdtemp()) / "report.xlsx"
    write_merged_compliance_xlsx(out, tmp, {})
    ws2 = openpyxl.load_workbook(tmp).active
    ids = [c.value for c in ws2["A"][1:]]
    assert len(ids) == len(set(ids)) == len(out), ids


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL", name, "->", repr(exc))
    sys.exit(1 if failed else 0)
