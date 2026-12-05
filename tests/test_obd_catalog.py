"""Extended current-data decoding, capability evidence and polling latency."""
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/vehicle-console/python'))
from carcomputer.capabilities import Capabilities
from carcomputer.bridge import projection_telemetry
from carcomputer.elm import ELM, decode_many, raw_current_data
from carcomputer.pids import PID_DEFINITIONS, FIELDS
from carcomputer.polling import PollSchedule
from carcomputer.state import State
from vehicle_console.catalog import FIELD_METADATA
from vehicle_console.console import Console
from vehicle_console.sources import ingest_obd
from vehicle_console.signals import Signals
from vehicle_console.vehicle import layout


class DecoderTests(unittest.TestCase):
    def test_classic_pid_pages_have_decoders_and_match_packaged_app_metadata(self):
        self.assertTrue({pid for pid in range(1, 0x60) if pid % 32} <= set(PID_DEFINITIONS))
        self.assertEqual(len(FIELDS), len(set(FIELDS)))
        self.assertEqual(set(FIELDS), set(FIELD_METADATA) - {'gear'})
        for definition in PID_DEFINITIONS.values():
            for item in definition['fields']:
                decoder = item['decoder']
                self.assertGreater(decoder['count'], 0)
                self.assertLessEqual(decoder['start'] + decoder['count'], definition['size'])
                self.assertGreater(decoder['divisor'], 0)

    def test_load_pressure_advance_fuel_trims_and_pedal_are_in_correct_units(self):
        vectors = [(4, 'FF', 'loadPct', 100), (6, '60', 'stftB1Pct', -25),
                   (7, 'A0', 'ltftB1Pct', 25), (0x0A, '64', 'fuelPressureKpa', 300),
                   (0x0B, '28', 'mapKpa', 40), (0x0E, '94', 'timingAdvanceDeg', 10),
                   (0x10, '03E8', 'mafGps', 10), (0x1F, '0E10', 'engineRuntimeS', 3600),
                   (0x44, '8000', 'commandLambda', 1), (0x49, 'FF', 'pedalDPct', 100),
                   (0x5C, '7D', 'oilC', 85), (0x5D, '6900', 'injectionTimingDeg', 0),
                   (0x5E, '00C8', 'fuelRateLph', 10), (0x61, '7D', 'torqueDemandPct', 0)]
        for pid, payload, field, expected in vectors:
            with self.subTest(pid=pid):
                self.assertAlmostEqual(decode_many(f'41{pid:02X}{payload}\r>', pid)[field], expected)

    def test_oxygen_fans_out_and_unavailable_trim_does_not_hide_valid_voltage(self):
        self.assertEqual(decode_many('41148060\r>', 0x14), {'o2B1S1V': .64, 'o2B1S1TrimPct': -25})
        self.assertEqual(decode_many('411580FF\r>', 0x15), {'o2B1S2V': .64})
        self.assertEqual(decode_many('412480002000\r>', 0x24), {'o2Wide1Lambda': 1, 'o2Wide1V': 1})
        self.assertEqual(decode_many('413480008000\r>', 0x34), {'o2Current1Lambda': 1, 'o2Current1Ma': 0})
        self.assertEqual(decode_many('413480007F00\r>', 0x34)['o2Current1Ma'], -1)
        self.assertEqual(decode_many('4132FFFC\r>', 0x32)['evapPressurePa'], -1)
        self.assertEqual(decode_many('413201FF\r>', 0x32)['evapPressurePa'], 127.75)

    def test_status_masks_and_multiple_fuel_systems_are_not_combined(self):
        result = decode_many('41018307A500\r>', 1)
        self.assertEqual(result['milLive'], 1)
        self.assertEqual(result['dtcCountLive'], 3)
        self.assertEqual(result['monitorSupport'], 0xA5)
        self.assertEqual(decode_many('41030200\r>', 3), {'fuelStatus1': 2})
        self.assertEqual(decode_many('41030300\r>', 3), {})
        self.assertEqual(decode_many('415501FF\r>', 0x55)['secondaryShortB3Pct'], 99.21875)

    def test_invalid_truncated_and_conflicting_replies_cannot_publish_any_metric(self):
        for pid in (4, 0x14, 0x24, 0x34, 0x64):
            size = PID_DEFINITIONS[pid]['size']
            good = f'41{pid:02X}' + '00' * size
            for reply in ('NO DATA\r>', good[:-2]+'\r>', good+'00\r>', good+'\r'+good[:-2]+'01\r>'):
                self.assertEqual(decode_many(reply, pid), {})
            self.assertTrue(decode_many(good+'\r'+good+'\r>', pid))
        self.assertEqual(decode_many('41670123\r>', 0x67), {})
        self.assertTrue(raw_current_data('41 67 01 23\r>', 0x67))
        self.assertFalse(raw_current_data('NO DATA\r>', 0x67))

    def test_discovery_follows_all_advertised_pages_without_querying_unadvertised_pids(self):
        class FakeSocket:
            def __init__(self): self.commands = []; self.reply = b''
            def settimeout(self, _): pass
            def connect(self, _): pass
            def close(self): pass
            def sendall(self, command):
                name = command.decode().strip(); self.commands.append(name)
                replies = {'0100': '410080000001>', '0120': '412000000001>',
                           '0140': '414000000001>', '0160': '416080000000>'}
                self.reply = replies.get(name, 'OK>').encode()
            def recv(self, _): return self.reply
        sock = FakeSocket()
        with patch('carcomputer.elm.socket.socket', return_value=sock), patch('carcomputer.elm.socket.AF_BLUETOOTH', 31, create=True), patch('carcomputer.elm.socket.BTPROTO_RFCOMM', 3, create=True):
            elm = ELM('AA:BB:CC:DD:EE:FF')
            self.assertEqual(elm.pids, [1, 0x61])
            self.assertEqual([cmd for cmd in sock.commands if cmd.startswith('01')], ['0100','0120','0140','0160'])
            elm.close()


