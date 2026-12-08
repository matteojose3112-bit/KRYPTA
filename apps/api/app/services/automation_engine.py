import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.activity import Activity
from app.models.automation import Automation, AutomationRun
from app.models.lead import Lead
from app.models.membership import Membership
from app.services.job_queue import enqueue_job, job_idempotency_key

SUPPORTED_EVENTS = {"lead.created", "lead.status_changed", "deal.created", "deal.stage_changed"}
FIELD_ALLOWLIST = {
    "lead.created": {"id", "first_name", "last_name", "email", "company", "source", "status", "assigned_to_user_id"},
    "lead.status_changed": {"id", "first_name", "last_name", "email", "company", "source", "status", "previous_status", "assigned_to_user_id"},
    "deal.created": {"id", "title", "amount", "currency", "stage_id", "lead_id", "owner_user_id"},
    "deal.stage_changed": {"id", "title", "amount", "currency", "stage_id", "previous_stage_id", "lead_id", "owner_user_id"},
}


def _matches(conditions: list[dict], data: dict) -> bool:
    for condition in conditions:
        field = condition["field"]
        if field not in data:
            return False
        actual, expected = data[field], condition.get("value")
        operator = condition.get("operator", "eq")
        if operator == "eq" and actual != expected: return False
        if operator == "neq" and actual == expected: return False
        if operator == "in" and (not isinstance(expected, list) or actual not in expected): return False
        if operator == "contains" and (not isinstance(actual, str) or not isinstance(expected, str) or expected.lower() not in actual.lower()): return False
    return True


def _run_actions(db: Session, workspace_id: uuid.UUID, actions: list[dict], data: dict) -> list[dict]:
    results = []
    for action in actions:
        kind, config = action["type"], action.get("config", {})
        if kind == "create_activity":
            db.add(Activity(workspace_id=workspace_id, actor_user_id=None, entity_type="automation",
                entity_id=uuid.UUID(data["id"]) if data.get("id") else uuid.uuid4(), action="automation",
                summary=config["summary"][:240], details={"trigger": data.get("_event"), "record_id": data.get("id")}))
            results.append({"type": kind, "status": "completed"})
        elif kind in {"update_lead_status", "assign_lead"}:
            if data.get("_entity_type") != "lead" or not data.get("id"):
                raise ValueError(f"{kind} requires a lead trigger")
            lead = db.scalar(select(Lead).where(Lead.id == uuid.UUID(data["id"]), Lead.workspace_id == workspace_id))
            if lead is None: raise ValueError("Triggered lead no longer exists in this workspace")
            if kind == "update_lead_status":
                lead.status = config["status"]
            else:
                user_id = uuid.UUID(str(config["user_id"]))
                if db.scalar(select(Membership.id).where(Membership.workspace_id == workspace_id, Membership.user_id == user_id)) is None:
                    raise ValueError("Assigned user is not a member of this workspace")
                lead.assigned_to_user_id = user_id
            results.append({"type": kind, "status": "completed"})
        else:
            raise ValueError("Unsupported automation action")
    return results


def dispatch_event(db: Session, workspace_id: uuid.UUID, event: str, entity_type: str, payload: dict) -> list[AutomationRun]:
    if event not in SUPPORTED_EVENTS: return []
    safe_fields = FIELD_ALLOWLIST[event]
    data = {key: str(value) if isinstance(value, uuid.UUID) else value for key, value in payload.items() if key in safe_fields}
    automations = db.scalars(select(Automation).where(Automation.workspace_id == workspace_id,
        Automation.trigger_event == event, Automation.is_active.is_(True)).order_by(Automation.created_at)).all()
    runs = []
    for automation in automations:
        run = AutomationRun(workspace_id=workspace_id, automation_id=automation.id, trigger_event=event,
            status="queued", attempts=0, trigger_data=data)
        db.add(run)
        db.flush()
        key = job_idempotency_key(workspace_id, automation.id, event, str(data.get("id", run.id)))
        enqueue_job(db, workspace_id, "automation.run", {"run_id": str(run.id)}, key)
        runs.append(run)
    return runs


def execute_queued_run(db: Session, workspace_id: uuid.UUID, run_id: uuid.UUID) -> AutomationRun:
    run = db.scalar(select(AutomationRun).where(AutomationRun.id == run_id, AutomationRun.workspace_id == workspace_id).with_for_update())
    if run is None: raise ValueError("Automation execution no longer exists in this workspace")
    if run.status in {"success", "skipped"}:
        return run
    if run.automation_id is None: raise ValueError("Automation rule no longer exists")
    automation = db.scalar(select(Automation).where(Automation.id == run.automation_id, Automation.workspace_id == workspace_id))
    if automation is None: raise ValueError("Automation rule no longer exists")
    data = dict(run.trigger_data)
    data["_entity_type"] = "lead" if run.trigger_event.startswith("lead.") else "deal"
    data["_event"] = run.trigger_event
    run.status = "running"
    run.attempts += 1
    run.started_at = datetime.now(timezone.utc)
    try:
        with db.begin_nested():
            if not _matches(automation.conditions or [], data):
                run.status, run.result_data = "skipped", {"reason": "Conditions did not match"}
            else:
                run.result_data = {"actions": _run_actions(db, workspace_id, automation.actions, data)}
                run.status = "success"
            run.error_message = None
    except Exception as exc:
        run.status, run.error_message = "failed", str(exc)[:2000]
        raise
    run.finished_at = datetime.now(timezone.utc)
    return run


def retry_run(db: Session, workspace_id: uuid.UUID, run: AutomationRun) -> AutomationRun:
    if run.status != "failed" or run.automation_id is None:
        raise ValueError("Only failed runs with an existing automation can be retried")
    automation = db.scalar(select(Automation).where(Automation.id == run.automation_id, Automation.workspace_id == workspace_id))
    if automation is None: raise ValueError("Automation no longer exists")
    run.status, run.error_message, run.finished_at = "queued", None, None
    key = f"manual-retry:{run.id}:{uuid.uuid4()}"
    enqueue_job(db, workspace_id, "automation.run", {"run_id": str(run.id)}, key)
    return run
