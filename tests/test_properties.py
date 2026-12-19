"""Özellik tabanlı testler: rastgele girdilerle değişmez kuralların (invariant) her zaman sağlandığını doğrular."""
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.support import (  # noqa: I001 (önce: yol ayarını yapar)
    client,
    login_as,
)
from core.backup import _shift_month, select_keep
from core.common_passwords import COMMON_PASSWORDS
from core.helpers import parse_non_negative_number
from core.security import validate_password_policy

FAST = settings(max_examples=150, deadline=None)
WITH_CLIENT = settings(
    max_examples=20,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)


@FAST
@given(st.text(min_size=0, max_size=140))
def test_password_policy_accepts_only_passwords_that_meet_every_rule(password):
    try:
        validate_password_policy(password, username="kullanici", email="kisi@ornek.com")
    except HTTPException:
        return  # reddedildi: kural ihlali beklenir, kabul edilenler aşağıda denetlenir
    assert 10 <= len(password) <= 128
    assert any(ch.isalpha() for ch in password) and any(ch.isdigit() for ch in password)
    assert password.lower() not in COMMON_PASSWORDS
    assert "kullanici" not in "".join(ch for ch in password.lower() if ch.isalnum())


@FAST
@given(st.floats(min_value=0, max_value=1e9, allow_nan=False, allow_infinity=False))
def test_numeric_input_keeps_its_value_in_both_decimal_notations(value):
    text = repr(value)
    assert float(parse_non_negative_number("KM", text)) == pytest.approx(value)
    # Türkçe ondalık ayracı (virgül) aynı değeri vermeli
    assert float(parse_non_negative_number("KM", text.replace(".", ","))) == pytest.approx(value)


@FAST
@given(st.floats(max_value=-1e-9, allow_nan=False, allow_infinity=False))
def test_negative_numbers_are_always_rejected(value):
    with pytest.raises(HTTPException):
        parse_non_negative_number("KM", repr(value))


@FAST
@given(st.lists(st.integers(min_value=0, max_value=800), min_size=1, max_size=60, unique=True))
def test_retention_always_keeps_newest_and_one_per_covered_period(days_back):
    now = datetime(2026, 6, 30, 12, 0, 0)
    times = [now - timedelta(days=d, hours=1) for d in days_back]
    keep = select_keep(times, now)
    assert keep <= set(times)
    assert max(times) in keep
    for d in range(7):
        same = [t for t in times if t.date() == (now - timedelta(days=d)).date()]
        if same:
            assert any(t in keep for t in same)
    for w in range(4):
        key = (now - timedelta(weeks=w)).isocalendar()[:2]
        same = [t for t in times if t.isocalendar()[:2] == key]
        if same:
            assert any(t in keep for t in same)
    for m in range(6):
        year, month = _shift_month(now.year, now.month, -m)
        same = [t for t in times if (t.year, t.month) == (year, month)]
        if same:
            assert any(t in keep for t in same)


@WITH_CLIENT
@given(st.lists(st.from_regex(r"^[A-Z0-9]{6,8}$", fullmatch=True), min_size=1, max_size=4, unique=True))
def test_plates_saved_by_tenant_a_are_never_visible_to_tenant_b(plates):
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")
    for plate in plates:
        client.post("/api/vehicles/save", json={"plate": plate}, headers=headers_a)
    visible_to_b = {vehicle["plate"] for vehicle in client.get("/api/vehicles", headers=headers_b).json()}
    assert not (visible_to_b & set(plates))
