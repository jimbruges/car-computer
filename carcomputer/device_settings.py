"""Explicit, asynchronous device settings behind the console's private socket."""
import copy
import importlib.util
import json
import logging
import math
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading
import time
import uuid
import wave
import struct

from .bluetooth import Bluetooth, address, projection_reconnect_targets
from .state import atomic_json


def ipc_client():
    spec = importlib.util.spec_from_file_location("vehicle_settings_ipc", Path(__file__).resolve().parents[1] / "scripts/livi_ipc.py")
    ipc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ipc)
    return ipc


def command(*args):
    # Arguments come from explicit operations and discovered device IDs, never a shell.
    result = subprocess.run(args, capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise OSError("Audio service rejected the operation")
    return result.stdout


def output_label(identifier, fallback):
    if identifier == 'alsa_output.platform-sound.HiFi__LineOut__sink':
        return 'Display speakers · Lineout (mono)'
    if identifier == 'alsa_output.platform-sound.HiFi__Headphones__sink':
        return 'Aux / headphones · stereo jack'
    return fallback


def failure(error):
    if isinstance(error, ValueError):
        return str(error)
    if isinstance(error, ImportError):
        return "Install python3-gi on the UNO Q to enable Bluetooth settings."
    text = str(error)
    for code, message in {
        'Host is down': 'The receiver is unreachable. Power the stereo on, select Bluetooth media and check range.',
        'Function not implemented': 'The stereo rejected media setup. Select the UNO Q as its Bluetooth music player and disconnect another phone; pairing can remain saved.',
        'ConnectionAttemptFailed': 'Media connection failed. Select the UNO Q on the stereo, disconnect another phone and retry.',
        'br-connection': 'Bluetooth media connection failed. Select the UNO Q as the stereo’s music player, disconnect another phone and retry.',
        "AuthenticationFailed": "Pairing failed. Check the PIN (try 1234 or 0000) and retry.",
        "AuthenticationRejected": "Pairing declined. Put the device in pairing mode and retry.",
        "AuthenticationCanceled": "Pairing cancelled.",
        "AuthenticationTimeout": "Pairing timed out. Check power, range and pairing mode.",
        "NotReady": "Bluetooth is not ready. Check the adapter is powered on.",
        "NotAuthorized": "Bluetooth access denied. Check the UNO Q user's BlueZ permissions.",
        "AccessDenied": "Bluetooth access denied. Check the UNO Q user's BlueZ permissions.",
        "NotAvailable": "Audio profile unavailable. Check that the receiver supports A2DP media playback.",
        "InProgress": "The device is busy pairing or connecting. Wait and try again.",
    }.items():
        if code in text:
            return message
    return "Device operation failed. Check power, pairing mode and range; close other apps using the device."


class DeviceSettings:
    OPERATIONS = {"device_scan", "device_pair", "device_confirm", "device_cancel",
                  'device_disconnect', 'device_forget',
                  "obd_select", "obd_reconnect", "audio_select", "audio_volume", "audio_test", "audio_speakers"}

    def __init__(self, config_path, bluetooth_factory=Bluetooth):
        self.path = Path(config_path).expanduser()
        config = json.loads(self.path.read_text())
        self.audio_attempt_path = Path(config.get('state_dir', self.path.parent)).expanduser() / 'bluetooth-audio/connection-attempts.json'
        self.lock = threading.RLock()
        self.config_lock = threading.Lock()
        self.stop = threading.Event()
        self.cancelled = threading.Event()
        self.revision = 0
        self.next_audio_retry = 0
        self.audio_retry_attempted = set()
        self.hardware_links_protected = False
        self.projection_active = False
        self.last_analog_route = None
        self.speakers_enabled = config.get('speakers_enabled', True) is True
        self.bluetooth = None
        self.factory = bluetooth_factory
        self.obd_address = config.get("obd_address", "")
        self.obd_channel = config.get("obd_channel", 1)
        self.obd_enabled = bool(config.get('obd_enabled', bool(self.obd_address)))
        self.audio_paused = set(config.get('bluetooth_audio_paused', []))
        self.state = {
            "available": True, "bluetooth": {"available": False, "devices": [], "error": "Checking Bluetooth…"},
            "obd": {"address": self.obd_address, "channel": self.obd_channel, "enabled": self.obd_enabled, "connected": False,
                    "message": "OBD disconnected · automatic reconnect paused" if self.obd_address and not self.obd_enabled else "Waiting for OBD connection" if self.obd_address else "No OBD adapter selected"},
            "audio": {"available": False, "outputs": [], "selected": "", "error": "Checking audio…",
                      "speakers_enabled": self.speakers_enabled, "speakers_active": False},
            "job": {"status": "idle", "prompt": None},
        }
        self.worker = None
        self.monitor = threading.Thread(target=self._monitor, daemon=True, name="vehicle-device-settings")

    def start(self):
        self.monitor.start()

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.state)

    def selection(self):
        with self.lock:
            return self.obd_address if self.obd_enabled else '', self.obd_channel, self.revision

    def obd_retry_allowed(self, failed):
        with self.lock:
            deferred = bool(failed and self.projection_active)
            self.state['obd']['retry_deferred'] = deferred
            if deferred:
                self.state['obd']['message'] = 'OBD unavailable · automatic retries paused during phone projection. Tap Reconnect when the adapter is powered.'
            return not deferred

    def obd_status(self, connected, message=None, revision=None):
        with self.lock:
            if revision is not None and revision != self.revision:
                return
            if not self.obd_enabled and self.obd_address:
                connected, message = False, 'OBD disconnected · automatic reconnect paused'
            self.state["obd"].update(connected=connected, message=message or
                ("Connected to the vehicle" if connected else "Connecting to adapter; check power and ignition" if self.obd_address else "No OBD adapter selected"))

    def _prompt(self, value):
        with self.lock:
            self.state["job"]["prompt"] = value

    def _monitor(self):
        while not self.stop.is_set():
            if self.bluetooth is None:
                try:
                    self.bluetooth = self.factory(self._prompt)
                except Exception as error:
                    with self.lock:
                        self.state["bluetooth"].update(available=False, error=failure(error))
            self.refresh_bluetooth()
            self.refresh_audio()
            self._retry_saved_audio()
            self.stop.wait(2)

    def _retry_saved_audio(self):
        """Reconnect only the user's saved Bluetooth output, using the same job queue."""
        if time.monotonic() < self.next_audio_retry or self.stop.is_set():
            return
        self.next_audio_retry = time.monotonic()+30
        with self.lock:
            audio = self.state['audio']
            selected = audio.get('selected', '')
            match = re.fullmatch(r'bluez_output\.((?:[0-9A-Fa-f]{2}_){5}[0-9A-Fa-f]{2})\..+', selected)
            if not match or audio.get('selected_available') or self.state['job']['status'] == 'running':
                return
            mac = match[1].replace('_', ':').upper()
            if mac in self.audio_paused:
                return
            if self.projection_active and mac in self.audio_retry_attempted:
                return
            device = next((d for d in self.state['bluetooth'].get('devices', []) if d['address'] == mac), None)
        if device and device['paired'] and device['audio'] and not device['phone']:
            try:
                self.action('device_pair', {'address': mac, 'pin': '0000', 'purpose': 'audio'})
                with self.lock: self.audio_retry_attempted.add(mac)
            except ValueError:
                pass # A user operation may have claimed the queue since the check.

    def refresh_bluetooth(self):
        if self.bluetooth is None:
            return
        try:
            result = self.bluetooth.status()
            public = {k: v for k, v in result.items() if k != "path"}
            public["devices"] = [{k: v for k, v in d.items() if k != "path"} for d in result["devices"]]
            public.update(available=True, error=None)
            with self.lock:
                for device in public['devices']:
                    device['audio_paused'] = device['address'] in self.audio_paused
                self.state["bluetooth"] = public
        except Exception as error:
            with self.lock:
                self.state["bluetooth"].update(available=False, error=failure(error))

    def refresh_audio(self):
        try:
            ipc = ipc_client()
            with ipc.connect("Vehicle Console audio status") as (_, welcome):
                config = welcome["state"]["config"]
                with self.lock:
                    self.projection_active = (welcome['state'].get('sessions') or {}).get('video') is True
                selected = config.get("audioOutputDevice") or ""
                outputs = [{"id": d["id"], "name": d["name"], "offline": bool(d.get("offline"))}
                           for d in welcome["state"].get("system", {}).get("audioSinks", []) if d["id"] != 'auto_null'][:64]
                disabled = bool(config.get("disableAudioOutput"))
                projection_state = welcome['state']
            self._protect_hardware_links(projection_state)
            live = json.loads(command("pactl", "-f", "json", "list", "sinks"))
            default = command("pactl", "get-default-sink").strip()
            by_id = {s["name"]: s for s in live if s["name"] != 'auto_null'}
            # PipeWire may publish the new receiver before LIVI's sink list updates.
            known = {o['id'] for o in outputs}
            outputs.extend({'id': s['name'], 'name': s.get('description', s['name']), 'offline': False}
                           for s in by_id.values() if s['name'] not in known)
            for output in outputs:
                output["offline"] = output["id"] not in by_id
                output['name'] = output_label(output['id'], output['name'])
            target = by_id.get(selected or default)
            # An offline Bluetooth selection must not fall back to speakers.
            self._analog_route(selected or default, disabled=disabled)
            volume = None
            if target and target.get("volume"):
                volume = round(sum(c["value"] for c in target["volume"].values()) / len(target["volume"]) / 65536 * 100)
            result = {"available": bool(by_id), "outputs": outputs, "selected": selected, "default": default,
                      "volume": volume, "muted": bool(target and target.get("mute")), "disabled": disabled,
                      "error": None if by_id else "No real audio output detected. Check board audio or connect a Bluetooth receiver.", "selected_available": target is not None}
            with self.lock:
                result.update(speakers_enabled=self.speakers_enabled,
                              speakers_active=bool(self.last_analog_route))
            mac=self._sink_address(selected)
            with self.lock:
                result['retry_deferred'] = bool(mac and not target and self.projection_active and mac in self.audio_retry_attempted)
            if result['retry_deferred']:
                result['error'] = 'Receiver unavailable · automatic retries paused during phone projection. Use Connect & use when it is powered.'
            with self.lock:
                self.state["audio"] = result
        except Exception:
            with self.lock:
                self.projection_active = False
                self.state["audio"].update(available=False, error="Audio service unavailable. Start LIVI and PipeWire.")

    def _save_obd(self, mac, channel, enabled=True):
        # Preserve Cloud/GPS/other settings; never save Bluetooth PINs.
        with self.config_lock:
            config = json.loads(self.path.read_text())
            config.update(obd_address=mac, obd_channel=channel, obd_enabled=bool(mac and enabled))
            atomic_json(self.path, config)
        with self.lock:
            self.obd_address, self.obd_channel = mac, channel
            self.obd_enabled = bool(mac and enabled)
            self.revision += 1
            self.state["obd"].update(address=mac, channel=channel, enabled=self.obd_enabled, connected=False,
                                    message='OBD disconnected · automatic reconnect paused' if mac and not enabled else "Connecting to adapter; check power and ignition" if mac else "No OBD adapter selected")

    @staticmethod
    def _sink_address(identifier):
        match = re.fullmatch(r'bluez_output\.((?:[0-9A-Fa-f]{2}_){5}[0-9A-Fa-f]{2})\..+', identifier or '')
        return match[1].replace('_', ':').upper() if match else None

    def _pause_audio(self, mac, paused):
        with self.config_lock:
            config = json.loads(self.path.read_text())
            with self.lock:
                pending = self.audio_paused | {mac} if paused else self.audio_paused - {mac}
            config['bluetooth_audio_paused'] = sorted(pending)
            atomic_json(self.path, config)
            with self.lock:
                self.audio_paused = pending

    def _release_audio_output(self, mac):
        with self.lock:
            audio = self.state['audio'].copy()
        if self._sink_address(audio.get('selected') or audio.get('default')) != mac:
            return
        sinks = json.loads(command('pactl', '-f', 'json', 'list', 'sinks'))
        wired = [sink for sink in sinks if sink['name'].startswith('alsa_output.')]
        wired.sort(key=lambda sink: 'LineOut' not in sink['name'])
        if wired:
            self._audio_select(wired[0]['name'])
        else:
            ipc = ipc_client()
            with ipc.connect('Vehicle Console audio disconnect') as (connection, _):
                ipc.action(connection, 1, {'kind':'setConfig', 'patch': {'audioOutputDevice':'', 'audioOutputDeviceLabel':'System default', 'disableAudioOutput':True}})

    def _live_sink(self, identifier):
        sinks = json.loads(command("pactl", "-f", "json", "list", "sinks"))
        if not identifier:
            identifier = command("pactl", "get-default-sink").strip()
        for sink in sinks:
            if sink["name"] == identifier and identifier != 'auto_null':
                return sink
        raise ValueError("Audio output is offline. Connect the receiver or choose a wired output.")

    def _audio_select(self, identifier):
        sink = self._live_sink(identifier)
        ipc = ipc_client()
        with ipc.connect("Vehicle Console audio output") as (connection, _):
            ipc.action(connection, 1, {"kind": "setConfig", "patch": {
                "audioOutputDevice": identifier, "audioOutputDeviceLabel": output_label(sink['name'],sink["description"]) if identifier else "System default",
                "disableAudioOutput": False}})
        # LIVI watches this setting and moves its live streams without a phone restart.
        if identifier:
            command("pactl", "set-default-sink", sink["name"])
        self._analog_route(sink['name'])
        # Existing button-sound streams may remain on a previous sink after
        # setting the default. Move only this project's projection/UI streams.
        streams = json.loads(command('pactl','-f','json','list','sink-inputs'))
        for stream in streams:
            props = stream.get('properties') or {}
            if props.get('application.name') == 'livi-video' or props.get('application.process.binary') in ('WebKitWebProcess','open-vehicle-console.py'):
                try:
                    command('pactl','move-sink-input',str(stream['index']),sink['name'])
                except OSError:
                    # LIVI may replace its stream after the config update.
                    # A vanished/already-routed stream is successful selection,
                    # while a live stream that could not move remains an error.
                    current = json.loads(command('pactl','-f','json','list','sink-inputs'))
                    existing = next((s for s in current if s['index'] == stream['index']), None)
                    if existing is not None and existing.get('sink') != sink.get('index'):
                        raise
        mac = self._sink_address(sink['name'])
        if mac:
            self._pause_audio(mac, False)
        self.refresh_audio()

    def _analog_route(self, sink, disabled=False):
        # The mono Lineout connector feeds the built-in speakers. The codec's
        # LO DAC can remain enabled while the headphone PCM is active, causing
        # speaker bleed. Disable that DAC for stereo aux or Bluetooth output.
        # UCM can re-enable the LO DAC when another stream starts. Inspect the
        # actual switch so a route remains isolated after suspend/reconnect.
        with self.lock:
            enabled = self.speakers_enabled and not disabled and sink == 'alsa_output.platform-sound.HiFi__LineOut__sink'
            current = command('amixer','-c','0','sget','LO_RDAC')
            if ('[on]' if enabled else '[off]') not in current:
                command('amixer','-c','0','sset','LO_RDAC','on' if enabled else 'off')
            self.last_analog_route = enabled

    def _speakers(self, enabled):
        with self.config_lock:
            config = json.loads(self.path.read_text())
            config['speakers_enabled'] = enabled
            atomic_json(self.path, config)
            with self.lock:
                self.speakers_enabled = enabled
                self.state['audio']['speakers_enabled'] = enabled
                audio = self.state['audio'].copy()
        self._analog_route(audio.get('selected') or audio.get('default', ''),
                           disabled=audio.get('disabled', False))
        self.refresh_audio()

    def _tone(self, identifier):
        sink = self._live_sink(identifier)
        with tempfile.TemporaryDirectory(prefix="vehicle-audio-") as directory:
            path = Path(directory) / "tone.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                frames = bytearray()
                for i in range(48000 * 2):
                    envelope = min(1, i / 2400, (96000 - i) / 2400)
                    sample = int(2000 * envelope * math.sin(2 * math.pi * 440 * i / 48000))
                    frames.extend(struct.pack("<hh", sample, sample))
                wav.writeframes(frames)
            command("pw-play", "--target", sink["name"], str(path))

    def _wait_audio_output(self, mac):
        prefix = 'bluez_output.' + mac.replace(':', '_')
        deadline = time.monotonic()+10
        while time.monotonic() < deadline and not self.cancelled.is_set() and not self.stop.is_set():
            for sink in json.loads(command('pactl', '-f', 'json', 'list', 'sinks')):
                if sink['name'].startswith(prefix+'.'):
                    return sink['name']
            self.cancelled.wait(.25)
        raise ValueError('Paired, but no media playback output appeared. Select the UNO Q as the stereo’s music player, disconnect another phone and retry Connect & use.')

    def action(self, operation, payload):
        if operation not in self.OPERATIONS or not isinstance(payload, dict):
            raise ValueError("Invalid device operation")
        payload = payload.copy()
        required = {
            "device_scan": set(), "device_pair": {"address", "pin", "purpose"},
            "device_confirm": {"id", "accepted"}, "device_cancel": {"id"},
            'device_disconnect': {'address', 'purpose'}, 'device_forget': {'address', 'purpose'},
            "obd_select": {"address", "channel"}, "obd_reconnect": set(),
            "audio_select": {"id"}, "audio_volume": {"id", "volume"}, "audio_test": {"id"},
            "audio_speakers": {"enabled"},
        }[operation]
        if set(payload) != required:
            raise ValueError("Invalid device settings fields")
        if operation in ("device_pair", "obd_select", 'device_disconnect', 'device_forget'):
            if not isinstance(payload["address"], str):
                raise ValueError("Choose a Bluetooth device from the list")
            mac = address(payload["address"]) if payload["address"] else ""
            payload["address"] = mac
            if operation in ('device_disconnect', 'device_forget'):
                if not mac or payload['purpose'] not in ('obd', 'audio'):
                    raise ValueError('Choose an OBD adapter or Bluetooth audio receiver')
                with self.lock:
                    device = next((d for d in self.state['bluetooth'].get('devices', []) if d['address'] == mac), None)
                if not device or device['phone'] or device.get('low_energy') or (payload['purpose']=='audio' and not device['audio']) or (payload['purpose']=='obd' and (not device['serial'] or device['audio'])):
                    raise ValueError('Choose a device from the refreshed OBD or audio list')
            elif operation == "device_pair":
                if not mac or payload["purpose"] not in ("obd", "audio"):
                    raise ValueError("Choose OBD or audio pairing")
                if not isinstance(payload["pin"], str) or not re.fullmatch(r"[0-9]{1,16}", payload["pin"]):
                    raise ValueError("Enter the device's numeric PIN (usually 1234 or 0000)")
            elif type(payload["channel"]) is not int or not 1 <= payload["channel"] <= 30:
                raise ValueError("RFCOMM channel must be 1–30")
        if operation == 'audio_speakers' and type(payload['enabled']) is not bool:
            raise ValueError('Choose whether display speakers are enabled')
        if operation in ('audio_select', 'audio_volume', 'audio_test'):
            if not isinstance(payload["id"], str) or len(payload["id"]) > 512:
                raise ValueError("Choose an audio output")
            with self.lock:
                known = {d["id"] for d in self.state["audio"]["outputs"]} | {""}
            if payload["id"] not in known:
                raise ValueError("Audio output changed. Choose an output from the refreshed list.")
            if operation == "audio_volume" and (type(payload["volume"]) is not int or not 0 <= payload["volume"] <= 100):
                raise ValueError("Volume must be 0–100")
        if operation in ("device_confirm", "device_cancel"):
            if operation == "device_confirm" and type(payload["accepted"]) is not bool:
                raise ValueError("Confirm or decline the pairing code")
            with self.lock:
                if self.state["job"].get("id") != payload["id"] or self.state["job"]["status"] != "running":
                    raise ValueError("The device operation has expired")
                if operation == "device_cancel" and self.state["job"].get("operation") not in ("device_scan", "device_pair"):
                    raise ValueError("Only device search or pairing can be cancelled")
            if operation == "device_confirm":
                self.bluetooth.confirm(payload["accepted"])
            else:
                self.cancelled.set()
                if self.bluetooth:
                    self.bluetooth.cancel()
            return {"accepted": True}
        with self.lock:
            if self.state["job"]["status"] == "running":
                raise ValueError("Wait for the current device operation or cancel pairing/search first")
            if operation in ("device_pair", "device_scan", 'device_disconnect', 'device_forget') and self.bluetooth is None:
                raise ValueError("Bluetooth service unavailable")
            self.cancelled.clear()
            if operation=='device_pair' and payload['purpose']=='audio':
                self.audio_retry_attempted.discard(payload['address'])
            identifier = uuid.uuid4().hex
            self.state["job"] = {"id": identifier, "status": "running", "operation": operation,
                                  "address": payload.get("address"), "prompt": None, "message": "Working…"}
            self.worker = threading.Thread(target=self._run, args=(operation, payload.copy()), daemon=True, name="vehicle-device-operation")
            self.worker.start()
            return {"id": identifier, "status": "running"}

    def _run(self, operation, payload):
        message = "Settings saved"
        started, error_detail = time.monotonic(), None
        try:
            if operation == "device_scan":
                self.bluetooth.discover(self.cancelled, self.refresh_bluetooth)
                message = "Search complete. Choose your device below."
            elif operation == "device_pair":
                device = self.bluetooth.pair(payload["address"], payload["pin"], payload["purpose"], self.cancelled)
                if self.cancelled.is_set():
                    raise ValueError("Pairing cancelled")
                if payload["purpose"] == "obd":
                    self._save_obd(device["address"], 1)
                    message = "Paired and selected for OBD. Waiting for vehicle readings."
                else:
                    sink = self._wait_audio_output(payload['address'])
                    self._audio_select(sink)
                    message = "Bluetooth media connected and selected for LIVI and Vehicle Console"
                self.refresh_bluetooth()
                self.refresh_audio()
            elif operation in ('device_disconnect', 'device_forget'):
                mac, purpose = payload['address'], payload['purpose']
                forget = operation == 'device_forget'
                # Stop reconnecting before touching BlueZ, including on failure.
                if purpose == 'obd':
                    with self.lock:
                        selected, channel = self.obd_address, self.obd_channel
                    if selected == mac:
                        self._save_obd(mac, channel, enabled=False)
                else:
                    self._pause_audio(mac, True)
                    self._release_audio_output(mac)
                self.bluetooth.release_device(mac, purpose, forget)
                if forget and purpose == 'obd' and selected == mac:
                    self._save_obd('', channel, enabled=False)
                if forget and purpose == 'audio':
                    self._pause_audio(mac, False)
                self.refresh_bluetooth();self.refresh_audio()
                message = 'Device forgotten. Pair it again to use it; saved logs and scans are kept.' if forget else 'Disconnected · automatic reconnect paused. Use Connect / Reconnect when ready.'
            elif operation == "obd_select":
                mac = payload["address"]
                if mac:
                    if self.bluetooth is None:
                        raise ValueError("Bluetooth service unavailable")
                    device = self.bluetooth.device(mac)
                    if not device["paired"] or device["phone"] or device.get("low_energy") or device['audio'] or not device['serial']:
                        raise ValueError("Pair the OBD adapter first")
                self._save_obd(mac, payload["channel"])
            elif operation == "obd_reconnect":
                with self.lock:
                    if not self.obd_address:
                        raise ValueError("Select an OBD adapter first")
                    mac, channel = self.obd_address, self.obd_channel
                self._save_obd(mac, channel)
                message = "OBD reconnect requested"
            elif operation == "audio_select":
                self._audio_select(payload["id"])
                message = "Audio output selected; LIVI uses it immediately"
            elif operation == "audio_volume":
                sink = self._live_sink(payload["id"])
                command("pactl", "set-sink-volume", sink["name"], f"{payload['volume']}%")
                command("pactl", "set-sink-mute", sink["name"], "0")
                self.refresh_audio()
            elif operation == "audio_test":
                self._tone(payload["id"])
                message = "Test tone sent to the selected output"
            elif operation == 'audio_speakers':
                self._speakers(payload['enabled'])
                message = 'Display speakers enabled for speaker output' if payload['enabled'] else 'Display speakers disabled'
            status = "cancelled" if self.cancelled.is_set() else "complete"
        except Exception as error:
            logging.warning('Device operation %s failed: %s', operation, error)
            error_detail = str(error)[:512]
            status, message = ("cancelled", "Operation cancelled") if self.cancelled.is_set() else ("error", failure(error))
        finally:
            with self.lock:
                self.state["job"].update(status=status, message=message, prompt=None)
            if operation == 'device_pair' and payload['purpose'] == 'audio':
                self._record_audio_attempt(payload['address'], status, error_detail, time.monotonic()-started)

    def _protect_hardware_links(self, projection_state):
        with self.lock:
            devices = copy.deepcopy(self.state['bluetooth'].get('devices', []))
        targets = projection_reconnect_targets(projection_state, devices)
        if targets is None:
            return
        try:
            if targets:
                targets = projection_reconnect_targets(projection_state, devices, self._wired_projection_addresses())
            # This fixed command only changes the helper's transient paging
            # list. Pairings, the core registry and wireless settings stay saved.
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(.5)
                connection.connect('/tmp/cp-bt.sock')
                connection.sendall(('reconnect-targets '+json.dumps(targets)+'\n').encode())
                with connection.makefile('rb') as stream:
                    reply = stream.readline(1025)
                if len(reply) > 1024 or not reply.endswith(b'\n'):
                    raise ValueError('Invalid paging filter acknowledgement')
                value = json.loads(reply)
                if not isinstance(value, dict) or value.get('ok') is not True:
                    raise ValueError('Paging filter was not acknowledged')
            if not self.hardware_links_protected:
                logging.info('Protected nonphone Bluetooth links from projection reconnect')
            self.hardware_links_protected = True
            return True
        except (OSError, ValueError):
            # An absent helper during startup must not mark audio unavailable.
            self.hardware_links_protected = False
            return False

    def _wired_projection_addresses(self):
        # DeviceView omits the core's on_cable flag. Match its saved USB
        # identities against sysfs before rebuilding paging targets, so a
        # phone awaiting a USB session is not woken over Bluetooth instead.
        # These identities are used only here, never published or logged.
        serials = set()
        for path in Path('/sys/bus/usb/devices').glob('*/serial'):
            try:
                serial = path.read_text().strip()
            except FileNotFoundError:
                continue  # Normal accessory-mode re-enumeration.
            if serial:
                serials.add(serial.lower().replace('-', ''))
        if not serials:
            return set()
        registry = json.loads((Path.home()/'.config/LIVI/devices.json').read_text())
        if not isinstance(registry, list):
            raise ValueError('Cannot verify cabled projection phones')
        return {d['btMac'].upper() for d in registry if isinstance(d, dict) and
                isinstance(d.get('btMac'), str) and any(isinstance(d.get(key), str) and
                d[key].lower().replace('-', '') in serials for key in ('usbSerial', 'usbUdid'))}

    def _record_audio_attempt(self, mac, status, error, elapsed):
        """Retain failed negotiation too; a playback capture cannot see it."""
        with self.lock:
            device = next((d for d in self.state['bluetooth'].get('devices', []) if d['address'] == mac), {})
            evidence = {key: device.get(key) for key in ('name', 'paired', 'connected', 'trusted',
                                                       'services_resolved', 'audio', 'serial', 'phone')}
            selected = self.state['audio'].get('selected')
        try:
            try:
                previous = json.loads(self.audio_attempt_path.read_text()).get('attempts', [])
                if not isinstance(previous, list):
                    previous = []
            except (OSError, ValueError, AttributeError):
                previous = []
            event = {'at': time.time(), 'address': mac, 'status': status,
                     'duration_seconds': round(elapsed, 3), 'error': error,
                     'device': evidence, 'selected_output': selected}
            atomic_json(self.audio_attempt_path, {'schema': 1, 'attempts': [*previous[-7:], event]})
        except (OSError, ValueError):
            logging.warning('Could not save Bluetooth connection evidence')

    def close(self):
        self.stop.set()
        self.cancelled.set()
        if self.bluetooth:
            try:
                self.bluetooth.cancel()
            except Exception:
                pass
        if self.worker:
            self.worker.join(timeout=4)
        self.monitor.join(timeout=4)
        if self.bluetooth:
            self.bluetooth.close()
