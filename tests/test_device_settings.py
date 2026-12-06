"""Device settings contracts: pairing lifecycle, persistence and target isolation."""
import json
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
from contextlib import contextmanager

from carcomputer.bluetooth import Bluetooth, SPP, A2DP_SINK, address, describe, projection_reconnect_targets
from carcomputer.device_settings import DeviceSettings, failure, output_label
from carcomputer.console_host import ConsoleHost

MAC = "AA:BB:CC:DD:EE:FF"
SINK = "bluez_output.AA_BB_CC_DD_EE_FF.1"


class ProjectionPagingTests(unittest.TestCase):
    def state(self, devices, **config):
        return {'devices':devices,'config':{'autoConn':True,'wirelessAaEnabled':True,'wirelessCpEnabled':True,**config}}

    def test_obd_and_dual_service_radio_cannot_be_paged_as_phones(self):
        phone='11:22:33:44:55:66';radio='22:33:44:55:66:77'
        devices=[{'address':MAC,'serial':True}, {'address':radio,'audio':True,'serial':True},
                 {'address':phone,'phone':True,'audio':True}]
        state=self.state([{'id':MAC.lower(),'name':'ELM327'}, {'id':radio,'name':'My_Radiosat'},
                          {'id':phone,'protocol':'androidauto'}])
        self.assertEqual(projection_reconnect_targets(state,devices),
                         [[phone,'0000111f-0000-1000-8000-00805f9b34fb']])
        state['devices'][-1].update(status='active',session=1,lastTransport='usb')
        self.assertEqual(projection_reconnect_targets(state,devices),[])

    def test_configured_wireless_policy_other_phones_and_session_exclusion_are_preserved(self):
        phone='11:22:33:44:55:66';other='22:33:44:55:66:77'
        devices=[{'address':MAC,'serial':True}]
        listed=[{'id':MAC,'name':'ELM327'}, {'id':phone,'protocol':'carplay'},
                {'id':other,'name':'New phone'}, {'id':'usb:serial','protocol':'androidauto'}]
        expected=[[phone,'00000000-deca-fade-deca-deafdecacafe'],[other,None]]
        self.assertEqual(projection_reconnect_targets(self.state(listed),devices),expected)
        self.assertEqual(projection_reconnect_targets(self.state(listed,autoConn=False),devices),[])
        self.assertEqual(projection_reconnect_targets(self.state(listed,wirelessCpEnabled=False,wirelessAaEnabled=False),devices),[])
        listed[1]['session']=2
        self.assertEqual(projection_reconnect_targets(self.state(listed),devices),[[other,None]])

    def test_no_foreign_entry_or_unverified_policy_never_changes_paging(self):
        self.assertIsNone(projection_reconnect_targets(self.state([{'id':MAC,'protocol':'androidauto'}]),[{'address':MAC,'serial':True}]))
        self.assertIsNone(projection_reconnect_targets({'devices':[{'id':MAC,'name':'ELM'}]},[{'address':MAC,'serial':True}]))
        self.assertIsNone(projection_reconnect_targets(self.state([{'id':MAC,'name':'phone'}]),[{'address':MAC,'phone':True,'serial':True}]))
        for invalid in (None, [], {'devices':[], 'config':True}):
            self.assertIsNone(projection_reconnect_targets(invalid,[]))

    def test_cabled_phone_without_a_session_is_not_woken_and_known_phone_roles_win(self):
        phone='11:22:33:44:55:66';other='22:33:44:55:66:77'
        state=self.state([{'id':MAC,'name':'ELM327'}, {'id':phone,'protocol':'androidauto','lastTransport':'usb'},
                          {'id':other,'protocol':'androidauto'}])
        devices=[{'address':MAC,'serial':True}, {'address':other,'audio':True}]
        self.assertEqual(projection_reconnect_targets(state,devices,{phone.lower()}),
                         [[other,'0000111f-0000-1000-8000-00805f9b34fb']])


class FakeBluetooth:
    def __init__(self):
        self.devices = [{"address": MAC, "name": "ELM327", "paired": False, "connected": False,
                         "trusted": False, "serial": True, "audio": False, "phone": False, "path": "/device"}]
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def device(self, mac):
        return self.devices[0].copy()

    def status(self):
        return {"path": "/adapter", "powered": True, "devices": self.devices.copy()}

    def pair(self, mac, pin, purpose, stop):
        self.entered.set()
        self.release.wait(1)
        if stop.is_set():
            raise ValueError("Cancelled")
        self.devices[0]["paired"] = True
        return self.device(mac)

    def cancel(self):
        self.release.set()

    def close(self):
        pass

    def release_device(self, mac, purpose, forget=False):
        self.devices[0]['connected'] = False
        if forget:
            self.devices.clear()


