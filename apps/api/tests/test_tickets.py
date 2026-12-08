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
    headers = dict(client.headers); headers["X-Workspace-ID"] = "00000000-0000-0000-0000-000000000001"
    assert client.get(f"/api/v1/tickets/{ticket['id']}", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/tickets/{ticket['id']}", json={"status":"closed"}, headers=headers).status_code == 403
