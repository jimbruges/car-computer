"""Saved scans and the confirmation/single-owner boundary around Mode 04."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from carcomputer.console_host import ConsoleHost
from carcomputer.diagnostics import clear
from carcomputer.dtc import describe, database
from carcomputer.fault_history import FaultHistory
from carcomputer.elm import ELM, decode_many
from carcomputer.diagnostics import scan


def report():
    return {'scanned_at': time.time(), 'codes': {'stored': {'status':'ok','values':['P0300']}},
            'readiness': None}


class FakeELM:
    def __init__(self):self.clears=0;self.speed=0;self.rpm=0;self.pressure=102;self.load=100
    def read(self, pid):
        return {13:('speedKph',self.speed),12:('rpm',self.rpm),11:('mapKpa',self.pressure),4:('loadPct',self.load)}[pid]
    def clear_codes(self):self.clears+=1;return '44>'


class DiagnosticActionTests(unittest.TestCase):
    def prepare(self, host, elm=None):
        if elm is None:
            elm = FakeELM()
            values = (host.latest or {}).get('telemetry', {})
            elm.speed, elm.rpm = values.get('speedKph'), values.get('rpm')
            elm.pressure, elm.load = values.get('mapKpa',102), values.get('loadPct',100)
        result = host.handle({'op':'clear_prepare'})
        if result.get('status') == 'requested':
            host.perform_scan(elm)
            result = host.handle({'op':'clear_prepare'})
        return result

    def test_fast_snapshot_keeps_observation_ages_and_excludes_static_payloads(self):
        host=ConsoleHost();self.connected(host)
        host.latest.update(obd_profile={'large':'catalog'},obd_raw={'large':'evidence'},field_observed={'rpm':100})
        result=host.handle({'op':'snapshot_fast'})
        self.assertEqual(result['snapshot']['field_observed'],{'rpm':100})
        self.assertEqual(result['snapshot']['field_ages']['rpm'],0)
        self.assertNotIn('obd_profile',result['snapshot'])
        self.assertNotIn('settings',result)
        result['snapshot']['telemetry']['rpm']=999
        self.assertEqual(host.latest['telemetry']['rpm'],0)
        self.assertEqual(host.handle({'op':'snapshot'})['snapshot']['obd_profile'],{'large':'catalog'})
    def held_connected(self,host,rpm=206,pressure=102,load=100):
        self.connected(host,rpm=rpm)
        with host.lock:
            host.latest['telemetry'].update(mapKpa=pressure,loadPct=load)
            host.latest['field_ages'].update(mapKpa=0,loadPct=0)

    def test_held_rpm_requires_explicit_physical_confirmation_and_stable_owner_queries(self):
        host=ConsoleHost();self.held_connected(host);self.scan(host)
        preparation=self.prepare(host)
        self.assertTrue(preparation['engine_off_confirmation_required'])
        self.assertEqual(preparation['reported_rpm'],206)
        token=preparation['confirmation']
        with self.assertRaises(ValueError):host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        token=self.prepare(host)['confirmation']
        host.handle({'op':'clear_codes','payload':{'confirmation':token,'engine_off':True}})
        elm=FakeELM();elm.rpm=206
        with patch('carcomputer.console_host.time.sleep') as pause, patch('carcomputer.console_host.scan',return_value=report()):host.perform_scan(elm)
        self.assertEqual(elm.clears,1);self.assertEqual(pause.call_count,2)
        self.assertEqual(host.latest['telemetry']['rpm'],206)

    def test_held_rpm_guard_rejects_vacuum_idle_or_changing_cranking_readings(self):
        host=ConsoleHost();self.held_connected(host);self.scan(host)
        for rpm,pressure,load in ((700,102,100),(206,40,100),(206,102,40),(0.1,102,100)):
            self.held_connected(host,rpm,pressure,load)
            with self.assertRaises(ValueError):self.prepare(host)
        self.held_connected(host)
        host.latest['field_ages']['mapKpa']=16
        self.assertTrue(self.prepare(host)['engine_off_confirmation_required'])
        host.clear_confirmation = None
        self.held_connected(host)
        token=self.prepare(host)['confirmation']
        host.handle({'op':'clear_codes','payload':{'confirmation':token,'engine_off':True}})
        elm=FakeELM();elm.rpm=206
        reads=iter([('speedKph',0),('rpm',206),('mapKpa',102),('loadPct',100),('speedKph',0),('rpm',207),('mapKpa',102),('loadPct',100)])
        elm.read=lambda pid:next(reads)
        with patch('carcomputer.console_host.time.sleep'):host.perform_scan(elm)
        self.assertEqual(elm.clears,0)
        self.assertEqual(host.diagnostics['status'],'error')

    def connected(self, host, speed=0, rpm=0, age=0):
        host.publish({'obd_address':'adapter','obd_connected':True,'updated_at':time.time(),
                      'telemetry': {'speedKph':speed,'rpm':rpm},'field_ages':{'speedKph':age,'rpm':age}})

    def scan(self, host):
        host.handle({'op':'scan'})
        with patch('carcomputer.console_host.scan',side_effect=lambda elm: report()):host.perform_scan(FakeELM())

    def test_offline_database_and_manufacturer_fallback_are_explicit(self):
        self.assertGreater(len(database()),9000)
        self.assertIn('Misfire',describe('P0300')['title'])
        self.assertTrue(describe('P0133')['description'])
        self.assertIn('manufacturer',describe('P1234')['description'])
        with self.assertRaises(ValueError):describe('P0300\n04')

    def test_previous_scan_survives_restart_failed_scans_and_disconnection(self):
        with tempfile.TemporaryDirectory() as directory:
            host=ConsoleHost(state_directory=directory);self.connected(host);self.scan(host)
            saved=host.diagnostics['report']
            host.handle({'op':'scan'});host.perform_scan(None)
            self.assertEqual(host.diagnostics['report'],saved)
            restored=ConsoleHost(state_directory=directory)
            self.assertEqual(restored.diagnostics['report'],saved)
            self.assertEqual(restored.diagnostics['status'],'saved')
            self.connected(restored)
            with self.assertRaises(ValueError):self.prepare(restored)

    def test_confirmed_clear_is_queued_rechecked_once_and_rescanned(self):
        with tempfile.TemporaryDirectory() as directory:
            host=ConsoleHost(state_directory=directory);self.connected(host);self.scan(host)
            elm=FakeELM();token=self.prepare(host)['confirmation']
            request={'op':'clear_codes','payload':{'confirmation':token}}
            host.handle(request);self.assertEqual(elm.clears,0)
            with self.assertRaises(ValueError):host.handle(request)
            with patch('carcomputer.console_host.scan',side_effect=lambda elm: report()):host.perform_scan(elm)
            self.assertEqual(elm.clears,1)
            self.assertEqual(host.diagnostics['clear']['status'],'acknowledged')
            self.assertTrue((Path(directory)/'diagnostics-before-clear.json').exists())
            host.perform_scan(elm);self.assertEqual(elm.clears,1)

    def test_missing_moving_running_expired_and_changed_connection_never_clear(self):
        host=ConsoleHost();elm=FakeELM()
        with self.assertRaises(ValueError):self.prepare(host)
        self.connected(host);self.scan(host)
        for speed,rpm,age in ((1,0,0),(0,700,0)):
            self.connected(host,speed,rpm,age)
            with self.assertRaises(ValueError):self.prepare(host)
        self.connected(host);token=self.prepare(host)['confirmation']
        host.clear_confirmation['expires']=0
        with self.assertRaises(ValueError):host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        token=self.prepare(host)['confirmation']
        host.publish({'obd_connected':False})
        with self.assertRaises(ValueError):host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        self.connected(host);self.scan(host)
        token=self.prepare(host)['confirmation'];host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        elm.rpm=700;host.perform_scan(elm)
        self.assertEqual(elm.clears,0);self.assertEqual(host.diagnostics['status'],'error')

    def test_stale_background_readings_are_refreshed_without_clearing_or_scanning(self):
        host=ConsoleHost();self.held_connected(host);self.scan(host)
        host.latest['updated_at']-=30
        host.latest['field_ages'].update(speedKph=30,rpm=30,mapKpa=60,loadPct=60)
        elm=FakeELM();elm.rpm=244
        with patch('carcomputer.console_host.scan') as scan:
            pending=host.handle({'op':'clear_prepare'})
            self.assertEqual(pending['status'],'requested')
            self.assertIsNone(host.clear_confirmation)
            self.assertEqual(host.handle({'op':'clear_prepare'}),pending)
            host.perform_scan(elm)
            ready=host.handle({'op':'clear_prepare'})
            self.assertEqual(ready['reported_rpm'],244)
            self.assertTrue(ready['engine_off_confirmation_required'])
            scan.assert_not_called()
            self.assertEqual(elm.clears,0)

    def test_fresh_unavailable_moving_and_running_owner_replies_refuse_preparation(self):
        for speed,rpm in ((None,0),(0,None),(1,0),(0,700)):
            host=ConsoleHost();self.connected(host);self.scan(host)
            elm=FakeELM();elm.speed,elm.rpm=speed,rpm
            with self.assertRaises(ValueError):self.prepare(host,elm)
            self.assertIsNone(host.clear_confirmation)
            self.assertEqual(elm.clears,0)

    def test_connection_change_during_owner_preparation_invalidates_result(self):
        host=ConsoleHost();self.connected(host);self.scan(host)
        elm=FakeELM()
        def read(pid):
            if pid==12:host.publish({'obd_connected':False})
            return {13:('speedKph',0),12:('rpm',0)}[pid]
        elm.read=read
        host.handle({'op':'clear_prepare'});host.perform_scan(elm)
        self.assertIsNone(host.clear_confirmation)
        self.assertEqual(host.diagnostics['status'],'error')
        self.assertEqual(elm.clears,0)

    def test_ambiguous_clear_acknowledgement_never_becomes_success(self):
        for reply in ('NO DATA>','44FF>','04>','7F0422>'):
            elm=FakeELM();elm.clear_codes=lambda:reply
            with self.assertRaises(ValueError):clear(elm)

    def test_socket_does_not_offer_an_arbitrary_command_or_skip_confirmation(self):
        host=ConsoleHost()
        for request in ({'op':'clear_codes'}, {'op':'clear_codes','payload':{'confirmation':'made-up'}},
                        {'op':'clear_codes','payload':{'confirmation':'x','command':'04'}},
                        {'op':'raw','command':'04'}):
            with self.assertRaises(ValueError):host.handle(request)


class FaultContextTests(unittest.TestCase):
    def test_freeze_frame_is_frame_zero_only_and_never_decoded_as_live_data(self):
        self.assertEqual(decode_many('020C00\r420C0003D0\r>',12,freeze=True),{'rpm':244})
        self.assertEqual(decode_many('420C0003D0>',12),{})
        for text in ('420C0103D0>','420C0003>','420C0003D0\r420C000338>','7E804420C0003D0>'):
            self.assertEqual(decode_many(text,12,freeze=True),{})
        elm=ELM.__new__(ELM)
        with patch.object(elm,'_exchange',return_value='NO DATA>') as exchange:
            elm.command('020C00');exchange.assert_called_once_with('020C00')
            for invalid in ('04','020C01','220C00','020C00\r04'):
                with self.assertRaises(ValueError):elm.command(invalid)

    def test_scan_retains_historical_context_and_supported_counters(self):
        class ECU:
            supported_pids={0x21,0x30,0x31}
            def command(self,cmd):return {'ATDPN':'A6>','0101':'410100070000>','03':'430103250000>','07':'4700>','0A':'NO DATA>'}[cmd]
            def freeze_many(self,pid):return {2:{'freezeDtc':0x325},12:{'rpm':3000},13:{'speedKph':60}}.get(pid,{})
            def read_many(self,pid):return {0x21:{'distanceMilKm':0},0x30:{'warmups':255},0x31:{'distanceClearKm':65535}}[pid]
        result=scan(ECU())
        self.assertEqual(result['freeze_frame']['code'],'P0325')
        self.assertEqual(result['freeze_frame']['values'],{'rpm':3000,'speedKph':60})
        self.assertIn('not ECU fault dates',result['fault_time'])
        self.assertEqual(result['counters']['distanceClearKm'],65535)
        self.assertEqual(result['codes']['permanent']['status'],'unavailable')

    def test_history_persists_console_times_and_failed_groups_do_not_mark_codes_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'fault-history.json';history=FaultHistory(path)
            def observation(at,values,status='ok',identity='adapter'):
                return {'scanned_at':at,'obd_address':identity,'codes':{'stored':{'status':status,'values':values}}}
            first=observation(200,['P0325']);history.observe(first,observation(100,['P0325']))
            self.assertEqual(first['observations']['P0325']['stored']['first_observed_at'],100)
            history=FaultHistory(path);failed=observation(300,None,'unavailable');history.observe(failed)
            self.assertTrue(history.records['adapter']['stored:P0325']['present'])
            last=observation(400,['P0325']);history.observe(last)
            self.assertEqual(last['observations']['P0325']['stored']['last_observed_at'],400)
            history.observe(observation(500,[]))
            self.assertEqual(history.records['adapter']['stored:P0325']['last_absent_at'],500)
            other=observation(600,['P0325'],identity='other');history.observe(other)
            self.assertEqual(other['observations']['P0325']['stored']['first_observed_at'],600)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
