"""Rover Console: sensor fusion. Estimates that no single sensor gives, each made from several, with how sure it is.

No Qt and no numpy here: the feed's worker thread calls it as frames arrive, and the tests feed it made-up readings
with made-up clocks. Everything is worked out on the PC from what the board reports; nothing is sent to the rover.

  Attitude    roll, pitch and heading from three small Kalman filters. Each integrates one gyro axis and estimates
              that axis's bias; the accelerometer corrects roll and pitch, the tilt-compensated compass corrects the
              heading. A reading is trusted less when it cannot be right: the accelerometer while the rover shakes
              or accelerates, the compass when the field's strength or dip moves off what it has been (steel, a
              motor, a cable). A compass reading far outside what the filter expects is refused.
  Motion      still, driving, turning or handled (picked up): a four-state hidden Markov filter over the shake of
              the accelerometer, the turn rate, the rocking rate and the tilt. "Still" feeds the others: the gyro
              then reads its own bias, the speed is zero, the radar may be believed.
  Odometry    forward speed with no wheel encoders: the accelerometer (gravity taken out with the fused pitch)
              carries it between fixes; the fixes are standing still, the ToF's closing speed on what is ahead, and
              (weakly) a wheel command sent from this console. Speed and heading give a dead-reckoned track.
  Presence    the chance that a person is in front: a Bayes filter over the radar's, the thermal array's and the
              ToF's votes (person_track.Tracker, parked by the Motion filter), each vote weighed by how often that
              sensor is right; and one range and bearing from the sensors that have one, weighted by their errors.
  Battery     rest voltage and internal resistance from voltage against current (recursive least squares), charge
              drawn, and a rough state of charge.
  cross_checks  pairs of sensors that should agree, and whether they do.

Every noise figure and threshold below is a first guess ⚠️: none has been tuned on the rover. The board is asked
about ten times a second at best, so these filters see a tenth of the samples the board's own filter does; they are
for seeing what the sensors add up to, not for control.

Axes (robot-spec.md, bench 2026-12-18): accelerometer and magnetometer x backwards, y right, z up; gyro about the
same axes, so gz is counter-clockwise positive. Roll and pitch here are about the IMU's x and y, as the firmware's r
and p are: roll positive with the left side down, pitch positive with the nose up. Heading is clockwise from
magnetic north.
"""
import math
import statistics
import time
from collections import deque
from typing import Optional

import _paths  # noqa: F401
import perception as pc
import person_track as pt
from compass import wrap180

G = 9.80665
MAG_CENTRE_Z = -0.6           # uT: the z of the 3D hard-iron centre (bench 2026-12-18); x and y come from the compass
GAP_S = 2.0                   # no IMU frame for this long: the angles start again from the next readings
DT_MAX = 0.5

# ---- attitude (degrees, degrees a second)
Q_ANGLE = 0.02                # deg^2/s: what integrating the gyro adds (0.3 deg/s noise read ten times a second)
Q_SCALE = 0.05                # ... plus this share of the turn itself (scale error, samples missed between polls)
Q_BIAS = 1e-4                 # (deg/s)^2/s: how fast a gyro bias may wander (0.08 deg/s in a minute)
P_TILT, P_HDG, P_BIAS = 25.0, 400.0, 1.0
R_ACC = 0.25                  # deg^2: the accelerometer's tilt at rest (0.5 deg)
R_MAG = 16.0                  # deg^2: the compass in a clean field (whole uT steps are 3 deg at 20 uT)
MAG_MOVING_K = 16.0           # ... times this while the rover is not standing still: in a spin the motors' current
                              # shifts the reading by about 5 uT along the rover, one way for each spin direction
                              # (two spins, 2026-12-28), which is up to 16 deg of heading. Straight driving: not measured
R_REST = 0.04                 # (deg/s)^2: a still gyro reads its bias this closely
DEV_MG = 30.0                 # total acceleration this far from its resting value doubles the accelerometer's error
VIB_MG = 15.0                 # ... and so does this much shake
DEV_UT, DEV_DIP = 3.0, 4.0    # field strength, uT, and dip, deg, this far off double the compass's error. About
#                               twice their noise on the parked rover (1.3 uT and 1.9 deg, measured 2026-12-28)
DEV_VETO = 2.0                # ... and at twice that the field is taken as disturbed: the compass is not used at all
BASE_TAU_S = 60.0             # the field's and gravity's "usual" values follow the readings over this long, at rest
BASE_MOVING_K = 3.0           # ... and this many times slower while moving (a new room has a new field)
NIS_GATE = 9.0                # a compass reading over 3 sigma from the prediction is refused
RELOCK_S = 8.0                # ... unless every one is for this long: then the estimate is what is wrong
REST_GATE = 25.0              # a "still" gyro reading 5 sigma from the bias is not a still one: left out
BIAS_MAX = 100.0              # deg/s. Wide: the board takes the gyro's zero in the first second after power-on
                              # (QMI8658.cpp autoOffsets), so a rover moved just then reads tens of deg/s at rest
BIAS_RESEAT_S = 1.0           # still this long and the gyro still far from the bias found: the bias is what is wrong
NIS_TAU_S = 3.0
MIN_FIELD_UT = 5.0            # a horizontal field weaker than this gives no heading

# ---- motion states
STATES = ("STILL", "DRIVING", "TURNING", "HANDLED")
#          shake mg      turn deg/s   rock deg/s   tilt deg     (typical value, spread as a factor) ⚠️ first guesses:
MOTION = {"STILL": ((4.0, 2.2), (0.3, 2.5), (0.3, 2.5), (1.5, 2.0)),      # 2.4 mg an axis is the chip's noise floor
          "DRIVING": ((35.0, 2.2), (1.5, 4.0), (2.0, 4.0), (1.5, 2.0)),   # (the shake tells driving from still: how
          "TURNING": ((30.0, 2.5), (25.0, 3.0), (2.0, 4.0), (1.5, 2.0)),  #  much the gyro rattles is not known)
          "HANDLED": ((60.0, 3.0), (8.0, 5.0), (10.0, 5.0), (14.0, 2.0))}  # (held at a tilt, or being turned over)
FEAT_EPS = (1.0, 0.2, 0.2, 1.0)   # added before the logarithm, so a zero is not minus infinity
MOTION_WIN_S = 1.0
DWELL_S = 3.0                 # a state lasts about this long (the filter's stickiness)
STATE_HOLD_S = 0.4            # the likeliest state must stay the likeliest this long to be named
STILL_P, STILL_HOLD_S = 0.9, 0.5
STILL_GYRO_DPS = 2.5          # ... and "still" also needs the newest sample itself to be calm (this near the gyro's
                              #     zero; a parked gyro strays 1.8 deg/s at most, measured 2026-12-28): the filter is a
STILL_VIB_MG = 8.0            # steady: the accelerometer's shake over the window under this (2.5 mg measured parked,
                              # 2026-12-28), each gyro axis's spread under STILL_GYRO_SD (0.25 to 0.35 measured)
STILL_GYRO_SD = 1.0           # ... and the compass not swinging. A gyro that is steady reads its own zero, however
STILL_MAG_UT = 2.5            # far from 0 that is: the spread is judged, never the size. The compass: its average
                              # over the window's second half this far from the first half's is a swing
