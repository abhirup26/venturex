"""
SQLAlchemy ORM models for the existing Part 2 SQLite schema.

These classes map the *existing* tables one-to-one; they do not create or
migrate anything. Column names, types and nullable flags mirror the DDL in
``app.database`` exactly, so the same ``venturex.db`` file can be used by both
the sqlite3 seed tooling and this SQLAlchemy API layer.

Dates are stored as ISO-8601 TEXT in the Part 2 schema (``order_date`` even
includes a time component), so they are mapped as ``String`` and compared with
SQLite's ``date()`` function.
"""

from sqlalchemy import Column, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class City(Base):
    __tablename__ = "city"

    id = Column(Integer, primary_key=True)
    city_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    state = Column(String, nullable=False)
    population_estimate = Column(Integer, nullable=False, default=0)
    existing_quickbite_customers = Column(Integer, nullable=False, default=0)
    existing_quickbite_orders = Column(Integer, nullable=False, default=0)
    average_order_value = Column(Float, nullable=True)
    order_growth_rate = Column(Float, nullable=True)
    estimated_delivery_cost_per_order = Column(Float, nullable=False, default=0.0)
    estimated_profitability = Column(Float, nullable=True)
    has_quickbite_center = Column(Integer, nullable=False, default=0)
    notes = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class Customer(Base):
    __tablename__ = "customer"
    __table_args__ = (Index("ix_customer_city_id", "city_id"),)

    id = Column(Integer, primary_key=True)
    customer_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    city_id = Column(Integer, nullable=False)
    signup_date = Column(String, nullable=False)
    segment = Column(String, nullable=True)
    rfm_recency = Column(Integer, nullable=True)
    rfm_frequency = Column(Integer, nullable=True)
    rfm_monetary = Column(Float, nullable=True)
    lifetime_value = Column(Float, nullable=True)
    churn_risk = Column(String, nullable=True)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (Index("ix_product_category", "category"),)

    id = Column(Integer, primary_key=True)
    product_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    subcategory = Column(String, nullable=True)
    price = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class Discount(Base):
    __tablename__ = "discount"

    id = Column(Integer, primary_key=True)
    discount_id = Column(String, unique=True, nullable=False)
    campaign_name = Column(String, nullable=False)
    discount_type = Column(String, nullable=False, default="percent")
    value = Column(Float, nullable=False)
    start_date = Column(String, nullable=False)
    end_date = Column(String, nullable=True)
    usage_limit = Column(Integer, nullable=True)
    used_count = Column(Integer, nullable=False, default=0)
    total_discount_given = Column(Float, nullable=False, default=0.0)
    total_revenue_with_discount = Column(Float, nullable=False, default=0.0)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_order_date", "order_date"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_city_id", "city_id"),
        Index("ix_orders_customer_id", "customer_id"),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(String, unique=True, nullable=False)
    customer_id = Column(String, nullable=False)
    city_id = Column(Integer, nullable=False)
    discount_id = Column(String, nullable=True)
    order_date = Column(String, nullable=False)
    order_value = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="completed")
    is_return = Column(Integer, nullable=False, default=0)
    created_at = Column(String, nullable=False)


class OrderItem(Base):
    __tablename__ = "order_item"
    __table_args__ = (
        Index("ix_order_item_order_id", "order_id"),
        Index("ix_order_item_product_id", "product_id"),
    )

    id = Column(Integer, primary_key=True)
    order_id = Column(String, nullable=False)
    product_id = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False)
    line_value = Column(Float, nullable=False)
    line_cost = Column(Float, nullable=False)
    created_at = Column(String, nullable=False)


class Payment(Base):
    __tablename__ = "payment"

    id = Column(Integer, primary_key=True)
    payment_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, unique=True, nullable=False)
    amount = Column(Float, nullable=False)
    method = Column(String, nullable=False)
    status = Column(String, nullable=False, default="completed")
    created_at = Column(String, nullable=False)


