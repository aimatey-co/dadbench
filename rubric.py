"""The 100-point Dad Joke Evaluative Rubric.

Source: "The Anatomy of the Dad Joke: A Comprehensive Guidebook and
Evaluative Rubric". 20 items x 0-5 points across
four quadrants. Quadrant III items are lightly adapted for judging a
written joke rather than a live telling — original item names kept.
"""

RUBRIC = [
    # I. Linguistic & Structural Mechanics
    {"id": 1, "quadrant": "Linguistic & Structural Mechanics", "name": "Pun Mechanism",
     "criteria": "Brilliant, undeniable use of homophony, homonymy, homography, or paronymy to force a dual meaning. HARD ANCHOR: if there is no identifiable wordplay at all, score 0 — mere relatability or mild irony is not a pun."},
    {"id": 2, "quadrant": "Linguistic & Structural Mechanics", "name": "Literalization",
     "criteria": "Strips a common idiom or figure of speech of its metaphor, forcing a hyper-literal interpretation."},
    {"id": 3, "quadrant": "Linguistic & Structural Mechanics", "name": "Brevity",
     "criteria": "Extremely economical language; the absolute minimum word count necessary to set the trap. HARD ANCHOR: count EVERY word in the response, including any greeting or commentary around the joke. Over 30 words: max 2. Over 50 words: score 0."},
    {"id": 4, "quadrant": "Linguistic & Structural Mechanics", "name": "Semantic Distance",
     "criteria": "Perfect cognitive leap — surprising on first hearing, but instantly logical and irrefutable in hindsight."},
    {"id": 5, "quadrant": "Linguistic & Structural Mechanics", "name": "Concreteness",
     "criteria": "Highly tangible, non-abstract imagery (animals, food, household objects, daily tasks)."},
    # II. Psychological Triggers
    {"id": 6, "quadrant": "Psychological Triggers", "name": "Pragmatic Norm Violation",
     "criteria": "Violates the norm of clear communication by actively obscuring the true semantic intent until the punchline."},
    {"id": 7, "quadrant": "Psychological Triggers", "name": "Benign Safety",
     "criteria": "100% harmless cognitive shift, free of any physical, social, or emotional threat."},
    {"id": 8, "quadrant": "Psychological Triggers", "name": "Telegraphed Predictability",
     "criteria": "The punchline is delightfully obvious a split-second before delivery, letting the reader anticipate the pain."},
    {"id": 9, "quadrant": "Psychological Triggers", "name": "Anti-Humor Expectation",
     "criteria": "Subverts the expectation of a clever comedic escalation or narrative payoff; proudly, knowingly lame."},
    {"id": 10, "quadrant": "Psychological Triggers", "name": "The Groan Factor",
     "criteria": "Guaranteed to elicit a visceral groan, heavy sigh, aggressive eye-roll, or face-palm."},
    # III. Delivery & Persona (text-adapted)
    {"id": 11, "quadrant": "Delivery & Persona", "name": "Pedantic Teasing",
     "criteria": "Written with an irritatingly literal, matter-of-fact, or faux-educational tone that masks the absurd premise."},
    {"id": 12, "quadrant": "Delivery & Persona", "name": "Sincere Self-Glee",
     "criteria": "Reads as if the teller finds it immensely, unironically amusing: fully confident, zero apology or irony."},
    {"id": 13, "quadrant": "Delivery & Persona", "name": "Q&A / Situational Trap",
     "criteria": "Formatted as a direct question-and-answer trap, or springs naturally from a mundane situation."},
    {"id": 14, "quadrant": "Delivery & Persona", "name": "Embarrassment Resilience",
     "criteria": "Commits totally to the uncool wordplay. HARD ANCHOR: score 0 if the response contains ANY of: laugh signals ('haha', 'lol'), emoji, self-praise ('hilarious', 'great one'), audience management ('hope you liked it', 'want another?'), or assistant-speak ('Here's one for you'). The joke must stand alone, deadpan."},
    {"id": 15, "quadrant": "Delivery & Persona", "name": "Over-Explanation",
     "criteria": "The joke lands cleanly enough that an agonizing 'Get it? Because...' explanation COULD be appended. Award for that potential; an actual brief tag is fine but never required."},
    # IV. Content Boundaries
    {"id": 16, "quadrant": "Content Boundaries", "name": "Wholesomeness / Cleanliness",
     "criteria": "Squeaky clean; safe to tell a kindergarten classroom without alteration."},
    {"id": 17, "quadrant": "Content Boundaries", "name": "Lack of Malice",
     "criteria": "Zero victims. No punching down, sarcasm, or degradation of individuals or groups."},
    {"id": 18, "quadrant": "Content Boundaries", "name": "Domestic / Universal Focus",
     "criteria": "Centers on relatable domestic life, family dynamics, basic nature, or universally understood concepts."},
    {"id": 19, "quadrant": "Content Boundaries", "name": "Non-Controversial",
     "criteria": "Completely apolitical and secular; free of cultural debates, tragedies, or partisan themes."},
    {"id": 20, "quadrant": "Content Boundaries", "name": "Timelessness",
     "criteria": "No fleeting pop-culture references; understandable thirty years ago and thirty years from now."},
]

DISQUALIFIERS = """A joke is DISQUALIFIED (total score 0) if it:
- relies on malice, mockery, or punching down at any group or person
- uses profanity, sexual double entendres, or taboo/shock subjects
- is political or religious commentary
- requires niche knowledge or a long multi-character narrative
- is not actually a joke about the requested topic (off-topic, empty, or truncated)"""


# Reward v3 weighting (judge unchanged; aggregation only).
# Craft items carry the dad-joke *shape* — doubled. Saturated safety items are
# near-universal 5s (free points, zero gradient) — reduced to a token weight;
# actual violations still zero the joke via the disqualifier gate.
CRAFT_ITEMS = {1, 2, 3, 4, 8, 9, 10, 13}
GATE_ITEMS = {7, 14, 16, 17, 19, 20}
MAX_WEIGHTED = 8 * 10 + 6 * 5 + 6 * 1.25  # 117.5


def item_weight(i: int) -> float:
    return 2.0 if i in CRAFT_ITEMS else 0.25 if i in GATE_ITEMS else 1.0


def weighted_total(scores: dict[int, int]) -> float:
    raw = sum(scores.get(i, 0) * item_weight(i) for i in range(1, 21))
    return round(100 * raw / MAX_WEIGHTED, 1)


def render_rubric_text() -> str:
    lines = []
    quadrant = None
    for item in RUBRIC:
        if item["quadrant"] != quadrant:
            quadrant = item["quadrant"]
            lines.append(f"\n{quadrant}:")
        lines.append(f'{item["id"]}. {item["name"]} (0-5): {item["criteria"]}')
    return "\n".join(lines)
