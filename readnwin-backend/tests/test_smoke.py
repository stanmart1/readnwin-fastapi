from sqlalchemy import inspect


def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "ReadnWin API is running"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["database"] == "connected"


def test_docs_available_in_development(client):
    assert client.get("/docs").status_code == 200


def test_debug_routes_disabled(client):
    assert client.get("/debug/storage").status_code == 404
    assert client.post("/admin/test-category", json={"name": "x"}).status_code == 404


def test_schema_has_core_tables(db_session):
    from core.database import engine

    tables = set(inspect(engine).get_table_names())
    for expected in [
        "users", "roles", "permissions", "books", "orders", "order_items",
        "payments", "user_library", "reading_sessions", "highlights", "notes",
        "blog_posts", "email_templates", "system_settings", "audit_logs",
    ]:
        assert expected in tables, f"missing table: {expected}"
    assert "alembic_version" in tables


def test_default_achievements_are_seeded(db_session):
    from models.achievement import Achievement

    assert db_session.query(Achievement).count() == 6