class SettingsTests(unittest.TestCase):
    def test_hardware_filter_uses_verified_helper_socket_and_rejects_malformed_ack(self):
        state=ProjectionPagingTests().state([{'id':MAC,'name':'ELM327'}])
        self.settings.refresh_bluetooth()
        for reply, expected in ((b'{"ok":true}\n',True),(b'[]\n',False),(b'{"ok":false}\n',False),
                                (b'{"ok":true}',False),(b'x'*1025,False)):
            connection=MagicMock()
            connection.__enter__.return_value=connection
            connection.makefile.return_value=io.BytesIO(reply)
            with patch('carcomputer.device_settings.socket.socket',return_value=connection):
                self.assertIs(self.settings._protect_hardware_links(state),expected)
            connection.connect.assert_called_once_with('/tmp/cp-bt.sock')
            connection.sendall.assert_called_once_with(b'reconnect-targets []\n')

    def test_saved_usb_identity_excludes_only_the_physically_cabled_phone(self):
        phone='11:22:33:44:55:66';other='22:33:44:55:66:77'
        root=Path(self.directory.name)
        usb=root/'usb';usb.mkdir();(usb/'serial').write_text('USB-PHONE')
        registry=root/'.config/LIVI';registry.mkdir(parents=True)
        (registry/'devices.json').write_text(json.dumps([{'btMac':phone,'usbSerial':'USB-PHONE'},
            {'btMac':other,'usbSerial':'OTHER-PHONE'}]))
        with patch('carcomputer.device_settings.Path.home',return_value=root), \
             patch('carcomputer.device_settings.Path.glob',return_value=[usb/'serial']):
            self.assertEqual(self.settings._wired_projection_addresses(),{phone})
            (registry/'devices.json').write_text('{}')
            with self.assertRaises(ValueError):self.settings._wired_projection_addresses()

    def test_speaker_disable_persists_and_survives_output_changes(self):
        self.settings.state['audio'].update(default='alsa_output.platform-sound.HiFi__LineOut__sink')
        with patch('carcomputer.device_settings.command',return_value='Mono: Playback [on]') as cmd:
            self.settings.action('audio_speakers',{'enabled':False});self.finish()
            self.assertFalse(json.loads(self.path.read_text())['speakers_enabled'])
            self.assertEqual(json.loads(self.path.read_text())['gps_file'],'existing-gps')
            self.assertFalse(DeviceSettings(self.path).speakers_enabled)
            self.settings._analog_route('alsa_output.platform-sound.HiFi__LineOut__sink')
            self.assertEqual(cmd.call_args.args[-2:],('LO_RDAC','off'))
            self.settings._analog_route(SINK)
            self.assertEqual(cmd.call_args.args[-2:],('LO_RDAC','off'))
        with self.assertRaises(ValueError):self.settings.action('audio_speakers',{'enabled':1})
        with self.assertRaises(ValueError):self.settings.action('audio_speakers',{'enabled':False,'id':''})

    def test_failed_obd_retries_wait_for_projection_end_but_manual_reconnect_still_selects(self):
        self.pair();self.finish()
        self.settings.projection_active=True
        self.assertTrue(self.settings.obd_retry_allowed(False)) # Initial/user attempt.
        self.assertFalse(self.settings.obd_retry_allowed(True))
        self.assertIn('Tap Reconnect',self.settings.snapshot()['obd']['message'])
        revision=self.settings.selection()[2]
        self.settings.action('obd_reconnect',{});self.finish()
        self.assertGreater(self.settings.selection()[2],revision)
        self.assertTrue(self.settings.obd_retry_allowed(False))
        self.settings.projection_active=False
        self.assertTrue(self.settings.obd_retry_allowed(True))
        self.assertFalse(self.settings.snapshot()['obd']['retry_deferred'])

    def test_absent_receiver_is_not_paged_repeatedly_during_projection(self):
        self.settings.state['audio'].update(selected=SINK,selected_available=False)
        self.settings.state['bluetooth']['devices']=[{'address':MAC,'paired':True,'audio':True,'phone':False}]
        self.settings.projection_active=True
        with patch.object(self.settings,'action') as action:
            self.settings._retry_saved_audio()
            self.assertEqual(action.call_count,1)
            self.settings.next_audio_retry=0
            self.settings._retry_saved_audio()
            self.assertEqual(action.call_count,1)
            self.settings.projection_active=False;self.settings.next_audio_retry=0
            self.settings._retry_saved_audio()
            self.assertEqual(action.call_count,2)

    def test_analog_route_is_enforced_after_ucm_reenables_speaker_dac(self):
        headphones='alsa_output.platform-sound.HiFi__Headphones__sink'
        lineout='alsa_output.platform-sound.HiFi__LineOut__sink'
        with patch('carcomputer.device_settings.command',return_value='Mono: Playback [on]') as cmd:
            self.settings._analog_route(headphones)
            self.settings._analog_route(headphones)
            self.assertEqual(sum(c.args[-2:]==('LO_RDAC','off') for c in cmd.call_args_list),2)
        with patch('carcomputer.device_settings.command',return_value='Mono: Playback [off]') as cmd:
            self.settings._analog_route(SINK)
            self.assertEqual(cmd.call_count,1)
            self.settings._analog_route(lineout)
            self.assertEqual(cmd.call_args.args[-2:],('LO_RDAC','on'))
        self.assertIn('mono',output_label(lineout,''))
        self.assertIn('stereo',output_label(headphones,''))

    def test_selection_moves_existing_project_audio_and_preserves_other_app_streams(self):
        @contextmanager
        def connect(_):yield None,{}
        class IPC:
            pass
        ipc=IPC();ipc.connect=connect;ipc.action=lambda *args:None
        streams=[{'index':1,'properties':{'application.name':'livi-video'}},
                 {'index':2,'properties':{'application.process.binary':'WebKitWebProcess'}},
                 {'index':3,'properties':{'application.name':'unrelated-player'}}]
        def cmd(*args):return json.dumps(streams) if args[-1]=='sink-inputs' else ''
        with patch.object(self.settings,'_live_sink',return_value={'name':SINK,'description':'Car'}), patch.object(self.settings,'_analog_route'), patch('carcomputer.device_settings.ipc_client',return_value=ipc), patch('carcomputer.device_settings.command',side_effect=cmd) as command:
            self.settings._audio_select(SINK)
            moved=[c.args[2] for c in command.call_args_list if c.args[1]=='move-sink-input']
            self.assertEqual(moved,['1','2'])

    def test_output_selection_tolerates_replaced_or_already_routed_livi_stream(self):
        @contextmanager
        def connect(_):yield None,{}
        class IPC:pass
        ipc=IPC();ipc.connect=connect;ipc.action=lambda *args:None
        initial=[{'index':1,'sink':10,'properties':{'application.name':'livi-video'}}]
        for current in ([], [{'index':1,'sink':20}]):
            with self.subTest(current=current):
                reads=iter([initial,current])
                def cmd(*args):
                    if args[-1]=='sink-inputs':return json.dumps(next(reads))
                    if args[1]=='move-sink-input':raise OSError('Stream disappeared during route change')
                    return ''
                with patch.object(self.settings,'_live_sink',return_value={'name':SINK,'description':'Car','index':20}), patch.object(self.settings,'_analog_route'), patch('carcomputer.device_settings.ipc_client',return_value=ipc), patch('carcomputer.device_settings.command',side_effect=cmd):
                    self.settings._audio_select(SINK)
                self.assertNotIn(MAC,self.settings.audio_paused)

    def test_output_selection_still_reports_failure_for_a_live_unmoved_stream(self):
        @contextmanager
        def connect(_):yield None,{}
        class IPC:pass
        ipc=IPC();ipc.connect=connect;ipc.action=lambda *args:None
        stream=[{'index':1,'sink':10,'properties':{'application.name':'livi-video'}}]
        def cmd(*args):
            if args[-1]=='sink-inputs':return json.dumps(stream)
            if args[1]=='move-sink-input':raise OSError('Move failed')
            return ''
        with patch.object(self.settings,'_live_sink',return_value={'name':SINK,'description':'Car','index':20}), patch.object(self.settings,'_analog_route'), patch('carcomputer.device_settings.ipc_client',return_value=ipc), patch('carcomputer.device_settings.command',side_effect=cmd):
            with self.assertRaises(OSError):self.settings._audio_select(SINK)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "config.json"
        self.path.write_text(json.dumps({"obd_address": "", "obd_channel": 1, "gps_file": "existing-gps", "cloud_fields": ["rpm"]}))
        self.settings = DeviceSettings(self.path)
        self.settings.bluetooth = FakeBluetooth()
        self.settings.refresh_audio = lambda: None
        self.settings.refresh_bluetooth()

    def tearDown(self):
        if self.settings.worker:
            self.settings.worker.join(2)
        self.directory.cleanup()

    def finish(self):
        self.settings.worker.join(2)
        self.assertFalse(self.settings.worker.is_alive())
        return self.settings.snapshot()["job"]

    def pair(self):
        return self.settings.action("device_pair", {"address": MAC, "purpose": "obd", "pin": "1234"})

    def test_pair_is_async_and_persists_selection_without_pin_or_losing_other_settings(self):
        self.settings.bluetooth.release.clear()
        start = time.monotonic()
        job = self.pair()
        self.assertLess(time.monotonic() - start, .2)
        self.assertTrue(self.settings.bluetooth.entered.wait(.5))
        self.assertEqual(self.settings.snapshot()["job"]["id"], job["id"])
        self.assertEqual(self.settings.selection(), ("", 1, 0))
        with self.assertRaises(ValueError):
            self.settings.action("device_scan", {})
        self.settings.bluetooth.release.set()
        self.assertEqual(self.finish()["status"], "complete")
        config = json.loads(self.path.read_text())
        self.assertEqual(config["gps_file"], "existing-gps")
        self.assertEqual(config["cloud_fields"], ["rpm"])
        self.assertEqual(config["obd_address"], MAC)
        self.assertNotIn("1234", self.path.read_text())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.settings.selection(), (MAC, 1, 1))

    def test_cancel_and_stale_confirmation_cannot_select_adapter(self):
        self.settings.bluetooth.release.clear()
        job = self.pair()
        self.assertTrue(self.settings.bluetooth.entered.wait(.5))
        with self.assertRaises(ValueError):
            self.settings.action("device_confirm", {"id": "previous-job", "accepted": True})
        self.settings.action("device_cancel", {"id": job["id"]})
        self.assertEqual(self.finish()["status"], "cancelled")
        self.assertEqual(json.loads(self.path.read_text())["obd_address"], "")

    def test_unpaired_selection_fails_then_channel_and_reconnect_are_hot_changes(self):
        self.settings.action("obd_select", {"address": MAC, "channel": 1})
        self.assertEqual(self.finish()["status"], "error")
        self.pair()
        self.finish()
        self.settings.action("obd_select", {"address": MAC, "channel": 2})
        self.assertEqual(self.finish()["status"], "complete")
        self.assertEqual(self.settings.selection(), (MAC, 2, 2))
        self.settings.action("obd_reconnect", {})
        self.finish()
        self.assertEqual(self.settings.selection(), (MAC, 2, 3))

    def test_unknown_and_malformed_operations_never_start_a_worker(self):
        for op, payload in [
            ("shell", {"command": "whoami"}), ("device_scan", {"timeout": 1000}),
            ("device_pair", {"address": "$(id)", "purpose": "obd", "pin": "1234"}),
            ("device_pair", {"address": MAC, "purpose": "phone", "pin": "1234"}),
            ("device_pair", {"address": MAC, "purpose": "obd", "pin": "1234\n"}),
            ("obd_select", {"address": MAC, "channel": True}),
            ("obd_select", {"address": None, "channel": 1}),
            ("audio_select", {"id": "arbitrary-output"}),
            ("audio_volume", {"id": "", "volume": True}),
        ]:
            with self.subTest(op=op, payload=payload), self.assertRaises(ValueError):
                self.settings.action(op, payload)
        self.assertIsNone(self.settings.worker)

    def test_offline_audio_does_not_overwrite_working_livi_settings(self):
        self.settings.state["audio"]["outputs"] = [{"id": SINK, "name": "Receiver", "offline": True}]
        with patch("carcomputer.device_settings.command", return_value="[]"), patch("carcomputer.device_settings.ipc_client") as ipc:
            self.settings.action("audio_select", {"id": SINK})
            self.assertEqual(self.finish()["status"], "error")
            ipc.assert_not_called()

    def test_dummy_output_is_not_advertised_or_treated_as_playback(self):
        @contextmanager
        def connect(_):
            yield None, {'state': {'config': {}, 'system': {'audioSinks': [{'id':'auto_null','name':'Dummy Output'}]}}}
        class IPC:
            pass
        ipc = IPC();ipc.connect = connect
        def cmd(*args):
            return 'auto_null' if args[-1]=='get-default-sink' else '[{"name":"auto_null"}]'
        with patch('carcomputer.device_settings.ipc_client',return_value=ipc), patch('carcomputer.device_settings.command',side_effect=cmd):
            DeviceSettings.refresh_audio(self.settings)
            state = self.settings.snapshot()['audio']
            self.assertFalse(state['available'])
            self.assertFalse(state['selected_available'])
            self.assertEqual(state['outputs'], [])
            self.assertIn('No real audio output', state['error'])
            with self.assertRaises(ValueError):self.settings._live_sink('')

    def test_socket_boundary_only_allows_exact_payload_fields(self):
        host = ConsoleHost()
        host.devices = self.settings
        for request in [{"op": "device_scan", "payload": {}, "command": "extra"},
                        {"op": "snapshot", "payload": {}}, {"op": "device_scan"}, {"op": ["device_scan"]}]:
            with self.assertRaises(ValueError):
                host.handle(request)
        snapshot = host.handle({"op": "snapshot"})
        self.assertTrue(snapshot["settings"]["bluetooth"]["available"])
        self.assertNotIn("path", snapshot["settings"]["bluetooth"]["devices"][0])

    def test_audio_pair_requires_a_real_output_before_reporting_success(self):
        self.settings.bluetooth.devices[0].update(serial=False,audio=True)
        with patch.object(self.settings, '_wait_audio_output', side_effect=ValueError('No media output')), patch.object(self.settings, '_audio_select') as select:
            self.settings.action('device_pair', {'address':MAC,'purpose':'audio','pin':'0000'})
            self.assertEqual(self.finish()['status'],'error');select.assert_not_called()
        with patch.object(self.settings, '_wait_audio_output', return_value=SINK), patch.object(self.settings, '_audio_select') as select:
            self.settings.action('device_pair', {'address':MAC,'purpose':'audio','pin':'0000'})
            self.assertEqual(self.finish()['status'],'complete');select.assert_called_once_with(SINK)

    def test_failed_audio_connections_persist_bounded_evidence_without_pairing_pin(self):
        self.settings.bluetooth.devices[0].update(name='My_Radiosat',paired=True,audio=True,serial=True)
        self.settings.refresh_bluetooth()
        with patch.object(self.settings.bluetooth, 'pair', side_effect=RuntimeError('org.bluez.Error.Failed: br-connection-busy')):
            for _ in range(10):
                self.settings.action('device_pair',{'address':MAC,'purpose':'audio','pin':'928374'})
                self.assertEqual(self.finish()['status'],'error')
        path=self.settings.audio_attempt_path
        raw=path.read_text();events=json.loads(raw)['attempts']
        self.assertEqual(len(events),8)
        self.assertEqual(events[-1]['device']['name'],'My_Radiosat')
        self.assertTrue(events[-1]['device']['serial'])
        self.assertIn('br-connection-busy',events[-1]['error'])
        self.assertNotIn('928374',raw)
        self.assertEqual(path.stat().st_mode & 0o777,0o600)

    def test_saved_bluetooth_reconnect_is_scoped_to_user_selection_and_job_queue(self):
        self.settings.bluetooth.devices[0].update(paired=True,audio=True,serial=False)
        self.settings.refresh_bluetooth()
        self.settings.state['audio'].update(selected=SINK,selected_available=False)
        with patch.object(self.settings, 'action') as action:
            self.settings._retry_saved_audio()
            action.assert_called_once_with('device_pair',{'address':MAC,'pin':'0000','purpose':'audio'})
            self.settings._retry_saved_audio();self.assertEqual(action.call_count,1)
            self.settings.next_audio_retry=0;self.settings.state['audio']['selected']='alsa_output.speakers'
            self.settings._retry_saved_audio();self.assertEqual(action.call_count,1)

    def test_obd_disconnect_survives_restart_and_reconnect_keeps_pairing(self):
        self.pair();self.finish()
        self.settings.action('device_disconnect', {'address':MAC,'purpose':'obd'})
        self.assertEqual(self.finish()['status'],'complete')
        self.assertEqual(self.settings.snapshot()['obd']['address'], MAC)
        self.assertFalse(self.settings.snapshot()['obd']['enabled'])
        self.assertEqual(self.settings.selection()[0], '')
        self.assertTrue(self.settings.bluetooth.devices[0]['paired'])
        restored = DeviceSettings(self.path)
        self.assertEqual(restored.selection()[0], '')
        self.assertEqual(restored.snapshot()['obd']['address'], MAC)
        self.settings.obd_status(True, revision=0)
        self.assertFalse(self.settings.snapshot()['obd']['connected'])
        self.settings.action('obd_reconnect', {});self.finish()
        self.assertEqual(self.settings.selection()[0], MAC)

    def test_forget_obd_removes_pairing_and_saved_target_preserves_other_config(self):
        self.pair();self.finish()
        self.settings.action('device_forget', {'address':MAC,'purpose':'obd'})
        self.assertEqual(self.finish()['status'],'complete')
        config=json.loads(self.path.read_text())
        self.assertEqual(config['obd_address'], '')
        self.assertFalse(config['obd_enabled'])
        self.assertEqual(config['cloud_fields'], ['rpm'])
        self.assertEqual(self.settings.snapshot()['bluetooth']['devices'], [])

    def test_audio_disconnect_pauses_retries_and_falls_back_only_for_selected_receiver(self):
        self.settings.bluetooth.devices[0].update(serial=False,audio=True,paired=True,connected=True)
        self.settings.refresh_bluetooth();self.settings.state['audio'].update(selected=SINK,selected_available=True)
        wired='alsa_output.platform-sound.HiFi__LineOut__sink'
        with patch('carcomputer.device_settings.command',return_value=json.dumps([{'name':wired}])),patch.object(self.settings,'_audio_select') as select:
            self.settings.action('device_disconnect', {'address':MAC,'purpose':'audio'})
            self.assertEqual(self.finish()['status'],'complete');select.assert_called_once_with(wired)
        self.assertIn(MAC, DeviceSettings(self.path).audio_paused)
        self.assertTrue(self.settings.snapshot()['bluetooth']['devices'][0]['paired'])
        with patch.object(self.settings, 'action') as action:
            self.settings.next_audio_retry=0;self.settings.state['audio']['selected_available']=False
            self.settings._retry_saved_audio();action.assert_not_called()
        self.settings._pause_audio(MAC, False)
        with patch.object(self.settings,'action') as action:
            self.settings.next_audio_retry=0;self.settings._retry_saved_audio();action.assert_called_once()
        self.settings.state['audio']['selected']=wired
        with patch.object(self.settings,'_audio_select') as select:
            self.settings.action('device_forget', {'address':MAC,'purpose':'audio'})
            self.assertEqual(self.finish()['status'],'complete');select.assert_not_called()
        self.assertNotIn(MAC, self.settings.audio_paused)

    def test_disconnect_forget_reject_phones_wrong_roles_and_extra_fields(self):
        for payload in [{'address':MAC,'purpose':'phone'}, {'address':MAC,'purpose':'audio'},
                        {'address':'00:00:00:00:00:00','purpose':'obd'}, {'address':MAC,'purpose':'obd','force':True}]:
            for operation in ('device_disconnect','device_forget'):
                with self.assertRaises(ValueError):self.settings.action(operation,payload)
        self.settings.bluetooth.devices[0]['phone']=True;self.settings.refresh_bluetooth()
        with self.assertRaises(ValueError):self.settings.action('device_forget',{'address':MAC,'purpose':'obd'})
        self.assertIsNone(self.settings.worker)

    def test_release_failure_keeps_reconnect_paused_and_pairing_available(self):
        self.pair();self.finish()
        with patch.object(self.settings.bluetooth,'release_device',side_effect=RuntimeError('NotReady')):
            self.settings.action('device_forget',{'address':MAC,'purpose':'obd'})
            self.assertEqual(self.finish()['status'],'error')
        self.assertTrue(self.settings.bluetooth.devices[0]['paired'])
        self.assertEqual(self.settings.snapshot()['obd']['address'],MAC)
        self.assertEqual(self.settings.selection()[0],'')

    def test_audio_release_without_wired_output_disables_playback_and_clears_saved_sink(self):
        self.settings.state['audio'].update(selected=SINK,default=SINK)
        @contextmanager
        def connect(_):yield None, {}
        class IPC:
            pass
        ipc=IPC();ipc.connect=connect
        from unittest.mock import Mock
        ipc.action=Mock()
        with patch('carcomputer.device_settings.command',return_value='[]'),patch('carcomputer.device_settings.ipc_client',return_value=ipc):
            self.settings._release_audio_output(MAC)
        patch_sent=ipc.action.call_args.args[2]['patch']
        self.assertEqual(patch_sent['audioOutputDevice'],'')
        self.assertTrue(patch_sent['disableAudioOutput'])


