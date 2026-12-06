"""Host-only BlueZ adapter. A target-scoped agent never replaces LIVI's agent."""
import re
import threading
import time

SPP = "00001101-0000-1000-8000-00805f9b34fb"
A2DP_SINK = "0000110b-0000-1000-8000-00805f9b34fb"
AUDIO_SERVICES = {A2DP_SINK, '0000110a-0000-1000-8000-00805f9b34fb',
                  '0000110c-0000-1000-8000-00805f9b34fb',
                  '0000110e-0000-1000-8000-00805f9b34fb',
                  '0000110f-0000-1000-8000-00805f9b34fb'}
AGENT_PATH = "/org/unoq/VehicleConsole/PairingAgent"
AGENT_XML = """<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>"""


def address(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", value):
        raise ValueError("Choose a Bluetooth device from the list")
    return value.upper()


def describe(path, props):
    """Only expose the small subset the UI needs, not the full BlueZ object."""
    uuids = [x.lower() for x in props.get("UUIDs", [])]
    return {"address": address(props["Address"]), "name": str(props.get("Alias", props.get("Name", props["Address"])))[:128],
            "paired": bool(props.get("Paired")), "connected": bool(props.get("Connected")),
            "trusted": bool(props.get("Trusted")), "serial": SPP in uuids,
            'services_resolved': bool(props.get('ServicesResolved')),
            "audio": A2DP_SINK in uuids, "phone": props.get("Icon") == "phone" or (props.get("Class", 0) >> 8) & 0x1f == 2,
            "low_energy": props.get("AddressType") == "random",
            "named": bool(props.get("Name")),
            "path": path}


def projection_reconnect_targets(state, devices, wired_addresses=()):
    """Preserve LIVI paging policy while excluding known nonphone hardware.

    The pinned core pages named devices without a projection protocol and
    drops their link when no projection session follows. That
    incorrectly includes an app-owned ELM327 or stereo when it appears there.
    None means no intervention is needed or the policy cannot be validated.
    """
    if not isinstance(state, dict):
        return None
    hardware = {d['address'].upper() for d in devices if isinstance(d, dict) and
                isinstance(d.get('address'), str) and not d.get('phone') and
                (d.get('serial') or d.get('audio'))}
    listed = state.get('devices')
    config = state.get('config') or {}
    if not isinstance(listed, list) or not isinstance(config, dict) or any(type(config.get(k)) is not bool for k in
            ('autoConn', 'wirelessAaEnabled', 'wirelessCpEnabled')):
        return None
    # A recognized projection protocol takes precedence over incomplete BlueZ
    # class/icon information, including a phone exposing an audio sink.
    hardware -= {d['id'].upper() for d in listed if isinstance(d, dict) and
                 isinstance(d.get('id'), str) and d.get('protocol') in ('androidauto', 'carplay', 'airplay')}
    if not any(isinstance(d, dict) and isinstance(d.get('id'), str) and
               d['id'].upper() in hardware for d in listed):
        return None
    wired = {mac.upper() for mac in wired_addresses}
    targets = []
    if not config['autoConn']:
        return targets
    for device in listed:
        if not isinstance(device, dict):
            continue
        try:
            mac = address(device.get('id'))
        except ValueError:
            continue  # Wi-Fi/USB identities are not Bluetooth paging targets.
        protocol = device.get('protocol')
        if mac in hardware or mac in wired or device.get('session') is not None or device.get('status') == 'active':
            continue
        if protocol == 'androidauto' and config['wirelessAaEnabled']:
            wake = '0000111f-0000-1000-8000-00805f9b34fb'
        elif protocol == 'carplay' and config['wirelessCpEnabled']:
            wake = '00000000-deca-fade-deca-deafdecacafe'
        elif protocol is None and device.get('name') and (config['wirelessAaEnabled'] or config['wirelessCpEnabled']):
            wake = None
        else:
            continue
        if not any(target[0] == mac for target in targets):
            targets.append([mac, wake])
    return targets


class Bluetooth:
    def __init__(self, prompt):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.prompt = prompt
        self.target = None
        self.pin = None
        self.purpose = None
        self.pending = None
        self.bluez_owner = None
        self.lock = threading.RLock()
        self.loop = GLib.MainLoop()
        info = Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0]
        self.registration = self.bus.register_object(AGENT_PATH, info, self._agent, None, None)
        self.thread = threading.Thread(target=self.loop.run, daemon=True, name="vehicle-bluez-agent")
        self.thread.start()

    def call(self, path, interface, method, signature=None, args=(), timeout=3000):
        parameters = self.GLib.Variant(signature, args) if signature else None
        return self.bus.call_sync("org.bluez", path, interface, method, parameters, None,
                                  self.Gio.DBusCallFlags.NONE, timeout, None)

    def objects(self):
        return self.call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects").unpack()[0]

    def status(self):
        objects = self.objects()
        adapters = [(p, i["org.bluez.Adapter1"]) for p, i in objects.items() if "org.bluez.Adapter1" in i]
        if not adapters:
            raise ValueError("No Bluetooth adapter found on the UNO Q")
        path, props = sorted(adapters)[0]
        devices = [describe(p, i["org.bluez.Device1"]) for p, i in objects.items()
                   if "org.bluez.Device1" in i and i["org.bluez.Device1"].get("Adapter") == path]
        return {"path": path, "powered": bool(props.get("Powered")),
                "discovering": bool(props.get("Discovering")), "name": props.get("Alias", "UNO Q"),
                "devices": sorted(devices, key=lambda d: (not d["paired"], d["name"].lower()))[:64]}

    def device(self, mac):
        for device in self.status()["devices"]:
            if device["address"] == address(mac):
                return device
        raise ValueError("Device is no longer visible. Power it on and scan again.")

    def discover(self, stop, refresh):
        adapter = self.status()
        if not adapter["powered"]:
            self.call(adapter["path"], "org.freedesktop.DBus.Properties", "Set", "(ssv)",
                      ("org.bluez.Adapter1", "Powered", self.GLib.Variant("b", True)))
        # Discovery is reference-counted by BlueZ. Stop only our own session.
        started = False
        try:
            self.call(adapter["path"], "org.bluez.Adapter1", "SetDiscoveryFilter", "(a{sv})",
                      ({"Transport": self.GLib.Variant("s", "bredr")},))
            self.call(adapter["path"], "org.bluez.Adapter1", "StartDiscovery")
            started = True
            deadline = time.monotonic() + 15
            while not stop.wait(1) and time.monotonic() < deadline:
                refresh()
        finally:
            if started:
                self.call(adapter["path"], "org.bluez.Adapter1", "StopDiscovery")

    def _agent(self, connection, sender, path, interface, method, params, invocation):
        args = params.unpack()
        with self.lock:
            if sender != self.bluez_owner:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Only BlueZ may request pairing")
                return
            if method in ("Release", "Cancel"):
                self._reject_pending()
                invocation.return_value(None)
                return
            if not args or args[0] != self.target:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "No pairing requested for this device")
                return
            if method == "RequestPinCode":
                invocation.return_value(self.GLib.Variant("(s)", (self.pin,)))
            elif method == "RequestPasskey":
                if len(self.pin) > 6:
                    invocation.return_dbus_error("org.bluez.Error.Rejected", "Enter a passkey of at most six digits")
                else:
                    invocation.return_value(self.GLib.Variant("(u)", (int(self.pin),)))
            elif method == "RequestConfirmation":
                self._reject_pending()
                self.pending = invocation
                self.prompt({"kind": "confirm", "code": f"{args[1]:06d}"})
            elif method in ("DisplayPinCode", "DisplayPasskey"):
                code = str(args[1]) if method == "DisplayPinCode" else f"{args[1]:06d}"
                self.prompt({"kind": "display", "code": code})
                invocation.return_value(None)
            elif method == "AuthorizeService":
                allowed = {SPP} if self.purpose == "obd" else AUDIO_SERVICES
                if args[1].lower() in allowed:
                    invocation.return_value(None)
                else:
                    invocation.return_dbus_error("org.bluez.Error.Rejected", "Unsupported service")
            elif method == "RequestAuthorization":
                invocation.return_value(None)  # The user explicitly selected this target.
            else:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Unsupported pairing request")

    def _reject_pending(self):
        if self.pending is not None:
            self.pending.return_dbus_error("org.bluez.Error.Rejected", "Pairing cancelled")
            self.pending = None
        self.prompt(None)

    def confirm(self, accepted):
        with self.lock:
            if self.pending is None:
                raise ValueError("The pairing confirmation has expired")
            invocation, self.pending = self.pending, None
            self.prompt(None)
            if accepted:
                invocation.return_value(None)
            else:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Pairing declined")

    def pair(self, mac, pin, purpose, stop=None):
        device = self.device(mac)
        if device["phone"]:
            raise ValueError("Pair the projection phone in LIVI. Choose an OBD adapter or audio receiver here.")
        if device["low_energy"]:
            raise ValueError("BLE-only devices need another driver. Use a Bluetooth Classic OBD adapter or A2DP receiver.")
        if purpose not in ('obd', 'audio') or (purpose == 'obd' and device['audio']) or (purpose == 'audio' and not device['audio'] and device['paired']):
            raise ValueError('Choose the device’s OBD or A2DP role from the list')
        # Keep our target-scoped agent for the entire pairing/profile handshake,
        # including reconnecting an already paired receiver. LIVI's phone agent
        # must not be asked to authorize this application's car-audio operation.
        self.bluez_owner = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "GetNameOwner", self.GLib.Variant("(s)", ("org.bluez",)), None,
                self.Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        with self.lock:
            self.target, self.pin, self.purpose = device["path"], pin, purpose
        registered = False
        try:
            self.call("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent", "(os)", (AGENT_PATH, "KeyboardDisplay"))
            registered = True
            if stop is not None and stop.is_set():
                raise ValueError("Pairing cancelled")
            if not device['paired']:
                self.call(device["path"], "org.bluez.Device1", "Pair", timeout=60000)
            device = self.device(mac)
            if purpose == "audio" and not device["audio"]:
                raise ValueError("Paired, but this device does not offer A2DP audio playback. Use a media audio receiver.")
            if purpose == "obd" and device["audio"] and not device["serial"]:
                raise ValueError("This is an audio receiver, not a Bluetooth Classic serial OBD adapter.")
            self.call(device["path"], "org.freedesktop.DBus.Properties", "Set", "(ssv)",
                      ("org.bluez.Device1", "Trusted", self.GLib.Variant("b", True)))
            if purpose == 'audio':
                self.connect_audio(device, stop)
            return self.device(mac)
        finally:
            # Pair may outlive its D-Bus timeout: cancel that target before removing the agent.
            try:
                if not self.device(mac)["paired"]:
                    self.call(device["path"], "org.bluez.Device1", "CancelPairing")
            except Exception:
                pass
            with self.lock:
                self._reject_pending()
                self.target, self.pin, self.purpose = None, None, None
            if registered:
                self.call("/org/bluez", "org.bluez.AgentManager1", "UnregisterAgent", "(o)", (AGENT_PATH,))

    def connect_audio(self, device, stop=None):
        # RadioSat exposes Serial Port alongside A2DP/AVRCP. An extra serial
        # service does not make an audio receiver an OBD adapter.
        receiver = device.get('audio') and not device.get('phone')
        for attempt in range(3 if receiver else 2):
            if stop is not None and stop.is_set():
                raise ValueError('Audio connection cancelled')
            try:
                self.call(device['path'], 'org.bluez.Device1', 'ConnectProfile', '(s)', (A2DP_SINK,), timeout=15000)
                return
            except Exception as error:
                text = str(error)
                if 'AlreadyConnected' in text:
                    return
                recoverable = any(x in text for x in ('InProgress', 'busy', 'NotAvailable', 'TimedOut', 'Timeout', 'timed out'))
                if not recoverable or attempt == (2 if receiver else 1):
                    raise
                # A receiver can retain AVRCP or reconnect as an audio source
                # after its playback transport fails. If a profile reset did
                # not recover it, reset that receiver's link before retrying.
                # Pairings and every other device remain untouched.
                try:
                    if attempt == 1:
                        self.call(device['path'], 'org.bluez.Device1', 'Disconnect', timeout=10000)
                    else:
                        self.call(device['path'], 'org.bluez.Device1', 'DisconnectProfile', '(s)', (A2DP_SINK,))
                except Exception:
                    pass
                if stop is not None:
                    if stop.wait(.5):
                        raise ValueError('Audio connection cancelled')
                else:
                    time.sleep(.5)

    def release_device(self, mac, purpose, forget=False):
        device = self.device(mac)
        if purpose not in ('obd', 'audio') or device['phone'] or device.get('low_energy') or (purpose == 'audio' and not device['audio']) or (purpose == 'obd' and (not device['serial'] or device['audio'])):
            raise ValueError('Choose an OBD adapter or audio receiver, not a projection phone')
        if forget:
            adapter = device['path'].rsplit('/dev_', 1)[0]
            self.call(adapter, 'org.bluez.Adapter1', 'RemoveDevice', '(o)', (device['path'],))
        elif device['connected']:
            if purpose == 'audio':
                self.call(device['path'], 'org.bluez.Device1', 'DisconnectProfile', '(s)', (A2DP_SINK,))
            else:
                self.call(device['path'], 'org.bluez.Device1', 'Disconnect')

    def cancel(self):
        with self.lock:
            target = self.target
            self._reject_pending()
        if target:
            self.call(target, "org.bluez.Device1", "CancelPairing")

    def close(self):
        self.cancel()
        self.bus.unregister_object(self.registration)
        self.loop.quit()
        self.thread.join(timeout=2)
