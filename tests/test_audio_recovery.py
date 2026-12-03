"""Board DSP recovery skips healthy cards and cannot touch unrelated hardware."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('audio_recovery', ROOT/'scripts/recover-audio.py')
audio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audio)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        for name, text in {'sys/firmware/devicetree/base/sound/compatible':'qcom,qrb2210-sndcard\0',
                           'proc/asound/cards':'--- no soundcards ---',
                           'sys/class/remoteproc/remoteproc1/name':'adsp',
                           'sys/class/remoteproc/remoteproc1/state':'running'}.items():
            path = self.root/name;path.parent.mkdir(parents=True, exist_ok=True);path.write_text(text)
        self.state = self.root/'sys/class/remoteproc/remoteproc1/state'
        self.cards = self.root/'proc/asound/cards'

    def tearDown(self):
        self.directory.cleanup()

    def test_existing_card_and_normal_boot_registration_never_reset_dsp(self):
        self.cards.write_text('0 [ArduinoImolaHPH]')
        self.assertFalse(audio.recover(self.root, sleep=lambda _: self.fail('Must not wait')))
        self.cards.write_text('--- no soundcards ---')
        def boot(_):
            self.assertEqual(self.state.read_text(), 'running')
            self.cards.write_text('0 [ArduinoImolaHPH]')
        self.assertFalse(audio.recover(self.root, wait=1, sleep=boot))
        self.assertEqual(self.state.read_text(), 'running')

    def test_missing_card_restarts_only_audio_and_waits_for_registration(self):
        calls = []
        def kernel(_):
            calls.append(self.state.read_text())
            if self.state.read_text() == 'start':
                self.state.write_text('running');self.cards.write_text('0 [ArduinoImolaHPH]')
        self.assertTrue(audio.recover(self.root, sleep=kernel))
        self.assertEqual(calls, ['stop', 'start'])
        self.assertEqual(self.state.read_text(), 'running')

    def test_unrelated_hardware_or_stopped_dsp_is_rejected(self):
        compatible = self.root/'sys/firmware/devicetree/base/sound/compatible'
        compatible.write_text('unrelated-soundcard')
        with self.assertRaises(ValueError):audio.recover(self.root)
        self.assertEqual(self.state.read_text(), 'running')
        compatible.write_text('qcom,qrb2210-sndcard\0')
        self.state.write_text('offline')
        with self.assertRaises(ValueError):audio.recover(self.root)
        self.assertEqual(self.state.read_text(), 'offline')

    def test_failed_stop_wait_still_starts_dsp(self):
        def interrupted(_):raise OSError('interrupted')
        with self.assertRaises(OSError):audio.recover(self.root, sleep=interrupted)
        self.assertEqual(self.state.read_text(), 'start')
