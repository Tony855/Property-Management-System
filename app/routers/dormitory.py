"""Company employee and dormitory occupancy lifecycle APIs."""
import uuid
from datetime import date, datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.access_control import ADMIN_ROLES, accessible_organization_ids, require_organization_access
from app.access_control import SecurityAuditEvent
from app.tenancy import TenantContext, get_tenant_context, get_tenant_db

router = APIRouter(prefix="/dormitory", tags=["公司宿舍与员工住宿"])


def _reason(value: str) -> str:
    normalized = value.strip()
    if len(normalized) < 3:
        raise HTTPException(status_code=422, detail="操作原因至少需要 3 个有效字符")
    return normalized


def _require_hr_admin(context: TenantContext) -> None:
    if context.is_platform_super_admin:
        return
    if context.tenant_role not in (ADMIN_ROLES | {"PROPERTY_MANAGER"}):
        raise HTTPException(status_code=403, detail="仅租户管理员或物业经理可以管理员工住宿")


def _organization(db: Session, organization_id: str, expected: models.OrgType):
    org = db.get(models.Organization, organization_id)
    if org is None or org.org_type != expected:
        raise HTTPException(status_code=404, detail="组织不存在")
    return org


def _employee(db: Session, employee_id: str, *, lock: bool = False):
    query = db.query(models.EmployeeProfile).filter(models.EmployeeProfile.id == employee_id)
    if lock:
        query = query.with_for_update()
    profile = query.one_or_none()
    if profile is None:
        raise HTTPException(status_code=404, detail="员工档案不存在")
    return profile


def _bed_and_dormitory(db: Session, bed_id: str, *, lock: bool = False):
    query = db.query(models.DormitoryBed).filter(models.DormitoryBed.id == bed_id)
    if lock:
        query = query.with_for_update()
    bed = query.one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="床位不存在")
    room = db.get(models.Room, bed.room_id)
    building = db.get(models.Building, room.building_id) if room else None
    if building is None:
        raise HTTPException(status_code=404, detail="床位所属房间不存在")
    dormitory = _organization(db, building.organization_id, models.OrgType.DORMITORY)
    return bed, room, building, dormitory


def _ensure_link(db: Session, company_id: str, dormitory_id: str) -> None:
    link = db.query(models.DormitoryOrganizationLink).filter(
        models.DormitoryOrganizationLink.company_organization_id == company_id,
        models.DormitoryOrganizationLink.dormitory_organization_id == dormitory_id,
        models.DormitoryOrganizationLink.is_active.is_(True),
    ).one_or_none()
    if link is None:
        raise HTTPException(status_code=409, detail="企业尚未获准使用该宿舍资源")


def _event(db: Session, employee_id: str, actor_id: str, action: str,
           assignment_id: str | None = None, bed_id: str | None = None,
           details: dict | None = None) -> None:
    db.add(models.DormitoryStayEvent(
        id=uuid.uuid4().hex, assignment_id=assignment_id,
        employee_profile_id=employee_id, bed_id=bed_id, action=action,
        actor_id=actor_id, details=details or {},
    ))


def _security_audit(db: Session, context: TenantContext, action: str,
                    resource_type: str, resource_id: str, details: str) -> None:
    db.add(SecurityAuditEvent(
        id=uuid.uuid4().hex, actor_user_id=context.user_id, action=action,
        resource_type=resource_type, resource_id=resource_id,
        outcome="SUCCESS", details=details[:500],
    ))


def _employee_out(db: Session, profile: models.EmployeeProfile) -> dict:
    person = db.get(models.Person, profile.person_id)
    department = db.get(models.Department, profile.department_id) if profile.department_id else None
    return {
        "id": profile.id, "person_id": profile.person_id,
        "name": person.name if person else None, "phone": person.phone if person else None,
        "organization_id": profile.organization_id, "department_id": profile.department_id,
        "department_name": department.name if department else None,
        "employee_no": profile.employee_no, "employment_status": profile.employment_status,
        "hired_on": profile.hired_on, "left_on": profile.left_on,
    }


