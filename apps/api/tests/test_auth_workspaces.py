def test_registration_login_and_duplicate_email(client):
    assert client.owner["user"]["email"] == "owner@example.com"
    login = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "A-Strong-Password-123"})
    assert login.status_code == 200
    assert login.json()["active_workspace_id"] == client.owner["active_workspace_id"]
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "incorrect-password"}).status_code == 401
    assert client.post("/api/v1/auth/register", json={
        "email": "owner@example.com", "full_name": "Duplicate User",
        "password": "A-Strong-Password-123", "workspace_name": "Duplicate"
    }).status_code == 409


def test_membership_roles_and_viewer_permissions(client):
    invited = client.post("/api/v1/auth/register", json={
        "email": "viewer@example.com", "full_name": "Viewer User",
        "password": "Viewer-Password-123", "workspace_name": "Personal"
    }).json()
    workspace_id = client.owner["active_workspace_id"]
    added = client.post(f"/api/v1/workspaces/{workspace_id}/members",
                        json={"email": "viewer@example.com", "role": "viewer"})
    assert added.status_code == 201
    assert added.json()["role"] == "viewer"
    switched = client.post("/api/v1/auth/select-workspace",
                           headers={"Authorization": f"Bearer {invited['access_token']}"},
                           json={"workspace_id": workspace_id})
    assert switched.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {switched.json()['access_token']}",
                      "X-Workspace-ID": workspace_id}
    assert client.get("/api/v1/leads", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/automations/metrics", headers=viewer_headers).status_code == 403
    assert client.post("/api/v1/leads", headers=viewer_headers, json={
        "first_name": "Read", "last_name": "Only", "email": "readonly@example.com"
    }).status_code == 403


def test_member_cannot_manage_roles(client):
    invited = client.post("/api/v1/auth/register", json={
        "email": "member@example.com", "full_name": "Member User",
        "password": "Member-Password-123", "workspace_name": "Personal"
    }).json()
    workspace_id = client.owner["active_workspace_id"]
    client.post(f"/api/v1/workspaces/{workspace_id}/members", json={"email": "member@example.com", "role": "member"})
    switched = client.post("/api/v1/auth/select-workspace",
                           headers={"Authorization": f"Bearer {invited['access_token']}"},
                           json={"workspace_id": workspace_id}).json()
    response = client.post(f"/api/v1/workspaces/{workspace_id}/members",
                           headers={"Authorization": f"Bearer {switched['access_token']}"},
                           json={"email": "nobody@example.com", "role": "viewer"})
    assert response.status_code == 403


def test_workspace_header_cannot_bypass_workspace_session_rotation(client):
    created = client.post("/api/v1/workspaces", json={"name": "Second Workspace"})
    assert created.status_code == 201
    second_workspace_id = created.json()["id"]

    bypass = client.get("/api/v1/leads", headers={"X-Workspace-ID": second_workspace_id})
    assert bypass.status_code == 403

    switched = client.post("/api/v1/auth/select-workspace", json={
        "workspace_id": second_workspace_id
    })
    assert switched.status_code == 200
    headers = {
        "Authorization": f"Bearer {switched.json()['access_token']}",
        "X-Workspace-ID": second_workspace_id,
    }
    assert client.get("/api/v1/leads", headers=headers).status_code == 200
