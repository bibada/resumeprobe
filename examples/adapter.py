"""Run after installing the wheel. No API key required."""
from resumeprobe import run_case, write_report


class TicketFlow:
    def invoke(self, state):
        completed = state["completed"]
        if "ticket" not in completed:
            return {"name": "ticket", "arguments": {}}
        return {"name": "notify", "arguments": {"target": completed["ticket"]}}


if __name__ == "__main__":
    rows = [run_case(policy=policy, decider=TicketFlow())
            for policy in ("checkpoint", "new_key", "stable_key", "adaptive")]
    print(write_report(rows, "report/adapter"))
