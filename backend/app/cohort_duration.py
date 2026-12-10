"""Cohort length: a cohort runs for a fixed number of months (3 or 6) or has free-form dates ("custom")."""
import calendar
from datetime import date, timedelta
from typing import Optional

ALLOWED = (3, 6)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def end_for(start: date, months: int) -> date:
    """Last day of a cohort that starts on `start` and runs `months` months (1 Feb + 3 months -> 30 Apr)."""
    return add_months(start, months) - timedelta(days=1)


def normalise(months: Optional[int]) -> Optional[int]:
    """0 / None -> None (custom dates); 3 or 6 -> itself; anything else is rejected."""
    if not months:
        return None
    if months not in ALLOWED:
        raise ValueError("Duration must be 3 or 6 months, or left empty for custom dates.")
    return months


def apply(cohort, start: Optional[date], months: Optional[int], end: Optional[date]) -> None:
    """Set start/duration/end on a cohort-like object. With a duration and a start date the end date is always calculated."""
    if start is not None:
        cohort.start_date = start
    if end is not None:
        cohort.end_date = end
    if months is not None:
        cohort.duration_months = normalise(months)
    if cohort.duration_months and cohort.start_date:
        cohort.end_date = end_for(cohort.start_date, cohort.duration_months)


# Programme lengths by intake month: May and Sep intakes run 3 months, Jul runs 6. Jan runs as either (3 or 6), so it is
# never guessed: an admin picks the duration for each Jan cohort.
BY_MONTH = {"may": 3, "sep": 3, "jul": 6}


def suggest(name: Optional[str]) -> Optional[int]:
    """Duration implied by the month in a cohort's name ('May-2027', 'Sep Cohort', 'Jul 2026'); None when unknown or ambiguous (Jan)."""
    import re
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", name or "", re.I)
    return BY_MONTH.get(m.group(1).lower()) if m else None


def norm(name) -> str:
    """Comparison key for cohort names. 'May Cohort 2026', 'May-26', 'may 2026' all become 'may 2026';
    other names are compared ignoring case, spaces and hyphens."""
    import re
    text = (name or "").strip()
    mon = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", text, re.I)
    yr = re.search(r"(?<!\d)(20\d{2}|\d{2})(?!\d)", text[mon.end():]) if mon else None
    if mon and yr:
        y = yr.group(1)
        return f"{mon.group(1).lower()} {y if len(y) == 4 else '20' + y}"
    return re.sub(r"[\s_\-]+", " ", text).casefold()


def find(db, name):
    """The existing cohort whose name matches `name` (ignoring case, spaces and hyphens), or None."""
    from sqlalchemy import select
    from .models import Cohort
    key = norm(name)
    if not key:
        return None
    for c in db.scalars(select(Cohort)).all():
        if norm(c.name) == key:
            return c
    return None
