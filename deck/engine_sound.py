"""Engine sound for Rover Deck: a synthesized big-block V8 that follows the trigger. Over the top on purpose (user, 2026-12-18).

Nothing here is recorded: every sound is made from the inputs, a chunk at a time, so the revs follow the trigger without steps.

- Start: the starter cranks, the engine catches with a bang and a flare, then settles into a lumpy idle (cam lope).
- Trigger: revs the engine, standing or moving. Revs follow the speed sent while driving; letting go overruns with pops.
- BOOST: higher rev ceiling, a supercharger whine that climbs with the revs, a backfire BANG and a rev flare on engage,
  the rev limiter's "brap-brap" if the trigger is floored standing still, harder pops. Off: a blow-off valve and crackle.
- Let go of the trigger, or B, while moving: a little brake squeal.
- OVERDRIVE: a shift (revs drop and climb again) with a tyre chirp.
- Hard spins on the spot: tyre squeal.
- The muscle-car effects (the bangs, pops, limiter, blow-off and supercharger whine) can be turned off on their own
  (fx=False): the engine, its revs and the tyre sounds carry on. The app's bee goes further and silences all of it.
- Link lost or app in the background: the engine winds down and stalls; it cranks again when the link returns.

  python deck/engine_sound.py --wav engine-demo.wav      # a 21 s scripted drive, to listen to on any PC

Needs numpy. Without it (or with no audio device) Rover Deck runs silent.

The sound is made and played in a process of its own (EngineProcess), which reads the controls from a little shared
memory. Played from the app's own process it cut out now and then (user, 2026-12-18): the app's other threads kept
Python busy at the moment the next chunk was due. Recorded off the Deck's speaker under load: hundreds of gaps in 12 s
in-process, none in idle.
"""
import math
import os
import random
import time
import wave

try:
    import numpy as np
except ImportError:            # the app runs silent without it
    np = None

SR = 44100
CHUNK = 1536                   # samples per chunk (35 ms): two are kept queued, so the revs lag the trigger by about 70 ms
IDLE_RPM, RED_RPM = 850.0, 7200.0
NORMAL_LEVEL = 0.8             # the engine without BOOST, against with it (toned down a bit, user 2026-12-18)
NORMAL_CAP = 0.6               # without BOOST the revs stop at 60 % of the range (~4700 rpm); BOOST opens all of it
DRIVE_K = 0.93                 # flat out on the move stays just under the limiter
VOLUMES = ("off", "low", "med", "loud")
GAIN = {"off": 0.0, "low": 0.25, "med": 0.55, "loud": 1.0}
FX_KINDS = ("bang", "pop", "blowoff")   # the muscle-car effects that fx=False leaves out (with the limiter and whine)
CRANK_S = 0.9                  # starter cranking before it catches
# Firing order 1-8-4-3-6-5-7-2 on a cross-plane V8: each bank fires unevenly (L R R L R L L R), which is the burble.
BANK = (0, 1, 1, 0, 1, 0, 0, 1)                      # 0 left bank, 1 right bank, in firing order
CYL_AMP = (1.0, 0.82, 0.93, 0.7, 0.88, 1.0, 0.76, 0.9)  # no two cylinders quite alike: the lope


def ramp(a: float, b: float, n: int):
    return np.linspace(a, b, n, endpoint=False)


