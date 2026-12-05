"""Independent display overrides, extension slots and saved-setting boundaries."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'apps/vehicle-console/python'))
from vehicle_console.console import Console
from vehicle_console.readings import CATALOG, METRICS, saved_overrides, update_override


class ReadingSlotTests(unittest.TestCase):
    def test_all_signal_motion_performance_lap_and_diagnostic_metrics_are_registered(self):
        self.assertEqual(len(CATALOG),len(METRICS))
        self.assertTrue({'rpm','forwardG','horizontalG','gyroX','time100','launchDistance','lapBest','codeCount'}<=METRICS)
        self.assertTrue(all(item['label'] and item['group'] for item in CATALOG))

    def test_per_slot_changes_persist_and_leave_timers_mounting_and_logging_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            app=Console(directory)
            try:
                app.action('vehicle_layout',{'mode':'custom','fields':['speedKph','rpm']})
                app.action('race_layout',{'mode':'custom','fields':['rpm','coolantC']})
                app.race.launch_status='armed';config=app.race.config.copy();axes=app.motion.axes.copy()
                for slot,metric in [('projection-rpm','coolantC'),('forward','rpm'),('time-100','leftG'),('lap-best','speedKph'),('mil','batteryV'),('future-tab-readout','gyroX')]:
                    app.action('reading_slot',{'slot':slot,'metric':metric})
                self.assertEqual(app.race.launch_status,'armed');self.assertEqual(app.race.config,config)
                self.assertEqual(app.motion.axes,axes)
                self.assertIsNone(app.recorder.active);self.assertIsNone(app.vehicle_recorder.active)
                snap=app.snapshot()
                self.assertEqual(snap['vehicle']['fields'],['speedKph','rpm'])
                self.assertEqual(snap['race_instruments']['fields'],['rpm','coolantC'])
                self.assertEqual(snap['readings']['overrides']['projection-rpm'],'coolantC')
                snap['readings']['catalog'][0]['label']='changed'
                self.assertNotEqual(app.snapshot()['readings']['catalog'][0]['label'],'changed')
            finally:app.close()
            app=Console(directory)
            try:
                self.assertEqual(app.snapshot()['readings']['overrides']['future-tab-readout'],'gyroX')
                app.action('reading_slot',{'slot':'projection-rpm','metric':None})
                self.assertNotIn('projection-rpm',app.snapshot()['readings']['overrides'])
                self.assertEqual(app.snapshot()['readings']['overrides']['forward'],'rpm')
            finally:app.close()

    def test_malformed_requests_cannot_change_existing_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            app=Console(directory)
            try:
                app.action('reading_slot',{'slot':'projection-rpm','metric':'rpm'})
                before=json.dumps(app.settings,sort_keys=True)
                for bad in [{},{'slot':'x','metric':'no-such-metric'},{'slot':'../settings','metric':'rpm'},
                            {'slot':'x'*81,'metric':'rpm'},{'slot':False,'metric':'rpm'},
                            {'slot':'x','metric':[]},{'slot':'x','metric':'rpm','extra':True}]:
                    with self.assertRaises(ValueError):app.action('reading_slot',bad)
                    self.assertEqual(json.dumps(app.settings,sort_keys=True),before)
            finally:app.close()

    def test_saved_overrides_are_bounded_and_invalid_entries_are_ignored(self):
        self.assertEqual(saved_overrides({'reading_overrides':[]} ),{})
        self.assertEqual(saved_overrides({'reading_overrides':{'../file':'rpm','good':'rpm','bad':'other'}}),{'good':'rpm'})
        settings={}
        for i in range(128):update_override(settings,{'slot':f'slot-{i}','metric':'rpm'})
        with self.assertRaises(ValueError):update_override(settings,{'slot':'extra','metric':'rpm'})
        update_override(settings,{'slot':'slot-0','metric':'forwardG'})
        update_override(settings,{'slot':'slot-1','metric':None})
        update_override(settings,{'slot':'extra','metric':'rpm'})
        self.assertEqual(len(saved_overrides(settings)),128)


if __name__=='__main__':unittest.main()