STEADY_MIN_N, STEADY_MIN_S = 5, 0.6
REST_K = 0.3                  # how fast the motion filter's own gyro zero follows a steady window
STILL_ACC_MG = 40.0           #     second behind, and a turn's first samples must not be learned as gyro bias
CMD_STILL_K = 0.05            # a wheel command sent from here makes "still" this much less likely
SEG_KEEP = 2000

# ---- odometry (metres, metres a second)
Q_V = 0.05                    # (m/s)^2/s: the accelerometer read ten times a second carries speed for under a second
R_PRIOR = 0.25                # with no fix at all, the speed is taken as zero give or take 0.5 m/s (it cannot be much
#                               more: 0.85 m/s is the top speed), so it does not wander off on accelerometer noise
TRACK_SD_MAX = 0.15           # m/s: the track only moves on while the speed is known this well
Q_BA = 1e-4
P_V, P_BA = 0.01, 0.25
R_ZUPT = 1e-4                 # still: the speed is zero to 0.01 m/s
R_AREST = 0.01                # still: the accelerometer reads its own bias to 0.1 m/s^2
R_CMD = 0.09                  # a wheel command says the speed to about 0.3 m/s (open loop, battery, floor)
TOP_SPEED = 0.85              # m/s at full power ⚠️ (robot-spec.md: realistic top speed, not measured per PWM step)
V_MAX = 1.5
TOF_WIN_S = 1.0               # the closing speed is the slope of a column's range over this long
TOF_MIN_PTS = 4
TOF_JUMP_M = 0.3              # a column whose range jumps this far is looking at something else now
TOF_TURN_DPS = 8.0            # turning faster than this the ranges change anyway
TOF_R_MIN = 0.05              # m/s: the closing speed's error is never taken as smaller than this
CMD_FRESH_S = 3.0             # the firmware stops the wheels this long after a command
TRACK_MAX = 3000
TRACK_STEP_M = 0.01

# ---- presence
P_PRIOR = 0.15                # somebody in front, before any sensor has spoken
STAY_S, APPEAR_S = 30.0, 120.0   # a person stays about this long; one turns up about this often
EVID_S = 0.5                  # the votes are counted this often ...
EVID_TEMPER = 0.5             # ... each for this much: readings half a second apart are not independent
#        P(vote | person), P(vote | nobody) ⚠️ guesses until the human-sensing trials give real rates
VOTE = {"radar": (0.80, 0.10), "thermal": (0.75, 0.04), "tof": (0.60, 0.12)}
P_CLAMP = 0.999
RANGE_SD = {"ToF": lambda m: 0.02 + 0.05 * m, "radar": lambda m: 0.6, "size": lambda m: 0.4 * m}
BEARING_SD = {"thermal": 4.0, "ToF": 7.5}     # deg: half a thermal cell; a ToF column

# ---- battery
CELLS = 3
RLS_FORGET = 0.995            # a reading counts half as much after about two minutes
R_OHM_START = 0.15
R_OHM_MAX = 2.0
V_NOISE = 0.01
R_KNOWN_OHM = 0.05            # the resistance is "known" once its own error is under this
P_RLS_MAX = 1e6
# rest voltage of one Li-ion cell -> charge, % (a generic curve ⚠️, not this pack's)
OCV_CURVE = ((3.00, 0.0), (3.45, 5.0), (3.68, 10.0), (3.74, 20.0), (3.77, 30.0), (3.79, 40.0), (3.82, 50.0),
             (3.87, 60.0), (3.92, 70.0), (3.98, 80.0), (4.06, 90.0), (4.20, 100.0))


class IntKF:
    """Two-state Kalman filter for something that is the integral of a biased input: x' = u - b. For an angle, u is
    a gyro rate; for a speed, an acceleration. `update` corrects x with a direct measurement of it; `rest` says x is
    not changing, so the input is reading its own bias."""

    def __init__(self, q_x: float, q_b: float, p_x: float, p_b: float, wrap: bool = False, q_scale: float = 0.0,
                 b_max: float = math.inf):
        self.q_x, self.q_b, self.q_scale, self.wrap, self._p_x, self.b_max = q_x, q_b, q_scale, wrap, p_x, b_max
        self.x: Optional[float] = None
        self.b = 0.0
        self.p = [p_x, 0.0, p_b]                       # P00, P01, P11
        self.innov = self.nis = self.gain = None
        self.rejected = 0
        self._run = 0.0                                # seconds of measurements refused on end
        self._dt = 0.0

    def start(self, x: Optional[float]) -> None:
        """Begin again from x (None: from the next measurement). The bias is kept."""
        self.x = None if x is None else (x % 360.0 if self.wrap else x)
        self.p[0], self.p[1] = self._p_x, 0.0
        self._run = 0.0

    def _bound(self) -> None:
        if self.wrap:
            self.x %= 360.0
        self.b = max(-self.b_max, min(self.b_max, self.b))

    def predict(self, u: float, dt: float) -> None:
        self._dt = dt
        if self.x is None:
            return
        self.x += (u - self.b) * dt
        if self.wrap:
            self.x %= 360.0
        p00, p01, p11 = self.p
        self.p = [p00 - 2.0 * dt * p01 + dt * dt * p11 + self.q_x * dt + (self.q_scale * u * dt) ** 2,
                  p01 - dt * p11, p11 + self.q_b * dt]

    def update(self, z: float, r: float, gate: Optional[float] = None) -> bool:
        """A measurement of x with variance r. Returns False when it was refused (NIS over the gate)."""
        if self.x is None:
            self.start(z)
            self.innov, self.nis, self.gain = 0.0, 0.0, 1.0
            return True
        y = wrap180(z - self.x) if self.wrap else z - self.x
        s = self.p[0] + r
        self.innov, self.nis = y, y * y / s
        if gate is not None and self.nis > gate:
            self._run += self._dt
            self.rejected += 1
            if self._run < RELOCK_S:
                self.gain = 0.0
                return False
            self.p[0], self.p[1] = self._p_x, 0.0      # refused for seconds on end: it is the estimate that is lost
            s = self.p[0] + r
        self._run = 0.0
        k0, k1 = self.p[0] / s, self.p[1] / s
        self.x += k0 * y
        self.b += k1 * y
        self._bound()
        p00, p01, p11 = self.p
        self.p = [(1.0 - k0) * p00, (1.0 - k0) * p01, p11 - k1 * p01]
        self.gain = k0
        return True

    def rest(self, u: float, r: float, gate: Optional[float] = None) -> bool:
        if self.x is None:
            return False
        p00, p01, p11 = self.p
        s = p11 + r
        y = u - self.b
        if gate is not None and y * y / s > gate:
            return False
        k0, k1 = p01 / s, p11 / s
        self.x += k0 * y
        self.b += k1 * y
        self._bound()
        self.p = [p00 - k0 * p01, p01 - k0 * p11, p11 - k1 * p11]
        return True

    @property
    def sd(self) -> Optional[float]:
        return None if self.x is None else math.sqrt(max(0.0, self.p[0]))


