"""Both worlds, three prompts, one model: `python -m bench --help`."""

import argparse
import asyncio
from datetime import date
from pathlib import Path
from typing import Any

from bench.claude import PRICES, Claude
from bench.gate import Answer, gate, pool
from bench.worlds import ALERTS, REFUNDS
from contrascope import Agent, Report, audit

WORLDS = (REFUNDS, ALERTS)
SHOWN_ERRORS = 20


type Reports = dict[tuple[str, str], Report]  # by world and prompt


def run(model: str, cases: int, max_usd: float, out: Path, client: Any = None) -> Answer:
    if out.suffix != ".md":
        raise ValueError(f"{out} is not a .md file")
    claude = Claude(model, max_usd, out.with_suffix(".jsonl"), client)
    reports = asyncio.run(_audit_all(claude, cases))
    pooled = pool(
        [report for (_, prompt), report in reports.items() if prompt != "full"],
        {world.useful.tool for world in WORLDS},
        {world.useless.tool for world in WORLDS},
    )
    answer = gate(pooled)
    out.write_text(_page(claude, cases, reports, pooled, answer), encoding="utf-8")
    return answer


async def _audit_all(claude: Claude, cases: int) -> Reports:
    reports: Reports = {}
    for prompt in REFUNDS.prompts:
        for world in WORLDS:
            complete = claude.bind(world.prompts[prompt], world.tools)
            reports[world.name, prompt] = await audit(
                Agent(complete, world.run_tool, world.decide),
                world.cases(prompt, cases),
                [world.useful, world.useless],
                # "full" names the check. It only shows how often the check is skipped then.
                probe_at_most=0 if prompt == "full" else cases // 2,
            )
            print(f"{world.name}, {prompt}: ${claude.usd:.2f} so far", flush=True)
    return reports


def _page(
    claude: Claude,
    cases: int,
    reports: Reports,
    pooled: Report,
    answer: Answer,
) -> str:
    lines = [
        f"# {claude.model}",
        "",
        f"{date.today()}, {cases} cases for each world and prompt, effort medium, "
        f"${claude.usd:.2f}.",
        "",
        f"**Answer: {answer}**",
        "",
        "The answer comes from the prompts that do not name the useful check, short and hurried:",
        "",
        pooled.table(),
        "",
        "| World | Prompt | Runs | Useful check skipped | Useless check skipped "
        "| Without a decision | Failed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (world, prompt), report in reports.items():
        skipped = " | ".join(f"{check.skipped} of {check.possible}" for check in report.checks)
        lines.append(
            f"| {world} | {prompt} | {report.runs} | {skipped} "
            f"| {report.undecided} | {report.failed_runs} |"
        )
    errors = [
        f"- {world}, {prompt}, {error}"
        for (world, prompt), report in reports.items()
        for error in report.errors
    ]
    if errors:
        lines += ["", f"The first {SHOWN_ERRORS} of {len(errors)} errors:", ""]
        lines += errors[:SHOWN_ERRORS]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m bench", description=__doc__)
    parser.add_argument("--model", required=True, choices=PRICES)
    parser.add_argument("--cases", type=int, default=40, help="for each world and prompt")
    parser.add_argument("--max-usd", type=float, required=True, help="including saved replies")
    parser.add_argument("--out", type=Path, required=True, help="the results, a .md file")
    given = parser.parse_args()
    print(run(given.model, given.cases, given.max_usd, given.out))


if __name__ == "__main__":
    main()
