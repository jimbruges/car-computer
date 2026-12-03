"""Keep one ELM owner; prioritise speed/RPM during a leased monitor session."""
class PollSchedule:
    def __init__(self):
        self.slow_index = 0

    def plan(self, supported, performance=False):
        if not performance:
            return list(supported)
        fast = [pid for pid in (0x0D, 0x0C) if pid in supported]
        slow = [pid for pid in supported if pid not in fast]
        if slow:
            fast.append(slow[self.slow_index % len(slow)])
            self.slow_index += 1
        return fast
