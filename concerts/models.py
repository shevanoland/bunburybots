from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

DATE_FORMAT = "%Y-%m-%d"


@dataclass
class Event:
    band_name: str
    event_title: str
    venue_name: str
    city: str
    state_region: str
    country: str

    event_date: Optional[str] = None
    raw_date_text: Optional[str] = None

    source: str = ""
    source_url: Optional[str] = None
    ticket_url: Optional[str] = None

    is_festival: bool = False
    is_casino: bool = False
    is_bucket_list: bool = False
    is_family_city: bool = False
    is_home_turf: bool = False
    is_road_trip: bool = False
    is_direct_flight: bool = False

    needs_verification: bool = False
    confidence: float = 1.0

    tags: List[str] = field(default_factory=list)

    @property
    def day_of_week(self) -> Optional[str]:
        if self.event_date:
            try:
                return datetime.strptime(self.event_date, DATE_FORMAT).strftime("%a")
            except ValueError:
                return None
        return None

    @property
    def event_datetime(self) -> Optional[datetime]:
        if self.event_date:
            try:
                return datetime.strptime(self.event_date, DATE_FORMAT)
            except ValueError:
                return None
        return None

    def display_date(self) -> str:
        dt = self.event_datetime
        if dt:
            return dt.strftime("%a %b %d")
        if self.raw_date_text:
            return self.raw_date_text.lstrip(", ").strip()
        return "?"