class DiscountUsage(Base):
    __tablename__ = "discount_usage"

    id = Column(Integer, primary_key=True)
    order_id = Column(String, unique=True, nullable=False)
    discount_id = Column(String, nullable=False)
    discount_applied = Column(Float, nullable=False)
    order_value_before = Column(Float, nullable=False)
    order_value_after = Column(Float, nullable=False)
    created_at = Column(String, nullable=False)


class Delivery(Base):
    __tablename__ = "delivery"

    id = Column(Integer, primary_key=True)
    delivery_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, unique=True, nullable=False)
    delivery_fee = Column(Float, nullable=False)
    delivery_cost = Column(Float, nullable=False)
    delivery_time_minutes = Column(Integer, nullable=False)
    delivery_status = Column(String, nullable=False, default="delivered")
    created_at = Column(String, nullable=False)


class Expense(Base):
    __tablename__ = "expense"
    __table_args__ = (Index("ix_expense_date", "expense_date"),)

    id = Column(Integer, primary_key=True)
    expense_id = Column(String, unique=True, nullable=False)
    category = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    expense_date = Column(String, nullable=False)
    description = Column(String, nullable=True)
    is_fixed = Column(Integer, nullable=False, default=0)
    created_at = Column(String, nullable=False)


class Competitor(Base):
    __tablename__ = "competitor"

    id = Column(Integer, primary_key=True)
    competitor_id = Column(String, unique=True, nullable=False)
    city_id = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    estimated_market_share = Column(Float, nullable=False)
    estimated_customers = Column(Integer, nullable=False)
    estimated_revenue = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=True)
    estimated_rating = Column(Float, nullable=True)
    estimated_delivery_time = Column(Integer, nullable=True)
    source = Column(String, nullable=False, default="DEMO ESTIMATE")
    created_at = Column(String, nullable=False)


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaign"

    id = Column(Integer, primary_key=True)
    campaign_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    channel = Column(String, nullable=False)
    city_id = Column(Integer, nullable=True)
    start_date = Column(String, nullable=False)
    end_date = Column(String, nullable=True)
    budget_inr = Column(Float, nullable=False, default=0.0)
    spend_inr = Column(Float, nullable=False, default=0.0)
    impressions = Column(Integer, nullable=False, default=0)
    clicks = Column(Integer, nullable=False, default=0)
    conversions = Column(Integer, nullable=False, default=0)
    acquired_customers = Column(Integer, nullable=False, default=0)
    total_revenue_attributed = Column(Float, nullable=False, default=0.0)
    total_discount_cost = Column(Float, nullable=False, default=0.0)
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class CampaignUsage(Base):
    __tablename__ = "campaign_usage"

    id = Column(Integer, primary_key=True)
    order_id = Column(String, unique=True, nullable=False)
    campaign_id = Column(String, nullable=False)
    conversion_value = Column(Float, nullable=False, default=0.0)
    created_at = Column(String, nullable=False)


class MarketResearch(Base):
    """Imported external market research for a city.

    One row per city per import. All values are user-supplied; none are
    generated by VentureX. The source_name, research_date and confidence_level
    fields make provenance explicit.
    """
    __tablename__ = "market_research"

    id = Column(Integer, primary_key=True)
    city_id = Column(Integer, nullable=False)
    estimated_market_size = Column(Float, nullable=True)
    population = Column(Integer, nullable=True)
    target_customer_segment = Column(String, nullable=True)
    avg_competitor_pricing = Column(Float, nullable=True)
    competitor_count = Column(Integer, nullable=True)
    estimated_demand = Column(Float, nullable=True)
    source_name = Column(String, nullable=False, default="UNKNOWN")
    research_date = Column(String, nullable=True)
    measurement_unit = Column(String, nullable=True)
    confidence_level = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class ImportedCompetitor(Base):
    """Competitor records supplied by the user through CSV/Excel import.

    Distinct from the seeded ``competitor`` table (source="DEMO ESTIMATE").
    """
    __tablename__ = "imported_competitor"

    id = Column(Integer, primary_key=True)
    city_id = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    pricing_position = Column(String, nullable=True)
    customer_rating = Column(Float, nullable=True)
    product_range = Column(String, nullable=True)
    delivery_coverage = Column(String, nullable=True)
    estimated_market_share = Column(Float, nullable=True)
    data_source = Column(String, nullable=False, default="USER_PROVIDED")
    source_dataset_id = Column(Integer, nullable=True)
    source_version = Column(String, nullable=True)
    last_updated = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class Dataset(Base):
    """A user-owned dataset record.

    Phase 1 stores the registry in PostgreSQL/SQLite. Raw files stay in object
    storage when configured and in the local raw folder otherwise. Every row
    belongs to one organisation, so a user can only read their own datasets.
    """

    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_datasets_org_name"),
        Index("ix_datasets_org_id", "org_id"),
    )

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    data_type = Column(String, nullable=False, default="csv")
    format = Column(String, nullable=False, default="csv")
    storage_key = Column(String, nullable=True)
    source_dataset_id = Column(Integer, nullable=True)
    source_version = Column(String, nullable=True)
    source_name = Column(String, nullable=True)
    licence = Column(String, nullable=True)
    source_url = Column(String, nullable=True)
    owner_type = Column(String, nullable=False, default="customer")
    status = Column(String, nullable=False, default="uploaded")
    created_by = Column(Integer, nullable=True)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=True)


