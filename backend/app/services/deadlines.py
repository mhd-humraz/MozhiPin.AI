"""Only resolve single unambiguous day expressions, anchored to recording time."""

import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ML = [
    "തിങ്കളാഴ്ച",
    "ചൊവ്വാഴ്ച",
    "ബുധനാഴ്ച",
    "വ്യാഴാഴ്ച",
    "വെള്ളിയാഴ്ച",
    "ശനിയാഴ്ച",
    "ഞായറാഴ്ച",
]
MONTHS = "January February March April May June July August September October November December".lower().split()
pattern = re.compile(
    r"\b(?:day after tomorrow|in [0-9]{1,3} days?|today|tomorrow|next week|next month|(?:next )?(?:"
    + "|".join(DAYS)
    + r")|\d{4}-\d\d-\d\d|\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?|\d{1,2} (?:"
    + "|".join(MONTHS)
    + r") \d{4})\b|മറ്റന്നാൾ|ഇന്ന്|നാളെ|അടുത്ത ആഴ്ച|(?:അടുത്ത )?(?:"
    + "|".join(ML)
    + ")",
    re.IGNORECASE,
)


def deadline(text, recorded_at, zone):
    hits = list(pattern.finditer(text))
    if not hits:
        return None, None
    hit = hits[0]
    # Ignore "after" only inside the exact recognized day-after-tomorrow phrase.
    # Other bounds, alternatives or uncertainty remain unresolved.
    surrounding = text[: hit.start()] + " " + text[hit.end() :]
    if len(hits) != 1 or re.search(
        r"\b(?:maybe|possibly|around|tentative|or|not|except|after|before|approximately|between)\b|അല്ല|അല്ലെങ്കിൽ",
        surrounding,
        re.IGNORECASE,
    ):
        return text, None
    raw = hit.group()
    key = raw.lower()
    start = recorded_at.astimezone(ZoneInfo(zone)).date()
    if key in ("today", "ഇന്ന്", "tomorrow", "നാളെ"):
        return raw, start + timedelta(days=int(key in ("tomorrow", "നാളെ")))
    if key in ("day after tomorrow", "മറ്റന്നാൾ"):
        return raw, start + timedelta(days=2)
    if re.fullmatch(r"in [0-9]{1,3} days?", key):
        return raw, start + timedelta(days=int(key.split()[1]))
    for prefix, days in [("next ", DAYS), ("അടുത്ത ", ML)]:
        day = key.removeprefix(prefix)
        if key.startswith(prefix) and day in days:
            return raw, start + timedelta(
                days=(days.index(day) - start.weekday()) % 7 or 7
            )
    try:
        if len(key.split()) == 3:
            d, m, y = key.split()
            return raw, date(int(y), MONTHS.index(m) + 1, int(d))
        return raw, date.fromisoformat(key)
    except (ValueError, OverflowError):
        return raw, None