class EngineSynth:
    """The engine. set() takes the controls each frame; render(n) makes the next n stereo samples as int16 (n, 2)."""

    def __init__(self, sr: int = SR, seed: int = 1):
        self.sr = sr
        self.rng = np.random.default_rng(seed)
        self.state = "off"     # off, cranking, running, stopping
        self.t_state = 0.0
        self.t = 0.0           # seconds of sound made so far
        self.rpm = 0.0
        self.phase = 0.0       # engine cycles (two crank turns each), kept below 4096
        self.wphase = self.sphase = 0.0
        self.load = self.bm = self.squeal = self.gain = 0.0   # eased: trigger load, BOOST mix, squeal, volume
        self.flare = 0.0       # seconds left of a rev flare (start, BOOST engage)
        self.limiting = False
        self.dc = (0.0, 0.0)
        self.events: list = []  # [sample position since it started (negative: starts later), kind, amplitude, pan]
        self.jit = self.rng.uniform(0.72, 1.18, 4096)
        self.offs = np.arange(8) / 8.0
        self.k = np.arange(8)
        self.pan_l = np.array([0.78 if b == 0 else 0.32 for b in BANK]) * np.array(CYL_AMP)
        self.pan_r = np.array([0.32 if b == 0 else 0.78 for b in BANK]) * np.array(CYL_AMP)
        white = self.rng.standard_normal(2 * sr)
        hiss = np.convolve(white, np.ones(5) / 5, "same")              # exhaust rasp: noise, softened
        self.noise = hiss / np.abs(hiss).max()
        self.npos = 0
        self.inp = dict(on=False, rev=0.0, drive=0.0, spin=0.0, boost=False, od=False, gain=1.0, fx=True)
        self.fx, self.fxm = True, 1.0       # muscle-car effects on; fxm eases the whine in and out
        self.counts = {"pop": 0, "bang": 0, "blowoff": 0, "chirp": 0, "brake": 0}   # for the tests

    # ---- controls, once a frame
    def set(self, on: bool, rev: float = 0.0, drive: float = 0.0, spin: float = 0.0, boost: bool = False,
            od: bool = False, gain: float = 1.0, fx: bool = True) -> None:
        """on: the engine should run. rev: trigger 0..1. drive: speed sent, 0..1 of BOOST top speed. spin: turn sent,
        0..1 of the turn setting. boost, od: BOOST and OVERDRIVE on. gain: 0..1 volume. fx: the muscle-car effects."""
        self.fx = bool(fx)
        old = self.inp
        running = self.state == "running"
        if on and self.state in ("off", "stopping"):
            if self.state == "stopping" and self.rpm > 450:
                self.state = "running"         # caught it before it stalled
            else:
                self.state, self.t_state = "cranking", 0.0
        elif not on and self.state in ("cranking", "running"):
            self.state = "stopping"
        if running and boost and not old["boost"]:
            self.add("bang", 1.0)
            self.flare = 0.45
        elif running and old["boost"] and not boost:
            self.add("blowoff", 1.0)
            for _ in range(3):
                self.add("pop", random.uniform(0.6, 1.0), random.uniform(0.15, 0.45))
        if running and od and not old["od"]:
            self.add("chirp", 1.0)
            self.rpm *= 0.72                   # the shift: revs drop, then climb back
        was = max(old["drive"], old["spin"] * 0.6)          # how fast it was going
        now = max(drive, spin * 0.6)
        if running and was > 0.08 and ((old["rev"] >= 0.15 > rev) or now < was * 0.5):
            self.add("brake", min(1.0, was * 2.5))          # let go or B while moving: a little brake squeal
        self.inp = dict(on=on, rev=max(0.0, min(1.0, rev)), drive=max(0.0, min(1.0, drive)),
                        spin=max(0.0, min(1.0, spin)), boost=boost, od=od, gain=max(0.0, min(1.0, gain)),
                        fx=self.fx)

    def add(self, kind: str, amp: float, delay_s: float = 0.0) -> None:
        if kind in FX_KINDS and not self.fx:
            return
        self.events.append([-int(delay_s * self.sr), kind, amp, random.uniform(0.25, 0.75)])
        self.counts[kind] = self.counts.get(kind, 0) + 1

    def frac_target(self) -> float:
        """Where the revs are headed, 0..1 of idle..redline (above 1: on the limiter)."""
        i = self.inp
        cap = 1.0 if i["boost"] else NORMAL_CAP
        moving = i["drive"] > 0.03 or i["spin"] > 0.03
        f = max(i["rev"] * cap * (DRIVE_K if moving else 1.03), i["drive"] * DRIVE_K, i["spin"] * cap * 0.85)
        if self.flare > 0:
            f = max(f, 0.45 if self.state == "running" and i["boost"] else 0.22)
        return f

    # ---- sound
    def render(self, n: int = CHUNK):
        sr, dt, i = self.sr, n / self.sr, self.inp
        t = self.t + np.arange(n) / sr
        self.t += dt
        self.t_state += dt
        self.flare = max(0.0, self.flare - dt)
        r0 = self.rpm
        level = 1.0
        starter = None
        if self.state == "cranking":
            r1 = 240.0
            starter = (np.sin(2 * math.pi * 118 * t) + 0.6 * np.sin(2 * math.pi * 236 * t) +
                       0.3 * np.sin(2 * math.pi * 354 * t)) * (0.55 + 0.45 * np.sin(2 * math.pi * 4.3 * t)) * 0.22
            level = 0.35
            if self.t_state >= CRANK_S:        # it catches
                self.state, self.flare = "running", 0.5
                r1 = 1300.0
                self.add("bang", 0.8)
        elif self.state == "running":
            goal = IDLE_RPM + (RED_RPM - IDLE_RPM) * min(1.03, self.frac_target())
            up = 12000.0 if i["boost"] else 7000.0
            r1 = min(goal, r0 + up * dt) if goal > r0 else max(goal, r0 - 3000.0 * dt)
        elif self.state == "stopping":
            r1 = max(0.0, r0 - 1800.0 * dt)
            level = min(1.0, r1 / IDLE_RPM)
            if r1 < 60:
                self.state, r1 = "off", 0.0
        else:
            r1 = 0.0
            level = 0.0
        self.rpm = r1
        rf = max(0.0, (r1 - IDLE_RPM) / (RED_RPM - IDLE_RPM))
        load_goal = i["rev"] if self.state == "running" else 0.2
        ease = min(1.0, dt / (0.05 if load_goal > self.load else 0.15))
        l0, self.load = self.load, self.load + (load_goal - self.load) * ease
        b0, self.bm = self.bm, self.bm + ((1.0 if i["boost"] and self.state == "running" else 0.0) - self.bm) * min(1.0, dt / 0.35)
        sq_goal = max(0.0, min(1.0, (i["spin"] - 0.45) / 0.4)) * (1.4 if i["boost"] else 1.0) if self.state == "running" else 0.0
        s0, self.squeal = self.squeal, self.squeal + (sq_goal - self.squeal) * min(1.0, dt / 0.12)
        g0, self.gain = self.gain, self.gain + (i["gain"] - self.gain) * min(1.0, dt / 0.1)
        load, bm, sq, gain = ramp(l0, self.load, n), ramp(b0, self.bm, n), ramp(s0, self.squeal, n), ramp(g0, self.gain, n)

        rpm = ramp(r0, r1, n)
        if self.state == "running":
            idle_w = np.clip(1.0 - (rpm - IDLE_RPM) / 700.0, 0.0, 1.0)
            rpm = rpm + 55.0 * idle_w * np.sin(2 * math.pi * 1.6 * t)                 # lumpy idle
        self.limiting = self.fx and self.state == "running" and self.frac_target() > 1.0 and r1 >= RED_RPM * 0.985
        cut = np.ones(n)
        if self.limiting:                                                              # rev limiter: brap-brap-brap
            gate = np.sin(2 * math.pi * 14.0 * t) > 0.2
            cut = np.where(gate, 0.22, 1.0)
            rpm = rpm - 260.0 * gate
            if random.random() < 9.0 * dt:
                self.add("pop", random.uniform(0.7, 1.1), random.uniform(0, dt))
        rpm = np.maximum(rpm, 0.0)

        # eight cylinders: each fires a decaying thump (the body) and a sharp bark, once per two crank turns
        f = rpm / 120.0
        ph = self.phase + np.cumsum(f) / sr
        self.phase = float(ph[-1]) % 4096.0
        fs = np.maximum(f, 0.5)
        x = ph[None, :] - self.offs[:, None]
        cyc = np.floor(x)
        ts = (x - cyc) / fs                    # seconds since each cylinder last fired
        env = np.exp(-ts * np.maximum(28.0, 5.5 * fs))
        amp = self.jit[(cyc.astype(np.int64) * 8 + self.k[:, None]) % 4096]
        if self.state == "cranking":
            amp = amp * (self.jit[(cyc.astype(np.int64) * 3 + 7) % 4096] > 1.05)      # misfires while cranking
        th = 2 * math.pi * (62.0 + rpm * 0.012) * ts
        body = amp * env * (np.sin(th) + 0.55 * np.sin(2 * th) + 0.35 * np.sin(3 * th))   # harmonics: the Deck's small
        bark = amp * env ** 3 * np.sin(2 * math.pi * (240.0 + rpm * 0.06) * ts)              # speakers barely play 60 Hz
        cyl = body * (0.55 + 0.45 * load) + bark * (0.3 + 0.6 * load + 0.35 * bm)
        loud = (0.7 + 0.6 * rf) * cut
        left = (cyl * self.pan_l[:, None]).sum(0) * loud
        right = (cyl * self.pan_r[:, None]).sum(0) * loud
        idx = (self.npos + np.arange(n)) % len(self.noise)
        self.npos = int(idx[-1]) + 1
        exhaust = self.noise[idx] * env.sum(0) * (0.05 + 0.3 * load) * (1.0 + 0.8 * bm) * cut
        left, right = left + exhaust, right + exhaust

        # BOOST: supercharger whine, rising with the revs
        f0, self.fxm = self.fxm, self.fxm + ((1.0 if self.fx else 0.0) - self.fxm) * min(1.0, dt / 0.15)
        if (self.bm > 0.001 or b0 > 0.001) and (self.fxm > 0.001 or f0 > 0.001):
            wf = rpm * 0.33 + 40.0
            wp = self.wphase + 2 * math.pi * np.cumsum(wf) / sr
            self.wphase = float(wp[-1]) % (2 * math.pi)
            whine = (np.sin(wp) + 0.45 * np.sin(2.004 * wp) + 0.2 * np.sin(3 * wp)) * bm * ramp(f0, self.fxm, n) * (0.10 + 0.32 * (rpm / RED_RPM))
            left, right = left + whine, right + whine
        # tyre squeal on hard spins
        if self.squeal > 0.001 or s0 > 0.001:
            sf = 1150.0 + 120.0 * np.sin(2 * math.pi * 5.3 * t) + 60.0 * np.sin(2 * math.pi * 13.0 * t)
            sp = self.sphase + 2 * math.pi * np.cumsum(sf) / sr
            self.sphase = float(sp[-1]) % (2 * math.pi)
            squeal = (np.sin(sp) + 0.35 * np.sin(2.01 * sp) + 0.25 * self.rng.standard_normal(n)) * sq * 0.16
            left, right = left + squeal * 0.8, right + squeal

        # overrun: off the trigger from high revs, it pops and crackles (harder in BOOST)
        if self.state == "running" and self.load < 0.2 and r1 > 2300 and self.frac_target() * (RED_RPM - IDLE_RPM) + IDLE_RPM < r1 - 300:
            rate = 10.0 * rf * (1.8 if i["boost"] else 1.0)
            for _ in range(self.rng.poisson(rate * dt)):
                self.add("pop", random.uniform(0.5, 1.0) * (1.4 if i["boost"] else 1.0), random.uniform(0, dt))
        if starter is not None:
            left, right = left + starter, right + starter
        el, er = self._events(n)
        quiet = 0.42 * level * (NORMAL_LEVEL + (1.0 - NORMAL_LEVEL) * bm)   # without BOOST a little quieter
        mix_l = (left * quiet + el)
        mix_r = (right * quiet + er)
        a = 1.0 - math.exp(-dt / 0.08)          # take out the slow drift (DC): the pulses are lopsided, and it eats headroom
        d0 = self.dc
        self.dc = (d0[0] + (mix_l.mean() - d0[0]) * a, d0[1] + (mix_r.mean() - d0[1]) * a)
        mix_l = mix_l - ramp(d0[0], self.dc[0], n)
        mix_r = mix_r - ramp(d0[1], self.dc[1], n)
        out = np.stack([np.tanh(mix_l * 1.5), np.tanh(mix_r * 1.5)], axis=1) * (0.9 * gain)[:, None]
        if self.state == "off" and not self.events:
            out[:] = 0.0
        return (out * 32767).astype(np.int16)

    def _events(self, n: int):
        el, er = np.zeros(n), np.zeros(n)
        keep = []
        for ev in self.events:
            pos, kind, amp, pan = ev
            tt = (pos + np.arange(n)) / self.sr
            on = tt >= 0
            tt = np.maximum(tt, 0.0)
            w = self.rng.standard_normal(n)
            if kind == "pop":
                dur, s = 0.1, (0.7 * w + np.sin(2 * math.pi * 70 * tt)) * np.exp(-tt * 55)
            elif kind == "bang":
                dur = 0.45
                s = (0.8 * w * np.exp(-tt * 18) + 1.3 * np.sin(2 * math.pi * 46 * tt) * np.exp(-tt * 9)) * 1.2
            elif kind == "blowoff":
                dur = 0.7
                hp = w - np.concatenate(([w[0]], w[:-1]))               # hiss: the top end of noise
                fall = 3200.0 * np.exp(-tt * 2.5) + 900.0
                s = (0.5 * hp + 0.25 * np.sin(2 * math.pi * fall * tt)) * (1 - np.exp(-tt * 60)) * np.exp(-tt * 5)
            elif kind == "brake":            # a short squeal, sliding down a little as it stops
                dur = 0.55
                ph = 2 * math.pi * (2700.0 * tt - 280.0 * tt * tt) + (60.0 / 9.0) * np.sin(2 * math.pi * 9.0 * tt)
                s = ((np.sin(ph) + 0.3 * np.sin(1.5 * ph) + 0.15 * w) * (0.7 + 0.3 * np.sin(2 * math.pi * 23.0 * tt)) *
                     (1 - np.exp(-tt * 40)) * np.exp(-tt * 5.5) * 0.22)
            else:  # chirp
                dur = 0.2
                s = (np.sin(2 * math.pi * 1500 * tt) + 0.3 * w) * np.exp(-tt * 14) * 0.5
            s = s * amp * on
            el += s * (1.2 - pan)
            er += s * (0.2 + pan)
            ev[0] = pos + n
            if (pos + n) / self.sr < dur:
                keep.append(ev)
        self.events = keep
        return el, er