class DatasetVersion(Base):
    """One immutable upload version of a dataset."""

    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version", name="uq_dataset_versions"),
        Index("ix_dataset_versions_dataset", "dataset_id"),
    )

    id = Column(Integer, primary_key=True)
    dataset_id = Column(Integer, nullable=False)
    version = Column(String, nullable=False)
    status = Column(String, nullable=False, default="processing")
    row_count = Column(Integer, nullable=True)
    column_count = Column(Integer, nullable=True)
    file_name = Column(String, nullable=True)
    checksum = Column(String, nullable=True)
    created_by = Column(Integer, nullable=True)
    created_at = Column(String, nullable=False)


class DatasetSchema(Base):
    """Detected column mapping for one dataset version."""

    __tablename__ = "dataset_schemas"
    __table_args__ = (
        Index("ix_dataset_schemas_version", "dataset_version_id"),
    )

    id = Column(Integer, primary_key=True)
    dataset_version_id = Column(Integer, nullable=False)
    column_index = Column(Integer, nullable=False)
    source_column = Column(String, nullable=False)
    mapped_to = Column(String, nullable=True)
    data_type = Column(String, nullable=True)
    null_count = Column(Integer, nullable=True)
    distinct_count = Column(Integer, nullable=True)
    is_required = Column(Integer, nullable=False, default=0)
    sample_values = Column(Text, nullable=True)


class ProcessingJob(Base):
    """A saved import attempt, including failures, for retry and history."""

    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_dataset", "dataset_id"),
        Index("ix_processing_jobs_status", "status"),
    )

    id = Column(Integer, primary_key=True)
    dataset_id = Column(Integer, nullable=True)
    dataset_version_id = Column(Integer, nullable=True)
    job_type = Column(String, nullable=False)
    status = Column(String, nullable=False, default="queued")
    requested_by = Column(Integer, nullable=True)
    started_at = Column(String, nullable=True)
    finished_at = Column(String, nullable=True)
    error = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)


class DataQualityReport(Base):
    """Score and summary for one dataset version or upload attempt."""

    __tablename__ = "data_quality_reports"
    __table_args__ = (
        Index("ix_data_quality_reports_dataset", "dataset_id"),
    )

    id = Column(Integer, primary_key=True)
    dataset_id = Column(Integer, nullable=True)
    dataset_version_id = Column(Integer, nullable=True)
    status = Column(String, nullable=False, default="completed")
    score = Column(Integer, nullable=True)
    summary = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)


class ProcessingError(Base):
    """One rejected row or invalid value from a processing job."""

    __tablename__ = "processing_errors"
    __table_args__ = (
        Index("ix_processing_errors_version", "dataset_version_id"),
    )

    id = Column(Integer, primary_key=True)
    dataset_version_id = Column(Integer, nullable=True)
    processing_job_id = Column(Integer, nullable=True)
    row_number = Column(Integer, nullable=True)
    column_name = Column(String, nullable=True)
    error_code = Column(String, nullable=True)
    message = Column(Text, nullable=True)
    raw_value = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)


