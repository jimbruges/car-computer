"""Hardware-independent contracts for motion, sources, recording and OBD diagnostics."""
import json
from pathlib import Path
import sys
import tempfile
import time
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/vehicle-console/python"))
from vehicle_console.motion import Motion, validate_axes
from vehicle_console.recording import Recorder
from vehicle_console.signals import Signals
from vehicle_console.sources import HostClient, ingest_obd, ingest_can
from vehicle_console.console import Console
from carcomputer.diagnostics import decode_codes, decode_readiness, scan
from carcomputer.console_host import ConsoleHost
from carcomputer.elm import ELM


def batch(rows, boot=1, clock=None, available=True):
    return {"v": 1, "source": "modulino-movement", "boot": boot,
            "clock_ms": rows[-1][1] if clock is None and rows else clock or 0,
            "dropped": 0, "available": available, "samples": rows}


class MotionTests(unittest.TestCase):
    def test_stationary_calibration_then_forward_acceleration(self):
        motion = Motion()
        motion.ingest(batch([[0, 0, 0., 0., 1., 0., 0., 0.]]), now=10)
        with patch('vehicle_console.motion.time.monotonic', return_value=10):
            motion.request_calibration()
        for start in range(1, 241, 30):
            rows = [[i, i*10, 0., 0., 1., 0., 0., 0.] for i in range(start, start+30)]
            motion.ingest(batch(rows), now=10+rows[-1][1]/1000)
        self.assertIsNotNone(motion.calibration)
        motion.ingest(batch([[241, 2410, .4, -.2, 1., 0., 0., 0.]]), now=12.41)
        self.assertEqual(motion.snapshot(now=12.41)["relative_g"], [.4, -.2, 0.])
        self.assertFalse(motion.snapshot(now=13)["fresh"])

    def test_moving_calibration_is_rejected(self):
        motion = Motion()
        motion.ingest(batch([[0, 0, 0., 0., 1., 0., 0., 0.]]), now=10)
        with patch('vehicle_console.motion.time.monotonic', return_value=10):
            motion.request_calibration()
        for start in range(1, 241, 30):
            rows = [[i, i*10, .2 if i%2 else -.2, 0., 1., 0., 0., 0.] for i in range(start,start+30)]
            motion.ingest(batch(rows), now=10+rows[-1][1]/1000)
        self.assertIsNone(motion.calibration)
        self.assertIsNotNone(motion.calibration_error)

    def test_sequence_gaps_duplicate_wrap_and_reboot(self):
        motion = Motion()
        motion.ingest(batch([[0xFFFFFFFE,0xFFFFFFF0,0.,0.,1.,0.,0.,0.]]),now=1)
        motion.ingest(batch([[1,20,0.,0.,1.,0.,0.,0.]]),now=1.036)
        self.assertEqual(motion.gaps,2)
        self.assertEqual(motion.ingest(batch([[1,20,0.,0.,1.,0.,0.,0.]]),now=1.1),[])
        motion.calibration={"offset_g":[0,0,1]}
        motion.ingest(batch([[0,10,0.,0.,1.,0.,0.,0.]],boot=2),now=2)
        self.assertEqual(motion.calibration, {"offset_g":[0,0,1]})
        self.assertEqual(motion.sequence,0)

    def test_saved_calibration_survives_console_and_mcu_restart_but_axes_clear_it(self):
        calibration = {'offset_g':[1.,0.,0.], 'axes':[1,2,3], 'calibrated_at':100,
                       'method':'stationary-offset', 'sample_count':200}
        with tempfile.TemporaryDirectory() as directory:
            console = Console(directory)
            console.motion.calibration = calibration
            console.snapshot()
            console.close()
            restored = Console(directory)
            try:
                for boot in (1, 2):
                    restored.motion.ingest(batch([[0,0,1.2,.1,0.,0.,0.,0.]],boot=boot),now=10)
                    values = restored.motion.snapshot(10)['relative_g']
                    self.assertAlmostEqual(values[0], .2)
                    self.assertAlmostEqual(values[1], .1)
                    self.assertEqual(values[2], 0)
                restored.action('axes',{'axes':[2,-1,3]})
                self.assertNotIn('motion_calibration',json.loads(restored.config_path.read_text()))
                self.assertIsNone(restored.motion.snapshot(10)['relative_g'])
            finally:
                restored.close()

    def test_invalid_or_differently_mounted_saved_calibration_is_ignored(self):
        valid = {'offset_g':[0.,0.,1.], 'axes':[1,2,3], 'calibrated_at':100,
                 'method':'stationary-offset', 'sample_count':200}
        for bad in (None, {}, {**valid,'offset_g':[0,0,float('nan')]},
                    {**valid,'offset_g':[0,0,0]}, {**valid,'axes':[2,1,3]},
                    {**valid,'sample_count':1}, {**valid,'calibrated_at':False}):
            self.assertIsNone(Motion(calibration=bad).calibration)

    def test_malformed_stale_or_nonfinite_batches_do_not_mutate_state(self):
        motion=Motion()
        for bad in [batch([[1,1,float('nan'),0,1,0,0,0]]),batch([[1,1,0,0,1,0,0,0]],clock=3000),
                    batch([[1,1,0,0,1,0,0,0]]*33),batch([[True,1,0,0,1,0,0,0]])]:
            with self.assertRaises(ValueError):motion.ingest(bad)
            self.assertIsNone(motion.last)

    def test_mounting_allows_independent_signs_but_requires_distinct_axes(self):
        self.assertEqual(validate_axes([2,-1,3]),[2,-1,3])
        self.assertEqual(validate_axes([1,-2,3]),[1,-2,3])
        self.assertEqual(validate_axes([1,2,-3]),[1,2,-3])
        for axes in ([1,1,3],[1,-1,3],[0,2,3],[True,2,3]):
            with self.assertRaises(ValueError):validate_axes(axes)

    def test_rate_uses_mcu_time_despite_bridge_latency_and_axes_cancel_calibration(self):
        motion = Motion()
        motion.ingest(batch([[1, 0, 0., 0., 1., 0., 0., 0.]]), now=10)
        motion.ingest(batch([[2, 10, 0., 0., 1., 0., 0., 0.]]), now=10.2)
        self.assertEqual(motion.snapshot(now=10.2)["rate_hz"], 100)
        with patch('vehicle_console.motion.time.monotonic', return_value=10.2):
            motion.request_calibration()
        motion.set_axes([2, -1, 3])
        self.assertFalse(motion.calibrating)


