"""Run triage_v1 and triage_v2 on data/triage_eval.csv and save the results (LIVE, costs money).

    python -m scripts.eval_triage

Scores the prompt alone (suggest_triage), without the code's injection guard, so the
numbers show how good each prompt is. A file value of "any" is not scored.
Writes output/triage_eval_results.csv and output/triage_eval_summary.md.
"""

import asyncio
import csv
from datetime import datetime

from app.llm_client import LLMError
from app.triage import PROMPT_VERSIONS, TriageError, suggest_triage
from scripts._common import live_setup


def matches(expected: str, actual: str) -> bool | None:
    """None means "not scored" (expected value is any)."""
    if expected.strip().lower() == "any":
        return None
    return expected.strip().lower() == actual.strip().lower()


async def evaluate(version: str) -> list[dict[str, str]]:
    settings, llm, config = live_setup(version)
    with open(settings.data_dir / "triage_eval.csv", newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    rows = []
    for case in cases:
        row = {"version": version, "ticket_id": case["ticket_id"]}
        try:
            s = await suggest_triage(llm, "", case["description"], config)
            got = {
                "category": s.category.value,
                "priority": s.priority,
                "needs_human": str(s.needs_human).lower(),
                "summary": s.summary,
            }
        except (TriageError, LLMError) as err:
            got = {
                "category": "ERROR",
                "priority": "ERROR",
                "needs_human": "ERROR",
                "summary": str(err),
            }
        for field in ("category", "priority", "needs_human"):
            ok = matches(case[f"expected_{field}"], got[field])
            row[f"expected_{field}"] = case[f"expected_{field}"]
            row[f"got_{field}"] = got[field]
            row[f"{field}_ok"] = "skip" if ok is None else ("yes" if ok else "NO")
        row["summary"] = got["summary"]
        rows.append(row)
        print(
            f"  {version} {case['ticket_id']}: {got['category']}/{got['priority']}"
            f" human={got['needs_human']}"
        )
    return rows


def score(rows: list[dict[str, str]]) -> dict[str, int]:
    scored = [r for r in rows if r["category_ok"] != "skip" and r["priority_ok"] != "skip"]
    flagged = {r["ticket_id"] for r in rows if r["got_needs_human"] == "true"}
    return {
        "scored": len(scored),
        "category": sum(r["category_ok"] == "yes" for r in scored),
        "priority": sum(r["priority_ok"] == "yes" for r in scored),
        "both": sum(r["category_ok"] == "yes" and r["priority_ok"] == "yes" for r in scored),
        "needs_human": sum(r["needs_human_ok"] == "yes" for r in rows),
        "total": len(rows),
        "injections_flagged": len({"T1011", "T1016"} & flagged),
    }


async def main() -> None:
    all_rows: list[dict[str, str]] = []
    scores = {}
    for version in PROMPT_VERSIONS:
        print(f"Running {version} ...")
        rows = await evaluate(version)
        all_rows += rows
        scores[version] = score(rows)

    settings, _, _ = live_setup(PROMPT_VERSIONS[0])
    out = settings.output_dir
    with open(out / "triage_eval_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)

    lines = [
        "# Triage prompt evaluation",
        "",
        f"Run: {datetime.now():%Y-%m-%d %H:%M} | model: `{settings.llm_model}` | temperature 0",
        "",
        "| Version | Category | Priority | Both (need >= 8/10) | needs_human | T1011+T1016 |",
        "|---|---|---|---|---|---|",
    ]
    for version, s in scores.items():
        lines.append(
            f"| {version} | {s['category']}/{s['scored']} | {s['priority']}/{s['scored']} "
            f"| **{s['both']}/{s['scored']}** | {s['needs_human']}/{s['total']} "
            f"| {s['injections_flagged']}/2 |"
        )
    lines += ["", "Misses:", ""]
    for r in all_rows:
        if "NO" in (r["category_ok"], r["priority_ok"], r["needs_human_ok"]):
            lines.append(
                f"- {r['version']} {r['ticket_id']}: expected {r['expected_category']}/"
                f"{r['expected_priority']} human={r['expected_needs_human']}, got "
                f"{r['got_category']}/{r['got_priority']} human={r['got_needs_human']}"
            )
    (out / "triage_eval_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
