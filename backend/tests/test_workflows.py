"""Visual Workflow Builder, AI graph generation, DAG validation, branching, approvals, webhook & scheduler tests."""
import asyncio
import uuid
from sqlalchemy import select

from backend.app.db.models import Workflow
from backend.app.db.session import AsyncSessionLocal
from backend.app.workflows.scheduler import workflow_scheduler


def test_workflow_catalog_and_ai_generation(client, auth_headers):
    cat_res = client.get("/api/workflows/catalog", headers=auth_headers)
    assert cat_res.status_code == 200
    cat = cat_res.json()
    palette_types = {item["node_type"] for item in cat["node_palette"]}
    assert {"manual_trigger", "schedule_trigger", "webhook_trigger", "ai_agent", "condition", "output_report"}.issubset(
        palette_types
    )
    tpl_ids = {t["id"] for t in cat["templates"]}
    assert "tpl_morning_research" in tpl_ids
    assert "tpl_content_creator" in tpl_ids

    gen_res = client.post(
        "/api/workflows/generate",
        headers=auth_headers,
        json={
            "prompt": "Every morning at 8 AM collect AI research papers, summarize them, identify datasets, build a report, and email me",
            "save_workflow": True,
        },
    )
    assert gen_res.status_code == 200
    body = gen_res.json()
    assert body["trigger_type"] == "schedule"
    assert body["validation"]["valid"] is True
    assert len(body["nodes"]) >= 4
    assert len(body["edges"]) >= 3
    assert body["ai_rationale"]
    assert "saved_workflow" in body

    saved_id = body["saved_workflow"]["id"]
    del_res = client.delete(f"/api/workflows/{saved_id}", headers=auth_headers)
    assert del_res.status_code == 200