class Invocation:
    def __init__(self):
        self.value, self.error = None, None

    def return_value(self, value):
        self.value = value

    def return_dbus_error(self, name, message):
        self.error = name


class Params:
    def __init__(self, values):
        self.values = values

    def unpack(self):
        return self.values


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = Bluetooth.__new__(Bluetooth)
        self.agent.lock = threading.RLock()
        self.agent.target = "/elm"
        self.agent.bluez_owner = ":1.1"
        self.agent.pin = "1234"
        self.agent.purpose = "obd"
        self.agent.pending = None
        self.prompts = []
        self.agent.prompt = self.prompts.append
        class GLib:
            @staticmethod
            def Variant(signature, values): return values
        self.agent.GLib = GLib

    def invoke(self, method, values, sender=":1.1"):
        invocation = Invocation()
        self.agent._agent(None, sender, None, None, method, Params(values), invocation)
        return invocation

    def test_pin_is_only_returned_to_bluez_for_the_explicit_target(self):
        self.assertEqual(self.invoke("RequestPinCode", ("/elm",)).value, ("1234",))
        self.assertIsNotNone(self.invoke("RequestPinCode", ("/phone",)).error)
        self.assertIsNotNone(self.invoke("RequestPinCode", ("/elm",), sender=":1.attacker").error)

    def test_confirmation_waits_for_user_and_service_authorization_is_scoped(self):
        result = self.invoke("RequestConfirmation", ("/elm", 123))
        self.assertIsNone(result.value)
        self.assertIsNone(result.error)
        self.assertEqual(self.prompts[-1], {"kind": "confirm", "code": "000123"})
        self.agent.confirm(False)
        self.assertIsNotNone(result.error)
        with self.assertRaises(ValueError): self.agent.confirm(True)
        self.assertIsNone(self.invoke("AuthorizeService", ("/elm", SPP)).error)
        self.assertIsNotNone(self.invoke("AuthorizeService", ("/elm", A2DP_SINK)).error)

    def test_capabilities_distinguish_phone_audio_source_from_audio_receiver(self):
        phone = describe("/phone", {"Address": MAC, "Icon": "phone", "UUIDs": ["0000110a-0000-1000-8000-00805f9b34fb"]})
        self.assertTrue(phone["phone"])
        self.assertFalse(phone["audio"])
        self.assertTrue(describe("/receiver", {"Address": MAC, "UUIDs": [A2DP_SINK]})["audio"])
        with self.assertRaises(ValueError): address("AA:BB:CC:DD:EE:FF;id")
        self.assertNotIn("sensitive", failure(RuntimeError("sensitive details")))

    def test_paired_audio_agent_stays_registered_through_profile_connect_and_never_becomes_default(self):
        class Reply:
            def unpack(self):return (':1.1',)
        class Bus:
            def call_sync(self,*args):return Reply()
        class Gio:
            class DBusCallFlags:NONE=0
        self.agent.bus=Bus();self.agent.Gio=Gio
        device={'path':'/receiver','paired':True,'phone':False,'low_energy':False,'audio':True,'serial':False}
        self.agent.device=lambda mac:device.copy()
        calls=[]
        def call(path,interface,method,*args,**kwargs):
            calls.append(method)
            if method=='ConnectProfile':
                self.assertEqual(self.agent.target,'/receiver')
                self.assertEqual(self.agent.purpose,'audio')
                self.assertNotIn('UnregisterAgent',calls)
        self.agent.call=call
        self.agent.pair(MAC,'0000','audio')
        self.assertEqual(calls,['RegisterAgent','Set','ConnectProfile','UnregisterAgent'])
        self.assertIsNone(self.agent.target)

    def test_busy_media_retry_resets_only_the_requested_remote_profile(self):
        calls=[]
        def call(path,interface,method,*args,**kwargs):
            calls.append((path,method,args))
            if len(calls)==1:raise RuntimeError('org.bluez.Error.InProgress')
        self.agent.call=call
        with patch('carcomputer.bluetooth.time.sleep'):
            self.agent.connect_audio({'path':'/receiver'})
        self.assertEqual([x[1] for x in calls],['ConnectProfile','DisconnectProfile','ConnectProfile'])
        self.assertTrue(all(x[0]=='/receiver' and x[2][-1]==(A2DP_SINK,) for x in calls))

    def test_radiosat_with_serial_service_recovers_after_profile_reset_fails(self):
        calls=[]
        connects=0
        def call(path,interface,method,*args,**kwargs):
            nonlocal connects
            calls.append((path,method,args))
            if method=='ConnectProfile':
                connects+=1
                if connects<3:raise RuntimeError('org.bluez.Error.Failed: br-connection-busy')
        self.agent.call=call
        with patch('carcomputer.bluetooth.time.sleep'):
            self.agent.connect_audio({'path':'/receiver','audio':True,'phone':False,'serial':True})
        self.assertEqual([x[1] for x in calls],['ConnectProfile','DisconnectProfile','ConnectProfile','Disconnect','ConnectProfile'])
        self.assertTrue(all(x[0]=='/receiver' for x in calls))
        self.assertTrue(all(x[2][-1]==(A2DP_SINK,) for x in calls if x[1]=='ConnectProfile'))

    def test_receiver_timeout_recovery_is_bounded_and_never_forgets_pairing(self):
        calls=[]
        def call(path,interface,method,*args,**kwargs):
            calls.append(method)
            if method=='ConnectProfile':raise RuntimeError('Timeout was reached')
        self.agent.call=call
        with patch('carcomputer.bluetooth.time.sleep'):
            with self.assertRaises(RuntimeError):
                self.agent.connect_audio({'path':'/receiver','audio':True,'phone':False,'serial':False})
        self.assertEqual(calls,['ConnectProfile','DisconnectProfile','ConnectProfile','Disconnect','ConnectProfile'])

    def test_receiver_link_reset_never_applies_to_phone_or_serial_adapter(self):
        for flags in ({'audio':True,'phone':True,'serial':False}, {'audio':False,'phone':False,'serial':True}):
            calls=[]
            def call(path,interface,method,*args,**kwargs):
                calls.append(method)
                if method=='ConnectProfile':raise RuntimeError('br-connection-busy')
            self.agent.call=call
            with patch('carcomputer.bluetooth.time.sleep'):
                with self.assertRaises(RuntimeError):self.agent.connect_audio({'path':'/other',**flags})
            self.assertNotIn('Disconnect',calls)

    def test_unreachable_receiver_is_not_reset_or_retried(self):
        calls=[]
        def call(path,interface,method,*args,**kwargs):
            calls.append(method)
            raise RuntimeError('Host is down')
        self.agent.call=call
        with self.assertRaises(RuntimeError):
            self.agent.connect_audio({'path':'/receiver','audio':True,'phone':False,'serial':False})
        self.assertEqual(calls,['ConnectProfile'])

    def test_release_device_targets_only_obd_or_receiver_and_removes_from_its_adapter(self):
        device={'path':'/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF','phone':False,'low_energy':False,'audio':True,'serial':False,'connected':True}
        self.agent.device=lambda mac:device.copy()
        calls=[];self.agent.call=lambda *args,**kwargs:calls.append(args)
        self.agent.release_device(MAC,'audio')
        self.assertEqual(calls[-1][2:],('DisconnectProfile','(s)',(A2DP_SINK,)))
        self.agent.release_device(MAC,'audio',True)
        self.assertEqual(calls[-1],('/org/bluez/hci1','org.bluez.Adapter1','RemoveDevice','(o)',(device['path'],)))
        with self.assertRaises(ValueError):self.agent.release_device(MAC,'obd',True)
        device.update(audio=False,serial=True)
        self.agent.release_device(MAC,'obd')
        self.assertEqual(calls[-1][2: ],('Disconnect',))
        device['phone']=True
        with self.assertRaises(ValueError):self.agent.release_device(MAC,'obd',True)


if __name__ == "__main__":
    unittest.main()
