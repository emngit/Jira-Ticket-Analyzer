"""
report_dedupe.py - v2 addition. Removes duplicate JIRA tickets from the rows that
feed the consolidated reports.

Why: the ICA compliance response can contain several table rows for one ticket
(e.g. the same verbiage found in two different emails). Every row used to be
written to the consolidated Compliance .xlsx/.docx and the email summary, so the
same Ticket ID showed up more than once.

Rule for compliance rows (one row per ticket is kept):
  1. If any row for the ticket is Failed / Partial, only those rows compete, so a
     non-compliant result is never hidden by a later "Pass" row.
  2. Among the competing rows, the one citing the most recent email date wins.
     The date is read from the free-text reason ("... email dated 2026-11-16
     15:23:07 ...") because ComplianceRow has no date field.
  3. Ties (or rows without any date) go to the row that appears last.

Analysis rows legitimately hold one row per email, so only exact duplicate rows
(identical in every field) are dropped.
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}:\d{2}))?")


def _get(row, name: str) -> str:
    """Rows are TypedDicts (plain dicts) in output_writer; also accept objects."""
    if isinstance(row, dict):
        return row.get(name, "") or ""
    return getattr(row, name, "") or ""


def _key(row) -> str:
    return _get(row, "issue_key").strip().upper()


def _email_timestamp(row) -> str:
    """Latest 'YYYY-MM-DD HH:MM:SS' found in the row's reason, or '' if none."""
    reason = _get(row, "reason")
    stamps = [f"{d} {t or '00:00:00'}" for d, t in _DATE_RE.findall(reason)]
    return max(stamps) if stamps else ""


def _is_non_compliant(row) -> bool:
    result = _get(row, "result").strip().lower()
    return "fail" in result or "partial" in result


def dedupe_compliance_rows(rows):
    """Return rows with exactly one row per Ticket ID (see module docstring)."""
    rows = list(rows)
    order: list[str] = []
    groups: dict[str, list[tuple[int, object]]] = {}
    passthrough: dict[int, object] = {}  # rows without a ticket id are kept as-is

    for idx, row in enumerate(rows):
        k = _key(row)
        if not k:
            passthrough[idx] = row
            order.append(f"__blank_{idx}")
            continue
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append((idx, row))

    result = []
    for k in order:
        if k.startswith("__blank_"):
            result.append(passthrough[int(k[len("__blank_"):])])
            continue
        candidates = groups[k]
        non_compliant = [c for c in candidates if _is_non_compliant(c[1])]
        pool = non_compliant or candidates
        # max() on (timestamp, original index): latest email wins, later row breaks ties
        _, winner = max(pool, key=lambda c: (_email_timestamp(c[1]), c[0]))
        result.append(winner)

    removed = len(rows) - len(result)
    if removed:
        log.info("Removed %d duplicate compliance row(s) (one row per ticket kept)", removed)
    return result


def dedupe_analysis_rows(rows):
    """Drop exact duplicate analysis rows, keeping the first occurrence and order."""
    seen = set()
    result = []
    for row in rows:
        data = row if isinstance(row, dict) else vars(row)
        sig = tuple(sorted((k, str(v)) for k, v in data.items()))
        if sig in seen:
            continue
        seen.add(sig)
        result.append(row)
    removed = len(rows) - len(result)
    if removed:
        log.info("Removed %d duplicate analysis row(s)", removed)
    return result


def drop_tickets(rows, ticket_keys):
    """Return rows whose ticket id is NOT in ticket_keys (used before a retry)."""
    drop = {k.strip().upper() for k in ticket_keys}
    return [r for r in rows if _key(r) not in drop]
