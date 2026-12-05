"""One ELM owner, bounded cycles and failed-PID backoff.

Large catalogs must not postpone fresh speed/RPM behind dozens of queries.
Small legacy sets retain their existing normal polling order. Extended sets
interleave fast readings with three background PIDs, or one during timing.
"""
import time

class PollSchedule:
    def __init__(self):
        self.slow_index = 0
        self.retry_at = {}

    def plan(self, supported, performance=False, now=None):
        now = time.monotonic() if now is None else now
        supported = [pid for pid in supported if now >= self.retry_at.get(pid, 0)]
        if not performance and len(supported) <= 8:
            return list(supported)
        fast = [pid for pid in (0x0D, 0x0C) if pid in supported]
        slow = [pid for pid in supported if pid not in fast]
        if slow:
            count = min(len(slow), 1 if performance else 3)
            fast.extend(slow[(self.slow_index + i) % len(slow)] for i in range(count))
            self.slow_index = (self.slow_index + count) % len(slow)
        return fast

    def result(self, pid, accepted, now=None):
        now = time.monotonic() if now is None else now
        if accepted:
            self.retry_at.pop(pid, None)
        else:
            self.retry_at[pid] = now + (5 if pid in (0x0C, 0x0D) else 30)
