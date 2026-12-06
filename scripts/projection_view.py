"""Native window's leased view of LIVI's existing main video plane."""
import importlib.util
import json
import math
from pathlib import Path
import socket
import threading
import time
from collections import deque

from livi_ipc import connect, open_page

spec=importlib.util.spec_from_file_location("projection_relay",Path(__file__).with_name("livi-compositor-relay.py"))
relay=importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


def projection_front():
    # Session video remains active when AA returns to the receiver's UI.
    # Read only the front selection; the IPC welcome also contains secrets.
    with connect('UNO Q Navigation exit', timeout=.5) as (_, welcome):
        return (welcome.get('state', {}).get('front') or {}).get('main')


class ProjectionView:
    def __init__(self, runtime, changed):
        self.path=Path(runtime)/'livi/vehicle-projection.sock'
        self.changed=changed
        self.lock=threading.Lock()
        self.rect=None
        self.inputs=deque()
        self.stop_event=threading.Event()
        self.wake=threading.Event()
        self.worker=threading.Thread(target=self.run,daemon=True,name='projection-view')
        self.worker.start()

    def request(self, value):
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(.5);conn.connect(str(self.path))
            conn.sendall((json.dumps(value)+'\n').encode())
            with conn.makefile('rb') as stream:data=stream.readline(4097)
        if len(data)>4096 or not data.endswith(b'\n'):raise ValueError('Invalid projection response')
        result=json.loads(data)
        if not isinstance(result,dict) or type(result.get('ok')) is not bool:
            raise ValueError('Invalid projection response')
        if value['op']=='place' and result['ok']:
            r=result.get('rect')
            if not isinstance(r,dict) or set(r)!={'x','y','w','h'}:
                raise ValueError('Invalid projection placement')
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in r.values()) or r['x']<0 or r['y']<0 or r['w']<=0 or r['h']<=0 or r['x']+r['w']>value['rect']['canvas_w'] or r['y']+r['h']>value['rect']['canvas_h']:
                raise ValueError('Invalid projection placement')
        return result

    def submit(self, value):
        if isinstance(value,dict) and value.get('op') in ('touch','touch_cancel'):
            expected={'op','points'} if value['op']=='touch' else {'op'}
            if set(value)!=expected:raise ValueError('Invalid native touch request')
            if value['op']=='touch':relay.touch_frame(value['points'])
            with self.lock:
                if self.rect is None:return
                request={**value,'rect':self.rect.copy()}
                move=value['op']=='touch' and all(p['phase']=='move' for p in value['points'])
                if move and self.inputs and self.inputs[-1]['op']=='touch' and all(p['phase']=='move' for p in self.inputs[-1]['points']):
                    self.inputs[-1]=request
                elif len(self.inputs)>=64:
                    self.inputs.clear();self.inputs.append({'op':'touch_cancel','rect':self.rect.copy()})
                else:self.inputs.append(request)
            self.wake.set();return
        if value == {'op':'stop'}:rect=None
        elif isinstance(value,dict) and set(value)=={'op','rect'} and value['op']=='place':
            # Share the relay's exact dimension validation without permitting
            # arbitrary compositor commands or executable paths.
            rect=relay.rectangle(value['rect'])
        else:raise ValueError('Invalid native projection request')
        with self.lock:
            if rect!=self.rect:self.inputs.clear()
            self.rect=rect
        self.wake.set()

    def run(self):
        opened=False
        attempted=False
        last=None
        next_place=0
        placed=None
        seen_projection=False
        next_front=0
        exited=False
        while not self.stop_event.is_set():
            self.wake.clear()
            with self.lock:
                rect=self.rect
                inputs=list(self.inputs);self.inputs.clear()
            try:
                if rect:
                    if not opened:
                        open_page('projection');opened=True
                    attempted=True
                    if rect!=placed or time.monotonic()>=next_place:
                        result=self.request({'op':'place','rect':rect})
                        placed=rect;next_place=time.monotonic()+.5
                    else:result=last
                    if result.get('ok') and time.monotonic()>=next_front:
                        next_front=time.monotonic()+.5
                        try:front=projection_front()
                        except (OSError,ValueError,RuntimeError):front=None
                        if front=='projection':seen_projection=True
                        elif front=='livi' and seen_projection:
                            # AA's receiver/exit action leaves its video session
                            # alive. Release the aperture before closing the
                            # Console so the whole LIVI UI becomes visible.
                            exited=True;break
                    for request in inputs:
                        if request['rect']==rect:
                            answer=self.request(request)
                            if not answer['ok']:raise ValueError('Touch view unavailable')
                else:
                    if attempted:self.request({'op':'stop'})
                    opened=False;attempted=False;placed=None;result={'ok':False}
                    seen_projection=False;next_front=0
            except (OSError,ValueError):
                result={'ok':False}
                next_place=time.monotonic()+.5
            if result != last:
                self.changed(result);last=result
            self.wake.wait(max(0,min(.5,next_place-time.monotonic())) if rect else .5)
        try:
            if attempted:self.request({'op':'stop'})
        except (OSError,ValueError):pass
        if exited:
            self.stop_event.set()
            with self.lock:
                self.rect=None;self.inputs.clear()
            self.changed({'ok':False,'exited':True})

    def close(self):
        self.stop_event.set();self.wake.set();self.worker.join(timeout=3)
