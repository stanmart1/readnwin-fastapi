from uuid import uuid4


def unique_user():
    return {
        "email": f"auth_{uuid4().hex[:10]}@example.com",
        "username": f"auth_{uuid4().hex[:8]}",
        "password": "Str0ng!Passw0rd",
        "first_name": "Auth",
        "last_name": "Tester",
    }


def test_register_login_and_me(client):
    payload = unique_user()
    register = client.post("/auth/register", json=payload)
    assert register.status_code == 200, register.text
    body = register.json()
    assert body["message"] == "Registration successful"
    assert body["user"]["email"] == payload["email"]
    assert body["access_token"]

    login = client.post(
        "/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    assert login.json()["csrf_token"]

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["email"] == payload["email"]


def test_login_rejects_bad_password(client):
    payload = unique_user()
    assert client.post("/auth/register", json=payload).status_code == 200

    response = client.post(
        "/auth/login",
        json={"email": payload["email"], "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_logout_revokes_access_token(client):
    payload = unique_user()
    register = client.post("/auth/register", json=payload)
    assert register.status_code == 200, register.text
    token = register.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/auth/me", headers=headers).status_code == 200
    assert client.post("/auth/logout", headers=headers).status_code == 200

    # Blacklisted tokens must be rejected by the auth dependency.
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_me_requires_authentication(client):
    assert client.get("/auth/me").status_code == 401
