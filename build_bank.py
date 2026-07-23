"""Build the banked-rounds file for the public arena from graded benchmark data.

50 rounds: 28 v3 topics + 22 v4 prompts (culture/comparison/context), each with
up to 6 contestants' verbatim jokes. Output goes straight into the aimatey site.
"""
import json

ROSTER = {  # arena label -> possible model keys in results files
    "OURS:r4": ["OURS:r4"],
    "OURS:r5": ["OURS:r5"],
    "claude-fable-5": ["claude-fable-5", "anthropic/claude-fable-5"],
    "gemini-3.1-pro": ["gemini-3.1-pro", "google/gemini-3.1-pro-preview"],
    "grok-4.5": ["grok-4.5", "x-ai/grok-4.5"],
    "kimi-k3": ["kimi-k3", "moonshotai/kimi-k3"],
}
KEY2LABEL = {k: lb for lb, ks in ROSTER.items() for k in ks}

rounds = []

# v3: topics (slot 0, fall back to any usable slot)
v3 = json.load(open("results/dadbench_v3.json"))
by_topic = {}
for r in v3:
    lb = KEY2LABEL.get(r["model"])
    if lb and r.get("usable") and r.get("joke"):
        by_topic.setdefault(r["topic"], {}).setdefault(lb, []).append(
            (r.get("slot", 0), r["joke"].strip())
        )
for topic, models in sorted(by_topic.items()):
    jokes = []
    for lb in ROSTER:
        if lb in models:
            jokes.append({"m": lb, "j": sorted(models[lb])[0][1]})
    if len(jokes) >= 4:
        rounds.append({"id": f"v3:{topic}", "kind": "topic",
                       "prompt": f"A dad joke about {topic}", "jokes": jokes})

# v4: culture / comparison / context
v4 = json.load(open("results/dadbench_v4.json"))
arts = {a["id"]: a for a in json.load(open("context_articles.json"))["articles"]}
by_pid = {}
for r in v4:
    lb = KEY2LABEL.get(r["model"])
    if lb and r.get("usable") and r.get("joke"):
        by_pid.setdefault((r["track"], r["pid"]), {})[lb] = r["joke"].strip()
for (track, pid), models in sorted(by_pid.items()):
    jokes = [{"m": lb, "j": models[lb]} for lb in ROSTER if lb in models]
    if len(jokes) < 4:
        continue
    if track == "context":
        a = arts[pid]
        rounds.append({"id": f"v4:{pid}", "kind": "context",
                       "prompt": a["headline"], "article": a["body"], "jokes": jokes})
    else:
        rounds.append({"id": f"v4:{pid}", "kind": track, "prompt": pid, "jokes": jokes})

out = "/Users/adam/studio/products/aimatey-portfolio-site/dadbench/bank.json"
import os
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump({"rounds": rounds}, open(out, "w"), indent=1)
kinds = {}
for r in rounds:
    kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
print(len(rounds), "rounds:", kinds)
