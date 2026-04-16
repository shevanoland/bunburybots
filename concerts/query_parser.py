import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional

from normalize import _slug


@dataclass
class ParsedQuery:
    kind: str
    city: Optional[str] = None
    state_region: Optional[str] = None
    bucket: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    raw_text: str = ""


TIME_PATTERNS = [
    (re.compile(r"\btoday\b", re.IGNORECASE), lambda today: (today, today)),
    (re.compile(r"\bthis weekend\b", re.IGNORECASE), lambda today: (today, today + timedelta(days=3))),
    (re.compile(r"\bnext weekend\b", re.IGNORECASE), lambda today: (today + timedelta(days=7), today + timedelta(days=10))),
    (re.compile(r"\bnext 30 days\b|\b30 days\b|\bnext month\b", re.IGNORECASE), lambda today: (today, today + timedelta(days=30))),
    (re.compile(r"\bnext 6 months\b|\b6 months\b", re.IGNORECASE), lambda today: (today, today + timedelta(days=180))),
]

CITY_HINT_PREFIXES = ["in ", "near ", "around "]
QUESTION_HINTS = ["what's", "whats", "what is", "anything", "shows", "playing", "local"]


def _extract_time_window(text: str) -> tuple[Optional[date], Optional[date]]:
    today = date.today()
    for pattern, resolver in TIME_PATTERNS:
        if pattern.search(text):
            return resolver(today)
    return today, today + timedelta(days=120)


def _extract_city(text: str, locations: Dict) -> tuple[Optional[str], Optional[str]]:
    lowered = text.lower().strip()

    known_cities: List[tuple[str, Optional[str]]] = []
    home = locations.get("home_base") or {}
    if home.get("city"):
        known_cities.append((home["city"], home.get("state")))
    for item in locations.get("family_friend_cities", []):
        known_cities.append((item["city"], item.get("state")))
    for city in locations.get("home_turf_regions", []):
        known_cities.append((city, None))

    seen = set()
    deduped: List[tuple[str, Optional[str]]] = []
    for city, state in known_cities:
        key = (_slug(city), (state or "").upper())
        if key not in seen:
            deduped.append((city, state))
            seen.add(key)

    for city, state in deduped:
        if _slug(city) in _slug(lowered):
            return city, (state.upper() if state else None)

    for prefix in CITY_HINT_PREFIXES:
        if prefix in lowered:
            fragment = lowered.split(prefix, 1)[1].strip(" ?.!,")
            if fragment:
                fragment = re.split(r"\b(today|this weekend|next weekend|next 30 days|30 days|next month|next 6 months|6 months)\b", fragment, maxsplit=1, flags=re.IGNORECASE)[0].strip(" ?.!,")
                parts = fragment.split(",", 1)
                city = parts[0].strip().title()
                state = parts[1].strip().upper() if len(parts) > 1 else None
                return city, state

    stripped = re.sub(r"\b(anything|what's|whats|what is|shows|playing|local|near|in|around|today|this weekend|next weekend|next 30 days|30 days|next month|next 6 months|6 months)\b", " ", lowered, flags=re.IGNORECASE)
    stripped = re.sub(r"\s+", " ", stripped).strip(" ?.!,")
    if stripped and not re.search(r"\b(start|help|halestorm|psychedelic furs|tom keifer)\b", stripped):
        return stripped.title(), None

    return None, None


def parse_user_query(text: str, locations: Dict) -> ParsedQuery:
    raw_text = text.strip()
    start_date, end_date = _extract_time_window(raw_text)
    lowered = raw_text.lower()

    bucket_map = [
        ("family cities", "family_city"),
        ("family city", "family_city"),
        ("direct flight", "direct_flight"),
        ("direct-flight", "direct_flight"),
        ("road trip", "road_trip"),
        ("road-trip", "road_trip"),
        ("local", "local"),
        ("home", "local"),
    ]
    for phrase, bucket in bucket_map:
        if phrase in lowered:
            return ParsedQuery(
                kind="bucket_search",
                bucket=bucket,
                start_date=start_date,
                end_date=end_date,
                raw_text=raw_text,
            )

    city, state_region = _extract_city(raw_text, locations)
    if city:
        return ParsedQuery(
            kind="location_search",
            city=city,
            state_region=state_region,
            start_date=start_date,
            end_date=end_date,
            raw_text=raw_text,
        )
    return ParsedQuery(kind="band_lookup", raw_text=raw_text)
