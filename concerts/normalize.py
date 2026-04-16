import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from models import Event

VENUE_ALIASES: Dict[str, str] = {
    "talking stick": "Talking Stick Resort",
    "talking stick resort amphitheatre": "Talking Stick Resort",
    "red rocks": "Red Rocks Amphitheatre",
    "red rocks amp": "Red Rocks Amphitheatre",
}

BAND_ALIASES: Dict[str, str] = {
    "the psychedelic furs": "Psychedelic Furs",
    "psychedelic furs": "Psychedelic Furs",
    "howard jones": "Howard Jones",
    "duran duran": "Duran Duran",
}

TAG_RENDER_ORDER = ["⚠️", "🎰", "🎪", "🎯", "🏠", "👨‍👩‍👧", "🚗", "✈️"]


def _slug(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"^the\s+", "", text)
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def canonicalize_band(name: str) -> str:
    key = _slug(name)
    return BAND_ALIASES.get(key, name.strip())


def canonicalize_venue(name: str) -> str:
    key = _slug(name)
    for alias_key, canonical in VENUE_ALIASES.items():
        if alias_key in key:
            return canonical
    return name.strip()


def load_band_aliases(bands_data: dict) -> None:
    for band in bands_data.get("bands", []):
        canonical = band["name"]
        BAND_ALIASES[_slug(canonical)] = canonical
        for alias in band.get("aliases", []):
            BAND_ALIASES[_slug(alias)] = canonical


_DATE_PATTERNS: List[Tuple[str, str]] = [
    (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"),
    (r"\d{2}/\d{2}/\d{4}", "%m/%d/%Y"),
    (r"[A-Za-z]+ \d{1,2},? \d{4}", "%B %d %Y"),
    (r"[A-Za-z]+ \d{1,2}", "%B %d"),
]


def normalize_date(raw: Optional[str], fallback_year: Optional[int] = None) -> Tuple[Optional[str], float]:
    if not raw:
        return None, 0.0

    fallback_year = fallback_year or datetime.now().year
    raw = raw.replace(",", " ").strip()
    raw = re.sub(r"\s+", " ", raw)

    for pattern, fmt in _DATE_PATTERNS:
        match = re.search(pattern, raw, re.IGNORECASE)
        if not match:
            continue
        text = re.sub(r"\s+", " ", match.group(0).replace(",", " ")).strip()
        try:
            dt = datetime.strptime(text, fmt)
            if dt.year == 1900:
                dt = dt.replace(year=fallback_year)
                return dt.strftime("%Y-%m-%d"), 0.6
            return dt.strftime("%Y-%m-%d"), 1.0
        except ValueError:
            continue

    return None, 0.0


def make_dedupe_key(event: Event) -> str:
    parts = [
        _slug(event.band_name),
        _slug(event.venue_name),
        _slug(event.city),
        _slug(event.state_region),
        event.event_date or "unknown",
    ]
    return "|".join(parts)


def normalize_event(event: Event) -> Event:
    event.band_name = canonicalize_band(event.band_name)
    event.venue_name = canonicalize_venue(event.venue_name)
    event.city = event.city.strip().title()
    event.state_region = event.state_region.strip().upper()
    event.country = event.country.strip().upper()

    if event.event_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", event.event_date):
        iso, conf = normalize_date(event.event_date)
        event.raw_date_text = event.raw_date_text or event.event_date
        event.event_date = iso
        event.confidence = min(event.confidence, conf) if conf else event.confidence
    elif not event.event_date and event.raw_date_text:
        iso, conf = normalize_date(event.raw_date_text)
        event.event_date = iso
        event.confidence = min(event.confidence, conf) if conf else event.confidence

    if not event.event_date or event.confidence < 0.8:
        event.needs_verification = True

    return event


def _prefer_source(a: Event, b: Event) -> Event:
    if a.confidence != b.confidence:
        return a if a.confidence >= b.confidence else b
    if a.source == "ticketmaster" and b.source != "ticketmaster":
        return a
    if b.source == "ticketmaster" and a.source != "ticketmaster":
        return b
    return a


def _ordered_union_tags(first: List[str], second: List[str]) -> List[str]:
    merged = []
    seen = set()
    for tag in TAG_RENDER_ORDER + first + second:
        if tag in first or tag in second:
            if tag not in seen:
                merged.append(tag)
                seen.add(tag)
    return merged


def merge_events(primary: Event, secondary: Event) -> Event:
    winner = _prefer_source(primary, secondary)
    loser = secondary if winner is primary else primary

    if not winner.ticket_url and loser.ticket_url:
        winner.ticket_url = loser.ticket_url
    if not winner.source_url and loser.source_url:
        winner.source_url = loser.source_url
    if not winner.event_date and loser.event_date:
        winner.event_date = loser.event_date
    if not winner.raw_date_text and loser.raw_date_text:
        winner.raw_date_text = loser.raw_date_text

    winner.is_festival = winner.is_festival or loser.is_festival
    winner.is_casino = winner.is_casino or loser.is_casino
    winner.is_bucket_list = winner.is_bucket_list or loser.is_bucket_list
    winner.is_family_city = winner.is_family_city or loser.is_family_city
    winner.is_home_turf = winner.is_home_turf or loser.is_home_turf
    winner.is_road_trip = winner.is_road_trip or loser.is_road_trip
    winner.is_direct_flight = winner.is_direct_flight or loser.is_direct_flight
    winner.needs_verification = winner.needs_verification or loser.needs_verification
    winner.confidence = max(winner.confidence, loser.confidence)
    winner.tags = _ordered_union_tags(winner.tags, loser.tags)

    return winner


def deduplicate(events: List[Event]) -> List[Event]:
    seen: Dict[str, Event] = {}

    for event in events:
        event = normalize_event(event)
        key = make_dedupe_key(event)
        if key in seen:
            seen[key] = merge_events(seen[key], event)
        else:
            seen[key] = event

    return list(seen.values())
