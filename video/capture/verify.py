"""Check every technical claim written into the film against the exported runs.

    python3 -B video/capture/verify.py   (after export_data.py)

Numbers in cards and charts are read from data/*.json directly. This covers the
sentences typed into annotations and narration, which could silently go stale.
"""
import json
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "data"
runs = json.loads((D / "runs.json").read_text())
metrics = json.loads((D / "metrics.json").read_text())
failures, count = [], 0


def check(claim, ok):
    global count
    count += 1
    if not ok:
        failures.append(claim)


def facts(key):
    r = runs[key]
    s = {x["step"]: x for x in r["steps"]}
    return r, s, [x["step"] for x in r["steps"] if x["searched_this_step"]], [(x["step"], x["commit"]) for x in r["steps"] if x["commit"]]


r, s, searches, commits = facts("intelligence")
check("Act 2/3: 18 words", len(r["words"]) == 18)
check("Act 2: baseline runs 5 searches, none during the words", r["baseline"]["searches"] == 5 and not r["baseline"]["searches_during_words"])
check("Act 3: the only search is on word 12", searches == [12] and r["finish"]["searches_used"] == 1)
check("Act 3: word 12 gives 5 candidates", len(s[12]["candidate_ids"]) == 5)
check("Act 3: word 14 narrows 5 to 1 with no new search", len(s[14]["candidate_ids"]) == 1 and not s[14]["searched_this_step"])
check("Act 3: commit on word 16, 2 words early", commits == [(16, "P0086")] and r["finish"]["early_words"] == 2)
for word, slot in ((4, "brand"), (5, "colour"), (8, "category"), (12, "max_price"), (14, "size")):
    check(f"Act 3: {slot} fills on word {word}", slot in s[word]["changed_slots"])

r, s, searches, commits = facts("truth")
check("Act 4: searches on words 7 and 10", searches == [7, 10])
check("Act 4: word 7 holds one black candidate, P0113", s[7]["candidate_ids"] == ["P0113"] and s[7]["slots"]["colour"] == "black" and not s[7]["commit"])
check("Act 4: cue words are 'no wait'", [w.strip(",.") for w in r["words"][7:9]] == ["no", "wait"])
check("Act 4: correction flag set on word 9", s[9]["fuse"]["in_correction"])
check("Act 4: white replaces black on word 10", s[10]["slots"]["colour"] == "white" and any(o["old_val"] == "black" for o in s[10]["overridden_slots"]))
check("Act 4: second search finds P0083", s[10]["candidate_ids"] == ["P0083"])
check("Act 4: only commit is P0083 on word 14 (black never committed)", commits == [(14, "P0083")])
check("Act 4: 2 words early, 16 words", r["finish"]["early_words"] == 2 and len(r["words"]) == 16)

r, s, searches, commits = facts("timing")
check("Act 5: matlab replaces Horavo with Tikkra", s[3]["slots"]["brand"] == "Horavo" and s[4]["word"] == "matlab" and s[5]["slots"]["brand"] == "Tikkra")
check("Act 5: bhura is brown; search on word 9 with 2 candidates", s[9]["slots"]["colour"] == "brown" and searches == [9] and len(s[9]["candidate_ids"]) == 2)
check("Act 5: paanch hazaar = 5000; 2 narrows to 1 on word 11", s[11]["slots"]["max_price"] == 5000 and len(s[11]["candidate_ids"]) == 1)
check("Act 5: commit on 'chahiye', word 13 of 14", commits == [(13, "P1042")] and s[13]["word"] == "chahiye" and len(r["words"]) == 14)
check("Act 5: target matched; baseline picked P1028, wrong", r["finish"]["final_id"] == r["target"] == "P1042" and r["baseline"]["final_id"] == "P1028")
check("Act 5: price within budget", r["products"]["P1042"]["price"] <= 5000)

check("Act 6: development set of 300", metrics["dataset"] == "dev.jsonl" and metrics["ours"]["requests"] == 300)
check("Act 6: 100% accuracy and 0 wrong commits", metrics["ours"]["accuracy"] == 1.0 and metrics["ours"]["wrong_commits"] == 0)
check("Act 6: 273 searched before the last word", metrics["searched_before_last_word"] == 273)
check("Act 6: five suites, 200 requests", len(metrics["selected_suites"]) == 5 and sum(x["n"] for x in metrics["selected_suites"]) == 200)

print(f"{count - len(failures)}/{count} claims verified")
for f in failures:
    print("FAILED:", f)
sys.exit(1 if failures else 0)
