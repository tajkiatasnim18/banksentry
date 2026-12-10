from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


DHAKA = ZoneInfo("Asia/Dhaka")
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S%z"


def parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError
    if len(value) != 25 or value[19:] != "+06:00":
        raise ValueError
    parsed = datetime.strptime(value, TIMESTAMP_FORMAT)
    if parsed.strftime("%Y-%m-%dT%H:%M:%S") + "+06:00" != value:
        raise ValueError
    return parsed


def parse_date(value: object) -> datetime:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError
    parsed = datetime.strptime(value, "%Y-%m-%d")
    if parsed.strftime("%Y-%m-%d") != value:
        raise ValueError
    return parsed.replace(tzinfo=DHAKA)


def dhaka_hour(timestamp: datetime) -> int:
    return timestamp.astimezone(DHAKA).hour


def calendar_days_between(first_seen: datetime, timestamp: datetime) -> int:
    first = first_seen.astimezone(DHAKA).date()
    current = timestamp.astimezone(DHAKA).date()
    return (current - first).days


def whole_minutes_between(start: datetime, end: datetime) -> int:
    return int((end - start).total_seconds() // 60)


def timestamp_in_window(ts: datetime, now: datetime, minutes: int) -> bool:
    return now - timedelta(minutes=minutes) <= ts <= now