class Recommendation(Base):
    """A business recommendation generated by the Part 10 engine.

    Stored persistently so status, owner, notes and target date can be managed
    by the user. The ``generated_by`` field records the rule rule_name that
    triggered the recommendation so duplicates can be prevented across
    regeneration cycles.
    """
    __tablename__ = "recommendation"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    category = Column(String, nullable=False)
    description = Column(String, nullable=False)
    supporting_observation = Column(String, nullable=True)
    supporting_metrics = Column(String, nullable=True)
    business_impact = Column(String, nullable=True)
    priority = Column(String, nullable=False, default="Medium")
    confidence = Column(String, nullable=False, default="Medium")
    suggested_action = Column(String, nullable=False)
    expected_outcome = Column(String, nullable=True)
    required_resources = Column(String, nullable=True)
    city_or_segment = Column(String, nullable=True)
    status = Column(String, nullable=False, default="Pending")
    created_at = Column(String, nullable=False)
    rule_name = Column(String, nullable=False)
    explanation = Column(String, nullable=True)
    impact_score = Column(Float, nullable=True)
    urgency_score = Column(Float, nullable=True)
    confidence_score = Column(Float, nullable=True)
    effort_score = Column(Float, nullable=True)
    overall_score = Column(Float, nullable=True)
    target_completion_date = Column(String, nullable=True)
    owner = Column(String, nullable=True)
    notes = Column(String, nullable=True)


class RecommendationNote(Base):
    """Audit-trail notes attached to a recommendation by management.

    One row per note; the note text and author are stored with a timestamp.
    """
    __tablename__ = "recommendation_note"

    id = Column(Integer, primary_key=True)
    recommendation_id = Column(String, nullable=False)
    author = Column(String, nullable=False)
    note = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class RecommendationFeedback(Base):
    """User feedback and outcome tracking for a recommendation.

    Feedback records what the user thought (useful / irrelevant) and whether
    the recommendation was implemented. Outcome records store a measured result
    once it is available. Neither field trains or modifies any model: feedback
    may be used to rank recommendations in future versions, but this build
    never updates a model from it.
    """
    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        Index("ix_recommendation_feedback_recommendation", "recommendation_id"),
        Index("ix_recommendation_feedback_created", "created_at"),
    )

    id = Column(Integer, primary_key=True)
    recommendation_id = Column(String, nullable=False)
    user_id = Column(Integer, nullable=True)
    rating = Column(Integer, nullable=True)  # 1..5 or null
    useful = Column(Integer, nullable=False, default=0)  # 1/0 flag
    irrelevant = Column(Integer, nullable=False, default=0)  # 1/0 flag
    comment = Column(String, nullable=True)
    implemented = Column(Integer, nullable=False, default=0)  # 1/0 flag
    actual_outcome = Column(String, nullable=True)
    outcome_value = Column(Float, nullable=True)
    outcome_currency = Column(String, nullable=True)
    outcome_recorded_at = Column(String, nullable=True)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class RecommendationOutcome(Base):
    """A measured outcome for a recommendation, recorded separately from feedback.

    One row per measurement. Keeping outcomes separate from feedback means a
    user's opinion and the business result are never conflated.
    """
    __tablename__ = "recommendation_outcome"
    __table_args__ = (
        Index("ix_recommendation_outcome_recommendation", "recommendation_id"),
        Index("ix_recommendation_outcome_recorded", "measured_at"),
    )

    id = Column(Integer, primary_key=True)
    recommendation_id = Column(String, nullable=False)
    metric_name = Column(String, nullable=False)
    baseline_value = Column(Float, nullable=True)
    actual_value = Column(Float, nullable=True)
    unit = Column(String, nullable=True)
    measured_at = Column(String, nullable=False)
    note = Column(String, nullable=True)
    recorded_by = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class CustomerNote(Base):
    """A note added by a user to a customer profile."""
    __tablename__ = "customer_note"

    id = Column(Integer, primary_key=True)
    customer_id = Column(String, nullable=False, index=True)
    author = Column(String, nullable=False, default="Analyst")
    note = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class CustomerTag(Base):
    """A tag attached to a customer profile."""
    __tablename__ = "customer_tag"
    __table_args__ = (UniqueConstraint("customer_id", "tag", name="uq_customer_tag"),)

    id = Column(Integer, primary_key=True)
    customer_id = Column(String, nullable=False, index=True)
    tag = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class AppSetting(Base):
    """Key/value workspace settings stored in SQLite."""
    __tablename__ = "app_setting"

    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


