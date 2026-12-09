def _company(client, name="Northstar Studio"):
    response = client.post("/api/v1/companies", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _contact(client, company_id, email="jordan@example.com"):
    response = client.post("/api/v1/contacts", json={
        "first_name": "Jordan", "last_name": "Mitchell", "email": email,
        "company_id": company_id, "job_title": "Operations Director"
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_leads_and_deals_link_company_contact_and_timeline(client):
    company = _company(client)
    contact = _contact(client, company["id"])
    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Jordan", "last_name": "Mitchell", "email": "jordan@example.com",
        "contact_id": contact["id"]
    })
    assert lead_response.status_code == 201, lead_response.text
    lead = lead_response.json()
    assert lead["contact_id"] == contact["id"]
    assert lead["company_id"] == company["id"]

    stage_id = client.get("/api/v1/pipeline/stages").json()[0]["id"]
    deal_response = client.post("/api/v1/deals", json={
        "title": "Northstar annual contract", "stage_id": stage_id,
        "lead_id": lead["id"], "contact_id": contact["id"]
    })
    assert deal_response.status_code == 201, deal_response.text
    deal = deal_response.json()
    assert deal["contact_id"] == contact["id"]
    assert deal["company_id"] == company["id"]

    timeline = client.get(f"/api/v1/customers/leads/{lead['id']}/timeline")
    assert timeline.status_code == 200, timeline.text
    data = timeline.json()
    assert data["customer"]["company_record"]["name"] == "Northstar Studio"
    assert data["customer"]["contact"]["email"] == "jordan@example.com"
    assert data["counts"]["companies"] == 1
    assert data["counts"]["contacts"] == 1
    assert data["counts"]["deals"] == 1


def test_customer_relationships_reject_cross_workspace_and_mismatched_company(client):
    company = _company(client)
    contact = _contact(client, company["id"])
    other = client.post("/api/v1/auth/register", json={
        "email": "relationship-other@example.com", "full_name": "Other User",
        "password": "Another-Strong-123", "workspace_name": "Other Workspace"
    }).json()
    headers = {
        "Authorization": f"Bearer {other['access_token']}",
        "X-Workspace-ID": other["active_workspace_id"],
    }
    bad_lead = client.post("/api/v1/leads", headers=headers, json={
        "first_name": "Taylor", "last_name": "Lane", "email": "taylor@example.com",
        "contact_id": contact["id"]
    })
    assert bad_lead.status_code == 422
    stage_id = client.get("/api/v1/pipeline/stages").json()[0]["id"]
    other_company = _company(client, "Different Company")
    mismatch = client.post("/api/v1/deals", json={
        "title": "Mismatched relationship", "stage_id": stage_id,
        "company_id": other_company["id"], "contact_id": contact["id"]
    })
    assert mismatch.status_code == 422
    foreign_company = client.post("/api/v1/deals", headers=headers, json={
        "title": "Foreign company", "stage_id": stage_id, "company_id": company["id"]
    })
    assert foreign_company.status_code == 422


def test_company_and_contact_deletion_detaches_leads_and_deals(client):
    company = _company(client)
    contact = _contact(client, company["id"])
    lead = client.post("/api/v1/leads", json={
        "first_name": "Jordan", "last_name": "Mitchell", "email": "jordan@example.com",
        "company_id": company["id"], "contact_id": contact["id"]
    }).json()
    stage_id = client.get("/api/v1/pipeline/stages").json()[0]["id"]
    deal = client.post("/api/v1/deals", json={
        "title": "Northstar contract", "stage_id": stage_id,
        "company_id": company["id"], "contact_id": contact["id"]
    }).json()
    assert client.delete(f"/api/v1/companies/{company['id']}").status_code == 204
    assert client.get(f"/api/v1/leads/{lead['id']}").json()["company_id"] is None
    assert client.get(f"/api/v1/deals/{deal['id']}").json()["company_id"] is None
    assert client.delete(f"/api/v1/contacts/{contact['id']}").status_code == 204
    assert client.get(f"/api/v1/leads/{lead['id']}").json()["contact_id"] is None
    assert client.get(f"/api/v1/deals/{deal['id']}").json()["contact_id"] is None
