import re
import unicodedata
import uuid
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps.auth import get_current_user, get_current_membership, require_roles
from app.models.activity import Activity
from app.models.company import Company
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.ticket import Ticket
from app.models.quote import Quote
from app.models.lead import Lead
from app.models.membership import Membership
from app.models.user import User
from app.schemas.customer import CompanyCreate, CompanyRead, CompanyUpdate, ContactCreate, ContactRead, ContactUpdate

router = APIRouter(tags=["companies and contacts"])

def _normalized_text(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def _normalized_domain(value: str | None) -> str:
    raw = (value or "").strip().casefold()
    if not raw:
        return ""
    candidate = raw if "://" in raw else f"//{raw}"
    host = urlsplit(candidate).hostname or raw.split("/")[0]
    return host.removeprefix("www.").rstrip(".")


def _normalized_phone(value: str | None) -> str:
    return re.sub(r"\\D", "", value or "")



def _company(db: Session, workspace_id: uuid.UUID, company_id: uuid.UUID) -> Company:
    row = db.scalar(select(Company).where(Company.id == company_id, Company.workspace_id == workspace_id))
    if row is None: raise HTTPException(status_code=404, detail="Company not found")
    return row

def _contact(db: Session, workspace_id: uuid.UUID, contact_id: uuid.UUID) -> Contact:
    row = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.workspace_id == workspace_id))
    if row is None: raise HTTPException(status_code=404, detail="Contact not found")
    return row

def _validate_company(db: Session, workspace_id: uuid.UUID, company_id: uuid.UUID | None) -> None:
    if company_id and db.scalar(select(Company.id).where(Company.id == company_id, Company.workspace_id == workspace_id)) is None:
        raise HTTPException(status_code=422, detail="Company must belong to this workspace")

def _audit(db: Session, workspace_id: uuid.UUID, actor_id: uuid.UUID, kind: str, entity_id: uuid.UUID, action: str, summary: str) -> None:
    db.add(Activity(workspace_id=workspace_id, actor_user_id=actor_id, entity_type=kind, entity_id=entity_id, action=action, summary=summary))


def _combine_notes(target_notes: str | None, source_notes: str | None) -> str | None:
    if not source_notes: return target_notes
    if not target_notes: return source_notes
    if source_notes.strip() in target_notes: return target_notes
    return f"{target_notes.rstrip()}\n\n--- Merged record notes ---\n{source_notes.strip()}"


def _merge_company(db: Session, workspace_id: uuid.UUID, source: Company, target: Company, actor_id: uuid.UUID) -> Company:
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="Choose two different companies")
    # Move contacts and all first-class CRM relationships before deleting source.
    for contact in db.scalars(select(Contact).where(Contact.workspace_id == workspace_id, Contact.company_id == source.id)).all():
        contact.company_id = target.id
    for model in (Lead, Deal, Ticket, Quote):
        for row in db.scalars(select(model).where(model.workspace_id == workspace_id, model.company_id == source.id)).all():
            row.company_id = target.id
    # Preserve useful source attributes where the surviving record is blank.
    for field in ("domain", "industry", "website", "phone", "employee_count"):
        if not getattr(target, field) and getattr(source, field):
            setattr(target, field, getattr(source, field))
    target.notes = _combine_notes(target.notes, source.notes)
    _audit(db, workspace_id, actor_id, "company", target.id, "merged", f"Merged company {source.name} into {target.name}")
    _audit(db, workspace_id, actor_id, "company", source.id, "merged_into", f"Merged into company {target.name}")
    db.delete(source)
    return target


def _merge_counts(db: Session, workspace_id: uuid.UUID, model, field: str, record_id: uuid.UUID) -> dict:
    counts = {}
    for key, linked_model in (("leads", Lead), ("deals", Deal), ("tickets", Ticket), ("quotes", Quote)):
        counts[key] = db.scalar(select(func.count()).select_from(linked_model).where(
            linked_model.workspace_id == workspace_id, getattr(linked_model, field) == record_id)) or 0
    if model is Company:
        counts["contacts"] = db.scalar(select(func.count()).select_from(Contact).where(
            Contact.workspace_id == workspace_id, Contact.company_id == record_id)) or 0
    return counts


