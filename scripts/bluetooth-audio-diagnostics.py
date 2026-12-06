#!/usr/bin/env python3
"""Read-only Bluetooth playback capture; saves no audio, phone IDs or keys."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import time

from livi_ipc import connect

ADDRESS = re.compile(r'(?:[0-9A-Fa-f]{2}[:_]){5}[0-9A-Fa-f]{2}')


def redact(value):
    return ADDRESS.sub('<device>', str(value))


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True,
                          timeout=3).stdout


def audio_snapshot(sinks, inputs, selected):
    sink = next((s for s in sinks if s.get('name') == selected), None)
    if sink is None:
        return {'output_available':False, 'bluetooth_output':selected.startswith('bluez_output.'),
                'receiver':None, 'codec':None, 'state':None, 'streams':[]}
    props = sink.get('properties') or {}
    streams = [{'application':redact((s.get('properties') or {}).get('application.name', 'unknown')),
                'corked':s.get('corked'), 'muted':s.get('mute'),
                'sample_specification':s.get('sample_specification')}
               for s in inputs if s.get('sink') == sink.get('index')]
    return {'output_available':True, 'bluetooth_output':selected.startswith('bluez_output.'),
            'receiver':redact(sink.get('description', 'Audio output')),
            'codec':props.get('api.bluez5.codec'), 'profile':props.get('api.bluez5.profile'),
            'sample_specification':sink.get('sample_specification'), 'state':sink.get('state'),
            'muted':sink.get('mute'), 'streams':streams}


def graph_summary(lines):
    nodes = {}
    for line in lines.splitlines():
        words = line.split()
        if len(words) < 10 or words[0] != 'R':continue
        label = ' '.join(words[9:])
        if 'bluez_output.' not in label and 'livi-video' not in label:continue
        try:
            identifier,quantum,rate,errors = (int(words[i]) for i in (1,2,3,8))
        except ValueError:continue
        if identifier not in nodes:
            nodes[identifier] = {'node':redact(label), 'running_samples':0,
                                 'first_errors':errors, 'last_errors':errors,
                                 'maximum_errors':errors, 'quantum_frames':quantum, 'rate_hz':rate,
                                 'counter_resets':0, 'errors_added':0}
        node = nodes[identifier]
        if errors < node['last_errors']:node['counter_resets'] += 1
        else:node['errors_added'] += errors-node['last_errors']
        node['running_samples'] += 1
        node['last_errors'] = errors
        node['maximum_errors'] = max(node['maximum_errors'], errors)
        node['quantum_frames'],node['rate_hz'] = quantum,rate
    return list(nodes.values())


def relay_stats(path):
    try:
        with Path(path).open('rb') as stream:
            stream.seek(0,2);stream.seek(max(0,stream.tell()-65536))
            lines = stream.read().decode('utf-8',errors='replace').splitlines()
    except OSError:return None
    for line in reversed(lines):
        marker = '[unoq-audio] '
        if marker not in line:continue
        try:value = json.loads(line.split(marker,1)[1])
        except ValueError:continue
        if not isinstance(value,dict):continue
        allowed = ('packets','max_gap_ms','max_late_ms','buffer_ms','audio_seconds',
                   'rebuffers','trimmed','gap_resets','timestamp_resets','underruns')
        return {'prefill_ms':value.get('prefill_ms'),
                'streams':[{k:s[k] for k in allowed if k in s}
                           for s in value.get('streams',[]) if isinstance(s,dict)]}
    return None


def projection_context(state):
    sessions = state.get('sessions') or {}
    active = next((d for d in state.get('devices',[]) if isinstance(d,dict)
                   and d.get('status') == 'active' and d.get('protocol') == sessions.get('active')), {})
    return {'active':sessions.get('active'), 'video':sessions.get('video'),
            'transport':active.get('lastTransport'),
            'audio_disabled':(state.get('config') or {}).get('disableAudioOutput')}


def snapshot():
    with connect('Bluetooth audio diagnostics',timeout=.5) as (_,welcome):
        state = welcome.get('state') or {}
        config = state.get('config') or {}
        selected = config.get('audioOutputDevice') or command('pactl','get-default-sink').strip()
        projection = projection_context(state)
    result = audio_snapshot(json.loads(command('pactl','-f','json','list','sinks')),
                            json.loads(command('pactl','-f','json','list','sink-inputs')),selected)
    result['projection'] = projection
    result['relay'] = relay_stats(Path.home()/'.config/LIVI/log/output.log')
    result['pan_link_present'] = any(Path('/sys/class/net').glob('bnep*'))
    try:
        result['usb_role'] = Path('/sys/class/usb_role/4e00000.usb-role-switch/role').read_text().strip()
    except OSError:result['usb_role'] = None
    return result


def event_counts(since):
    groups = {
        'bluetooth_service':['-u','bluetooth.service'],
        'pipewire_user':['--user','-u','wireplumber','-u','pipewire','-u','pipewire-pulse'],
        'kernel':['-k','-b'],
    }
    categories = {
        'media_setup_failure':r'(?:a2dp|avdtp|profile).*(?:fail|error|not implemented)|ConnectionAttemptFailed',
        'profile_busy':r'InProgress|(?:a2dp|avdtp|profile).*busy',
        'transport_disconnected':r'ext_io_disconnected|Transport endpoint is not connected',
        'audio_xrun':r'\bxrun\b|\bunderrun\b|missed.*deadline',
        'controller_timeout':r'hci.*timed?\s*out|hci.*timeout',
        'controller_frame_error':r'hci.*Frame reassembly failed',
    }
    result = {}
    for group,args in groups.items():
        try:
            data = command('journalctl','--no-pager','-o','json','--since',f'@{since}',*args)
        except (OSError,subprocess.SubprocessError):
            result[group] = {'available':False};continue
        counts = {name:0 for name in categories}
        for line in data.splitlines():
            try:message = json.loads(line).get('MESSAGE','')
            except ValueError:continue
            if not isinstance(message,str):continue
            for name,pattern in categories.items():
                if re.search(pattern,message,re.I):counts[name] += 1
        result[group] = {'available':True,**counts}
    return result


def receiver_playing(sample, receiver):
    normalize = lambda value:re.sub(r'[\W_]+','',value or '').casefold()
    return (sample.get('output_available') is True and sample.get('bluetooth_output') is True
            and sample.get('state') == 'RUNNING' and sample.get('muted') is False
            and normalize(sample.get('receiver')) == normalize(receiver)
            and any(s.get('application') == 'livi-video' and s.get('corked') is False
                    and s.get('muted') is False for s in sample.get('streams',[])))


def wait_for_receiver(receiver):
    consecutive = 0
    print(f'Waiting for Android Auto playback through {receiver}',flush=True)
    while consecutive < 2:
        try:playing = receiver_playing(snapshot(),receiver)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):playing = False
        consecutive = consecutive+1 if playing else 0
        if consecutive < 2:time.sleep(5)


def capture(seconds):
    started = time.monotonic()
    wall_start = int(time.time())
    timeline = []
    process = subprocess.Popen(['pw-top','-b','-n',str(seconds+1)],
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        # Drain pw-top concurrently so a filled pipe cannot stop sampling.
        import threading
        graph = {}
        def collect():
            graph['stdout'],graph['stderr'] = process.communicate()
        reader = threading.Thread(target=collect,daemon=True);reader.start()
        for index in range(seconds):
            time.sleep(max(0,started+index-time.monotonic()))
            if time.monotonic()>=started+seconds:break
            try:value = snapshot()
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
                value = {'read_error':type(error).__name__}
            timeline.append({'elapsed_seconds':round(time.monotonic()-started,2),**value})
        reader.join(timeout=max(1,started+seconds+6-time.monotonic()))
        if reader.is_alive():process.terminate();reader.join(timeout=3)
        return {'schema':1, 'captured_at':datetime.now(timezone.utc).isoformat(),
                'duration_seconds':round(time.monotonic()-started,2), 'kernel':os.uname().release,
                'samples':timeline, 'graph':graph_summary(graph.get('stdout','')),
                'graph_complete':process.returncode == 0,
                'events':event_counts(wall_start),
                'limits':'Metadata only. PipeWire counters cannot prove audible receiver playback; '
                         'relay counters are cumulative and may be stale after playback stops. '
                         'USB host role alone does not identify the active AA transport. '
                         'Journal event counts include all devices, not just the selected receiver.'}
    finally:
        if process.poll() is None:
            process.kill();process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds',type=int,default=30)
    parser.add_argument('--output',type=Path,help='save a metadata report instead of printing it')
    parser.add_argument('--wait-for-receiver',help='wait until this selected receiver plays AA audio, then capture once')
    args = parser.parse_args()
    if not 5 <= args.seconds <= 120:parser.error('Choose a duration from 5 to 120 seconds')
    if args.output and args.output.exists():parser.error('Choose a new report path; existing reports are preserved')
    if args.wait_for_receiver:
        if len(args.wait_for_receiver)>128:parser.error('Receiver name is too long')
        wait_for_receiver(args.wait_for_receiver)
    result = capture(args.seconds)
    data = json.dumps(result,indent=2,allow_nan=False)+'\n'
    if args.output:
        with args.output.open('x') as stream:
            os.chmod(args.output,0o600);stream.write(data)
        print(f'Bluetooth metadata saved to {args.output}')
    else:print(data,end='')


if __name__ == '__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        raise SystemExit(f'Bluetooth diagnostic failed: {type(error).__name__}')
