import uuid

from app.models.gmail_send import GmailSend


def test_customer_timeline_combines_linked_records_and_exact_email_history(client):
    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Avery", "last_name": "Customer",
        "email": "avery@example.com", "company": "Northwind",
    })
    assert lead_response.status_code == 201, lead_response.text
    lead = lead_response.json()

    ticket_response = client.post("/api/v1/tickets", json={
        "subject": "Account access", "description": "Customer cannot sign in",
        "customer_name": "Avery Customer", "customer_email": "avery@example.com",
        "lead_id": lead["id"],
    })
    assert ticket_response.status_code == 201, ticket_response.text
    ticket = ticket_response.json()
    note_response = client.post(f"/api/v1/tickets/{ticket['id']}/comments", json={
        "body": "Confirmed the account recovery steps."
    })
    assert note_response.status_code == 201, note_response.text

    quote_response = client.post("/api/v1/quotes", json={
        "title": "Annual services", "currency": "USD",
        "customer_name": "Avery Customer", "customer_email": "avery@example.com",
        "lead_id": lead["id"],
        "items": [{"description": "Service plan", "quantity": "1", "unit_price": "120"}],
    })
    assert quote_response.status_code == 201, quote_response.text
    quote = quote_response.json()
    sent_response = client.patch(f"/api/v1/quotes/{quote['id']}", json={"status": "sent"})
    assert sent_response.status_code == 200, sent_response.text

    db = client.db_session_factory()
    try:
        db.add_all([
            GmailSend(workspace_id=uuid.UUID(lead["workspace_id"]), recipient="avery@example.com",
                      subject="Your onboarding details", status="sent"),
            GmailSend(workspace_id=uuid.UUID(lead["workspace_id"]), recipient="someone-else@example.com",
                      subject="Unrelated customer", status="sent"),
        ])
        db.commit()
    finally:
        db.close()

    response = client.get(f"/api/v1/customers/leads/{lead['id']}/timeline")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["customer"]["email"] == "avery@example.com"
    assert payload["counts"]["tickets"] == 1
    assert payload["counts"]["quotes"] == 1
    assert payload["counts"]["emails"] == 1
    kinds = {item["type"] for item in payload["items"]}
    assert {"activity", "ticket_note", "email"}.issubset(kinds)
    assert any("Annual services" in item["title"] for item in payload["items"])
    assert all("Unrelated customer" not in item["title"] for item in payload["items"])


def test_customer_timeline_hides_unknown_or_other_workspace_leads(client):
    import uuid

    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Private", "last_name": "Customer",
        "email": "private@example.com",
    })
    assert lead_response.status_code == 201, lead_response.text
    lead_id = lead_response.json()["id"]

    other = client.post("/api/v1/auth/register", json={
        "email": "other-owner@example.com", "full_name": "Other Owner",
        "password": "Another-Strong-Password-123", "workspace_name": "Other Workspace",
    })
    assert other.status_code == 201, other.text
    client.headers.update({
        "Authorization": f"Bearer {other.json()['access_token']}",
        "X-Workspace-ID": other.json()["active_workspace_id"],
    })

    response = client.get(f"/api/v1/customers/leads/{lead_id}/timeline")
    assert response.status_code == 404
    unknown = client.get(f"/api/v1/customers/leads/{uuid.uuid4()}/timeline")
    assert unknown.status_code == 404
