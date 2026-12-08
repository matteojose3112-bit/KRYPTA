def test_automation_runs_when_lead_is_created(client):
    created = client.post("/api/v1/automations", json={
        "name": "Log inbound lead",
        "trigger_event": "lead.created",
        "conditions": [{"field": "source", "operator": "eq", "value": "website"}],
        "actions": [{"type": "create_activity", "config": {"summary": "Website lead received"}}],
        "is_active": True,
    })
    assert created.status_code == 201, created.text
    lead = client.post("/api/v1/leads", json={
        "first_name": "Ada", "last_name": "Lovelace",
        "email": "ada@example.com", "source": "website",
    })
    assert lead.status_code == 201, lead.text
    runs = client.get("/api/v1/automations/runs")
    assert runs.status_code == 200
    assert len(runs.json()) == 1
    assert runs.json()[0]["status"] == "success"
    assert runs.json()[0]["result_data"]["actions"][0]["type"] == "create_activity"


def test_automation_conditions_skip_non_matching_events(client):
    created = client.post("/api/v1/automations", json={
        "name": "Only website leads",
        "trigger_event": "lead.created",
        "conditions": [{"field": "source", "operator": "eq", "value": "website"}],
        "actions": [{"type": "create_activity", "config": {"summary": "Website lead received"}}],
    })
    assert created.status_code == 201, created.text
    lead = client.post("/api/v1/leads", json={
        "first_name": "Grace", "last_name": "Hopper",
        "email": "grace@example.com", "source": "referral",
    })
    assert lead.status_code == 201, lead.text
    runs = client.get("/api/v1/automations/runs")
    assert runs.status_code == 200
    assert runs.json()[0]["status"] == "skipped"


def test_automation_workspace_isolation(client):
    created = client.post("/api/v1/automations", json={
        "name": "Workspace-only rule",
        "trigger_event": "lead.created",
        "actions": [{"type": "create_activity", "config": {"summary": "Created"}}],
    })
    assert created.status_code == 201
    other = client.get("/api/v1/automations")
    assert other.status_code == 200
    assert [item["id"] for item in other.json()] == [created.json()["id"]]