class EngineSound:
    """Plays an EngineSynth through pygame's mixer: a reserved channel with the next chunk always queued. pump() once a frame."""

    def __init__(self, pg, synth: "EngineSynth" = None):
        self.pg = pg
        freq, fmt, self.channels = pg.mixer.get_init()
        if fmt not in (-16, 32):                         # int16, or float32
            raise RuntimeError(f"mixer format {fmt}")
        self.float = fmt not in (-16,)
        self.synth = synth or EngineSynth(freq)
        pg.mixer.set_reserved(1)
        self.ch = pg.mixer.Channel(0)

    def set(self, **kw) -> None:
        self.synth.set(**kw)

    def pump(self) -> None:
        if not self.ch.get_busy():
            self.ch.play(self._chunk())
        if self.ch.get_queue() is None:
            self.ch.queue(self._chunk())

    def _chunk(self):
        s = self.synth.render(CHUNK)
        if self.channels == 1:
            s = s.mean(axis=1).astype(np.int16)
        elif self.channels > 2:
            s = np.concatenate([s, np.zeros((len(s), self.channels - 2), np.int16)], axis=1)
        if self.float:
            s = s.astype(np.float32) / 32768.0
        return self.pg.mixer.Sound(buffer=np.ascontiguousarray(s).tobytes())

    def close(self) -> None:
        self.ch.stop()


