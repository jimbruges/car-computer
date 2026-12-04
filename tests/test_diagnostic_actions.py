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


def report():
    return {'scanned_at': time.time(), 'codes': {'stored': {'status':'ok','values':['P0300']}},
            'readiness': None}


class FakeELM:
    def __init__(self):self.clears=0;self.speed=0;self.rpm=0
    def read(self, pid):return ('speedKph',self.speed) if pid==13 else ('rpm',self.rpm)
    def clear_codes(self):self.clears+=1;return '44>'


class DiagnosticActionTests(unittest.TestCase):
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
            with self.assertRaises(ValueError):restored.handle({'op':'clear_prepare'})

    def test_confirmed_clear_is_queued_rechecked_once_and_rescanned(self):
        with tempfile.TemporaryDirectory() as directory:
            host=ConsoleHost(state_directory=directory);self.connected(host);self.scan(host)
            elm=FakeELM();token=host.handle({'op':'clear_prepare'})['confirmation']
            request={'op':'clear_codes','payload':{'confirmation':token}}
            host.handle(request);self.assertEqual(elm.clears,0)
            with self.assertRaises(ValueError):host.handle(request)
            with patch('carcomputer.console_host.scan',side_effect=lambda elm: report()):host.perform_scan(elm)
            self.assertEqual(elm.clears,1)
            self.assertEqual(host.diagnostics['clear']['status'],'acknowledged')
            self.assertTrue((Path(directory)/'diagnostics-before-clear.json').exists())
            host.perform_scan(elm);self.assertEqual(elm.clears,1)

    def test_missing_moving_running_stale_expired_and_changed_connection_never_clear(self):
        host=ConsoleHost();elm=FakeELM()
        with self.assertRaises(ValueError):host.handle({'op':'clear_prepare'})
        self.connected(host);self.scan(host)
        for speed,rpm,age in ((1,0,0),(0,700,0),(0,0,6)):
            self.connected(host,speed,rpm,age)
            with self.assertRaises(ValueError):host.handle({'op':'clear_prepare'})
        self.connected(host);token=host.handle({'op':'clear_prepare'})['confirmation']
        host.clear_confirmation['expires']=0
        with self.assertRaises(ValueError):host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        token=host.handle({'op':'clear_prepare'})['confirmation']
        host.publish({'obd_connected':False})
        with self.assertRaises(ValueError):host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        self.connected(host);self.scan(host)
        token=host.handle({'op':'clear_prepare'})['confirmation'];host.handle({'op':'clear_codes','payload':{'confirmation':token}})
        elm.rpm=700;host.perform_scan(elm)
        self.assertEqual(elm.clears,0);self.assertEqual(host.diagnostics['status'],'error')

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
