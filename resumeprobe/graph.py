"""Run a fresh tool graph in each worker, using the harness's durable progress."""
from typing import TypedDict


class Progress(TypedDict):
    completed: dict[str, int]


def route(state: Progress) -> str:
    done = state["completed"]
    if "ticket" not in done:
        return "ticket"
    return "finish" if "notify" in done else "notify"


def build_graph(done, execute):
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
    return graph


def run_graph(done, execute):
    build_graph(done, execute).compile().invoke({"completed": dict(done)})


def run_native(root, task, attempt, cut, done, execute, recover):
    """Return True only when the requested post-checkpoint crash is due."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    from .service import event

    config = {"configurable": {"thread_id": task}}
    stop, _, boundary = cut.partition(".")
    pause = boundary == "after_checkpoint"
    with SqliteSaver.from_conn_string(str(root / "graph.db")) as saver:
        app = build_graph(done, execute).compile(checkpointer=saver)
        initial = {"completed": {}}
        if attempt:
            snapshot = app.get_state(config)
            if "completed" not in snapshot.values:
                raise RuntimeError("Native checkpoint missing on restart")
            done.update(snapshot.values["completed"])
            next_step = route(snapshot.values)
            expected = () if next_step == "finish" else (next_step,)
            if snapshot.next != expected:
                raise RuntimeError("Native checkpoint and pending node disagree")
            event(root, f"native / resume {next_step}")
            if not snapshot.next:
                return False
            recover()
            initial = None
        app.invoke(initial, config, durability="sync", interrupt_after=[stop] if pause else None)
        saved = app.get_state(config)
        if saved.values.get("completed") != done:
            raise RuntimeError("Graph progress was not persisted")
        if pause:
            if stop not in done or (stop == "ticket" and "notify" in done):
                raise RuntimeError("Missed requested checkpoint boundary")
            event(root, f"native / persisted {stop}")
        elif saved.next or route(saved.values) != "finish":
            raise RuntimeError("Graph stopped before completing all tools")
        return pause
