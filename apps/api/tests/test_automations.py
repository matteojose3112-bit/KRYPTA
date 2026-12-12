from app.services.job_queue import process_next_job


def drain_jobs(client):
    while process_next_job(client.db_session_factory):
        pass


def test_automation_runs_when_lead_is_created(client):
    created = client.post("/api/v1/automations", json={
        "name": "Log inbound lead", "trigger_event": "lead.created",
        "conditions": [{"field": "source", "operator": "eq", "value": "website"}],
        "actions": [{"type": "create_activity", "config": {"summary": "Website lead received"}}],
        "is_active": True,
    })
    assert created.status_code == 201, created.text
    lead = client.post("/api/v1/leads", json={"first_name": "Ada", "last_name": "Lovelace",
        "email": "ada@example.com", "source": "website"})
    assert lead.status_code == 201, lead.text
    queued = client.get("/api/v1/automations/runs").json()
    assert queued[0]["status"] == "queued"
    drain_jobs(client)
    runs = client.get("/api/v1/automations/runs")
    assert runs.status_code == 200 and len(runs.json()) == 1
    assert runs.json()[0]["status"] == "success"
    assert runs.json()[0]["result_data"]["actions"][0]["type"] == "create_activity"


def test_automation_conditions_skip_non_matching_events(client):
    created = client.post("/api/v1/automations", json={
        "name": "Only website leads", "trigger_event": "lead.created",
        "conditions": [{"field": "source", "operator": "eq", "value": "website"}],
        "actions": [{"type": "create_activity", "config": {"summary": "Website lead received"}}],
    })
    assert created.status_code == 201, created.text
    lead = client.post("/api/v1/leads", json={"first_name": "Grace", "last_name": "Hopper",
        "email": "grace@example.com", "source": "referral"})
    assert lead.status_code == 201, lead.text
    drain_jobs(client)
    runs = client.get("/api/v1/automations/runs")
    assert runs.status_code == 200 and runs.json()[0]["status"] == "skipped"


def test_automation_workspace_isolation(client):
    created = client.post("/api/v1/automations", json={
        "name": "Workspace-only rule", "trigger_event": "lead.created",
        "actions": [{"type": "create_activity", "config": {"summary": "Created"}}],
    })
    assert created.status_code == 201
    other = client.get("/api/v1/automations")
    assert other.status_code == 200
    assert [item["id"] for item in other.json()] == [created.json()["id"]]


def test_queue_job_has_idempotency_and_retry_metadata(client):
    created = client.post("/api/v1/automations", json={
        "name": "Idempotent", "trigger_event": "lead.created",
        "actions": [{"type": "create_activity", "config": {"summary": "Created"}}],
    })
    assert created.status_code == 201
    lead = client.post("/api/v1/leads", json={"first_name": "Lin", "last_name": "Test",
        "email": "lin@example.com", "source": "test"})
    assert lead.status_code == 201
    from app.models.background_job import BackgroundJob
    with client.db_session_factory() as db:
        jobs = db.query(BackgroundJob).all()
        assert len(jobs) == 1
        assert jobs[0].status == "pending"
        assert jobs[0].max_attempts == 5
        assert jobs[0].idempotency_key


def test_operator_queue_metrics_are_workspace_scoped(client):
    rule = client.post("/api/v1/automations", json={
        "name": "Queue metrics rule", "trigger_event": "lead.created",
        "actions": [{"type": "create_activity", "config": {"summary": "Created"}}],
    })
    assert rule.status_code == 201
    lead = client.post("/api/v1/leads", json={
        "first_name": "Queue", "last_name": "Metric", "email": "queue-metric@example.com",
    })
    assert lead.status_code == 201

    metrics = client.get("/api/v1/automations/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["queue"]["pending"] == 1
    assert metrics.json()["queue"]["running"] == 0
    assert metrics.json()["queue"]["dead"] == 0
    assert metrics.json()["active_workers"] == 0
    assert metrics.json()["oldest_pending_at"] is not None
