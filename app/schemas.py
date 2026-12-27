from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    OrgType, RoomStatus, PersonType, ContractStatus, MeterType,
    CredentialStatus, AccessAction, InvoiceType, InvoiceStatus, PaymentMethod, WorkOrderPriority, WorkOrderStatus, VisitorStatus, ParkingSpaceStatus, ParkingPermitStatus, ParkingSessionStatus
)


# ---------------- Organization ----------------
class OrganizationCreate(BaseModel):
    name: str
    org_type: OrgType
    address: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    price_per_person: float = 0


class OrganizationOut(OrganizationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


# ---------------- Building ----------------
class BuildingCreate(BaseModel):
    organization_id: str
    name: str
    code: Optional[str] = None


class BuildingOut(BuildingCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str


# ---------------- Room ----------------
class RoomCreate(BaseModel):
    building_id: str
    code: str
    floor: Optional[int] = None
    area_sqm: Optional[float] = None
    monthly_rent: float = 0
    status: RoomStatus = RoomStatus.VACANT


class RoomOut(RoomCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str


# ---------------- Person ----------------
class PersonCreate(BaseModel):
    name: str
    id_number: Optional[str] = None
    phone: Optional[str] = None
    person_type: PersonType = PersonType.TENANT
    organization_id: Optional[str] = None
    is_active: bool = True


class PersonOut(PersonCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


# ---------------- Contract ----------------
class ContractCreate(BaseModel):
    room_id: str
    person_id: str
    start_date: date
    end_date: Optional[date] = None
    monthly_rent: float = 0
    deposit: float = 0


class ContractOut(ContractCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: ContractStatus
    created_at: datetime


# ---------------- Access control ----------------
class AccessCredentialCreate(BaseModel):
    person_id: str
    room_id: str
    credential_code: str = Field(min_length=1, max_length=100)
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None


class AccessCredentialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    person_id: str
    room_id: str
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    status: CredentialStatus
    created_at: datetime


class AccessCredentialIssuedOut(AccessCredentialOut):
    # Returned only by the issue operation; never persisted or returned by list APIs.
    credential_code: str


class AccessAttempt(BaseModel):
    credential_code: str
    room_id: str


class AccessLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    credential_id: Optional[str] = None
    room_id: str
    person_id: Optional[str] = None
    action: AccessAction
    note: Optional[str] = None
    occurred_at: datetime


# ---------------- Utility meters ----------------
class UtilityMeterCreate(BaseModel):
    room_id: str
    meter_type: MeterType
    meter_no: Optional[str] = None
    unit_price: float
    last_reading: float = 0


class UtilityMeterOut(UtilityMeterCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str


class UtilityReadingCreate(BaseModel):
    meter_id: str
    reading_date: date
    reading_value: float


class UtilityReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    meter_id: str
    reading_date: date
    reading_value: float
    consumption: float
    amount: float
    invoice_id: Optional[str] = None


# ---------------- Broadband ----------------
class BroadbandPlanCreate(BaseModel):
    name: str
    bandwidth_mbps: int
    monthly_price: float


class BroadbandPlanOut(BroadbandPlanCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str


class BroadbandSubscribeRequest(BaseModel):
    room_id: str
    plan_id: str
    start_date: date


class BroadbandRenewRequest(BaseModel):
    months: int = 1


class BroadbandSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    room_id: str
    plan_id: str
    start_date: date
    paid_until: date
    is_active: bool


# ---------------- Invoice / Payment ----------------
class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    invoice_type: InvoiceType
    room_id: Optional[str] = None
    organization_id: Optional[str] = None
    person_id: Optional[str] = None
    period: Optional[str] = None
    description: Optional[str] = None
    amount_usd: float
    paid_amount_usd: float
    status: InvoiceStatus
    due_date: Optional[date] = None
    created_at: datetime


class PaymentCreate(BaseModel):
    invoice_id: str
    amount_usd: float
    method: PaymentMethod
    usdt_tx_hash: Optional[str] = None
    bank_reference: Optional[str] = Field(default=None, max_length=160)
    received_by: Optional[str] = None
    note: Optional[str] = None


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    invoice_id: str
    amount_usd: float
    method: PaymentMethod
    usdt_tx_hash: Optional[str] = None
    bank_reference: Optional[str] = None
    received_by: Optional[str] = None
    note: Optional[str] = None
    paid_at: datetime


# ---------------- Headcount billing ----------------
class HeadcountBillingRequest(BaseModel):
    organization_id: str
    period: str  # "2026-06"
    due_date: Optional[date] = None


class HeadcountBillingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    period: str
    headcount: int
    price_per_person: float
    amount_usd: float
    invoice_id: Optional[str] = None
    created_at: datetime


class RentInvoiceRequest(BaseModel):
    contract_id: str
    period: str
    due_date: Optional[date] = None


# ---------------- Finance audit adjustments ----------------
class PaymentReversalCreate(BaseModel):
    amount_usd: float
    reason: str


class PaymentReversalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    payment_id: str
    invoice_id: str
    amount_usd: float
    reason: str
    actor_id: str
    created_at: datetime


class InvoiceAdjustmentCreate(BaseModel):
    adjustment_type: str
    amount_usd: float
    reason: str


class InvoiceAdjustmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    invoice_id: str
    adjustment_type: str
    amount_usd: float
    previous_amount_usd: float
    new_amount_usd: float
    reason: str
    actor_id: str
    created_at: datetime


# ---------------- Maintenance work orders ----------------
class MaintenanceWorkOrderCreate(BaseModel):
    organization_id: str
    room_id: Optional[str] = None
    reporter_person_id: Optional[str] = None
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=5000)
    category: str = Field(default="GENERAL", min_length=2, max_length=40)
    priority: WorkOrderPriority = WorkOrderPriority.NORMAL


class MaintenanceWorkOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    room_id: Optional[str] = None
    reporter_person_id: Optional[str] = None
    title: str
    description: str
    category: str
    priority: WorkOrderPriority
    status: WorkOrderStatus
    assigned_user_id: Optional[str] = None
    created_by: str
    accepted_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class MaintenanceWorkOrderAssign(BaseModel):
    assigned_user_id: Optional[str] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class MaintenanceWorkOrderStatusUpdate(BaseModel):
    status: WorkOrderStatus
    note: str = Field(min_length=3, max_length=1000)


class MaintenanceWorkOrderComment(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


class MaintenanceWorkOrderEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    work_order_id: str
    actor_user_id: str
    event_type: str
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    note: Optional[str] = None
    created_at: datetime


# ---------------- Visitor management ----------------
class VisitorPassCreate(BaseModel):
    organization_id: str
    room_id: Optional[str] = None
    host_person_id: Optional[str] = None
    visitor_name: str = Field(min_length=2, max_length=120)
    visitor_phone: Optional[str] = Field(default=None, max_length=40)
    purpose: str = Field(min_length=2, max_length=500)
    expected_start_at: datetime
    expected_end_at: datetime


class VisitorPassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    room_id: Optional[str] = None
    host_person_id: Optional[str] = None
    visitor_name: str
    visitor_phone: Optional[str] = None
    purpose: str
    expected_start_at: datetime
    expected_end_at: datetime
    status: VisitorStatus
    created_by: str
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    checked_in_at: Optional[datetime] = None
    checked_out_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class VisitorPassListOut(BaseModel):
    items: List[VisitorPassOut]
    total: int
    limit: int
    offset: int


class VisitorAction(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


class VisitorPassEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    visitor_pass_id: str
    actor_user_id: str
    event_type: str
    note: Optional[str] = None
    created_at: datetime


# ---------------- Parking management ----------------
class ParkingSpaceCreate(BaseModel):
    organization_id: str
    space_code: str = Field(min_length=1, max_length=40)
    location: Optional[str] = Field(default=None, max_length=160)
    hourly_rate_usd: float = Field(default=0, ge=0)


class ParkingSpaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    space_code: str
    location: Optional[str] = None
    hourly_rate_usd: float
    status: ParkingSpaceStatus
    created_at: datetime


class ParkingSpaceStatusUpdate(BaseModel):
    status: ParkingSpaceStatus


class VehicleCreate(BaseModel):
    organization_id: str
    person_id: Optional[str] = None
    plate_number: str = Field(min_length=2, max_length=32)
    vehicle_type: str = Field(default="CAR", pattern="^(CAR|MOTORCYCLE|TRUCK|OTHER)$")
    make_model: Optional[str] = Field(default=None, max_length=120)
    color: Optional[str] = Field(default=None, max_length=40)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    person_id: Optional[str] = None
    plate_number: str
    vehicle_type: str
    make_model: Optional[str] = None
    color: Optional[str] = None
    is_active: bool
    created_at: datetime


class ParkingPermitCreate(BaseModel):
    vehicle_id: str
    space_id: Optional[str] = None
    valid_from: datetime
    valid_to: Optional[datetime] = None


class ParkingPermitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    vehicle_id: str
    space_id: Optional[str] = None
    valid_from: datetime
    valid_to: Optional[datetime] = None
    status: ParkingPermitStatus
    created_by: str
    revoked_by: Optional[str] = None
    revoked_at: Optional[datetime] = None
    created_at: datetime


class ParkingEntryCreate(BaseModel):
    vehicle_id: str
    space_id: str


class ParkingAction(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


class ParkingSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str
    vehicle_id: str
    space_id: str
    permit_id: str
    invoice_id: Optional[str] = None
    entry_at: datetime
    exit_at: Optional[datetime] = None
    hourly_rate_snapshot_usd: float
    billable_hours: int
    fee_amount_usd: float
    status: ParkingSessionStatus
    checked_in_by: str
    checked_out_by: Optional[str] = None
    created_at: datetime


class ParkingSessionListOut(BaseModel):
    items: List[ParkingSessionOut]
    total: int
    limit: int
    offset: int


class ParkingSessionEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: str
    actor_user_id: str
    event_type: str
    note: Optional[str] = None
    created_at: datetime
