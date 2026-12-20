"""Torn-read filter for the gyro's z rate (T:1002 `gz`), used by the Rover Deck's link and by the trial replay.

The firmware reads each gyro axis as two bytes (QMI8658.cpp readWord_reg). Parked on 2026-12-20 `gz` showed lone spikes
of +15.1, +14.9, +15.1 and -16.5 dps among values near -0.6: 16 dps is 256 LSB at the stock +-2048 dps range (16 LSB
per dps), which fits a high byte that changed between the two bytes ⚠️ (not proved on the board). Each spike made
person_track think the rover was turning (it resets the learned room and the radar filter) and added 1-2 degrees to the
Deck's turn count.

The filter works on one sample at a time (it has no look-ahead), and only near rest: when the median of the last four
clean samples is under REST_DPS, a sample 16 +- 1.5 dps off that median is taken as torn and returned minus 16. If the
next sample stays at the same level it was a real step after all: it is let through, and the one that was held back is
put right in the history. While the rover turns (a spin, a curve) nothing is changed, so the spin controllers keep
seeing the raw gyro.
"""
import math
import statistics
from collections import deque

TORN_DPS = 16.0
TORN_TOL = 1.5
REST_DPS = 6.0          # only filter while the recent gyro is this close to still
CONFIRM_DPS = 3.0       # a second sample this close to the first one means the step is real
HIST = 4                # clean samples the median is taken over


class GyroDespike:
    def __init__(self):
        self.hist: deque = deque(maxlen=HIST)
        self.pending = None       # the raw value of a sample held back as torn, until the next one decides
        self.torn = 0             # how many were taken out

    def update(self, g: float) -> float:
        """The sample to use for the raw `g` (the same, or corrected)."""
        out = g
        if len(self.hist) >= HIST - 1 and abs(statistics.median(self.hist)) < REST_DPS:
            d = g - statistics.median(self.hist)
            if abs(abs(d) - TORN_DPS) <= TORN_TOL:
                if self.pending is not None and abs(g - self.pending) <= CONFIRM_DPS:
                    self.hist[-1] = self.pending          # two in a row at the new level: a real step
                    self.pending = None
                    self.torn -= 1
                else:
                    self.pending = g
                    self.torn += 1
                    out = g - math.copysign(TORN_DPS, d)
            else:
                self.pending = None
        else:
            self.pending = None
        self.hist.append(out)
        return out
