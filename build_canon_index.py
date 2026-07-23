"""Build the fame-weighted canon index: dad jokes from N independent sources.

Fame(candidate) = number of distinct sources containing a lexical match.
Run: python build_canon_index.py
"""

import json
import pathlib
import re
import time
import urllib.request

UA = {"User-Agent": "DadBench research index builder (contact: akgrenier)"}


def fetch_json(url, headers=None, timeout=60):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def src_icanhazdadjoke():
    jokes, page = [], 1
    while page <= 30:
        data = fetch_json(f"https://icanhazdadjoke.com/search?limit=30&page={page}",
                          {"Accept": "application/json"})
        jokes += [r["joke"] for r in data["results"]]
        if page >= data["total_pages"]:
            break
        page += 1
    return jokes


def src_reddit_dadjokes():
    jokes, after = [], None
    for _ in range(10):  # ~1000 top-of-all-time posts
        url = "https://www.reddit.com/r/dadjokes/top.json?t=all&limit=100"
        if after:
            url += f"&after={after}"
        data = fetch_json(url)
        for c in data["data"]["children"]:
            p = c["data"]
            text = (p.get("title", "") + " " + (p.get("selftext", "") or "")).strip()
            if 20 < len(text) < 400:
                jokes.append(text)
        after = data["data"].get("after")
        if not after:
            break
        time.sleep(1)
    return jokes


def src_official_joke_api():
    data = fetch_json("https://raw.githubusercontent.com/15Dkatz/official_joke_api/master/jokes/index.json")
    return [f"{j.get('setup','')} {j.get('punchline','')}".strip() for j in data]


def src_fatherhood_gov():
    # dadjokes dataset mirror commonly used in joke apps
    data = fetch_json("https://raw.githubusercontent.com/KiaFathi/tambalAPI/master/kiaJokes.json")
    return [j for j in data if isinstance(j, str) and 20 < len(j) < 400]


def src_joke_dataset():
    data = fetch_json("https://raw.githubusercontent.com/taivop/joke-dataset/master/reddit_jokes.json")
    out = []
    for j in data:
        text = f"{j.get('title','')} {j.get('body','')}".strip()
        if 20 < len(text) < 300 and j.get("score", 0) > 500:
            out.append(text)
    return out


SOURCES = {
    "icanhazdadjoke": src_icanhazdadjoke,
    "reddit_dadjokes_top": src_reddit_dadjokes,
    "official_joke_api": src_official_joke_api,
    "tambal_kia": src_fatherhood_gov,
    "taivop_reddit_high": src_joke_dataset,
}


def grams(text):
    w = re.findall(r"[a-z']+", text.lower())
    return [tuple(w[i:i + 3]) for i in range(len(w) - 2)]


def main():
    index = []
    for name, fn in SOURCES.items():
        try:
            jokes = fn()
            for j in jokes:
                g = grams(j)
                if g:
                    index.append({"source": name, "joke": j, "grams": [list(t) for t in g]})
            print(f"  {name}: {len(jokes)} jokes")
        except Exception as e:
            print(f"  {name}: FAILED ({str(e)[:80]})")
    pathlib.Path("results").mkdir(exist_ok=True)
    json.dump(index, open("results/canon_index.json", "w"))
    srcs = {r["source"] for r in index}
    print(f"\nindex built: {len(index)} entries across {len(srcs)} sources")


if __name__ == "__main__":
    main()
