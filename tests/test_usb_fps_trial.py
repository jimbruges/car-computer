"""The USB comparison restores its baseline and retries failed restoration."""
from contextlib import contextmanager
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
spec=importlib.util.spec_from_file_location('usb_fps_trial',ROOT/'scripts/usb-fps-trial.py')
trial=importlib.util.module_from_spec(spec);spec.loader.exec_module(trial)


class RestoreTests(unittest.TestCase):
    def run_restore(self, current, error=None):
        @contextmanager
        def connect(_):yield None,{'state':{'config':{'projectionFps':current}}}
        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)/'trial.json';state.write_text(json.dumps({'previous':30}))
            with patch.object(trial,'STATE',state),patch.object(trial,'connect',connect),patch.object(trial,'set_fps',side_effect=error) as set_fps:
                if error:
                    with self.assertRaises(type(error)):trial.restore()
                    self.assertTrue(state.exists())
                else:
                    trial.restore();self.assertFalse(state.exists())
                return set_fps.call_args_list

    def test_restores_previous_rate(self):
        calls=self.run_restore(60)
        self.assertEqual(calls[0].args,(30,))

    def test_preserves_a_rate_already_changed_by_the_user(self):
        self.assertFalse(self.run_restore(30))

    def test_failed_restore_retains_baseline_for_the_timer_service_retry(self):
        self.run_restore(60,OSError('Disconnected'))


if __name__=='__main__':unittest.main()
