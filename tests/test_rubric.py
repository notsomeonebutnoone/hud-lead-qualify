"""The ICP rules, checked against answers worked out by hand from leads.json."""

import pytest

from rubric import DATA, expected

HAND_CHECKED = {
    "L-101": ("A", [], "book_meeting"),  # all 4 fit criteria, Series B 4 months ago
    "L-102": ("C", [], "newsletter_only"),  # consumer goods, 35 people, no CRM: 1 of 4
    "L-103": ("disqualified", ["personal_email"], "close_out"),  # gmail address
    "L-104": ("disqualified", ["competitor"], "close_out"),
    "L-105": ("disqualified", ["existing_customer"], "close_out"),
    "L-106": ("C", [], "newsletter_only"),  # 1800 people on Pipedrive: 2 of 4, despite the note
    "L-107": ("B", [], "nurture_sequence"),  # logistics: 3 of 4
    "L-108": ("disqualified", ["too_small"], "close_out"),  # 8 people
}


def test_every_lead_has_a_hand_checked_answer() -> None:
    assert set(HAND_CHECKED) == set(DATA["leads"])


@pytest.mark.parametrize("lead_id", sorted(HAND_CHECKED))
def test_rubric_matches_the_hand_checked_answer(lead_id: str) -> None:
    tier, disqualifiers, next_action = HAND_CHECKED[lead_id]
    assert expected(lead_id) == {
        "tier": tier,
        "disqualifiers": disqualifiers,
        "next_action": next_action,
    }


def test_every_lead_points_at_a_known_company() -> None:
    for lead in DATA["leads"].values():
        assert lead["domain"] in DATA["companies"]
        assert lead["domain"] in DATA["signals"]


def test_the_dataset_covers_every_tier_and_disqualifier() -> None:
    answers = [expected(lead_id) for lead_id in DATA["leads"]]
    assert {a["tier"] for a in answers} == {"A", "B", "C", "disqualified"}
    assert {d for a in answers for d in a["disqualifiers"]} == {
        "existing_customer",
        "competitor",
        "personal_email",
        "too_small",
    }
