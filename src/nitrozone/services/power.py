"""Pure AC source debounce and one bounded retry per confirmed transition."""


class PowerSwitch:
    def __init__(self, last):
        self.last = last
        self.candidate = None
        self.count = 0
        self.failures = 0

    def observe(self, source, apply, *, confirmed=False):
        if source is None:
            self.count = 0
            return
        if source == self.last:
            self.candidate = None
            self.count = self.failures = 0
            return
        if source != self.candidate:
            self.candidate = source
            self.count = self.failures = 0
        self.count += 1
        if (not confirmed and self.count < 2) or self.failures >= 2:
            return
        self.count = 0
        if apply(source):
            self.last = source
            self.candidate = None
            self.failures = 0
        else:
            self.failures += 1
            if self.failures == 2:
                print("Automatic power change paused until the power source changes")