# ---------------------------------------------------------------- its own process
FIELDS = ("on", "rev", "drive", "spin", "boost", "od", "gain", "fx")
STAMP, QUIT = len(FIELDS), len(FIELDS) + 1     # shared slots after the controls: when the app last wrote, and "stop"
STALE_S = 1.5                  # the app has not written for this long (frozen or gone): the engine stalls


def inputs_from(arr, now: float) -> dict:
    """The controls as EngineSynth.set takes them, from the shared slots."""
    kw = {k: arr[j] for j, k in enumerate(FIELDS)}
    for k in ("on", "boost", "od", "fx"):
        kw[k] = kw[k] > 0.5
    if now - arr[STAMP] > STALE_S:
        kw["on"] = False
    return kw


def serve(arr, parent: int) -> None:
    """The sound process: feed the mixer from its own Python, never short of time. Ends with the app."""
    import pygame
    pygame.mixer.pre_init(SR, -16, 2, 512)
    pygame.mixer.init()
    snd = EngineSound(pygame)
    try:
        while not arr[QUIT] and os.getppid() == parent:
            snd.set(**inputs_from(arr, time.monotonic()))
            snd.pump()
            time.sleep(0.004)
    finally:
        snd.close()
        pygame.mixer.quit()


class EngineProcess:
    """The app's side: set() writes the controls to shared memory (never blocks), pump() checks the process is alive."""

    def __init__(self):
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        self.arr = ctx.Array("d", len(FIELDS) + 2, lock=False)
        self.proc = ctx.Process(target=serve, args=(self.arr, os.getpid()), daemon=True, name="engine-sound")
        self.proc.start()

    def set(self, **kw) -> None:
        for j, k in enumerate(FIELDS):
            self.arr[j] = float(kw.get(k, 1.0 if k in ("gain", "fx") else 0.0))
        self.arr[STAMP] = time.monotonic()

    def pump(self) -> None:
        if not self.proc.is_alive():
            raise RuntimeError("engine sound process ended")

    def close(self) -> None:
        self.arr[QUIT] = 1.0
        self.proc.join(1.0)
        if self.proc.is_alive():
            self.proc.terminate()


