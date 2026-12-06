#!/usr/bin/env python3
"""Keep LIVI's AVRCP status in step with the active Android Auto phone.

The helper initially advertises Playing and the pinned core never updates it.
Use active AA playback state, falling back to BlueZ when AA has no status.
No media commands, pairings, audio routes, metadata or phone IDs are logged.
"""
import argparse
import json
from pathlib import Path
import re
import socket
import stat

from livi_ipc import connect

PLAYER = 'org.bluez.MediaPlayer1'
CONTROL = 'org.bluez.MediaControl1'
DEVICE = 'org.bluez.Device1'
STATES = {'playing', 'paused', 'stopped'}
MAC = re.compile(r'(?<![0-9a-fA-F])(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}(?![0-9a-fA-F])')


def active_device(state):
    """Select the actual active AA session; never guess between phones."""
    if (state.get('sessions') or {}).get('active') != 'androidauto':
        return None
    devices = [d for d in state.get('devices', []) if isinstance(d, dict)
               and d.get('status') == 'active' and d.get('protocol') == 'androidauto']
    return devices[0] if len(devices) == 1 else None


def active_source(state, objects):
    """AA reports the media actually projected; AVRCP may remain stale."""
    device = active_device(state)
    if device is None:
        return None, None
    identifier = device.get('id')
    playing = (state.get('nowPlaying') or {}).get('playing')
    if isinstance(identifier, str) and identifier and type(playing) is bool:
        # This source is deliberately distinct from a BlueZ object path:
        # cached phone AVRCP signals must not override known AA playback.
        return 'androidauto:' + identifier, 'playing' if playing else 'paused'
    return active_player(state, objects)


def active_player(state, objects):
    """Use only the active phone's BlueZ player when AA status is absent."""
    device = active_device(state)
    if device is None:
        return None, None
    identifier = device.get('id')
    matches = MAC.findall(identifier) if isinstance(identifier, str) else []
    if len(matches) != 1:
        return None, None
    mac = matches[0].upper()
    paths = [path for path, interfaces in objects.items()
             if (interfaces.get(DEVICE) or {}).get('Address', '').upper() == mac
             and (interfaces.get(DEVICE) or {}).get('Connected') is True]
    if len(paths) != 1:
        return None, None
    device = paths[0]
    players = {path: interfaces[PLAYER] for path, interfaces in objects.items()
               if PLAYER in interfaces and interfaces[PLAYER].get('Device') == device}
    addressed = (objects[device].get(CONTROL) or {}).get('Player')
    if addressed is not None:
        candidates = [addressed] if addressed in players else []
    else:
        candidates = list(players)
    if len(candidates) != 1:
        return None, None
    path = candidates[0]
    status = players[path].get('Status')
    return path, status if status in STATES else None


class Publisher:
    def __init__(self, path):
        self.path = Path(path)
        self.last = None

    def publish(self, status):
        if status not in STATES:
            raise ValueError('Unsupported playback status')
        info = self.path.stat()
        if not stat.S_ISSOCK(info.st_mode):
            raise ValueError('LIVI helper control socket is unavailable')
        key = status, info.st_dev, info.st_ino
        if key == self.last:
            return False
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(.5)
            connection.connect(str(self.path))
            connection.sendall(f'playback-status {status}\n'.encode('ascii'))
            with connection.makefile('rb') as stream:
                reply = stream.readline(1025)
            if len(reply) > 1024 or not reply.endswith(b'\n'):
                raise ValueError('Invalid helper reply')
            value = json.loads(reply)
            if not isinstance(value, dict) or value.get('ok') is not True:
                raise RuntimeError('LIVI helper rejected playback status')
        self.last = key
        return True


class Synchronizer:
    def __init__(self, publisher):
        self.publisher = publisher
        self.source = None
        self.pending_stop = False

    def update(self, source, status):
        previous, self.source = self.source, source
        if source is None:
            if previous is not None or self.pending_stop:
                self.pending_stop = True
                self.publisher.publish('stopped')
                self.pending_stop = False
        elif status in STATES:
            self.pending_stop = False
            self.publisher.publish(status)

    def changed(self, path, interface, changed):
        if path == self.source and interface == PLAYER and changed.get('Status') in STATES:
            self.publisher.publish(changed['Status'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper-socket', type=Path, default=Path('/tmp/livi-shared.sock'))
    args = parser.parse_args()
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    sync = Synchronizer(Publisher(args.helper_socket))
    unavailable = False

    def failure():
        nonlocal unavailable
        if not unavailable:
            print('Bluetooth playback status unavailable; retrying', flush=True)
        unavailable = True

    def refresh():
        nonlocal unavailable
        try:
            with connect('UNO Q Bluetooth playback status', timeout=.5) as (_, welcome):
                # The complete welcome includes secrets; retain only selection.
                state = welcome.get('state') or {}
                selected = {'sessions': state.get('sessions'),
                            'devices': state.get('devices', []),
                            'nowPlaying': {'playing': (state.get('nowPlaying') or {}).get('playing')}}
            del welcome, state
            source, status = active_source(selected, {})
            if source is None and active_device(selected) is not None:
                objects = bus.call_sync('org.bluez', '/', 'org.freedesktop.DBus.ObjectManager',
                                        'GetManagedObjects', None, None,
                                        Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
                source, status = active_source(selected, objects)
            sync.update(source, status)
            if unavailable:
                print('Bluetooth playback status connection restored', flush=True)
            unavailable = False
        except (OSError, ValueError, RuntimeError, GLib.Error):
            # Invalidate the old phone immediately; its later signals must not
            # update the helper after a projection/backend disconnect.
            try:
                sync.update(None, None)
            except (OSError, ValueError, RuntimeError):
                pass
            failure()
        return True

    def changed(connection, sender, path, interface, signal, parameters):
        try:
            name, values, invalidated = parameters.unpack()
            sync.changed(path, name, values)
            if path == sync.source and 'Status' in invalidated:
                refresh()
        except (OSError, ValueError, RuntimeError):
            failure()

    bus.signal_subscribe('org.bluez', 'org.freedesktop.DBus.Properties',
                         'PropertiesChanged', None, PLAYER,
                         Gio.DBusSignalFlags.NONE, changed)
    refresh()
    GLib.timeout_add(250, refresh)
    print('Bluetooth playback status synchronizer running', flush=True)
    GLib.MainLoop().run()


if __name__ == '__main__':
    main()
