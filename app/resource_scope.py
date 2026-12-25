"""Shared organization-level authorization for tenant business resources."""
from fastapi import HTTPException
from sqlalchemy import or_

from app import models
from app.access_control import (
    ADMIN_ROLES,
    accessible_organization_ids,
    require_organization_access,
)


def require_room_access(db, context, room_id: str, *, write: bool = False):
    room = db.get(models.Room, room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    building = db.get(models.Building, room.building_id)
    if building is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    require_organization_access(db, context, building.organization_id, write=write)
    return room, building


def require_person_access(db, context, person_id: str, *, write: bool = False):
    person = db.get(models.Person, person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="人员不存在")
    if person.organization_id:
        require_organization_access(db, context, person.organization_id, write=write)
    elif not (context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES):
        raise HTTPException(status_code=404, detail="人员不存在")
    return person


def require_invoice_access(db, context, invoice: models.Invoice, *, write: bool = False):
    if invoice.organization_id:
        require_organization_access(db, context, invoice.organization_id, write=write)
    elif invoice.room_id:
        require_room_access(db, context, invoice.room_id, write=write)
    elif invoice.person_id:
        require_person_access(db, context, invoice.person_id, write=write)
    elif not (context.is_platform_super_admin or context.tenant_role in ADMIN_ROLES):
        raise HTTPException(status_code=404, detail="账单不存在")
    return invoice


def scope_invoice_query(query, context):
    """Filter invoice reads by organization grants, including room/person invoices."""
    allowed = accessible_organization_ids(query.session, context)
    if allowed is None:
        return query
    return (
        query.outerjoin(models.Room, models.Invoice.room_id == models.Room.id)
        .outerjoin(models.Building, models.Room.building_id == models.Building.id)
        .outerjoin(models.Person, models.Invoice.person_id == models.Person.id)
        .filter(or_(
            models.Invoice.organization_id.in_(allowed),
            models.Building.organization_id.in_(allowed),
            models.Person.organization_id.in_(allowed),
        ))
    )