def _merge_preview(source, target, fields, counts, conflicts=None):
    rows = []
    for field in fields:
        left, right = getattr(source, field), getattr(target, field)
        result = _combine_notes(right, left) if field == "notes" else (right if right not in (None, "") else left)
        decision = "combine_notes" if field == "notes" and left and right else ("keep_target" if right not in (None, "") else "use_source")
        rows.append({"field": field, "source": left, "target": right, "result": result, "decision": decision})
    return {"source": {"id": str(source.id), "name": getattr(source, "name", None) or
                       f"{getattr(source, 'first_name', '')} {getattr(source, 'last_name', '')}".strip()},
            "target": {"id": str(target.id), "name": getattr(target, "name", None) or
                       f"{getattr(target, 'first_name', '')} {getattr(target, 'last_name', '')}".strip()},
            "fields": rows, "counts": counts, "conflicts": conflicts or [], "can_merge": not conflicts}


@router.get("/companies/{company_id}/merge-preview")
def company_merge_preview(company_id: uuid.UUID, target_company_id: uuid.UUID,
                          membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    source = _company(db, membership.workspace_id, company_id)
    target = _company(db, membership.workspace_id, target_company_id)
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="Choose two different companies")
    return _merge_preview(source, target, ("name", "domain", "industry", "website", "phone", "employee_count", "notes"),
                          _merge_counts(db, membership.workspace_id, Company, "company_id", source.id))


@router.get("/contacts/{contact_id}/merge-preview")
def contact_merge_preview(contact_id: uuid.UUID, target_contact_id: uuid.UUID,
                          membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    source = _contact(db, membership.workspace_id, contact_id)
    target = _contact(db, membership.workspace_id, target_contact_id)
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="Choose two different contacts")
    conflicts = []
    if source.email.casefold() == target.email.casefold():
        conflicts.append("Contacts share an email; resolve the email conflict before merging")
    if source.company_id and target.company_id and source.company_id != target.company_id:
        conflicts.append("Contacts belong to different companies; reconcile company ownership before merging")
    return _merge_preview(source, target, ("first_name", "last_name", "email", "phone", "job_title", "notes"),
                          _merge_counts(db, membership.workspace_id, Contact, "contact_id", source.id), conflicts)


@router.get("/companies/duplicates")
def company_duplicates(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Company).where(Company.workspace_id == membership.workspace_id).order_by(Company.name)).all())
    candidates = []
    for index, left in enumerate(rows):
        for right in rows[index + 1:]:
            left_domain, right_domain = _normalized_domain(left.domain), _normalized_domain(right.domain)
            basis = None
            confidence = 0
            if left_domain and right_domain and left_domain == right_domain:
                basis, confidence = "matching_domain", 100
            elif _normalized_text(left.name) and _normalized_text(left.name) == _normalized_text(right.name):
                basis, confidence = "matching_name", 98
            if basis:
                candidates.append({"source_id": str(right.id), "source_name": right.name,
                                   "target_id": str(left.id), "target_name": left.name,
                                   "match_basis": basis, "confidence": confidence})
    return candidates[:250]


@router.get("/contacts/duplicates")
def contact_duplicates(membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Contact).where(Contact.workspace_id == membership.workspace_id).order_by(Contact.email)).all())
    candidates = []
    for index, left in enumerate(rows):
        for right in rows[index + 1:]:
            basis = None
            confidence = 0
            if left.email.strip().casefold() == right.email.strip().casefold():
                basis, confidence = "matching_email", 100
            else:
                left_phone, right_phone = _normalized_phone(left.phone), _normalized_phone(right.phone)
                same_name = (_normalized_text(left.first_name) == _normalized_text(right.first_name)
                             and _normalized_text(left.last_name) == _normalized_text(right.last_name))
                if len(left_phone) >= 7 and left_phone == right_phone and same_name:
                    basis, confidence = "matching_name_and_phone", 95
            if basis:
                candidates.append({"source_id": str(right.id), "source_name": f"{right.first_name} {right.last_name}",
                                   "target_id": str(left.id), "target_name": f"{left.first_name} {left.last_name}",
                                   "match_basis": basis, "confidence": confidence})
    return candidates[:250]