def _assignment_out(db: Session, assignment: models.DormitoryBedAssignment) -> dict:
    bed = db.get(models.DormitoryBed, assignment.bed_id)
    return {
        "id": assignment.id, "bed_id": assignment.bed_id,
        "bed_code": bed.bed_code if bed else None,
        "employee_profile_id": assignment.employee_profile_id,
        "stay_request_id": assignment.stay_request_id,
        "start_date": assignment.start_date, "expected_end_date": assignment.expected_end_date,
        "end_date": assignment.end_date,
        "status": assignment.status, "assigned_by": assignment.assigned_by,
        "ended_by": assignment.ended_by, "end_reason": assignment.end_reason,
    }


class DepartmentCreate(BaseModel):
    organization_id: str = Field(min_length=1, max_length=32)
    parent_department_id: str | None = None
    code: str | None = Field(default=None, max_length=50)
    name: str = Field(min_length=1, max_length=120)


class EmployeeProfileCreate(BaseModel):
    person_id: str = Field(min_length=1, max_length=32)
    organization_id: str = Field(min_length=1, max_length=32)
    department_id: str | None = None
    employee_no: str = Field(min_length=1, max_length=64)
    hired_on: date


class EmployeeOnboardCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    organization_id: str = Field(min_length=1, max_length=32)
    department_id: str | None = None
    employee_no: str = Field(min_length=1, max_length=64)
    hired_on: date


class OrganizationLinkCreate(BaseModel):
    company_organization_id: str
    dormitory_organization_id: str


class BedCreate(BaseModel):
    room_id: str
    bed_code: str = Field(min_length=1, max_length=32)


class BedStatusChange(BaseModel):
    status: str = Field(pattern="^(AVAILABLE|MAINTENANCE|INACTIVE)$")


class StayRequestCreate(BaseModel):
    employee_profile_id: str
    dormitory_organization_id: str
    requested_start_date: date
    expected_end_date: date | None = None
    request_reason: str = Field(min_length=3, max_length=500)


