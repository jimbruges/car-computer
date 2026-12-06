"""AVRCP state correctness, active-phone isolation and helper restart recovery."""
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('playback_status', SCRIPTS / 'bluetooth-playback-status.py')
playback = importlib.util.module_from_spec(spec)
spec.loader.exec_module(playback)

MAC = 'AA:BB:CC:DD:EE:01'
DEVICE = '/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01'
PLAYER = DEVICE + '/player0'
OTHER = '/org/bluez/hci0/dev_AA_BB_CC_DD_EE_02'


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.state = {'sessions': {'active': 'androidauto'},
                      'devices': [{'id': 'androidauto:' + MAC, 'protocol': 'androidauto', 'status': 'active'}],
                      'nowPlaying': {'playing': True}}
        self.objects = {
            DEVICE: {playback.DEVICE: {'Address': MAC, 'Connected': True},
                     playback.CONTROL: {'Player': PLAYER}},
            PLAYER: {playback.PLAYER: {'Device': DEVICE, 'Status': 'paused'}},
            OTHER: {playback.DEVICE: {'Address': 'AA:BB:CC:DD:EE:02', 'Connected': True}},
            OTHER + '/player0': {playback.PLAYER: {'Device': OTHER, 'Status': 'playing'}}}

    def test_bluez_fallback_reads_paused_phone(self):
        self.assertEqual(playback.active_player(self.state, self.objects), (PLAYER, 'paused'))

    def test_aa_status_wins_when_phone_avrcp_stays_playing(self):
        self.state['nowPlaying']['playing'] = False
        self.objects[PLAYER][playback.PLAYER]['Status'] = 'playing'
        source, status = playback.active_source(self.state, self.objects)
        self.assertTrue(source.startswith('androidauto:'))
        self.assertEqual(status, 'paused')
        self.state['nowPlaying']['playing'] = True
        self.assertEqual(playback.active_source(self.state, self.objects), (source, 'playing'))

    def test_known_aa_status_does_not_require_a_bluetooth_player(self):
        self.state['nowPlaying']['playing'] = False
        source, status = playback.active_source(self.state, {})
        self.assertTrue(source.startswith('androidauto:'))
        self.assertEqual(status, 'paused')

    def test_missing_aa_status_falls_back_to_selected_phone_only(self):
        for playing in (None, 'false', 0):
            self.state['nowPlaying']['playing'] = playing
            self.assertEqual(playback.active_source(self.state, self.objects), (PLAYER, 'paused'))
        self.objects[DEVICE][playback.DEVICE]['Connected'] = False
        self.assertEqual(playback.active_source(self.state, self.objects), (None, None))

    def test_stale_aa_status_is_ignored_without_a_unique_active_phone(self):
        self.state['sessions']['active'] = None
        self.assertEqual(playback.active_source(self.state, self.objects), (None, None))
        self.state['sessions']['active'] = 'androidauto'
        self.state['devices'] *= 2
        self.assertEqual(playback.active_source(self.state, self.objects), (None, None))

    def test_inactive_projection_does_not_publish_another_phones_status(self):
        self.state['sessions']['active'] = None
        self.assertEqual(playback.active_player(self.state, self.objects), (None, None))

    def test_disconnected_phone_does_not_fall_back_to_another_connected_player(self):
        self.objects[DEVICE][playback.DEVICE]['Connected'] = False
        self.assertEqual(playback.active_player(self.state, self.objects), (None, None))

    def test_ambiguous_active_session_or_identifier_is_not_guessed(self):
        self.state['devices'] *= 2
        self.assertEqual(playback.active_player(self.state, self.objects), (None, None))
        self.state['devices'] = self.state['devices'][:1]
        for identifier in (None, 'usb-serial-only', MAC + ' AA:BB:CC:DD:EE:02'):
            self.state['devices'][0]['id'] = identifier
            self.assertEqual(playback.active_player(self.state, self.objects), (None, None))

    def test_addressed_player_wins_and_stale_addressed_player_is_not_replaced(self):
        second = DEVICE + '/player1'
        self.objects[second] = {playback.PLAYER: {'Device': DEVICE, 'Status': 'playing'}}
        self.objects[DEVICE][playback.CONTROL]['Player'] = second
        self.assertEqual(playback.active_player(self.state, self.objects), (second, 'playing'))
        self.objects[DEVICE][playback.CONTROL]['Player'] = DEVICE + '/missing'
        self.assertEqual(playback.active_player(self.state, self.objects), (None, None))

    def test_old_phone_with_one_player_needs_no_addressed_player_property(self):
        self.objects[DEVICE].pop(playback.CONTROL)
        self.assertEqual(playback.active_player(self.state, self.objects), (PLAYER, 'paused'))

    def test_unknown_status_is_not_reported_as_playing_or_paused(self):
        self.objects[PLAYER][playback.PLAYER]['Status'] = 'error'
        self.assertEqual(playback.active_player(self.state, self.objects), (PLAYER, None))


