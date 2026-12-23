"""Headless tests: no vendor DLL, real EC, Windows APIs or Qt required."""
import concurrent.futures
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import nitroctl as n
import nitro_compat as compat
import nitro_protocol as protocol


class RecordingDriver(n.DryRun):
    def __init__(self, ready=True, fail_set=None, fail_ex=None, fail_app=None):
        super().__init__()
        self.events = []
        self.available = ready
        self.fail_set = fail_set
        self.fail_ex = fail_ex
        self.fail_app = fail_app

    def get_buffer(self, cmd):
        self.events.append(('read', cmd))
        self.ready = self.available
        return super().get_buffer(cmd) if self.available else (-1, bytes(64))

    def set(self, cmd, data):
        self.events.append(('set', cmd, bytes(data)))
        if bytes(data) == self.fail_set:
            return False
        return super().set(cmd, data)

    def ex(self, data, quiet=False):
        self.events.append(('ex', data[0], bytes(data)))
        return data[0] != self.fail_ex, bytes(64)

    def appset(self, group, key, value):
        self.events.append(('app', group, key, value))
        if (group, key) == self.fail_app:
            return False
        return super().appset(group, key, value)


class SafetyTests(unittest.TestCase):
    def test_model_match(self):
        self.assertEqual(compat.validate_identity({'SystemProductName': 'Nitro AN516-74G1', 'SystemManufacturer': 'Acer'})['SystemManufacturer'], 'Acer')

    def test_unknown_model_and_vendor_denied(self):
        for identity in ({}, {'SystemProductName': 'AN516-74G1X', 'SystemManufacturer': 'Acer'},
                         {'SystemProductName': 'AN516-74G1', 'SystemManufacturer': 'Other'}):
            with self.subTest(identity=identity), self.assertRaises(RuntimeError):
                compat.validate_identity(identity)

    def test_denied_before_dll_load(self):
        with patch.object(protocol, 'require_supported_hardware', side_effect=RuntimeError('blocked')), patch.object(protocol.ctypes, 'CDLL') as load:
            with self.assertRaises(RuntimeError):
                n.Dchu('dummy.dll')
            load.assert_not_called()

    def test_unready_snapshot_never_writes(self):
        for wait in (False, True):
            h = RecordingDriver(ready=False)
            with patch('nitro_hardware.time.sleep'):
                self.assertFalse(n.apply_snapshot(h, n.default_snapshot(), wait=wait))
            self.assertTrue(all(event[0] == 'read' for event in h.events))
            self.assertEqual(len(h.events), 45 if wait else 1)

    def test_cancelled_snapshot_does_not_write(self):
        h = RecordingDriver()
        stopped = threading.Event(); stopped.set()
        self.assertFalse(n.apply_snapshot(h, n.default_snapshot(), stop_event=stopped))
        self.assertEqual(h.events, [])

    def test_snapshot_fails_fast(self):
        h = RecordingDriver(fail_set=bytes([3, 0, 0, 0x19]))
        self.assertFalse(n.apply_snapshot(h, n.default_snapshot(), wait=False))
        self.assertEqual([e[0] for e in h.events if e[0] != 'read'], ['set'])

    def test_only_three_power_modes_and_no_unverified_turbo_writes(self):
        h = RecordingDriver()
        self.assertEqual(set(n.ALL_MODES), {"quiet", "ent", "perf"})
        self.assertEqual(n.ID_TO_MODE, {2: "perf", 3: "ent", 4: "quiet"})
        self.assertFalse(n.set_mode(h, "turbo"))
        for fan in n.VALID_FANS:
            self.assertFalse(n.set_fan(h, fan, "turbo"))
        for mode in n.ALL_MODES:
            for key in ("turbo", "turbo_fan"):
                self.assertFalse(n.set_fan(h, key, mode))
                snap = n.default_snapshot(mode, key)
                for skip in (True, False):
                    self.assertFalse(n.apply_snapshot(h, snap, wait=False, skip_mode=skip))
        self.assertEqual(h.events, [])

    def test_legacy_turbo_is_preserved_inert_on_disk(self):
        for field in ("ac_mode", "battery_mode"):
            state = n.default_state()
            state["settings"].update(auto_power=True, **{field: "turbo"})
            state["profiles"]["Gaming"].update(mode="turbo", fan="max")
            state["last_state"].update(mode="turbo", fan="auto")
            with tempfile.TemporaryDirectory() as td:
                path = Path(td) / "state.json"
                path.write_text(json.dumps(state), encoding="utf-8")
                loaded = n.load_state(path)
                self.assertFalse(loaded["settings"]["auto_power"])
                self.assertIn(loaded["settings"][field], n.ALL_MODES)
                self.assertEqual(loaded["profiles"]["Gaming"], state["profiles"]["Gaming"])
                self.assertEqual(loaded["last_state"], state["last_state"])
                n.save_state(loaded, path)
                self.assertEqual(n.load_state(path), loaded)
                h = RecordingDriver()
                for snap in (loaded["last_state"], loaded["profiles"]["Gaming"]):
                    self.assertFalse(n.apply_snapshot(h, snap, wait=False))
                self.assertFalse(h.events)

    def test_automatic_power_paused_for_old_selection_even_with_valid_profile(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            state = n.default_state()
            state["settings"].update(auto_power=True, ac_mode="turbo")
            path.write_text(json.dumps(state), encoding="utf-8")
            self.assertFalse(n.load_state(path)["settings"]["auto_power"])

    def test_performance_fans_keep_performance_without_legacy_turbo(self):
        for fan, value in (("auto", 0), ("max", 1)):
            h = RecordingDriver()
            self.assertTrue(n.set_mode(h, "perf"))
            h.events.clear()
            self.assertTrue(n.set_fan(h, fan, "perf"))
            self.assertEqual([e[2] for e in h.events if e[0] == "set"],
                             [bytes([2, 0, 0, 0x19]), bytes([value, 0, 0, 1])])

    def test_invalid_mode_fan_combinations(self):
        for mode, fan in [('quiet','custom'), ('perf','noiseless')]:
            h = RecordingDriver()
            self.assertFalse(n.set_fan(h, fan, mode)); self.assertEqual(h.events, [])
            snap = n.default_snapshot(mode, fan)
            self.assertEqual(n._sanitize_snapshot(snap)['fan'], 'auto')

    def test_custom_table_failure_falls_back_to_auto(self):
        h = RecordingDriver(fail_ex=0x29)
        self.assertFalse(n.set_fan(h, 'custom', 'ent'))
        self.assertNotIn(('app', 4, 5, 6), h.events)
        self.assertIn(('set', 0x79, bytes([0,0,0,1])), h.events)
        self.assertEqual(h.read_appset(4, 5), b'\0')

    def test_custom_auto_fallback_failure_leaves_appsettings_untouched(self):
        h = RecordingDriver(fail_ex=0x29, fail_set=bytes([0,0,0,1]))
        self.assertFalse(n.set_fan(h, 'custom', 'ent'))
        self.assertFalse(any(e[0] == 'app' for e in h.events))

    def test_failed_camera_and_keyboard_leave_appsettings_untouched(self):
        h = RecordingDriver(fail_set=bytes([0,0,0,0]), fail_ex=0x19)
        self.assertFalse(n.set_camera(h, False)); self.assertFalse(n.set_kbd_locks(h, True, False, False))
        self.assertFalse(any(e[0] == 'app' for e in h.events))

    def test_shared_memory_failure_propagates(self):
        h = RecordingDriver(fail_app=(4,5))
        self.assertFalse(n.set_fan(h, 'auto', 'ent'))
        self.assertFalse(n.set_quiet_refresh_saver(RecordingDriver(fail_app=(1,28)), True))
        self.assertFalse(n.send_led(RecordingDriver(fail_app=(2,80)), 'static', 3, 4, ['ffffff']*4, '00d4ff'))

    def test_native_appsettings_return_codes_and_readiness(self):
        # Construct without __init__: this mock cannot load or call a real DLL.
        h = object.__new__(n.Dchu); h.d = Mock(); h.ready = False
        self.assertFalse(h.set(0x79, bytes(4))); h.d.SetDCHU_Data.assert_not_called()
        self.assertFalse(h.appset(1,1,2)); h.d.WriteAppSettings.assert_not_called()
        h.ready = True
        h.d.WriteAppSettings.return_value = 0; self.assertFalse(h.appset(1,1,2))
        h.d.WriteAppSettings.return_value = 1; self.assertTrue(h.appset(1,1,2))
        h.d.ReadAppSettings.return_value = 0
        with self.assertRaises(n.AppSettingsError): h.read_appset(1,1)
        h.d.ReadAppSettings.return_value = 4096; self.assertEqual(h.read_appset(1,1), bytes(1))
        h.d.GetDCHU_Data_Buffer.return_value = -1; h.get_buffer(0x0C); self.assertFalse(h.ready)
        h.d.GetDCHU_Data_Buffer.return_value = 12
        h.get_buffer(0x0C)
        self.assertFalse(h.ready, "An all-zero response must not enable writes")
        def status(cmd, out):
            out[26] = 2
            return 12
        h.d.GetDCHU_Data_Buffer.side_effect = status
        h.get_buffer(0x0C)
        self.assertTrue(h.ready)
        self.assertEqual(len(h.d.GetDCHU_Data_Buffer.call_args.args[1]), 1024)
        h.d.SetDCHU_DataEx.return_value = 4; self.assertTrue(h.ex(bytes(256))[0])
        self.assertEqual(len(h.d.SetDCHU_DataEx.call_args.args[3]), 1024)

    def test_charge_write_excluded_from_snapshot(self):
        h = RecordingDriver(); snap = n.default_snapshot(); snap['charge'] = {'on':True}
        with patch('nitro_hardware.time.sleep'):
            self.assertTrue(n.apply_snapshot(h, snap, wait=False))
        self.assertNotIn(0x1F, [e[1] for e in h.events if e[0] == 'ex'])

    def test_mode_and_fan_operations_are_serialized(self):
        class SlowDriver(RecordingDriver):
            def get_buffer(self, cmd):
                self.events.append((threading.current_thread().name, 'read'))
                return n.DryRun.get_buffer(self, cmd)
            def set(self, cmd, data):
                self.events.append((threading.current_thread().name, 'set'))
                time.sleep(.003)
                return n.DryRun.set(self, cmd, data)
            def appset(self, group, key, value):
                self.events.append((threading.current_thread().name, 'app'))
                time.sleep(.001)
                return n.DryRun.appset(self, group, key, value)
        h = SlowDriver(); barrier = threading.Barrier(2)
        self.assertTrue(n.set_mode(h, 'perf'))
        h.events.clear()
        results = []
        def run(fn):
            barrier.wait()
            results.append(fn())
        a = threading.Thread(name='mode', target=run, args=(lambda: n.set_mode(h,'perf'),))
        b = threading.Thread(name='fan', target=run, args=(lambda: n.set_fan(h,'auto','perf'),))
        a.start(); b.start(); a.join(); b.join()
        self.assertEqual(results, [True, True])
        tags = [e[0] for e in h.events]
        self.assertEqual(sum(a != b for a,b in zip(tags,tags[1:])), 1)

    def test_concurrent_state_writes_are_atomic(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'state.json'
            def write(i): n.save_state({'i':i,'payload':str(i)*200}, path)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(write, range(40)))
            saved = json.loads(path.read_text()); self.assertEqual(saved['payload'], str(saved['i'])*200)
            self.assertEqual(list(Path(folder).glob('*.tmp')), [])
            n.save_state(n.default_state(), path); self.assertEqual(n.load_state(path)['last_state'],n.default_state()['last_state'])

    def test_failed_fx_packet_not_cached(self):
        h = RecordingDriver(fail_ex=0x2C)
        cols = [(1,2,3)]*5
        self.assertFalse(h.send_zones_fast(*cols, min_gap=0))
        h.fail_ex = None
        self.assertTrue(h.send_zones_fast(*cols, min_gap=0))
        self.assertEqual(len([e for e in h.events if e[0]=='ex']),2)


if __name__ == '__main__':
    unittest.main()
