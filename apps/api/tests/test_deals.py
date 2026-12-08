def test_default_pipeline_and_deal_lifecycle(client):
    stages = client.get("/api/v1/pipeline/stages")
    assert stages.status_code == 200
    assert [stage["name"] for stage in stages.json()] == [
        "Qualification", "Discovery", "Proposal", "Negotiation", "Won", "Lost"
    ]
    stage_id = stages.json()[0]["id"]
    lead = client.post("/api/v1/leads", json={
        "first_name": "Casey", "last_name": "Reed", "email": "casey@example.com"
    }).json()
    created = client.post("/api/v1/deals", json={
        "title": "Northstar annual contract", "amount": "12500.00", "currency": "USD",
        "stage_id": stage_id, "lead_id": lead["id"]
    })
    assert created.status_code == 201, created.text
    deal = created.json()
    assert deal["amount"] == "12500.00"
    assert len(client.get("/api/v1/deals").json()) == 1
    moved = client.patch(f"/api/v1/deals/{deal['id']}", json={"stage_id": stages.json()[2]["id"]})
    assert moved.status_code == 200
    assert moved.json()["stage_id"] == stages.json()[2]["id"]
    assert client.delete(f"/api/v1/deals/{deal['id']}").status_code == 204


def test_deal_rejects_foreign_workspace_stage(client):
    other = client.post("/api/v1/auth/register", json={
        "email": "pipeline-other@example.com", "full_name": "Other Pipeline",
        "password": "Pipeline-Password-123", "workspace_name": "Other"
    }).json()
    stage_id = client.get("/api/v1/pipeline/stages", headers={
        "Authorization": f"Bearer {other['access_token']}",
        "X-Workspace-ID": other["active_workspace_id"]
    }).json()[0]["id"]
    response = client.post("/api/v1/deals", json={
        "title": "Cross workspace deal", "amount": "50", "stage_id": stage_id
    })
    assert response.status_code == 422


def test_deal_update_rejects_null_required_fields(client):
    stage_id = client.get("/api/v1/pipeline/stages").json()[0]["id"]
    deal = client.post("/api/v1/deals", json={"title": "Valid opportunity", "stage_id": stage_id}).json()
    assert client.patch(f"/api/v1/deals/{deal['id']}", json={"title": None}).status_code == 422
    assert client.patch(f"/api/v1/deals/{deal['id']}", json={"amount": None}).status_code == 422


def test_workspace_creation_and_switching(client):
    created = client.post("/api/v1/workspaces", json={"name": "Client Operations"})
    assert created.status_code == 201
    workspace = created.json()
    switched = client.post("/api/v1/auth/select-workspace", json={"workspace_id": workspace["id"]})
    assert switched.status_code == 200
    assert switched.json()["active_workspace_id"] == workspace["id"]
    headers = {"Authorization": f"Bearer {switched.json()['access_token']}",
               "X-Workspace-ID": workspace["id"]}
    assert len(client.get("/api/v1/pipeline/stages", headers=headers).json()) == 6