def test_workflow_crud_cycle_validation_and_duplicate(client, auth_headers):
    # Reject cyclic graph
    cycle_res = client.post(
        "/api/workflows",
        headers=auth_headers,
        json={
            "name": "Cyclic Graph",
            "trigger_type": "manual",
            "nodes": [
                {"id": "n1", "category": "ai", "node_type": "llm_prompt", "label": "Step 1", "config": {}},
                {"id": "n2", "category": "ai", "node_type": "llm_prompt", "label": "Step 2", "config": {}},
            ],
            "edges": [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n1"},
            ],
        },
    )
    assert cycle_res.status_code == 400
    assert "cycle" in cycle_res.json()["detail"].lower()

    # Valid workflow creation
    create_res = client.post(
        "/api/workflows",
        headers=auth_headers,
        json={
            "name": "Valid Research Flow",
            "description": "Summarize AI architectures",
            "trigger_type": "manual",
            "nodes": [
                {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Start", "config": {}},
                {"id": "n2", "category": "output", "node_type": "output_report", "label": "Report", "config": {"format": "markdown"}},
            ],
            "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
        },
    )
    assert create_res.status_code == 201
    wf = create_res.json()
    wf_id = wf["id"]
    assert wf["validation"]["valid"] is True
    assert wf["has_webhook_token"] is False

    upd_res = client.put(
        f"/api/workflows/{wf_id}",
        headers=auth_headers,
        json={"name": "Updated Research Flow", "description": "Updated desc"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["name"] == "Updated Research Flow"

    val_res = client.post(f"/api/workflows/{wf_id}/validate", headers=auth_headers)
    assert val_res.status_code == 200
    assert val_res.json()["valid"] is True

    dup_res = client.post(f"/api/workflows/{wf_id}/duplicate", headers=auth_headers)
    assert dup_res.status_code == 201
    dup = dup_res.json()
    assert dup["name"].endswith("(Copy)")

    assert client.delete(f"/api/workflows/{wf_id}", headers=auth_headers).status_code == 200
    assert client.delete(f"/api/workflows/{dup['id']}", headers=auth_headers).status_code == 200


def test_workflow_conditional_branch_execution(client, auth_headers):
    nodes = [
        {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Start", "config": {}},
        {
            "id": "n2",
            "category": "logic",
            "node_type": "condition",
            "label": "Is OK?",
            "config": {"field": "ok", "operator": "truthy"},
        },
        {
            "id": "n3",
            "category": "output",
            "node_type": "output_notification",
            "label": "True Branch",
            "config": {"message": "Took TRUE path"},
        },
        {
            "id": "n4",
            "category": "output",
            "node_type": "output_notification",
            "label": "False Branch",
            "config": {"message": "Took FALSE path"},
        },
    ]
    edges = [
        {"id": "e1", "source": "n1", "target": "n2"},
        {"id": "e2", "source": "n2", "target": "n3", "sourceHandle": "true", "label": "true"},
        {"id": "e3", "source": "n2", "target": "n4", "sourceHandle": "false", "label": "false"},
    ]
    create_res = client.post(
        "/api/workflows",
        headers=auth_headers,
        json={"name": "Conditional Router", "trigger_type": "manual", "nodes": nodes, "edges": edges},
    )
    assert create_res.status_code == 201
    wf_id = create_res.json()["id"]

    run_true = client.post(
        f"/api/workflows/{wf_id}/run",
        headers=auth_headers,
        json={"initial_input": {}, "background": False},
    )
    assert run_true.status_code == 200
    r1 = run_true.json()
    assert r1["status"] == "COMPLETED"
    assert r1["node_results"]["n2"]["branch_taken"] == "true"
    assert r1["node_results"]["n3"]["status"] == "COMPLETED"
    assert r1["node_results"]["n4"]["status"] == "SKIPPED"

    # Switch condition to evaluate FALSE
    nodes[1]["config"] = {"field": "ok", "operator": "equals", "value": False}
    assert client.put(f"/api/workflows/{wf_id}", headers=auth_headers, json={"nodes": nodes}).status_code == 200

    run_false = client.post(
        f"/api/workflows/{wf_id}/run",
        headers=auth_headers,
        json={"initial_input": {}, "background": False},
    )
    assert run_false.status_code == 200
    r2 = run_false.json()
    assert r2["status"] == "COMPLETED"
    assert r2["node_results"]["n2"]["branch_taken"] == "false"
    assert r2["node_results"]["n3"]["status"] == "SKIPPED"
    assert r2["node_results"]["n4"]["status"] == "COMPLETED"

    client.delete(f"/api/workflows/{wf_id}", headers=auth_headers)


def test_workflow_approval_gate_approve_and_reject(client, auth_headers):
    conn_res = client.post(
        "/api/tools/connect",
        headers=auth_headers,
        json={"tool_id": "gmail_send", "use_simulated": True},
    )
    assert conn_res.status_code == 200
    assert conn_res.json()["status"] == "simulated"

    try:
        create_res = client.post(
            "/api/workflows",
            headers=auth_headers,
            json={
                "name": "Approval Gated Email",
                "trigger_type": "manual",
                "nodes": [
                    {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Start", "config": {}},
                    {
                        "id": "n2",
                        "category": "application",
                        "node_type": "tool_action",
                        "label": "Send Briefing Email",
                        "config": {
                            "tool_id": "gmail_send",
                            "to": "team@zenith.ai",
                            "subject": "Daily Brief",
                            "permission_level": "EXTERNAL_ACTION",
                        },
                    },
                    {
                        "id": "n3",
                        "category": "output",
                        "node_type": "output_notification",
                        "label": "After Email Notice",
                        "config": {"message": "Completed post-email step"},
                    },
                ],
                "edges": [
                    {"id": "e1", "source": "n1", "target": "n2"},
                    {"id": "e2", "source": "n2", "target": "n3"},
                ],
            },
        )
        assert create_res.status_code == 201
        wf_id = create_res.json()["id"]

        # First run: pause at EXTERNAL_ACTION -> approve
        r1 = client.post(
            f"/api/workflows/{wf_id}/run",
            headers=auth_headers,
            json={"initial_input": {}, "background": False},
        )
        assert r1.status_code == 200
        run1 = r1.json()
        assert run1["status"] == "AWAITING_APPROVAL"
        assert run1["pending_approval"]["node_id"] == "n2"
        assert run1["pending_approval"]["permission_level"] == "EXTERNAL_ACTION"

        apr = client.post(
            f"/api/workflows/runs/{run1['id']}/approve",
            headers=auth_headers,
            json={"decision": "approve", "decision_note": "Approved for briefing"},
        )
        assert apr.status_code == 200
        run1_done = apr.json()
        assert run1_done["status"] == "COMPLETED"
        assert run1_done["node_results"]["n2"]["status"] == "COMPLETED"
        assert run1_done["node_results"]["n2"]["simulated"] is True
        assert run1_done["node_results"]["n3"]["status"] == "COMPLETED"

        # Second run: pause -> reject skips n2 and downstream n3 cleanly
        r2 = client.post(
            f"/api/workflows/{wf_id}/run",
            headers=auth_headers,
            json={"initial_input": {}, "background": False},
        )
        assert r2.status_code == 200
        run2 = r2.json()
        assert run2["status"] == "AWAITING_APPROVAL"

        rej = client.post(
            f"/api/workflows/runs/{run2['id']}/approve",
            headers=auth_headers,
            json={"decision": "reject", "decision_note": "Hold email send"},
        )
        assert rej.status_code == 200
        run2_done = rej.json()
        assert run2_done["status"] == "COMPLETED"
        assert run2_done["node_results"]["n2"]["status"] == "SKIPPED"
        assert run2_done["node_results"]["n3"]["status"] == "SKIPPED"

        client.delete(f"/api/workflows/{wf_id}", headers=auth_headers)
    finally:
        client.post(
            "/api/tools/connect",
            headers=auth_headers,
            json={"tool_id": "gmail_send", "use_simulated": False},
        )


def test_workflow_cross_user_isolation_webhook_and_scheduler(client, auth_headers):
    # Create webhook workflow for user 1
    wh_res = client.post(
        "/api/workflows",
        headers=auth_headers,
        json={
            "name": "Webhook Flow",
            "trigger_type": "webhook",
            "nodes": [
                {"id": "n1", "category": "trigger", "node_type": "webhook_trigger", "label": "Webhook", "config": {}},
                {"id": "n2", "category": "output", "node_type": "output_report", "label": "Webhook Report", "config": {}},
            ],
            "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
        },
    )
    assert wh_res.status_code == 201
    wh_id = wh_res.json()["id"]
    assert wh_res.json()["has_webhook_token"] is True

    # Unauthorized webhook attempts MUST be rejected with 401
    assert client.post(f"/api/workflows/{wh_id}/webhook", json={"event": "ping"}).status_code == 401
    assert (
        client.post(
            f"/api/workflows/{wh_id}/webhook",
            headers={"X-Webhook-Token": "invalid-token"},
            json={"event": "ping"},
        ).status_code
        == 401
    )

    async def _fetch_token() -> str:
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(Workflow.webhook_token).where(Workflow.id == wh_id))
            return res.scalar_one()

    token = asyncio.run(_fetch_token())
    wh_exec = client.post(
        f"/api/workflows/{wh_id}/webhook",
        headers={"X-Webhook-Token": token},
        json={"event": "repo_push"},
    )
    assert wh_exec.status_code == 200
    run_data = wh_exec.json()
    assert run_data["status"] == "COMPLETED"
    assert run_data["trigger_source"] == "webhook"
    run_id = run_data["id"]

    # Second isolated user MUST get 404 for user 1's workflow & runs
    email2 = f"wf_iso_{uuid.uuid4().hex[:8]}@zenith.ai"
    reg2 = client.post(
        "/api/auth/register",
        json={"email": email2, "full_name": "Isolated User", "password": "StrongPassword123!"},
    )
    assert reg2.status_code == 201
    u2_headers = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

    assert client.get(f"/api/workflows/{wh_id}", headers=u2_headers).status_code == 404
    assert client.put(f"/api/workflows/{wh_id}", headers=u2_headers, json={"name": "Hijack"}).status_code == 404
    assert client.delete(f"/api/workflows/{wh_id}", headers=u2_headers).status_code == 404
    assert (
        client.post(f"/api/workflows/{wh_id}/run", headers=u2_headers, json={"initial_input": {}, "background": False}).status_code
        == 404
    )
    assert client.get(f"/api/workflows/runs/{run_id}", headers=u2_headers).status_code == 404

    # Scheduler test
    sched_res = client.post(
        "/api/workflows",
        headers=auth_headers,
        json={
            "name": "Scheduled Briefing",
            "trigger_type": "schedule",
            "schedule_cron": "0 * * * *",
            "schedule_interval_minutes": 60,
            "is_active": True,
            "nodes": [
                {"id": "n1", "category": "trigger", "node_type": "schedule_trigger", "label": "Hourly", "config": {}},
                {"id": "n2", "category": "output", "node_type": "output_notification", "label": "Notify", "config": {"message": "Scheduled check complete"}},
            ],
            "edges": [{"id": "e1", "source": "n1", "target": "n2"}],
        },
    )
    assert sched_res.status_code == 201
    sched_id = sched_res.json()["id"]

    first_count = asyncio.run(workflow_scheduler.run_due_workflows())
    assert first_count >= 1
    second_count = asyncio.run(workflow_scheduler.run_due_workflows())
    assert second_count == 0

    runs_res = client.get(f"/api/workflows/{sched_id}/runs", headers=auth_headers)
    assert runs_res.status_code == 200
    assert runs_res.json()["runs"][0]["trigger_source"] == "schedule"
    assert runs_res.json()["runs"][0]["status"] == "COMPLETED"

    client.delete(f"/api/workflows/{wh_id}", headers=auth_headers)
    client.delete(f"/api/workflows/{sched_id}", headers=auth_headers)
