import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="nexora-test-")
os.environ["NEXORA_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ["NEXORA_SEED_ON_STARTUP"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASSWORDS = {
    "admin@nexora.demo": "NexoraAdmin!26",
    "executive@nexora.demo": "NexoraExec!26",
    "sales.manager@nexora.demo": "NexoraManager!26",
    "marketing.manager@nexora.demo": "NexoraManager!26",
}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    for email, pwd in PASSWORDS.items():
        r = client.post("/api/auth/login", json={"email": email, "password": pwd})
        assert r.status_code == 200, r.text
        out[email.split("@")[0]] = r.json()["token"]
    return out


def auth(token):
    return {"Authorization": f"Bearer {token}"}
