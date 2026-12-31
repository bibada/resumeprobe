"""Bounded reconciliation over a virtual clock. Only observations reach the policy."""
TIMES = (0, 100, 350, 1000)


def resolve(read, deadline):
    """deadline is the earliest speculative retry time, None requires proof."""
    if deadline is not None and deadline not in TIMES:
        raise ValueError("Unsupported retry threshold")
    history = []
    for ms in TIMES:
        reply = read(ms)
        status = reply.get("status") if isinstance(reply, dict) else None
        ref = reply.get("ref") if isinstance(reply, dict) else None
        if status not in ("committed", "absent", "missing", "timeout"):
            status = "unknown"
        history.append((ms, status))
        if status == "committed" and type(ref) is int and ref > 0:
            return "restore", ref, history
        if status == "absent" or (status == "missing" and deadline is not None and ms >= deadline):
            return "retry", None, history
        if status not in ("missing", "timeout"):
            break
    return "hold", None, history


def observe(truth, scenario, ms):
    """A replica can confirm absence only once its watermark covers the write."""
    if ms in scenario["timeouts"]:
        return {"status": "timeout"}
    if ms < scenario["lag_ms"] or (truth["status"] == "absent" and not scenario["proof"]):
        return {"status": "missing"}
    return truth