def accel_angles(ax: float, ay: float, az: float) -> tuple:
    """(roll, pitch) in degrees from the accelerometer alone: roll positive left side down, pitch positive nose up."""
    return math.degrees(math.atan2(ay, az)), math.degrees(math.atan2(-ax, math.hypot(ay, az)))


def up_vector(roll: float, pitch: float) -> tuple:
    """Which way is up, in the IMU's axes, for a roll and pitch in degrees."""
    r, p = math.radians(roll), math.radians(pitch)
    return -math.sin(p), math.sin(r) * math.cos(p), math.cos(r) * math.cos(p)


def mag_fix(m: tuple, up: tuple) -> Optional[tuple]:
    """(heading, field strength uT, dip deg) from a hard-iron-corrected field and the up vector: the heading of the
    nose, clockwise from magnetic north, with the tilt taken out. None when the horizontal field is too weak."""
    total = math.sqrt(sum(v * v for v in m))
    if total < 1e-6:
        return None
    fwd = (-1.0, 0.0, 0.0)
    dot = sum(f * u for f, u in zip(fwd, up))
    fh = [f - dot * u for f, u in zip(fwd, up)]                       # the nose's direction, levelled
    n = math.sqrt(sum(v * v for v in fh))
    if n < 1e-6:
        return None                                                   # standing on its nose
    fh = [v / n for v in fh]
    rh = (fh[1] * up[2] - fh[2] * up[1], fh[2] * up[0] - fh[0] * up[2], fh[0] * up[1] - fh[1] * up[0])
    mf, mr = sum(a * b for a, b in zip(m, fh)), sum(a * b for a, b in zip(m, rh))
    if math.hypot(mf, mr) < MIN_FIELD_UT:
        return None
    dip = math.degrees(math.asin(max(-1.0, min(1.0, -sum(a * b for a, b in zip(m, up)) / total))))
    return math.degrees(math.atan2(-mr, mf)) % 360.0, total, dip


class Attitude:
    def __init__(self):
        self.roll = IntKF(Q_ANGLE, Q_BIAS, P_TILT, P_BIAS, q_scale=Q_SCALE, b_max=BIAS_MAX)
        self.pitch = IntKF(Q_ANGLE, Q_BIAS, P_TILT, P_BIAS, q_scale=Q_SCALE, b_max=BIAS_MAX)
        self.hdg = IntKF(Q_ANGLE, Q_BIAS, P_HDG, P_BIAS, wrap=True, q_scale=Q_SCALE, b_max=BIAS_MAX)
        self.at: Optional[float] = None
        self.gyro_hdg: Optional[float] = None     # the gyro alone since the first compass reading: shows its drift
        self.g_ref: Optional[float] = None        # total acceleration at rest, mg (980 to 1000 on this board)
        self.field: Optional[list] = None         # the usual field: [strength uT, dip deg]
        self._centre: Optional[tuple] = None      # the hard-iron centre the heading and the usual field were made with
        self.nis = [None, None]                   # smoothed: tilt, heading
        self.out: dict = {}

    def bias(self) -> tuple:
        """The gyro's bias about x, y, z, deg/s."""
        return self.roll.b, self.pitch.b, -self.hdg.b

    def step(self, now: float, a: tuple, g: tuple, m: Optional[tuple], centre: tuple, still: bool = False,
             vib: float = 0.0, still_s: float = 0.0) -> dict:
        """a: accelerometer mg; g: gyro deg/s; m: magnetometer uT as read, or None; centre: the hard-iron centre
        (x, y) the compass is using; still, vib, still_s: from the Motion filter."""
        dt = None if self.at is None else now - self.at
        if dt is not None and (dt > GAP_S or dt < 0):
            for kf in (self.roll, self.pitch, self.hdg):
                kf.start(None)
            self.gyro_hdg, dt = None, None
        self.at = now
        dt = 0.0 if dt is None else min(DT_MAX, dt)
        norm = math.sqrt(sum(v * v for v in a))
        if self.g_ref is None:
            self.g_ref = max(940.0, min(1040.0, norm))
        elif still:
            self.g_ref += (norm - self.g_ref) * min(1.0, dt / BASE_TAU_S)
        self.roll.predict(g[0], dt)
        self.pitch.predict(g[1], dt)
        a_roll = a_pitch = None
        if norm > 200.0:                                           # (in free fall it says nothing about tilt)
            a_roll, a_pitch = accel_angles(*a)
            r = R_ACC * (1.0 + ((norm - self.g_ref) / DEV_MG) ** 2 + (vib / VIB_MG) ** 2)
            self.roll.update(a_roll, r)
            self.pitch.update(a_pitch, r)
        if self.roll.x is None:
            return self.out
        up = up_vector(self.roll.x, self.pitch.x)
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, up[2]))))
        rate = -sum(w * u for w, u in zip(g, up))                  # heading rate: the turn about the vertical
        self.hdg.predict(rate, dt)
        if self.gyro_hdg is not None:
            self.gyro_hdg = (self.gyro_hdg + rate * dt) % 360.0
        if centre != self._centre:                                 # a new calibration (a spin just fitted it):
            if self._centre is not None:                           # the heading and the usual field were made with
                self.field, self.gyro_hdg = None, None             # the old one, so both begin again
                self.hdg.start(None)
            self._centre = centre
        fix = mag_fix((m[0] - centre[0], m[1] - centre[1], m[2] - MAG_CENTRE_Z), up) if m is not None else None
        dev, used, m_hdg, why = None, None, None, ""
        if fix is not None:
            m_hdg, total, dip = fix
            if self.field is None:
                self.field = [total, dip]
            dev = math.hypot((total - self.field[0]) / DEV_UT, (dip - self.field[1]) / DEV_DIP)
            if dev > DEV_VETO and self.hdg.x is not None:
                used, why = False, "field disturbed"
                self.hdg.innov, self.hdg.gain = wrap180(m_hdg - self.hdg.x), 0.0
                self.hdg.nis = self.hdg.innov ** 2 / (self.hdg.p[0] + R_MAG * (1.0 + dev * dev))
                self.hdg.rejected += 1
            else:
                used = self.hdg.update(m_hdg, R_MAG * (1.0 + dev * dev) * (1.0 if still else MAG_MOVING_K), NIS_GATE)
                why = "" if used else "far from the gyro's heading"
            if self.gyro_hdg is None:
                self.gyro_hdg = m_hdg
            k = min(1.0, dt / (BASE_TAU_S * (1.0 if still else BASE_MOVING_K)))   # (a passing disturbance moves the
            self.field[0] += (total - self.field[0]) * k                          #  usual field little; a new room
            self.field[1] += (dip - self.field[1]) * k                            #  becomes the usual one in time)
        if still:
            for kf, u in ((self.roll, g[0]), (self.pitch, g[1]), (self.hdg, rate)):
                if not kf.rest(u, R_REST, REST_GATE) and still_s >= BIAS_RESEAT_S:
                    # (a reading far from the bias is refused: a turn that starts must not be learned as bias. But
                    #  a rover that has stood still for a second reads its zero: then the bias found is the wrong one)
                    kf.b = max(-BIAS_MAX, min(BIAS_MAX, u))
                    kf.p[1], kf.p[2] = 0.0, P_BIAS
        k = min(1.0, dt / NIS_TAU_S) if dt else 1.0
        for i, v in enumerate(((None if a_roll is None else (self.roll.nis + self.pitch.nis) / 2.0),
                               self.hdg.nis if fix is not None else None)):
            if v is not None:
                self.nis[i] = v if self.nis[i] is None else self.nis[i] + (v - self.nis[i]) * k
        bx, by, bz = self.bias()
        self.out = {
            "at": now, "roll": self.roll.x, "pitch": self.pitch.x, "hdg": self.hdg.x, "tilt": tilt,
            "sd_roll": self.roll.sd, "sd_pitch": self.pitch.sd, "sd_hdg": self.hdg.sd,
            "a_roll": a_roll, "a_pitch": a_pitch, "m_hdg": m_hdg, "g_hdg": self.gyro_hdg,
            "bias": (bx, by, bz), "in_roll": self.roll.innov, "in_pitch": self.pitch.innov,
            "in_hdg": self.hdg.innov if fix is not None else None,
            "nis_tilt": self.nis[0], "nis_hdg": self.nis[1],
            "k_tilt": None if self.roll.gain is None else 100.0 * self.roll.gain,
            "k_hdg": None if (fix is None or self.hdg.gain is None) else 100.0 * self.hdg.gain,
            "mag_dev": dev, "mag_used": used, "mag_why": why, "mag_rejected": self.hdg.rejected,
            "field": None if fix is None else fix[1], "dip": None if fix is None else fix[2],
            "field_ref": None if self.field is None else tuple(self.field), "g": norm, "g_ref": self.g_ref,
            "rate": rate, "up": up,
        }
        return self.out