class StayReject(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class StayApprove(BaseModel):
    bed_id: str
    reason: str = Field(default="住宿申请审批通过", min_length=3, max_length=500)


class BedMove(BaseModel):
    new_bed_id: str
    effective_date: date
    reason: str = Field(min_length=3, max_length=500)


class BedCheckout(BaseModel):
    end_date: date
    reason: str = Field(min_length=3, max_length=500)


class EmployeeOffboard(BaseModel):
    left_on: date
    reason: str = Field(min_length=3, max_length=500)


@router.post("/departments", status_code=201)
def create_department(payload: DepartmentCreate, db: Session = Depends(get_tenant_db),
                      context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    _organization(db, payload.organization_id, models.OrgType.COMPANY)
    require_organization_access(db, context, payload.organization_id, write=True)
    if payload.parent_department_id:
        parent = db.get(models.Department, payload.parent_department_id)
        if parent is None or parent.organization_id != payload.organization_id or not parent.is_active:
            raise HTTPException(status_code=404, detail="上级部门不存在")
    department = models.Department(
        id=uuid.uuid4().hex, organization_id=payload.organization_id,
        parent_department_id=payload.parent_department_id,
        code=payload.code.strip() if payload.code and payload.code.strip() else None, name=_reason(payload.name),
    )
    db.add(department)
    _security_audit(db, context, "DEPARTMENT_CREATED", "department", department.id,
                    f"organization_id={payload.organization_id};code={department.code or ''}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="部门编码已存在或部门关系冲突") from exc
    return {"id": department.id, "organization_id": department.organization_id,
            "parent_department_id": department.parent_department_id,
            "code": department.code, "name": department.name, "is_active": department.is_active}


@router.get("/departments")
def list_departments(organization_id: str, db: Session = Depends(get_tenant_db),
                     context: TenantContext = Depends(get_tenant_context)):
    _organization(db, organization_id, models.OrgType.COMPANY)
    require_organization_access(db, context, organization_id)
    rows = db.query(models.Department).filter(
        models.Department.organization_id == organization_id
    ).order_by(models.Department.name, models.Department.id).all()
    return [{"id": x.id, "organization_id": x.organization_id,
             "parent_department_id": x.parent_department_id, "code": x.code,
             "name": x.name, "is_active": x.is_active} for x in rows]


@router.post("/employees", status_code=201)
def create_employee_profile(payload: EmployeeProfileCreate, db: Session = Depends(get_tenant_db),
                            context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    _organization(db, payload.organization_id, models.OrgType.COMPANY)
    require_organization_access(db, context, payload.organization_id, write=True)
    person = db.get(models.Person, payload.person_id)
    if person is None or person.person_type != models.PersonType.EMPLOYEE:
        raise HTTPException(status_code=404, detail="员工人员档案不存在")
    if not person.is_active or person.organization_id != payload.organization_id:
        raise HTTPException(status_code=409, detail="员工人员档案未启用或组织归属不一致")
    if payload.department_id:
        department = db.get(models.Department, payload.department_id)
        if department is None or department.organization_id != payload.organization_id or not department.is_active:
            raise HTTPException(status_code=404, detail="部门不存在")
    profile = models.EmployeeProfile(
        id=uuid.uuid4().hex, person_id=person.id, organization_id=payload.organization_id,
        department_id=payload.department_id, employee_no=_reason(payload.employee_no),
        employment_status="ACTIVE", hired_on=payload.hired_on,
    )
    db.add(profile)
    _security_audit(db, context, "EMPLOYEE_PROFILE_CREATED", "employee_profile", profile.id,
                    f"organization_id={payload.organization_id};employee_no={profile.employee_no}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="员工编号重复或人员已建立员工档案") from exc
    return _employee_out(db, profile)


@router.post("/employees/onboard", status_code=201)
def onboard_employee(payload: EmployeeOnboardCreate, db: Session = Depends(get_tenant_db),
                     context: TenantContext = Depends(get_tenant_context)):
    """Create Person and EmployeeProfile atomically to avoid orphan personnel records."""
    _require_hr_admin(context)
    _organization(db, payload.organization_id, models.OrgType.COMPANY)
    require_organization_access(db, context, payload.organization_id, write=True)
    if payload.department_id:
        department = db.get(models.Department, payload.department_id)
        if department is None or department.organization_id != payload.organization_id or not department.is_active:
            raise HTTPException(status_code=404, detail="部门不存在")
    person = models.Person(
        id=uuid.uuid4().hex, name=_reason(payload.name),
        phone=payload.phone.strip() if payload.phone and payload.phone.strip() else None,
        person_type=models.PersonType.EMPLOYEE,
        organization_id=payload.organization_id, is_active=True,
    )
    profile = models.EmployeeProfile(
        id=uuid.uuid4().hex, person_id=person.id,
        organization_id=payload.organization_id, department_id=payload.department_id,
        employee_no=_reason(payload.employee_no), employment_status="ACTIVE",
        hired_on=payload.hired_on,
    )
    db.add(person)
    # Explicitly flush the parent row before the FK-dependent profile; if the
    # profile insert fails, the surrounding transaction still rolls both back.
    db.flush([person])
    db.add(profile)
    _security_audit(db, context, "EMPLOYEE_ONBOARDED", "employee_profile", profile.id,
                    f"organization_id={payload.organization_id};employee_no={profile.employee_no}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="员工编号或人员资料冲突，未创建员工") from exc
    return _employee_out(db, profile)


@router.get("/employees")
def list_employee_profiles(organization_id: str, db: Session = Depends(get_tenant_db),
                           context: TenantContext = Depends(get_tenant_context)):
    _organization(db, organization_id, models.OrgType.COMPANY)
    require_organization_access(db, context, organization_id)
    rows = db.query(models.EmployeeProfile).filter(
        models.EmployeeProfile.organization_id == organization_id
    ).order_by(models.EmployeeProfile.employee_no, models.EmployeeProfile.id).all()
    return [_employee_out(db, row) for row in rows]


@router.post("/organization-links", status_code=201)
def create_organization_link(payload: OrganizationLinkCreate, db: Session = Depends(get_tenant_db),
                             context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    _organization(db, payload.company_organization_id, models.OrgType.COMPANY)
    _organization(db, payload.dormitory_organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, payload.company_organization_id, write=True)
    require_organization_access(db, context, payload.dormitory_organization_id, write=True)
    link = models.DormitoryOrganizationLink(
        id=uuid.uuid4().hex, company_organization_id=payload.company_organization_id,
        dormitory_organization_id=payload.dormitory_organization_id, is_active=True,
    )
    db.add(link)
    _security_audit(db, context, "DORMITORY_ORGANIZATION_LINK_CREATED", "dormitory_organization_link", link.id,
                    f"company={payload.company_organization_id};dormitory={payload.dormitory_organization_id}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="企业与宿舍组织关系已存在") from exc
    return {"id": link.id, "company_organization_id": link.company_organization_id,
            "dormitory_organization_id": link.dormitory_organization_id, "is_active": link.is_active}


@router.post("/beds", status_code=201)
def create_bed(payload: BedCreate, db: Session = Depends(get_tenant_db),
               context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    room = db.get(models.Room, payload.room_id)
    building = db.get(models.Building, room.building_id) if room else None
    if building is None:
        raise HTTPException(status_code=404, detail="宿舍房间不存在")
    _organization(db, building.organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, building.organization_id, write=True)
    bed = models.DormitoryBed(id=uuid.uuid4().hex, room_id=room.id, bed_code=_reason(payload.bed_code))
    db.add(bed)
    _security_audit(db, context, "DORMITORY_BED_CREATED", "dormitory_bed", bed.id,
                    f"room_id={room.id};bed_code={bed.bed_code}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="房间内床位编号已存在") from exc
    return {"id": bed.id, "room_id": bed.room_id, "bed_code": bed.bed_code, "status": bed.status}


@router.get("/beds")
def list_beds(dormitory_organization_id: str, db: Session = Depends(get_tenant_db),
              context: TenantContext = Depends(get_tenant_context)):
    _organization(db, dormitory_organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, dormitory_organization_id)
    rows = db.query(models.DormitoryBed, models.Room, models.Building).join(
        models.Room, models.DormitoryBed.room_id == models.Room.id
    ).join(models.Building, models.Room.building_id == models.Building.id).filter(
        models.Building.organization_id == dormitory_organization_id
    ).order_by(models.Building.name, models.Room.code, models.DormitoryBed.bed_code).all()
    result = []
    for bed, room, building in rows:
        active = db.query(models.DormitoryBedAssignment.id).filter(
            models.DormitoryBedAssignment.bed_id == bed.id,
            models.DormitoryBedAssignment.status == "ACTIVE",
        ).first() is not None
        result.append({"id": bed.id, "room_id": room.id, "room_code": room.code,
                       "building_name": building.name, "bed_code": bed.bed_code,
                       "status": bed.status, "occupied": active})
    return result


@router.patch("/beds/{bed_id}/status")
def change_bed_status(bed_id: str, payload: BedStatusChange, db: Session = Depends(get_tenant_db),
                      context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    bed, _, _, dormitory = _bed_and_dormitory(db, bed_id, lock=True)
    require_organization_access(db, context, dormitory.id, write=True)
    active = db.query(models.DormitoryBedAssignment.id).filter(
        models.DormitoryBedAssignment.bed_id == bed.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).first()
    if active and payload.status != "AVAILABLE":
        raise HTTPException(status_code=409, detail="床位仍有在住员工，不能停用或维修")
    previous_status = bed.status
    bed.status = payload.status
    _security_audit(db, context, "DORMITORY_BED_STATUS_CHANGED", "dormitory_bed", bed.id,
                    f"previous={previous_status};new={bed.status}")
    db.commit()
    return {"id": bed.id, "status": bed.status}


@router.post("/stay-requests", status_code=201)
def create_stay_request(payload: StayRequestCreate, db: Session = Depends(get_tenant_db),
                        context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    employee = _employee(db, payload.employee_profile_id)
    _organization(db, employee.organization_id, models.OrgType.COMPANY)
    _organization(db, payload.dormitory_organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, employee.organization_id, write=True)
    require_organization_access(db, context, payload.dormitory_organization_id)
    _ensure_link(db, employee.organization_id, payload.dormitory_organization_id)
    if employee.employment_status != "ACTIVE":
        raise HTTPException(status_code=409, detail="只有在职员工可以申请住宿")
    if payload.expected_end_date and payload.expected_end_date < payload.requested_start_date:
        raise HTTPException(status_code=422, detail="预计退宿日期不能早于入住日期")
    active_assignment = db.query(models.DormitoryBedAssignment.id).filter(
        models.DormitoryBedAssignment.employee_profile_id == employee.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).first()
    if active_assignment:
        raise HTTPException(status_code=409, detail="该员工已有有效住宿床位")
    pending = db.query(models.DormitoryStayRequest.id).filter(
        models.DormitoryStayRequest.employee_profile_id == employee.id,
        models.DormitoryStayRequest.status == "PENDING",
    ).first()
    if pending:
        raise HTTPException(status_code=409, detail="该员工已有待审批住宿申请")
    request = models.DormitoryStayRequest(
        id=uuid.uuid4().hex, employee_profile_id=employee.id,
        dormitory_organization_id=payload.dormitory_organization_id,
        requested_start_date=payload.requested_start_date,
        expected_end_date=payload.expected_end_date,
        request_reason=_reason(payload.request_reason), status="PENDING",
    )
    db.add(request)
    _event(db, employee.id, context.user_id, "REQUEST_CREATED",
           details={"request_id": request.id, "dormitory_organization_id": request.dormitory_organization_id,
                    "requested_start_date": request.requested_start_date.isoformat()})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该员工已有待审批住宿申请") from exc
    return {"id": request.id, "employee_profile_id": request.employee_profile_id,
            "dormitory_organization_id": request.dormitory_organization_id,
            "requested_start_date": request.requested_start_date,
            "expected_end_date": request.expected_end_date, "status": request.status,
            "request_reason": request.request_reason}


@router.get("/stay-requests")
def list_stay_requests(dormitory_organization_id: str,
                       status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED|CANCELLED)$"),
                       db: Session = Depends(get_tenant_db),
                       context: TenantContext = Depends(get_tenant_context)):
    _organization(db, dormitory_organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, dormitory_organization_id)
    query = db.query(models.DormitoryStayRequest).join(
        models.EmployeeProfile,
        models.DormitoryStayRequest.employee_profile_id == models.EmployeeProfile.id,
    ).filter(models.DormitoryStayRequest.dormitory_organization_id == dormitory_organization_id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.EmployeeProfile.organization_id.in_(allowed))
    if status:
        query = query.filter(models.DormitoryStayRequest.status == status)
    rows = query.order_by(models.DormitoryStayRequest.created_at.desc()).all()
    return [{"id": x.id, "employee_profile_id": x.employee_profile_id,
             "requested_start_date": x.requested_start_date, "expected_end_date": x.expected_end_date,
             "status": x.status, "request_reason": x.request_reason,
             "reviewed_by": x.reviewed_by, "reviewed_at": x.reviewed_at} for x in rows]


@router.post("/stay-requests/{request_id}/approve", status_code=201)
def approve_stay_request(request_id: str, payload: StayApprove,
                         db: Session = Depends(get_tenant_db),
                         context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    request = db.query(models.DormitoryStayRequest).filter(
        models.DormitoryStayRequest.id == request_id
    ).with_for_update().one_or_none()
    if request is None:
        raise HTTPException(status_code=404, detail="住宿申请不存在")
    if request.status != "PENDING":
        raise HTTPException(status_code=409, detail="住宿申请已处理")
    employee = _employee(db, request.employee_profile_id, lock=True)
    if employee.employment_status != "ACTIVE":
        raise HTTPException(status_code=409, detail="员工已离职或非在职状态")
    require_organization_access(db, context, employee.organization_id, write=True)
    require_organization_access(db, context, request.dormitory_organization_id, write=True)
    _ensure_link(db, employee.organization_id, request.dormitory_organization_id)
    bed, _, _, dormitory = _bed_and_dormitory(db, payload.bed_id, lock=True)
    if dormitory.id != request.dormitory_organization_id:
        raise HTTPException(status_code=409, detail="床位不属于申请指定的宿舍组织")
    if bed.status != "AVAILABLE":
        raise HTTPException(status_code=409, detail="床位不可分配")
    occupied = db.query(models.DormitoryBedAssignment.id).filter(
        models.DormitoryBedAssignment.bed_id == bed.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).first()
    employee_occupied = db.query(models.DormitoryBedAssignment.id).filter(
        models.DormitoryBedAssignment.employee_profile_id == employee.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).first()
    if occupied or employee_occupied:
        raise HTTPException(status_code=409, detail="床位已被占用或员工已有有效床位")
    assignment = models.DormitoryBedAssignment(
        id=uuid.uuid4().hex, bed_id=bed.id, employee_profile_id=employee.id,
        stay_request_id=request.id, start_date=request.requested_start_date,
        expected_end_date=request.expected_end_date,
        status="ACTIVE", assigned_by=context.user_id,
    )
    request.status = "APPROVED"
    request.reviewed_by = context.user_id
    request.reviewed_at = datetime.now(timezone.utc)
    db.add(assignment)
    _event(db, employee.id, context.user_id, "BED_ASSIGNED", assignment.id, bed.id,
           {"request_id": request.id, "reason": _reason(payload.reason)})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="床位或员工已被其他并发操作分配") from exc
    return _assignment_out(db, assignment)


@router.post("/stay-requests/{request_id}/reject")
def reject_stay_request(request_id: str, payload: StayReject,
                        db: Session = Depends(get_tenant_db),
                        context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    request = db.query(models.DormitoryStayRequest).filter(
        models.DormitoryStayRequest.id == request_id
    ).with_for_update().one_or_none()
    if request is None:
        raise HTTPException(status_code=404, detail="住宿申请不存在")
    if request.status != "PENDING":
        raise HTTPException(status_code=409, detail="住宿申请已处理")
    employee = _employee(db, request.employee_profile_id)
    require_organization_access(db, context, employee.organization_id, write=True)
    require_organization_access(db, context, request.dormitory_organization_id, write=True)
    request.status = "REJECTED"
    request.reviewed_by = context.user_id
    request.reviewed_at = datetime.now(timezone.utc)
    _event(db, employee.id, context.user_id, "REQUEST_REJECTED",
           details={"request_id": request.id, "reason": _reason(payload.reason)})
    db.commit()
    return {"id": request.id, "status": request.status, "reviewed_by": request.reviewed_by}


@router.get("/assignments")
def list_assignments(dormitory_organization_id: str,
                     status: str | None = Query(default=None, pattern="^(ACTIVE|ENDED)$"),
                     db: Session = Depends(get_tenant_db),
                     context: TenantContext = Depends(get_tenant_context)):
    _organization(db, dormitory_organization_id, models.OrgType.DORMITORY)
    require_organization_access(db, context, dormitory_organization_id)
    query = db.query(models.DormitoryBedAssignment).join(
        models.DormitoryBed, models.DormitoryBedAssignment.bed_id == models.DormitoryBed.id
    ).join(models.Room, models.DormitoryBed.room_id == models.Room.id).join(
        models.Building, models.Room.building_id == models.Building.id
    ).join(models.EmployeeProfile,
           models.DormitoryBedAssignment.employee_profile_id == models.EmployeeProfile.id
    ).filter(models.Building.organization_id == dormitory_organization_id)
    allowed = accessible_organization_ids(db, context)
    if allowed is not None:
        query = query.filter(models.EmployeeProfile.organization_id.in_(allowed))
    if status:
        query = query.filter(models.DormitoryBedAssignment.status == status)
    rows = query.order_by(models.DormitoryBedAssignment.start_date.desc()).all()
    return [_assignment_out(db, x) for x in rows]


@router.post("/assignments/{assignment_id}/move")
def move_bed_assignment(assignment_id: str, payload: BedMove,
                        db: Session = Depends(get_tenant_db),
                        context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    assignment = db.query(models.DormitoryBedAssignment).filter(
        models.DormitoryBedAssignment.id == assignment_id
    ).with_for_update().one_or_none()
    if assignment is None:
        raise HTTPException(status_code=404, detail="床位分配记录不存在")
    if assignment.status != "ACTIVE":
        raise HTTPException(status_code=409, detail="只有有效床位分配可以调宿")
    if payload.effective_date <= assignment.start_date:
        raise HTTPException(status_code=422, detail="调宿日期必须晚于原床位入住日期")
    employee = _employee(db, assignment.employee_profile_id, lock=True)
    if employee.employment_status != "ACTIVE":
        raise HTTPException(status_code=409, detail="非在职员工不能调宿")
    old_bed, _, _, old_dorm = _bed_and_dormitory(db, assignment.bed_id, lock=True)
    new_bed, _, _, new_dorm = _bed_and_dormitory(db, payload.new_bed_id, lock=True)
    if new_bed.id == old_bed.id:
        raise HTTPException(status_code=409, detail="新床位不能与当前床位相同")
    require_organization_access(db, context, employee.organization_id, write=True)
    require_organization_access(db, context, old_dorm.id, write=True)
    require_organization_access(db, context, new_dorm.id, write=True)
    _ensure_link(db, employee.organization_id, new_dorm.id)
    if new_bed.status != "AVAILABLE":
        raise HTTPException(status_code=409, detail="目标床位不可分配")
    occupied = db.query(models.DormitoryBedAssignment.id).filter(
        models.DormitoryBedAssignment.bed_id == new_bed.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).first()
    if occupied:
        raise HTTPException(status_code=409, detail="目标床位已被占用")
    assignment.status = "ENDED"
    assignment.end_date = payload.effective_date - timedelta(days=1)
    assignment.ended_by = context.user_id
    assignment.end_reason = _reason(payload.reason)
    new_assignment = models.DormitoryBedAssignment(
        id=uuid.uuid4().hex, bed_id=new_bed.id, employee_profile_id=employee.id,
        start_date=payload.effective_date,
        expected_end_date=(assignment.expected_end_date if assignment.expected_end_date is None or assignment.expected_end_date >= payload.effective_date else None),
        status="ACTIVE", assigned_by=context.user_id,
    )
    db.add(new_assignment)
    _event(db, employee.id, context.user_id, "BED_TRANSFERRED_OUT", assignment.id, old_bed.id,
           {"to_bed_id": new_bed.id, "effective_date": payload.effective_date.isoformat(), "reason": _reason(payload.reason)})
    _event(db, employee.id, context.user_id, "BED_TRANSFERRED_IN", new_assignment.id, new_bed.id,
           {"from_bed_id": old_bed.id, "effective_date": payload.effective_date.isoformat(), "reason": _reason(payload.reason)})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="目标床位或员工已被并发分配") from exc
    return {"ended_assignment": _assignment_out(db, assignment), "new_assignment": _assignment_out(db, new_assignment)}


@router.post("/assignments/{assignment_id}/checkout")
def checkout_bed_assignment(assignment_id: str, payload: BedCheckout,
                            db: Session = Depends(get_tenant_db),
                            context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    assignment = db.query(models.DormitoryBedAssignment).filter(
        models.DormitoryBedAssignment.id == assignment_id
    ).with_for_update().one_or_none()
    if assignment is None:
        raise HTTPException(status_code=404, detail="床位分配记录不存在")
    if assignment.status != "ACTIVE":
        raise HTTPException(status_code=409, detail="床位分配已经结束")
    if payload.end_date < assignment.start_date:
        raise HTTPException(status_code=422, detail="退宿日期不能早于入住日期")
    employee = _employee(db, assignment.employee_profile_id)
    bed, _, _, dorm = _bed_and_dormitory(db, assignment.bed_id, lock=True)
    require_organization_access(db, context, employee.organization_id, write=True)
    require_organization_access(db, context, dorm.id, write=True)
    assignment.status = "ENDED"
    assignment.end_date = payload.end_date
    assignment.ended_by = context.user_id
    assignment.end_reason = _reason(payload.reason)
    _event(db, employee.id, context.user_id, "BED_CHECKED_OUT", assignment.id, bed.id,
           {"end_date": payload.end_date.isoformat(), "reason": _reason(payload.reason)})
    db.commit()
    return _assignment_out(db, assignment)


@router.post("/employees/{employee_id}/offboard")
def offboard_employee(employee_id: str, payload: EmployeeOffboard,
                      db: Session = Depends(get_tenant_db),
                      context: TenantContext = Depends(get_tenant_context)):
    _require_hr_admin(context)
    employee = _employee(db, employee_id, lock=True)
    require_organization_access(db, context, employee.organization_id, write=True)
    if employee.employment_status == "LEFT":
        raise HTTPException(status_code=409, detail="员工已经办理离职")
    if payload.left_on < employee.hired_on:
        raise HTTPException(status_code=422, detail="离职日期不能早于入职日期")
    person = db.get(models.Person, employee.person_id)
    active_assignment = db.query(models.DormitoryBedAssignment).filter(
        models.DormitoryBedAssignment.employee_profile_id == employee.id,
        models.DormitoryBedAssignment.status == "ACTIVE",
    ).with_for_update().one_or_none()
    bed_id = None
    assignment_id = None
    if active_assignment:
        if payload.left_on < active_assignment.start_date:
            raise HTTPException(status_code=409, detail="离职日期早于当前住宿开始日期")
        active_assignment.status = "ENDED"
        active_assignment.end_date = payload.left_on
        active_assignment.ended_by = context.user_id
        active_assignment.end_reason = "员工离职：" + _reason(payload.reason)
        bed_id = active_assignment.bed_id
        assignment_id = active_assignment.id
        _, _, _, assigned_dormitory = _bed_and_dormitory(db, bed_id, lock=True)
        require_organization_access(db, context, assigned_dormitory.id, write=True)
    revoked_credentials = 0
    if person:
        person.is_active = False
        credentials = db.query(models.AccessCredential).filter(
            models.AccessCredential.person_id == person.id,
            models.AccessCredential.status == models.CredentialStatus.ACTIVE,
        ).with_for_update().all()
        for credential in credentials:
            credential_room = db.get(models.Room, credential.room_id)
            credential_building = db.get(models.Building, credential_room.building_id) if credential_room else None
            if credential_building is None:
                raise HTTPException(status_code=409, detail="员工存在无法解析所属组织的门禁凭证，需先人工核验")
            require_organization_access(db, context, credential_building.organization_id, write=True)
            credential.status = models.CredentialStatus.REVOKED
            revoked_credentials += 1
    employee.employment_status = "LEFT"
    employee.left_on = payload.left_on
    _event(db, employee.id, context.user_id, "EMPLOYEE_OFFBOARDED",
           assignment_id, bed_id, {"left_on": payload.left_on.isoformat(), "reason": _reason(payload.reason)})
    db.add(SecurityAuditEvent(
        id=uuid.uuid4().hex, actor_user_id=context.user_id,
        action="EMPLOYEE_OFFBOARDED", resource_type="employee_profile",
        resource_id=employee.id, outcome="SUCCESS",
        details="离职并联动结束住宿、停用人员及撤销门禁凭证",
    ))
    db.commit()
    return {"employee_id": employee.id, "employment_status": employee.employment_status,
            "left_on": employee.left_on, "ended_assignment_id": assignment_id,
            "access_credentials_revoked": revoked_credentials}


@router.get("/employees/{employee_id}/events")
def list_employee_stay_events(employee_id: str, db: Session = Depends(get_tenant_db),
                              context: TenantContext = Depends(get_tenant_context)):
    employee = _employee(db, employee_id)
    require_organization_access(db, context, employee.organization_id)
    rows = db.query(models.DormitoryStayEvent).filter(
        models.DormitoryStayEvent.employee_profile_id == employee.id
    ).order_by(models.DormitoryStayEvent.created_at.desc(), models.DormitoryStayEvent.id.desc()).all()
    return [{"id": x.id, "assignment_id": x.assignment_id, "employee_profile_id": x.employee_profile_id,
             "bed_id": x.bed_id, "action": x.action, "actor_id": x.actor_id,
             "details": x.details, "created_at": x.created_at} for x in rows]
