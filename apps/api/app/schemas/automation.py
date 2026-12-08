from datetime import datetime
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

TriggerEvent = Literal["lead.created", "lead.status_changed", "deal.created", "deal.stage_changed"]
ConditionOperator = Literal["eq", "neq", "in", "contains"]

class AutomationCondition(BaseModel):
    field: str = Field(min_length=1, max_length=80)
    operator: ConditionOperator = "eq"
    value: Any

class AutomationAction(BaseModel):
    type: Literal["create_activity", "update_lead_status", "assign_lead"]
    config: dict[str, Any] = Field(default_factory=dict)

class AutomationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    trigger_event: TriggerEvent
    conditions: list[AutomationCondition] = Field(default_factory=list, max_length=10)
    actions: list[AutomationAction] = Field(min_length=1, max_length=10)
    is_active: bool = True

    @field_validator("actions")
    @classmethod
    def validate_actions(cls, actions):
        for action in actions:
            config = action.config
            if action.type == "create_activity":
                if not isinstance(config.get("summary"), str) or not config["summary"].strip() or len(config["summary"]) > 240:
                    raise ValueError("create_activity requires a summary of 1-240 characters")
            elif action.type == "update_lead_status":
                if config.get("status") not in {"new", "contacted", "qualified", "disqualified"}:
                    raise ValueError("update_lead_status requires a valid lead status")
            elif action.type == "assign_lead" and not config.get("user_id"):
                raise ValueError("assign_lead requires user_id")
        return actions

class AutomationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    conditions: list[AutomationCondition] | None = Field(default=None, max_length=10)
    actions: list[AutomationAction] | None = Field(default=None, min_length=1, max_length=10)
    is_active: bool | None = None

class AutomationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: str | None
    trigger_event: str
    conditions: list[dict]
    actions: list[dict]
    is_active: bool
    created_at: datetime
    updated_at: datetime

class AutomationRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    automation_id: UUID | None
    trigger_event: str
    status: str
    attempts: int
    trigger_data: dict
    result_data: dict | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