class Motion:
    """Still, driving, turning or handled: a hidden Markov filter over four features of the last second."""

    def __init__(self):
        self.p = [0.25] * 4
        self.win: deque = deque()                 # (t, ax, ay, az, gx, gy, gz, mx, my) as read
        self.rest: Optional[tuple] = None         # the gyro's reading when nothing turns: its zero, found here
        self._steady_from: Optional[float] = None
        self.at: Optional[float] = None
        self.state, self._top, self._top_at = "", "", 0.0
        self.since: Optional[float] = None
        self._still_from: Optional[float] = None
        self.segs: list = []                      # {"t", "wall", "state"}: each stretch of one state
        self.out: dict = {"state": "", "p": list(self.p), "still": False, "still_s": 0.0, "vib": None}

    @staticmethod
    def likelihood(feats: tuple) -> list:
        out = []
        for s in STATES:
            ll = 0.0
            for (mid, spread), v, eps in zip(MOTION[s], feats, FEAT_EPS):
                sd = math.log(spread)
                ll += -0.5 * ((math.log(v + eps) - math.log(mid + eps)) / sd) ** 2 - math.log(sd)
            out.append(ll)
        top = max(out)
        return [math.exp(max(-30.0, v - top)) for v in out]

    def steady(self) -> bool:
        """Nothing shakes, no gyro axis wanders and the compass does not swing over the window. It is judged by
        spread, not size, so a gyro with a wrong zero does not hide a rover that stands still. (A smooth turn about
        the vertical with no shake at all, slower than about 17 deg/s, would pass; a rover on wheels cannot do it.)"""
        w = self.win
        if len(w) < STEADY_MIN_N or w[-1][0] - w[0][0] < STEADY_MIN_S:
            return False
        if math.sqrt(sum(statistics.pvariance([r[i] for r in w]) for i in (1, 2, 3))) >= STILL_VIB_MG:
            return False
        if any(statistics.pstdev([r[i] for r in w]) >= STILL_GYRO_SD for i in (4, 5, 6)):
            return False
        for i in (7, 8):
            vals = [r[i] for r in w if r[i] is not None]
            half = len(vals) // 2
            if half >= 2 and abs(sum(vals[half:]) / (len(vals) - half) - sum(vals[:half]) / half) > STILL_MAG_UT:
                return False
        return True

    def step(self, now: float, a: tuple, g: tuple, tilt: float = 0.0, driven: bool = False,
             g_ref: float = 990.0, mag: Optional[tuple] = None, bias: tuple = (0.0, 0.0, 0.0)) -> dict:
        """a: accelerometer mg; g: gyro deg/s as read; tilt: degrees from level; driven: a wheel command from this
        console is in force; g_ref: the accelerometer's total at rest, mg; mag: magnetometer uT as read; bias: the
        gyro's zero to use until this filter has seen the rover stand still and found its own."""
        dt = 0.0 if self.at is None else now - self.at
        if dt > GAP_S or dt < 0:
            self.win.clear()
            self.p, dt = [0.25] * 4, 0.0
            self._still_from = self._steady_from = None
        self.at = now
        self.win.append((now, a[0], a[1], a[2], g[0], g[1], g[2],
                         None if mag is None else mag[0], None if mag is None else mag[1]))
        while self.win and now - self.win[0][0] > MOTION_WIN_S:
            self.win.popleft()
        n = len(self.win)
        if n < 3:
            return self.out
        vib = math.sqrt(sum(statistics.pvariance([w[i] for w in self.win]) for i in (1, 2, 3)))
        steady = self.steady()
        if steady:
            mean = tuple(sum(w[i] for w in self.win) / n for i in (4, 5, 6))
            self.rest = mean if self.rest is None or max(abs(m - r) for m, r in zip(mean, self.rest)) > STILL_GYRO_DPS \
                else tuple(r + (m - r) * REST_K for m, r in zip(mean, self.rest))
            self._steady_from = now if self._steady_from is None else self._steady_from
        else:
            self._steady_from = None
        zero = self.rest if self.rest is not None else bias
        rock = sum(math.hypot(w[4] - zero[0], w[5] - zero[1]) for w in self.win) / n
        turn = sum(abs(w[6] - zero[2]) for w in self.win) / n
        stay = math.exp(-min(DT_MAX, dt) / DWELL_S)
        prior = [stay * p + (1.0 - stay) * (1.0 - p) / 3.0 for p in self.p]
        lik = self.likelihood((vib, turn, rock, tilt))
        if driven:
            lik[0] *= CMD_STILL_K
        post = [max(1e-4, pr * li) for pr, li in zip(prior, lik)]
        total = sum(post)
        self.p = [v / total for v in post]
        top = STATES[max(range(4), key=lambda i: self.p[i])]
        if top != self._top:
            self._top, self._top_at = top, now
        if top != self.state and (not self.state or now - self._top_at >= STATE_HOLD_S):
            self.state, self.since = top, self._top_at   # (the likeliest state for a moment is not yet the state)
            self.segs.append({"t": self._top_at, "wall": time.time() - (now - self._top_at), "state": top})
            del self.segs[:-SEG_KEEP]
        state = self.state
        if self.p[0] >= STILL_P:
            self._still_from = now if self._still_from is None else self._still_from
        else:
            self._still_from = None
        still_s = 0.0 if self._still_from is None else now - self._still_from
        calm = max(abs(v - z) for v, z in zip(g, zero)) < STILL_GYRO_DPS \
            and abs(math.sqrt(sum(v * v for v in a)) - g_ref) < STILL_ACC_MG
        still = steady and calm and still_s >= STILL_HOLD_S and now - self._steady_from >= STILL_HOLD_S
        self.out = {"at": now, "state": state, "p": list(self.p), "still": still,
                    "still_s": still_s if still else 0.0, "vib": vib, "turn": turn, "rock": rock, "tilt": tilt,
                    "for_s": now - self.since, "rest": self.rest}
        return self.out


