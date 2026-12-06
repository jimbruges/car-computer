"""Car capability evidence, saved instruments and observation-based CSV sessions."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/vehicle-console/python'))
from carcomputer.capabilities import Capabilities
from carcomputer.state import State
from vehicle_console.vehicle import layout, validate_layout
from vehicle_console.signals import Signals
from vehicle_console.vehicle_recording import VehicleRecorder
from vehicle_console.console import Console


def reading(at, value=10, source='bluetooth-obd'):
    return {'speedKph': {'value': value, 'observed': at, 'source': source, 'fresh': True}}


class CapabilityTests(unittest.TestCase):
    def test_pages_include_every_supported_component_without_inventing_absent_sensors(self):
        profile=Capabilities.empty()
        for field in ('rpm','speedKph','coolantC','loadPct','mapKpa','iatC','throttlePct','milLive','o2B1S1V','o2B1S1TrimPct','distanceClearKm'):
            profile['fields'][field].update(supported=True,status='supported')
        signals=Signals().snapshot()
        result=layout({},signals,profile,False,set())
        self.assertLessEqual(len(result['fields']),6)
        self.assertEqual(len(result['page_fields']),11)
        self.assertIn('milLive',result['page_fields'])
        self.assertNotIn('batteryV',result['page_fields'])
        custom=layout({'vehicle':{'mode':'custom','fields':['mapKpa','rpm']}},signals,profile,False,set())
        self.assertEqual(custom['page_fields'][:2],['mapKpa','rpm'])
        self.assertEqual(set(custom['page_fields']),set(result['page_fields']))
    def test_old_history_is_evidence_of_readings_not_an_unsupported_mask(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(directory)
            state.save({'obd_connected': True, 'obd_address': 'adapter', 'updated_at': 100,
                        'telemetry': {'speedKph': 0, 'fuelPct': None, 'rpm': 700}})
            caps = Capabilities(Path(directory), state.db);caps.select('adapter')
            profile = caps.snapshot()
            self.assertEqual(profile['fields']['speedKph']['last_seen'], 100)
            self.assertIsNone(profile['fields']['fuelPct']['supported'])
            self.assertFalse(profile['support_known'])
            self.assertEqual(state.values, {})
            state.close()

    def test_support_changes_drop_previous_vehicle_evidence_and_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(directory)
            caps = Capabilities(Path(directory), state.db);caps.select('adapter')
            caps.connected({5,12,13,15,17})
            caps.reading(15, True);caps.reading(17, False)
            self.assertEqual(caps.snapshot()['fields']['throttlePct']['status'], 'no-valid-response')
            self.assertFalse(caps.snapshot()['fields']['fuelPct']['supported'])
            caps.connected({13});caps.save()
            restored = Capabilities(Path(directory), state.db);restored.select('adapter')
            self.assertIsNone(restored.snapshot()['fields']['iatC']['last_seen'])
            self.assertEqual(restored.snapshot()['supported_pids'], [13])
            restored.select('other');self.assertIsNone(restored.snapshot())
            state.close()

    def test_automatic_vehicle_uses_five_actual_fields_and_is_stable_while_disconnected(self):
        profile = Capabilities.empty()
        for name in ('speedKph','rpm','coolantC','iatC','throttlePct'):
            profile['fields'][name]['last_seen'] = 100
        signals = Signals().snapshot()
        auto = layout({}, signals, profile, False, set())
        self.assertEqual(auto['fields'], ['speedKph','rpm','coolantC','iatC','throttlePct'])
        self.assertEqual(signals['speedKph']['value'], None)
        custom = layout({'vehicle': {'mode':'custom','fields':['iatC','batteryV']}}, signals, profile, False, set())
        self.assertEqual(custom['fields'], ['iatC','batteryV'])
        live = signals['gear'];live.update(value=3, fresh=True, source='mcu-can')
        self.assertIn('gear', layout({}, signals, profile, True, set())['fields'])

    def test_layout_validates_order_and_persists_without_losing_other_settings(self):
        for bad in ({'mode':'auto','fields':[]},{'mode':'custom','fields':['rpm','rpm']},
                    {'mode':'custom','fields':['bogus']},{'mode':'auto','fields':['rpm'],'extra':1}):
            with self.assertRaises(ValueError):validate_layout(bad)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'settings.json';path.write_text(json.dumps({'theme':'renaultsport'}))
            app=Console(directory)
            app.action('vehicle_layout',{'mode':'custom','fields':['iatC','rpm']});app.close()
            app=Console(directory)
            self.assertEqual(app.snapshot()['vehicle']['fields'], ['iatC','rpm'])
            self.assertEqual(app.settings['theme'], 'renaultsport');app.close()

    def test_race_automatic_prioritises_instruments_and_replaces_missing_fields(self):
        profile = Capabilities.empty()
        for field in ('speedKph','rpm','iatC'):
            profile['fields'][field]['last_seen'] = 100
        signals = Signals().snapshot()
        automatic = layout({}, signals, profile, False, set(), 'race_instruments')
        self.assertEqual(automatic['fields'], ['speedKph','rpm','iatC'])
        self.assertEqual(automatic['maximum'], 4)
        profile['fields']['throttlePct']['supported'] = True
        profile['fields']['coolantC']['supported'] = True
        # Advertised support alone does not establish a working reading.
        self.assertEqual(layout({}, signals, profile, True, set(), 'race_instruments')['fields'],
                         ['speedKph','rpm','iatC'])
        profile['fields']['throttlePct']['last_seen'] = 100
        profile['fields']['coolantC']['last_seen'] = 100
        automatic = layout({}, signals, profile, True, set(), 'race_instruments')
        self.assertEqual(automatic['fields'], ['speedKph','rpm','throttlePct','coolantC'])
        profile['fields']['coolantC']['supported'] = False
        self.assertEqual(layout({}, signals, profile, False, set(), 'race_instruments')['fields'],
                         ['speedKph','rpm','throttlePct','iatC'])

    def test_advertised_voltage_without_a_reply_is_not_an_available_instrument(self):
        profile = Capabilities.empty()
        field = profile['fields']['batteryV']
        field.update(supported=True, status='waiting')
        signals = Signals().snapshot()
        for status in ('waiting', 'no-valid-response'):
            field['status'] = status
            result = layout({},signals,profile,True,set())
            voltage = next(item for item in result['catalog'] if item['id']=='batteryV')
            self.assertFalse(voltage['available'])
            self.assertNotIn('batteryV', result['fields'])
            self.assertIn('batteryV', result['page_fields'])
        field.update(last_seen=100, status='valid')
        self.assertIn('batteryV',layout({},signals,profile,True,set())['fields'])
        field['status'] = 'no-valid-response'
        self.assertNotIn('batteryV',layout({},signals,profile,True,set())['fields'])
        self.assertIn('batteryV',layout({},signals,profile,False,set())['fields'])

    def test_race_custom_layout_is_independent_of_vehicle_and_measurement_config(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Console(directory)
            app.action('vehicle_layout', {'mode':'custom','fields':['speedKph','coolantC']})
            config = app.race.config.copy()
            app.race.launch_status = 'armed'
            app.action('race_layout', {'mode':'custom','fields':['iatC','batteryV','throttlePct','fuelPct']})
            self.assertEqual(app.race.launch_status, 'armed')
            self.assertEqual(app.race.config, config)
            self.assertEqual(app.snapshot()['race_instruments']['fields'], ['iatC','batteryV','throttlePct','fuelPct'])
            self.assertEqual(app.snapshot()['vehicle']['fields'], ['speedKph','coolantC'])
            for bad in ({'mode':'custom','fields':['speedKph','rpm','coolantC','iatC','batteryV']},
                        {'mode':'custom','fields':['rpm','rpm']}, {'mode':'custom','fields':[]}):
                with self.assertRaises(ValueError):app.action('race_layout',bad)
            app.close()
            restored = Console(directory)
            self.assertEqual(restored.snapshot()['race_instruments']['fields'], ['iatC','batteryV','throttlePct','fuelPct'])
            self.assertEqual(restored.snapshot()['vehicle']['fields'], ['speedKph','coolantC'])
            restored.close()


class VehicleLoggingTests(unittest.TestCase):
    def test_log_has_no_buffered_repeated_or_stale_samples_and_marks_gaps(self):
        with tempfile.TemporaryDirectory() as directory:
            log=VehicleRecorder(Path(directory))
            identifier=log.start(reading(9),now=10,wall=100)
            log.add(reading(9),now=10,wall=100)
            log.add(reading(11),now=11,wall=101)
            log.add(reading(11),now=12,wall=102)
            log.add({},now=13,wall=103);log.add({},now=14,wall=104)
            log.add(reading(15,20,'mcu-can'),now=15,wall=105)
            log.add(reading(100,99),now=16,wall=106) # Future data rejected.
            rows=list(csv.DictReader(io.StringIO(log.export(identifier))))
            self.assertEqual(len(rows),3)
            self.assertEqual([r['status'] for r in rows], ['valid','unavailable','valid'])
            self.assertEqual([r['source'] for r in rows], ['bluetooth-obd','bluetooth-obd','mcu-can'])
            self.assertEqual(rows[0]['elapsed_s'],'1.0');self.assertEqual(rows[1]['value'],'')
            log.close()

    def test_limits_retention_restart_and_export_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            log=VehicleRecorder(Path(directory),max_sessions=2,max_samples=2,max_seconds=10)
            with self.assertRaises(ValueError):log.start({},now=0)
            log.start(reading(0),now=0)
            log.add(reading(1),now=1);log.add(reading(2),now=2)
            self.assertIsNone(log.active);self.assertEqual(log.runs()[0]['reason'],'sample-limit')
            log.start(reading(3),now=3);log.add(reading(14),now=14)
            self.assertEqual(log.runs()[0]['reason'],'time-limit')
            identifier=log.start(reading(15),now=15)
            self.assertEqual(len(log.runs()),2)
            log.db.close()
            recovered=VehicleRecorder(Path(directory));self.assertEqual(recovered.runs()[0]['reason'],'app-restarted')
            with self.assertRaises(ValueError):recovered.export('../config')
            self.assertEqual(len(recovered.export(identifier).splitlines()),1)
            recovered.close()
