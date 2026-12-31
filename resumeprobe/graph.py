"""Run a fresh tool graph in each worker, using the harness's durable progress."""
from typing import TypedDict


class Progress(TypedDict):
    completed: dict[str, int]


def route(state: Progress) -> str:
    done = state["completed"]
    if "ticket" not in done:
        return "ticket"
    return "finish" if "notify" in done else "notify"


def run_graph(done, execute):
    from langgraph.graph import END, START, StateGraph

    def node(step):
        def write(state: Progress):
            if route(state) != step:
                raise RuntimeError("Graph routed to an unexpected tool")
            execute(step)
            return {"completed": dict(done)}
        return write

    graph = StateGraph(Progress)
    graph.add_conditional_edges(START, route, {"ticket": "ticket", "notify": "notify", "finish": END})
    graph.add_node("ticket", node("ticket"))
    graph.add_node("notify", node("notify"))
    graph.add_edge("ticket", "notify")
    graph.add_edge("notify", END)
    graph.compile().invoke({"completed": dict(done)})