def slope(pts) -> Optional[float]:
    """Least-squares slope of (t, v) points, per second."""
    n = len(pts)
    if n < 2:
        return None
    mt, mv = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    den = sum((p[0] - mt) ** 2 for p in pts)
    return None if den < 1e-9 else sum((p[0] - mt) * (p[1] - mv) for p in pts) / den


class Odometry:
    """Forward speed and a dead-reckoned track without wheel encoders."""

    def __init__(self):
        self.kf = IntKF(Q_V, Q_BA, P_V, P_BA)
        self.kf.start(0.0)
        self.cols = [deque() for _ in range(8)]   # per ToF column: (t, metres ahead of the nearest solid thing)
        self.cmd: Optional[tuple] = None          # (when, left %, right %): the last wheel command sent from here
        self.tof_v: Optional[float] = None
        self.tof_at = 0.0
        self.cmd_v: Optional[float] = None
        self.src, self._src_at = "none yet", 0.0
        self.zero()
        self.out: dict = {}

    def zero(self) -> None:
        """The track starts again from here."""
        self.n = self.e = self.dist = self.drift = self.blind_s = self._drift2 = 0.0
        self.track: deque = deque([(0.0, 0.0)], maxlen=TRACK_MAX)

    def wheels(self, now: float, left: float, right: float) -> None:
        self.cmd = (now, left, right)

    def tof(self, now: float, zones, still: bool, turn: float) -> Optional[float]:
        """A new ToF frame. Each column's nearest solid thing is followed; the closing speed is the middle one of the
        columns' slopes, so a person walking through a few columns does not count as the rover moving. Not used
        while the IMU says the rover is still (then whatever moves is the world) or while it turns."""
        near = pc.tof_nearest(zones, ("wall",)) if zones else None
        if near is None or turn > TOF_TURN_DPS:
            for q in self.cols:
                q.clear()
            self.tof_v = None
            return None
        rates = []
        for q, z in zip(self.cols, near):
            if z is None or (q and abs(z.x - q[-1][1]) > TOF_JUMP_M):
                q.clear()
            if z is not None:
                q.append((now, z.x))
            while q and now - q[0][0] > TOF_WIN_S:
                q.popleft()
            if len(q) >= TOF_MIN_PTS:
                s = slope(q)
                if s is not None:
                    rates.append(-s)
        if len(rates) < 2:
            self.tof_v = None
            return None
        v = statistics.median(rates)
        spread = statistics.median(abs(r - v) for r in rates)
        self.tof_v, self.tof_at = v, now
        if not still:
            if self.kf.update(v, max(TOF_R_MIN, 1.5 * spread) ** 2, 16.0):
                self.src, self._src_at = "ToF closing speed", now
        return v

    def imu(self, now: float, dt: float, ax: float, pitch: float, hdg: Optional[float], still: bool) -> dict:
        """One IMU sample: ax in mg, the fused pitch and heading in degrees."""
        a_fwd = -(ax + 1000.0 * math.sin(math.radians(pitch))) * G / 1000.0     # x points backwards
        self.kf.predict(a_fwd, dt)
        self.cmd_v = None
        if still:
            self.kf.update(0.0, R_ZUPT)
            self.kf.rest(a_fwd, R_AREST)
            self.src, self._src_at = "standing still", now
        elif self.cmd is not None and now - self.cmd[0] < CMD_FRESH_S and (self.cmd[1] or self.cmd[2]):
            self.cmd_v = (self.cmd[1] + self.cmd[2]) / 200.0 * TOP_SPEED
            self.kf.update(self.cmd_v, R_CMD)
            if now - self._src_at > 1.0:
                self.src, self._src_at = "wheel command", now
        elif now - self._src_at > 1.5:
            self.kf.update(0.0, R_PRIOR)
            self.src = "accelerometer alone"
        self.kf.x = max(-V_MAX, min(V_MAX, self.kf.x))
        v, sd = self.kf.x, self.kf.sd
        if not still and sd > TRACK_SD_MAX:
            self.blind_s += dt                     # moving, and nothing says how fast: the track waits
        elif not still and hdg is not None:
            h = math.radians(hdg)
            self.n += v * math.cos(h) * dt
            self.e += v * math.sin(h) * dt
            self.dist += abs(v) * dt
            self._drift2 += sd * sd * dt * TOF_WIN_S      # (the speed's error holds for about one ToF window)
            self.drift = math.sqrt(self._drift2)
            if math.hypot(self.n - self.track[-1][0], self.e - self.track[-1][1]) >= TRACK_STEP_M:
                self.track.append((self.n, self.e))
        self.out = {"at": now, "v": v, "sd": sd, "a_fwd": a_fwd, "a_bias": self.kf.b, "src": self.src,
                    "tof_v": self.tof_v if now - self.tof_at < 1.0 else None, "cmd_v": self.cmd_v,
                    "n": self.n, "e": self.e, "dist": self.dist, "drift": self.drift, "blind_s": self.blind_s,
                    "hdg": hdg}
        return self.out


def decibans(lr: float) -> float:
    return 10.0 * math.log10(lr)


def fuse_values(cands: list) -> Optional[tuple]:
    """Inverse-variance mean of (value, sd, name) candidates: (value, sd, names used, names left out). A candidate
    more than three of its own and the best one's sd from the best one is left out."""
    if not cands:
        return None
    best = min(cands, key=lambda c: c[1])
    used = [c for c in cands if abs(c[0] - best[0]) <= 3.0 * math.hypot(c[1], best[1])]
    w = [1.0 / (c[1] * c[1]) for c in used]
    return (sum(c[0] * k for c, k in zip(used, w)) / sum(w), math.sqrt(1.0 / sum(w)), [c[2] for c in used],
            [c[2] for c in cands if c not in used])


