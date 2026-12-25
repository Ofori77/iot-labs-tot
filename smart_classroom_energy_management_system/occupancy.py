"""Occupancy count and its confidence (TRUSTED / UNCERTAIN)."""
import config as cfg
from util import utc_now

TRUSTED, UNCERTAIN = "TRUSTED", "UNCERTAIN"


class Occupancy:
    def __init__(self, count=0):
        self.count = count
        self.capacity = cfg.CAPACITY
        self.state = UNCERTAIN              # every restart is uncertain until reconciled
        self.reason = "restart"
        self.updated_at = utc_now()

    @property
    def trusted(self) -> bool:
        return self.state == TRUSTED

    @property
    def over_capacity(self):
        """True when the count is above the capacity."""
        return self.count > self.capacity

    def entry(self):
        self.count += 1
        self.updated_at = utc_now()

    def exit(self):
        if self.count == 0:                 # never go negative
            self.set_uncertain("exit at zero")
        else:
            self.count -= 1
            self.updated_at = utc_now()

    def set_uncertain(self, reason):
        if self.state == TRUSTED:           # keep the FIRST reason
            self.state, self.reason = UNCERTAIN, reason
            self.updated_at = utc_now()

    def reconcile(self, count, reason):
        self.count, self.state = count, TRUSTED
        self.reason = f"reconciled: {reason}"
        self.updated_at = utc_now()
