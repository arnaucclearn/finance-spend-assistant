import pytest


def test_finds_every_section(policy):
    for number in range(1, 10):
        assert policy.has_section(f"§{number}")
    assert policy.has_section("§3.1")
    assert not policy.has_section("§10")
    assert not policy.has_section("§3.2")


@pytest.mark.parametrize(
    ("section", "quote"),
    [
        ("§4.1", "Payments may only be made to vendors with **ACTIVE** status"),
        ("§4.1", "Payments may only be made to vendors with ACTIVE status"),  # without Markdown
        ("§4.1", "payments may only  be made to\nvendors with ACTIVE status"),  # case and whitespace
        ("§4", "Payments may only be made to vendors with ACTIVE status"),  # parent section
        ("§3", "| 50,000.01 – 250,000 | Finance Director |"),
        ("§3", "50,000.01 - 250,000 | Finance Director"),  # dash style
        ("§3", "Invoices lacking an approver record must be held"),  # §3 includes §3.1
        ("§1", "excluding clinical trial site payments"),
    ],
)
def test_finds_real_quotes(policy, section, quote):
    assert policy.contains_quote(section, quote)


@pytest.mark.parametrize(
    ("section", "quote"),
    [
        ("§4.1", "Payments may be made to any vendor at any time"),  # invented
        ("§3", "Payments may only be made to vendors with ACTIVE status"),  # from another section
        ("§3.1", "50,000.01 – 250,000 | Finance Director"),  # in §3 but not in §3.1
        ("§3", "50,000.01 – 250,000 | Department Head"),  # wrong row
        ("§3", "**** **** **** **** ****"),  # only Markdown
    ],
)
def test_rejects_other_quotes(policy, section, quote):
    assert not policy.contains_quote(section, quote)
