from decimal import Decimal


def test_campaign_crud_attribution_and_currency_safe_performance(client):
    created = client.post("/api/v1/campaigns", json={
        "name": "Spring search launch", "channel": "paid_search", "source": "google",
        "medium": "cpc", "campaign_code": "spring-search-26", "content": "hero-a",
        "term": "business software", "landing_url": "https://example.com/spring",
        "budget": "2000", "spend": "350", "currency": "USD", "status": "active"
    })
    assert created.status_code == 201, created.text
    campaign = created.json()
    assert campaign["currency"] == "USD"
    assert campaign["status"] == "active"

    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Avery", "last_name": "Stone", "email": "avery@example.com",
        "source": "google", "campaign_id": campaign["id"]
    })
    assert lead_response.status_code == 201, lead_response.text
    assert lead_response.json()["campaign_id"] == campaign["id"]

    stages = client.get("/api/v1/pipeline/stages").json()
    won_stage = next(stage for stage in stages if stage["is_won"])
    deal = client.post("/api/v1/deals", json={
        "title": "Attributed contract", "amount": "1200", "currency": "USD",
        "stage_id": won_stage["id"], "lead_id": lead_response.json()["id"]
    })
    assert deal.status_code == 201, deal.text

    performance = client.get(f"/api/v1/campaigns/{campaign['id']}/performance")
    assert performance.status_code == 200, performance.text
    metrics = performance.json()
    assert metrics["leads"] == 1 and metrics["qualified_leads"] == 0
    assert metrics["deals"] == 1 and metrics["won_deals"] == 1
    assert Decimal(metrics["same_currency_won_revenue"]) == Decimal("1200.00")
    assert Decimal(str(metrics["roas"])) == Decimal("3.4286")
    assert metrics["attribution_model"].startswith("lead-associated")

    # A deal in a different currency is reported separately and never mixed into USD ROAS.
    foreign_deal = client.post("/api/v1/deals", json={
        "title": "Foreign currency contract", "amount": "900", "currency": "EUR",
        "stage_id": won_stage["id"], "lead_id": lead_response.json()["id"]
    })
    assert foreign_deal.status_code == 201, foreign_deal.text
    client.patch(f"/api/v1/leads/{lead_response.json()['id']}", json={"status": "qualified"})
    refreshed = client.get(f"/api/v1/campaigns/{campaign['id']}/performance").json()
    assert refreshed["qualified_leads"] == 1
    assert refreshed["qualification_rate"] == 100
    assert refreshed["same_currency_won_revenue"] == "1200.00"
    assert refreshed["roas"] == 3.4286
    assert {item["currency"] for item in refreshed["won_revenue_by_currency"]} == {"EUR", "USD"}


    updated = client.patch(f"/api/v1/campaigns/{campaign['id']}", json={"spend": "400"})
    assert updated.status_code == 200 and Decimal(updated.json()["spend"]) == Decimal("400.00")
    assert client.patch(f"/api/v1/campaigns/{campaign['id']}", json={"currency": "EUR"}).status_code == 409


def test_campaign_validation_duplicates_and_workspace_isolation(client):
    invalid = client.post("/api/v1/campaigns", json={
        "name": "Bad dates", "channel": "email", "start_date": "2026-12-10",
        "end_date": "2026-12-01", "currency": "USD"
    })
    assert invalid.status_code == 422
    payload = {"name": "Partner campaign", "channel": "partner", "currency": "COP"}
    created = client.post("/api/v1/campaigns", json=payload)
    assert created.status_code == 201, created.text
    duplicate = client.post("/api/v1/campaigns", json=payload)
    assert duplicate.status_code == 409
    headers = dict(client.headers)
    headers["x-workspace-id"] = "00000000-0000-0000-0000-000000000001"
    campaign_id = created.json()["id"]
    assert client.get(f"/api/v1/campaigns/{campaign_id}", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/campaigns/{campaign_id}", json={"status": "paused"}, headers=headers).status_code == 403


def test_lead_rejects_campaign_from_another_workspace(client):
    invalid_campaign = "00000000-0000-0000-0000-000000000002"
    response = client.post("/api/v1/leads", json={
        "first_name": "Casey", "last_name": "Example", "email": "casey@example.com",
        "campaign_id": invalid_campaign
    })
    assert response.status_code == 422
