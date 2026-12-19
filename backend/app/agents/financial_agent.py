from app.core.exceptions import AppError
from app.schemas.research import ToolResult
from app.services.verification_service import RESULT_SCHEMAS, financial_proofs


def _kind(name):
    if name == "get_financial_metric":
        return "metric"
    if name == "compare_companies":
        return "comparison"
    if name == "get_financial_trend":
        return "trend"
    return "calculation"


def financial_agent(state, ctx):
    results, facts, calculations, claims, errors, limitations, warnings = [], [], [], [], [], [], []
    retry_ids = set(state.get("retry_tool_ids", []))
    completed_ids = {result.result_id for result in state.get("tool_results", [])} - retry_ids
    retained_claims = [claim for claim in state.get("claims", []) if not retry_ids.intersection(claim.tool_result_ids)]
    retained_verified = [claim for claim in state.get("verified_claims", []) if not retry_ids.intersection(claim.tool_result_ids)]
    retained_citations = {identifier for claim in retained_verified for identifier in claim.citation_ids}
    for task in state.get("tool_tasks", []):
        if task.result_id in completed_ids:
            continue
        kind = _kind(task.tool)
        result = ToolResult(result_id=task.result_id, tool=task.tool, arguments=task.arguments, kind=kind, status="failed")
        try:
            payload = RESULT_SCHEMAS[kind].model_validate(ctx.invoke_tool(task.tool, task.arguments))
            result.data = payload.model_dump(mode="json")
            proof = financial_proofs(result.model_copy(update={"status": "completed"}))
            expected = len(payload.metrics) if kind == "metric" else len(payload.comparisons) if kind == "comparison" else len(payload.points) if kind == "trend" else 1
            valid_count = sum(item.comparison is not None for item in proof) if kind == "comparison" else len(proof)
            result.status = "completed" if valid_count == expected else "partial" if proof else "insufficient_data"
            if result.status != "completed":
                limitations.append(f"{task.tool}: some requested financial values were unavailable or incompatible.")
            if kind == "metric":
                for item in payload.metrics:
                    warnings.extend(item.warnings)
            elif kind == "calculation":
                warnings.extend(payload.warnings)
                limitations.extend(payload.limitations)
            elif kind == "comparison":
                for entry in payload.comparisons:
                    limitations.extend(entry.limitations)
                    for side in (entry.first, entry.second):
                        warnings.extend(side.evidence.warnings)
                        limitations.extend(getattr(side.evidence, "limitations", []))
            else:
                for point in payload.points:
                    warnings.extend(point.warnings)
            for item in proof:
                claims.append(item.claim)
                facts.extend(item.facts)
                calculations.extend(item.calculations)
                for calculation in item.calculations:
                    warnings.extend(calculation.warnings)
                if item.comparison:
                    limitations.extend(item.comparison.limitations)
            ctx.event("financial_agent", "financial_tool_executed", state)
        except AppError as exc:
            result.error_code = exc.code
            errors.append(exc.code)
            limitations.append(f"{task.tool}: financial tool unavailable ({exc.code}).")
        except Exception:
            result.error_code = "FINANCIAL_TOOL_FAILED"
            errors.append(result.error_code)
            limitations.append(f"{task.tool}: financial tool could not produce validated output.")
        results.append(result)
    return {"tool_results": results, "financial_facts": facts, "calculated_metrics": calculations,
            "claims": retained_claims + claims, "verified_claims": retained_verified,
            "citations": [item for item in state.get("citations", []) if item.citation_id in retained_citations],
            "retry_tool_ids": [], "errors": errors, "limitations": limitations, "warnings": warnings}
