"""Stock compositor forwarding, placement leases, and native window cleanup."""
import importlib.util
import json
import math
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import projection_view
relay=projection_view.relay
RECT={'x':40,'y':180,'w':880,'h':500,'canvas_w':1280,'canvas_h':800}
NORMAL='videocfg main main 0 0 1280 720 1280 720\n'


class GeometryTests(unittest.TestCase):
    def test_touch_mapping_round_trips_the_core_crop_and_clamps_drag_edges(self):
        original='videocfg main main 40 20 1200 680 1280 720\n'
        command,_=relay.placement(RECT,original)
        left,top,vw,vh,tw,th=map(float,command.split()[3:])
        for tx,ty in [(0,0),(640,360),(1280,720)]:
            inside,x,y=relay.touch_position((tx-left)/vw,(ty-top)/vh,RECT,original,command)
            self.assertTrue(inside)
            self.assertAlmostEqual((40+x*1200)/1280,tx/1280)
            self.assertAlmostEqual((20+y*680)/720,ty/720)
        inside,x,y=relay.touch_position(-1,2,RECT,original,command)
        self.assertFalse(inside)
        self.assertAlmostEqual((40+x*1200)/1280,0)
        self.assertAlmostEqual((20+y*680)/720,1)

    def test_malformed_touch_frames_are_rejected(self):
        for line in ['touch main 1 down nan .2','touch main -1 down .1 .2',
                     'touch main 1 jump .1 .2','touch main 1 down .1',
                     'touch main 1 down .1 .2 1 move .2 .3']:
            with self.assertRaises(ValueError):relay.touch_points(line)

    def test_full_plane_fits_preserving_aspect_at_the_requested_position(self):
        for size in [(1280,720),(800,480),(1920,1080),(720,1280)]:
            command,r=relay.placement(RECT,f'videocfg main main 40 20 800 400 {size[0]} {size[1]}\n')
            _,_,_,left,top,vw,vh,tw,th=command.split()
            scale=min(1280/float(vw),800/float(vh))
            self.assertAlmostEqual(float(tw)/float(th),size[0]/size[1])
            self.assertEqual(r['x'],math.floor((1280-float(vw)*scale)/2-float(left)*scale+.5))
            self.assertEqual(r['y'],math.floor((800-float(vh)*scale)/2-float(top)*scale+.5))
            self.assertLessEqual(r['w'],RECT['w']);self.assertLessEqual(r['h'],RECT['h'])
            self.assertEqual(r['w'],math.floor(float(tw)*scale+.5))

    def test_malformed_and_unbounded_geometry_is_rejected(self):
        for value in [None,[],{**RECT,'command':'other'},{**RECT,'x':-1},{**RECT,'w':99999},
                      {**RECT,'x':float('nan')},{**RECT,'h':True},{**RECT,'canvas_w':500}]:
            with self.assertRaises(ValueError):relay.rectangle(value)
        for value in ['videocfg main cluster 0 0 1 1 1 1','videocfg main main 0 0 1 1 nan 1',
                      'videocfg main main 0 0 1 1 0 1']:
            with self.assertRaises(ValueError):relay.placement(RECT,value)

    def test_original_binary_uses_resources_not_removed_appdir(self):
        with patch.dict(os.environ,{'LIVI_RESOURCES':'/mounted/resources'},clear=True):
            self.assertEqual(relay.native_compositor(),Path('/mounted/resources/compositor/livi-compositor'))


class RelaySocketTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir='/private/tmp' if Path('/private/tmp').exists() else '/tmp')
        self.root=Path(self.temp.name)
        self.app=relay.Relay(self.root/'public',self.root/'private',self.root/'native')
        self.sockets=[]
        self.server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.server.bind(str(self.root/'native'));self.server.listen();self.server.setblocking(False)
        self.sockets.append(self.server)
        self.core=self.connect('public');self.pump()
        self.native,_=self.server.accept();self.native.setblocking(False);self.sockets.append(self.native)
        self.native.sendall(b'ui wayland-0 -\npanel main 1280 800 200 100\n');self.pump()
        self.assertTrue(self.read(self.core).startswith(b'ui wayland-0'))

    def tearDown(self):
        self.app.close()
        for conn in self.sockets:conn.close()
        self.temp.cleanup()

    def connect(self,name):
        conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);conn.connect(str(self.root/name));conn.setblocking(False)
        self.sockets.append(conn);return conn

    def pump(self):
        for _ in range(12):self.app.tick(0)

    def read(self,conn):
        data=b''
        while True:
            try:
                chunk=conn.recv(65536)
                if not chunk:return data
                data+=chunk
            except BlockingIOError:return data

    def command(self,line):
        self.core.sendall(line.encode());self.pump();return self.read(self.native)

    def request(self,value):
        conn=self.connect('private');conn.sendall((json.dumps(value)+'\n').encode());self.pump()
        return json.loads(self.read(conn))

    def test_private_placement_keeps_stock_connection_and_events(self):
        self.assertEqual(self.command(NORMAL),NORMAL.encode())
        original=self.app.upstream
        result=self.request({'op':'place','rect':RECT})
        self.assertTrue(result['ok']);self.assertIs(self.app.upstream,original)
        self.assertIn(b'videoshow main 1\n',self.read(self.native))
        self.native.sendall(b'bound main\ntouch main 0 down .1 .2\n');self.pump()
        # A touch outside the visible picture never reaches Android Auto.
        self.assertEqual(self.read(self.core),b'bound main\n')
        self.assertEqual(self.command('fullscreen main 1\n'),b'fullscreen main 1\n')
        self.assertEqual((self.root/'private').stat().st_mode&0o777,0o600)

    def test_fragmented_multitouch_maps_and_releases_contacts(self):
        self.command(NORMAL);result=self.request({'op':'place','rect':RECT});self.read(self.native)
        left,top,vw,vh,tw,th=map(float,self.app.applied.split()[3:])
        x=(tw/2-left)/vw;y=(th/2-top)/vh
        self.native.sendall(f'touch main 0 down {x} '.encode());self.pump()
        self.assertEqual(self.read(self.core),b'')
        self.native.sendall(f'{y}\ntouch main 0 move {x} {y} 1 down {x} {y}\n'.encode());self.pump()
        lines=self.read(self.core).decode().splitlines()
        self.assertEqual(len(lines),2)
        for point in relay.touch_points(lines[-1]):
            self.assertAlmostEqual(point[2],.5,places=3);self.assertAlmostEqual(point[3],.5,places=3)
        self.native.sendall(b'touch main 0 up -2 2 1 move .5 .5\n');self.pump()
        points=relay.touch_points(self.read(self.core).decode())
        self.assertEqual(points[0],(0,'up',0.,1.))
        self.assertNotIn(0,self.app.contacts);self.assertIn(1,self.app.contacts)

    def test_native_window_touch_bridge_maps_real_screen_positions(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        left,top,vw,vh,tw,th=map(float,self.app.applied.split()[3:])
        x,y=(tw/2-left)/vw,(th/2-top)/vh
        for phase in ('down','move','up'):
            result=self.request({'op':'touch','rect':RECT,'points':[{'id':2,'phase':phase,'x':x,'y':y}]})
            self.assertTrue(result['ok'])
            self.assertEqual(relay.touch_points(self.read(self.core).decode()),[(2,phase,.5,.5)])
        status=self.request({'op':'status'})
        self.assertEqual(status['native_touch_frames'],3)
        self.assertEqual(status['native_touch_contacts'],{'down':1,'move':1,'up':1,'cancel':0})
        self.assertFalse(self.app.contacts)

    def test_native_touches_reject_expired_or_changed_view_and_invalid_payload(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        touch={'op':'touch','rect':RECT,'points':[{'id':0,'phase':'down','x':.375,'y':.538}]}
        for bad in [{**touch,'rect':{**RECT,'x':41}}, {**touch,'points':[{'id':True,'phase':'down','x':.3,'y':.4}]},
                    {**touch,'points':[{'id':0,'phase':'down','x':float('nan'),'y':.4}]}, {**touch,'extra':True}]:
            self.assertFalse(self.request(bad)['ok'])
        self.assertEqual(self.read(self.core),b'')
        self.app.until=0;self.pump()
        self.assertFalse(self.request(touch)['ok'])

    def test_expiry_cancels_gesture_and_suppresses_moves_until_release(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        self.native.sendall(b'touch main 0 down .375 .538\n');self.pump();self.read(self.core)
        self.app.until=0;self.pump()
        self.assertIn(b'0 cancel',self.read(self.core))
        self.native.sendall(b'touch main 0 move .5 .5\ntouch main 0 up .5 .5\n');self.pump()
        self.assertEqual(self.read(self.core),b'')
        self.native.sendall(b'touch main 0 down .5 .5\n');self.pump()
        self.assertIn(b'0 down',self.read(self.core))

    def test_renewing_same_view_does_not_reconfigure_video(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        until=self.app.until
        self.assertTrue(self.request({'op':'place','rect':RECT})['ok'])
        self.assertGreaterEqual(self.app.until,until)
        self.assertEqual(self.read(self.native),b'')

    def test_stop_and_expiry_restore_the_latest_core_geometry_and_visibility(self):
        self.command(NORMAL+'videoshow main 1\n');self.request({'op':'place','rect':RECT});self.read(self.native)
        latest='videocfg main main 12 20 800 400 1600 900\n'
        changed=self.command(latest+'videoshow main 0\n')
        self.assertNotIn(latest.encode(),changed);self.assertTrue(changed.endswith(b'videoshow main 1\n'))
        self.request({'op':'stop'})
        self.assertEqual(self.read(self.native),(latest+'videoshow main 0\n').encode())
        self.request({'op':'place','rect':RECT});self.read(self.native)
        self.app.until=0;self.pump()
        self.assertEqual(self.read(self.native),(latest+'videoshow main 0\n').encode())
        self.assertIsNone(self.app.rect)

    def test_fragmented_lines_and_multiple_commands_survive_startup(self):
        self.core.sendall(b'videocfg main ma');self.pump();self.assertEqual(self.read(self.native),b'')
        self.assertEqual(self.command('in 0 0 1280 720 1280 720\nvideoshow main 0\n'),(NORMAL+'videoshow main 0\n').encode())
        self.app.disconnect(self.app.upstream)
        self.app.command('fullscreen main 1\n');self.pump()
        native,_=self.server.accept();native.setblocking(False);self.sockets.append(native)
        self.assertEqual(self.read(native),b'fullscreen main 1\n')

    def test_upstream_loss_closes_core_so_stock_livi_replays_state(self):
        self.native.close();self.pump()
        self.assertIsNone(self.app.primary);self.assertIsNone(self.app.upstream)
        self.assertEqual(self.core.recv(1),b'')
        self.core=self.connect('public');self.pump()
        native,_=self.server.accept();native.setblocking(False);self.sockets.append(native)
        native.sendall(b'ui wayland-0 -\n');self.pump()
        self.assertEqual(self.read(self.core),b'ui wayland-0 -\n')
        self.assertIsNone(self.app.normal_place)

    def test_primary_loss_restores_projection_and_new_core_can_connect(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        self.core.close();self.pump()
        self.assertEqual(self.read(self.native),(NORMAL+'videoshow main 0\n').encode())
        self.assertFalse(self.request({'op':'place','rect':RECT})['ok'])

    def test_backpressure_during_restore_recovers_without_killing_the_relay(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        self.app.outgoing[self.app.upstream]=bytearray(b'x'*relay.LIMIT)
        self.app.restore()
        self.assertIsNone(self.app.upstream);self.assertIsNone(self.app.primary)
        self.assertIsNone(self.app.rect)
        self.core=self.connect('public');self.pump()
        self.assertIsNotNone(self.app.primary);self.assertIsNotNone(self.app.upstream)

    def test_expiring_gesture_with_a_blocked_core_recovers(self):
        self.command(NORMAL);self.request({'op':'place','rect':RECT});self.read(self.native)
        self.native.sendall(b'touch main 0 down .375 .538\n');self.pump();self.read(self.core)
        self.app.outgoing[self.app.primary]=bytearray(b'x'*relay.LIMIT)
        self.app.until=0;self.pump()
        self.assertIsNone(self.app.primary);self.assertIsNone(self.app.rect)
        self.assertFalse(self.app.contacts)

    def test_bad_requests_do_not_displace_core(self):
        self.command(NORMAL)
        for request in [{'op':'other'},{'op':'place','rect':{**RECT,'x':-1}},{'op':'stop','extra':True},[]]:
            self.assertFalse(self.request(request)['ok'])
        conn=self.connect('private');conn.sendall(b'{broken}\n');self.pump()
        self.assertFalse(json.loads(self.read(conn))['ok'])
        self.assertEqual(self.command('fullscreen main 1\n'),b'fullscreen main 1\n')


class NativeLeaseTests(unittest.TestCase):
    def test_aa_exit_releases_portal_without_reopening_projection(self):
        exited=threading.Event();attempts=[];changes=[]
        def request(app,value):
            attempts.append(value)
            return {'ok':True,'rect':{'x':40,'y':180,'w':880,'h':495}}
        def changed(value):
            changes.append(value)
            if value.get('exited'):exited.set()
        # The UI may still be in front while the initial projection command
        # is being processed. Only a return after seeing AA is an exit.
        with patch.object(projection_view.ProjectionView,'request',request), \
             patch.object(projection_view,'projection_front',side_effect=['livi','projection','livi']), \
             patch.object(projection_view,'open_page') as opened:
            app=projection_view.ProjectionView('/run/user/1000',changed)
            try:
                app.submit({'op':'place','rect':RECT})
                self.assertTrue(exited.wait(2))
                app.worker.join(timeout=1)
                self.assertFalse(app.worker.is_alive())
                self.assertIsNone(app.rect)
                opened.assert_called_once_with('projection')
                self.assertEqual(attempts[-1],{'op':'stop'})
                self.assertEqual(changes[-1],{'ok':False,'exited':True})
            finally:app.close()

    def test_front_read_failure_does_not_hide_working_projection(self):
        failed=threading.Event();recovered=threading.Event();changes=[]
        def front():
            if not failed.is_set():
                failed.set();raise OSError('Core temporarily unavailable')
            recovered.set();return 'projection'
        with patch.object(projection_view.ProjectionView,'request',return_value={'ok':True,'rect':{'x':40,'y':180,'w':880,'h':495}}), \
             patch.object(projection_view,'projection_front',side_effect=front), \
             patch.object(projection_view,'open_page'):
            app=projection_view.ProjectionView('/run/user/1000',changes.append)
            try:
                app.submit({'op':'place','rect':RECT})
                self.assertTrue(recovered.wait(2))
                self.assertTrue(app.worker.is_alive())
                self.assertTrue(changes[-1]['ok'])
                self.assertFalse(any(v.get('exited') for v in changes))
            finally:app.close()

    def test_disconnected_relay_retries_without_spinning(self):
        first=threading.Event();second=threading.Event();attempts=[]
        def request(app,value):
            if value['op']=='place':
                attempts.append(value)
                (first if len(attempts)==1 else second).set()
            raise OSError('Disconnected')
        with patch.object(projection_view.ProjectionView,'request',request),patch.object(projection_view,'open_page'):
            app=projection_view.ProjectionView('/run/user/1000',lambda _:None)
            try:
                app.submit({'op':'place','rect':RECT});self.assertTrue(first.wait(1))
                self.assertFalse(second.wait(.15));self.assertTrue(second.wait(.7))
            finally:app.close()

    def test_native_input_wakes_worker_and_stop_cancels_held_contact(self):
        placed=threading.Event();touched=threading.Event();stopped=threading.Event();attempts=[]
        def request(app,value):
            attempts.append(value)
            if value['op']=='place':placed.set()
            if value['op']=='touch':touched.set()
            if value['op']=='stop':stopped.set()
            return {'ok':True,'rect':{'x':40,'y':180,'w':880,'h':495}}
        with patch.object(projection_view.ProjectionView,'request',request),patch.object(projection_view,'open_page'):
            app=projection_view.ProjectionView('/run/user/1000',lambda _:None)
            try:
                app.submit({'op':'place','rect':RECT});self.assertTrue(placed.wait(2))
                app.submit({'op':'touch','points':[{'id':0,'phase':'down','x':.4,'y':.5}]})
                self.assertTrue(touched.wait(.25))
                self.assertEqual(next(v for v in attempts if v['op']=='touch')['rect'],RECT)
                app.submit({'op':'stop'});self.assertTrue(stopped.wait(2))
                count=len(attempts);app.submit({'op':'touch','points':[{'id':0,'phase':'up','x':.4,'y':.5}]})
                self.assertEqual(len(attempts),count)
            finally:app.close()

    def test_repeated_failed_placement_does_not_repeatedly_navigate_livi_and_closes_lease(self):
        placed=threading.Event()
        attempts=[]
        def request(app,value):
            attempts.append(value)
            if len(attempts)>=2:placed.set()
            return {'ok':False}
        with patch.object(projection_view.ProjectionView,'request',request),patch.object(projection_view,'open_page') as opened:
            app=projection_view.ProjectionView('/run/user/1000',lambda _:None)
            try:
                app.submit({'op':'place','rect':RECT})
                self.assertTrue(placed.wait(2))
                opened.assert_called_once_with('projection')
            finally:app.close()
        self.assertEqual(attempts[-1],{'op':'stop'})

    def test_leaving_page_stops_lease_and_does_not_send_more_placements(self):
        placed=threading.Event();stopped=threading.Event();attempts=[]
        def request(app,value):
            attempts.append(value)
            (placed if value['op']=='place' else stopped).set()
            return {'ok':True,'rect':{'x':40,'y':180,'w':880,'h':495}}
        with patch.object(projection_view.ProjectionView,'request',request),patch.object(projection_view,'open_page'):
            app=projection_view.ProjectionView('/run/user/1000',lambda _:None)
            try:
                app.submit({'op':'place','rect':RECT});self.assertTrue(placed.wait(2))
                app.submit({'op':'stop'});self.assertTrue(stopped.wait(2))
            finally:app.close()
        self.assertEqual([v['op'] for v in attempts],['place','stop'])


if __name__=='__main__':unittest.main()