class Presence:
    """The chance that a person is in front, and where."""

    def __init__(self):
        self.tracker = pt.Tracker()
        self.p = P_PRIOR
        self.at: Optional[float] = None
        self._evid_at: Optional[float] = None
        self.ev = {k: 0.0 for k in VOTE}           # the last count's evidence per sensor, decibans
        self.out: dict = {}

    @staticmethod
    def evidence(c: dict, have: dict) -> dict:
        """Each sensor's likelihood ratio as decibans, from the tracker's report c; have: which sensors gave a
        reading. Zero where the sensor cannot say: no reading, the radar while the rover moves or has just stopped,
        a thermal miss in a room as warm as skin."""
        notes = c.get("notes") or []
        ev = {}
        for key, said, can in (
                ("radar", c.get("radar"), have.get("rad") and c.get("parked")
                 and "RADAR SETTLING" not in notes and "RADAR PAUSED: DRIVING" not in notes),
                ("thermal", c.get("thermal"), have.get("amg")
                 and (c.get("thermal") or "ROOM TOO WARM FOR THERMAL" not in notes)),
                ("tof", c.get("tof"), have.get("tof"))):
            hit, false = VOTE[key]
            if not can:
                ev[key] = 0.0
            elif said:
                ev[key] = decibans(hit / false)
            else:
                ev[key] = decibans((1.0 - hit) / (1.0 - false))
        return ev

    def step(self, now: float, d=None, t=None, rad=None, stamps=None, parked: bool = True,
             gz: Optional[float] = None) -> dict:
        c = self.tracker.update(now, d=d, t=t, rad=rad, stamps=stamps, parked=parked, gz=gz)
        if self.at is not None and (now - self.at > pt.GAP_S or now < self.at):
            self.p, self._evid_at = P_PRIOR, None
        self.at = now
        if self._evid_at is None or now - self._evid_at >= EVID_S:
            dt = EVID_S if self._evid_at is None else min(5.0, now - self._evid_at)
            self._evid_at = now
            stay, appear = math.exp(-dt / STAY_S), 1.0 - math.exp(-dt / APPEAR_S)
            p = self.p * stay + (1.0 - self.p) * appear
            self.ev = self.evidence(c, {"rad": rad is not None, "amg": t is not None, "tof": d is not None})
            odds = p / (1.0 - p) * 10.0 ** (EVID_TEMPER * sum(self.ev.values()) / 10.0)
            self.p = max(1.0 - P_CLAMP, min(P_CLAMP, odds / (1.0 + odds)))
        ranges, bearings = [], []
        obj, blob = c.get("obj"), c.get("blob")
        if c.get("tof") and obj:
            ranges.append((obj["m"], RANGE_SD["ToF"](obj["m"]), "ToF"))
            bearings.append((pc.bearing_of(obj["col"], pc.TOF_FOV), BEARING_SD["ToF"], "ToF"))
        if c.get("radar") and c.get("radar_m"):
            ranges.append((c["radar_m"], RANGE_SD["radar"](c["radar_m"]), "radar"))
        if c.get("thermal") and blob:
            size = pt.size_range(blob["width"])
            if size:
                ranges.append((size, RANGE_SD["size"](size), "size"))
            bearings.append((pc.bearing_of(blob["col"], pc.AMG_FOV), BEARING_SD["thermal"], "thermal"))
        self.out = {"at": now, "p": self.p, "ev": dict(self.ev), "ev_sum": sum(self.ev.values()),
                    "range": fuse_values(ranges), "bearing": fuse_values(bearings),
                    "ranges": {name: v for v, _, name in ranges}, "level": c.get("level"), "what": c.get("what"),
                    "note": c.get("note"), "votes": {k: bool(c.get(k)) for k in VOTE}, "parked": c.get("parked")}
        return self.out


def soc_of(ocv_pack: float, cells: int = CELLS) -> float:
    """Charge, %, for a pack's rest voltage, by the generic curve."""
    v = ocv_pack / cells
    if v <= OCV_CURVE[0][0]:
        return 0.0
    for (v0, s0), (v1, s1) in zip(OCV_CURVE, OCV_CURVE[1:]):
        if v <= v1:
            return s0 + (s1 - s0) * (v - v0) / (v1 - v0)
    return 100.0


class Battery:
    """Rest voltage and internal resistance from volts against amps: v = ocv - r * i, by recursive least squares
    that forgets. The resistance only shows when the current changes (a motor starting does it)."""

    def __init__(self):
        self.ocv: Optional[float] = None
        self.r = R_OHM_START
        self.p = [1e4, 0.0, 900.0]                 # the estimate's covariance in units of the voltage noise: the
        #                                            rest voltage unknown to 1 V, the resistance to 0.3 ohm
        self.mah = 0.0
        self.at: Optional[float] = None
        self.n = 0
        self.out: dict = {}

    def step(self, now: float, v: float, ma: float) -> dict:
        i = ma / 1000.0
        if self.at is not None and 0 < now - self.at < 10.0:
            self.mah += ma * (now - self.at) / 3600.0
        self.at = now
        if self.ocv is None:
            self.ocv = v + self.r * i
        h = (1.0, -i)
        p00, p01, p11 = self.p
        ph = (p00 * h[0] + p01 * h[1], p01 * h[0] + p11 * h[1])
        s = RLS_FORGET + h[0] * ph[0] + h[1] * ph[1]
        k = (ph[0] / s, ph[1] / s)
        err = v - (self.ocv - self.r * i)
        self.ocv += k[0] * err
        self.r = max(0.0, min(R_OHM_MAX, self.r + k[1] * err))
        self.p = [(p00 - k[0] * ph[0]) / RLS_FORGET, (p01 - k[0] * ph[1]) / RLS_FORGET,
                  (p11 - k[1] * ph[1]) / RLS_FORGET]
        if self.p[0] + self.p[2] > P_RLS_MAX:      # a steady current teaches nothing about the resistance: forgetting
            k = P_RLS_MAX / (self.p[0] + self.p[2])   # must not blow the covariance up meanwhile
            self.p = [v * k for v in self.p]
        self.n += 1
        r_sd = math.sqrt(max(0.0, self.p[2])) * V_NOISE
        self.out = {"at": now, "ocv": self.ocv, "r": self.r, "r_sd": r_sd, "r_known": r_sd < R_KNOWN_OHM and self.n >= 10,
                    "sag": self.r * i, "soc": soc_of(self.ocv), "mah": self.mah, "v": v, "ma": ma, "err": err}
        return self.out


