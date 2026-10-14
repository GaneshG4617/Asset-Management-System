"""New-password rules."""

from __future__ import annotations

import pytest

from app.core.passwords import password_problem


@pytest.mark.unit
@pytest.mark.parametrize(
    ("password", "email", "problem"),
    [
        ("Short1", None, "at least 8 characters"),
        ("onlyletters", None, "one letter and one number"),
        ("12345678901", None, "one letter and one number"),
        ("Password1", None, "too common"),
        ("P@ssw0rd", None, "too common"),
        ("asha2024secure", "asha@company.com", "email name"),
        ("x" * 72 + "1", None, "at most 72 bytes"),
    ],
)
def test_weak_passwords_are_rejected_with_a_reason(password, email, problem):
    assert problem in (password_problem(password, email) or "")


@pytest.mark.unit
@pytest.mark.parametrize("password", ["Laptop2026", "AdminPass123!", "correct horse 7 battery"])
def test_reasonable_passwords_pass(password):
    assert password_problem(password, "asha@company.com") is None


@pytest.mark.unit
def test_short_email_names_are_not_treated_as_a_word():
    assert password_problem("Rajasthan2026", "raj@company.com") is None
