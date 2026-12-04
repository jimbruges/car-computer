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
from carcomputer.device_settings import DeviceSettings, failure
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


class SettingsTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
