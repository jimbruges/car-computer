"""Device settings contracts: pairing lifecycle, persistence and target isolation."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from contextlib import contextmanager

from carcomputer.bluetooth import Bluetooth, SPP, A2DP_SINK, address, describe
from carcomputer.device_settings import DeviceSettings, failure, output_label
from carcomputer.console_host import ConsoleHost

MAC = "AA:BB:CC:DD:EE:FF"
SINK = "bluez_output.AA_BB_CC_DD_EE_FF.1"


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
