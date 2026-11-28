"""Evaluation runner with configurable search budget and commit policy.

Wraps ``DATA/evaluate.py`` without modifying any file inside ``DATA/``.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "DATA"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(DATA_DIR))

import evaluate  # noqa: E402
from agent import Agent  # noqa: E402


def make_agent_class(
    max_wasted_searches: int, commit_mode: str, backend: str
):
    """Create a configured ``Agent`` subclass compatible with ``evaluate.run``."""

    class ConfiguredAgent(Agent):
        def __init__(self, tools):
            super().__init__(
                tools,
                max_wasted_searches=max_wasted_searches,
                commit_mode=commit_mode,
                backend=backend,
            )

    return ConfiguredAgent


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Evaluate Anticipatory Commerce Agent on dev.jsonl."
    )
    ap.add_argument("--data", default=str(DATA_DIR / "dev.jsonl"))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--log", default=str(ROOT / "outputs" / "dev_results.jsonl"))
    ap.add_argument(
        "--max-wasted-searches",
        type=int,
        default=2,
        help="Hard cap on wasted searches per request (searches beyond the first).",
    )
    ap.add_argument(
        "--commit-mode",
        choices=("conservative", "balanced"),
        default="conservative",
    )
    ap.add_argument(
        "--backend",
        choices=("auto", "local", "rezolve"),
        default="auto",
    )
    args = ap.parse_args()

    with Path(args.data).open(encoding="utf-8") as fh:
        requests = [json.loads(line) for line in fh if line.strip()]
    if args.limit:
        requests = requests[: args.limit]

    agent_cls = make_agent_class(
        args.max_wasted_searches, args.commit_mode, args.backend
    )
    results, per_word = evaluate.run(agent_cls, requests)
    base_results, _ = evaluate.run(evaluate.BaselineAgent, requests)

    s = evaluate.summarise(results)
    base = evaluate.summarise(base_results)
    max_wasted_obs = max(r["wasted"] for r in results) if results else 0

    print(
        f"Agent (mode={args.commit_mode}, max_wasted={args.max_wasted_searches}, backend={args.backend})"
    )
    print(f"requests            {s['requests']}   ({Path(args.data).name})")
    print(f"accuracy            {s['accuracy']:.3f}   (baseline {base['accuracy']:.3f})")
    print(
        f"wrong commits       {s['wrong_commits']} in {s['requests_with_wrong_commit']} requests"
    )
    oracle = (
        f", best possible {s['oracle_share']:.1%}"
        if s["oracle_share"] is not None
        else ""
    )
    print(
        f"earliness           {s['early_words']:.2f} words before end ({s['early_share']:.1%}{oracle})"
    )
    print(
        f"searches/request    {s['searches']:.2f}   (wasted {s['wasted']:.2f}, max_wasted_obs={max_wasted_obs})"
    )
    ms = sorted(per_word)
    print(
        f"latency             {1000 * statistics.mean(ms):.3f} ms/word, "
        f"p95 {1000 * ms[int(0.95 * (len(ms) - 1))]:.3f} ms"
    )
    print(f"SCORE               {s['score']:.1f}   (baseline {base['score']:.1f})")

    tags = sorted({t for r in results for t in r["tags"]}) + ["plain"]
    print("\nby tag              n    accuracy  wrong  earliness  score")
    for tag in tags:
        rows = [
            r
            for r in results
            if (tag in r["tags"]) or (tag == "plain" and not r["tags"])
        ]
        if rows:
            t = evaluate.summarise(rows)
            print(
                f"  {tag:17} {t['requests']:4}    {t['accuracy']:.3f}   "
                f"{t['wrong_commits']:4}    {t['early_share']:6.1%}  {t['score']:6.1f}"
            )

    fa = evaluate.filter_accuracy(results)
    if fa:
        print(f"\nfilter accuracy at final word ({fa[0]} requests):")
        print("  " + "  ".join(f"{k} {v:.3f}" for k, v in fa[1].items()))

    if args.log:
        log_path = Path(args.log)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w", encoding="utf-8") as fh:
            for r in results:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"\nper-request results written to: {log_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
