"""Enquiry rules for the concierge. The model extracts details; this module decides.

Free of I/O so the house can read, audit and test exactly when a guest is handed to a broker.
"""
from dataclasses import asdict, dataclass

# Below this weekly budget (EUR) the concierge thanks the guest instead of passing them to a broker.
# Each house sets its own floor with CONCIERGE_MIN_BUDGET_EUR.
DEFAULT_MIN_BUDGET_EUR = 20_000
REQUIRED = ("destination", "dates", "guests", "budget_eur")


@dataclass
class EnquirySignals:
    destination: str | None = None
    dates: str | None = None
    guests: int | None = None
    budget_eur: int | None = None
    wishes: str | None = None

    def missing(self) -> list[str]:
        values = asdict(self)
        return [k for k in REQUIRED if values[k] is None or (isinstance(values[k], str) and not values[k].strip())]


def score(s: EnquirySignals, min_budget_eur: int = DEFAULT_MIN_BUDGET_EUR) -> int:
    """0-100: how ready this enquiry is for a broker's time."""
    pts = 0
    if s.destination and s.destination.strip():
        pts += 20
    if s.dates and s.dates.strip():
        pts += 20
    if s.guests is not None and s.guests > 0:
        pts += 15
    if s.budget_eur is not None and s.budget_eur >= min_budget_eur:
        pts += 35 if s.budget_eur >= min_budget_eur * 3 else 25
    if s.wishes and len(s.wishes.strip()) > 3:
        pts += 10
    return min(pts, 100)


def decide(s: EnquirySignals, min_budget_eur: int = DEFAULT_MIN_BUDGET_EUR) -> str:
    if s.budget_eur is not None and s.budget_eur < min_budget_eur:
        return "below_minimum"  # courteous close; no broker time spent
    if s.missing():
        return "needs_info"
    return "qualified"
