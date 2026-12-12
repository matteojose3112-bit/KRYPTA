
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
    switched = client.post("/api/v1/auth/select-workspace", json={"workspace_id": second_workspace_id})
    assert switched.status_code == 200
    client.headers.update({
        "Authorization": f"Bearer {switched.json()['access_token']}",
        "X-Workspace-ID": second_workspace_id,
    })

    response = client.get("/api/v1/dashboard/summary?period=all")
    assert response.status_code == 200
    data = response.json()
    assert data["leads_total"] == 0
    assert data["new_leads"] == 0
    assert data["open_deals_count"] == 0
    assert data["recent_activity"] == []


def test_analytics_returns_real_trends_funnel_and_source_performance(client):
    website = client.post("/api/v1/leads", json={
        "first_name": "Ari", "last_name": "Stone", "email": "ari@example.com",
        "source": "Website",
    })
    referral = client.post("/api/v1/leads", json={
        "first_name": "Bea", "last_name": "Lane", "email": "bea@example.com",
        "source": "Referral",
    })
    assert website.status_code == 201 and referral.status_code == 201
    updated = client.patch(f"/api/v1/leads/{referral.json()['id']}", json={"status": "qualified"})
    assert updated.status_code == 200

    stages = client.get("/api/v1/pipeline/stages").json()
    open_stage = next(stage for stage in stages if not stage["is_won"] and not stage["is_lost"])
    deal = client.post("/api/v1/deals", json={
        "title": "Analytics contract", "amount": "8400.00", "currency": "USD",
        "stage_id": open_stage["id"], "lead_id": referral.json()["id"],
    })
    assert deal.status_code == 201

    response = client.get("/api/v1/dashboard/analytics?period=30d")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["totals"]["leads_created"] == 2
    assert data["totals"]["deals_created"] == 1
    assert data["totals"]["qualified_leads"] == 1
    assert sum(row["leads_created"] for row in data["trend"]) == 2
    assert sum(row["deals_created"] for row in data["trend"]) == 1
    assert {row["status"]: row["count"] for row in data["lead_funnel"]}["qualified"] == 1
    referral_source = next(row for row in data["source_performance"] if row["source"] == "Referral")
    assert referral_source == {"source": "Referral", "leads": 1, "qualified": 1, "qualification_rate": 100.0}
    assert sum(row["deal_count"] for row in data["deal_stages"]) == 1


def test_analytics_is_workspace_scoped_and_validates_period(client):
    client.post("/api/v1/leads", json={
        "first_name": "Private", "last_name": "Lead", "email": "private-analytics@example.com",
        "source": "Private source",
    })
    workspace = client.post("/api/v1/workspaces", json={"name": "Analytics isolation"})
    assert workspace.status_code == 201
    workspace_id = workspace.json()["id"]
    switched = client.post("/api/v1/auth/select-workspace", json={"workspace_id": workspace_id})
    assert switched.status_code == 200
    client.headers.update({
        "Authorization": f"Bearer {switched.json()['access_token']}",
        "X-Workspace-ID": workspace_id,
    })

    response = client.get("/api/v1/dashboard/analytics?period=30d")
    assert response.status_code == 200
    data = response.json()
    assert data["totals"]["leads_created"] == 0
    assert data["source_performance"] == []
    assert all(row["leads_created"] == 0 for row in data["trend"])

    invalid = client.get("/api/v1/dashboard/analytics?period=all")
    assert invalid.status_code == 422


def test_analytics_twelve_month_window_has_twelve_calendar_buckets(client):
    response = client.get("/api/v1/dashboard/analytics?period=12m")
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["trend"]) == 12
    assert data["trend"][-1]["bucket"][:7] == data["generated_at"][:7]
