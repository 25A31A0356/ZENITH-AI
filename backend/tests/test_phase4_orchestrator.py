"""Phase 4 tests: 11-stage Agent Orchestrator, DAG planning, approvals, cancellation."""
from backend.app.orchestrator.planner import validate_and_normalize_steps
from backend.app.orchestrator.states import TaskStatus


def test_plan_preview_internship_and_simple_request(client, auth_headers):
    # Multi-step goal produces structured DAG plan
    res = client.post(
        "/api/agent/plan",
        headers=auth_headers,
        json={"goal": "Research suitable AI engineering internships and create a shortlist"},
    )
    assert res.status_code == 200
    plan = res.json()["plan"]
    assert plan["intent_category"] == "research"
    assert len(plan["steps"]) >= 4
    assert "VerificationAgent" in plan["selected_agents"]

    # Simple factual request must NOT spin up unnecessary specialized agents
    simple = client.post(
        "/api/agent/plan",
        headers=auth_headers,
        json={"goal": "What is binary search?"},
    )
    assert simple.status_code == 200
    s_plan = simple.json()["plan"]
    assert s_plan["complexity"] == "simple"
    assert len(s_plan["steps"]) == 1


def test_dag_validation_prevents_cycles():
    steps = validate_and_normalize_steps(
        [
            {"step_order": 1, "description": "A", "dependencies": [1, 2, 99]},
            {"step_order": 2, "description": "B", "dependencies": [1, 2]},
        ]
    )
    assert steps[0].dependencies == []
    assert steps[1].dependencies == [1]


def test_inspect_before_execute_and_full_pipeline_logs(client, auth_headers):
    created = client.post(
        "/api/agent/run",
        headers=auth_headers,
        json={
            "goal": "Compare Python async frameworks and summarize tradeoffs",
            "execute_immediately": False,
        },
    )
    assert created.status_code == 200
    data = created.json()
    task_id = data["id"]
    assert data["status"] == TaskStatus.PENDING.value
    assert len(data["steps"]) >= 2

    executed = client.post(f"/api/agent/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    ex_data = executed.json()
    assert ex_data["status"] == TaskStatus.COMPLETED.value
    assert ex_data["verification_report"]["passed"] is True
    stages = {lg["stage"] for lg in ex_data["logs"]}
    assert {
        "USER_REQUEST",
        "CONTEXT_RETRIEVAL",
        "INPUT_UNDERSTANDING",
        "INTENT_CLASSIFICATION",
        "TASK_PLANNING",
        "TOOL_SELECTION",
        "TOOL_EXECUTION",
        "RESULT_OBSERVATION",
        "VERIFICATION",
        "FINAL_RESPONSE",
    }.issubset(stages)


def test_approval_checkpoint_approve_and_reject(client, auth_headers):
    custom_plan = [
        {
            "step_order": 1,
            "description": "Draft quarterly update",
            "selected_agent": "ProductivityAgent",
            "permission_level": "READ",
            "dependencies": [],
        },
        {
            "step_order": 2,
            "description": "Send email externally to stakeholders",
            "selected_agent": "ProductivityAgent",
            "permission_level": "EXTERNAL_ACTION",
            "dependencies": [1],
        },
    ]

    # 1) Test approve flow
    run1 = client.post(
        "/api/agent/run",
        headers=auth_headers,
        json={"goal": "Draft and send quarterly update", "plan_override": custom_plan},
    )
    assert run1.status_code == 200
    t1 = run1.json()
    assert t1["status"] == TaskStatus.AWAITING_APPROVAL.value
    assert len(t1["approvals"]) == 1
    assert t1["approvals"][0]["status"] == "PENDING"

    apr1 = client.post(
        f"/api/agent/tasks/{t1['id']}/approve",
        headers=auth_headers,
        json={"decision": "approve", "decision_note": "Confirmed by operator"},
    )
    assert apr1.status_code == 200
    assert apr1.json()["status"] == TaskStatus.COMPLETED.value
    assert apr1.json()["approvals"][0]["status"] == "APPROVED"

    # 2) Test reject flow
    run2 = client.post(
        "/api/agent/run",
        headers=auth_headers,
        json={"goal": "Draft and send quarterly update 2", "plan_override": custom_plan},
    )
    t2 = run2.json()
    assert t2["status"] == TaskStatus.AWAITING_APPROVAL.value

    rej = client.post(
        f"/api/agent/tasks/{t2['id']}/approve",
        headers=auth_headers,
        json={"decision": "reject", "decision_note": "Do not send externally"},
    )
    assert rej.status_code == 200
    rj = rej.json()
    assert rj["status"] == TaskStatus.COMPLETED.value
    assert rj["steps"][1]["status"] == "SKIPPED"
    assert len(rj["incomplete_items"]) >= 1


def test_task_cancellation_and_chat_agent_mode(client, auth_headers):
    pending = client.post(
        "/api/agent/run",
        headers=auth_headers,
        json={"goal": "Build a multi-step research workflow", "execute_immediately": False},
    )
    tid = pending.json()["id"]

    cancelled = client.post(f"/api/agent/tasks/{tid}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == TaskStatus.CANCELLED.value

    chat_agent = client.post(
        "/api/chat",
        headers=auth_headers,
        json={"message": "Create a structured study plan for linear algebra", "run_as_agent": True},
    )
    assert chat_agent.status_code == 200
    body = chat_agent.json()
    assert body["task_id"].startswith("task_")
    assert body["task_status"] == TaskStatus.COMPLETED.value
