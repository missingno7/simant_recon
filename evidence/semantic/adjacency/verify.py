#!/usr/bin/env python3
"""Verify adjacency classification coverage and repository citations."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs" / "data-adjacency.md"
DATA = ROOT / "evidence" / "semantic" / "adjacency" / "classification.json"
CATEGORIES = {
    "essential_behavior",
    "serialization",
    "presentation",
    "historical_artifact",
    "original_bug",
    "unresolved",
    "irrelevant",
}
REACH = {"yes", "no", "conditional", "unknown"}


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    if not DOC.is_file() or not DATA.is_file():
        fail("required catalogue or classification file is missing")
    doc_lines = DOC.read_text(encoding="utf-8").splitlines()
    headings: dict[str, int] = {}
    for line_no, line in enumerate(doc_lines, 1):
        match = re.match(r"^### ([A-Z]\d\d)\b", line)
        if match:
            ident = match.group(1)
            if ident in headings:
                fail(f"duplicate finding heading {ident}")
            headings[ident] = line_no

    payload = json.loads(DATA.read_text(encoding="utf-8"))
    if payload.get("schema") != "simant-adjacency-classification-v1":
        fail("unexpected classification schema")
    findings = payload.get("findings")
    if not isinstance(findings, list):
        fail("findings must be a list")
    ids = [row.get("id") for row in findings if isinstance(row, dict)]
    counts = Counter(ids)
    duplicates = sorted(ident for ident, count in counts.items() if count != 1)
    missing = sorted(set(headings) - set(ids))
    unknown = sorted(set(ids) - set(headings))
    if duplicates or missing or unknown:
        fail(f"coverage mismatch; duplicates={duplicates}, missing={missing}, unknown={unknown}")

    errors: list[str] = []
    for row in findings:
        ident = row["id"]
        category = row.get("category")
        if category not in CATEGORIES:
            errors.append(f"{ident}: invalid category {category!r}")
        secondary = row.get("secondary")
        if not isinstance(secondary, list) or any(x not in CATEGORIES for x in secondary):
            errors.append(f"{ident}: secondary must contain valid categories")
        if category in secondary:
            errors.append(f"{ident}: primary category is repeated in secondary")
        reached = row.get("reached_in_play")
        if not isinstance(reached, dict) or reached.get("status") not in REACH or not reached.get("basis"):
            errors.append(f"{ident}: reached_in_play needs status and evidence basis")
        for field in ("effect", "reimplementation_need"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"{ident}: missing {field}")
        if category == "original_bug":
            decision = row.get("original_bug_decision")
            if not isinstance(decision, dict) or not decision.get("recommendation") or not decision.get("tradeoff"):
                errors.append(f"{ident}: original bug needs an owner recommendation and trade-off")

        citations = row.get("evidence")
        if not isinstance(citations, list) or not citations:
            errors.append(f"{ident}: no evidence citations")
        else:
            for citation in citations:
                path_text = citation.get("path") if isinstance(citation, dict) else None
                span = citation.get("lines") if isinstance(citation, dict) else None
                if not path_text or not isinstance(span, list) or len(span) != 2:
                    errors.append(f"{ident}: malformed evidence citation")
                    continue
                target = (ROOT / path_text).resolve()
                if not target.is_file():
                    errors.append(f"{ident}: cited file does not exist: {path_text}")
                    continue
                source_lines = target.read_text(encoding="utf-8").splitlines()
                start, end = span
                if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > len(source_lines):
                    errors.append(f"{ident}: cited line span is outside {path_text}: {span}")
                    continue
                if path_text == "docs/data-adjacency.md":
                    if citation.get("anchor") != ident or not source_lines[start - 1].startswith(f"### {ident} "):
                        errors.append(f"{ident}: catalogue citation does not start at its heading")
                    next_heading = next(
                        (n for n in range(start, len(source_lines)) if re.match(r"^#{2,3} ", source_lines[n])),
                        len(source_lines),
                    )
                    if end > next_heading:
                        errors.append(f"{ident}: catalogue citation extends past the finding section")

        for artifact in row.get("related_artifacts", []):
            if not isinstance(artifact, str) or not (ROOT / artifact).resolve().is_file():
                errors.append(f"{ident}: related evidence file does not exist: {artifact}")

    if errors:
        fail("\n".join(errors))
    totals = Counter(row["category"] for row in findings)
    summary = ", ".join(f"{name}={totals[name]}" for name in sorted(totals))
    print(f"PASS: {len(findings)} findings classified exactly once; citations and lines exist; {summary}")


if __name__ == "__main__":
    main()
