"""Stock output pass-through boundaries, packet pacing and pause recovery."""
import importlib.util
import contextlib
import io
from pathlib import Path
import socket
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('output_relay',ROOT/'scripts/livi-output-relay.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def samples(identifier=1,ts=0,size=1920):
    return struct.pack('<BIQ',2,identifier,ts)+b'\x10\x20'*int(size/2)


class PacingTests(unittest.TestCase):
    def music(self,prefill=.12):
        music=module.Music(48000,2,prefill);music.active=True;return music

    def test_codec_trial_keeps_native_hardware_h264_and_other_probe_flags(self):
        native='h264=hw+sw h265=hw+sw vp9=sw av1=- url\n'
        self.assertEqual(module.video_probe(native,'auto'),native)
        self.assertEqual(module.video_probe(native,'h264'),'h264=hw+sw h265=- vp9=- av1=- url\n')
        for probe in ('h264=sw h265=hw','h264=- h265=hw','h265=hw'):
            with self.assertRaises(ValueError):module.video_probe(probe,'h264')
        with self.assertRaises(ValueError):module.video_probe(native,'unsupported')

    def test_packet_burst_is_paced_without_changing_audio_or_video_frames(self):
        music=self.music();packets=[samples(ts=i*10000) for i in range(12)]
        for packet in packets:self.assertTrue(music.add(packet,'sink',1))
        self.assertEqual(music.ready(1.119),[])
        self.assertEqual(music.ready(1.12),[('sink',module.frame(packets[0]))])
        self.assertEqual(music.ready(1.131),[('sink',module.frame(packets[1]))])
        self.assertEqual(music.rebuffers,0)

    def test_short_underrun_waits_for_reserve_and_long_gap_keeps_pending_audio(self):
        music=self.music()
        for i in range(12):music.add(samples(ts=i*10000),'sink',1)
        for i in range(12):music.ready(1.12+i*.010001)
        packet=samples(ts=120000);music.add(packet,'sink',1.30)
        self.assertEqual(music.rebuffers,1)
        self.assertEqual(music.ready(1.30),[])
        music.add(samples(ts=999999),'sink',3)
        self.assertEqual(len(music.queue),2)
        self.assertEqual(music.ready(3),[])
        self.assertEqual(music.rebuffers,1)
        self.assertGreater(music.max_gap,1)

    def test_a_complete_recovering_backlog_resumes_without_a_second_timed_wait(self):
        music=self.music(.5)
        for i in range(50):music.add(samples(ts=i*10000),'sink',1+i*.01)
        for i in range(50):music.ready(1.5+i*.010001)
        # After a 200 ms actual underrun, backlog resumes straight away.
        packets=[samples(ts=500000+i*10000) for i in range(50)]
        for packet in packets:music.add(packet,'sink',2.2)
        self.assertEqual(music.ready(2.2),[('sink',module.frame(packets[0]))])
        self.assertEqual(music.rebuffers,1)

    def test_sparse_recovery_rebuilds_reserve_instead_of_repeatedly_starving(self):
        music=self.music(.5)
        for i in range(50):music.add(samples(ts=i*10000),'sink',1+i*.01)
        for i in range(50):music.ready(1.5+i*.010001)
        music.add(samples(ts=500000),'sink',2.2)
        self.assertEqual(music.ready(2.2),[])
        self.assertEqual(music.ready(2.7),[]) # Elapsed time alone is insufficient.
        for i in range(1,50):music.add(samples(ts=500000+i*10000),'sink',2.7)
        self.assertEqual(len(music.ready(2.7)),1)
        self.assertEqual(music.underruns,1)
        self.assertFalse(music.refilling)

    def test_long_delivery_pause_keeps_existing_reserved_samples(self):
        music=self.music(1.5)
        first=samples(ts=0)
        music.add(first,'sink',1)
        music.add(samples(ts=10000),'sink',2.2)
        self.assertEqual(music.gap_resets,0)
        self.assertEqual(music.ready(2.5),[('sink',module.frame(first))])

    def test_paused_music_drops_pending_tail_and_resume_prefills(self):
        music=self.music();music.add(samples(),'sink',1)
        music.active=False;self.assertEqual(music.ready(2),[])
        self.assertFalse(music.queue)
        music.active=True;music.add(samples(ts=10000),'sink',3)
        self.assertEqual(music.ready(3),[])
        self.assertEqual(len(music.ready(3.121)),1)

    def test_passthrough_counts_arrival_lateness_and_never_changes_samples(self):
        music=self.music(0)
        self.assertFalse(music.add(samples(),'sink',1))
        self.assertFalse(music.add(samples(ts=10000),'sink',1.073))
        self.assertAlmostEqual(music.max_late,.063)
        self.assertEqual(music.ready(2),[])

    def test_queue_is_bounded_and_timestamp_reset_discards_previous_epoch(self):
        music=self.music()
        for i in range(100):music.add(samples(ts=i*10000),'sink',1)
        self.assertLessEqual(sum(i[2] for i in music.queue),.5)
        self.assertGreater(music.trimmed,0)
        music.add(samples(ts=0),'sink',1.1)
        self.assertEqual(len(music.queue),1)

    def test_half_second_prefill_absorbs_a_500ms_transport_burst_gap(self):
        music=self.music(.5)
        # Real AA packets in this session contained 2048 stereo S16 samples.
        duration=2048/48000
        packets=[samples(ts=round(i*duration*1e6),size=8192) for i in range(48)]
        delivered=[]
        next_packet=0
        for tick in range(2600):
            now=tick/1000
            # The transport holds packets for half a second, then delivers
            # the entire backlog; the following packets resume at source rate.
            if not .75 <= now < 1.25:
                while next_packet<len(packets) and next_packet*duration <= now:
                    music.add(packets[next_packet],'sink',now)
                    next_packet+=1
            delivered.extend(music.ready(now))
        self.assertEqual([data for _,data in delivered],[module.frame(packet) for packet in packets])
        self.assertEqual(music.rebuffers,0)
        self.assertEqual(music.trimmed,0)
        self.assertGreater(music.max_gap,.49)

    def test_framing_preserves_binary_and_fragmented_frames_and_bounds_input(self):
        f=module.Frames();body=bytes(range(256));encoded=module.frame(body)
        self.assertEqual(f.push(encoded[:3]),[])
        self.assertEqual(f.push(encoded[3:30]),[])
        self.assertEqual(f.push(encoded[30:]+module.frame(b'video')),[body,b'video'])
        with self.assertRaises(ValueError):f.push(struct.pack('<I',module.MAX_FRAME+1))


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.path=Path(self.directory.name)/'gst.sock'
        self.server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.server.bind(str(self.path));self.server.listen()
        self.addCleanup(self.server.close)
        self.relay=module.Relay(self.path,.12);self.addCleanup(self.relay.close)
        self.core,_=self.server.accept();self.addCleanup(self.core.close)

    def open(self,codec=3,rate=48000,channels=2,flags=2):
        opts=struct.pack('<BBIBIB',codec,0,rate,channels,0,flags)+b'\0'*32
        return struct.pack('<BI',8,10)+opts

    def test_only_fed_stereo_pcm_music_is_buffered_compressed_and_call_audio_pass_through(self):
        for opts in (self.open(codec=4),self.open(channels=1,rate=16000),self.open(flags=0)):
            self.assertEqual(self.relay.command(opts),opts)
            self.assertNotIn(10,self.relay.music)
        opts=self.open();self.assertEqual(self.relay.command(opts),opts)
        self.relay.command(struct.pack('<BI',13,10)+b'\1')
        self.assertTrue(self.relay.music[10].active)
        route=struct.pack('<BIBIB',18,20,1,10,1)
        self.assertEqual(self.relay.command(route),route)
        self.assertEqual(self.relay.routes[20],10)
        self.relay.music[10].add(samples(),'sink',1)
        self.relay.command(struct.pack('<BI',7,20)+b'\0')
        self.assertFalse(self.relay.music[10].queue)

    def test_feed_path_is_private_native_reply_restores_stock_public_path(self):
        public=self.path.with_name('gst.feed')
        command=struct.pack('<BI',16,0)+str(public).encode()
        changed=self.relay.command(command)
        self.assertEqual(changed[5:],str(public.with_name('gst-native.feed')).encode())
        self.assertEqual(public.stat().st_mode&0o777,0o600)
        reply=bytes([7])+changed[1:]
        self.assertEqual(self.relay.reply(reply),bytes([7])+command[1:])
        with self.assertRaises(ValueError):self.relay.command(struct.pack('<BI',16,0)+b'/tmp/unrelated.feed')

    def test_output_selection_and_other_controls_and_replies_are_byte_exact(self):
        for op in (1,2,3,9,11,12,15,17,21,22,24,26,28):
            body=struct.pack('<BI',op,123)+b'\0private\xff'
            self.assertEqual(self.relay.command(body),body)
        for op in (1,2,3,4,5,6,8,9,10,11):
            body=struct.pack('<BI',op,123)+b'\0value\xff'
            self.assertEqual(self.relay.reply(body),body)

    def test_socket_transport_forwards_video_immediately_and_paces_music(self):
        output=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        output.connect(str(self.relay.native));self.addCleanup(output.close)
        self.relay.tick()
        output.settimeout(.5);self.core.settimeout(.5)
        public=self.path.with_name('gst.feed')
        self.core.sendall(module.frame(struct.pack('<BI',16,0)+str(public).encode()))
        self.relay.tick();self.relay.tick()
        received=module.Frames().push(output.recv(4096))[0]
        feed_server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        feed_server.bind(received[5:].decode());feed_server.listen();self.addCleanup(feed_server.close)
        output.sendall(module.frame(bytes([7])+received[1:]))
        self.relay.tick();self.relay.tick()
        self.assertEqual(module.Frames().push(self.core.recv(4096))[0][5:],str(public).encode())
        commands=[self.open(),struct.pack('<BI',13,10)+b'\1',struct.pack('<BIBIB',18,20,1,10,1)]
        self.core.sendall(b''.join(module.frame(body) for body in commands))
        self.relay.tick();self.relay.tick();output.recv(4096)
        feed=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);feed.connect(str(public));self.addCleanup(feed.close)
        self.relay.tick();native,_=feed_server.accept();self.addCleanup(native.close);native.settimeout(.5)
        audio=samples(20);video=struct.pack('<BIQ',1,99,0)+b'video bytes'
        trace=io.StringIO()
        with patch.object(module,'TRACE_VIDEO',True),contextlib.redirect_stderr(trace):
            feed.sendall(module.frame(audio)+module.frame(video));self.relay.tick();self.relay.tick()
        self.assertIn('[unoq-video-timing]',trace.getvalue())
        self.assertNotIn('video bytes',trace.getvalue())
        self.assertEqual(module.Frames().push(native.recv(4096)),[video])
        time.sleep(.13);self.relay.tick();self.relay.tick()
        self.assertEqual(module.Frames().push(native.recv(4096)),[audio])
