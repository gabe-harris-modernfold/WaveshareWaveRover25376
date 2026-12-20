"""Evolve the gyro spin controller's gains on the real floor (or a simulated carpet with --sim).

The rover spins on the spot, left and right in turn so the power cord does not wind up, while the gyro (gz) scores each
spin for smoothness: how closely it follows the asked-for rate, how much the rate jitters, any stall or whip at the
start. A small evolution strategy keeps the best gains and mutates them. The magnetometer is logged too and used at the
end as an independent check of how far the rover actually turned.

Runs the motors. Safety: at most 80 % PWM (the controller's cap); stops and exits on 3 link errors in a row, if the
raw accelerometer shows a tilt past 25 degrees for 0.3 s (lifted or tipped; the firmware's fused r/p spiked to 28
degrees in a carpet spin with the rover flat, 2026-12-18, so they are not used), or if the net rotation passes 540
degrees; a stop is always sent on exit.

    python deck/spin_tune.py [--host IP (default: http_host in local/config/rover.yaml)] [--gens 7] [--sim] [--out spin_tune]
Writes <out>.jsonl (every trial) and <out>_best.json (the winning gains).
"""
import argparse
import json
import math
import random
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "local"))
from _common import config_http_host  # noqa: E402
from gamepad_map import SPIN_GAINS, SpinLoop  # noqa: E402

BOUNDS = {"hold": (0.10, 0.27), "ff": (1 / 1500, 1 / 250), "kp": (0.0, 0.004), "ki": (0.0, 0.02),
          "kd": (0.0, 0.0001), "ramp": (80.0, 800.0), "drop": (-0.06, 0.0), "cw": (-0.03, 0.06)}
ADDITIVE = {"hold": 0.015, "kd": 0.00002, "drop": 0.01, "cw": 0.01}     # mutated by adding noise; the rest by multiplying by exp(noise)
TARGETS = (20.0, 55.0)                         # deg/s: a slow spin and a brisk one, each genome gets both
SPIN_S = 3.0
PERIOD = 0.04
MAX_TILT = 25.0
TILT_HOLD_S = 0.3
MAX_NET = 540.0


class Http:
    def __init__(self, host):
        self.base = f"http://{host}/js?json="

    def call(self, cmd):
        url = self.base + urllib.parse.quote(json.dumps(cmd, separators=(",", ":")))
        body = urllib.request.urlopen(url, timeout=1.0).read().decode()
        try:
            return json.loads(body)
        except ValueError:
            return {}


class SimCarpet:
    """Carpet from the 2026-12-18 sweeps: still until |u| >= 0.225, then about 580 deg/s per unit above 0.20, lag 0.08 s,
    re-grabbing at random when slow, one reading of delay, gyro noise."""

    def __init__(self, seed=1):
        self.rate, self.u, self.t, self.rng, self.q = 0.0, 0.0, time.monotonic(), random.Random(seed), [0.0]

    def call(self, cmd):
        now = time.monotonic()
        dt, self.t = now - self.t, now
        for _ in range(4):
            a = abs(self.u)
            if self.rate == 0.0:
                if a >= 0.225:
                    self.rate = math.copysign(5.0, self.u)
            elif a < 0.20:
                self.rate = 0.0
            else:
                self.rate += (math.copysign((a - 0.20) * 580, self.u) - self.rate) * min(1.0, dt / 4 / 0.08)
                if abs(self.rate) < 8 and self.rng.random() < 0.15:
                    self.rate = 0.0
        if cmd.get("T") == 1:
            self.u = float(cmd["R"])
            return {}
        self.q.append(self.rate + self.rng.gauss(0, 1.5))
        gz = self.q.pop(0)
        h = math.radians(now * 10)
        return {"T": 1002, "gz": gz, "ax": 0.0, "ay": 0.0, "az": 1000.0, "mx": round(-14 + 30 * math.cos(h)), "my": round(-46 + 30 * math.sin(h))}


class Abort(Exception):
    pass


