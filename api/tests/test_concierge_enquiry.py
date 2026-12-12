from app.concierge.enquiry import EnquirySignals, decide, score
from app.concierge.prompts import known_guest_block


def full(**over) -> EnquirySignals:
    base = dict(destination="Amalfi coast", dates="second half of July", guests=8, budget_eur=150_000, wishes="Quiet anchorages")
    return EnquirySignals(**{**base, **over})


def test_complete_enquiry_with_generous_budget_scores_100_and_qualifies():
    assert score(full()) == 100
    assert decide(full()) == "qualified"


def test_budget_below_floor_closes_before_anything_else_is_asked():
    assert decide(EnquirySignals(budget_eur=5_000)) == "below_minimum"


def test_floor_is_configurable_per_house():
    assert decide(full(budget_eur=30_000), min_budget_eur=50_000) == "below_minimum"
    assert decide(full(budget_eur=30_000), min_budget_eur=20_000) == "qualified"


def test_partial_enquiry_needs_more_and_lists_what_is_missing():
    s = EnquirySignals(destination="Mykonos")
    assert decide(s) == "needs_info"
    assert s.missing() == ["dates", "guests", "budget_eur"]


def test_blank_strings_count_as_missing():
    assert EnquirySignals(destination=" ", dates="", guests=4, budget_eur=50_000).missing() == ["destination", "dates"]


def test_wishes_are_optional_for_qualification():
    assert decide(full(wishes=None)) == "qualified"
    assert score(full(wishes=None)) == 90


def test_known_guest_block_never_leaks_staff_notes():
    client = {"name": "Mrs Laurent", "tier": "vip", "party": "Husband, two children", "notes": "Late payer last season"}
    block = known_guest_block(client, ["Prefers a stern cabin"])
    assert "Mrs Laurent" in block and "stern cabin" in block and "vip" in block
    assert "Late payer" not in block


def test_new_guest_gets_no_known_block():
    assert known_guest_block(None, []) == ""
    assert known_guest_block({"tier": "new"}, []) == ""