class Fusion:
    """Every estimator, fed by the feed as frames arrive; what they find goes into the history (for the graphs and
    the CSV) and stays in `att`, `mot`, `odo`, `per` and `bat` for the pages."""

    def __init__(self, hist):
        self.hist = hist
        self.reset()

    def reset(self) -> None:
        self.attitude, self.motion, self.odometry = Attitude(), Motion(), Odometry()
        self.presence, self.battery = Presence(), Battery()
        self.att, self.mot, self.odo, self.per, self.bat = {}, self.motion.out, {}, {}, {}
        self._imu_at: Optional[float] = None
        self._gz: Optional[tuple] = None          # (when, gz with the bias off)
        self.board_why = ""                       # the emote engine's reason ("picked up", "cruising", ...)

    # ---- frames
    def on_imu(self, now: float, m: dict, centre: tuple) -> None:
        num = lambda *ks: all(isinstance(m.get(k), (int, float)) and not isinstance(m.get(k), bool) for k in ks)  # noqa: E731
        if not num("ax", "ay", "az", "gx", "gy", "gz"):
            return
        a = (float(m["ax"]), float(m["ay"]), float(m["az"]))
        g = (float(m["gx"]), float(m["gy"]), float(m["gz"]))
        mag = (float(m["mx"]), float(m["my"]), float(m["mz"])) if num("mx", "my", "mz") else None
        dt = 0.0 if self._imu_at is None or not 0 <= now - self._imu_at <= GAP_S else min(DT_MAX, now - self._imu_at)
        self._imu_at = now
        cmd = self.odometry.cmd
        driven = cmd is not None and now - cmd[0] < CMD_FRESH_S and bool(cmd[1] or cmd[2])
        mot = self.motion.step(now, a, g, self.att.get("tilt", 0.0), driven, self.att.get("g_ref", 990.0), mag,
                               self.attitude.bias())
        att = self.attitude.step(now, a, g, mag, centre, mot["still"], mot.get("vib") or 0.0, mot.get("still_s", 0.0))
        self.mot, self.att = mot, att
        g0 = tuple(v - b for v, b in zip(g, self.attitude.bias()))
        self._gz = (now, g0[2])
        h = self.hist
        if att:
            for ch, key in (("f_roll", "roll"), ("f_pitch", "pitch"), ("f_hdg", "hdg"), ("a_roll", "a_roll"),
                            ("a_pitch", "a_pitch"), ("m_hdg", "m_hdg"), ("g_hdg", "g_hdg"), ("sd_roll", "sd_roll"),
                            ("sd_pitch", "sd_pitch"), ("sd_hdg", "sd_hdg"), ("in_roll", "in_roll"),
                            ("in_pitch", "in_pitch"), ("in_hdg", "in_hdg"), ("nis_tilt", "nis_tilt"),
                            ("nis_hdg", "nis_hdg"), ("k_tilt", "k_tilt"), ("k_hdg", "k_hdg"), ("mag_dev", "mag_dev"),
                            ("f_tilt", "tilt"), ("dip", "dip")):
                h.add(now, ch, att.get(key))
            for ch, v in zip(("bias_x", "bias_y", "bias_z"), att["bias"]):
                h.add(now, ch, v)
            self.odo = odo = self.odometry.imu(now, dt, a[0], att["pitch"], att["hdg"], mot["still"])
            h.add(now, "f_v", odo["v"])
            h.add(now, "f_v_sd", odo["sd"])
            h.add(now, "cmd_v", odo["cmd_v"])
            h.add(now, "odo_dist", odo["dist"])
        if mot.get("vib") is not None:
            for ch, v in zip(("p_still", "p_drive", "p_turn", "p_hand"), mot["p"]):
                h.add(now, ch, 100.0 * v)
            h.add(now, "vib", mot["vib"])

    def on_tof(self, now: float, zones) -> None:
        turn = abs(self._gz[1]) if self._gz and now - self._gz[0] < 1.0 else 0.0
        self.hist.add(now, "tof_v", self.odometry.tof(now, zones, bool(self.mot.get("still")), turn))

    def on_senses(self, now: float, d, t, rad, stamps: dict) -> None:
        """The newest oriented ToF and thermal frames and radar reading (None where there is none fresh)."""
        gz = self._gz[1] if self._gz and now - self._gz[0] < 1.0 else None
        stamps = dict(stamps, gz=self._gz[0] if self._gz else None)
        self.per = per = self.presence.step(now, d, t, rad, stamps, bool(self.mot.get("still", True)), gz)
        h = self.hist
        h.add(now, "p_person", 100.0 * per["p"])
        for ch, key in (("ev_rad", "radar"), ("ev_amg", "thermal"), ("ev_tof", "tof")):
            h.add(now, ch, per["ev"][key])
        if per["range"]:
            h.add(now, "per_range", per["range"][0])
        for ch, key in (("per_tof", "ToF"), ("per_rad", "radar"), ("per_size", "size")):
            h.add(now, ch, per["ranges"].get(key))

    def on_power(self, now: float, v, ma) -> None:
        if v is None or ma is None or v < 6.0:     # (under 6 V the board is on USB power: no pack to measure)
            return
        self.bat = bat = self.battery.step(now, v, ma)
        h = self.hist
        h.add(now, "ocv", bat["ocv"])
        h.add(now, "soc", bat["soc"])
        h.add(now, "mah", bat["mah"])
        if bat["r_known"]:
            h.add(now, "r_int", 1000.0 * bat["r"])

    def on_wheels(self, now: float, left: float, right: float) -> None:
        self.odometry.wheels(now, left, right)

    def summary(self) -> dict:
        """What the estimators say now, for a snapshot file."""
        def clean(d: dict) -> dict:
            return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()
                    if isinstance(v, (int, float, str, bool, type(None)))}
        per = dict(self.per)
        for k in ("range", "bearing"):
            if per.get(k):
                per[k + "_sd"], per[k] = round(per[k][1], 3), round(per[k][0], 3)
        return {"attitude": clean(self.att), "motion": clean(self.mot), "odometry": clean(self.odo),
                "presence": clean(per), "battery": clean(self.bat)}


# ---------------------------------------------------------------- do the sensors agree?
BENCH_FIELD = (54.7, 67.2)    # uT and dip, deg, on the bench 2026-12-18 (robot-spec.md): the room's own may differ
G_RANGE_MG = (950.0, 1030.0)  # total acceleration at rest: 980 after a flat boot, 1000 nominal
BIAS_WARN_DPS = 1.5
FIELD_OFF_UT = 12.0           # the field usually this far from the bench value: the hard-iron centre is wrong
FLAT_OFF_UT = 5.0             # ... judged by its level part (21.2 uT on the bench; 20.2 after the spin of 2026-12-28)
BIAS_BOOT_DPS = 5.0           # a gyro this far off at rest did not get a clean zero at power-on (it is taken then)
TILT_DIFF_DEG = 3.0
YAW_DRIFT_DPM = 30.0          # the board's yaw against the fused heading, deg a minute
NIS_WARN = 4.0
TEMP_SPREAD_C = 15.0          # the IMU chip against the thermal array's thermistor (31 and 24 C on the bench)
R_RANGE_OHM = (0.03, 0.8)
RANGE_DIFF = (0.4, 0.3)       # ToF against radar: metres, or this share of the range, whichever is more
FRESH_S = 3.0
WEAK_DBM = -75.0


def fan(zones, t) -> list:
    """The ToF and the thermal array laid over each other, bearing by bearing: for each of the 8 columns (both
    arrays cover the same 60 degrees), (metres to the nearest solid thing or None, the warmest pixel in deg C or
    None). zones: perception.tof_zones; t: the oriented thermal frame."""
    ranges = pc.tof_ranges(zones) if zones else None
    return [(ranges[c] if ranges else None, max(t[c::8]) if t else None) for c in range(8)]


