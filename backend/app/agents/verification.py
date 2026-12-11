"""VerificationAgent: independently checks calculations, outputs, evidence, and completeness."""
from typing import Any, Dict, List
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent
from backend.app.db.models import AgentTask, TaskStep
from backend.app.orchestrator.states import StepStatus, VerificationStatus


class VerificationAgent(BaseSpecializedAgent):
    name = "VerificationAgent"
    system_role = (
        "You are the ZENITH VerificationAgent. Independently validate calculations, tool results, "
        "and evidence completeness. Never assume success solely from an HTTP 200 status."
    )

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        """Runs as an in-plan verification step reviewing prior step outputs."""
        checked = 0
        issues: List[str] = []
        for order, res in sorted(ctx.prior_results.items()):
            checked += 1
            if not res or not res.get("summary"):
                issues.append(f"Prior step {order} lacked a substantive summary.")
            # Verify DataAgent math consistency if datasets exist
            for ds in res.get("datasets", []) or []:
                for col, m in (ds.get("metrics") or {}).items():
                    cnt = m.get("count", 0)
                    if cnt > 0:
                        expected_sum = m["mean"] * cnt
                        if abs(expected_sum - m["sum"]) > max(0.05 * abs(m["sum"]), 0.5):
                            issues.append(f"Metric consistency mismatch on {ds['filename']}.{col}")

        passed = checked > 0 and len(issues) == 0
        return {
            "ok": True,
            "agent": self.name,
            "verified_prior_steps": checked,
            "issues": issues,
            "summary": (
                f"[VerificationAgent] Independently inspected {checked} prior step(s); evidence and math checks passed."
                if passed
                else f"[VerificationAgent] Inspected {checked} step(s); flagged: {'; '.join(issues) or 'no prior evidence'}."
            ),
            "evidence": [f"Checked {checked} prior step outputs"],
        }

    async def verify_task(
        self,
        _db: AsyncSession,
        task: AgentTask,
        steps: List[TaskStep],
        _llm_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Independent final verification stage executed at the end of the pipeline."""
        checks: List[Dict[str, Any]] = []
        missing_evidence: List[str] = []
        simulation_notices: List[str] = []
        injection_warnings_total = 0

        completed_count = 0
        failed_count = 0
        skipped_count = 0

        for s in steps:
            res = s.result if isinstance(s.result, dict) else {}
            if s.status == StepStatus.COMPLETED.value:
                completed_count += 1
                summary = str(res.get("summary") or "").strip()
                tool_outs = res.get("tool_outputs") or []
                for t in tool_outs:
                    if t.get("simulated"):
                        simulation_notices.append(
                            f"Step {s.step_order} used simulated adapter '{t.get('tool_id')}'."
                        )
                injection_warnings_total += len(res.get("injection_warnings") or [])

                # Validate DataAgent math if datasets present
                math_ok = True
                for ds in res.get("datasets", []) or []:
                    for col, m in (ds.get("metrics") or {}).items():
                        cnt = m.get("count", 0)
                        if cnt > 0 and abs((m["mean"] * cnt) - m["sum"]) > max(0.05 * abs(m["sum"]), 0.5):
                            math_ok = False
                            missing_evidence.append(
                                f"Step {s.step_order}: numeric verification mismatch for '{col}'."
                            )

                if summary and math_ok:
                    s.verification_status = VerificationStatus.VERIFIED.value
                    checks.append(
                        {"step_order": s.step_order, "agent": s.selected_agent, "verified": True}
                    )
                else:
                    s.verification_status = VerificationStatus.PARTIAL.value
                    missing_evidence.append(f"Step {s.step_order} lacked sufficient verified evidence.")
                    checks.append(
                        {"step_order": s.step_order, "agent": s.selected_agent, "verified": False}
                    )

            elif s.status == StepStatus.FAILED.value:
                failed_count += 1
                s.verification_status = VerificationStatus.FAILED.value
                missing_evidence.append(
                    f"Step {s.step_order} ({s.selected_agent}) failed: {s.error_message or 'execution failed'}"
                )
            elif s.status == StepStatus.SKIPPED.value:
                skipped_count += 1
                s.verification_status = VerificationStatus.FAILED.value
                missing_evidence.append(
                    f"Step {s.step_order} ({s.selected_agent}) skipped: {s.error_message or 'not executed'}"
                )
            else:
                s.verification_status = VerificationStatus.UNVERIFIED.value
                missing_evidence.append(f"Step {s.step_order} ended in status {s.status}.")

        passed = (
            completed_count > 0
            and failed_count == 0
            and skipped_count == 0
            and len(missing_evidence) == 0
        )
        status = (
            VerificationStatus.VERIFIED.value
            if passed
            else (VerificationStatus.PARTIAL.value if completed_count > 0 else VerificationStatus.FAILED.value)
        )

        summary = (
            f"VerificationAgent confirmed {completed_count}/{len(steps)} step(s) verified with valid evidence."
            if passed
            else f"VerificationAgent flagged {len(missing_evidence)} incomplete/unverified item(s) across {len(steps)} step(s)."
        )
        if simulation_notices:
            summary += " Note: simulated external tool(s) were used."

        return {
            "passed": passed,
            "status": status,
            "completed_steps": completed_count,
            "failed_steps": failed_count,
            "skipped_steps": skipped_count,
            "checks": checks,
            "missing_evidence": missing_evidence,
            "simulation_notices": simulation_notices,
            "injection_warnings_detected": injection_warnings_total,
            "summary": summary,
        }


verification_agent = VerificationAgent()
