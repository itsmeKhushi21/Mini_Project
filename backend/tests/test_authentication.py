from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.models.user import User
from app.routes.auth import router as auth_router
from app.utils.dependencies import get_current_user, require_roles
from app.utils.security import hash_password


PASSWORD = "Correct Horse Battery"


@pytest.fixture
def auth_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    User.__table__.create(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False)

    with test_sessions() as db:
        db.add_all(
            [
                User(
                    user_id=1,
                    full_name="Citizen Test",
                    email="citizen@example.test",
                    password_hash=hash_password(PASSWORD),
                    role="citizen",
                    is_active=True,
                ),
                User(
                    user_id=2,
                    full_name="Driver Test",
                    email="driver@example.test",
                    password_hash=hash_password(PASSWORD),
                    role="driver",
                    is_active=True,
                ),
                User(
                    user_id=3,
                    full_name="Manager Test",
                    email="Manager.Case@example.test",
                    password_hash=hash_password(PASSWORD),
                    role="Manager",
                    is_active=True,
                ),
                User(
                    user_id=4,
                    full_name="Inactive Test",
                    email="inactive@example.test",
                    password_hash=hash_password(PASSWORD),
                    role="citizen",
                    is_active=False,
                ),
            ]
        )
        db.commit()

    app = FastAPI()
    app.include_router(auth_router)

    def override_get_db():
        db = test_sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.parametrize(
    ("email", "role"),
    [
        ("citizen@example.test", "citizen"),
        ("driver@example.test", "driver"),
        ("MANAGER.CASE@example.test", "manager"),
    ],
)
def test_login_supports_all_user_roles(auth_client, email, role):
    response = auth_client.post(
        "/auth/login",
        json={"email": email, "password": PASSWORD, "role": role},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["role"] == role
    assert body["user"]["is_active"] is True


def test_login_rejects_incorrect_password(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "driver@example.test",
            "password": "Wrong Password",
            "role": "driver",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_rejects_nonexistent_email(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "missing@example.test",
            "password": PASSWORD,
            "role": "manager",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_rejects_role_mismatch(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "driver@example.test",
            "password": PASSWORD,
            "role": "manager",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "This account is not registered for the selected role"
    )


def test_login_rejects_invalid_role(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "driver@example.test",
            "password": PASSWORD,
            "role": "supervisor",
        },
    )

    assert response.status_code == 422


def test_login_rejects_inactive_account(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "inactive@example.test",
            "password": PASSWORD,
            "role": "citizen",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Your account is inactive"


def test_login_normalizes_requested_role(auth_client):
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "Manager.Case@example.test",
            "password": PASSWORD,
            "role": " Manager ",
        },
    )

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"


def test_role_guard_normalizes_database_role():
    app = FastAPI()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        role="Manager"
    )

    @app.get("/manager-only")
    def manager_only(
        current_user=Depends(require_roles("manager")),
    ):
        return {"role": current_user.role}

    with TestClient(app) as client:
        response = client.get("/manager-only")

    assert response.status_code == 200
    assert response.json()["role"] == "Manager"
