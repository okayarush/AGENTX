"""Export every number and event the film shows, straight from the repo's own code.

    python3 -B video/capture/export_data.py

Writes video/data/{runs,metrics,catalogue}.json. Compositions read only these files
and the capture output, so nothing technical is typed into the film by hand.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "demo_ui"), str(ROOT), str(ROOT / "DATA")]

import evaluate  # noqa: E402
import search as local_search  # noqa: E402
import telemetry  # noqa: E402
import trap_test  # noqa: E402
from agent import Agent  # noqa: E402

OUT = ROOT / "video" / "data"
ACT4 = "Find me black Loomsy sneakers size 9, no wait, white, under three thousand for my brother"
# The five suites the project reports in ARCHITECTURE.md.
SELECTED_SUITES = ["mid_reversal", "end_reversal", "negation_override", "late_constraint", "hinglish_stress"]


def make_agent(tools):
    return Agent(tools, max_wasted_searches=2, commit_mode="conservative", backend="local")


def baseline_run(words):
    """BaselineAgent on the same words, noting after which word each search ran."""
    tools = evaluate.Tools()
    agent = evaluate.BaselineAgent(tools)
    agent.start("film")
    during = []
    for i, word in enumerate(words, 1):
        before = tools.searches
        agent.observe(word)
        during += [i] * (tools.searches - before)
    final = agent.finish()
    return {"final_id": final, "searches": tools.searches, "searches_during_words": during}


def export_runs():
    _, by_id = telemetry.load_catalogue_topology()
    store = telemetry.SessionStore(by_id)
    heroes = {h["id"]: h for h in telemetry.load_scenarios()["heroes"]}
    specs = [
        ("intelligence", "dev-0001", heroes["dev-0001"]["words"], heroes["dev-0001"]["target"]),
        ("truth", "custom-act4", ACT4.split(), None),
        ("timing", "dev-0199", heroes["dev-0199"]["words"], heroes["dev-0199"]["target"]),
    ]
    runs = {}
    for key, request_id, words, target in specs:
        session = store.create(request_id, 2, target)
        steps = [session.step(w) for w in words]
        finish = session.finish(full_words=words, target_id=target)
        ids = {i for s in steps for i in s["candidate_ids"]} | {finish["final_id"]}
        ids |= {finish["baseline"]["final_id"]} - {None}
        runs[key] = {
            "request_id": request_id,
            "words": words,
            "target": target,
            "steps": steps,
            "finish": finish,
            "baseline": baseline_run(words),
            "products": {i: {k: by_id[i][k] for k in ("product_id", "title", "brand", "category", "colour", "size", "price")} for i in ids},
        }
    return runs


def export_metrics():
    with (ROOT / "DATA" / "dev.jsonl").open(encoding="utf-8") as fh:
        requests = [json.loads(line) for line in fh if line.strip()]
    ours, _ = evaluate.run(make_agent, requests)
    base, _ = evaluate.run(evaluate.BaselineAgent, requests)

    searched_early = 0
    for req in requests:
        tools = evaluate.Tools()
        agent = make_agent(tools)
        agent.start(req["id"])
        first = None
        for i, word in enumerate(req["words"], 1):
            agent.observe(word)
            if first is None and tools.searches:
                first = i
        searched_early += bool(first and first < len(req["words"]))

    suites = trap_test.build_all_suites(requests, local_search.load_catalogue(), random.Random(42))
    selected = []
    for name in SELECTED_SUITES:
        results, _ = evaluate.run(make_agent, suites[name])
        s = evaluate.summarise(results)
        selected.append({"suite": name, "n": s["requests"], "accuracy": s["accuracy"], "wrong_commits": s["wrong_commits"]})

    return {
        "dataset": "dev.jsonl",
        "ours": evaluate.summarise(ours),
        "baseline": evaluate.summarise(base),
        "searched_before_last_word": searched_early,
        "selected_suites": selected,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    topology, _ = telemetry.load_catalogue_topology()
    payloads = {
        "runs": export_runs(),
        "metrics": export_metrics(),
        "catalogue": [{"id": i["id"], "x": i["x"], "y": i["y"]} for i in topology["items"]],
    }
    for name, data in payloads.items():
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    m = payloads["metrics"]
    print(json.dumps({k: m[k] for k in ("ours", "baseline", "searched_before_last_word", "selected_suites")}, indent=1))
    for key, run in payloads["runs"].items():
        f = run["finish"]
        print(key, len(run["words"]), "words · final", f["final_id"], "· early", f["early_words"], "· searches", f["searches_used"], "· baseline", run["baseline"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