class SourceTests(unittest.TestCase):
    def test_can_priority_falls_back_to_fresh_obd_then_expires(self):
        signals=Signals()
        signals.update('speedKph',10,'bluetooth-obd',100,15)
        ingest_can(signals,{"v":1,"source":"mcu-can","values":{"speedKph":12},"ages_ms":{"speedKph":0},"ttl_ms":500},now=100)
        self.assertEqual(signals.snapshot(100.1)['speedKph']['source'],'mcu-can')
        self.assertEqual(signals.snapshot(101)['speedKph']['value'],10)
        self.assertIsNone(signals.snapshot(116)['speedKph']['value'])

    def test_old_snapshot_does_not_refresh_old_obd_data(self):
        signals=Signals()
        data={"obd_connected":True,"updated_at":1000,"telemetry":{"speedKph":10},"field_ages":{"speedKph":14}}
        ingest_obd(signals,data,now=200,wall=1002)
        self.assertIsNone(signals.snapshot(200)['speedKph']['value'])
        data['field_ages']['speedKph']=0
        ingest_obd(signals,data,now=200,wall=1002)
        self.assertEqual(signals.snapshot(200)['speedKph']['age_ms'],2000)

    def test_can_batch_is_atomic_and_unknown_fields_are_rejected(self):
        signals=Signals()
        with self.assertRaises(ValueError):
            ingest_can(signals,{"v":1,"source":"mcu-can","values":{"speedKph":1,"unknown":1},"ages_ms":{"speedKph":0,"unknown":0}})
        self.assertFalse(signals.values)


