"""Hallway practice: creep, turn, keep a dead-reckoned pose. Stops the rover however it ends."""
import json, math, statistics, sys, time, urllib.parse, urllib.request
sys.path.insert(0, "C:/SourceCode/WaveshareWaveRover25376/deck")
sys.path.insert(0, "C:/SourceCode/WaveshareWaveRover25376/local")
import perception as pc
import track_spin as ts
from gyro_filter import GyroDespike
from gamepad_map import SpinLoop, SPIN_FLOORS

H = "192.168.4.97"
CREEP_P = 0.09
STOP_M = 0.40          # nearest wall ahead at which a creep stops


def q(cmd, to=1.2):
    u = f"http://{H}/js?json=" + urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(u, timeout=to) as r:
                b = r.read().decode().strip()
            break
        except (TimeoutError, OSError):
            if attempt == 2:
                raise
            time.sleep(0.05)
    try:
        return json.loads(b)
    except Exception:
        return {"raw": b}


def drive(l, r):
    return q({"T": 1, "L": round(l, 4), "R": round(r, 4)})


def stop():
    for _ in range(3):
        try:
            drive(0, 0)
        except Exception:
            time.sleep(0.1)


class Pose:
    def __init__(self, floor="carpet"):
        self.x = self.y = self.th = 0.0     # metres, start frame; th degrees, + = counter-clockwise
        self.fd = GyroDespike()
        self.spin = SpinLoop(SPIN_FLOORS[floor])
        self.gz = 0.0
        self.t_gz = None
        self.log = []
        self.yaw0 = None

    def gyro(self):
        m = q({"T": 126})
        now = time.monotonic()
        gz = self.fd.update(float(m["gz"]))
        if self.t_gz is not None:
            self.th += (self.gz + gz) / 2.0 * (now - self.t_gz)
        self.gz, self.t_gz = gz, now
        if "y" in m and self.yaw0 is None:
            self.yaw0 = float(m["y"])
        self.yaw = float(m.get("y", 0.0))
        return gz, now

    def tof(self):
        d = q({"T": 146})["d"]
        return pc.tof_zones(pc.orient(d, pc.TOF_FLIP))

    def front(self, n=3):
        """Nearest wall ahead in the middle columns, median of n frames; None if none."""
        vals = []
        for _ in range(n):
            z = self.tof()
            xs = [z[r * 8 + c].x for r in (2, 3, 4) for c in range(2, 6) if z[r * 8 + c] and z[r * 8 + c].kind == "wall"]
            vals.append(statistics.median(xs) if len(xs) >= 5 else None)
        got = [v for v in vals if v is not None]
        return statistics.median(got) if len(got) >= 2 else None

    def turn(self, deg, dps=30.0, timeout=14.0):
        """Spin by deg (+ = counter-clockwise) on the gyro. Returns degrees turned."""
        start = self.th
        self.spin.reset()
        self.gyro()
        t0 = time.monotonic()
        try:
            while True:
                gz, now = self.gyro()
                left = deg - (self.th - start)
                if abs(left) < 3.0 or now - t0 > timeout:
                    break
                rate = math.copysign(min(dps, max(15.0, 2.0 * abs(left))), left)
                u = self.spin.step(rate, gz, 0.0, now)       # T:1 on the right wheels; left = minus it
                drive(-u, u)
                if abs(gz) > 80:
                    break
        finally:
            stop()
            self.spin.reset()
        time.sleep(0.4)
        for _ in range(4):
            self.gyro()
        return self.th - start

    KP = 0.004          # T:1 differential per degree of heading error while creeping (tuned by the rounds)
    DIFF_MAX = 0.035
    BACK_K = 1.06       # reverse runs this much further than forward for the same time (measured 5-7 %)
    SPEED = ts.CREEP_REAL_MS

    def move(self, metres, sign=1, stop_m=STOP_M, max_s=9.0, hold=True):
        """Creep (sign 1) or reverse (sign -1) up to metres by time, holding the heading on the gyro. Forward stops at a
        wall nearer than stop_m. Returns (metres counted, why)."""
        target = self.th
        t_on, why, n = 0.0, "DISTANCE", 0
        k = self.SPEED * (self.BACK_K if sign < 0 else 1.0)
        try:
            while True:
                t = time.monotonic()
                if sign > 0 and n % 3 == 0:
                    f = self.front(1)
                    if f is not None and f < stop_m:
                        why = f"WALL {f:.2f} m"
                        break
                if t_on * k >= metres:
                    break
                if t_on > max_s:
                    why = "TIME"
                    break
                err = target - self.th                      # + = it has turned clockwise of where it should point
                if abs(err) > 15.0:
                    why = f"HEADING {-err:+.0f}"
                    break
                diff = max(-self.DIFF_MAX, min(self.DIFF_MAX, self.KP * err)) if hold else 0.0
                p = CREEP_P
                # forward: counter-clockwise correction = right faster; reversing flips which side leads
                lo, hi = p - diff * sign, p + diff * sign
                drive(sign * lo, sign * hi)
                self.gyro()
                t_on += time.monotonic() - t
                n += 1
        finally:
            stop()
        t_stop = time.monotonic()
        time.sleep(0.5)
        self.gyro()
        d = t_on * k
        self.x += sign * d * math.cos(math.radians(self.th))
        self.y += sign * d * math.sin(math.radians(self.th))
        return d, why

    def creep(self, metres, **kw):
        return self.move(metres, 1, **kw)

    def back(self, metres, **kw):
        return self.move(metres, -1, **kw)[0]


