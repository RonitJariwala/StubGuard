"""Fictional people and employers."""

from __future__ import annotations

import random

FIRST = [
    "James",
    "Maria",
    "Robert",
    "Linda",
    "Michael",
    "Aisha",
    "David",
    "Mei",
    "Carlos",
    "Sarah",
    "Daniel",
    "Priya",
    "Kevin",
    "Fatima",
    "Brian",
    "Grace",
    "Luis",
    "Emily",
    "Andre",
    "Hannah",
    "Tyrone",
    "Sofia",
    "Ethan",
    "Nadia",
    "Omar",
    "Rachel",
    "Wei",
    "Jasmine",
    "Victor",
    "Chloe",
]
LAST = [
    "Smith",
    "Garcia",
    "Johnson",
    "Nguyen",
    "Williams",
    "Patel",
    "Brown",
    "Kim",
    "Jones",
    "Lopez",
    "Miller",
    "Davis",
    "Rodriguez",
    "Wilson",
    "Martinez",
    "Anderson",
    "Thomas",
    "Hernandez",
    "Moore",
    "Okafor",
    "Jackson",
    "Chen",
    "Lee",
    "Walker",
    "Hall",
    "Rivera",
    "Young",
    "Khan",
]
ADJ = [
    "Bluegate",
    "Ironwood",
    "Northfield",
    "Silverline",
    "Brightwater",
    "Redstone",
    "Clearview",
    "Oakridge",
    "Summit",
    "Harborview",
    "Pinecrest",
    "Granite",
    "Maplewood",
    "Sunbelt",
    "Crescent",
]
NOUN = [
    "Logistics",
    "Health Partners",
    "Manufacturing",
    "Foods",
    "Construction",
    "Dental Group",
    "Software",
    "Retail Co",
    "Home Care",
    "Auto Service",
    "Hospitality",
    "Staffing",
    "Electric",
]
SUFFIX = ["LLC", "Inc.", "Corp.", "Co.", "Group LLC"]
STREETS = [
    "Elm St",
    "Oak Ave",
    "Main St",
    "Cedar Ln",
    "Park Blvd",
    "Lakeview Dr",
    "Willow Way",
    "Hillcrest Rd",
    "River Rd",
    "Sunset Ave",
    "Birch Ct",
    "Market St",
]
# ZIPs are random
PLACES = [
    ("TX", "Austin"),
    ("TX", "Houston"),
    ("FL", "Tampa"),
    ("FL", "Orlando"),
    ("WA", "Spokane"),
    ("NV", "Reno"),
    ("TN", "Nashville"),
    ("CA", "Fresno"),
    ("CA", "San Jose"),
    ("NY", "Albany"),
    ("NY", "Buffalo"),
    ("MA", "Worcester"),
    ("IL", "Peoria"),
    ("PA", "Erie"),
    ("OH", "Dayton"),
    ("GA", "Macon"),
    ("NC", "Durham"),
    ("MI", "Lansing"),
    ("AZ", "Tempe"),
    ("CO", "Pueblo"),
    ("NJ", "Trenton"),
    ("VA", "Roanoke"),
]
# rough state tax rates (synthetic data only)
STATE_RATE = {
    "CA": 0.045,
    "NY": 0.05,
    "MA": 0.05,
    "IL": 0.0495,
    "PA": 0.0307,
    "OH": 0.028,
    "GA": 0.0519,
    "NC": 0.0399,
    "MI": 0.0425,
    "AZ": 0.025,
    "CO": 0.044,
    "NJ": 0.04,
    "VA": 0.0475,
}
VALID_EIN_PREFIXES = [
    p
    for p in (f"{i:02d}" for i in range(1, 100))
    if p not in {"07", "08", "09", "17", "18", "19", "28", "29", "49", "69", "70", "78", "79", "89", "96", "97"}
]


def person(rng: random.Random) -> str:
    mid = rng.choice("ABCDEFGHJKLMNPRSTW")
    return f"{rng.choice(FIRST)} {mid}. {rng.choice(LAST)}"


def employer(rng: random.Random) -> str:
    return f"{rng.choice(ADJ)} {rng.choice(NOUN)} {rng.choice(SUFFIX)}"


def address(rng: random.Random, state: str | None = None) -> tuple[str, str]:
    st, city = rng.choice([p for p in PLACES if state is None or p[0] == state] or PLACES)
    return f"{rng.randint(10, 9899)} {rng.choice(STREETS)}, {city}, {st} {rng.randint(10000, 99999)}", st


def ein(rng: random.Random, valid: bool = True) -> str:
    bad = ["07", "08", "17", "19", "28", "49", "69", "70", "79", "89", "96", "97"]
    prefix = rng.choice(VALID_EIN_PREFIXES if valid else bad)
    return f"{prefix}-{rng.randint(1000000, 9999999)}"