def _trend(hist, ch: str, now: float, span: float, wrap: bool = False) -> Optional[float]:
    """How far a channel moved over the last span seconds (unwrapped for a compass channel)."""
    pts = hist.points(ch, now, span)
    if len(pts) < 5 or pts[-1][0] - pts[0][0] < span * 0.5:
        return None
    if not wrap:
        return pts[-1][1] - pts[0][1]
    return sum(wrap180(b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def cross_checks(fu: Fusion, hist, now: float, unit: str = "F") -> list:
    """[(label, state, detail)]: pairs of sensors that should tell the same story."""
    out = []
    att, mot, odo, per, bat = fu.att, fu.mot, fu.odo, fu.per, fu.bat
    live = bool(att) and now - att.get("at", -1e9) < FRESH_S
    if not live:
        return [("IMU", "na", "no IMU readings: nothing to fuse")]
    still = mot.get("still")
    # gravity: the accelerometer's total against 1 g
    g = att["g_ref"]
    out.append(("ACCEL = 1 g", "ok" if G_RANGE_MG[0] <= g <= G_RANGE_MG[1] else "warn",
                f"{g:.0f} mg at rest" + ("" if still else f", {att['g']:.0f} now (moving)")))
    # gyro at rest against zero
    worst = max(abs(b) for b in att["bias"])
    out.append(("GYRO AT REST", "ok" if worst < BIAS_WARN_DPS else "warn",
                ("x {:+.1f} y {:+.1f} z {:+.1f} °/s: restart the rover standing still"
                 if worst >= BIAS_BOOT_DPS else "bias x {:+.2f} y {:+.2f} z {:+.2f} °/s").format(*att["bias"])
                + ("" if mot.get("still_s", 0) > 2 or worst > 0.05 else ", still being found")))
    # the accelerometer's tilt against the gyro's (filter consistency)
    nis = att.get("nis_tilt")
    out.append(("ACCEL ↔ GYRO", "na" if nis is None else "ok" if nis < NIS_WARN else "warn",
                "--" if nis is None else f"tilt agrees to {math.sqrt(nis):.1f} σ" + (" (1 expected)" if nis < NIS_WARN else
                                                                                   ": more than the noise explains")))
    # the compass against the gyro
    nis, dev = att.get("nis_hdg"), att.get("mag_dev")
    if nis is None:
        out.append(("COMPASS ↔ GYRO", "na", "no compass reading"))
    elif att.get("mag_used") is False:
        out.append(("COMPASS ↔ GYRO", "warn", f"compass not used ({att['mag_why']}): it reads {att['in_hdg']:+.0f}° off"))
    else:
        out.append(("COMPASS ↔ GYRO", "ok" if nis < NIS_WARN else "warn",
                    f"agree to {math.sqrt(nis):.1f} σ, {att['mag_rejected']} readings refused so far"))
    if dev is not None:
        f0, d0 = att["field_ref"]
        flat, bench = f0 * math.cos(math.radians(d0)), BENCH_FIELD[0] * math.cos(math.radians(BENCH_FIELD[1]))
        far = abs(flat - bench) > FLAT_OFF_UT                      # the level part is what a spin fits, and what the
        note = (": disturbed" if dev >= DEV_VETO else              # heading is made from
                f": level part {flat:.0f} µT, bench {bench:.0f}: spin the rover once" if far else
                ": z centre not fitted (heading is right while level)" if abs(f0 - BENCH_FIELD[0]) > FIELD_OFF_UT else "")
        out.append(("MAGNETIC FIELD", "ok" if dev < DEV_VETO and not far else "warn",
                    f"{att['field']:.0f} µT dip {att['dip']:.0f}° (bench {BENCH_FIELD[0]:.0f}, {BENCH_FIELD[1]:.0f}°)" + note))
    # the board's own attitude against the fused one
    r, p = hist.last("r", now, FRESH_S), hist.last("p", now, FRESH_S)
    if r is not None and p is not None:
        diff = max(abs(r - att["roll"]), abs(p - att["pitch"]))
        out.append(("BOARD TILT ↔ FUSED", "ok" if diff < TILT_DIFF_DEG else "warn",
                    f"roll {r - att['roll']:+.1f}° pitch {p - att['pitch']:+.1f}° apart"))
    dy, dh = _trend(hist, "y", now, 30.0, True), _trend(hist, "f_hdg", now, 30.0, True)
    if dy is not None and dh is not None:
        drift = (dy + dh) * 2.0                                  # the board's yaw runs the other way round
        out.append(("BOARD YAW ↔ FUSED", "ok" if abs(drift) < YAW_DRIFT_DPM else "warn",
                    f"drifting apart {drift:+.0f}°/min" + ("" if abs(drift) < YAW_DRIFT_DPM else " (the board's yaw is known to wander)")))
    # the board's picked-up emote against the motion filter
    why = fu.board_why
    if why:
        lifted, handled = why == "picked up", mot.get("state") == "HANDLED"
        out.append(("MOTION ↔ BOARD", "ok" if lifted == handled else "warn",
                    f"here {mot.get('state', '?').lower()}, board says \"{why}\""))
    # ToF against radar on the person
    rg = per.get("ranges") or {}
    if "ToF" in rg and "radar" in rg:
        gap = abs(rg["ToF"] - rg["radar"])
        ok = gap <= max(RANGE_DIFF[0], RANGE_DIFF[1] * rg["radar"])
        out.append(("ToF ↔ RADAR", "ok" if ok else "warn", f"ToF {rg['ToF']:.2f} m, radar {rg['radar']:.2f} m"))
    else:
        out.append(("ToF ↔ RADAR", "na", "no target both can see"))
    # ToF closing speed against the IMU's "still"
    tv = odo.get("tof_v")
    if tv is not None and still:
        out.append(("ToF ↔ IMU MOTION", "ok" if abs(tv) < 0.1 else "warn",
                    f"rover still, ahead closing {tv:+.2f} m/s" + ("" if abs(tv) < 0.1 else ": something moves")))
    elif tv is not None:
        gap = abs(tv - odo["v"])
        out.append(("ToF ↔ IMU MOTION", "ok" if gap < 0.15 else "warn", f"ToF {tv:+.2f} m/s, fused {odo['v']:+.2f} m/s"))
    # two thermometers on the deck (the ESP32's own reads its die, which runs hot: left out)
    ta, tb = hist.last("imu_temp", now, 10.0), hist.last("amg_th", now, 10.0)
    if ta is not None and tb is not None:
        k = 1.8 if unit == "F" else 1.0
        show = lambda c: c * 1.8 + 32.0 if unit == "F" else c    # noqa: E731
        out.append(("THERMOMETERS", "ok" if abs(ta - tb) < TEMP_SPREAD_C else "warn",
                    f"imu {show(ta):.0f}, thermal {show(tb):.0f} °{unit}: {abs(ta - tb) * k:.0f}° apart"))
    # volts against amps
    if bat:
        if bat["r_known"]:
            ok = R_RANGE_OHM[0] <= bat["r"] <= R_RANGE_OHM[1]
            out.append(("VOLTS ↔ AMPS", "ok" if ok else "warn",
                        f"{1000 * bat['r']:.0f} mΩ ±{1000 * bat['r_sd']:.0f}, sag {bat['sag']:.2f} V at {bat['ma']:.0f} mA"))
        else:
            out.append(("VOLTS ↔ AMPS", "na", "resistance not known yet: it needs the current to change"))
    # the two ends of the Wi-Fi link
    a, b = hist.last("rssi_rover", now, 8.0), hist.last("rssi_pc", now, 12.0)
    if a is not None and b is not None:
        weak = "rover's" if a < b else "pc's"
        out.append(("WI-FI BOTH ENDS", "ok" if min(a, b) > WEAK_DBM else "warn",
                    f"rover {a:.0f}, pc {b:.0f} dBm: {weak} end weaker by {abs(a - b):.0f}"))
    return out


def verdict(rows: list) -> tuple:
    """(state, text) summing the cross-checks up, for the overview."""
    judged = [r for r in rows if r[1] in ("ok", "warn", "fail")]
    bad = [r[0] for r in judged if r[1] != "ok"]
    if not judged:
        return "na", rows[0][2] if rows else "nothing to compare"
    if not bad:
        return "ok", f"all {len(judged)} cross-checks agree"
    return "warn", f"{len(judged) - len(bad)} of {len(judged)} agree; not: " + ", ".join(bad)
