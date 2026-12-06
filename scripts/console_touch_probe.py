"""Opt-in native UI check using the installed Goodix/Wayland input path.

Writes one bounded contact to the existing touchscreen event device, then
always releases it. It does not create input devices or alter calibration.
"""
import fcntl
import json
import os
from pathlib import Path
import re
import struct
import threading
import time


class TouchProbe:
    def __init__(self):
        devices=[p for p in Path('/sys/class/input').glob('event*')
                 if (p/'device/name').read_text().strip()=='Goodix Capacitive TouchScreen']
        if len(devices)!=1:raise ValueError('Expected one configured Goodix touchscreen')
        rule=Path('/etc/udev/rules.d/91-unoq-car-touch.rules').read_text()
        match=re.search(r'LIBINPUT_CALIBRATION_MATRIX\}\s*=\s*"([\d.eE+\- ]+)"',rule)
        if not match:raise ValueError('Touch calibration rule unavailable')
        self.matrix=list(map(float,match[1].split()))
        if len(self.matrix)!=6:raise ValueError('Invalid touch calibration')
        config=json.loads((Path.home()/'.config/LIVI/config.json').read_text())
        self.rotation=config.get('displayRotation',{}).get('main',0)
        if self.rotation not in (0,90,180,270):raise ValueError('Unsupported touch rotation')
        self.fd=os.open('/dev/input/'+devices[0].name,os.O_RDWR)
        self.ranges=[]
        for code in (53,54):
            buffer=bytearray(24);fcntl.ioctl(self.fd,0x80184540+code,buffer,True)
            _,low,high,_,_,_=struct.unpack('6i',buffer);self.ranges.append((low,high))
        self.stop=threading.Event();self.worker=None

    def send(self,events):
        now=time.time();sec=int(now);usec=int((now-sec)*1000000)
        data=b''.join(struct.pack('llHHi',sec,usec,*event) for event in [*events,(0,0,0)])
        os.write(self.fd,data)

    def hold(self,x,y,width,height,duration=3.5,move_to=None):
        if not .05 <= duration <= 3.5:raise ValueError('Touch duration outside probe limit')
        if self.worker and self.worker.is_alive():raise ValueError('Touch probe already active')
        def position(x,y):
            u,v=x/width,y/height
            if self.rotation==270:u,v=1-v,u
            elif self.rotation==90:u,v=v,1-u
            elif self.rotation==180:u,v=1-u,1-v
            a,b,c,d,e,f=self.matrix;det=a*e-b*d
            if abs(det)<1e-9:raise ValueError('Touch calibration is singular')
            u,v=((u-c)*e-b*(v-f))/det,(a*(v-f)-d*(u-c))/det
            coords=[round(low+(high-low)*value) for value,(low,high) in zip((u,v),self.ranges)]
            if any(not low<=value<=high for value,(low,high) in zip(coords,self.ranges)):
                raise ValueError('Touch target outside physical sensor range')
            return coords
        coords=position(x,y)
        target=position(*move_to) if move_to else None
        def run():
            try:
                self.send([(3,47,0),(3,57,987),(3,53,coords[0]),(3,54,coords[1]),
                           (3,0,coords[0]),(3,1,coords[1]),(1,330,1)])
                if target:
                    steps=max(2,round(duration/.016))
                    for step in range(1,steps+1):
                        if self.stop.wait(duration/steps):break
                        px,py=[round(a+(b-a)*step/steps) for a,b in zip(coords,target)]
                        self.send([(3,47,0),(3,53,px),(3,54,py),(3,0,px),(3,1,py)])
                else:self.stop.wait(duration)
            finally:self.send([(3,47,0),(3,57,-1),(1,330,0)])
        self.worker=threading.Thread(target=run,daemon=True,name='native-touch-check');self.worker.start()

    def close(self):
        self.stop.set()
        if self.worker:self.worker.join(timeout=1)
        os.close(self.fd)
