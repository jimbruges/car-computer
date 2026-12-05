"""Race timing behaviour, source loss, GPS gates and uncalibrated motion."""
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/vehicle-console/python'))
from vehicle_console.race import RaceMonitor, speed_sample, validate_config
from vehicle_console.motion import Motion
from vehicle_console.sources import gps_fix, ingest_obd
from vehicle_console.signals import Signals
from vehicle_console.console import Console
from carcomputer.console_host import ConsoleHost
from carcomputer.polling import PollSchedule
from carcomputer.state import read_gps


def signals(at, speed, source='bluetooth-obd'):
    return {'speedKph':{'fresh':True,'observed':at,'value':speed,'source':source,'age_ms':0}}


class RaceTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.race=RaceMonitor(self.directory.name,{'distance_m':400,'shift_rpm':6500})

    def stationary(self):
        for i in range(6): self.race.tick(signals(i*.5,0),now=i*.5)

    def test_arm_requires_confirmed_standstill_and_rejects_stale_speed(self):
        self.race.tick(signals(0,0),now=0)
        with self.assertRaises(ValueError):self.race.arm(0)
        self.stationary();self.race.arm(2.5)
        self.race.tick(signals(2.5,0),now=5)
        self.assertEqual(self.race.launch_status,'invalid')

    def test_launch_threshold_interpolation_and_distance_have_sampling_limits(self):
        self.stationary();self.race.arm(2.5)
        # 10 km/h each second, equivalent to 2.78 m/s². Start at the last zero.
        for i in range(1,19): self.race.tick(signals(2.5+i,i*10),now=2.5+i)
        self.assertEqual(self.race.launch_status,'complete')
        run=self.race.results[-1]
        self.assertAlmostEqual(run['times']['0_100_kph']['seconds'],10)
        self.assertAlmostEqual(run['times']['0_60_mph']['seconds'],9.656064)
        self.assertAlmostEqual(run['times']['distance']['seconds'],math.sqrt(288),places=5)
        self.assertGreaterEqual(run['times']['0_100_kph']['sampling_window_s'],1)
        reopened=RaceMonitor(self.directory.name)
        self.assertEqual(reopened.results[-1]['status'],'complete')
        self.assertEqual(reopened.launch_status,'idle')

    def test_speed_targets_after_distance_finish_in_same_interval_are_not_saved(self):
        self.race.config={'distance_m':100,'shift_rpm':0}
        self.stationary();self.race.arm(2.5)
        for i,speed in enumerate([20,40,60,80,80,80,100],start=1):
            self.race.tick(signals(2.5+i,speed),now=2.5+i)
        self.assertEqual(self.race.launch_status,'complete')
        run=self.race.results[-1]
        self.assertNotIn('0_100_kph',run['times'])
        self.assertNotIn('0_60_mph',run['times'])
        self.assertIn('0_30_mph',run['times'])
        self.assertEqual(run['distance_m'],100)
        self.assertLess(run['top_speed_kph'],100)
        self.assertAlmostEqual(run['average_speed_kph'],100/run['times']['distance']['seconds']*3.6)

    def test_all_milestones_use_separate_thresholds_and_quarter_is_exact(self):
        self.race.config={'distance_m':402.336,'shift_rpm':0}
        self.stationary();self.race.arm(2.5)
        for i in range(1,20):self.race.tick(signals(2.5+i,i*10),now=2.5+i)
        run=self.race.results[-1];times=run['times']
        self.assertAlmostEqual(times['0_30_mph']['seconds'],4.828032)
        self.assertAlmostEqual(times['0_30_kph']['seconds'],3)
        self.assertAlmostEqual(times['0_50_kph']['seconds'],5)
        self.assertLess(times['0_60_mph']['seconds'],times['0_100_kph']['seconds'])
        self.assertLess(times['eighth_mile']['seconds'],times['quarter_mile']['seconds'])
        self.assertAlmostEqual(times['quarter_mile']['seconds'],math.sqrt(402.336*.72),places=5)
        self.assertAlmostEqual(run['top_speed_kph'],10*times['quarter_mile']['seconds'],places=5)
        self.assertNotIn('1000_m',times)

    def test_legacy_default_migrates_once_and_later_distance_choices_persist(self):
        path=Path(self.directory.name)/'settings.json'
        path.write_text(json.dumps({'race':{'distance_m':400,'shift_rpm':6500},'axes':[1,-2,3]}))
        c=Console(self.directory.name)
        self.assertEqual(c.race.config['distance_m'],402.336)
        self.assertEqual(c.settings['axes'],[1,-2,3])
        c.action('race_config',{'distance_m':400,'shift_rpm':6500});c.close()
        c=Console(self.directory.name)
        self.assertEqual(c.race.config['distance_m'],400);c.close()

    def test_accelerometer_identifies_onset_but_does_not_create_speed(self):
        self.stationary();self.race.arm(2.5)
        self.race.motion([{'relative_g':[.2,0,0],'clipped':False,'observed':2.7},
                          {'relative_g':[.2,0,0],'clipped':False,'observed':2.85}])
        self.race.tick(signals(3,10),now=3)
        self.assertEqual(self.race.launch['start_method'],'accelerometer onset')
        self.assertEqual(self.race.launch['started'],2.7)
        self.race.tick({},now=5.1)
        self.assertEqual(self.race.launch_status,'invalid')
        self.assertEqual(self.race.results[-1]['status'],'invalid')

    def test_repeated_samples_do_not_integrate_distance(self):
        self.stationary();self.race.arm(2.5)
        self.race.tick(signals(3,10),now=3)
        distance=self.race.launch['distance_m']
        for now in [3.1,3.2,3.3]:self.race.tick(signals(3,10),now=now)
        self.assertEqual(self.race.launch['distance_m'],distance)

    def test_source_change_and_impossible_speed_jump_invalidate(self):
        for change in [signals(3.5,20,'mcu-can'),signals(3.5,250)]:
            self.race=RaceMonitor(self.directory.name)
            self.stationary();self.race.arm(2.5)
            self.race.tick(signals(3,10),now=3)
            self.race.tick(change,now=3.5)
            self.assertEqual(self.race.launch_status,'invalid')

    def test_manual_laps_work_without_speed_and_mark_distance_unavailable(self):
        self.race.start_laps('manual',now=10)
        self.race.tick({},now=11)
        self.race.mark_lap(now=70)
        self.assertEqual(self.race.laps[-1]['seconds'],60)
        self.assertFalse(self.race.laps[-1]['distance_complete'])
        self.race.stop_laps(80)
        self.assertFalse(self.race.snapshot({}, {},now=80)['laps']['active'])

    def fix(self, at, north, east=0, accuracy=3):
        return {'lat':north/111194.9266,'lng':east/111194.9266,'heading':0,'speedMs':10,
                'accuracyM':accuracy,'observed':at,'fixTs':at*1000}

    def test_gps_laps_cross_same_direction_with_width_and_rearm_limits(self):
        self.race.set_gate(self.fix(1,0),now=1)
        self.race.tick({},self.fix(2,-10),now=2)
        self.race.start_laps('gps',now=2)
        for at,north in [(3,-10),(4,10),(5,-1),(6,1)]:self.race.tick({},self.fix(at,north),now=at)
        self.assertEqual(self.race.laps,[]) # Oscillation cannot make a short lap.
        for at in range(7,18):self.race.tick({},self.fix(at,-20),now=at)
        self.race.tick({},self.fix(18,-10),now=18)
        self.race.tick({},self.fix(19,10),now=19)
        self.assertEqual(len(self.race.laps),1)
        self.assertAlmostEqual(self.race.laps[0]['seconds'],15)
        self.assertEqual(self.race.laps[0]['sampling_window_s'],1)
        self.race.tick({},None,now=22)
        self.assertIsNone(self.race.lap)

    def test_gps_rejects_wide_crossings_reverse_crossings_bad_accuracy_and_jumps(self):
        self.race.set_gate(self.fix(1,0),now=1)
        self.race.tick({},self.fix(2,-10,40),now=2);self.race.start_laps('gps',now=2)
        for at,north in [(3,-10),(4,10),(5,-10)]:self.race.tick({},self.fix(at,north,40),now=at)
        self.assertIsNone(self.race.lap['lap_at'])
        self.race.tick({},self.fix(6,200),now=6)
        self.assertIsNone(self.race.lap)
        with self.assertRaises(ValueError):self.race.set_gate(self.fix(7,0,accuracy=30),now=7)

    def test_shift_cue_and_gear_are_not_inferred_from_absent_data(self):
        s={'rpm':{'value':6600,'fresh':True,'age_ms':100}}
        self.assertTrue(self.race.snapshot(s,{},now=1)['shift'])
        s['rpm']['age_ms']=1600
        self.assertFalse(self.race.snapshot(s,{},now=1)['shift'])
        self.assertIsNone(self.race.snapshot({}, {},now=1)['rpm'])

    def test_config_validation_and_console_settings_persist(self):
        for data in [{'distance_m':400,'shift_rpm':True},{'distance_m':999,'shift_rpm':6500},{'distance_m':400,'shift_rpm':6500,'cmd':'x'}]:
            with self.assertRaises(ValueError):validate_config(data)
        c=Console(self.directory.name)
        c.action('race_config',{'distance_m':402.336,'shift_rpm':7000});c.close()
        reopened=Console(self.directory.name)
        try:self.assertEqual(reopened.snapshot()['race']['config'],{'distance_m':402.336,'shift_rpm':7000})
        finally:reopened.close()