class Tuner:
    def __init__(self, link, out, sim):
        self.link, self.sim, self.net, self.errors = link, sim, 0.0, 0
        self.tilt_since = None
        self.log = open(f"{out}.jsonl", "a")
        self.out = out

    def call(self, cmd):
        try:
            r = self.link.call(cmd)
            self.errors = 0
            return r
        except Exception as e:  # noqa: BLE001
            self.errors += 1
            if self.errors >= 3:
                raise Abort(f"link lost: {e}")
            return {}

    def stop(self):
        for _ in range(2):
            try:
                self.link.call({"T": 1, "L": 0, "R": 0})
            except Exception:  # noqa: BLE001
                pass

    def trial(self, gains, target):
        loop, rows, t0, last_u, last_send, prev = SpinLoop(gains), [], time.monotonic(), None, 0.0, None
        while True:
            now = time.monotonic()
            t = now - t0
            ask = target if t < SPIN_S else 0.0
            m = self.call({"T": 126})
            if m.get("T") != 1002:
                gz = None
            else:
                gz = float(m["gz"])
                ax, ay, az = (float(m.get(k, 0.0)) for k in ("ax", "ay", "az"))
                norm = math.sqrt(ax * ax + ay * ay + az * az) or 1.0
                tilt = math.degrees(math.acos(max(-1.0, min(1.0, az / norm))))
                if tilt <= MAX_TILT:
                    self.tilt_since = None
                elif self.tilt_since is None:
                    self.tilt_since = now
                elif now - self.tilt_since >= TILT_HOLD_S:
                    raise Abort(f"tilted {tilt:.0f} deg for {TILT_HOLD_S} s: lifted or tipped")
                if prev is not None:
                    self.net += gz * (now - prev)
                prev = now
                if abs(self.net) > MAX_NET:
                    raise Abort(f"net rotation {self.net:.0f} deg")
            u = loop.step(ask, gz, 0.0 if gz is not None else 9.0, now)
            if last_u is None or abs(u - last_u) >= 0.002 or now - last_send >= 0.25:
                self.call({"T": 1, "L": round(-u, 3), "R": round(u, 3)})
                last_u, last_send = u, now
            rows.append((round(t, 3), round(loop.cur, 1), gz, round(u, 3), m.get("mx"), m.get("my")))
            if t >= SPIN_S and not loop.active:
                break
            if t > SPIN_S + 3.0:
                break
            time.sleep(max(0.0, PERIOD - (time.monotonic() - now)))
        self.stop()
        settle = time.monotonic()
        while time.monotonic() - settle < 0.6:
            m = self.call({"T": 126})
            if m.get("T") == 1002:
                rows.append((round(time.monotonic() - t0, 3), 0.0, float(m["gz"]), 0.0, m.get("mx"), m.get("my")))
        return rows

    @staticmethod
    def cost(rows, target):
        a = abs(target)
        run = [(t, cur, gz) for t, cur, gz, u, *_ in rows if gz is not None and 0.0 < t < SPIN_S]
        start = [abs(gz) for t, cur, gz in run if t < 1.0]
        steady = [(cur, gz) for t, cur, gz in run if t >= 0.6]
        if len(steady) < 5:
            return {"cost": 9.0, "err": 9.0, "jit": 0.0, "stall": 1.0, "over": 0.0}
        s = math.copysign(1.0, target)
        err = math.sqrt(sum((abs(cur) - s * gz) ** 2 for cur, gz in steady) / len(steady)) / a
        d = [s * (steady[i + 1][1] - steady[i][1]) for i in range(len(steady) - 1)]
        jit = math.sqrt(sum(x * x for x in d) / len(d)) / a
        stall = sum(1 for cur, gz in steady if s * gz < 0.25 * a) / len(steady)
        over = max(0.0, max(start + [0.0]) / a - 1.3)
        return {"cost": round(err + 0.5 * jit + 2.0 * stall + over, 4), "err": round(err, 3), "jit": round(jit, 3),
                "stall": round(stall, 3), "over": round(over, 3)}

    def evaluate(self, gains, flip, reps=1):
        parts = []
        for i, a in enumerate(TARGETS * reps):
            side = 1.0 if (i + flip) % 2 == 0 else -1.0
            if abs(self.net) > 200:
                side = -math.copysign(1.0, self.net)        # unwind the cord first
            rows = self.trial(gains, side * a)
            c = self.cost(rows, side * a)
            parts.append(c)
            self.log.write(json.dumps({"gains": gains, "target": side * a, **c, "net": round(self.net), "rows": rows}) + "\n")
            self.log.flush()
            time.sleep(0.3)
        return sum(p["cost"] for p in parts) / len(parts), parts


