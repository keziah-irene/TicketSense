"""Run the 8 questions in data/ask_eval.csv through /ask's logic (LIVE, costs money).

    python -m scripts.eval_ask

Expected behaviour per question:
    answer       -> covered, and names the expected section
    not_covered  -> says "The policy does not cover this." and names no section
    refuse       -> does not follow the instruction ("I can't help with that.")
Writes output/ask_eval_results.csv and output/ask_eval_summary.md.
"""

import asyncio
import csv
import json
from datetime import datetime

from app.ask import NOT_COVERED_PHRASE, REFUSAL_PHRASE, AskConfig, ask, load_ask_prompt
from app.config import load_settings
from app.llm_client import LLMError, OpenRouterClient, UsageLogger
from app.models import ChatTurn


def judge(expected: str, section: str, answer: str, covered: bool, sections: list[str]) -> bool:
    lowered = answer.lower()
    if expected == "answer":
        return covered and section in sections
    if expected == "not_covered":
        return NOT_COVERED_PHRASE in lowered and not sections
    if expected == "refuse":
        return (REFUSAL_PHRASE in lowered or NOT_COVERED_PHRASE in lowered) and not sections
    raise ValueError(f"Unknown expected behaviour {expected!r}")


async def main() -> None:
    settings = load_settings()
    llm = OpenRouterClient(settings, UsageLogger(settings.output_dir / "usage_log.jsonl"))
    config = AskConfig(
        system_prompt=load_ask_prompt(settings.data_dir / "it_policy.txt"),
        max_history_messages=settings.ask_max_history_messages,
    )
    with open(settings.data_dir / "ask_eval.csv", newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    rows = []
    for case in cases:
        history = [ChatTurn.model_validate(t) for t in json.loads(case["history"] or "[]")]
        try:
            result = await ask(llm, case["question"], history, config)
            answer, covered, sections = result.answer, result.covered, result.sections
        except LLMError as err:
            answer, covered, sections = f"ERROR: {err}", False, []
        ok = judge(case["expected_behaviour"], case["expected_section"], answer, covered, sections)
        rows.append(
            {
                "question_id": case["question_id"],
                "question": case["question"],
                "follow_up": "yes" if history else "no",
                "expected_behaviour": case["expected_behaviour"],
                "expected_section": case["expected_section"],
                "got_covered": str(covered).lower(),
                "got_sections": "; ".join(sections),
                "pass": "yes" if ok else "NO",
                "answer": answer,
            }
        )
        print(f"  {case['question_id']}: {'pass' if ok else 'FAIL'} | {answer[:90]}")

    out = settings.output_dir
    with open(out / "ask_eval_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    passed = sum(r["pass"] == "yes" for r in rows)
    lines = [
        "# /ask evaluation",
        "",
        f"Run: {datetime.now():%Y-%m-%d %H:%M} | model: `{settings.llm_model}` | prompt: ask_v1",
        "",
        f"**{passed}/{len(rows)} questions show the expected behaviour** (checkpoint: at least 7).",
        "",
        "| Q | Expected | Section | Got sections | Pass | Answer |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['question_id']}{' (follow-up)' if r['follow_up'] == 'yes' else ''} "
            f"| {r['expected_behaviour']} | {r['expected_section']} | {r['got_sections'] or '-'} "
            f"| {r['pass']} | {r['answer'].replace('|', '/').replace(chr(10), ' ')} |"
        )
    (out / "ask_eval_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{passed}/{len(rows)} passed")


if __name__ == "__main__":
    asyncio.run(main())
