from time import monotonic

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from app.agents.financial_agent import financial_agent
from app.agents.report_agent import report_agent
from app.agents.research_agent import research_agent
from app.agents.retrieval_agent import retrieval_agent
from app.agents.supervisor import supervisor
from app.agents.verification_agent import verification_agent
from app.core.exceptions import AppError
from app.schemas.research import ResearchRequest
from app.workflows.context import RunContext
from app.workflows.reducers import merge_evidence
from app.workflows.routing import after_financial, after_research, after_retrieval, after_supervisor, after_verification
from app.workflows.state import ResearchState


def _node(name, operation, ctx):
    def execute(state):
        started = monotonic()
        ctx.event(name, "node_started", state)
        error = None
        try:
            if name != "report":
                ctx.remaining()
            updates = operation(state, ctx)
        except AppError as exc:
            error = exc.code
            updates = {"errors": [error], "limitations": [f"{name}: research step was unavailable ({error})."]}
        except Exception:
            error = "RESEARCH_NODE_FAILED"
            updates = {"errors": [error], "limitations": [f"{name}: research step could not complete."]}
        projected = {**state, **updates}
        if "retrieved_evidence" in updates:
            projected["retrieved_evidence"] = merge_evidence(state.get("retrieved_evidence", []), updates["retrieved_evidence"])
        ctx.event(name, "node_failed" if error else "node_completed", projected,
                  duration=int((monotonic() - started) * 1000), error=error or next(iter(updates.get("errors", [])), None))
        updates.update(execution_events=ctx.events.copy(), model_id=ctx.model_id, model_call_count=ctx.model_calls, tool_call_count=ctx.tool_calls)
        if "final_report" in updates:
            updates["final_report"] = updates["final_report"].model_copy(update={"execution_statistics": ctx.statistics(projected)})
        return updates
    return execute


def build_graph(ctx: RunContext, checkpointer=None, interrupt_before=None):
    builder = StateGraph(ResearchState)
    for name, function in (
        ("supervisor", supervisor), ("research", research_agent), ("retrieval", retrieval_agent),
        ("financial", financial_agent), ("verification", verification_agent), ("report", report_agent),
    ):
        builder.add_node(name, _node(name, function, ctx))
    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges("supervisor", after_supervisor, {"research": "research", "report": "report"})
    builder.add_conditional_edges("research", after_research, {"retrieval": "retrieval", "financial": "financial", "report": "report"})
    builder.add_conditional_edges("retrieval", after_retrieval, {"financial": "financial", "verification": "verification", "report": "report"})
    builder.add_conditional_edges("financial", after_financial, {"retrieval": "retrieval", "verification": "verification", "report": "report"})
    builder.add_conditional_edges("verification", after_verification, {"financial": "financial", "retrieval": "retrieval", "report": "report"})
    builder.add_edge("report", END)
    return builder.compile(checkpointer=checkpointer, interrupt_before=interrupt_before)


def run_research(research_id: str, request: ResearchRequest, ctx: RunContext, checkpointer=None, thread_id=None, clarification=None) -> ResearchState:
    state: ResearchState = {
        "research_id": research_id, "question": request.question, "memory_clarification": clarification, "normalized_question": request.question,
        "user_filters": request.model_dump(mode="json", exclude={"question"}), "status": "running",
        "retry_count": 0, "model_call_count": 0, "tool_call_count": 0, "claims": [], "verified_claims": [],
        "rejected_claims": [], "citations": [], "execution_events": [],
    }
    graph = build_graph(ctx, checkpointer)
    config = {"recursion_limit": 12 + ctx.settings.max_retries * 4}
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}
    try:
        for value in graph.stream(state, config=config, stream_mode="values"):
            state = value
    except GraphRecursionError:
        state["errors"] = state.get("errors", []) + ["RESEARCH_RECURSION_LIMIT"]
        state["limitations"] = state.get("limitations", []) + ["Research stopped at the graph recursion limit."]
    if "final_report" not in state:
        state.update(report_agent(state, ctx))
    return state
