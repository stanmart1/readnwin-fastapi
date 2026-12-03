def test_admin_routes_require_authentication(client):
    assert client.get("/admin/stats/overview").status_code == 401
    assert client.get("/admin/books").status_code == 401


def test_regular_user_is_forbidden_from_admin(client, user_headers):
    assert client.get("/admin/stats/overview", headers=user_headers).status_code == 403
    assert client.get("/admin/books", headers=user_headers).status_code == 403


def test_admin_can_view_overview(client, admin_headers, sample_book):
    response = client.get("/admin/stats/overview", headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_books"] >= 1
    assert "total_users" in body


def test_admin_can_list_books(client, admin_headers, sample_book):
    response = client.get("/admin/books", headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] >= 1