class EvidenceAndPollingTests(unittest.TestCase):
    def test_expanded_host_values_do_not_change_stock_projection_telemetry_contract(self):
        values={'speedKph':0,'rpm':1000,'coolantC':None,'gps':None,'ts':123,'o2B1S1V':.64,'mapKpa':40}
        projected=projection_telemetry(values)
        self.assertEqual(projected,{'speedKph':0,'rpm':1000,'coolantC':None,'gps':None,'ts':123})
        self.assertEqual(values['mapKpa'],40)

    def test_new_fields_survive_profile_upgrade_and_component_observations_stay_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(directory)
            path = Path(directory)/'obd-profiles.json'
            path.write_text(json.dumps({'adapter': {'support_known': True, 'supported_pids': [4,0x14], 'fields': {}, 'last_seen': 100}}))
            caps = Capabilities(Path(directory), state.db); caps.select('adapter')
            self.assertTrue(caps.snapshot()['fields']['loadPct']['supported'])
            self.assertFalse(caps.snapshot()['fields']['mapKpa']['supported'])
            caps.reading(0x14, {'o2B1S1V': .5})
            self.assertIsNotNone(caps.snapshot()['fields']['o2B1S1V']['last_seen'])
            self.assertIsNone(caps.snapshot()['fields']['o2B1S1TrimPct']['last_seen'])
            displayed=layout({},Signals().snapshot(),caps.snapshot(),True,set())
            voltage=next(item for item in displayed['catalog'] if item['id']=='o2B1S1V')
            trim=next(item for item in displayed['catalog'] if item['id']=='o2B1S1TrimPct')
            self.assertTrue(voltage['available']);self.assertFalse(trim['available'])
            caps.connected({4,0x67}); self.assertEqual(caps.snapshot()['raw_only_pids'], ['0167'])
            caps.reading(0x67, {}); state.close()

    def test_extended_polling_keeps_speed_rpm_first_and_eventually_visits_every_pid(self):
        pids = list(PID_DEFINITIONS); schedule = PollSchedule()
        plans = [schedule.plan(pids, False, now=100) for _ in range(len(pids))]
        self.assertTrue(all(plan[:2]==[0x0D,0x0C] and len(plan)<=5 for plan in plans))
        self.assertEqual({pid for plan in plans for pid in plan}, set(pids))
        schedule.result(0x14, False, now=100)
        self.assertTrue(all(0x14 not in schedule.plan(pids, True, now=110) for _ in range(len(pids))))
        self.assertIn(0x14, {pid for _ in range(len(pids)) for pid in schedule.plan(pids, True, now=131)})
        schedule.result(0x14, True, now=131)
        self.assertNotIn(0x14, schedule.retry_at)

    def test_decoded_fields_reach_app_trip_picker_and_csv_without_faking_support(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(Path(directory)/'host'); app = Console(Path(directory)/'app')
            try:
                readings = decode_many('41148060\r>', 0x14)
                for field, value in readings.items(): state.update(field, value, now=100)
                state.raw_reading(0x14, '41148060\r>', readings)
                snap = state.snapshot(15, True, now=100)
                ingest_obd(app.signals, snap, now=100, wall=snap['updated_at'])
                signals = app.signals.snapshot(100)
                self.assertEqual(signals['o2B1S1V']['value'], .64)
                self.assertEqual(signals['o2B1S1TrimPct']['value'], -25)
                app.trip.reset(now=99); app.trip.signals(signals, now=100)
                self.assertEqual(app.trip.snapshot(100)['vehicle']['o2B1S1V']['max'], .64)
                profile = Capabilities.empty(); profile['fields']['o2B1S1V']['supported'] = True
                self.assertIn('o2B1S1V', layout({}, signals, profile, True, set())['fields'])
                identifier = app.vehicle_recorder.start(signals, now=99)
                for field, value in readings.items(): app.signals.update(field, value, 'bluetooth-obd', 101, 15)
                app.vehicle_recorder.add(app.signals.snapshot(101), now=101)
                rows=list(csv.DictReader(io.StringIO(app.export_vehicle(identifier))))
                self.assertEqual({row['field'] for row in rows}, set(readings))
                app.obd_raw=state.raw_pids; exported=app.obd_evidence(); exported['raw_pids'].clear()
                self.assertTrue(app.obd_raw)
            finally: app.close(); state.close()

    def test_raw_evidence_is_bounded_and_preserved_in_host_history(self):
        with tempfile.TemporaryDirectory() as directory:
            state=State(directory)
            state.raw_reading(0x67,'4167'+'00'*1000, {})
            state.save(state.snapshot(15, True))
            data=json.loads((Path(directory)/'latest.json').read_text())
            self.assertEqual(len(data['obd_raw']['0167']['reply']),512)
            self.assertTrue(data['obd_raw']['0167']['truncated'])
            state.close()

    def test_full_catalog_state_stays_inside_native_readiness_response_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            app=Console(directory)
            try:
                state=app.snapshot()
                self.assertLess(len(json.dumps(state).encode()),128*1024)
                self.assertEqual(state['race_instruments']['catalog_source'],'vehicle')
                self.assertNotIn('catalog',state['race_instruments'])
                self.assertEqual(len(state['vehicle']['catalog']),len(FIELD_METADATA))
                self.assertFalse(any('decoder' in item for item in state['readings']['catalog']))
            finally:app.close()


if __name__=='__main__': unittest.main()