def snap(p, n=3):
    """Front wall range (cols 3-6) and left wall range (cols 0-1), metres, median of n frames."""
    f, l = [], []
    for _ in range(n):
        z = p.tof()
        f += [z[r * 8 + c].x for r in (2, 3) for c in range(3, 7) if z[r * 8 + c] and z[r * 8 + c].kind == "wall"]
        l += [z[r * 8 + c].x for r in (1, 2, 3) for c in (0, 1) if z[r * 8 + c] and z[r * 8 + c].kind == "wall"]
    med = lambda v: round(statistics.median(v), 2) if len(v) >= 3 else None
    return med(f), med(l)


def round_a(p, out_m, label):
    """Creep out, reverse blind back the counted distance. Logs what it thought and what the ToF saw."""
    p.gyro(); th0, x0, y0 = p.th, p.x, p.y
    s0 = snap(p)
    d, why = p.creep(out_m)
    s1 = snap(p)
    th1 = p.th - th0
    b = p.back(d)
    s2 = snap(p)
    row = dict(label=label, asked=out_m, crept=round(d, 3), why=why, drift_deg=round(th1, 1), back=round(b, 3),
               th_end=round(p.th - th0, 1), est_xy=(round(p.x - x0, 3), round(p.y - y0, 3)), snap0=s0, snap1=s1, snap2=s2)
    return row


def round_b(p, out_m, label):
    """Creep out, turn round (gyro), creep back the counted distance, turn round again. Scores against the start."""
    p.gyro(); p.x = p.y = 0.0; th0 = p.th
    s0 = snap(p, 4)
    d, why = p.creep(out_m)
    s1 = snap(p, 2)
    t1 = p.turn(180)                       # counter-clockwise
    dx, dy = p.x, p.y                      # where it thinks it is, start frame
    # head back: the bearing to the start from the estimate
    brg = math.degrees(math.atan2(-dy, -dx)); dist = math.hypot(dx, dy)
    turn_to = (brg - (p.th - th0) + 540) % 360 - 180
    p.turn(turn_to)
    d2, why2 = p.creep(dist)
    p.turn((0 - (p.th - th0) + 540) % 360 - 180)      # face the way it first faced
    s2 = snap(p, 4)
    return dict(label=label, out=round(d, 3), why=why, u_turn_got=round(t1, 1), back=round(d2, 3), why2=why2,
                end_heading_err=round(p.th - th0, 1), est_from_start=(round(p.x, 3), round(p.y, 3)), snap0=s0, snap1=s1, snap2=s2)


def snap2(p, n=4):
    """Far wall ahead (rows 2-3, cols 4-5) and the left wall (col 0, rows 1-3), metres, median of n frames."""
    f, l = [], []
    for _ in range(n):
        z = p.tof()
        f += [z[r * 8 + c].x for r in (2, 3) for c in (4, 5) if z[r * 8 + c] and z[r * 8 + c].kind == "wall"]
        l += [z[r * 8].x for r in (1, 2, 3) if z[r * 8] and z[r * 8].kind == "wall"]
    med = lambda v: round(statistics.median(v), 3) if len(v) >= 3 else None
    return med(f), med(l)


def round_c(p, out_m, label):
    """Out and blind back with the ToF as referee: speed from the far wall's range change over the motor time."""
    p.gyro(); th0 = p.th
    s0 = snap2(p)
    d, why = p.creep(out_m)
    t_out = d / p.SPEED
    s1 = snap2(p)
    b = p.back(d)
    t_back = b / (p.SPEED * p.BACK_K)
    s2 = snap2(p)
    f = lambda a, c: None if a is None or c is None else round(a - c, 3)
    return dict(label=label, t_out=round(t_out, 2), t_back=round(t_back, 2), heading_end=round(p.th - th0, 1), s0=s0, s1=s1, s2=s2,
                out_seen=f(s0[0], s1[0]), back_seen=f(s2[0], s1[0]), net_seen=f(s0[0], s2[0]),
                left_shift=f(s2[1], s0[1]))
