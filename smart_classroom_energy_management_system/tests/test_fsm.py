"""Synthetic-trace tests for the crossing FSM (no hardware needed).
Run from the project folder:  python3 -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from counter_fsm import CANCEL, ENTRY, EXIT, UNCERTAIN, CrossingFSM  # noqa: E402


def run(trace):
    """trace: list of (time_s, D, U) samples. Returns the emitted event kinds."""
    fsm, kinds = CrossingFSM(), []
    for t, d, u in trace:
        kinds += [e.kind for e in fsm.update(t, d, u)]
    return kinds


class FsmTests(unittest.TestCase):
    def test_entry(self):
        self.assertEqual(run([(0, 0, 0), (1, 1, 0), (1.5, 1, 1), (2, 0, 1), (3, 0, 0)]), [ENTRY])

    def test_entry_with_clear_gap(self):
        self.assertEqual(run([(1, 1, 0), (1.5, 0, 0), (2, 0, 1), (3, 0, 0)]), [ENTRY])

    def test_exit(self):
        self.assertEqual(run([(1, 0, 1), (1.5, 1, 1), (2, 1, 0), (3, 0, 0)]), [EXIT])

    def test_first_zone_only_cancels(self):
        self.assertEqual(run([(1, 1, 0), (1.5, 0, 0), (5, 0, 0)]), [CANCEL])

    def test_u_clears_before_d_is_uncertain(self):      # retreat: D, U, then U clears first
        self.assertEqual(run([(1, 1, 0), (1.5, 1, 1), (2, 1, 0), (2.5, 0, 0)]), [UNCERTAIN])

    def test_unresolved_timeout_is_uncertain(self):
        self.assertEqual(run([(1, 1, 0), (1.5, 1, 1), (9, 1, 1)]), [UNCERTAIN])

    def test_simultaneous_zones_uncertain(self):
        self.assertEqual(run([(1, 1, 1)]), [UNCERTAIN])

    def test_blockage_reported_once(self):
        self.assertEqual(run([(t * 0.5, 1, 0) for t in range(60)]), [CANCEL, UNCERTAIN])

    def test_multiple_detections_one_event(self):
        trace = [(1, 1, 0), (1.1, 0, 0), (1.2, 1, 0), (1.5, 1, 1), (1.6, 0, 1), (1.7, 0, 0)]
        self.assertEqual(run(trace), [ENTRY])


if __name__ == "__main__":
    unittest.main()
