from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from agent_runtime import AgentTask, execute_agent_task

DEFAULT_AGENT_SEQUENCE = ("A04", "A05", "A13", "A12", "A06", "A14", "A15")
MAX_WORKFLOW_RECORDS = 10_000


class MultiAgentState(TypedDict, total=False):
    records: list[dict[str, Any]]
    cleaned_records: list[dict[str, Any]]
    table_name: str
    dialect: str
    chart_type: str
    title: str
    agent_outputs: dict[str, dict[str, Any]]
    execution_trace: list[dict[str, Any]]
    result: dict[str, Any]


def _validate(state: MultiAgentState) -> dict[str, Any]:
    records = state.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("records must contain at least one row")
    if len(records) > MAX_WORKFLOW_RECORDS:
        raise ValueError("maximum 10000 records per multi-agent workflow")
    if any(not isinstance(row, dict) or not row for row in records):
        raise ValueError("each record must be a non-empty JSON object")
    dialect = str(state.get("dialect", "sqlite")).lower()
    if dialect not in {"sqlite", "postgresql", "mysql"}:
        raise ValueError("dialect must be sqlite, postgresql, or mysql")
    return {
        "dialect": dialect,
        "agent_outputs": {},
        "execution_trace": [],
    }


def _run(agent_id: str, *, record_source: str = "current"):
    def node(state: MultiAgentState) -> dict[str, Any]:
        records = state["records"] if record_source == "source" else state.get("cleaned_records", state["records"])
        parameters: dict[str, Any] = {}
        if agent_id == "A06":
            parameters = {"dialect": state.get("dialect", "sqlite"), "table_name": state.get("table_name", "generated_data")}
        elif agent_id == "A14":
            parameters = {"chart_type": state.get("chart_type", "auto")}
        elif agent_id == "A15":
            parameters = {"title": state.get("title", "Dataset Analysis")}
        result = execute_agent_task(AgentTask(agent_id=agent_id, records=records, parameters=parameters))
        outputs = dict(state.get("agent_outputs", {}))
        outputs[agent_id] = result.output
        trace = [*state.get("execution_trace", []), {
            "agent_id": agent_id,
            "status": result.status,
            "duration_ms": result.duration_ms,
        }]
        update: dict[str, Any] = {"agent_outputs": outputs, "execution_trace": trace}
        if agent_id == "A05":
            update["cleaned_records"] = result.output["records"]
        return update
    return node


def _finalize(state: MultiAgentState) -> dict[str, Any]:
    outputs = state["agent_outputs"]
    return {"result": {
        "workflow": "multi_agent_data_delivery_v1",
        "status": "completed",
        "source_rows": len(state["records"]),
        "processed_rows": len(state.get("cleaned_records", [])),
        "agent_sequence": list(DEFAULT_AGENT_SEQUENCE),
        "agent_outputs": outputs,
        "execution_trace": state["execution_trace"],
        "artifacts": {
            "sql": outputs["A06"]["sql"],
            "chart_specification": outputs["A14"],
            "report_markdown": outputs["A15"]["content"],
        },
    }}


def build_multi_agent_graph():
    graph = StateGraph(MultiAgentState)
    graph.add_node("validate", _validate)
    graph.add_node("profile", _run("A04", record_source="source"))
    graph.add_node("clean", _run("A05", record_source="source"))
    graph.add_node("analytics", _run("A13"))
    graph.add_node("quality", _run("A12"))
    graph.add_node("schema", _run("A06"))
    graph.add_node("visualization", _run("A14"))
    graph.add_node("report", _run("A15"))
    graph.add_node("finalize", _finalize)
    graph.add_edge(START, "validate")
    graph.add_edge("validate", "profile")
    graph.add_edge("profile", "clean")
    graph.add_edge("clean", "analytics")
    graph.add_edge("analytics", "quality")
    graph.add_edge("quality", "schema")
    graph.add_edge("schema", "visualization")
    graph.add_edge("visualization", "report")
    graph.add_edge("report", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


multi_agent_graph = build_multi_agent_graph()


def run_multi_agent_workflow(
    records: list[dict[str, Any]],
    *,
    table_name: str = "generated_data",
    dialect: str = "sqlite",
    chart_type: str = "auto",
    title: str = "Dataset Analysis",
) -> dict[str, Any]:
    result = multi_agent_graph.invoke({
        "records": records,
        "table_name": table_name,
        "dialect": dialect,
        "chart_type": chart_type,
        "title": title,
    })
    return result["result"]
