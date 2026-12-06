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


def touch_frame(points):
    if not isinstance(points,list) or not 1 <= len(points) <= 32:
        raise ValueError('Invalid native touch frame')
    for point in points:
        if not isinstance(point,dict) or set(point) != {'id','phase','x','y'}:
            raise ValueError('Invalid native touch contact')
        if type(point['id']) is not int or not 0 <= point['id'] <= 0xffffffff or point['phase'] not in ('down','move','up','cancel'):
            raise ValueError('Invalid native touch phase')
        if any(type(point[k]) not in (int,float) or not math.isfinite(point[k]) or abs(point[k]) > 10000 for k in ('x','y')):
            raise ValueError('Invalid native touch position')
    line='touch main'+''.join(f" {p['id']} {p['phase']} {p['x']:.8f} {p['y']:.8f}" for p in points)+'\n'
    touch_points(line)
    return line


def touch_points(line):
    words = line.split()[2:]
    if not words or len(words) % 4 or len(words) > 128:
        raise ValueError('Invalid touch frame')
    points = []
    for i in range(0, len(words), 4):
        identifier, phase, x, y = words[i:i+4]
        if not identifier.isdecimal() or not 0 <= int(identifier) <= 0xffffffff or phase not in ('down','move','up','cancel'):
            raise ValueError('Invalid touch contact')
        x,y = float(x),float(y)
        if not all(math.isfinite(v) and abs(v) <= 10000 for v in (x,y)):
            raise ValueError('Invalid touch coordinates')
        points.append((int(identifier),phase,x,y))
    if len({p[0] for p in points}) != len(points):
        raise ValueError('Duplicate touch contact')
    return points


def touch_position(x, y, rect, original, applied):
    """Undo the relay canvas, then supply the core's original crop coordinates."""
    left,top,vw,vh,tw,th = map(float, applied.split()[3:])
    crop_l,crop_t,vis_w,vis_h,_,_ = map(float, original.split()[3:])
    tx = x * vw + left
    ty = y * vh + top
    inside = 0 <= tx <= tw and 0 <= ty <= th
    tx,ty = min(tw,max(0,tx)),min(th,max(0,ty))
    return inside, (tx-crop_l)/vis_w, (ty-crop_t)/vis_h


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
    left,top,vw,vh,tw,th = map(float,words[3:])
    if not (all(math.isfinite(v) and abs(v) <= 8192 for v in (left,top,vw,vh,tw,th)) and
            all(v > 0 for v in (vw,vh,tw,th))):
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
        self.contacts = {}
        self.blocked = set()
        self.native_touch_frames = 0
        self.native_touch_contacts = {phase:0 for phase in ('down','move','up','cancel')}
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
        try:self.cancel_touches()
        except OSError:
            self.connection_failed(self.primary);return
        self.rect=None;self.applied=None;self.until=0
        if self.upstream:
            try:
                if self.normal_place:self.send(self.upstream,self.normal_place)
                self.send(self.upstream,self.normal_show)
            except OSError:self.connection_failed(self.upstream)

    def request(self, request):
        if request == {'op':'status'}:
            return {'ok':True,'active':bool(self.rect and time.monotonic()<self.until),
                    'native_touch_frames':self.native_touch_frames,
                    'native_touch_contacts':self.native_touch_contacts.copy()}
        if request == {'op':'stop'}:
            self.restore();return {'ok':True}
        if isinstance(request,dict) and request.get('op') in ('touch','touch_cancel'):
            expected={'op','rect','points'} if request['op']=='touch' else {'op','rect'}
            if set(request)!=expected or rectangle(request['rect'])!=self.rect:
                raise ValueError('Touch view has changed')
            if not self.rect or time.monotonic() >= self.until or not self.primary or not self.upstream:
                raise ValueError('Touch view has expired')
            if request['op']=='touch':
                mapped=self.event(touch_frame(request['points']))
                if mapped:
                    self.native_touch_frames+=1
                    for _,phase,_,_ in mapped:self.native_touch_contacts[phase]+=1
            else:self.cancel_touches()
            return {'ok':True}
        if not isinstance(request,dict) or set(request) != {'op','rect'} or request['op'] != 'place':
            raise ValueError('Unsupported projection request')
        rect=rectangle(request['rect'])
        if not self.primary or not self.upstream or not self.normal_place:
            raise ValueError('Connect the phone projection before opening its live view')
        command,visible=placement(rect,self.normal_place)
        if command!=self.applied:
            self.cancel_touches()
            self.send(self.upstream,command+'videoshow main 1\n');self.applied=command
        self.rect=rect;self.until=time.monotonic()+LEASE_SECONDS
        return {'ok':True,'rect':visible}

    def command(self, line):
        if line.startswith('videocfg main main '):
            if self.normal_place != line:self.cancel_touches()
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

    def cancel_touches(self):
        if self.contacts:
            try:
                self.send(self.primary, 'touch main' + ''.join(
                    f' {identifier} cancel {x:.8f} {y:.8f}'
                    for identifier,(x,y) in sorted(self.contacts.items())) + '\n')
            finally:
                self.blocked.update(self.contacts)
                self.contacts.clear()

    def event(self, line):
        if not line.startswith('touch main '):
            self.send(self.primary,line);return []
        try:points=touch_points(line)
        except ValueError:
            self.cancel_touches();return []
        mapped=[]
        for identifier,phase,x,y in points:
            if phase == 'down':self.blocked.discard(identifier)
            if identifier in self.blocked:
                if phase in ('up','cancel'):self.blocked.discard(identifier)
                continue
            if self.rect:
                inside,x,y=touch_position(x,y,self.rect,self.normal_place,self.applied)
                if phase == 'down' and not inside:
                    self.blocked.add(identifier);continue
            if phase != 'down' and identifier not in self.contacts:continue
            if phase == 'down' and len(self.contacts) >= 32:continue
            mapped.append((identifier,phase,x,y))
            if phase in ('up','cancel'):self.contacts.pop(identifier,None)
            else:self.contacts[identifier]=(x,y)
        if mapped:
            self.send(self.primary,'touch main'+''.join(
                f' {identifier} {phase} {x:.8f} {y:.8f}' for identifier,phase,x,y in mapped)+'\n')
        return mapped

    def connection_failed(self, conn):
        was_upstream=conn is self.upstream
        was_primary=conn is self.primary
        self.disconnect(conn)
        if was_upstream:
            # Closing the core side triggers stock LIVI's reconnection and
            # state replay after a compositor restart or slow peer.
            self.disconnect(self.primary)
            self.rect=None;self.applied=None;self.until=0;self.pending=''
            self.blocked.update(self.contacts);self.contacts.clear()
        elif was_primary:
            self.restore();self.pending=''

    def tick(self, timeout=.05):
        if self.primary and self.upstream is None and self.upstream_path.exists():
            conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);conn.settimeout(.2)
            try:
                conn.connect(str(self.upstream_path));self.upstream_path.chmod(0o600);conn.setblocking(False)
                self.upstream=conn
                self.selector.register(conn,selectors.EVENT_READ,'upstream')
                self.buffers[conn]=b''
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
                buffer=self.buffers[conn]+data
                if len(buffer)>LIMIT:self.connection_failed(conn);continue
                while b'\n' in buffer:
                    line,buffer=buffer.split(b'\n',1)
                    if kind=='upstream':self.event(line.decode()+'\n')
                    elif kind=='primary':self.command(line.decode()+'\n')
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
            for conn in (self.primary,self.upstream):
                if conn and self.outgoing.get(conn):self.flush(conn)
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