# Convenient lookup for schema checks and metadata endpoints.
MODEL_REGISTRY = {
    "city": City,
    "customer": Customer,
    "product": Product,
    "orders": Order,
    "order_item": OrderItem,
    "payment": Payment,
    "discount": Discount,
    "discount_usage": DiscountUsage,
    "delivery": Delivery,
    "expense": Expense,
    "competitor": Competitor,
    "marketing_campaign": MarketingCampaign,
    "campaign_usage": CampaignUsage,
    "customer_note": CustomerNote,
    "customer_tag": CustomerTag,
    "app_setting": AppSetting,
}


class User(Base):
    __tablename__ = "app_user"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    password_salt = Column(String, nullable=False)
    role = Column(String, nullable=False, default="analyst")
    is_active = Column(Integer, nullable=False, default=1)
    created_at = Column(String, nullable=False)


class UserSession(Base):
    __tablename__ = "user_session"
    __table_args__ = (
        Index("ix_user_session_user_id", "user_id"),
        Index("ix_user_session_expires_at", "expires_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_token"
    __table_args__ = (Index("ix_password_reset_user_id", "user_id"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(String, nullable=False)
    used = Column(Integer, nullable=False, default=0)
    created_at = Column(String, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_created_at", "created_at"),
        Index("ix_audit_log_action", "action"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=True)
    entity_id = Column(String, nullable=True)
    details = Column(String, nullable=True)
    status = Column(String, nullable=True, default="success")
    ip_address = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class ProductCost(Base):
    __tablename__ = "product_cost"
    __table_args__ = (Index("ix_product_cost_product_id", "product_id"),)

    id = Column(Integer, primary_key=True)
    product_id = Column(String, nullable=False)
    purchase_cost = Column(Float, nullable=False, default=0.0)
    manufacturing_cost = Column(Float, nullable=False, default=0.0)
    shipping_cost = Column(Float, nullable=False, default=0.0)
    tax_cost = Column(Float, nullable=False, default=0.0)
    other_cost = Column(Float, nullable=False, default=0.0)
    effective_from = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class ReportSchedule(Base):
    __tablename__ = "report_schedule"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    frequency = Column(String, nullable=False)
    report_type = Column(String, nullable=False, default="executive")
    enabled = Column(Integer, nullable=False, default=1)
    last_run_at = Column(String, nullable=True)
    next_run_at = Column(String, nullable=True)
    last_status = Column(String, nullable=True)
    last_attempt_at = Column(String, nullable=True)
    failure_count = Column(Integer, nullable=False, default=0)
    created_at = Column(String, nullable=False)


class ReportScheduleRun(Base):
    """One execution attempt of a report schedule."""

    __tablename__ = "report_schedule_run"
    __table_args__ = (
        Index("ix_report_schedule_run_schedule_id", "schedule_id"),
    )

    id = Column(Integer, primary_key=True)
    schedule_id = Column(Integer, nullable=False)
    trigger = Column(String, nullable=False, default="schedule")
    status = Column(String, nullable=False)
    attempt = Column(Integer, nullable=False, default=1)
    report_id = Column(String, nullable=True)
    error = Column(String, nullable=True)
    started_at = Column(String, nullable=False)
    finished_at = Column(String, nullable=True)


class RateLimitEvent(Base):
    """One recorded API request for persistent rate limiting."""

    __tablename__ = "rate_limit_event"
    __table_args__ = (
        Index("ix_rate_limit_bucket_created", "bucket_key", "created_at"),
    )

    id = Column(Integer, primary_key=True)
    bucket_key = Column(String, nullable=False)
    created_at = Column(Float, nullable=False)
