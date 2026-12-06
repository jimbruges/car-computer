"""USB drive evidence distinguishes device loss from ordinary AOAP setup."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('wired_probe',
    Path(__file__).resolve().parents[1]/'scripts/probe-wired-projection.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class WiredProbeTests(unittest.TestCase):
    def test_native_usb_session_and_reset_failures_are_counted_without_ids(self):
        lines = ['[helper] [aa-session] usb:PRIVATE_PHONE: closed (write: broken pipe)',
                 '[helper] [aa-session] usb:PRIVATE_PHONE: closed (phone unplugged)',
                 '[helper!] [aa-usb] usb:PRIVATE_PHONE: reset: device disconnected (errno 19)',
                 '[helper!] [aa-usb] usb:PRIVATE_PHONE: aoap: timed out']
        counts = probe.usb_incidents(lines)
        self.assertEqual(counts, {'session_closed': 2, 'phone_unplugged': 1, 'broken_pipe': 1,
                                 'reset_failed': 1, 'device_lost': 1, 'accessory_setup_failed': 1})
        self.assertNotIn('PRIVATE_PHONE', json.dumps(counts))
        self.assertEqual(probe.accessory_progress(lines)['tail_counts']['error'], 2)

    def test_wireless_closures_and_normal_usb_enumeration_are_not_device_loss(self):
        lines = ['[aa-session] AA:BB:CC:DD:EE:FF: closed (write: broken pipe)',
                 '[aa-usb] usb:PHONE: phone candidate 18d1:4ee1, switching to accessory mode',
                 '[aa-usb] usb:PHONE: accessory mode requested',
                 '[aa-usb] usb:PHONE: accessory up, session socket /tmp/aa-session-1.sock',
                 '[aa-usb] usb:PHONE: unplugged, no longer parked']
        self.assertFalse(any(probe.usb_incidents(lines).values()))
        progress = probe.accessory_progress(lines)
        self.assertEqual(progress['latest_phase'], 'accessory')
        self.assertEqual(progress['tail_counts']['error'], 0)

    def test_rotated_incident_evidence_is_retained_after_clean_current_session(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'LIVI.1.log').write_text('[aa-usb] usb:PRIVATE_PHONE: reset: device disconnected (errno 19)\n')
            (root/'LIVI.log').write_text('[aa-usb] usb:PRIVATE_PHONE: accessory up\n')
            history = probe.log_history(root)
            self.assertEqual(len(history), 2)
            self.assertEqual(history[0]['incidents']['device_lost'], 1)
            self.assertEqual(history[1]['incidents']['device_lost'], 0)
            self.assertNotIn('PRIVATE_PHONE', json.dumps(history))

    def test_history_reads_only_bounded_tails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'LIVI.log').write_text('[aa-usb] usb:PHONE: reset: device disconnected (errno 19)\n'
                                       + 'normal log line\n'*10000)
            self.assertEqual(probe.log_history(root)[0]['incidents']['device_lost'], 0)
