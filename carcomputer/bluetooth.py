"""Host-only BlueZ adapter. A target-scoped agent never replaces LIVI's agent."""
import re
import threading
import time

SPP = "00001101-0000-1000-8000-00805f9b34fb"
A2DP_SINK = "0000110b-0000-1000-8000-00805f9b34fb"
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
            "audio": A2DP_SINK in uuids, "phone": props.get("Icon") == "phone" or (props.get("Class", 0) >> 8) & 0x1f == 2,
            "low_energy": props.get("AddressType") == "random",
            "named": bool(props.get("Name")),
            "path": path}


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
                allowed = SPP if self.purpose == "obd" else A2DP_SINK
                if args[1].lower() == allowed:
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
        if not device["paired"]:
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
                self.call(device["path"], "org.bluez.Device1", "Pair", timeout=60000)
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
        device = self.device(mac)
        if purpose == "audio" and not device["audio"]:
            raise ValueError("Paired, but this device does not offer A2DP audio playback. Use a media audio receiver.")
        if purpose == "obd" and device["audio"] and not device["serial"]:
            raise ValueError("This is an audio receiver, not a Bluetooth Classic serial OBD adapter.")
        self.call(device["path"], "org.freedesktop.DBus.Properties", "Set", "(ssv)",
                  ("org.bluez.Device1", "Trusted", self.GLib.Variant("b", True)))
        if purpose == "audio":
            try:
                self.call(device["path"], "org.bluez.Device1", "ConnectProfile", "(s)", (A2DP_SINK,), timeout=15000)
            except Exception as error:
                if "AlreadyConnected" not in str(error):
                    raise
        # OBD RFCOMM is opened by the existing telemetry owner, never here.
        return device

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
