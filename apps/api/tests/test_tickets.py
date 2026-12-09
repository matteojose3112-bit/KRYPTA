def test_ticket_lifecycle_and_workspace_activity(client):
    response = client.post("/api/v1/tickets", json={"subject":"Billing portal unavailable","description":"Customer cannot sign in.","customer_name":"Taylor","customer_email":"TAYLOR@example.com","priority":"urgent"})
    assert response.status_code == 201, response.text
    ticket = response.json()
    assert ticket["status"] == "open" and ticket["customer_email"] == "taylor@example.com"
    updated = client.patch(f"/api/v1/tickets/{ticket['id']}", json={"status":"in_progress","priority":"high"})
    assert updated.status_code == 200 and updated.json()["status"] == "in_progress"
    note = client.post(f"/api/v1/tickets/{ticket['id']}/comments", json={"body":"Investigating with customer."})
    assert note.status_code == 201
    assert client.get(f"/api/v1/tickets/{ticket['id']}/comments").json()[0]["body"] == "Investigating with customer."
    assert client.get("/api/v1/tickets?status=in_progress").json()[0]["id"] == ticket["id"]
    assert client.get("/api/v1/activity").status_code == 200

def test_ticket_validation_and_workspace_scope(client):
    assert client.post("/api/v1/tickets", json={"subject":"x","description":"invalid"}).status_code == 422
    ticket = client.post("/api/v1/tickets", json={"subject":"Private request","description":"Details"}).json()
    headers = dict(client.headers); headers["x-workspace-id"] = "00000000-0000-0000-0000-000000000001"
    assert client.get(f"/api/v1/tickets/{ticket['id']}", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/tickets/{ticket['id']}", json={"status":"closed"}, headers=headers).status_code == 403


def test_ticket_company_contact_links_and_update(client):
    company = client.post("/api/v1/customers/companies", json={"name":"Acme Support"})
    assert company.status_code == 201, company.text
    company_id = company.json()["id"]
    contact = client.post("/api/v1/customers/contacts", json={"first_name":"Sam","last_name":"Lee","email":"sam@acme.example","company_id":company_id})
    assert contact.status_code == 201, contact.text
    contact_id = contact.json()["id"]
    created = client.post("/api/v1/tickets", json={"subject":"Account access issue","description":"Cannot access account","company_id":company_id,"contact_id":contact_id})
    assert created.status_code == 201, created.text
    assert created.json()["company_id"] == company_id and created.json()["contact_id"] == contact_id
    updated = client.patch(f"/api/v1/tickets/{created.json()['id']}", json={"contact_id":None})
    assert updated.status_code == 200 and updated.json()["contact_id"] is None
    assert client.post("/api/v1/tickets", json={"subject":"Invalid customer","description":"Details","company_id":"00000000-0000-0000-0000-000000000001"}).status_code == 422
