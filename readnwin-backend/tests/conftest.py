import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg2
import pytest
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure the test environment BEFORE importing the app configuration.
os.environ["ENVIRONMENT"] = "testing"
os.environ["DB_NAME"] = os.environ.get("TEST_DB_NAME", "readnwin_test")
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["ENABLE_DEBUG_ROUTES"] = "false"
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6380/15")

ADMIN_EMAIL = "admin@readnwin.io"
ADMIN_PASSWORD = "Admin123!Pass"
ADMIN_USERNAME = "admin_test"

_PREPARED = False


def _admin_connection(dbname: str):
    from core.config import settings

    conn = psycopg2.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        dbname=dbname,
        connect_timeout=10,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    return conn


def _prepare_database() -> None:
    """Create/reset the test DB and apply the Alembic schema."""
    global _PREPARED
    if _PREPARED:
        return

    from core.config import settings

    # Recreate a clean test database (never touch the development database).
    admin_conn = _admin_connection("postgres")
    try:
        admin_conn.autocommit = True
        with admin_conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (settings.db_name,))
            if cur.fetchone():
                cur.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()",
                    (settings.db_name,),
                )
                cur.execute(f'DROP DATABASE "{settings.db_name}"')
            cur.execute(f'CREATE DATABASE "{settings.db_name}"')
    finally:
        admin_conn.close()

    env = os.environ.copy()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    subprocess.run(
        [sys.executable, "scripts/seed_permissions.py"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    subprocess.run(
        [
            sys.executable, "create_user.py",
            "--email", ADMIN_EMAIL,
            "--password", ADMIN_PASSWORD,
            "--username", ADMIN_USERNAME,
            "--role", "super_admin",
        ],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    # Clear the test Redis database so rate limits do not leak between runs.
    try:
        import redis

        redis.from_url(os.environ["REDIS_URL"]).flushdb()
    except Exception:
        pass

    _PREPARED = True


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Keep per-IP rate limits from leaking across tests."""
    try:
        import redis

        redis.from_url(os.environ["REDIS_URL"]).flushdb()
    except Exception:
        pass
    yield


@pytest.fixture(scope="session")
def client():
    _prepare_database()
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def db_session():
    _prepare_database()
    from core.database import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session")
def sample_book(db_session):
    from models.book import Book

    book = Book(
        title="Test-Driven Reading",
        author="Ada Lovelace",
        description="A test fixture book.",
        price=1500,
        status="published",
        is_active=True,
        format="ebook",
        is_featured=True,
    )
    db_session.add(book)
    db_session.commit()
    db_session.refresh(book)
    yield book
    from models.cart import Cart
    from models.review import Review
    from models.user_library import UserLibrary

    db_session.query(Cart).filter(Cart.book_id == book.id).delete()
    db_session.query(Review).filter(Review.book_id == book.id).delete()
    db_session.query(UserLibrary).filter(UserLibrary.book_id == book.id).delete()
    db_session.query(Book).filter(Book.id == book.id).delete()
    db_session.commit()


@pytest.fixture(scope="session")
def admin_headers(client):
    response = client.post(
        "/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def user_account(client):
    email = f"reader_{uuid4().hex[:10]}@example.com"
    password = "Reader123!Pass"
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "username": f"reader_{uuid4().hex[:8]}",
            "password": password,
            "first_name": "Test",
            "last_name": "Reader",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    return {
        "email": email,
        "password": password,
        "token": data["access_token"],
        "user_id": data["user"]["id"],
    }


@pytest.fixture(scope="session")
def user_headers(user_account):
    return {"Authorization": f"Bearer {user_account['token']}"}
