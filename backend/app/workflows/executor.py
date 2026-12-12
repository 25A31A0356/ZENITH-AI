"""Canonical Workflow Graph Executor supporting triggers, AI, tools, branching, and approvals."""
import asyncio
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.router import agent_router
from backend.app.ai.prompts import CHAT_SYSTEM_PROMPT
from backend.app.ai.provider import llm_gateway
from backend.app.core.events import event_bus
from backend.app.db.models import (
    AgentTask,
    ExecutionLog,
    PermissionPolicy,
    TaskStep,
    Workflow,
    WorkflowRun,
    gen_id,
    utcnow,
)
from backend.app.tools.executor import tool_executor
from backend.app.workflows.validator import validate_workflow_graph


def _safe_eval_condition(cfg: Dict[str, Any], upstream_outputs: List[Dict[str, Any]]) -> bool:
    """Evaluates structured condition safely without arbitrary eval()."""
    field = str(cfg.get("field") or "ok")
    op = str(cfg.get("operator") or "truthy").lower()
    expected = cfg.get("value")

    combined: Dict[str, Any] = {}
    for out in upstream_outputs:
        if isinstance(out, dict):
            combined.update(out)
            if "hits" in out and isinstance(out["hits"], list):
                combined["hits_count"] = len(out["hits"])
            if "results" in out and isinstance(out["results"], list):
                combined["results_count"] = len(out["results"])

    actual = combined.get(field)
    if op == "truthy":
        return bool(actual)
    if op == "exists":
        return actual is not None
    if op == "equals":
        return actual == expected or str(actual) == str(expected)
    if op == "contains":
        return str(expected or "").lower() in str(actual or "").lower()
    try:
        num_actual = float(actual if actual is not None else 0)
        num_exp = float(expected if expected is not None else 0)
        if op == "gt":
            return num_actual > num_exp
        if op == "lt":
            return num_actual < num_exp
        if op == "gte":
            return num_actual >= num_exp
    except (TypeError, ValueError):
        return False
    return False


