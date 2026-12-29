"""The assistant's token sensors: which totals of the bridge's GET /usage each one shows (no HA imports, so it
can be tested alone)"""

USAGE_PATH = "/usage"
# slug is the end of the entity id, the total has none: sensor.assistant_tokens, sensor.assistant_tokens_telegram
SERIES = [
    {"group": "total", "key": None, "slug": "", "label": ""},
    {"group": "source", "key": "assist", "slug": "assist", "label": "Assist"},
    {"group": "source", "key": "voice", "slug": "voice", "label": "Voice"},
    {"group": "source", "key": "telegram", "slug": "telegram", "label": "Telegram"},
    {"group": "source", "key": "report", "slug": "report", "label": "Weekly report"},
    {"group": "person", "key": "owner", "slug": "owner", "label": "Owner"},
    {"group": "person", "key": "partner", "slug": "partner", "label": "Partner"},
    {"group": "person", "key": "home", "slug": "home", "label": "Household"},
    {"group": "person", "key": "guest", "slug": "guest", "label": "Guest"},
] + [
    # each person with each source, for the Assistant chart's person and source pickers (e.g. owner_voice)
    {"group": "cell", "key": f"{person}_{source}", "slug": f"{person}_{source}", "label": f"{plabel} {slabel}"}
    for person, plabel in (("owner", "Owner"), ("partner", "Partner"), ("home", "Household"), ("guest", "Guest"))
    for source, slabel in (("voice", "Voice"), ("assist", "Assist"), ("telegram", "Telegram"))
]


def value(totals, group, key, field):
    counts = totals.get(group, {}) if key is None else totals.get(group, {}).get(key, {})
    return counts.get(field, 0)
