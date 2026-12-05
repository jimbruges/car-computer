#!/usr/bin/env python3
"""Relay the pinned stock LIVI output protocol and buffer fed stereo PCM music.

Video, microphone, compressed audio, output selection and stock replies retain
their native paths. No audio samples, keys, phone IDs or configuration are logged.
UNOQ_AUDIO_BUFFER_MS=0 is a pass-through comparison; default is 1000 ms.
"""
from collections import deque
import json
import os
from pathlib import Path
import re
import selectors
import signal
import socket
import struct
import subprocess
import sys
import time

MAX_FRAME = 16 << 20
MAX_QUEUE = 32 << 20
TRACE_TIMING = os.environ.get('UNOQ_AUDIO_TRACE_TIMING') == '1'
TRACE_VIDEO = os.environ.get('UNOQ_VIDEO_TRACE_TIMING') == '1'


def frame(body):
    return struct.pack('<I', len(body))+body


class Frames:
    def __init__(self): self.pending = bytearray()

    def push(self, data):
        self.pending.extend(data)
        result = []
        while len(self.pending) >= 4:
            size, = struct.unpack_from('<I', self.pending)
            if size > MAX_FRAME: raise ValueError('Oversized LIVI output frame')
            if len(self.pending) < size+4: break
            result.append(bytes(self.pending[4:size+4]))
            del self.pending[:size+4]
        return result


class Music:
    def __init__(self, rate, channels, prefill):
        self.bytes_per_second = rate*channels*2
        self.prefill = prefill
        self.queue = deque()
        self.next_at = None
        self.last_at = None
        self.last_ts = None
        self.last_duration = 0
        self.max_gap = 0
        self.max_late = 0
        self.total_duration = 0
        self.last_timestamp_step = 0
        self.packets = self.rebuffers = self.trimmed = 0
        self.gap_resets = self.timestamp_resets = self.underruns = 0
        self.max_timestamp_backstep = 0
        self.active = False
        self.refilling = False

    def reset(self):
        self.queue.clear(); self.next_at = None
        self.last_at = self.last_ts = None
        self.refilling = False

    def add(self, body, destination, now):
        if len(body) < 13: return False
        duration = (len(body)-13)/self.bytes_per_second
        if not 0 < duration <= .5 or (len(body)-13) % 4:
            return False
        timestamp, = struct.unpack_from('<Q', body, 5)
        if TRACE_TIMING:
            print('[unoq-audio-timing] '+json.dumps({'at':now,'duration':duration,'timestamp':timestamp}),file=sys.stderr,flush=True)
        gap = now-self.last_at if self.last_at is not None else 0
        if self.last_at is not None:
            self.max_gap = max(self.max_gap, gap)
            self.max_late = max(self.max_late, gap-self.last_duration)
            self.last_timestamp_step = timestamp-self.last_ts
        # A delivery pause alone must not discard still-buffered music. Explicit
        # stop/route/disconnect controls already delimit real stream changes.
        if gap > 1 and not self.queue or self.last_ts is not None and timestamp < self.last_ts:
            if gap > 1 and not self.queue: self.gap_resets += 1
            if self.last_ts is not None and timestamp < self.last_ts:
                self.timestamp_resets += 1
                self.max_timestamp_backstep = max(self.max_timestamp_backstep,self.last_ts-timestamp)
            if self.prefill and self.last_at is not None: self.rebuffers += 1
            self.reset()
        self.last_at, self.last_ts, self.last_duration = now, timestamp, duration
        self.packets += 1
        self.total_duration += duration
        if self.prefill == 0: return False
        if self.next_at is None:
            self.next_at = now+self.prefill
        elif not self.queue and now > self.next_at+.025:
            self.rebuffers += 1
            self.underruns += 1
            # Rebuild the reserve from actual samples. A complete backlog can
            # resume immediately; a sparse backlog must accumulate enough to
            # cover the next burst instead of repeatedly starving the output.
            self.refilling = True
            self.next_at = now
        self.queue.append((body, destination, duration))
        # Never let an interrupted/stalled output accumulate seconds of music.
        while sum(item[2] for item in self.queue) > max(.5,self.prefill*2):
            self.queue.popleft(); self.trimmed += 1
            self.next_at = now
        return True

    def ready(self, now):
        result = []
        if not self.active: self.reset(); return result
        if self.refilling:
            if sum(item[2] for item in self.queue)+1e-9 < self.prefill: return result
            self.refilling = False
            self.next_at = now
        # A stalled relay resumes at real time rather than flooding the sink.
        if self.queue and now > self.next_at+.040:
            self.next_at = now
        while self.queue and now >= self.next_at:
            body, destination, duration = self.queue.popleft()
            result.append((destination, frame(body)))
            self.next_at += duration
        return result


