import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.security import create_access_token
from app.db.session import get_db
from app.deps.auth import get_current_membership, get_current_user, require_roles
from app.models.membership import Membership
from app.models.pipeline_stage import PipelineStage
from app.models.user import User
from app.models.workspace import Workspace
from app.schemas.auth import WorkspaceSummary
from app.schemas.workspace import MemberCreate, MemberRead, MemberRoleUpdate, WorkspaceCreate, WorkspaceRead

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceSummary])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Workspace, Membership.role).join(Membership).where(Membership.user_id == user.id)).all()
    return [WorkspaceSummary(id=w.id, name=w.name, slug=w.slug, role=role) for w, role in rows]


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    base = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:100] or "workspace"
    workspace = Workspace(name=payload.name.strip(), slug=f"{base}-{uuid.uuid4().hex[:8]}")
    db.add(workspace)
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role="owner"))
    defaults = [("Qualification",0,10,False,False),("Discovery",1,25,False,False),
                ("Proposal",2,60,False,False),("Negotiation",3,85,False,False),
                ("Won",4,100,True,False),("Lost",5,0,False,True)]
    for name, position, probability, won, lost in defaults:
        db.add(PipelineStage(workspace_id=workspace.id, name=name, position=position,
                             probability=probability, is_won=won, is_lost=lost))
    db.commit()
    db.refresh(workspace)
    return WorkspaceRead(id=workspace.id, name=workspace.name, slug=workspace.slug, role="owner")


@router.get("/{workspace_id}/members", response_model=list[MemberRead])
def list_members(workspace_id: uuid.UUID, membership: Membership = Depends(get_current_membership),
                 db: Session = Depends(get_db)):
    if membership.workspace_id != workspace_id:
        raise HTTPException(status_code=403, detail="Workspace context mismatch")
    rows = db.execute(select(User, Membership.role).join(Membership, Membership.user_id == User.id)
                       .where(Membership.workspace_id == workspace_id)).all()
    return [MemberRead(user={"id": u.id, "email": u.email, "full_name": u.full_name}, role=role) for u, role in rows]


@router.post("/{workspace_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
def add_member(workspace_id: uuid.UUID, payload: MemberCreate,
               membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    if membership.workspace_id != workspace_id:
        raise HTTPException(status_code=403, detail="Workspace context mismatch")
    if membership.role == "admin" and payload.role == "admin":
        raise HTTPException(status_code=403, detail="Only an owner can add another administrator")
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None:
        raise HTTPException(status_code=404, detail="User must register before being added to a workspace")
    existing = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == workspace_id))
    if existing:
        raise HTTPException(status_code=409, detail="User is already a workspace member")
    member = Membership(user_id=user.id, workspace_id=workspace_id, role=payload.role)
    db.add(member); db.commit()
    return MemberRead(user={"id": user.id, "email": user.email, "full_name": user.full_name}, role=member.role)


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberRead)
def update_member_role(workspace_id: uuid.UUID, user_id: uuid.UUID, payload: MemberRoleUpdate,
                       membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    if membership.workspace_id != workspace_id:
        raise HTTPException(status_code=403, detail="Workspace context mismatch")
    target = db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.workspace_id == workspace_id))
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if target.role == "owner":
        raise HTTPException(status_code=400, detail="Owner role cannot be changed here")
    if membership.role == "admin" and payload.role == "admin":
        raise HTTPException(status_code=403, detail="Only an owner can promote an administrator")
    target.role = payload.role
    db.commit()
    user = db.get(User, user_id)
    return MemberRead(user={"id": user.id, "email": user.email, "full_name": user.full_name}, role=target.role)


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(workspace_id: uuid.UUID, user_id: uuid.UUID,
                  membership: Membership = Depends(require_roles("owner", "admin")), db: Session = Depends(get_db)):
    if membership.workspace_id != workspace_id:
        raise HTTPException(status_code=403, detail="Workspace context mismatch")
    target = db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.workspace_id == workspace_id))
    if target is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if target.role == "owner":
        raise HTTPException(status_code=400, detail="Transfer ownership before removing the owner")
    if membership.role == "admin" and target.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot remove other administrators")
    db.delete(target); db.commit()
    from fastapi import Response
    return Response(status_code=204)
