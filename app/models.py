"""
出租房 / 物业 / 公司 / 宿舍管理系统 —— 数据模型

货币统一为 USD($),所有金额字段均为美元,保留两位小数(Numeric(12,2))。
"""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Integer, Float, Numeric, Boolean, DateTime, Date, Text,
    ForeignKey, Enum, UniqueConstraint, CheckConstraint, Index, text
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


def gen_id() -> str:
    return uuid.uuid4().hex


# --------------------------------------------------------------------------
# 枚举
# --------------------------------------------------------------------------

class OrgType(str, enum.Enum):
    RENTAL = "rental"
    PROPERTY = "property"
    COMPANY = "company"
    DORMITORY = "dormitory"


class RoomStatus(str, enum.Enum):
    VACANT = "vacant"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"


class PersonType(str, enum.Enum):
    TENANT = "tenant"
    EMPLOYEE = "employee"
    DORM_RESIDENT = "dorm_resident"
    STAFF = "staff"


class ContractStatus(str, enum.Enum):
    ACTIVE = "active"
    TERMINATED = "terminated"
    EXPIRED = "expired"


class MeterType(str, enum.Enum):
    WATER = "water"
    ELECTRICITY = "electricity"


class CredentialStatus(str, enum.Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"


class AccessAction(str, enum.Enum):
    GRANTED = "granted"
    DENIED = "denied"


class InvoiceType(str, enum.Enum):
    RENT = "rent"
    WATER = "water"
    ELECTRICITY = "electricity"
    BROADBAND = "broadband"
    HEADCOUNT = "headcount"
    OTHER = "other"


class InvoiceStatus(str, enum.Enum):
    UNPAID = "unpaid"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    VOID = "void"


class PaymentMethod(str, enum.Enum):
    CASH = "cash"
    USDT = "usdt"
    BANK_TRANSFER = "bank_transfer"


class FinanceAdjustmentType(str, enum.Enum):
    CREDIT = "CREDIT"
    DEBIT = "DEBIT"


class WorkOrderPriority(str, enum.Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class WorkOrderStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    WAITING_PARTS = "WAITING_PARTS"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"

class VisitorStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    CHECKED_IN = "CHECKED_IN"
    CHECKED_OUT = "CHECKED_OUT"

class ParkingSpaceStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    MAINTENANCE = "MAINTENANCE"
    INACTIVE = "INACTIVE"


class ParkingPermitStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"


class ParkingSessionStatus(str, enum.Enum):
    IN_PARKING = "IN_PARKING"
    COMPLETED = "COMPLETED"


# --------------------------------------------------------------------------
# 组织(物业 / 公司 / 宿舍 / 出租房业主单元)
# --------------------------------------------------------------------------

class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(32), primary_key=True, default=gen_id)
    name = Column(String(200), nullable=False)
    org_type = Column(Enum(OrgType), nullable=False)
    address = Column(String(300))
    contact_name = Column(String(100))
    contact_phone = Column(String(50))
    price_per_person = Column(Numeric(12, 2), default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    buildings = relationship("Building", back_populates="organization", cascade="all,delete")
    persons = relationship("Person", back_populates="organization")


class Building(Base):
    __tablename__ = "buildings"

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id"), nullable=False)
    name = Column(String(100), nullable=False)
    code = Column(String(50))

    organization = relationship("Organization", back_populates="buildings")
    rooms = relationship("Room", back_populates="building", cascade="all,delete")


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (UniqueConstraint("building_id", "code", name="uq_room_building_code"),)

    id = Column(String(32), primary_key=True, default=gen_id)
    building_id = Column(String(32), ForeignKey("buildings.id"), nullable=False)
    code = Column(String(50), nullable=False)
    floor = Column(Integer)
    area_sqm = Column(Float)
    monthly_rent = Column(Numeric(12, 2), default=0)
    status = Column(Enum(RoomStatus), default=RoomStatus.VACANT)

    building = relationship("Building", back_populates="rooms")
    meters = relationship("UtilityMeter", back_populates="room", cascade="all,delete")
    contracts = relationship("Contract", back_populates="room")
    access_credentials = relationship("AccessCredential", back_populates="room")
    broadband_subscriptions = relationship("BroadbandSubscription", back_populates="room")


class Person(Base):
    __tablename__ = "persons"

    id = Column(String(32), primary_key=True, default=gen_id)
    name = Column(String(100), nullable=False)
    id_number = Column(String(50))
    phone = Column(String(50))
    person_type = Column(Enum(PersonType), nullable=False, default=PersonType.TENANT)
    organization_id = Column(String(32), ForeignKey("organizations.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    organization = relationship("Organization", back_populates="persons")
    contracts = relationship("Contract", back_populates="person")
    access_credentials = relationship("AccessCredential", back_populates="person")


class Contract(Base):
    __tablename__ = "contracts"

    id = Column(String(32), primary_key=True, default=gen_id)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=False)
    person_id = Column(String(32), ForeignKey("persons.id"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date)
    monthly_rent = Column(Numeric(12, 2), default=0)
    deposit = Column(Numeric(12, 2), default=0)
    status = Column(Enum(ContractStatus), default=ContractStatus.ACTIVE)
    created_at = Column(DateTime, default=datetime.utcnow)

    room = relationship("Room", back_populates="contracts")
    person = relationship("Person", back_populates="contracts")


class AccessCredential(Base):
    """门禁权限(房卡/密码/二维码等的逻辑记录,不对接具体硬件)"""
    __tablename__ = "access_credentials"
    __table_args__ = (
        UniqueConstraint("credential_hash", name="uq_access_credentials_hash"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    person_id = Column(String(32), ForeignKey("persons.id"), nullable=False)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=False)
    credential_hash = Column(String(64), nullable=False)
    status = Column(Enum(CredentialStatus), default=CredentialStatus.ACTIVE)
    valid_from = Column(Date)
    valid_to = Column(Date)
    created_at = Column(DateTime, default=datetime.utcnow)

    person = relationship("Person", back_populates="access_credentials")
    room = relationship("Room", back_populates="access_credentials")
    logs = relationship("AccessLog", back_populates="credential", cascade="all,delete")


class AccessLog(Base):
    __tablename__ = "access_logs"

    id = Column(String(32), primary_key=True, default=gen_id)
    credential_id = Column(String(32), ForeignKey("access_credentials.id"), nullable=True)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=False)
    person_id = Column(String(32), ForeignKey("persons.id"), nullable=True)
    action = Column(Enum(AccessAction), nullable=False)
    note = Column(String(200))
    occurred_at = Column(DateTime, default=datetime.utcnow)

    credential = relationship("AccessCredential", back_populates="logs")


class UtilityMeter(Base):
    __tablename__ = "utility_meters"

    id = Column(String(32), primary_key=True, default=gen_id)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=False)
    meter_type = Column(Enum(MeterType), nullable=False)
    meter_no = Column(String(50))
    unit_price = Column(Numeric(12, 4), nullable=False, default=0)
    last_reading = Column(Numeric(14, 2), default=0)

    room = relationship("Room", back_populates="meters")
    readings = relationship("UtilityReading", back_populates="meter", cascade="all,delete")


class UtilityReading(Base):
    __tablename__ = "utility_readings"
    __table_args__ = (
        UniqueConstraint("meter_id", "reading_date", name="uq_utility_readings_meter_date"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    meter_id = Column(String(32), ForeignKey("utility_meters.id"), nullable=False)
    reading_date = Column(Date, nullable=False)
    reading_value = Column(Numeric(14, 2), nullable=False)
    consumption = Column(Numeric(14, 2), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    invoice_id = Column(String(32), ForeignKey("invoices.id"), nullable=True)

    meter = relationship("UtilityMeter", back_populates="readings")


class BroadbandPlan(Base):
    __tablename__ = "broadband_plans"

    id = Column(String(32), primary_key=True, default=gen_id)
    name = Column(String(100), nullable=False)
    bandwidth_mbps = Column(Integer, nullable=False)
    monthly_price = Column(Numeric(12, 2), nullable=False)

    subscriptions = relationship("BroadbandSubscription", back_populates="plan")


class BroadbandSubscription(Base):
    """预付费宽带订阅:到期前需续费(预付),否则视为欠费/停机"""
    __tablename__ = "broadband_subscriptions"

    id = Column(String(32), primary_key=True, default=gen_id)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=False)
    plan_id = Column(String(32), ForeignKey("broadband_plans.id"), nullable=False)
    start_date = Column(Date, nullable=False)
    paid_until = Column(Date, nullable=False)
    is_active = Column(Boolean, default=True)

    room = relationship("Room", back_populates="broadband_subscriptions")
    plan = relationship("BroadbandPlan", back_populates="subscriptions")


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(String(32), primary_key=True, default=gen_id)
    invoice_type = Column(Enum(InvoiceType), nullable=False)
    room_id = Column(String(32), ForeignKey("rooms.id"), nullable=True)
    organization_id = Column(String(32), ForeignKey("organizations.id"), nullable=True)
    person_id = Column(String(32), ForeignKey("persons.id"), nullable=True)
    period = Column(String(20))
    description = Column(String(300))
    amount_usd = Column(Numeric(12, 2), nullable=False)
    paid_amount_usd = Column(Numeric(12, 2), nullable=False, default=0)
    broadband_subscription_id = Column(String(32), ForeignKey("broadband_subscriptions.id"), nullable=True)
    broadband_service_months = Column(Integer, nullable=True)
    status = Column(Enum(InvoiceStatus), default=InvoiceStatus.UNPAID)
    due_date = Column(Date)
    created_at = Column(DateTime, default=datetime.utcnow)

    payments = relationship("Payment", back_populates="invoice", cascade="all,delete")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_amount_paid_at", "amount_usd", "paid_at"),
        Index("ix_payments_bank_reference", "bank_reference",
              postgresql_where=text("bank_reference IS NOT NULL")),
        CheckConstraint("(method::text = 'BANK_TRANSFER' AND bank_reference IS NOT NULL AND length(trim(bank_reference)) > 0) OR (method::text <> 'BANK_TRANSFER' AND bank_reference IS NULL)", name="ck_payment_bank_reference_method"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    invoice_id = Column(String(32), ForeignKey("invoices.id"), nullable=False)
    amount_usd = Column(Numeric(12, 2), nullable=False)
    method = Column(Enum(PaymentMethod), nullable=False)
    usdt_tx_hash = Column(String(120))
    bank_reference = Column(String(160), nullable=True)
    received_by = Column(String(100))
    note = Column(String(200))
    paid_at = Column(DateTime, default=datetime.utcnow)

    invoice = relationship("Invoice", back_populates="payments")


class HeadcountBillingRecord(Base):
    __tablename__ = "headcount_billing_records"

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id"), nullable=False)
    period = Column(String(20), nullable=False)
    headcount = Column(Integer, nullable=False)
    price_per_person = Column(Numeric(12, 2), nullable=False)
    amount_usd = Column(Numeric(12, 2), nullable=False)
    invoice_id = Column(String(32), ForeignKey("invoices.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class PaymentReversal(Base):
    """Append-only refund/reversal record; source payment remains unchanged."""
    __tablename__ = "payment_reversals"
    __table_args__ = (
        CheckConstraint("amount_usd > 0", name="ck_payment_reversals_positive_amount"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    payment_id = Column(String(32), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False, index=True)
    invoice_id = Column(String(32), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    amount_usd = Column(Numeric(12, 2), nullable=False)
    reason = Column(String(500), nullable=False)
    actor_id = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class InvoiceAdjustment(Base):
    """Append-only invoice face-value adjustment with before/after amounts."""
    __tablename__ = "invoice_adjustments"
    __table_args__ = (
        CheckConstraint("amount_usd > 0", name="ck_invoice_adjustments_positive_amount"),
        CheckConstraint(
            "previous_amount_usd >= 0 AND new_amount_usd >= 0",
            name="ck_invoice_adjustments_nonnegative_totals",
        ),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    invoice_id = Column(String(32), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    adjustment_type = Column(Enum(FinanceAdjustmentType, name="financeadjustmenttype"), nullable=False)
    amount_usd = Column(Numeric(12, 2), nullable=False)
    previous_amount_usd = Column(Numeric(12, 2), nullable=False)
    new_amount_usd = Column(Numeric(12, 2), nullable=False)
    reason = Column(String(500), nullable=False)
    actor_id = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# --------------------------------------------------------------------------
# 企业员工与宿舍床位生命周期
# --------------------------------------------------------------------------

class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_department_org_code"),
        CheckConstraint("length(trim(name)) > 0", name="ck_department_name_nonempty"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    parent_department_id = Column(String(32), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True)
    code = Column(String(50), nullable=True)
    name = Column(String(120), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class EmployeeProfile(Base):
    __tablename__ = "employee_profiles"
    __table_args__ = (
        UniqueConstraint("person_id", name="uq_employee_profile_person"),
        UniqueConstraint("organization_id", "employee_no", name="uq_employee_org_number"),
        CheckConstraint("employment_status IN ('ACTIVE', 'ON_LEAVE', 'LEFT')", name="ck_employee_employment_status"),
        CheckConstraint("left_on IS NULL OR left_on >= hired_on", name="ck_employee_left_date"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    person_id = Column(String(32), ForeignKey("persons.id", ondelete="RESTRICT"), nullable=False)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    department_id = Column(String(32), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=True)
    employee_no = Column(String(64), nullable=False)
    employment_status = Column(String(16), nullable=False, default="ACTIVE")
    hired_on = Column(Date, nullable=False)
    left_on = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class DormitoryOrganizationLink(Base):
    __tablename__ = "dormitory_organization_links"
    __table_args__ = (
        UniqueConstraint("company_organization_id", "dormitory_organization_id", name="uq_dormitory_company_link"),
        CheckConstraint("company_organization_id <> dormitory_organization_id", name="ck_dormitory_link_distinct_orgs"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    company_organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    dormitory_organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class DormitoryBed(Base):
    __tablename__ = "dormitory_beds"
    __table_args__ = (
        UniqueConstraint("room_id", "bed_code", name="uq_dormitory_bed_room_code"),
        CheckConstraint("status IN ('AVAILABLE', 'MAINTENANCE', 'INACTIVE')", name="ck_dormitory_bed_status"),
        CheckConstraint("length(trim(bed_code)) > 0", name="ck_dormitory_bed_code_nonempty"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    room_id = Column(String(32), ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=False)
    bed_code = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="AVAILABLE")
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class DormitoryStayRequest(Base):
    __tablename__ = "dormitory_stay_requests"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')", name="ck_dormitory_request_status"),
        CheckConstraint("expected_end_date IS NULL OR expected_end_date >= requested_start_date", name="ck_dormitory_request_dates"),
        Index(
            "uq_dormitory_pending_request_employee",
            "employee_profile_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    employee_profile_id = Column(String(32), ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False)
    dormitory_organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    requested_start_date = Column(Date, nullable=False)
    expected_end_date = Column(Date, nullable=True)
    status = Column(String(16), nullable=False, default="PENDING")
    request_reason = Column(String(500), nullable=False)
    reviewed_by = Column(String(36), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class DormitoryBedAssignment(Base):
    __tablename__ = "dormitory_bed_assignments"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'ENDED')", name="ck_dormitory_assignment_status"),
        CheckConstraint("expected_end_date IS NULL OR expected_end_date >= start_date", name="ck_dormitory_assignment_expected_dates"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_dormitory_assignment_dates"),
        Index(
            "uq_dormitory_active_bed",
            "bed_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "uq_dormitory_active_employee",
            "employee_profile_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    bed_id = Column(String(32), ForeignKey("dormitory_beds.id", ondelete="RESTRICT"), nullable=False)
    employee_profile_id = Column(String(32), ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False)
    stay_request_id = Column(String(32), ForeignKey("dormitory_stay_requests.id", ondelete="RESTRICT"), nullable=True)
    start_date = Column(Date, nullable=False)
    expected_end_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    status = Column(String(16), nullable=False, default="ACTIVE")
    assigned_by = Column(String(36), nullable=False)
    ended_by = Column(String(36), nullable=True)
    end_reason = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class DormitoryStayEvent(Base):
    __tablename__ = "dormitory_stay_events"
    __table_args__ = (
        Index("ix_dormitory_events_employee_created", "employee_profile_id", "created_at"),
        Index("ix_dormitory_events_bed_created", "bed_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    assignment_id = Column(String(32), ForeignKey("dormitory_bed_assignments.id", ondelete="RESTRICT"), nullable=True)
    employee_profile_id = Column(String(32), ForeignKey("employee_profiles.id", ondelete="RESTRICT"), nullable=False)
    bed_id = Column(String(32), ForeignKey("dormitory_beds.id", ondelete="RESTRICT"), nullable=True)
    action = Column(String(40), nullable=False)
    actor_id = Column(String(36), nullable=False)
    details = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# 银行流水导入与支付对账
# --------------------------------------------------------------------------

class BankStatementImport(Base):
    __tablename__ = "bank_statement_imports"
    __table_args__ = (
        UniqueConstraint("organization_id", "file_sha256", name="uq_bank_statement_org_hash"),
        Index("ix_bank_statement_imports_org_time", "organization_id", "imported_at"),
        CheckConstraint("length(trim(source_file_name)) > 0", name="ck_bank_statement_file_name"),
        CheckConstraint("length(file_sha256) = 64 AND file_sha256 !~ '[^0-9a-f]'", name="ck_bank_statement_sha256"),
        CheckConstraint("currency = 'USD'", name="ck_bank_statement_currency_usd"),
        CheckConstraint("status IN ('IMPORTED', 'RECONCILING', 'COMPLETED')", name="ck_bank_statement_import_status"),
        CheckConstraint("row_count >= 0", name="ck_bank_statement_row_count"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    source_file_name = Column(String(255), nullable=False)
    file_sha256 = Column(String(64), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    row_count = Column(Integer, nullable=False)
    total_credits_usd = Column(Numeric(12, 2), nullable=False, default=0)
    total_debits_usd = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(16), nullable=False, default="IMPORTED")
    imported_by = Column(String(36), nullable=False)
    imported_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class BankStatementLine(Base):
    __tablename__ = "bank_statement_lines"
    __table_args__ = (
        UniqueConstraint("import_id", "line_number", name="uq_bank_statement_line_number"),
        CheckConstraint("amount_usd > 0", name="ck_bank_statement_line_positive_amount"),
        CheckConstraint("direction IN ('CREDIT', 'DEBIT')", name="ck_bank_statement_line_direction"),
        CheckConstraint("reconciliation_status IN ('UNMATCHED', 'SUGGESTED', 'MATCHED', 'IGNORED')", name="ck_bank_statement_line_status"),
        CheckConstraint("(reconciliation_status = 'MATCHED' AND matched_payment_id IS NOT NULL AND matched_by IS NOT NULL AND matched_at IS NOT NULL) OR (reconciliation_status <> 'MATCHED' AND matched_payment_id IS NULL AND matched_by IS NULL AND matched_at IS NULL)", name="ck_bank_statement_line_match_fields"),
        Index("ix_bank_statement_lines_import_status_date", "import_id", "reconciliation_status", "transaction_date"),
        Index(
            "uq_bank_statement_matched_payment",
            "matched_payment_id",
            unique=True,
            postgresql_where=text("matched_payment_id IS NOT NULL"),
        ),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    import_id = Column(String(32), ForeignKey("bank_statement_imports.id", ondelete="RESTRICT"), nullable=False)
    line_number = Column(Integer, nullable=False)
    transaction_date = Column(Date, nullable=False)
    amount_usd = Column(Numeric(12, 2), nullable=False)
    direction = Column(String(8), nullable=False)
    counterparty = Column(String(200), nullable=True)
    reference = Column(String(160), nullable=True)
    description = Column(String(300), nullable=True)
    raw_payload = Column(JSONB, nullable=False, default=dict)
    reconciliation_status = Column(String(16), nullable=False, default="UNMATCHED")
    matched_payment_id = Column(String(32), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True)
    matched_by = Column(String(36), nullable=True)
    matched_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class BankStatementMatchSuggestion(Base):
    __tablename__ = "bank_statement_match_suggestions"
    __table_args__ = (
        UniqueConstraint("line_id", "payment_id", name="uq_bank_statement_suggestion_line_payment"),
        CheckConstraint("confidence_score >= 0 AND confidence_score <= 100", name="ck_bank_statement_suggestion_score"),
        CheckConstraint("length(trim(match_reason)) > 0", name="ck_bank_statement_suggestion_reason"),
        Index("ix_bank_statement_suggestions_line", "line_id"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    line_id = Column(String(32), ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False)
    payment_id = Column(String(32), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False)
    confidence_score = Column(Numeric(5, 2), nullable=False)
    match_reason = Column(String(300), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


class BankStatementMatchDecision(Base):
    __tablename__ = "bank_statement_match_decisions"
    __table_args__ = (
        CheckConstraint("action IN ('CONFIRMED', 'REJECTED', 'IGNORED')", name="ck_bank_statement_decision_action"),
        CheckConstraint("length(trim(reason)) > 0", name="ck_bank_statement_decision_reason"),
        Index("ix_bank_statement_decisions_line_time", "line_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    line_id = Column(String(32), ForeignKey("bank_statement_lines.id", ondelete="RESTRICT"), nullable=False)
    payment_id = Column(String(32), ForeignKey("payments.id", ondelete="RESTRICT"), nullable=True)
    action = Column(String(16), nullable=False)
    reason = Column(String(500), nullable=False)
    actor_id = Column(String(36), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


# --------------------------------------------------------------------------
# 维修工单与不可变事件
# --------------------------------------------------------------------------

class MaintenanceWorkOrder(Base):
    __tablename__ = "maintenance_work_orders"
    __table_args__ = (
        CheckConstraint("priority IN ('LOW', 'NORMAL', 'HIGH', 'URGENT')", name="ck_work_order_priority"),
        CheckConstraint("status IN ('SUBMITTED', 'ACCEPTED', 'IN_PROGRESS', 'WAITING_PARTS', 'COMPLETED', 'REJECTED', 'CANCELLED')", name="ck_work_order_status"),
        CheckConstraint("length(trim(title)) >= 3", name="ck_work_order_title"),
        Index("ix_work_orders_org_status_created", "organization_id", "status", "created_at"),
        Index("ix_work_orders_assignee_status", "assigned_user_id", "status"),
        Index("ix_work_orders_room_created", "room_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    room_id = Column(String(32), ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=True)
    reporter_person_id = Column(String(32), ForeignKey("persons.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(40), nullable=False, default="GENERAL")
    priority = Column(String(16), nullable=False, default="NORMAL")
    status = Column(String(24), nullable=False, default="SUBMITTED")
    assigned_user_id = Column(String(36), nullable=True)
    created_by = Column(String(36), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class MaintenanceWorkOrderEvent(Base):
    __tablename__ = "maintenance_work_order_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('CREATED', 'ASSIGNED', 'STATUS_CHANGED', 'COMMENT')", name="ck_work_order_event_type"),
        Index("ix_work_order_events_order_time", "work_order_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    work_order_id = Column(String(32), ForeignKey("maintenance_work_orders.id", ondelete="RESTRICT"), nullable=False)
    actor_user_id = Column(String(36), nullable=False)
    event_type = Column(String(24), nullable=False)
    previous_status = Column(String(24), nullable=True)
    new_status = Column(String(24), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# --------------------------------------------------------------------------
# 访客预约、审批与出入场事件
# --------------------------------------------------------------------------

class VisitorPass(Base):
    __tablename__ = "visitor_passes"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'CHECKED_IN', 'CHECKED_OUT')", name="ck_visitor_pass_status"),
        CheckConstraint("expected_end_at > expected_start_at", name="ck_visitor_pass_time_range"),
        CheckConstraint("length(trim(visitor_name)) >= 2", name="ck_visitor_pass_name"),
        Index("ix_visitor_passes_org_status_start", "organization_id", "status", "expected_start_at"),
        Index("ix_visitor_passes_room_start", "room_id", "expected_start_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    room_id = Column(String(32), ForeignKey("rooms.id", ondelete="RESTRICT"), nullable=True)
    host_person_id = Column(String(32), ForeignKey("persons.id", ondelete="RESTRICT"), nullable=True)
    visitor_name = Column(String(120), nullable=False)
    visitor_phone = Column(String(40), nullable=True)
    purpose = Column(String(500), nullable=False)
    expected_start_at = Column(DateTime(timezone=True), nullable=False)
    expected_end_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")
    created_by = Column(String(36), nullable=False)
    approved_by = Column(String(36), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    checked_in_at = Column(DateTime(timezone=True), nullable=True)
    checked_out_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class VisitorPassEvent(Base):
    __tablename__ = "visitor_pass_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('CREATED', 'APPROVED', 'REJECTED', 'CANCELLED', 'CHECKED_IN', 'CHECKED_OUT')", name="ck_visitor_pass_event_type"),
        Index("ix_visitor_pass_events_pass_time", "visitor_pass_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    visitor_pass_id = Column(String(32), ForeignKey("visitor_passes.id", ondelete="RESTRICT"), nullable=False)
    actor_user_id = Column(String(36), nullable=False)
    event_type = Column(String(24), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# --------------------------------------------------------------------------
# 停车位、车辆、停车许可与进出场记录
# --------------------------------------------------------------------------

class ParkingSpace(Base):
    __tablename__ = "parking_spaces"
    __table_args__ = (
        UniqueConstraint("organization_id", "space_code", name="uq_parking_space_org_code"),
        CheckConstraint("status IN ('AVAILABLE', 'OCCUPIED', 'MAINTENANCE', 'INACTIVE')", name="ck_parking_space_status"),
        CheckConstraint("hourly_rate_usd >= 0", name="ck_parking_space_hourly_rate"),
        Index("ix_parking_spaces_org_status", "organization_id", "status"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    space_code = Column(String(40), nullable=False)
    location = Column(String(160), nullable=True)
    hourly_rate_usd = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(20), nullable=False, default="AVAILABLE")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("organization_id", "plate_number", name="uq_vehicle_org_plate"),
        CheckConstraint("vehicle_type IN ('CAR', 'MOTORCYCLE', 'TRUCK', 'OTHER')", name="ck_vehicle_type"),
        Index("ix_vehicles_org_active", "organization_id", "is_active"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    person_id = Column(String(32), ForeignKey("persons.id", ondelete="RESTRICT"), nullable=True)
    plate_number = Column(String(32), nullable=False)
    vehicle_type = Column(String(16), nullable=False, default="CAR")
    make_model = Column(String(120), nullable=True)
    color = Column(String(40), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ParkingPermit(Base):
    __tablename__ = "parking_permits"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'REVOKED')", name="ck_parking_permit_status"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_parking_permit_dates"),
        Index("ix_parking_permits_vehicle_status", "vehicle_id", "status"),
        Index("uq_parking_active_permit_vehicle", "vehicle_id", unique=True, postgresql_where=text("status = 'ACTIVE'")),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    vehicle_id = Column(String(32), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False)
    space_id = Column(String(32), ForeignKey("parking_spaces.id", ondelete="RESTRICT"), nullable=True)
    valid_from = Column(DateTime(timezone=True), nullable=False)
    valid_to = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(16), nullable=False, default="ACTIVE")
    created_by = Column(String(36), nullable=False)
    revoked_by = Column(String(36), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ParkingSession(Base):
    __tablename__ = "parking_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('IN_PARKING', 'COMPLETED')", name="ck_parking_session_status"),
        CheckConstraint("exit_at IS NULL OR exit_at >= entry_at", name="ck_parking_session_times"),
        CheckConstraint("fee_amount_usd >= 0 AND hourly_rate_snapshot_usd >= 0 AND billable_hours >= 0", name="ck_parking_session_fee"),
        Index("uq_parking_active_vehicle_session", "vehicle_id", unique=True, postgresql_where=text("status = 'IN_PARKING'")),
        Index("uq_parking_active_space_session", "space_id", unique=True, postgresql_where=text("status = 'IN_PARKING'")),
        Index("ix_parking_sessions_org_status_entry", "organization_id", "status", "entry_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    organization_id = Column(String(32), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    vehicle_id = Column(String(32), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False)
    space_id = Column(String(32), ForeignKey("parking_spaces.id", ondelete="RESTRICT"), nullable=False)
    permit_id = Column(String(32), ForeignKey("parking_permits.id", ondelete="RESTRICT"), nullable=False)
    invoice_id = Column(String(32), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=True)
    entry_at = Column(DateTime(timezone=True), nullable=False)
    exit_at = Column(DateTime(timezone=True), nullable=True)
    hourly_rate_snapshot_usd = Column(Numeric(12, 2), nullable=False, default=0)
    billable_hours = Column(Integer, nullable=False, default=0)
    fee_amount_usd = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(20), nullable=False, default="IN_PARKING")
    checked_in_by = Column(String(36), nullable=False)
    checked_out_by = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ParkingSessionEvent(Base):
    __tablename__ = "parking_session_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('ENTRY', 'EXIT')", name="ck_parking_session_event_type"),
        Index("ix_parking_session_events_session_time", "session_id", "created_at"),
    )

    id = Column(String(32), primary_key=True, default=gen_id)
    session_id = Column(String(32), ForeignKey("parking_sessions.id", ondelete="RESTRICT"), nullable=False)
    actor_user_id = Column(String(36), nullable=False)
    event_type = Column(String(16), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