class Relay:
    def __init__(self, public, prefill):
        self.public = Path(public)
        self.native = self.public.with_name('gst-native-control.sock')
        self.prefill = prefill
        self.selector = selectors.DefaultSelector()
        self.paths = []
        self.outgoing = {}
        self.framers = {}
        self.roles = {}
        self.pairs = {}
        self.music = {}
        self.routes = {}
        self.feed_paths = {}
        self.running = True
        self.report_at = time.monotonic()+5
        self.video_last = None
        self.video_max_gap = 0
        self.core = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.core.connect(str(self.public))
        self.server = self.listen(self.native, 'output-server')
        self.output = None

    def register(self, conn, role):
        conn.setblocking(False)
        self.selector.register(conn, selectors.EVENT_READ)
        self.roles[conn] = role
        self.framers[conn] = Frames()
        self.outgoing[conn] = bytearray()

    def listen(self, path, role):
        path.unlink(missing_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(path)); path.chmod(0o600); server.listen(4)
        self.paths.append(path); self.register(server, role)
        return server

    def send(self, conn, data):
        if conn not in self.outgoing: return
        pending = self.outgoing[conn]
        if len(pending)+len(data) > MAX_QUEUE: raise OSError('LIVI output relay queue overflow')
        pending.extend(data)
        self.selector.modify(conn, selectors.EVENT_READ|selectors.EVENT_WRITE)

    def drop(self, conn):
        if conn not in self.roles: return
        self.selector.unregister(conn)
        self.roles.pop(conn); self.framers.pop(conn); self.outgoing.pop(conn)
        conn.close()
        peer = self.pairs.pop(conn, None)
        if peer is not None:
            self.pairs.pop(peer, None); self.drop(peer)
        for music in self.music.values():
            if any(item[1] is conn or item[1] is peer for item in music.queue): music.reset()

    def command(self, body):
        if len(body) < 5: return body
        op, identifier = struct.unpack_from('<BI', body)
        rest = body[5:]
        if op == 8:
            old = self.music.pop(identifier, None)
            if old: old.reset()
            if len(rest) >= 44 and rest[0] == 3 and rest[11] & 2:
                rate, = struct.unpack_from('<I', rest, 2)
                if rate in (44100,48000) and rest[6] == 2:
                    self.music[identifier] = Music(rate, 2, self.prefill)
        elif op in (10,13) and identifier in self.music:
            music = self.music[identifier]
            music.active = op == 13 and bool(rest and rest[0] & 1)
            if not music.active: music.reset()
            if op == 10: self.music.pop(identifier)
        elif op == 18 and len(rest) >= 6:
            previous = self.routes.get(identifier)
            if previous in self.music: self.music[previous].reset()
            self.routes[identifier] = struct.unpack_from('<I',rest,1)[0] if rest[0] == 1 else None
        elif op in (7,19):
            target = self.routes.get(identifier)
            if target in self.music and (op == 19 or not rest or not rest[0] & 1): self.music[target].reset()
            if op == 19: self.routes.pop(identifier, None)
        elif op == 16:
            path = Path(rest.decode('utf-8'))
            if path.parent != self.public.parent: raise ValueError('Unexpected LIVI feed directory')
            native = path.with_name('gst-native.feed')
            if path not in self.feed_paths:
                self.listen(path, ('feed-server', str(native)))
                self.feed_paths[path] = native
            return body[:5]+str(native).encode()
        return body

    def reply(self, body):
        if len(body) >= 5 and body[0] == 7:
            for public, native in self.feed_paths.items():
                if body[5:] == str(native).encode(): return body[:5]+str(public).encode()
        return body

    def accept(self, conn, role):
        client, _ = conn.accept()
        if role == 'output-server':
            if self.output is not None: client.close(); return
            self.output = client
            self.register(client,'output'); self.register(self.core,'core')
            self.pairs[client] = self.core; self.pairs[self.core] = client
        else:
            native = socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            try: native.connect(role[1])
            except OSError: native.close(); client.close(); return
            self.register(client,'feed-in'); self.register(native,'feed-out')
            self.pairs[client] = native; self.pairs[native] = client

    def tick(self):
        now = time.monotonic()
        waits = [max(0,m.next_at-now) for m in self.music.values() if m.queue and m.next_at is not None and not m.refilling]
        for key, events in self.selector.select(min([.02,*waits])):
            conn = key.fileobj; role = self.roles.get(conn)
            if role is None: continue
            if role == 'output-server' or isinstance(role,tuple): self.accept(conn,role); continue
            if events & selectors.EVENT_WRITE:
                pending = self.outgoing[conn]
                try:
                    sent = conn.send(pending)
                    if sent == 0: raise ConnectionError('LIVI output disconnected')
                    del pending[:sent]
                except BlockingIOError: pass
                except OSError:
                    if role in ('core','output'): self.running = False
                    self.drop(conn); continue
                if not pending: self.selector.modify(conn,selectors.EVENT_READ)
            if events & selectors.EVENT_READ:
                try: chunk = conn.recv(65536)
                except BlockingIOError: continue
                if not chunk:
                    if role in ('core','output'): self.running = False
                    self.drop(conn); continue
                for body in self.framers[conn].push(chunk):
                    peer = self.pairs[conn]
                    if role == 'core': body = self.command(body)
                    elif role == 'output': body = self.reply(body)
                    elif role == 'feed-in' and len(body) >= 13 and body[0] == 2:
                        identifier, = struct.unpack_from('<I',body,1)
                        music = self.music.get(self.routes.get(identifier,identifier))
                        if music and music.active and music.add(body,peer,time.monotonic()): continue
                    elif role == 'feed-in' and len(body) >= 13 and body[0] == 1:
                        at = time.monotonic()
                        if TRACE_VIDEO:
                            identifier,timestamp = struct.unpack_from('<IQ',body,1)
                            print('[unoq-video-timing] '+json.dumps({'at':at,'stream':identifier,
                                  'timestamp':timestamp,'bytes':len(body)-13}),file=sys.stderr,flush=True)
                        if self.video_last is not None:
                            self.video_max_gap = max(self.video_max_gap,at-self.video_last)
                        self.video_last = at
                    self.send(peer,frame(body))
        now = time.monotonic()
        for music in self.music.values():
            for destination, data in music.ready(now): self.send(destination,data)
        if now >= self.report_at:
            self.report_at = now+5
            stats = [{'packets':m.packets,'max_gap_ms':round(m.max_gap*1000,1),
                      'max_late_ms':round(m.max_late*1000,1),'buffer_ms':round(sum(i[2] for i in m.queue)*1000,1),
                      'audio_seconds':round(m.total_duration,2),'timestamp_step':m.last_timestamp_step,
                      'rebuffers':m.rebuffers,'trimmed':m.trimmed,
                      'gap_resets':m.gap_resets,'timestamp_resets':m.timestamp_resets,
                      'max_timestamp_backstep':m.max_timestamp_backstep,'underruns':m.underruns} for m in self.music.values()]
            print('[unoq-audio] '+json.dumps({'prefill_ms':round(self.prefill*1000),'video_max_gap_ms':round(self.video_max_gap*1000,1),'streams':stats}),file=sys.stderr,flush=True)

    def close(self):
        for conn in list(self.roles): self.drop(conn)
        self.core.close(); self.selector.close()
        for path in self.paths: path.unlink(missing_ok=True)