class DiagnosticTests(unittest.TestCase):
    def test_can_and_legacy_codes(self):
        self.assertEqual(decode_codes('43 02 01 33 03 00\r>', '03', True),['P0133','P0300'])
        self.assertEqual(decode_codes('43 01 33 03 00 00 00\r>', '03', False),['P0133','P0300'])
        self.assertEqual(decode_codes('43 00 00 00 00 00 00\r>', '03', True),[])
        self.assertEqual(decode_codes('4A 01 C1 23\r>', '0A', True),['U0123'])

    def test_indexed_multi_frame_and_truncation(self):
        reply='00A\r0:43 04 01 33 03 00\r1:04 20 01 71\r>'
        self.assertEqual(decode_codes(reply,'03',True),['P0133','P0171','P0300','P0420'])
        for bad in ['NO DATA\r>','43 02 01 33\r>','00A\r0:43 04 01 33\r>', '43 00 FF\r>']:
            with self.assertRaises(ValueError):decode_codes(bad,'03',True)

    def test_readiness_no_reply_is_not_healthy(self):
        result=decode_readiness('41 01 82 07 01 01\r>')
        self.assertTrue(result['mil']);self.assertEqual(result['reported_code_count'],2)
        self.assertFalse(next(x for x in result['monitors'] if x['name']=='Catalyst')['ready'])
        with self.assertRaises(ValueError):decode_readiness('NO DATA>')

    def test_scan_uses_only_allowlisted_read_queries(self):
        class Fake:
            commands=[]
            def command(self,cmd):
                self.commands.append(cmd)
                return {'ATDPN':'A6>','0101':'410100070000>','03':'43000000000000>','07':'47000000000000>','0A':'NO DATA>'}[cmd]
        elm=Fake();result=scan(elm)
        self.assertEqual(elm.commands,['ATDPN','0101','03','07','0A'])
        self.assertEqual(result['codes']['stored']['values'],[])
        self.assertIsNone(result['codes']['permanent']['values'])
        unused=ELM.__new__(ELM)
        for write in ['04','0902','ATSH7E0','2E1234','3101']:
            with self.assertRaises(ValueError):unused.command(write)

    def test_single_owner_scan_queue_and_local_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            host=ConsoleHost();path=Path(directory)/'vehicle.sock';host.start(path)
            try:
                client=HostClient(path)
                self.assertEqual(client.request('scan')['status'],'requested')
                host.perform_scan(None)
                self.assertEqual(client.request('snapshot')['diagnostics']['status'],'unavailable')
                with self.assertRaises(ValueError):host.handle({'op':'raw','command':'04'})
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
            finally:host.close()


class RecordingTests(unittest.TestCase):
    def test_recording_limit_export_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder=Recorder(directory,max_samples=2)
            with self.assertRaises(ValueError):recorder.start(None)
            identifier=recorder.start({'offset_g':[0,0,1],'axes':[1,2,3]})
            sample={'boot':1,'seq':1,'mcu_ms':10,'observed':1.,'raw_g':[.3,0,1],
                    'gyro_dps':[0,0,0],'relative_g':[.3,0,0],'clipped':False}
            recorder.add([sample,sample,sample])
            self.assertIsNone(recorder.active)
            self.assertEqual(recorder.runs()[0]['count'],2)
            self.assertEqual(recorder.runs()[0]['reason'],'sample-limit')
            self.assertEqual(len(recorder.export(identifier).splitlines()),3)
            with self.assertRaises(ValueError):recorder.export('../secret')
            recorder.start({'offset_g':[0,0,1]})
            recorder.db.close() # Simulate power/process loss without orderly stop.
            recovered=Recorder(directory)
            self.assertEqual(recovered.runs()[0]['reason'],'app-restarted')
            recovered.close()

    def test_retention_deletes_old_session_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder=Recorder(directory,max_sessions=2)
            for _ in range(4):recorder.start({'offset_g':[0,0,1]});recorder.stop()
            self.assertEqual(len(recorder.runs()),2);recorder.close()

    def test_no_sensor_means_no_recording_and_no_fake_values(self):
        with tempfile.TemporaryDirectory() as directory:
            console=Console(directory)
            try:
                snapshot=console.snapshot()
                self.assertTrue(all(v['value'] is None for v in snapshot['signals'].values()))
                self.assertIsNone(snapshot['motion']['raw_g'])
                with self.assertRaises(ValueError):console.action('record_start')
            finally:console.close()

    def test_slow_future_can_source_does_not_stall_motion_polling(self):
        entered = threading.Event()
        received = threading.Event()
        release = threading.Event()
        class SlowCan:
            count = 0
            def call(self, name, timeout=None):
                if name == 'vehicle.can_signals':
                    entered.set()
                    release.wait(1)
                    raise TimeoutError('no CAN node')
                self.count += 1
                if self.count >= 3:
                    received.set()
                clock = int(time.monotonic() * 1000) % (1 << 32)
                return batch([[self.count, clock, 0., 0., 1., 0., 0., 0.]])
        with tempfile.TemporaryDirectory() as directory:
            console = Console(directory)
            try:
                console.start(SlowCan(), can_enabled=True)
                self.assertTrue(entered.wait(.5))
                self.assertTrue(received.wait(.7))
                self.assertFalse(release.is_set())
            finally:
                release.set()
                console.close()

    def test_mounting_change_preserves_future_source_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            path.write_text(json.dumps({'can_enabled': True}))
            console = Console(directory)
            try:
                console.action('axes', {'axes': [2, -1, 3]})
                self.assertTrue(json.loads(path.read_text())['can_enabled'])
            finally:
                console.close()


if __name__=='__main__':unittest.main()
