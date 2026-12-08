from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "controller", "analyst"]
EMAIL_PATTERN = r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,24}$"


def check_password_policy(v: str) -> str:
    if not (any(c.isdigit() for c in v) and any(c.isalpha() for c in v)):
        raise ValueError("password needs letters and digits")
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------- auth/users
class LoginIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserCreate(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    role: Role
    password: str = Field(min_length=10, max_length=200)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        return check_password_policy(v)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    is_active: bool | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)

    @field_validator("new_password")
    @classmethod
    def strong(cls, v: str) -> str:
        return check_password_policy(v)


# ------------------------------------------------------------------ network
class HubOut(ORM):
    code: str
    name: str
    city: str
    country: str
    region: str
    kind: str
    lat: float
    lon: float
    congestion: float
    disruption_severity: float = 0.0


class LaneOut(ORM):
    id: int
    origin_code: str
    dest_code: str
    mode: str
    distance_km: float
    transit_hours: float
    cost_per_kg: float
    carrier: str
    reliability: float


# ---------------------------------------------------------------- shipments
class RiskFactor(BaseModel):
    factor: str
    label: str
    impact: float


class ShipmentListItem(ORM):
    id: int
    tracking_no: str
    customer: str
    origin_code: str
    dest_code: str
    service_level: str
    commodity: str
    status: str
    weight_kg: float
    value_usd: float
    promised_eta: datetime
    predicted_eta: datetime | None
    risk_score: float
    risk_band: str
    mitigated: bool
    is_historical: bool
    delay_hours: float | None


class TrackingEventOut(ORM):
    id: int
    ts: datetime
    event_type: str
    hub_code: str | None
    description: str


class ShipmentDetail(ShipmentListItem):
    cross_border: bool
    docs_complete: bool
    legs: list[dict]
    current_leg: int
    planned_departure: datetime
    actual_arrival: datetime | None
    delay_cause: str | None
    risk_factors: list[RiskFactor]
    cost_usd: float
    co2e_kg: float
    created_at: datetime
    last_scored_at: datetime | None
    events: list[TrackingEventOut]
    open_case_id: int | None = None
    data_label: str = "SIMULATED"


class MitigationRequest(BaseModel):
    weight_time: float = Field(default=0.5, ge=0, le=1)
    weight_cost: float = Field(default=0.3, ge=0, le=1)
    weight_co2: float = Field(default=0.2, ge=0, le=1)


class ApplyMitigation(MitigationRequest):
    option_id: str = Field(min_length=1, max_length=40)
    case_id: int | None = None


# --------------------------------------------------------------- exceptions
class CaseNoteOut(ORM):
    id: int
    body: str
    created_at: datetime
    author_name: str | None = None


class CaseOut(ORM):
    id: int
    shipment_id: int
    tracking_no: str
    lane: str
    service_level: str
    status: str
    severity: str
    root_cause: str
    risk_score_at_open: float
    current_risk: float
    summary: str
    assignee_id: int | None
    assignee_name: str | None
    opened_at: datetime
    sla_due_at: datetime
    sla_breached: bool
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    resolution_code: str | None
    resolution_note: str | None


class CaseDetail(CaseOut):
    notes: list[CaseNoteOut]
    actions: list[dict]


class CaseUpdate(BaseModel):
    status: Literal["open", "acknowledged", "mitigating", "resolved", "dismissed"] | None = None
    assignee_id: int | None = None
    unassign: bool = False
    resolution_code: Literal["rerouted", "customs_cleared", "customer_informed", "carrier_escalated",
                             "false_alarm", "delivered_on_time", "delivered_late", "other"] | None = None
    resolution_note: str | None = Field(default=None, max_length=2000)


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


# -------------------------------------------------------------- disruptions
class DisruptionOut(ORM):
    id: int
    kind: str
    title: str
    description: str
    hub_code: str
    lat: float
    lon: float
    radius_km: float
    severity: float
    starts_at: datetime
    ends_at: datetime
    active: bool
    source: str
    affected_hubs: list[str] = []
    affected_shipments: int = 0


class DisruptionCreate(BaseModel):
    kind: Literal["weather", "congestion", "strike", "customs_outage", "capacity"]
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(default="", max_length=2000)
    hub_code: str = Field(min_length=3, max_length=8)
    radius_km: float = Field(default=150, gt=0, le=2000)
    severity: float = Field(ge=0.05, le=1.0)
    duration_hours: float = Field(default=24, gt=0, le=24 * 14)


# ------------------------------------------------------------ notifications
class NotificationOut(ORM):
    id: int
    level: str
    title: str
    body: str
    link: str | None
    read: bool
    created_at: datetime


class AuditOut(ORM):
    id: int
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    detail: dict
    ip: str | None
    created_at: datetime


class ModelVersionOut(ORM):
    id: int
    version: str
    algorithm: str
    n_train: int
    n_test: int
    metrics: dict
    feature_importance: list[dict]
    calibration: list[dict]
    is_active: bool
    trained_by: str
    created_at: datetime


TokenOut.model_rebuild()