def native_output():
    resources = os.environ.get('LIVI_RESOURCES')
    if resources: return Path(resources)/'output/livi-output'
    core = Path(f'/proc/{os.getppid()}/exe').resolve()
    if core.name != 'livi-core': raise ValueError('Stock LIVI core is unavailable')
    return core.parent.parent/'output/livi-output'


def video_probe(probe, codec):
    """Restrict the stock capability report for an explicit codec comparison."""
    if codec == 'auto': return probe
    if codec != 'h264': raise ValueError('Invalid UNO Q video codec')
    if not re.search(r'(?:^|\s)h264=hw(?:\+sw)?(?:\s|$)',probe):
        raise ValueError('Stock output did not report hardware H.264 decoding')
    return re.sub(r'\b(?:h265|vp9|av1)=[^\s]+',lambda m:m.group().split('=')[0]+'=-',probe)


def main():
    real = native_output()
    if not real.is_file(): raise ValueError('Stock LIVI output is unavailable')
    codec = os.environ.get('UNOQ_VIDEO_CODEC','auto')
    if codec not in ('auto','h264'): raise ValueError('Invalid UNO Q video codec')
    if '--probe' in sys.argv[1:]:
        if codec == 'auto': os.execv(str(real),[str(real),*sys.argv[1:]])
        result = subprocess.run([str(real),*sys.argv[1:]],capture_output=True,text=True,check=True,timeout=30)
        sys.stderr.write(result.stderr)
        sys.stdout.write(video_probe(result.stdout,codec))
        return 0
    milliseconds = int(os.environ.get('UNOQ_AUDIO_BUFFER_MS','1000'))
    if milliseconds not in (0,80,120,160,200,320,500,750,1000): raise ValueError('Invalid UNO Q audio buffer')
    relay = Relay(sys.argv[1],milliseconds/1000)
    child = subprocess.Popen([str(real),str(relay.native),*sys.argv[2:]])
    def stopping(*_): relay.running = False
    signal.signal(signal.SIGTERM,stopping); signal.signal(signal.SIGINT,stopping)
    try:
        # Let the inherited system-service limit permit low-priority FIFO.
        try: os.sched_setscheduler(0,os.SCHED_FIFO,os.sched_param(10))
        except PermissionError: pass
        while relay.running and child.poll() is None: relay.tick()
    finally:
        relay.close()
        if child.poll() is None:
            child.terminate()
            try: child.wait(timeout=2)
            except subprocess.TimeoutExpired: child.kill(); child.wait()
    return child.returncode or 0


if __name__ == '__main__': raise SystemExit(main())
