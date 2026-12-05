#!/usr/bin/env python3
"""Run stock LIVI's compositor behind a small, leased placement relay.

The stock compositor accepts one controller. Never attach a second client to
it directly: this wrapper preserves LIVI's control/event connection, and gives
Vehicle Console a separate socket for a bounded main-plane rectangle only.
"""
import json
import math
import os
from pathlib import Path
import selectors
import signal
import socket
import subprocess
import sys
import time

LIMIT = 65536
LEASE_SECONDS = 2


def rectangle(value):
    if not isinstance(value, dict) or set(value) != {'x','y','w','h','canvas_w','canvas_h'}:
        raise ValueError('Invalid projection rectangle')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in value.values()):
        raise ValueError('Invalid projection dimensions')
    x,y,w,h,cw,ch = (value[k] for k in ('x','y','w','h','canvas_w','canvas_h'))
    if not (640 <= cw <= 3840 and 400 <= ch <= 2160 and x >= 0 and y >= 0 and
            w >= 320 and h >= 180 and x+w <= cw and y+h <= ch):
        raise ValueError('Projection rectangle does not fit the display')
    return value.copy()


def placement(rect, original):
    words = original.split()
    if len(words) != 9 or words[:3] != ['videocfg','main','main']:
        raise ValueError('LIVI main-plane geometry is unavailable')
    tw,th = map(float,words[-2:])
    if not (math.isfinite(tw) and math.isfinite(th) and 0 < tw <= 8192 and 0 < th <= 8192):
        raise ValueError('LIVI stream dimensions are unavailable')
    scale = min(rect['w']/tw, rect['h']/th)
    w,h = tw*scale,th*scale
    x,y = rect['x']+(rect['w']-w)/2,rect['y']+(rect['h']-h)/2
    # Expand the virtual crop canvas; the compositor then fits the entire
    # existing video plane at this offset, preserving its aspect ratio.
    command = f"videocfg main main {-x/scale:.12f} {-y/scale:.12f} {rect['canvas_w']/scale:.12f} {rect['canvas_h']/scale:.12f} {tw:.12f} {th:.12f}\n"
    left,top,vw,vh,tw,th=map(float,command.split()[3:])
    scale=min(rect['canvas_w']/vw,rect['canvas_h']/vh)
    x=(rect['canvas_w']-vw*scale)/2-left*scale
    y=(rect['canvas_h']-vh*scale)/2-top*scale
    return command, {k: math.floor(v + .5) for k,v in {'x':x,'y':y,'w':tw*scale,'h':th*scale}.items()}


