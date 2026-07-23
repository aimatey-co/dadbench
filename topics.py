"""Topic lists for dad-joke RL. Concrete, everyday, rubric-friendly subjects.

EVAL_TOPICS are held out — never trained on — so post-training scores on them
measure generalization, not memorization.
"""

TRAIN_TOPICS = [
    # food & drink
    "cheese", "bread", "pizza", "eggs", "bananas", "pancakes", "soup",
    "pickles", "spaghetti", "tacos", "salad", "butter", "cereal", "tea",
    "sandwiches", "grapes", "corn", "potatoes", "honey", "milk", "cookies",
    "bacon", "lemons", "mushrooms", "tomatoes", "ice cream", "popcorn",
    # animals
    "dogs", "cats", "cows", "chickens", "fish", "bees", "horses", "ducks",
    "penguins", "owls", "frogs", "sharks", "elephants", "kangaroos",
    "squirrels", "rabbits", "turtles", "spiders", "ants", "whales", "goats",
    "snails", "crabs", "bats", "moose", "llamas", "hamsters",
    # household objects
    "vacuum cleaners", "ladders", "lawnmowers", "refrigerators", "couches",
    "doors", "windows", "clocks", "mirrors", "toasters", "umbrellas",
    "scissors", "brooms", "pillows", "blankets", "candles", "keys",
    "washing machines", "light bulbs", "staplers", "batteries", "socks",
    "shoes", "hats", "belts", "wallets", "toothbrushes", "towels",
    # daily life & places
    "grocery stores", "haircuts", "traffic lights", "elevators", "gardening",
    "fishing", "camping", "golf", "bowling", "swimming pools", "libraries",
    "post offices", "dentists", "barbecues", "birthday parties", "laundry",
    "naps", "alarm clocks", "homework", "road trips", "picnics", "garages",
    # nature & weather
    "rain", "snow", "clouds", "the moon", "the beach", "mountains", "trees",
    "flowers", "pumpkins", "autumn leaves", "thunderstorms", "rainbows",
    "volcanoes", "rivers", "gardens", "rocks",
    # tools & vehicles
    "hammers", "screwdrivers", "bicycles", "tractors", "trains", "boats",
    "trucks", "skateboards", "wheelbarrows", "shovels",
    # obscure/technical — no canon exists, forces original composition
    "ergodic theory", "homological algebra", "epigenetic methylation",
    "quantum chromodynamics", "deconstructionism", "phenomenology",
    "modal realism", "semiconductor lithography", "the taxonomy of mosses",
    "screw thread standards", "Sumerian cuneiform accounting",
    "the Treaty of Tordesillas", "holographic will probate",
    "phlogiston theory", "tax depreciation schedules", "Bayesian priors",
]

EVAL_TOPICS = [
    "coffee", "wifi routers", "octopuses", "calendars", "escalators",
    "avocados", "giraffes", "printers", "seagulls", "mattresses",
    "garden hoses", "mailboxes",
    # held-out obscure: measures composition where no canon exists
    "non-Newtonian fluids", "solipsism", "actuarial life tables",
    "maritime salvage law",
]

assert not set(TRAIN_TOPICS) & set(EVAL_TOPICS), "train/eval overlap!"

# Certified-great classics used ONLY as ranking anchors in the reward —
# never as training data. Policy jokes are rewarded for out-ranking these.
CANON_ANCHORS = [
    "Why don't skeletons fight each other? They don't have the guts.",
    "Why did the coffee file a police report? It got mugged.",
    "I used to be afraid of calendars, but then I realized their days are numbered.",
    "How many tickles does it take to make an octopus laugh? Ten-tickles.",
    "What do you call a fake noodle? An impasta.",
    "I'm reading a book about anti-gravity. It's impossible to put down.",
    "Why did the scarecrow win an award? He was outstanding in his field.",
    "I only know 25 letters of the alphabet. I don't know y.",
]