@router.post("/companies/{company_id}/merge", response_model=CompanyRead)
def merge_company(company_id: uuid.UUID, target_company_id: uuid.UUID, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    source = _company(db, membership.workspace_id, company_id)
    target = _company(db, membership.workspace_id, target_company_id)
    row = _merge_company(db, membership.workspace_id, source, target, user.id)
    db.commit(); db.refresh(row)
    return row

@router.post("/contacts/{contact_id}/merge", response_model=ContactRead)
def merge_contact(contact_id: uuid.UUID, target_contact_id: uuid.UUID, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    source = _contact(db, membership.workspace_id, contact_id)
    target = _contact(db, membership.workspace_id, target_contact_id)
    if source.id == target.id:
        raise HTTPException(status_code=422, detail="Choose two different contacts")
    if source.email.casefold() == target.email.casefold():
        raise HTTPException(status_code=409, detail="Contacts share an email; resolve the email conflict before merging")
    if source.company_id and target.company_id and source.company_id != target.company_id:
        raise HTTPException(status_code=409, detail="Contacts belong to different companies; reconcile company ownership before merging")
    if not target.company_id and source.company_id:
        target.company_id = source.company_id
    for field in ("phone", "job_title"):
        if not getattr(target, field) and getattr(source, field):
            setattr(target, field, getattr(source, field))
    target.notes = _combine_notes(target.notes, source.notes)
    for model in (Lead, Deal, Ticket, Quote):
        for row in db.scalars(select(model).where(model.workspace_id == membership.workspace_id, model.contact_id == source.id)).all():
            row.contact_id = target.id
            if row.company_id is None and target.company_id:
                row.company_id = target.company_id
    _audit(db, membership.workspace_id, user.id, "contact", target.id, "merged", f"Merged contact {source.first_name} {source.last_name} into {target.first_name} {target.last_name}")
    _audit(db, membership.workspace_id, user.id, "contact", source.id, "merged_into", f"Merged into contact {target.first_name} {target.last_name}")
    db.delete(source); db.commit(); db.refresh(target)
    return target

@router.get("/companies", response_model=list[CompanyRead])
def list_companies(search: str | None = Query(default=None, max_length=180), limit: int = Query(default=100, ge=1, le=250),
                   offset: int = Query(default=0, ge=0), membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    q = select(Company).where(Company.workspace_id == membership.workspace_id).order_by(Company.name).limit(limit).offset(offset)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(Company.name.ilike(term) | Company.domain.ilike(term) | Company.industry.ilike(term))
    return list(db.scalars(q).all())

@router.post("/companies", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
def create_company(payload: CompanyCreate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    if db.scalar(select(Company.id).where(Company.workspace_id == membership.workspace_id, func.lower(Company.name) == payload.name.lower())):
        raise HTTPException(status_code=409, detail="A company with this name already exists in this workspace")
    row = Company(**payload.model_dump(), workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(row); db.flush()
    _audit(db, membership.workspace_id, user.id, "company", row.id, "created", f"Created company {row.name}")
    db.commit(); db.refresh(row); return row

@router.get("/companies/{company_id}", response_model=CompanyRead)
def get_company(company_id: uuid.UUID, membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return _company(db, membership.workspace_id, company_id)

@router.patch("/companies/{company_id}", response_model=CompanyRead)
def update_company(company_id: uuid.UUID, payload: CompanyUpdate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    row = _company(db, membership.workspace_id, company_id); changes = payload.model_dump(exclude_unset=True)
    if changes.get("name") and db.scalar(select(Company.id).where(Company.workspace_id == membership.workspace_id, func.lower(Company.name) == changes["name"].lower(), Company.id != row.id)):
        raise HTTPException(status_code=409, detail="A company with this name already exists in this workspace")
    for key, value in changes.items(): setattr(row, key, value)
    _audit(db, membership.workspace_id, user.id, "company", row.id, "updated", f"Updated company {row.name}")
    db.commit(); db.refresh(row); return row

@router.delete("/companies/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: uuid.UUID, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    row = _company(db, membership.workspace_id, company_id)
    _audit(db, membership.workspace_id, user.id, "company", row.id, "deleted", f"Deleted company {row.name}")
    for contact in db.scalars(select(Contact).where(Contact.workspace_id == membership.workspace_id, Contact.company_id == row.id)).all():
        contact.company_id = None
    # Explicitly detach references as well as declaring ON DELETE SET NULL.
    # This keeps behavior consistent on SQLite test/dev databases where FK
    # enforcement may not be enabled on every connection.
    for lead in db.scalars(select(Lead).where(Lead.workspace_id == membership.workspace_id, Lead.company_id == row.id)).all():
        lead.company_id = None
    for deal in db.scalars(select(Deal).where(Deal.workspace_id == membership.workspace_id, Deal.company_id == row.id)).all():
        deal.company_id = None
    for model in (Ticket, Quote):
        for linked in db.scalars(select(model).where(model.workspace_id == membership.workspace_id, model.company_id == row.id)).all():
            linked.company_id = None
    db.delete(row); db.commit(); return Response(status_code=204)

@router.get("/contacts", response_model=list[ContactRead])
def list_contacts(search: str | None = Query(default=None, max_length=180), company_id: uuid.UUID | None = None,
                  limit: int = Query(default=100, ge=1, le=250), offset: int = Query(default=0, ge=0),
                  membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    q = select(Contact).where(Contact.workspace_id == membership.workspace_id).order_by(Contact.last_name, Contact.first_name).limit(limit).offset(offset)
    if company_id: q = q.where(Contact.company_id == company_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.where(Contact.first_name.ilike(term) | Contact.last_name.ilike(term) | Contact.email.ilike(term) | Contact.job_title.ilike(term))
    return list(db.scalars(q).all())

@router.post("/contacts", response_model=ContactRead, status_code=status.HTTP_201_CREATED)
def create_contact(payload: ContactCreate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    _validate_company(db, membership.workspace_id, payload.company_id)
    if db.scalar(select(Contact.id).where(Contact.workspace_id == membership.workspace_id, func.lower(Contact.email) == payload.email.lower())):
        raise HTTPException(status_code=409, detail="A contact with this email already exists in this workspace")
    row = Contact(**payload.model_dump(), workspace_id=membership.workspace_id, created_by_user_id=user.id)
    db.add(row); db.flush()
    _audit(db, membership.workspace_id, user.id, "contact", row.id, "created", f"Created contact {row.first_name} {row.last_name}")
    db.commit(); db.refresh(row); return row

@router.get("/contacts/{contact_id}", response_model=ContactRead)
def get_contact(contact_id: uuid.UUID, membership: Membership = Depends(get_current_membership), db: Session = Depends(get_db)):
    return _contact(db, membership.workspace_id, contact_id)

@router.patch("/contacts/{contact_id}", response_model=ContactRead)
def update_contact(contact_id: uuid.UUID, payload: ContactUpdate, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin", "member")), db: Session = Depends(get_db)):
    row = _contact(db, membership.workspace_id, contact_id); changes = payload.model_dump(exclude_unset=True)
    if "company_id" in changes: _validate_company(db, membership.workspace_id, changes["company_id"])
    if changes.get("email") and db.scalar(select(Contact.id).where(Contact.workspace_id == membership.workspace_id, func.lower(Contact.email) == changes["email"].lower(), Contact.id != row.id)):
        raise HTTPException(status_code=409, detail="A contact with this email already exists in this workspace")
    for key, value in changes.items(): setattr(row, key, value)
    _audit(db, membership.workspace_id, user.id, "contact", row.id, "updated", f"Updated contact {row.first_name} {row.last_name}")
    db.commit(); db.refresh(row); return row

@router.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(contact_id: uuid.UUID, user: User = Depends(get_current_user), membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    row = _contact(db, membership.workspace_id, contact_id)
    _audit(db, membership.workspace_id, user.id, "contact", row.id, "deleted", f"Deleted contact {row.first_name} {row.last_name}")
    for lead in db.scalars(select(Lead).where(Lead.workspace_id == membership.workspace_id, Lead.contact_id == row.id)).all():
        lead.contact_id = None
    for deal in db.scalars(select(Deal).where(Deal.workspace_id == membership.workspace_id, Deal.contact_id == row.id)).all():
        deal.contact_id = None
    for model in (Ticket, Quote):
        for linked in db.scalars(select(model).where(model.workspace_id == membership.workspace_id, model.contact_id == row.id)).all():
            linked.contact_id = None
    db.delete(row); db.commit(); return Response(status_code=204)
