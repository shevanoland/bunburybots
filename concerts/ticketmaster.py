import json
import os
from datetime import date, timedelta
from typing import Iterable, List, Optional
from urllib.parse import urlencode
from urllib.request import urlopen

REQUEST_TIMEOUT_SECONDS = 10

from models import Event

BASE_URL = "https://app.ticketmaster.com/discovery/v2/events.json"


def _get_api_key() -> str:
    api_key = os.environ.get("TICKETMASTER_API_KEY")
    if not api_key:
        raise RuntimeError("TICKETMASTER_API_KEY is not set")
    return api_key


def _fetch(params: dict) -> dict:
    params = {**params, "apikey": _get_api_key()}
    url = f"{BASE_URL}?{urlencode(params)}"
    with urlopen(url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def _to_event(item: dict) -> Optional[Event]:
    dates = item.get("dates", {}).get("start", {})
    venue = (((item.get("_embedded") or {}).get("venues") or [{}])[0])
    if not venue:
        return None

    return Event(
        band_name=item.get("name", ""),
        event_title=item.get("name", ""),
        venue_name=venue.get("name", "Unknown venue"),
        city=((venue.get("city") or {}).get("name") or ""),
        state_region=((venue.get("state") or {}).get("stateCode") or (venue.get("country") or {}).get("countryCode") or ""),
        country=((venue.get("country") or {}).get("countryCode") or ""),
        event_date=dates.get("localDate"),
        source="ticketmaster",
        source_url=item.get("url"),
        ticket_url=item.get("url"),
        confidence=1.0,
    )


def search_events(
    keyword: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    country_codes: Optional[Iterable[str]] = None,
    size: int = 20,
) -> List[Event]:
    start_date = start_date or (date.today() + timedelta(days=30))
    end_date = end_date or (date.today() + timedelta(days=120))
    country_codes = list(country_codes or ["US", "CA"])

    params = {
        "keyword": keyword,
        "startDateTime": f"{start_date.isoformat()}T00:00:00Z",
        "endDateTime": f"{end_date.isoformat()}T23:59:59Z",
        "countryCode": ",".join(country_codes),
        "size": str(size),
        "sort": "date,asc",
    }

    payload = _fetch(params)
    items = (((payload.get("_embedded") or {}).get("events")) or [])
    events: List[Event] = []
    for item in items:
        event = _to_event(item)
        if event:
            events.append(event)
    return events
