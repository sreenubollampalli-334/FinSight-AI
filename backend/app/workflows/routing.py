def _stopped(state):
    return bool({"RESEARCH_CANCELLED", "RESEARCH_TIMEOUT", "RESEARCH_RECURSION_LIMIT", "RESEARCH_NODE_FAILED"}.intersection(state.get("errors", [])))


def after_supervisor(state):
    if _stopped(state) or state.get("research_intent") in {None, "clarification_required", "unsupported_question"}:
        return "report"
    return "research"


def after_research(state):
    if _stopped(state) or state.get("research_intent") == "clarification_required":
        return "report"
    if state.get("retrieval_queries"):
        return "retrieval"
    if state.get("tool_tasks"):
        return "financial"
    return "report"


def after_retrieval(state):
    if _stopped(state):
        return "report"
    finished = {item.result_id for item in state.get("tool_results", [])}
    return "financial" if any(task.result_id not in finished for task in state.get("tool_tasks", [])) else "verification"


def after_verification(state):
    if _stopped(state):
        return "report"
    if state.get("retry_tool_ids"):
        return "financial"
    executed = set(state.get("executed_query_ids", []))
    return "retrieval" if not state.get("retrieval_exhausted") and any(task.query_id not in executed for task in state.get("retrieval_queries", [])) else "report"


def after_financial(state):
    if _stopped(state):
        return "report"
    executed = set(state.get("executed_query_ids", []))
    return "retrieval" if not state.get("retrieval_exhausted") and any(task.query_id not in executed for task in state.get("retrieval_queries", [])) else "verification"
