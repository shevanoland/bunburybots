from typing import List, Optional

from models import Event

TAG_ORDER = [
    ("needs_verification", "⚠️"),
    ("is_casino", "🎰"),
    ("is_festival", "🎪"),
    ("is_bucket_list", "🎯"),
    ("is_home_turf", "🏠"),
    ("is_family_city", "👨‍👩‍👧"),
    ("is_road_trip", "🚗"),
    ("is_direct_flight", "✈️"),
]

MANUAL_TAG_ORDER = ["🎭"]

TAG_PRIORITY = {emoji: i for i, (_, emoji) in enumerate(TAG_ORDER)}
REPLY_PROMPT = "Reply with a band name for ticket links."
NO_RESULTS_MESSAGES = {
    "scheduled": None,
    "weekend": "No matching shows found in the next 3 days.",
    "madrid": "No matching shows found for that area/date window.",
}


def apply_tags(event: Event, madrid_rule_active: bool = False) -> Event:
    existing_tags = list(event.tags)
    event.tags = []
    for flag_attr, emoji in TAG_ORDER:
        if madrid_rule_active and emoji in ("🚗", "✈️"):
            continue
        if getattr(event, flag_attr, False):
            event.tags.append(emoji)
    for emoji in MANUAL_TAG_ORDER:
        if emoji in existing_tags and emoji not in event.tags:
            event.tags.append(emoji)
    return event


def apply_tags_to_all(events: List[Event], madrid_rule_active: bool = False) -> List[Event]:
    return [apply_tags(e, madrid_rule_active=madrid_rule_active) for e in events]


def _tag_priority_score(event: Event) -> int:
    if not event.tags:
        return 999
    return min(TAG_PRIORITY.get(tag, 999) for tag in event.tags)


def sort_events(events: List[Event]) -> List[Event]:
    return sorted(
        events,
        key=lambda e: (
            e.event_date or "9999-99-99",
            _tag_priority_score(e),
            e.band_name.lower(),
        ),
    )


def format_event_line(event: Event) -> str:
    tag_str = "".join(event.tags)
    prefix = f"{tag_str} " if tag_str else ""

    city = event.city.strip() if event.city else "Unknown city"
    state = event.state_region.strip() if event.state_region else "??"
    location = f"{event.venue_name}, {city} {state}"
    date_str = event.display_date()

    return f"{prefix}{event.band_name} — {location} — {date_str}"


def render_digest(
    events: List[Event],
    mode: str = "scheduled",
    madrid_rule_active: bool = False,
) -> Optional[str]:
    events = apply_tags_to_all(events, madrid_rule_active=madrid_rule_active)
    events = sort_events(events)

    if not events:
        return NO_RESULTS_MESSAGES.get(mode)

    lines = [format_event_line(e) for e in events]
    lines.append("")
    lines.append(REPLY_PROMPT)
    return "\n".join(lines)