class SynchronizerTests(unittest.TestCase):
    def setUp(self):
        class Publisher:
            def __init__(self): self.states = []; self.fail = False
            def publish(self, status):
                if self.fail: raise OSError('helper unavailable')
                self.states.append(status)
        self.publisher = Publisher()
        self.sync = playback.Synchronizer(self.publisher)

    def test_status_signals_update_only_the_selected_phone(self):
        self.sync.update(PLAYER, 'playing')
        self.sync.changed(OTHER + '/player0', playback.PLAYER, {'Status': 'paused'})
        self.sync.changed(PLAYER, 'wrong.interface', {'Status': 'paused'})
        self.sync.changed(PLAYER, playback.PLAYER, {'Status': 'paused'})
        self.sync.changed(PLAYER, playback.PLAYER, {'Status': 'playing'})
        self.assertEqual(self.publisher.states, ['playing', 'paused', 'playing'])

    def test_bluez_signal_cannot_override_authoritative_aa_status(self):
        self.sync.update('androidauto:' + MAC, 'paused')
        self.sync.changed(PLAYER, playback.PLAYER, {'Status': 'playing'})
        self.assertEqual(self.publisher.states, ['paused'])

    def test_projection_disconnect_clears_status_and_rejects_old_phone_signals(self):
        self.sync.update(PLAYER, 'paused')
        self.sync.update(None, None)
        self.sync.changed(PLAYER, playback.PLAYER, {'Status': 'playing'})
        self.sync.update(None, None)
        self.assertEqual(self.publisher.states, ['paused', 'stopped'])

    def test_failed_disconnect_update_retries_after_helper_recovers(self):
        self.sync.update(PLAYER, 'paused')
        self.publisher.fail = True
        with self.assertRaises(OSError): self.sync.update(None, None)
        self.publisher.fail = False
        self.sync.update(None, None)
        self.assertEqual(self.publisher.states, ['paused', 'stopped'])


class ReplyServer:
    def __init__(self, path, replies):
        self.path, self.replies = path, iter(replies)
        self.messages = []
        self.errors = []
        self.stop = threading.Event()
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.socket.bind(str(path)); self.socket.listen(4); self.socket.settimeout(.1)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try: connection, _ = self.socket.accept()
            except socket.timeout: continue
            except OSError: return
            try:
                with connection:
                    connection.settimeout(1)
                    with connection.makefile('rb') as stream:
                        self.messages.append(stream.readline(1025))
                    connection.sendall(next(self.replies))
            except Exception as error: self.errors.append(error)

    def close(self):
        self.stop.set(); self.socket.close(); self.thread.join(timeout=2)


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'helper.sock'

    def server(self, replies):
        server = ReplyServer(self.path, replies)
        self.addCleanup(server.close)
        return server

    def test_only_fixed_status_commands_are_sent_and_duplicates_are_suppressed(self):
        server = self.server([b'{"ok":true}\n'] * 2)
        publisher = playback.Publisher(self.path)
        self.assertTrue(publisher.publish('paused'))
        self.assertFalse(publisher.publish('paused'))
        self.assertTrue(publisher.publish('playing'))
        with self.assertRaises(ValueError): publisher.publish('paused\nremove phone')
        self.assertEqual(server.messages, [b'playback-status paused\n', b'playback-status playing\n'])
        self.assertEqual(server.errors, [])

    def test_rejected_reply_does_not_suppress_the_next_attempt(self):
        server = self.server([b'{"ok":false,"error":"private content"}\n', b'{"ok":true}\n'])
        publisher = playback.Publisher(self.path)
        with self.assertRaisesRegex(RuntimeError, '^LIVI helper rejected playback status$'):
            publisher.publish('paused')
        self.assertTrue(publisher.publish('paused'))
        self.assertEqual(len(server.messages), 2)

    def test_same_status_is_reapplied_when_helper_socket_is_replaced(self):
        first = self.server([b'{"ok":true}\n'])
        publisher = playback.Publisher(self.path)
        self.assertTrue(publisher.publish('paused'))
        self.path.unlink()
        second = self.server([b'{"ok":true}\n'])
        self.assertTrue(publisher.publish('paused'))
        self.assertEqual(first.messages, [b'playback-status paused\n'])
        self.assertEqual(second.messages, [b'playback-status paused\n'])


if __name__ == '__main__':
    unittest.main()