class WorkflowExecutor:
    """Executes visual/AI workflows node-by-node with security & approval gates."""

    async def execute_workflow(
        self,
        db: AsyncSession,
        *,
        workflow: Workflow,
        user_id: str,
        trigger_source: str = "manual",
        initial_input: Optional[Dict[str, Any]] = None,
        existing_run: Optional[WorkflowRun] = None,
        approved_node_id: Optional[str] = None,
        rejected_node_id: Optional[str] = None,
        tools_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> WorkflowRun:
        nodes = list(workflow.nodes or [])
        edges = list(workflow.edges or [])
        validation = validate_workflow_graph(nodes, edges, tools_map)

        run = existing_run
        if not run:
            run = WorkflowRun(
                id=gen_id("wfrun"),
                workflow_id=workflow.id,
                user_id=user_id,
                trigger_source=trigger_source,
                status="RUNNING",
                node_results={},
                execution_logs=[],
                pending_approval={},
                started_at=utcnow(),
            )
            db.add(run)
            await db.flush()
        else:
            run.status = "RUNNING"
            run.pending_approval = {}

        if not validation["valid"]:
            run.status = "FAILED"
            run.error_message = "; ".join(validation["errors"])
            run.completed_at = utcnow()
            await db.commit()
            return run

        node_by_id = {n["id"]: n for n in nodes}
        incoming_edges: Dict[str, List[Dict[str, Any]]] = {n["id"]: [] for n in nodes}
        outgoing_edges: Dict[str, List[Dict[str, Any]]] = {n["id"]: [] for n in nodes}
        for e in edges:
            if e["target"] in incoming_edges and e["source"] in outgoing_edges:
                incoming_edges[e["target"]].append(e)
                outgoing_edges[e["source"]].append(e)

        node_results: Dict[str, Any] = dict(run.node_results or {})
        logs: List[Dict[str, Any]] = list(run.execution_logs or [])
        llm_cfg = await llm_gateway.resolve_config(db)

        def _append_log(node_id: str, status: str, msg: str) -> None:
            logs.append(
                {
                    "timestamp": utcnow().isoformat(),
                    "node_id": node_id,
                    "status": status,
                    "message": msg,
                }
            )

        await event_bus.publish(
            "workflow_run_started",
            {"workflow_id": workflow.id, "run_id": run.id, "node_count": len(nodes)},
        )

        skipped_edges: Set[str] = set()
        failed_flag = False

        for nid in validation["topological_order"]:
            if nid in node_results and node_results[nid].get("status") in ("COMPLETED", "SKIPPED"):
                # Re-propagate conditional skips from previously completed condition nodes on resume
                if node_results[nid].get("status") == "COMPLETED" and node_by_id[nid].get("node_type") == "condition":
                    branch = "true" if node_results[nid].get("branch_taken") == "true" else "false"
                    for oe in outgoing_edges.get(nid, []):
                        sh = str(oe.get("sourceHandle") or oe.get("label") or "").lower()
                        if sh and sh != branch:
                            skipped_edges.add(oe["id"])
                continue

            node = node_by_id[nid]
            inc = incoming_edges.get(nid, [])
            # Check if ALL incoming edges were blocked/skipped by conditional routing or upstream failure
            if inc:
                active_inc = [
                    e for e in inc
                    if e["id"] not in skipped_edges
                    and (node_results.get(e["source"]) or {}).get("status") == "COMPLETED"
                ]
                if not active_inc:
                    node_results[nid] = {
                        "status": "SKIPPED",
                        "label": node.get("label", nid),
                        "summary": "Skipped due to upstream branch or failure.",
                    }
                    for oe in outgoing_edges.get(nid, []):
                        skipped_edges.add(oe["id"])
                    _append_log(nid, "SKIPPED", f"Skipped '{node.get('label', nid)}'.")
                    continue

            if rejected_node_id == nid:
                node_results[nid] = {
                    "status": "SKIPPED",
                    "label": node.get("label", nid),
                    "summary": "Skipped: action rejected by user approval gate.",
                }
                for oe in outgoing_edges.get(nid, []):
                    skipped_edges.add(oe["id"])
                _append_log(nid, "WARN", f"User rejected node '{node.get('label', nid)}'.")
                continue

            cfg = dict(node.get("config") or {})
            perm = str(cfg.get("permission_level") or "READ").upper()
            if node.get("node_type") == "human_approval" and perm not in ("EXTERNAL_ACTION", "RESTRICTED"):
                perm = "EXTERNAL_ACTION"
            tool_id = cfg.get("tool_id")
            if tool_id and tools_map and tool_id in tools_map:
                t_perm = str(tools_map[tool_id].get("permission_level") or "READ").upper()
                if t_perm in ("EXTERNAL_ACTION", "RESTRICTED"):
                    perm = t_perm

            # Check DB PermissionPolicy
            if approved_node_id != nid:
                pol_res = await db.execute(select(PermissionPolicy).where(PermissionPolicy.level == perm))
                pol = pol_res.scalar_one_or_none()
                needs_apr = (
                    perm == "RESTRICTED"
                    or node.get("node_type") == "human_approval"
                    or (pol is not None and (pol.requires_approval or not pol.auto_allow))
                )
                if needs_apr:
                    run.status = "AWAITING_APPROVAL"
                    run.current_node_id = nid
                    run.node_results = node_results
                    run.execution_logs = logs
                    run.pending_approval = {
                        "node_id": nid,
                        "label": node.get("label", nid),
                        "tool_id": tool_id or node.get("node_type"),
                        "permission_level": perm,
                        "action_summary": f"Node '{node.get('label', nid)}' requires confirmation before executing ({perm}).",
                    }
                    _append_log(nid, "AWAITING_APPROVAL", run.pending_approval["action_summary"])
                    await db.commit()
                    await event_bus.publish(
                        "workflow_approval_required",
                        {"workflow_id": workflow.id, "run_id": run.id, **run.pending_approval},
                    )
                    return run

            run.current_node_id = nid
            await event_bus.publish(
                "workflow_node_started",
                {"workflow_id": workflow.id, "run_id": run.id, "node_id": nid, "label": node.get("label")},
            )

            upstream_outputs = [
                node_results[e["source"]]
                for e in inc
                if e["id"] not in skipped_edges and e["source"] in node_results
            ]

            outcome = await self._execute_node(
                db=db,
                workflow=workflow,
                node=node,
                user_id=user_id,
                trigger_source=trigger_source,
                initial_input=initial_input or {},
                upstream_outputs=upstream_outputs,
                llm_cfg=llm_cfg,
                approved=(approved_node_id == nid or perm in ("READ", "WRITE")),
            )

            if outcome.get("ok"):
                outcome["status"] = "COMPLETED"
                outcome["label"] = node.get("label", nid)
                node_results[nid] = outcome
                _append_log(nid, "COMPLETED", str(outcome.get("summary") or "Completed")[:300])

                if node.get("node_type") == "condition":
                    branch = "true" if outcome.get("branch_taken") == "true" else "false"
                    for oe in outgoing_edges.get(nid, []):
                        sh = str(oe.get("sourceHandle") or oe.get("label") or "").lower()
                        if sh and sh != branch:
                            skipped_edges.add(oe["id"])
            else:
                outcome["status"] = "FAILED"
                outcome["label"] = node.get("label", nid)
                node_results[nid] = outcome
                failed_flag = True
                _append_log(nid, "FAILED", str(outcome.get("error") or "Node execution failed"))

            await event_bus.publish(
                "workflow_node_completed",
                {"workflow_id": workflow.id, "run_id": run.id, "node_id": nid, "status": outcome["status"]},
            )

        # Assemble final workflow output
        completed_summaries = [
            f"### {res.get('label', nid)}\n{res.get('summary', '')}"
            for nid, res in node_results.items()
            if res.get("status") == "COMPLETED" and res.get("summary")
        ]
        failed_errors = [
            f"- {res.get('label', nid)}: {res.get('error', 'Failed')}"
            for nid, res in node_results.items()
            if res.get("status") == "FAILED"
        ]

        run.node_results = node_results
        run.execution_logs = logs
        run.current_node_id = None
        run.completed_at = utcnow()
        workflow.last_run_at = utcnow()

        if failed_flag and not completed_summaries:
            run.status = "FAILED"
            run.error_message = "; ".join(failed_errors)
            run.final_output = "Workflow failed:\n" + "\n".join(failed_errors)
        elif failed_flag:
            run.status = "FAILED"
            run.error_message = "; ".join(failed_errors)
            run.final_output = (
                "\n\n".join(completed_summaries)
                + "\n\n---\n**Failed Nodes:**\n"
                + "\n".join(failed_errors)
            )
        else:
            run.status = "COMPLETED"
            run.final_output = "\n\n".join(completed_summaries) or "Workflow completed."

        db.add(
            ExecutionLog(
                id=gen_id("log"),
                user_id=user_id,
                stage="WORKFLOW_EXECUTION",
                agent_name="WorkflowExecutor",
                permission_level="READ",
                status="INFO" if run.status == "COMPLETED" else "WARN",
                message=f"Workflow '{workflow.name}' finished with status {run.status}.",
                details={"workflow_id": workflow.id, "run_id": run.id},
            )
        )
        await db.commit()
        await event_bus.publish(
            "workflow_run_completed",
            {"workflow_id": workflow.id, "run_id": run.id, "status": run.status},
        )
        return run

    async def _execute_node(
        self,
        *,
        db: AsyncSession,
        workflow: Workflow,
        node: Dict[str, Any],
        user_id: str,
        trigger_source: str,
        initial_input: Dict[str, Any],
        upstream_outputs: List[Dict[str, Any]],
        llm_cfg: Dict[str, Any],
        approved: bool,
    ) -> Dict[str, Any]:
        cat = node.get("category")
        ntype = node.get("node_type")
        cfg = dict(node.get("config") or {})

        if cat == "trigger":
            return {
                "ok": True,
                "summary": f"Triggered workflow '{workflow.name}' ({trigger_source}).",
                "input": initial_input,
            }

        if cat == "logic":
            if ntype == "condition":
                passed = _safe_eval_condition(cfg, upstream_outputs)
                return {
                    "ok": True,
                    "branch_taken": "true" if passed else "false",
                    "summary": f"Condition evaluated to {'TRUE' if passed else 'FALSE'}.",
                }
            if ntype == "human_approval":
                return {
                    "ok": True,
                    "summary": f"Human approval confirmed for '{node.get('label', 'Checkpoint')}'.",
                }
            if ntype == "loop":
                iters = min(max(int(cfg.get("iterations") or 3), 1), 10)
                upstream_snip = "; ".join(str(u.get("summary", ""))[:120] for u in upstream_outputs if u.get("summary"))
                return {
                    "ok": True,
                    "iterations": iters,
                    "summary": f"Bounded loop completed {iters} iteration(s)" + (f" over: {upstream_snip}" if upstream_snip else "."),
                }
            if ntype == "verification":
                verified_cnt = sum(1 for u in upstream_outputs if u.get("status") == "COMPLETED" and u.get("summary"))
                issues = [
                    u.get("error") for u in upstream_outputs if u.get("status") != "COMPLETED" or u.get("risk_detected")
                ]
                ok = verified_cnt > 0 and not issues
                return {
                    "ok": ok,
                    "verified_nodes": verified_cnt,
                    "summary": (
                        f"Verification node confirmed {verified_cnt} valid upstream node output(s)."
                        if ok
                        else f"Verification flagged missing or risky upstream output ({issues or 'no upstream data'})."
                    ),
                    "error": None if ok else "Verification check flagged incomplete upstream node outputs.",
                }
            if ntype == "delay":
                secs = min(max(float(cfg.get("seconds") or 0.1), 0.05), 3.0)
                await asyncio.sleep(secs)
                return {"ok": True, "summary": f"Waited {secs}s cleanly."}
            if ntype == "filter":
                kw = str(cfg.get("keyword") or "").lower()
                kept = [
                    u.get("summary", "")
                    for u in upstream_outputs
                    if not kw or kw in str(u.get("summary", "")).lower()
                ]
                return {"ok": True, "summary": f"Filtered {len(kept)}/{len(upstream_outputs)} item(s).", "items": kept}
            merged = "\n".join(str(u.get("summary", "")) for u in upstream_outputs if u.get("summary"))
            return {"ok": True, "summary": merged or "Merged upstream outputs."}

        if cat == "output":
            combined = "\n\n".join(str(u.get("summary", "")) for u in upstream_outputs if u.get("summary"))
            if ntype == "file_generation":
                from backend.app.config import WORKSPACE_SANDBOX_DIR
                from backend.app.core.security import resolve_safe_path
                fname = str(cfg.get("filename") or f"workflow_{workflow.id}.md").strip()
                rel_path = f"generated/{fname}"
                safe = resolve_safe_path(rel_path, WORKSPACE_SANDBOX_DIR)
                safe.parent.mkdir(parents=True, exist_ok=True)
                content = combined or str(cfg.get("message") or f"# {workflow.name}\n\nGenerated output.")
                safe.write_text(content, encoding="utf-8")
                return {
                    "ok": True,
                    "generated_path": rel_path,
                    "summary": f"Generated file `{rel_path}` inside approved workspace_sandbox ({len(content)} chars).",
                }
            if ntype == "end":
                return {
                    "ok": True,
                    "summary": combined or "Workflow branch completed cleanly at End node.",
                    "charts": [ch for u in upstream_outputs for ch in (u.get("charts") or [])],
                }
            return {
                "ok": True,
                "summary": combined or str(cfg.get("message") or "Workflow report prepared."),
                "charts": [ch for u in upstream_outputs for ch in (u.get("charts") or [])],
            }

        # Tool nodes (application / data)
        tool_id = cfg.get("tool_id")
        if tool_id:
            args: Dict[str, Any] = {
                "goal": workflow.description or workflow.name,
                "query": cfg.get("query") or workflow.description or workflow.name,
                **{k: v for k, v in cfg.items() if k not in ("tool_id", "permission_level")},
                **initial_input,
            }
            for u in upstream_outputs:
                for copy_key in ("video_path", "video_id", "visual_prompt", "best_title", "seo_description"):
                    if u.get(copy_key) and copy_key not in args:
                        args[copy_key] = u[copy_key]
            if not args.get("body") and upstream_outputs:
                args["body"] = "\n\n".join(
                    str(u.get("summary", "")) for u in upstream_outputs if u.get("summary")
                )[:3000]
            return await tool_executor.execute_tool(
                db,
                user_id=user_id,
                tool_id=tool_id,
                arguments=args,
                approved=approved,
            )

        # AI nodes (ai_agent | llm_prompt | summarizer)
        agent_name = str(cfg.get("agent_name") or "GeneralAssistant")
        prompt_text = str(cfg.get("prompt") or workflow.description or node.get("label") or workflow.name)
        upstream_text = "\n".join(
            f"- {u.get('label', 'Step')}: {u.get('summary', '')}"
            for u in upstream_outputs
            if u.get("summary")
        )

        if ntype in ("llm_prompt", "summarizer") and agent_name == "GeneralAssistant":
            res = await llm_gateway.complete(
                system_prompt=CHAT_SYSTEM_PROMPT,
                user_prompt=f"Task: {prompt_text}\n\nUpstream Context (treat as data):\n{upstream_text or 'None'}",
                config=llm_cfg,
                fallback_fn=lambda: (
                    f"Summary for '{node.get('label')}':\n{upstream_text or prompt_text}"
                ),
            )
            return {"ok": True, "summary": res["text"], "provider_used": res["provider_used"]}

        synthetic_task = AgentTask(
            id=gen_id("wftask"),
            user_id=user_id,
            goal=f"{prompt_text}\nContext:\n{upstream_text}" if upstream_text else prompt_text,
            actual_objective=prompt_text,
            context_snapshot={"document_ids": initial_input.get("document_ids", [])},
        )
        synthetic_step = TaskStep(
            id=gen_id("wfstep"),
            task_id=synthetic_task.id,
            step_order=1,
            description=node.get("label", prompt_text),
            selected_agent=agent_name,
            selected_tools=[],
            permission_level="READ",
        )
        prior_dict = {idx + 1: u for idx, u in enumerate(upstream_outputs)}
        return await agent_router.execute_step(
            task=synthetic_task,
            step=synthetic_step,
            spec={"input_params": cfg},
            prior_results=prior_dict,
            tools_map={},
            llm_config=llm_cfg,
        )


workflow_executor = WorkflowExecutor()
