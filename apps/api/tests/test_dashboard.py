from decimal import Decimal


def test_dashboard_summary_uses_persisted_workspace_data(client):
    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Morgan",
        "last_name": "Reed",
        "email": "morgan@example.com",
        "company": "Northwind",
        "source": "Referral",
    })
    assert lead_response.status_code == 201, lead_response.text

    stages_response = client.get("/api/v1/pipeline/stages")
    assert stages_response.status_code == 200
    open_stage = next(stage for stage in stages_response.json()
                      if not stage["is_won"] and not stage["is_lost"])

    deal_response = client.post("/api/v1/deals", json={
        "title": "Northwind annual contract",
        "amount": "12500.00",
        "currency": "USD",
        "stage_id": open_stage["id"],
        "lead_id": lead_response.json()["id"],
    })
    assert deal_response.status_code == 201, deal_response.text

    response = client.get("/api/v1/dashboard/summary?period=all")
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["period"] == "all"
    assert data["leads_total"] == 1
    assert data["new_leads"] == 1
    assert data["qualified_leads"] == 0
    assert data["new_deals"] == 1
    assert data["open_deals_count"] == 1
    assert data["open_pipeline_by_currency"] == [{"currency": "USD", "amount": "12500.00"}]
    assert data["win_rate"] is None
    assert len(data["recent_activity"]) == 2
    assert data["recent_activity"][0]["summary"] in {
        "Created lead Morgan Reed", "Created deal Northwind annual contract"
    }
    assert sum(stage["deal_count"] for stage in data["deal_stages"]) == 1


def test_dashboard_period_filter_and_validation(client):
    response = client.get("/api/v1/dashboard/summary?period=7d")
    assert response.status_code == 200
    assert response.json()["period"] == "7d"
    assert response.json()["period_start"] is not None

    invalid = client.get("/api/v1/dashboard/summary?period=year")
    assert invalid.status_code == 422


def test_dashboard_data_is_isolated_by_workspace(client):
    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Private",
        "last_name": "Prospect",
        "email": "private@example.com",
    })
    assert lead_response.status_code == 201

    workspace_response = client.post("/api/v1/workspaces", json={"name": "Separate workspace"})
    assert workspace_response.status_code == 201, workspace_response.text
    second_workspace_id = workspace_response.json()["id"]
    client.headers["X-Workspace-ID"] = second_workspace_id

    response = client.get("/api/v1/dashboard/summary?period=all")
    assert response.status_code == 200
    data = response.json()
    assert data["leads_total"] == 0
    assert data["new_leads"] == 0
    assert data["open_deals_count"] == 0
    assert data["recent_activity"] == []
