"""Phase 10 tests: Security hardening, Fernet secret protection, tenant isolation, rate limits, E2E."""
import io
from pathlib import Path
import uuid
import pytest
from fastapi import HTTPException

from backend.app.core.rate_limit import SlidingWindowRateLimiter
from backend.app.core.security import deobfuscate_secret, mask_secret, obfuscate_secret


def test_fernet_secret_encryption_and_no_frontend_key_leak(client, auth_headers):
    sample_key = "AIzaSyDemoSecretKeyForEncryptionCheck123456"
    encrypted = obfuscate_secret(sample_key)
    assert encrypted.startswith("fernet:")
    assert sample_key not in encrypted
    assert deobfuscate_secret(encrypted) == sample_key
    assert mask_secret(encrypted) == "AIza••••3456"

    # Update model key and ensure GET /api/models never leaks plaintext
    upd = client.put(
        "/api/models",
        headers=auth_headers,
        json={
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "api_key": sample_key,
            "activate": False,
        },
    )
    assert upd.status_code == 200
    models_text = client.get("/api/models", headers=auth_headers).text
    assert sample_key not in models_text

    # Verify frontend source never embeds secret API env keys
    frontend_src = Path("frontend/src")
    for ts_file in frontend_src.rglob("*.ts*"):
        txt = ts_file.read_text(encoding="utf-8")
        assert "GEMINI_API_KEY" not in txt
        assert "OPENAI_API_KEY" not in txt
        assert "JWT_SECRET_KEY" not in txt


def test_cross_user_isolation(client, auth_headers):
    # Register a second isolated user
    email2 = f"isolated_{uuid.uuid4().hex[:8]}@zenith.ai"
    reg = client.post(
        "/api/auth/register",
        json={"email": email2, "full_name": "Second Operator", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    u2_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # User 1 creates memory, file, and task
    mem = client.post(
        "/api/memory",
        headers=auth_headers,
        json={"layer": "long_term", "key": "private_pref", "content": "User 1 private note"},
    ).json()
    up = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("u1_secret.txt", io.BytesIO(b"User 1 private file text"), "text/plain")},
    ).json()["document"]
    task = client.post(
        "/api/agent/run",
        headers=auth_headers,
        json={"goal": "Explain recursion concisely", "execute_immediately": False},
    ).json()

    # User 2 MUST NOT access User 1's resources
    assert client.get(f"/api/agent/tasks/{task['id']}", headers=u2_headers).status_code == 404
    assert client.post(f"/api/agent/tasks/{task['id']}/cancel", headers=u2_headers).status_code == 404
    assert client.get(f"/api/files/{up['id']}", headers=u2_headers).status_code == 404
    assert client.delete(f"/api/memory/{mem['id']}", headers=u2_headers).status_code == 404

    # Cleanup User 1 artifacts
    client.delete(f"/api/files/{up['id']}", headers=auth_headers)
    client.delete(f"/api/memory/{mem['id']}", headers=auth_headers)
    client.post(f"/api/agent/tasks/{task['id']}/cancel", headers=auth_headers)


def test_rate_limiter_enforces_429():
    limiter = SlidingWindowRateLimiter(limit_per_minute=3)
    limiter.check("u_test")
    limiter.check("u_test")
    limiter.check("u_test")
    with pytest.raises(HTTPException) as exc:
        limiter.check("u_test")
    assert exc.value.status_code == 429


def test_end_to_end_workflow_upload_analyze_verify_history(client, auth_headers):
    csv_bytes = b"sprint,velocity,bugs\nS1,32,4\nS2,38,3\nS3,44,1\n"
    up = client.post(
        "/api/files/upload",
        headers=auth_headers,
        files={"file": ("sprint_e2e.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up.status_code == 201
    doc_id = up.json()["document"]["id"]

    chat_res = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Analyze sprint velocity CSV metrics and identify trend",
            "run_as_agent": True,
            "document_ids": [doc_id],
        },
    )
    assert chat_res.status_code == 200
    task_id = chat_res.json()["task_id"]

    task = client.get(f"/api/agent/tasks/{task_id}", headers=auth_headers).json()
    assert task["status"] == "COMPLETED"
    assert task["verification_report"]["passed"] is True
    assert "velocity" in (task["final_response"] or "").lower()

    logs = client.get(f"/api/executions?task_id={task_id}", headers=auth_headers)
    assert logs.status_code == 200
    assert len(logs.json()["logs"]) >= 6

    client.delete(f"/api/files/{doc_id}", headers=auth_headers)


def test_chat_background_streaming_mode(client, auth_headers):
    import time

    res = client.post(
        "/api/chat",
        headers=auth_headers,
        json={
            "message": "Create a short study plan for linear algebra",
            "run_as_agent": True,
            "background": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    task_id = data["task_id"]
    assert task_id.startswith("task_")

    # Poll briefly until background task completes
    final = None
    for _ in range(30):
        t = client.get(f"/api/agent/tasks/{task_id}", headers=auth_headers).json()
        if t["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            final = t
            break
        time.sleep(0.15)
    assert final is not None
    assert final["status"] == "COMPLETED"
    assert final["verification_report"]["passed"] is True
