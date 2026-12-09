from datetime import date, timedelta
from decimal import Decimal
import uuid

def test_quote_create_totals_edit_send_and_approval(client):
    response = client.post("/api/v1/quotes", json={
        "title": "Website redesign proposal",
        "currency": "usd",
        "customer_name": "Taylor",
        "customer_email": "TAYLOR@example.com",
        "valid_until": (date.today() + timedelta(days=14)).isoformat(),
        "items": [
            {"description": "Discovery", "quantity": "2", "unit_price": "125.00"},
            {"description": "Implementation", "quantity": "3", "unit_price": "400.00"}
        ]
    })
    assert response.status_code == 201, response.text
    quote = response.json()
    assert quote["currency"] == "USD"
    assert quote["customer_email"] == "taylor@example.com"
    assert Decimal(quote["subtotal"]) == Decimal("1450.00")
    assert Decimal(quote["total"]) == Decimal("1450.00")
    assert [item["line_total"] for item in quote["items"]] == ["250.00", "1200.00"]

    edited = client.patch(f"/api/v1/quotes/{quote['id']}", json={
        "title": "Website redesign — revised",
        "items": [{"description": "Fixed project fee", "quantity": "1", "unit_price": "1600.00"}]
    })
    assert edited.status_code == 200, edited.text
    assert Decimal(edited.json()["total"]) == Decimal("1600.00")
    sent = client.patch(f"/api/v1/quotes/{quote['id']}", json={"status": "sent"})
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert client.patch(f"/api/v1/quotes/{quote['id']}", json={"title": "Cannot edit sent"}).status_code == 409
    approved = client.post(f"/api/v1/quotes/{quote['id']}/decision?decision=approved")
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert client.get("/api/v1/activity").status_code == 200

def test_quote_validation_and_workspace_isolation(client):
    invalid = client.post("/api/v1/quotes", json={
        "title": "Invalid quote", "currency": "US",
        "items": [{"description": "Work", "quantity": "0", "unit_price": "20"}]
    })
    assert invalid.status_code == 422
    quote = client.post("/api/v1/quotes", json={
        "title": "Private proposal", "currency": "COP",
        "items": [{"description": "Consulting", "quantity": "1.5", "unit_price": "100000"}]
    })
    assert quote.status_code == 201, quote.text
    quote_id = quote.json()["id"]
    headers = dict(client.headers)
    headers["x-workspace-id"] = "00000000-0000-0000-0000-000000000001"
    assert client.get(f"/api/v1/quotes/{quote_id}", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/quotes/{quote_id}", json={"status": "sent"}, headers=headers).status_code == 403

def test_quote_decision_requires_sent_state_and_expiry_is_enforced(client):
    quote = client.post("/api/v1/quotes", json={
        "title": "Approval workflow", "currency": "EUR",
        "valid_until": (date.today() + timedelta(days=1)).isoformat(),
        "items": [{"description": "Service", "quantity": "1", "unit_price": "99.99"}]
    }).json()
    assert client.post(f"/api/v1/quotes/{quote['id']}/decision?decision=approved").status_code == 409
    sent = client.patch(f"/api/v1/quotes/{quote['id']}", json={"status": "sent"})
    assert sent.status_code == 200
    assert client.post(f"/api/v1/quotes/{quote['id']}/decision?decision=rejected").json()["status"] == "rejected"

def test_sent_quote_expires_automatically_on_read(client):
    from app.models.quote import Quote
    quote = client.post("/api/v1/quotes", json={
        "title": "Time-limited offer", "currency": "USD",
        "valid_until": (date.today() + timedelta(days=2)).isoformat(),
        "items": [{"description": "Service", "quantity": "1", "unit_price": "50"}]
    }).json()
    assert client.patch(f"/api/v1/quotes/{quote['id']}", json={"status": "sent"}).status_code == 200
    with client.db_session_factory() as db:
        row = db.get(Quote, uuid.UUID(quote["id"]))
        row.valid_until = date.today() - timedelta(days=1)
        db.commit()
    expired = client.get(f"/api/v1/quotes/{quote['id']}")
    assert expired.status_code == 200 and expired.json()["status"] == "expired"

def test_quote_links_workspace_lead_and_rounds_money(client):
    lead_response = client.post("/api/v1/leads", json={
        "first_name": "Morgan", "last_name": "Reed", "email": "morgan@example.com",
        "company": "Northstar"
    })
    assert lead_response.status_code == 201, lead_response.text
    lead_id = lead_response.json()["id"]
    quote_response = client.post("/api/v1/quotes", json={
        "title": "Consulting proposal", "currency": "USD", "lead_id": lead_id,
        "items": [{"description": "Advisory", "quantity": "1", "unit_price": "1.005"}]
    })
    assert quote_response.status_code == 201, quote_response.text
    quote = quote_response.json()
    assert quote["lead_id"] == lead_id
    assert Decimal(quote["items"][0]["unit_price"]) == Decimal("1.01")
    assert Decimal(quote["total"]) == Decimal("1.01")


def test_quote_company_contact_links_and_update(client):
    company = client.post("/api/v1/customers/companies", json={"name":"Northwind"})
    assert company.status_code == 201, company.text
    company_id = company.json()["id"]
    contact = client.post("/api/v1/customers/contacts", json={"first_name":"Alex","last_name":"Kim","email":"alex@northwind.example","company_id":company_id})
    assert contact.status_code == 201, contact.text
    contact_id = contact.json()["id"]
    created = client.post("/api/v1/quotes", json={"title":"Northwind services","currency":"USD","company_id":company_id,"contact_id":contact_id,"items":[{"description":"Support","quantity":"1","unit_price":"250"}]})
    assert created.status_code == 201, created.text
    assert created.json()["company_id"] == company_id and created.json()["contact_id"] == contact_id
    updated = client.patch(f"/api/v1/quotes/{created.json()['id']}", json={"contact_id":None})
    assert updated.status_code == 200 and updated.json()["contact_id"] is None
    invalid = client.post("/api/v1/quotes", json={"title":"Wrong customer","currency":"USD","company_id":"00000000-0000-0000-0000-000000000001","items":[{"description":"Work","quantity":"1","unit_price":"10"}]})
    assert invalid.status_code == 422
