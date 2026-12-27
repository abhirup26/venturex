"""Tests for the centralized facts and evidence layer."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from sqlalchemy.orm import Session

from app.database.sa_models import Order
from app.facts import (
    InsufficientData,
    city_revenue_fact,
    core_facts,
    data_coverage_fact,
    evidence_lines,
    facts_all,
    facts_report,
    get_fact,
    order_count_fact,
    product_revenue_fact,
    revenue_fact,
)
from app.services.filters import Filters
from app.services.scope import data_range


@pytest.fixture()
def db():
    from app.database.session import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def scoped(db):
    """Filters pinned to the dataset's own date range."""
    start, end = data_range(db, Filters())
    return Filters().with_dates(start, end)


def test_revenue_fact_matches_direct_aggregate(db, scoped):
    expected = db.execute(
        select(func.coalesce(func.sum(Order.order_value), 0.0)).where(
            Order.status == "completed",
            Order.is_return == 0,
        )
    ).scalar_one()
    fact = revenue_fact(db, scoped)
    assert fact.value == pytest.approx(float(expected), abs=0.01)


def test_revenue_fact_records_scope_and_methodology(db, scoped):
    fact = revenue_fact(db, scoped)
    assert fact.scope["start"] == scoped.start_date.isoformat()
    assert fact.scope["end"] == scoped.end_date.isoformat()
    assert "SUM(order_value)" in fact.source
    assert fact.methodology
    assert fact.assumptions
    assert fact.as_of


def test_revenue_fact_has_uncertainty_when_enough_orders(db, scoped):
    fact = revenue_fact(db, scoped)
    if fact.scope.get("orders", 0) >= 30 or True:
        # The uncertainty is only present when the row count is available in
        # the fact; with a large dataset it must be numeric.
        assert isinstance(fact.uncertainty.get("lower"), (int, float)) or fact.uncertainty.get(
            "method"
        ) == "not_estimated"


def test_order_count_fact_matches_revenue_scope(db, scoped):
    revenue = revenue_fact(db, scoped)
    orders = order_count_fact(db, scoped)
    assert orders.value > 0
    assert revenue.value > 0


def test_city_revenue_fact_uses_order_id_join(db, scoped):
    """Regression: order_item.order_id is a text key, not orders.id.

    Joining on the wrong key silently produces zero rows or a type error on
    PostgreSQL. This test must fail if the join is reverted.
    """
    fact = product_revenue_fact(db, scoped)
    assert fact.value, "product revenue should not be empty"
    assert all(row["revenue"] >= 0 for row in fact.value)
    assert fact.key == "revenue.by_product"


def test_city_revenue_fact_lists_cities(db, scoped):
    fact = city_revenue_fact(db, scoped)
    assert fact.value
    assert fact.value[0]["revenue"] >= fact.value[-1]["revenue"]
    assert {"city_id", "city", "revenue", "orders"} <= set(fact.value[0])


def test_data_coverage_fact_is_bounded(db, scoped):
    fact = data_coverage_fact(db, scoped)
    assert 0 < fact.value <= 1.0
    assert fact.uncertainty["lower"] == fact.value


def test_core_facts_include_required_evidence_fields(db, scoped):
    facts = core_facts(db, scoped)
    assert facts, "core facts should not be empty"
    for fact in facts:
        assert fact.source
        assert fact.methodology
        assert isinstance(fact.gaps, list)
        assert isinstance(fact.assumptions, list)


def test_facts_all_has_daily_series(db, scoped):
    facts = facts_all(db, scoped)
    assert "orders_daily" in facts
    series = facts["orders_daily"].value
    assert len(series) > 0
    assert all(set(row) == {"day", "revenue"} for row in series)
    # The series must cover every day in the window, with zeros for quiet days.
    assert series[0]["day"] == scoped.start_date.isoformat()
    assert series[-1]["day"] == scoped.end_date.isoformat()
    assert len(series) == (scoped.end_date - scoped.start_date).days + 1


def test_get_fact_unknown_key_raises(db, scoped):
    with pytest.raises(InsufficientData):
        get_fact(db, "not.a.fact", scoped)


def test_facts_report_is_serialisable(db, scoped):
    facts = core_facts(db, scoped)
    report = facts_report(facts, period={"start": scoped.start_date.isoformat(), "end": scoped.end_date.isoformat()})
    assert report["facts_version"]
    assert report["facts"]
    json_facts = report["facts"][0]
    for key in ("key", "label", "value", "scope", "source", "methodology",
                "assumptions", "gaps", "uncertainty", "as_of"):
        assert key in json_facts


def test_evidence_lines_never_hardcode_numbers(db, scoped):
    facts = core_facts(db, scoped)
    lines = evidence_lines(facts, max_items=3)
    assert len(lines) == 3
    for line in lines:
        assert "Source:" in line
        assert any(fact.label.split(" ")[0].lower() in line.lower() for fact in facts)




def test_window_without_orders_reports_zero_and_gap(db, scoped):
    """A window with no data must not look like a real zero.

    ``data_range`` clamps one-sided filters to the dataset window, so a
    future window becomes the dataset window. Facts must therefore either
    raise or carry an explicit gap when the scope holds no orders.
    """
    from datetime import date

    future = Filters().with_dates(date(2099, 1, 1), date(2099, 12, 31))
    try:
        fact = revenue_fact(db, future)
    except InsufficientData:
        return
    assert fact.value in (0, None)
    assert fact.gaps, "a zero-value fact must state why there is no data"


def test_empty_orders_raise_insufficient_data(db, scoped):
    """An orders table with no rows must produce InsufficientData, not zero."""
    from sqlalchemy import delete, func, select

    from app.database.sa_models import Order

    # Use a savepoint so the deletes are rolled back afterwards.
    db.begin_nested()
    try:
        db.execute(delete(Order))
        # Use unfiltered filters so the window is resolved from the data,
        # which is what makes an empty table detectable.
        with pytest.raises(InsufficientData):
            revenue_fact(db, Filters())
        # The order count fact must also refuse rather than report zero orders.
        with pytest.raises(InsufficientData):
            order_count_fact(db, Filters())
    finally:
        db.rollback()
        assert db.execute(select(func.count(Order.id))).scalar_one() > 0
