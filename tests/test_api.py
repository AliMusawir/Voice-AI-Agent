"""
Integration tests for the REST API. Run with: pytest
Uses a throwaway SQLite file so it never touches patients.db.
"""
import os
import sys

os.environ["DATABASE_URL"] = "sqlite:///./test_patients.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID_PATIENT = {
    "first_name": "Jamie",
    "last_name": "O'Connor",
    "date_of_birth": "1992-06-15",
    "sex": "Other",
    "phone_number": "5125550100",
    "email": "jamie@example.com",
    "address_line_1": "789 Elm St",
    "city": "Denver",
    "state": "CO",
    "zip_code": "80202",
}


@pytest.fixture(autouse=True, scope="module")
def cleanup():
    yield
    if os.path.exists("test_patients.db"):
        os.remove("test_patients.db")


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "ok"


def test_create_patient_success():
    r = client.post("/patients", json=VALID_PATIENT)
    assert r.status_code == 201
    body = r.json()
    assert body["error"] is None
    assert body["data"]["first_name"] == "Jamie"
    assert body["data"]["patient_id"]


def test_create_patient_invalid_dob_future():
    bad = {**VALID_PATIENT, "phone_number": "5125550199", "date_of_birth": "2999-01-01"}
    r = client.post("/patients", json=bad)
    assert r.status_code == 422
    assert r.json()["error"] is not None


def test_create_patient_invalid_phone():
    bad = {**VALID_PATIENT, "phone_number": "123"}
    r = client.post("/patients", json=bad)
    assert r.status_code == 422


def test_create_patient_invalid_state():
    bad = {**VALID_PATIENT, "phone_number": "5125550111", "state": "ZZ"}
    r = client.post("/patients", json=bad)
    assert r.status_code == 422


def test_duplicate_phone_number_rejected():
    dup = {**VALID_PATIENT, "phone_number": "5125550100"}  # already created above
    r = client.post("/patients", json=dup)
    assert r.status_code == 409


def test_list_patients_filter_by_last_name():
    r = client.get("/patients", params={"last_name": "O'Connor"})
    assert r.status_code == 200
    assert len(r.json()["data"]) >= 1


def test_get_patient_by_id_and_404():
    created = client.post("/patients", json={**VALID_PATIENT, "phone_number": "5125550122"}).json()["data"]
    pid = created["patient_id"]

    r = client.get(f"/patients/{pid}")
    assert r.status_code == 200
    assert r.json()["data"]["patient_id"] == pid

    r404 = client.get("/patients/does-not-exist")
    assert r404.status_code == 404


def test_partial_update():
    created = client.post("/patients", json={**VALID_PATIENT, "phone_number": "5125550133"}).json()["data"]
    pid = created["patient_id"]

    r = client.put(f"/patients/{pid}", json={"city": "Boulder"})
    assert r.status_code == 200
    assert r.json()["data"]["city"] == "Boulder"
    assert r.json()["data"]["last_name"] == "O'Connor"  # untouched fields preserved


def test_soft_delete_then_404():
    created = client.post("/patients", json={**VALID_PATIENT, "phone_number": "5125550144"}).json()["data"]
    pid = created["patient_id"]

    r = client.delete(f"/patients/{pid}")
    assert r.status_code == 200
    assert r.json()["data"]["deleted"] is True

    r2 = client.get(f"/patients/{pid}")
    assert r2.status_code == 404  # soft-deleted, no longer retrievable via normal GET


def test_data_persists_across_requests():
    """Simulates 'call back later' — data written in one request is visible in another."""
    created = client.post("/patients", json={**VALID_PATIENT, "phone_number": "5125550155", "last_name": "Persisted"}).json()["data"]
    r = client.get("/patients", params={"phone_number": "5125550155"})
    assert r.status_code == 200
    names = [p["last_name"] for p in r.json()["data"]]
    assert "Persisted" in names
