"""Projection CPU policy restores defaults without changing thermal/clock limits."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('projection_performance',ROOT/'scripts/projection-performance.py')
performance=importlib.util.module_from_spec(spec);spec.loader.exec_module(performance)


class GovernorTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)
        self.compatible=self.root/'sys/firmware/devicetree/base/sound/compatible'
        self.compatible.parent.mkdir(parents=True);self.compatible.write_bytes(b'qcom,qrb2210-sndcard\0')
        self.policy=self.root/'sys/devices/system/cpu/cpufreq/policy0'
        self.policy.mkdir(parents=True)
        (self.policy/'scaling_available_governors').write_text('performance powersave schedutil')
        (self.policy/'scaling_governor').write_text('schedutil')
        (self.policy/'scaling_max_freq').write_text('2016000')

    def test_repeated_start_keeps_original_governor_and_stop_restores_it(self):
        performance.governors(self.root);performance.governors(self.root)
        self.assertEqual((self.policy/'scaling_governor').read_text(),'performance')
        self.assertEqual((self.policy/'scaling_max_freq').read_text(),'2016000')
        performance.governors(self.root,restore=True)
        self.assertEqual((self.policy/'scaling_governor').read_text(),'schedutil')
        self.assertFalse((self.root/'run/unoq-projection-cpu.json').exists())
        performance.governors(self.root,restore=True)

    def test_stop_preserves_an_explicit_governor_change(self):
        performance.governors(self.root)
        (self.policy/'scaling_governor').write_text('powersave')
        performance.governors(self.root,restore=True)
        self.assertEqual((self.policy/'scaling_governor').read_text(),'powersave')

    def test_unrelated_board_or_unsupported_governor_never_changes_policy(self):
        self.compatible.write_bytes(b'unrelated\0')
        with self.assertRaises(ValueError): performance.governors(self.root)
        self.assertEqual((self.policy/'scaling_governor').read_text(),'schedutil')
        self.compatible.write_bytes(b'qcom,qrb2210-sndcard\0')
        (self.policy/'scaling_available_governors').write_text('schedutil')
        with self.assertRaises(ValueError): performance.governors(self.root)
        self.assertFalse((self.root/'run/unoq-projection-cpu.json').exists())
