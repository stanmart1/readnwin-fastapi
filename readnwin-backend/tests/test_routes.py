import os
import subprocess
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_route_audit_is_clean():
    """No duplicate, shadowed, or unauthenticated admin routes."""
    env = os.environ.copy()
    env["ENABLE_DEBUG_ROUTES"] = "false"
    result = subprocess.run(
        [sys.executable, "scripts/audit_routes.py"],
        cwd=BACKEND_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert result.returncode == 0, result.stdout


def test_admin_user_status_requires_auth(client):
    response = client.put("/admin/users/1/status", params={"is_active": "false"})
    assert response.status_code == 401


def test_admin_notification_stats_requires_auth(client):
    assert client.get("/admin/notifications/stats").status_code == 401


def test_public_system_settings_remains_public(client):
    response = client.get("/admin/system-settings/public")
    assert response.status_code == 200
    assert isinstance(response.json(), (dict, list))


def test_static_routes_are_not_shadowed(client, sample_book):
    # A dynamic /{book_id} route must not swallow /categories/.
    categories = client.get("/api/books/categories/")
    assert categories.status_code == 200, categories.text

    # /cart/clear must not be interpreted as a numeric item id.
    # (401 here is expected because auth runs before path handling.)
    cleared = client.delete("/cart/clear")
    assert cleared.status_code == 401


def test_email_template_static_routes_are_not_shadowed(client, user_headers):
    # Wrong credentials reach the route (401/403), not a 422 path parse error.
    for path in (
        "/admin/email/templates/categories",
        "/admin/email/templates/stats",
    ):
        response = client.get(path, headers=user_headers)
        assert response.status_code == 403, (path, response.status_code, response.text)


def test_debug_and_docs_are_disabled_in_production():
    env = os.environ.copy()
    env["ENVIRONMENT"] = "production"
    env["ENABLE_DEBUG_ROUTES"] = "true"  # must still be ignored in production
    code = (
        "from main import app;"
        "paths={r.path for r in app.routes};"
        "assert '/debug/storage' not in paths, 'debug route exposed in production';"
        "assert '/docs' not in paths, 'docs exposed in production';"
        "print('ok')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert result.returncode == 0, result.stdout


def test_openapi_has_no_duplicate_operation_ids(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200, response.text
    schema = response.json()
    operation_ids = [
        operation.get("operationId")
        for path_item in schema["paths"].values()
        for operation in path_item.values()
        if isinstance(operation, dict)
    ]
    duplicates = {op for op in operation_ids if op and operation_ids.count(op) > 1}
    assert not duplicates, f"duplicate operationIds: {sorted(duplicates)}"
