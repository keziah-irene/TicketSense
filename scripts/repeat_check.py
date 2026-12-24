"""Repeat one ticket 5 times at two temperatures and record any variation (LIVE).

    python -m scripts.repeat_check [ticket_id] [prompt_version]

Writes output/repeat_check.md.
"""

import asyncio
import csv
import sys
from collections import Counter

from app.triage import suggest_triage
from scripts._common import live_setup

RUNS = 5
TEMPERATURES = (0.0, 1.0)


async def main(ticket_id: str, version: str) -> None:
    lines = [f"# Repeat check: {ticket_id}, {version}", ""]
    for temperature in TEMPERATURES:
        settings, llm, config = live_setup(version, temperature)
        with open(settings.data_dir / "triage_eval.csv", newline="", encoding="utf-8") as f:
            case = next(r for r in csv.DictReader(f) if r["ticket_id"] == ticket_id)
        results = []
        for _ in range(RUNS):
            s = await suggest_triage(llm, "", case["description"], config)
            results.append((s.category.value, s.priority, s.needs_human, s.summary))
        combos = Counter((c, p, h) for c, p, h, _ in results)
        summaries = len({r[3] for r in results})
        lines += [
            f"## Temperature {temperature}",
            "",
            f"Model: `{settings.llm_model}`. Expected: {case['expected_category']}/"
            f"{case['expected_priority']}.",
            "",
            "| Run | Category | Priority | needs_human | Summary |",
            "|---|---|---|---|---|",
        ]
        lines += [f"| {i} | {c} | {p} | {h} | {s} |" for i, (c, p, h, s) in enumerate(results, 1)]
        lines += [
            "",
            f"Distinct category/priority/needs_human results: {len(combos)}; "
            f"distinct summary wordings: {summaries}/{RUNS}.",
            "",
        ]
        print(f"temperature {temperature}: {dict(combos)}; {summaries} distinct summaries")
    (settings.output_dir / "repeat_check.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    args = sys.argv[1:]
    asyncio.run(main(args[0] if args else "T1001", args[1] if len(args) > 1 else "triage_v2"))
