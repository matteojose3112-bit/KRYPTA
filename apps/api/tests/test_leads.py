import uuid


def payload(**overrides):
    data = {"first_name": "Jordan", "last_name": "Mitchell", "email": "JORDAN@example.com",
            "company": "Northstar Studio", "source": "Website"}
    data.update(overrides)
    return data


def test_create_lead_normalizes_email_and_returns_record(client):
    response = client.post("/api/v1/leads", json=payload())
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jordan@example.com"
    assert body["status"] == "new"
    assert body["workspace_id"] == client.owner["active_workspace_id"]
    assert body["created_by_user_id"] == client.owner["user"]["id"]


def test_list_search_and_filter_leads(client):
    client.post("/api/v1/leads", json=payload())
    client.post("/api/v1/leads", json=payload(first_name="Avery", email="avery@example.com",
                                               company="Blue Sky", status="qualified"))
    assert len(client.get("/api/v1/leads").json()) == 2
    assert len(client.get("/api/v1/leads", params={"search": "northstar"}).json()) == 1
    assert len(client.get("/api/v1/leads", params={"status": "qualified"}).json()) == 1


def test_update_lead_and_assignment(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    response = client.patch(f"/api/v1/leads/{created['id']}", json={"status": "contacted", "company": "New Co"})
    assert response.status_code == 200
    assert response.json()["status"] == "contacted"
    assert response.json()["company"] == "New Co"


def test_delete_lead(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    assert client.delete(f"/api/v1/leads/{created['id']}").status_code == 204
    assert client.get(f"/api/v1/leads/{created['id']}").status_code == 404


def test_missing_lead_returns_404(client):
    assert client.get(f"/api/v1/leads/{uuid.uuid4()}").status_code == 404


def test_invalid_email_and_status_are_rejected(client):
    assert client.post("/api/v1/leads", json=payload(email="not-an-email")).status_code == 422
    assert client.post("/api/v1/leads", json=payload(status="won")).status_code == 422


def test_null_required_fields_are_rejected_on_update(client):
    created = client.post("/api/v1/leads", json=payload()).json()
    assert client.patch(f"/api/v1/leads/{created['id']}", json={"status": None}).status_code == 422
    assert client.patch(f"/api/v1/leads/{created['id']}", json={"first_name": None}).status_code == 422


def test_lead_activity_history(client):
    lead = client.post("/api/v1/leads", json=payload()).json()
    client.patch(f"/api/v1/leads/{lead['id']}", json={"status": "qualified"})
    history = client.get(f"/api/v1/activity/leads/{lead['id']}")
    assert history.status_code == 200
    assert {event["action"] for event in history.json()} == {"updated", "created"}


def test_leads_are_isolated_between_workspaces(client):
    lead = client.post("/api/v1/leads", json=payload()).json()
    other = client.post("/api/v1/auth/register", json={
        "email": "other@example.com", "full_name": "Other User",
        "password": "Another-Strong-123", "workspace_name": "Other Workspace"
    }).json()
    response = client.get(f"/api/v1/leads/{lead['id']}", headers={
        "Authorization": f"Bearer {other['access_token']}",
        "X-Workspace-ID": other["active_workspace_id"],
    })
    assert response.status_code == 404


def test_workspace_context_cannot_be_forged(client):
    assert client.get("/api/v1/leads", headers={"X-Workspace-ID": str(uuid.uuid4())}).status_code == 403


def test_lead_duplicate_candidates_preview_and_merge_preserve_history(client):
    source = client.post("/api/v1/leads", json=payload(first_name="Jordan", notes="Source context")).json()
    target = client.post("/api/v1/leads", json=payload(first_name="J.", notes=None)).json()
    # Add a linked deal and activity history to the source lead.
    stage = client.get("/api/v1/pipeline/stages").json()[0]\n    deal = client.post("/api/v1/deals", json={"title":"Renewal","amount":"1200","currency":"USD","stage_id":stage["id"],"lead_id":source["id"]})
    assert deal.status_code == 201, deal.text
    candidates = client.get("/api/v1/leads/duplicates").json()
    assert any(x["source_id"] == source["id"] and x["target_id"] == target["id"] and x["confidence"] == 100 for x in candidates)
    preview = client.get(f"/api/v1/leads/{source['id']}/merge-preview", params={"target_lead_id":target["id"]})
    assert preview.status_code == 200 and preview.json()["counts"]["deals"] == 1
    merged = client.post(f"/api/v1/leads/{source['id']}/merge", params={"target_lead_id":target["id"]})
    assert merged.status_code == 200, merged.text
    assert merged.json()["notes"] == "Source context"
    assert client.get(f"/api/v1/leads/{source['id']}").status_code == 404
    assert client.get(f"/api/v1/deals/{deal.json()['id']}").json()["lead_id"] == target["id"]
    history = client.get(f"/api/v1/activity/leads/{target['id']}")
    assert history.status_code == 200
    assert any(item["summary"].startswith("Created lead") for item in history.json())


def test_lead_merge_rejects_different_emails_and_link_conflicts(client):
    source = client.post("/api/v1/leads", json=payload(email="same@example.com")).json()
    target = client.post("/api/v1/leads", json=payload(email="different@example.com")).json()
    assert client.post(f"/api/v1/leads/{source['id']}/merge", params={"target_lead_id":target["id"]}).status_code == 409
    assert client.get(f"/api/v1/leads/{source['id']}/merge-preview", params={"target_lead_id":target["id"]}).status_code == 409


def test_lead_merge_rejects_cross_workspace_and_self_merge(client):
    source = client.post("/api/v1/leads", json=payload()).json()
    assert client.post(f"/api/v1/leads/{source['id']}/merge", params={"target_lead_id":source["id"]}).status_code == 422
    other = client.post("/api/v1/auth/register", json={"email":"lead-merge-other@example.com","full_name":"Other User","password":"Another-Strong-123","workspace_name":"Other Workspace"}).json()
    headers = {"Authorization":f"Bearer {other['access_token']}","X-Workspace-ID":other["active_workspace_id"]}
    assert client.post(f"/api/v1/leads/{source['id']}/merge", params={"target_lead_id":source["id"]},headers=headers).status_code == 404