class RaceSourceTests(unittest.TestCase):
    def test_raw_motion_is_visible_before_calibration_and_axes_are_applied(self):
        m=Motion([2,-1,3])
        m.ingest({'v':1,'source':'modulino-movement','boot':1,'clock_ms':1,'dropped':0,'available':True,
                  'samples':[[1,1,.2,.3,.9,0.,0.,0.]]},now=1)
        s=m.snapshot(1)
        self.assertIsNone(s['relative_g']);self.assertEqual(s['mapped_raw_g'],[.3,-.2,.9])
        self.assertIsNone(m.snapshot(2)['mapped_raw_g'])

    def test_new_calibration_applies_immediately_and_axes_cannot_show_old_g(self):
        m=Motion()
        m.ingest({'v':1,'source':'modulino-movement','boot':1,'clock_ms':1,'dropped':0,'available':True,
                  'samples':[[1,1,.2,.3,.9,0.,0.,0.]]},now=1)
        m.calibration={'offset_g':[.2,.3,.9]}
        self.assertEqual(m.snapshot(1)['relative_g'],[0,0,0])
        m.set_axes([2,-1,3])
        self.assertIsNone(m.snapshot(1)['relative_g'])
        self.assertEqual(m.snapshot(1)['mapped_raw_g'],[.3,-.2,.9])

    def test_single_lateral_sign_flip_persists_and_invalidates_calibration(self):
        with tempfile.TemporaryDirectory() as directory:
            console=Console(directory)
            console.motion.calibration={'offset_g':[0,0,1]}
            console.action('axes',{'axes':[1,-2,3]})
            self.assertIsNone(console.motion.calibration)
            console.close()
            reopened=Console(directory)
            try:
                self.assertEqual(reopened.motion.axes,[1,-2,3])
                reopened.motion.ingest({'v':1,'source':'modulino-movement','boot':1,'clock_ms':1,'dropped':0,'available':True,
                    'samples':[[1,1,0,.25,1,0,0,0]]},now=1)
                self.assertEqual(reopened.motion.snapshot(1)['mapped_raw_g'],[0,-.25,1])
            finally: reopened.close()

    def test_host_sample_timestamp_survives_repeated_snapshots(self):
        s=Signals()
        data={'obd_connected':True,'updated_at':1000,'telemetry':{'speedKph':20},'field_ages':{'speedKph':.2},'field_observed':{'speedKph':199.8}}
        ingest_obd(s,data,now=200,wall=1000)
        ingest_obd(s,data,now=200.5,wall=1000.5)
        self.assertEqual(s.snapshot(200.5)['speedKph']['observed'],199.8)

    def test_external_gps_is_independent_of_obd_and_requires_fresh_fix(self):
        snapshot={'obd_connected':False,'telemetry':{'gps':{'lat':0,'lng':0,'fixTs':1000000,'speedMs':20,'accuracyM':3,'heading':0}}}
        gps=gps_fix(snapshot,now=10,wall=1000)
        self.assertEqual(speed_sample({},gps,10)[1],72)
        self.assertIsNone(gps_fix(snapshot,now=13,wall=1003))
        snapshot['telemetry']['gps']['lat']=float('nan')
        self.assertIsNone(gps_fix(snapshot,now=10,wall=1000))

    def test_fast_poll_lease_expires_and_all_slow_pids_continue(self):
        host=ConsoleHost();schedule=PollSchedule();supported=[5,12,13,15,17]
        with patch('carcomputer.console_host.time.monotonic',return_value=100):
            host.handle({'op':'performance_poll'});self.assertTrue(host.performance_active())
        with patch('carcomputer.console_host.time.monotonic',return_value=111):self.assertFalse(host.performance_active())
        plans=[schedule.plan(supported,True) for _ in range(3)]
        self.assertTrue(all(plan[:2]==[13,12] for plan in plans))
        self.assertEqual({plan[2] for plan in plans},{5,15,17})
        self.assertEqual(schedule.plan(supported,False),supported)

    def test_gps_file_preserves_optional_speed_accuracy_and_heading(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'gps.json';p.write_text(json.dumps({'lat':0,'lng':0,'ts':1000,'speedMs':5,'accuracyM':3,'heading':0}))
            self.assertEqual(read_gps(p,15,1000)['speedMs'],5)
            p.write_text(json.dumps({'lat':0,'lng':0,'ts':1000,'speedMs':float('nan'),'accuracyM':-1}))
            self.assertNotIn('speedMs',read_gps(p,15,1000))
