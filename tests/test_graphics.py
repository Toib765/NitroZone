"""Controller-level checks for GPU selection. No vendor calls or real restart."""

from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nitroctl as n
from nitrozone.core.controller import NitroCore
from nitrozone.core.graphics import switch_target


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        self.core = NitroCore(None, Mock(), demo=True)
        self.addCleanup(self.core.stop)

    def test_only_the_opposite_mode_is_available(self):
        self.assertEqual(switch_target("mshybrid", None), "discrete")
        self.assertEqual(switch_target("discrete", None), "mshybrid")
        self.assertIsNone(switch_target("unknown", None))
        self.assertIsNone(switch_target("discrete", "mshybrid"))
        self.assertIsNone(switch_target("mshybrid", "discrete"))

    def test_active_mode_never_writes_in_either_direction(self):
        c = self.core
        with patch.object(n, "set_gpu_mux", return_value=True) as write:
            self.assertFalse(c.switch_gpu_mux("mshybrid"))
            write.assert_not_called()
            self.assertTrue(c.switch_gpu_mux("discrete"))
            self.assertTrue(c.simulate_gpu_restart())
            self.assertEqual(c.view.gpu_mux, "discrete")
            self.assertIsNone(c.view.pending_mux)
            self.assertFalse(c.switch_gpu_mux("discrete"))
            write.assert_called_once_with(c.h, "discrete")
            self.assertTrue(c.switch_gpu_mux("mshybrid"))
            self.assertEqual(c.view.gpu_mux, "discrete")
            self.assertEqual(c.view.pending_mux, "mshybrid")
            self.assertEqual(write.call_count, 2)

    def test_queued_repeats_only_issue_one_write(self):
        c = self.core
        with patch.object(n, "set_gpu_mux", return_value=True) as write:
            requests = [c.post(c.switch_gpu_mux, "discrete") for _ in range(10)]
            self.assertEqual([f.result(timeout=3) for f in requests], [True] + [False] * 9)
            self.assertFalse(c.switch_gpu_mux("mshybrid"))
            write.assert_called_once_with(c.h, "discrete")

    def test_unknown_invalid_or_disconnected_cannot_write(self):
        c = self.core
        with patch.object(n, "set_gpu_mux") as write:
            for target in (None, "auto", "DISCRETE", ""):
                self.assertFalse(c.switch_gpu_mux(target))
            with patch.object(c, "gpu_mux", "unknown"):
                self.assertFalse(c.switch_gpu_mux("discrete"))
                self.assertFalse(c.switch_gpu_mux("mshybrid"))
            with patch.object(c.h, "ready", False):
                self.assertFalse(c.switch_gpu_mux("discrete"))
            with patch.object(c, "h", None):
                self.assertFalse(c.switch_gpu_mux("discrete"))
            write.assert_not_called()

    def test_worker_rechecks_topology_after_confirmation(self):
        c = self.core
        with (
            patch.object(c, "demo", False),
            patch.object(n, "set_gpu_mux") as write,
            patch.object(n, "detect_gpu_mux", return_value="discrete") as detect,
        ):
            self.assertFalse(c.switch_gpu_mux("discrete"))
            detect.assert_called_once()
            write.assert_not_called()
            self.assertEqual(c.view.gpu_mux, "discrete")
            self.assertIsNone(c.view.pending_mux)

    def test_failed_switch_does_not_create_pending_mode(self):
        c = self.core
        with patch.object(n, "set_gpu_mux", side_effect=[False, True]):
            self.assertFalse(c.switch_gpu_mux("discrete"))
            self.assertEqual(c.view.gpu_mux, "mshybrid")
            self.assertIsNone(c.view.pending_mux)
            c.bridge.notice.emit.assert_called_once()
            self.assertTrue(c.switch_gpu_mux("discrete"))
            self.assertEqual(c.view.pending_mux, "discrete")

    def test_simulated_restart_cannot_be_used_on_hardware(self):
        c = self.core
        self.assertFalse(c.simulate_gpu_restart())
        self.assertTrue(c.switch_gpu_mux("discrete"))
        with patch.object(c, "demo", False):
            self.assertFalse(c.simulate_gpu_restart())
            self.assertEqual(c.view.pending_mux, "discrete")
            self.assertEqual(c.view.gpu_mux, "mshybrid")
