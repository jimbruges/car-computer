import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('bt_audio_diagnostics',ROOT/'scripts/bluetooth-audio-diagnostics.py')
diagnostics = importlib.util.module_from_spec(spec);spec.loader.exec_module(diagnostics)


class DiagnosticsTests(unittest.TestCase):
    def test_selected_receiver_and_its_streams_are_reported_without_identifiers(self):
        selected = 'bluez_output.AA_BB_CC_DD_EE_FF.1'
        sinks = [{'name':selected,'index':1,'description':'Sony AA:BB:CC:DD:EE:FF',
                  'state':'RUNNING','properties':{'api.bluez5.codec':'aptx','api.bluez5.profile':'a2dp-sink'},
                  'sample_specification':'s24le 2ch 48000Hz'},
                 {'name':'other','index':2,'description':'other'}]
        inputs = [{'sink':1,'corked':False,'properties':{'application.name':'livi-video'}},
                  {'sink':2,'properties':{'application.name':'unrelated'}}]
        result = diagnostics.audio_snapshot(sinks,inputs,selected)
        self.assertEqual(result['codec'],'aptx')
        self.assertEqual(result['streams'][0]['application'],'livi-video')
        self.assertEqual(len(result['streams']),1)
        self.assertNotIn('AA:BB',json.dumps(result));self.assertNotIn('AA_BB',json.dumps(result))

    def test_offline_receiver_has_no_stale_codec_or_other_output_streams(self):
        result = diagnostics.audio_snapshot([{'name':'alsa_output.speakers','index':1}],
                                             [{'sink':1}],'bluez_output.AA_BB_CC_DD_EE_FF.1')
        self.assertFalse(result['output_available']);self.assertTrue(result['bluetooth_output'])
        self.assertIsNone(result['codec']);self.assertEqual(result['streams'],[])

    def test_graph_uses_deltas_and_keeps_baseline_errors_visible(self):
        lines = '\n'.join(f'R 95 1024 48000 1us 1us .01 .01 {n} S16LE 2 48000 bluez_output.AA_BB_CC_DD_EE_FF.1' for n in [7,7,9])
        result = diagnostics.graph_summary(lines)[0]
        self.assertEqual(result['errors_added'],2);self.assertEqual(result['first_errors'],7)
        self.assertEqual(result['running_samples'],3);self.assertNotIn('AA_BB',result['node'])

    def test_graph_distinguishes_counter_resets_and_node_recreation(self):
        lines = ('R 95 1024 48000 1us 1us .01 .01 9 S16LE 2 48000 livi-video\n'
                 'R 95 1024 48000 1us 1us .01 .01 0 S16LE 2 48000 livi-video\n'
                 'R 95 1024 48000 1us 1us .01 .01 2 S16LE 2 48000 livi-video\n'
                 'R 96 1024 48000 1us 1us .01 .01 0 S16LE 2 48000 livi-video\n')
        result = diagnostics.graph_summary(lines)
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]['counter_resets'],1);self.assertEqual(result[0]['errors_added'],2)
        self.assertEqual(result[1]['errors_added'],0)

    def test_inactive_or_malformed_graph_rows_do_not_claim_playback(self):
        lines = ('S 95 0 0 --- --- --- --- 0 bluez_output.AA_BB_CC_DD_EE_FF.1\n'
                 'R 95 not-a-number 48000 1us 1us .01 .01 0 livi-video\n'
                 'R 96 1024 48000 1us 1us .01 .01 0 unrelated\n')
        self.assertEqual(diagnostics.graph_summary(lines),[])

    def test_only_latest_fixed_relay_counters_are_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'output.log'
            path.write_text('[unoq-audio] {"streams":[{"underruns":8}]}\n'
                            '[unoq-audio] {"prefill_ms":1000,"secret":"discard",'
                            '"streams":[{"packets":200,"underruns":0,"payload":"discard"}]}\n'
                            '[unoq-audio] broken\n')
            result = diagnostics.relay_stats(path)
        self.assertEqual(result,{'prefill_ms':1000,'streams':[{'packets':200,'underruns':0}]})

    def test_event_capture_counts_failures_without_saving_journal_messages(self):
        data = '\n'.join(json.dumps({'MESSAGE':s}) for s in [
            'AVDTP connection failed for AA:BB:CC:DD:EE:FF',
            'hci0: command timeout', 'secret unrelated detail', 'profile busy'])
        with patch.object(diagnostics,'command',return_value=data) as command:
            result = diagnostics.event_counts(1234)
        self.assertEqual(result['bluetooth_service']['media_setup_failure'],1)
        self.assertEqual(result['bluetooth_service']['profile_busy'],1)
        self.assertEqual(result['kernel']['controller_timeout'],1)
        self.assertNotIn('secret',json.dumps(result));self.assertNotIn('AA:BB',json.dumps(result))
        self.assertIn('@1234',command.call_args.args)

    def test_automatic_capture_requires_target_receiver_and_live_aa_audio(self):
        sample = {'output_available':True,'bluetooth_output':True,'receiver':'My Radiosat',
                  'state':'RUNNING','muted':False,
                  'streams':[{'application':'livi-video','corked':False,'muted':False}]}
        self.assertTrue(diagnostics.receiver_playing(sample,'My_Radiosat'))
        self.assertFalse(diagnostics.receiver_playing(sample,'Sony'))
        for changed in [{'muted':True},{'state':'SUSPENDED'},{'output_available':False},
                        {'streams':[{'application':'livi-video','corked':True,'muted':False}]},
                        {'streams':[{'application':'open-vehicle-console.py','corked':False,'muted':False}]}]:
            self.assertFalse(diagnostics.receiver_playing({**sample,**changed},'My_Radiosat'))

    def test_wait_requires_sustained_target_playback_and_recovers_after_read_error(self):
        sample = {'output_available':True,'bluetooth_output':True,'receiver':'My_Radiosat',
                  'state':'RUNNING','muted':False,
                  'streams':[{'application':'livi-video','corked':False,'muted':False}]}
        with patch.object(diagnostics,'snapshot',side_effect=[OSError('offline'),sample,{},sample,sample]), \
             patch.object(diagnostics.time,'sleep') as sleep:
            diagnostics.wait_for_receiver('My_Radiosat')
        self.assertEqual(sleep.call_count,4)

    def test_projection_transport_comes_from_active_device_without_saving_phone_ids(self):
        state = {'sessions':{'active':'androidauto','video':True},'config':{'secret':'discard'},
                 'devices':[{'id':'private-phone-id','name':'private name','status':'offline',
                             'protocol':'androidauto','lastTransport':'wifi'},
                            {'id':'other-private-id','status':'active','protocol':'androidauto','lastTransport':'usb'}]}
        result = diagnostics.projection_context(state)
        self.assertEqual(result['transport'],'usb');self.assertTrue(result['video'])
        self.assertNotIn('private',json.dumps(result));self.assertNotIn('secret',json.dumps(result))

    def test_offline_remembered_transport_is_not_claimed_as_current(self):
        result = diagnostics.projection_context({'sessions':{'active':None,'video':False},
                                                   'devices':[{'status':'offline','protocol':'androidauto','lastTransport':'wifi'}]})
        self.assertIsNone(result['transport'])


if __name__ == '__main__':unittest.main()
