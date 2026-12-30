"""Makes past_bids.csv: 600 mock bids from the company's "past". Nothing here is real.

The hidden rule: similar projects help, a high margin (a high price) hurts, a partner
hurts a little, and larger contracts are harder. Some luck is added, as in real life.
"""

import csv
import math
import random
from pathlib import Path

random.seed(7)
FIELDS = {"AI": 0.5, "Data": 0.4, "Software": 0.2, "Cloud": 0.0, "Cybersecurity": -0.5}

with (Path(__file__).parent / "past_bids.csv").open("w", newline="") as file:
    out = csv.writer(file)
    out.writerow(["field", "value_millions", "similar_projects", "margin_pct", "partner", "won"])
    for _ in range(600):
        field, value, similar = random.choice(list(FIELDS)), round(random.uniform(0.5, 8), 1), random.randint(0, 4)
        margin, partner = round(random.uniform(5, 40), 1), int(random.random() < 0.3)
        score = FIELDS[field] - 0.6 + 0.7 * similar - 0.05 * (margin - 15) - 0.4 * partner - 0.12 * value
        out.writerow([field, value, similar, margin, partner, int(random.random() < 1 / (1 + math.exp(-score)))])
