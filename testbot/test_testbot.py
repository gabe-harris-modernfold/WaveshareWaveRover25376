"""unittest wrapper: every sim scenario is a test.  python -m unittest testbot.test_testbot -v   (from the repo root)"""
import unittest

from . import scenarios  # noqa: F401
from .runner import REGISTRY, Run


class TestScenarios(unittest.TestCase):
    pass


def _make(sc):
    def test(self):
        run = Run(out=None)
        res = run.run([sc])[0]
        if res.status == "skipped":
            self.skipTest(res.note)
        self.assertEqual(res.status, "pass", f"{res.status} {res.note} " + "; ".join(f"{n} {d}" for n, ok, d in res.checks if not ok))
    return test


for _sc in REGISTRY:
    setattr(TestScenarios, f"test_{_sc.id}_{''.join(ch if ch.isalnum() else '_' for ch in _sc.title.lower())[:40]}", _make(_sc))


class TestGuard(unittest.TestCase):
    def test_guard_blocks_and_clamps(self):
        from .guards import Guard, GuardAbort
        g = Guard()
        self.assertEqual(g.check({"T": 1, "L": 5, "R": -5})[0], {"T": 1, "L": 0.5, "R": -0.5})
        self.assertIsNone(g.check({"T": 136, "cmd": -1})[0])
        self.assertIsNone(g.check({"T": 401})[0])
        with self.assertRaises(GuardAbort):
            g.check({"T": 401})
        g.latch_stop()
        self.assertIsNone(g.check({"T": 1, "L": 0.2, "R": 0.2})[0])
        self.assertEqual(g.check({"T": 1, "L": 0, "R": 0})[0], {"T": 1, "L": 0, "R": 0})


if __name__ == "__main__":
    unittest.main()
