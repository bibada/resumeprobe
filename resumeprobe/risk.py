"""Online retry control. No environment name or current ledger enters the controller."""
WINDOW = 400
DELAY = 25
LIMIT = 0.01
RECENT = 24
ALARM_COUNT = 10
COOLDOWN = 30


def upper(errors, n):
    """Wilson upper endpoint (z=1.96), a heuristic under drift and repeated looks."""
    if not n:
        return 1.0
    z = 1.96
    p = errors / n
    return (errors + z*z/2 + z*(errors*(1-p) + z*z/4)**0.5) / (n + z*z)


class Controller:
    def __init__(self, use_audit=True, use_alarm=True):
        self.use_audit = use_audit
        self.use_alarm = use_alarm
        self.audits = []
        self.recent = []
        self.cooldown = 0
        self.counts = [0, 0]

    def audit(self, duplicate_at_350, duplicate_at_1000):
        flags = (duplicate_at_350, duplicate_at_1000)
        self.audits.append(flags)
        old = self.audits.pop(0) if len(self.audits) > WINDOW else (0, 0)
        for i in range(2):
            self.counts[i] += int(flags[i]) - int(old[i])

    def select(self):
        bounds = [upper(k, len(self.audits)) for k in self.counts]
        if self.use_alarm and self.cooldown:
            return None, "alarm", bounds
        if not self.use_audit:
            return 350, "default", bounds
        for ms, bound in zip((350, 1000), bounds):
            if bound <= LIMIT:
                return ms, "audit", bounds
        return None, "insufficient" if len(self.audits) < WINDOW else "risk", bounds

    def observe(self, history):
        # All candidate policies share the same observable prefix up to 350 ms.
        self.recent.append(any(t == 350 and s == "missing" for t, s in history))
        self.recent = self.recent[-RECENT:]
        self.cooldown = max(0, self.cooldown - 1)
        if len(self.recent) == RECENT and sum(self.recent) >= ALARM_COUNT:
            self.cooldown = COOLDOWN