def make_engine(pg=None):
    """The engine sound, or None (and why) if there is no numpy. With no audio device its process ends and the app
    goes silent (EngineProcess.pump raises, App.feed_engine drops it)."""
    if np is None:
        return None, "no numpy"
    try:
        return EngineProcess(), ""
    except Exception as e:  # noqa: BLE001  (no sound must never stop the driving)
        return None, str(e)[:60]


# ---------------------------------------------------------------- the demo drive
def demo_script(t: float) -> dict:
    """A 21 s drive: start, idle, a rev, a normal run, BOOST, the limiter, a boosted run into overdrive, a spin, BOOST off,
    link lost."""
    d = dict(on=t < 19.5, rev=0.0, drive=0.0, spin=0.0, boost=8.5 <= t < 18.0, od=12.5 <= t < 14.0)
    if 3.0 <= t < 3.8:
        d["rev"] = 0.8
    elif 4.8 <= t < 7.6:
        d["rev"] = 1.0
        d["drive"] = min(1.0, (t - 4.8) / 1.2) / 1.7          # normal top speed is 1/1.7 of BOOST's
    elif 7.6 <= t < 8.4:
        d["drive"] = max(0.0, 1 - (t - 7.6) / 0.3) / 1.7       # let go: glides down
    elif 9.3 <= t < 10.8:
        d["rev"] = 1.0                                          # floored standing still: the limiter
    elif 11.5 <= t < 14.0:
        d["rev"] = 1.0
        d["drive"] = min(1.0, (t - 11.5) / 1.0)
    elif 14.0 <= t < 14.4:
        d["drive"] = max(0.0, 1 - (t - 14.0) / 0.3)
    elif 15.2 <= t < 17.2:
        d["rev"] = 1.0
        d["spin"] = 1.0
    return d


def write_wav(path: str, script=demo_script, secs: float = 21.0, sr: int = SR) -> EngineSynth:
    random.seed(2)
    syn = EngineSynth(sr)
    out = []
    n = int(secs * sr / CHUNK)
    for k in range(n):
        syn.set(**script(k * CHUNK / sr))
        out.append(syn.render(CHUNK))
    data = np.concatenate(out)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return syn


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wav", default="engine-demo.wav")
    a = ap.parse_args()
    s = write_wav(a.wav)
    print(f"wrote {a.wav}: {s.counts}")
