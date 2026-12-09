def company_payload(**overrides):
    data = {"name": "Northstar Studio", "domain": "WWW.NORTHSTAR.EXAMPLE/", "industry": "Technology", "website": "https://northstar.example", "employee_count": 42}
    data.update(overrides); return data

def contact_payload(**overrides):
    data = {"first_name": "Jordan", "last_name": "Mitchell", "email": "JORDAN@EXAMPLE.COM", "phone": "+1 555 0100", "job_title": "Operations Director"}
    data.update(overrides); return data

def test_company_crud_search_and_duplicate_protection(client):
    response = client.post("/api/v1/companies", json=company_payload())
    assert response.status_code == 201, response.text
    row = response.json()
    assert row["domain"] == "northstar.example"
    assert row["workspace_id"] == client.owner["active_workspace_id"]
    assert client.get("/api/v1/companies", params={"search": "northstar"}).json()[0]["id"] == row["id"]
    assert client.post("/api/v1/companies", json=company_payload(name="NORTHSTAR STUDIO")).status_code == 409
    assert client.patch(f"/api/v1/companies/{row['id']}", json={"industry": "Services"}).json()["industry"] == "Services"
    assert client.delete(f"/api/v1/companies/{row['id']}").status_code == 204
    assert client.get(f"/api/v1/companies/{row['id']}").status_code == 404

def test_contact_crud_company_filter_and_email_normalization(client):
    company = client.post("/api/v1/companies", json=company_payload()).json()
    response = client.post("/api/v1/contacts", json=contact_payload(company_id=company["id"]))
    assert response.status_code == 201, response.text
    row = response.json()
    assert row["email"] == "jordan@example.com" and row["company_id"] == company["id"]
    assert len(client.get("/api/v1/contacts", params={"company_id": company["id"]}).json()) == 1
    assert len(client.get("/api/v1/contacts", params={"search": "operations"}).json()) == 1
    assert client.post("/api/v1/contacts", json=contact_payload(email="jordan@example.com")).status_code == 409
    changed = client.patch(f"/api/v1/contacts/{row['id']}", json={"status": "inactive", "company_id": None})
    assert changed.status_code == 200 and changed.json()["company_id"] is None
    assert client.delete(f"/api/v1/contacts/{row['id']}").status_code == 204

def test_company_and_contact_references_are_workspace_scoped(client):
    company = client.post("/api/v1/companies", json=company_payload()).json()
    other = client.post("/api/v1/auth/register", json={"email": "other-customer@example.com", "full_name": "Other User", "password": "Another-Strong-123", "workspace_name": "Other Workspace"}).json()
    headers = {"Authorization": f"Bearer {other['access_token']}", "X-Workspace-ID": other["active_workspace_id"]}
    assert client.get(f"/api/v1/companies/{company['id']}", headers=headers).status_code == 404
    assert client.post("/api/v1/contacts", headers=headers, json=contact_payload(company_id=company["id"])).status_code == 422
    assert client.get("/api/v1/contacts", headers=headers).json() == []

def test_contact_validation_and_company_delete_preserves_contact(client):
    assert client.post("/api/v1/contacts", json=contact_payload(email="not-an-email")).status_code == 422
    company = client.post("/api/v1/companies", json=company_payload()).json()
    contact = client.post("/api/v1/contacts", json=contact_payload(company_id=company["id"])).json()
    assert client.delete(f"/api/v1/companies/{company['id']}").status_code == 204
    assert client.get(f"/api/v1/contacts/{contact['id']}").json()["company_id"] is None

def test_required_company_and_contact_fields_reject_explicit_null(client):
    company = client.post("/api/v1/companies", json=company_payload()).json()
    contact = client.post("/api/v1/contacts", json=contact_payload()).json()
    assert client.patch(f"/api/v1/companies/{company['id']}", json={"name": None}).status_code == 422
    assert client.patch(f"/api/v1/contacts/{contact['id']}", json={"email": None}).status_code == 422
    assert client.patch(f"/api/v1/contacts/{contact['id']}", json={"first_name": None}).status_code == 422