class Relay:
    def __init__(self, public, private, upstream):
        self.public,self.private,self.upstream_path = map(Path,(public,private,upstream))
        self.selector = selectors.DefaultSelector()
        self.primary = self.upstream = None
        self.normal_place = None
        self.normal_show = 'videoshow main 0\n'
        self.buffers = {}
        self.outgoing = {}
        self.pending = ''
        self.rect = None
        self.applied = None
        self.until = 0
        self.running = True
        for name,path in (('primary-server',self.public),('request-server',self.private)):
            path.unlink(missing_ok=True)
            server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            server.bind(str(path));path.chmod(0o600);server.listen(4);server.setblocking(False)
            self.selector.register(server,selectors.EVENT_READ,name)

    def disconnect(self, conn):
        if conn is None:return
        try:self.selector.unregister(conn)
        except (KeyError,ValueError):pass
        self.buffers.pop(conn,None);self.outgoing.pop(conn,None)
        conn.close()
        if conn is self.primary:self.primary=None
        if conn is self.upstream:self.upstream=None

    def send(self, conn, data):
        if conn is None:return
        data=data.encode() if isinstance(data,str) else data
        queue=self.outgoing.setdefault(conn,bytearray())
        if len(queue)+len(data)>LIMIT:raise OSError('Compositor relay queue exceeded')
        queue.extend(data)
        role=self.selector.get_key(conn).data
        self.selector.modify(conn,selectors.EVENT_READ|selectors.EVENT_WRITE,role)

    def flush(self, conn):
        queue=self.outgoing[conn]
        try:
            size=conn.send(queue)
            if not size:raise ConnectionError('Compositor relay connection closed')
            del queue[:size]
        except BlockingIOError:return
        if not queue:
            self.selector.modify(conn,selectors.EVENT_READ,self.selector.get_key(conn).data)

    def restore(self):
        self.rect=None;self.applied=None;self.until=0
        if self.upstream:
            try:
                if self.normal_place:self.send(self.upstream,self.normal_place)
                self.send(self.upstream,self.normal_show)
            except OSError:self.connection_failed(self.upstream)

    def request(self, request):
        if request == {'op':'stop'}:
            self.restore();return {'ok':True}
        if not isinstance(request,dict) or set(request) != {'op','rect'} or request['op'] != 'place':
            raise ValueError('Unsupported projection request')
        rect=rectangle(request['rect'])
        if not self.primary or not self.upstream or not self.normal_place:
            raise ValueError('Connect the phone projection before opening its live view')
        command,visible=placement(rect,self.normal_place)
        if command!=self.applied:
            self.send(self.upstream,command+'videoshow main 1\n');self.applied=command
        self.rect=rect;self.until=time.monotonic()+LEASE_SECONDS
        return {'ok':True,'rect':visible}

    def command(self, line):
        if line.startswith('videocfg main main '):
            self.normal_place=line
            if self.rect:
                line,_=placement(self.rect,line)
                if line==self.applied:return
                self.applied=line
        elif line.startswith('videoshow main '):
            self.normal_show=line
            if self.rect:line='videoshow main 1\n'
        if self.upstream:self.send(self.upstream,line)
        elif len(self.pending)+len(line)<=LIMIT:self.pending+=line
        else:raise ValueError('Compositor startup queue exceeded')

    def connection_failed(self, conn):
        was_upstream=conn is self.upstream
        was_primary=conn is self.primary
        self.disconnect(conn)
        if was_upstream:
            # Closing the core side triggers stock LIVI's reconnection and
            # state replay after a compositor restart or slow peer.
            self.disconnect(self.primary)
            self.rect=None;self.applied=None;self.until=0;self.pending=''
        elif was_primary:
            self.restore();self.pending=''

    def tick(self, timeout=.05):
        if self.primary and self.upstream is None and self.upstream_path.exists():
            conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);conn.settimeout(.2)
            try:
                conn.connect(str(self.upstream_path));self.upstream_path.chmod(0o600);conn.setblocking(False)
                self.upstream=conn
                self.selector.register(conn,selectors.EVENT_READ,'upstream')
                if self.pending:self.send(conn,self.pending);self.pending=''
            except OSError:self.connection_failed(conn)
        if self.rect and time.monotonic() >= self.until:self.restore()
        for key,events in self.selector.select(timeout):
            conn,kind=key.fileobj,key.data
            if conn.fileno()<0:continue
            try:
                if kind.endswith('-server'):
                    client,_=conn.accept();client.setblocking(False)
                    role='primary' if kind=='primary-server' else 'request'
                    if role=='primary':
                        if self.rect:
                            self.restore()
                            if self.upstream and self.outgoing.get(self.upstream):
                                try:self.flush(self.upstream)
                                except OSError:self.connection_failed(self.upstream)
                        self.disconnect(self.primary);self.disconnect(self.upstream)
                        self.primary=client;self.pending='';self.rect=None;self.applied=None;self.until=0
                        self.normal_place=None;self.normal_show='videoshow main 0\n'
                    elif len(self.buffers)>=18:
                        client.close();continue
                    self.selector.register(client,selectors.EVENT_READ,role);self.buffers[client]=b''
                    continue
                if events & selectors.EVENT_WRITE:self.flush(conn)
                if not events & selectors.EVENT_READ:continue
                data=conn.recv(4096)
                if not data:self.connection_failed(conn);continue
                if kind=='upstream':self.send(self.primary,data);continue
                buffer=self.buffers[conn]+data
                if len(buffer)>LIMIT:self.connection_failed(conn);continue
                while b'\n' in buffer:
                    line,buffer=buffer.split(b'\n',1)
                    if kind=='primary':self.command(line.decode()+'\n')
                    else:
                        try:result=self.request(json.loads(line))
                        except (ValueError,TypeError,KeyError):result={'ok':False,'error':'Projection view unavailable'}
                        self.send(conn,json.dumps(result)+'\n')
                self.buffers[conn]=buffer
            except BlockingIOError:pass
            except (OSError,UnicodeError,ValueError):self.connection_failed(conn)

    def close(self):
        try:
            self.restore()
            if self.upstream and self.outgoing.get(self.upstream):self.flush(self.upstream)
        except OSError:pass
        for key in list(self.selector.get_map().values()):self.disconnect(key.fileobj)
        self.selector.close()
        self.public.unlink(missing_ok=True);self.private.unlink(missing_ok=True)


def native_compositor():
    # The core explicitly removes APPDIR before starting the compositor.
    # LIVI_RESOURCES survives and points at the original mounted AppImage.
    resources=os.environ.get('LIVI_RESOURCES')
    if resources:return Path(resources)/'compositor/livi-compositor'
    core=Path(f'/proc/{os.getppid()}/exe').resolve()
    if core.name != 'livi-core':raise RuntimeError('Stock LIVI core is unavailable')
    return core.parent.parent/'compositor/livi-compositor'


def main():
    public=Path(os.environ['LIVI_COMPOSITOR_CTRL'])
    real=native_compositor()
    if not real.is_file():raise SystemExit('Stock LIVI compositor is unavailable')
    upstream=public.with_name('compositor-native.ctrl')
    relay=Relay(public,public.with_name('vehicle-projection.sock'),upstream)
    child=subprocess.Popen([str(real),*sys.argv[1:]],env={**os.environ,'LIVI_COMPOSITOR_CTRL':str(upstream)})
    def stopping(*_):
        relay.running=False
        if child.poll() is None:child.terminate()
    signal.signal(signal.SIGTERM,stopping);signal.signal(signal.SIGINT,stopping)
    try:
        while relay.running and child.poll() is None:relay.tick()
    finally:
        relay.close()
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=2)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    return child.returncode or 0


if __name__=='__main__':raise SystemExit(main())
