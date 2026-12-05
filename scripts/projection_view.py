"""Native window's leased view of LIVI's existing main video plane."""
import importlib.util
import json
import math
from pathlib import Path
import socket
import threading

from livi_ipc import open_page

spec=importlib.util.spec_from_file_location("projection_relay",Path(__file__).with_name("livi-compositor-relay.py"))
relay=importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


class ProjectionView:
    def __init__(self, runtime, changed):
        self.path=Path(runtime)/'livi/vehicle-projection.sock'
        self.changed=changed
        self.lock=threading.Lock()
        self.rect=None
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
        if value == {'op':'stop'}:rect=None
        elif isinstance(value,dict) and set(value)=={'op','rect'} and value['op']=='place':
            # Share the relay's exact dimension validation without permitting
            # arbitrary compositor commands or executable paths.
            rect=relay.rectangle(value['rect'])
        else:raise ValueError('Invalid native projection request')
        with self.lock:self.rect=rect
        self.wake.set()

    def run(self):
        opened=False
        attempted=False
        last=None
        while not self.stop_event.is_set():
            with self.lock:rect=self.rect
            try:
                if rect:
                    if not opened:
                        open_page('projection');opened=True
                    attempted=True
                    result=self.request({'op':'place','rect':rect})
                else:
                    if attempted:self.request({'op':'stop'})
                    opened=False;attempted=False;result={'ok':False}
            except (OSError,ValueError):
                result={'ok':False}
            if result != last:
                self.changed(result);last=result
            self.wake.wait(.5);self.wake.clear()
        try:
            if attempted:self.request({'op':'stop'})
        except (OSError,ValueError):pass

    def close(self):
        self.stop_event.set();self.wake.set();self.worker.join(timeout=3)
