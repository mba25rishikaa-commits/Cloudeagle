"""Structured logs with personal data and secrets masked before they are written."""
import json
import re
import time

EMAIL = re.compile(r"([A-Za-z0-9])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
BEARER = re.compile(r"(?i)bearer\s+\S+")
PAGE_TOKEN = re.compile(r"(page_token=)[^&\s\"]+")


def mask(value):
    text = str(value)
    text = BEARER.sub("Bearer ***", text)
    text = PAGE_TOKEN.sub(r"\1***", text)
    return EMAIL.sub(r"\1***@\2", text)


class SyncLog:
    def __init__(self, run_id, sink=None, clock=time.time):
        self.run_id, self.sink, self.clock = run_id, sink, clock
        self.start = clock()
        self.lines = []

    def write(self, event, level="info", **fields):
        line = {"t_ms": round((self.clock() - self.start) * 1000), "run": self.run_id,
                "level": level, "event": event}
        line.update({k: v if isinstance(v, (int, float, bool, type(None))) else mask(v)
                     for k, v in fields.items()})
        self.lines.append(line)
        if self.sink:
            self.sink(json.dumps(line))
        return line