def mutate(g, rng, scale=1.0):
    out = {}
    for k, v in g.items():
        lo, hi = BOUNDS[k]
        if k in ADDITIVE:
            v = v + rng.gauss(0, ADDITIVE[k] * scale)
        else:
            v = v * math.exp(rng.gauss(0, 0.3 * scale))
        out[k] = min(hi, max(lo, v))
    return out


def mag_check(path):
    """Fit the magnetometer circle (hard-iron centre) over every logged sample and compare each trial's turn by gz with
    the turn by magnetometer heading."""
    trials = [json.loads(line) for line in open(path)]
    pts = [(r[4], r[5]) for tr in trials for r in tr["rows"] if r[4] is not None]
    if len(pts) < 20:
        return None
    # least squares circle: x^2 + y^2 + D x + E y + F = 0
    sx = sy = sxx = syy = sxy = sz = sxz = syz = 0.0
    n = len(pts)
    for x, y in pts:
        z = x * x + y * y
        sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y; sz += z; sxz += x * z; syz += y * z  # noqa: E702
    A = [[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, n]]
    b = [-sxz, -syz, -sz]

    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    d0 = det(A)
    D, E, F = (det([[b[r] if c == k else A[r][c] for c in range(3)] for r in range(3)]) / d0 for k in range(3))
    cx, cy = -D / 2, -E / 2
    ratios = []
    for tr in trials:
        rows = [r for r in tr["rows"] if r[4] is not None and r[2] is not None]
        if len(rows) < 10:
            continue
        gz_turn = sum(rows[i][2] * (rows[i + 1][0] - rows[i][0]) for i in range(len(rows) - 1))
        hd = [math.degrees(math.atan2(r[5] - cy, r[4] - cx)) for r in rows]
        mag_turn = sum(((hd[i + 1] - hd[i] + 180) % 360) - 180 for i in range(len(hd) - 1))
        if abs(gz_turn) > 30:
            ratios.append(mag_turn / gz_turn)
    return {"centre": (round(cx, 1), round(cy, 1)), "radius": round(math.sqrt(cx * cx + cy * cy - F), 1),
            "mag_over_gz": [round(r, 2) for r in ratios]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=config_http_host())
    ap.add_argument("--gens", type=int, default=7)
    ap.add_argument("--pop", type=int, default=6)
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--out", default="spin_tune")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reps", type=int, default=1, help="spins per target per controller (more = less luck)")
    ap.add_argument("--start", help="a <out>_best.json to start from (its gains plus the built-in ones)")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    link = SimCarpet() if a.sim else Http(a.host)
    tu = Tuner(link, a.out, a.sim)
    parents = [(None, dict(SPIN_GAINS))]
    if a.start:
        parents.insert(0, (None, dict(SPIN_GAINS, **json.load(open(a.start))["gains"])))
    best = None
    flip = 0
    try:
        for gen in range(a.gens):
            scale = 1.0 if gen < a.gens - 2 else 0.5              # finer steps at the end
            kids = [g for _, g in parents] + [mutate(rng.choice(parents)[1], rng, scale)
                                              for _ in range(a.pop - len(parents))]
            scored = []
            for g in kids:
                c, parts = tu.evaluate(g, flip, a.reps)
                flip ^= 1
                prior = next((pc for pc, pg in parents if pg is g and pc is not None), None)
                c = c if prior is None else (c + prior) / 2          # elites: average with their earlier score
                scored.append((c, g))
                print(f"gen {gen} cost {c:.3f} " + " ".join(f"{k}={v:.5g}" for k, v in g.items())
                      + "  | " + "; ".join(f"err {p['err']} jit {p['jit']} stall {p['stall']} over {p['over']}" for p in parts)
                      + f"  net {tu.net:.0f}", flush=True)
            scored.sort(key=lambda x: x[0])
            parents = scored[:2]
            best = scored[0]
            json.dump({"cost": best[0], "gains": best[1], "gen": gen}, open(f"{a.out}_best.json", "w"), indent=1)
            print(f"== gen {gen} best {best[0]:.3f} {best[1]}", flush=True)
    except Abort as e:
        print(f"ABORT: {e}", flush=True)
    except KeyboardInterrupt:
        print("interrupted", flush=True)
    finally:
        tu.stop()
        tu.log.close()
    if not a.sim:
        try:
            print("mag check:", mag_check(f"{a.out}.jsonl"), flush=True)
        except Exception as e:  # noqa: BLE001
            print("mag check failed:", e, flush=True)
    print("best:", best, flush=True)


if __name__ == "__main__":
    main()
