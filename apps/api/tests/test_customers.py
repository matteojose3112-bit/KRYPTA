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


def test_company_merge_preserves_contacts_and_all_customer_relationships(client):
    source = client.post("/api/v1/companies", json=company_payload(name="Northstar Legacy", domain="legacy.example")).json()
    target = client.post("/api/v1/companies", json=company_payload(name="Northstar Group", domain="group.example")).json()
    contact = client.post("/api/v1/contacts", json=contact_payload(email="legacy@example.com", company_id=source["id"])).json()
    lead = client.post("/api/v1/leads", json={"first_name":"Avery","last_name":"Stone","email":"avery@example.com","company_id":source["id"],"contact_id":contact["id"]})
    assert lead.status_code == 201, lead.text
    response = client.post(f"/api/v1/companies/{source['id']}/merge", params={"target_company_id":target["id"]})
    assert response.status_code == 200, response.text
    assert response.json()["id"] == target["id"]
    assert client.get(f"/api/v1/companies/{source['id']}").status_code == 404
    assert client.get(f"/api/v1/contacts/{contact['id']}").json()["company_id"] == target["id"]
    assert client.get(f"/api/v1/leads/{lead.json()['id']}").json()["company_id"] == target["id"]
    assert client.get("/api/v1/companies/duplicates").json() == []

def test_contact_merge_reassigns_linked_leads_and_preserves_fields(client):
    company = client.post("/api/v1/companies", json=company_payload()).json()
    source = client.post("/api/v1/contacts", json=contact_payload(email="old@example.com", company_id=company["id"], phone="+1 555 0100", job_title="Director")).json()
    target = client.post("/api/v1/contacts", json=contact_payload(email="new@example.com", phone=None, job_title=None)).json()
    lead = client.post("/api/v1/leads", json={"first_name":"Jordan","last_name":"Mitchell","email":"jordan.lead@example.com","contact_id":source["id"]})
    assert lead.status_code == 201, lead.text
    response = client.post(f"/api/v1/contacts/{source['id']}/merge", params={"target_contact_id":target["id"]})
    assert response.status_code == 200, response.text
    assert response.json()["id"] == target["id"]
    assert response.json()["phone"] == "+1 555 0100"
    assert response.json()["company_id"] == company["id"]
    assert client.get(f"/api/v1/contacts/{source['id']}").status_code == 404
    linked = client.get(f"/api/v1/leads/{lead.json()['id']}").json()
    assert linked["contact_id"] == target["id"] and linked["company_id"] == company["id"]

def test_customer_merge_rejects_cross_workspace_and_self_merge(client):
    source = client.post("/api/v1/companies", json=company_payload(name="Source Co")).json()
    assert client.post(f"/api/v1/companies/{source['id']}/merge", params={"target_company_id":source["id"]}).status_code == 422
    other = client.post("/api/v1/auth/register", json={"email":"merge-other@example.com","full_name":"Other User","password":"Another-Strong-123","workspace_name":"Other Workspace"}).json()
    headers = {"Authorization":f"Bearer {other['access_token']}","X-Workspace-ID":other["active_workspace_id"]}
    assert client.post(f"/api/v1/companies/{source['id']}/merge", params={"target_company_id":source["id"]},headers=headers).status_code == 404


def test_company_merge_preview_counts_links_and_preserves_both_notes(client):
    source = client.post("/api/v1/companies", json=company_payload(name="Legacy Northstar", notes="Legacy context")).json()
    target = client.post("/api/v1/companies", json=company_payload(name="Northstar Group", notes="Current context")).json()
    contact = client.post("/api/v1/contacts", json=contact_payload(email="legacy-preview@example.com", company_id=source["id"])).json()
    preview = client.get(f"/api/v1/companies/{source['id']}/merge-preview", params={"target_company_id": target["id"]})
    assert preview.status_code == 200
    assert preview.json()["counts"]["contacts"] == 1
    notes = next(item for item in preview.json()["fields"] if item["field"] == "notes")
    assert notes["decision"] == "combine_notes"
    assert "Legacy context" in notes["result"] and "Current context" in notes["result"]
    merged = client.post(f"/api/v1/companies/{source['id']}/merge", params={"target_company_id": target["id"]})
    assert merged.status_code == 200
    assert "Legacy context" in merged.json()["notes"] and "Current context" in merged.json()["notes"]
    assert client.get(f"/api/v1/contacts/{contact['id']}").json()["company_id"] == target["id"]


def test_contact_merge_preview_blocks_company_and_email_conflicts(client):
    first_company = client.post("/api/v1/companies", json=company_payload(name="First Co")).json()
    second_company = client.post("/api/v1/companies", json=company_payload(name="Second Co")).json()
    source = client.post("/api/v1/contacts", json=contact_payload(email="source-preview@example.com", company_id=first_company["id"])).json()
    target = client.post("/api/v1/contacts", json=contact_payload(email="target-preview@example.com", company_id=second_company["id"])).json()
    preview = client.get(f"/api/v1/contacts/{source['id']}/merge-preview", params={"target_contact_id": target["id"]})
    assert preview.status_code == 200 and preview.json()["can_merge"] is False
    assert any("different companies" in item for item in preview.json()["conflicts"])


def test_company_duplicate_matching_normalizes_domains_and_names(client):
    first = client.post("/api/v1/companies", json=company_payload(name="  NORTHSTAR   STUDIO ", domain="https://www.northstar.example/path/")).json()
    second = client.post("/api/v1/companies", json=company_payload(name="Other Trading Name", domain="northstar.example")).json()
    third = client.post("/api/v1/companies", json=company_payload(name="northstar studio", domain="different.example")).json()
    candidates = client.get("/api/v1/companies/duplicates").json()
    pair = next(item for item in candidates if {item["source_id"], item["target_id"]} == {first["id"], second["id"]})
    assert pair["match_basis"] == "matching_domain" and pair["confidence"] == 100
    name_pair = next(item for item in candidates if {item["source_id"], item["target_id"]} == {first["id"], third["id"]})
    assert name_pair["match_basis"] == "matching_name" and name_pair["confidence"] == 98


def test_contact_duplicate_matching_normalizes_phone_and_name(client):
    first = client.post("/api/v1/contacts", json=contact_payload(email="one@example.com", first_name="JORDAN", last_name="Mitchell", phone="+1 (555) 010-2000")).json()
    second = client.post("/api/v1/contacts", json=contact_payload(email="two@example.com", first_name=" Jordan ", last_name="MITCHELL", phone="1-555-010-2000")).json()
    third = client.post("/api/v1/contacts", json=contact_payload(email="three@example.com", first_name="Jordan", last_name="Mitchell", phone="555")).json()
    candidates = client.get("/api/v1/contacts/duplicates").json()
    pair = next(item for item in candidates if {item["source_id"], item["target_id"]} == {first["id"], second["id"]})
    assert pair["match_basis"] == "matching_name_and_phone" and pair["confidence"] == 95
    assert not any(third["id"] in (item["source_id"], item["target_id"]) for item in candidates)
