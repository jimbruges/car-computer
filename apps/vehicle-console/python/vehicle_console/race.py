"""Estimated performance measurements from timestamped speed, plus lap timing.

Acceleration is used for launch onset and peaks, never integrated into speed.
All running clocks are monotonic. Sparse/stale speed invalidates a run.
"""
import copy
import json
import math
from pathlib import Path
import time

from .signals import finite

MAX_GAP = 2.0
DISTANCES = (100, 200, 201.168, 400, 402.336, 1000)
TARGETS = {'0_30_kph':30., '0_50_kph':50., '0_30_mph':48.28032,
           '0_60_mph':96.56064, '0_100_kph':100.}
DISTANCE_TARGETS = {'100_m':100., '200_m':200., 'eighth_mile':201.168,
                    '400_m':400., 'quarter_mile':402.336, '1000_m':1000.}


def validate_config(payload):
    if not isinstance(payload, dict) or set(payload) != {'distance_m', 'shift_rpm'}:
        raise ValueError('Choose a distance and shift RPM')
    distance, rpm = payload['distance_m'], payload['shift_rpm']
    if not finite(distance) or distance not in DISTANCES or type(rpm) is not int or rpm not in (0, *range(3000, 8500, 500)):
        raise ValueError('Invalid race configuration')
    return {'distance_m': distance, 'shift_rpm': rpm}


def speed_sample(signals, gps, now):
    signal = signals.get('speedKph', {})
    if signal.get('fresh') and finite(signal.get('observed')) and 0 <= now-signal['observed'] <= MAX_GAP and finite(signal.get('value')) and 0 <= signal['value'] <= 350:
        return (signal['observed'], signal['value'], signal['source'])
    if gps and finite(gps.get('speedMs')) and finite(gps.get('accuracyM')) and gps['accuracyM'] <= 10 and 0 <= now-gps['observed'] <= MAX_GAP:
        return (gps['observed'], gps['speedMs']*3.6, 'external-gps')
    return None


class RaceMonitor:
    def __init__(self, directory, config=None, gate=None):
        self.path = Path(directory) / 'race-results.json'
        self.config = validate_config(config or {'distance_m':402.336, 'shift_rpm':0})
        self.gate = gate
        try:
            results = json.loads(self.path.read_text())
            self.results = results[-20:] if isinstance(results, list) else []
        except (OSError, ValueError):
            self.results = []
        self.speed = None
        self.last_speed = None
        self.still_since = None
        self.still_samples = 0
        self.launch = None
        self.launch_status = 'idle'
        self.launch_message = 'Connect fresh speed data, then arm at standstill.'
        self.motion_onset = None
        self.motion_candidate = None
        self.motion_fresh_at = None
        self.lap = None
        self.laps = []
        self.lap_mode = 'manual'
        self.lap_message = 'Manual laps work without GPS. Automatic laps need a fresh, accurate fix.'
        self.last_fix = None
        self.gate_approached = False
        self.last_gate_at = None
        self.view_until = 0

    def _store(self, result):
        self.results.append({**result, 'saved_at':time.time()})
        self.results = self.results[-20:]
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.results, allow_nan=False)+'\n')
        temporary.chmod(0o600)
        temporary.replace(self.path)

    def motion(self, samples):
        for sample in samples:
            relative = sample['relative_g']
            if relative is None or sample['clipped']:
                self.motion_candidate = None
                continue
            at = sample['observed']
            self.motion_fresh_at = at
            if self.launch_status == 'armed' and relative[0] > .08:
                if self.motion_candidate is None:
                    self.motion_candidate = at
                if at-self.motion_candidate >= .1 and self.motion_onset is None:
                    self.motion_onset = self.motion_candidate
            elif self.launch_status == 'armed':
                self.motion_candidate = None
            if self.launch_status == 'running' and at >= self.launch['started']:
                self.launch['peak_g'] = max(self.launch['peak_g'] or 0, math.hypot(*relative[:2]))

    def _abort(self, reason):
        if self.launch_status == 'running':
            self._store({**self.launch, 'kind':'launch', 'status':'invalid', 'reason':reason})
        self.launch = None
        self.launch_status = 'invalid'
        self.launch_message = reason
        self.motion_candidate = self.motion_onset = None

    def tick(self, signals, gps=None, now=None):
        now = time.monotonic() if now is None else now
        self.speed = speed_sample(signals, gps, now)
        if self.speed is None:
            self.still_since, self.still_samples = None, 0
            self.last_speed = None
            if self.launch_status in ('armed', 'running'):
                self._abort('Speed expired; run invalid. Reconnect and re-arm at standstill.')
            if self.lap:
                self.lap['distance_complete'] = False
        else:
            self._speed(self.speed, now)
        if self.launch_status in ('armed', 'running') and now-self.launch['armed_at'] > 120:
            self._abort('Run timed out after two minutes.')
        if self.lap and now-self.lap['started'] >= 7200:
            self.stop_laps(now)
            self.lap_message = 'Lap session stopped after two hours.'
        self._gps(gps, now)

    def _speed(self, current, now):
        at, value, source = current
        previous = self.last_speed
        if previous and source == previous[2] and at <= previous[0]+.03:
            return  # Repeated observations must not add distance or start a run.
        gap = at-previous[0] if previous else None
        continuous = previous is not None and source == previous[2] and 0 < gap <= MAX_GAP
        if continuous and abs(value-previous[1])/3.6/gap > 15:
            continuous = False
        if self.launch_status in ('armed', 'running') and previous and not continuous:
            self._abort('Speed source changed, jumped or missed samples; run invalid.')
        if value <= 1:
            if self.still_since is None or not continuous:
                self.still_since, self.still_samples = at, 0
            self.still_samples += 1
        else:
            self.still_since, self.still_samples = None, 0
        if self.lap:
            if continuous:
                self.lap['distance_m'] += gap*(previous[1]+value)/7.2
            else:
                self.lap['distance_complete'] = False
        if self.launch_status == 'armed' and value > 2 and continuous:
            onset = self.motion_onset
            use_motion = onset is not None and previous[0]-MAX_GAP <= onset <= at and self.motion_fresh_at is not None and now-self.motion_fresh_at <= .5
            # Speed-only start is bracketed by the last <=1 km/h and first >2.
            start = onset if use_motion else self.launch['last_still_at']
            if start is None or at-start > MAX_GAP+1:
                self._abort('Launch onset could not be bracketed by fresh standstill data.')
            else:
                self.launch.update(started=start, start_method='accelerometer onset' if use_motion else 'speed standstill bracket',
                                   start_window_s=at-self.launch['last_still_at'], peak_g=None)
                self.launch_status = 'running'
                self.launch_message = 'Measuring from timestamped speed samples.'
        if self.launch_status == 'armed' and value <= 1:
            self.launch['last_still_at'] = at
        if self.launch_status == 'running' and continuous:
            run = self.launch
            run['sample_gap_s'] = max(run['sample_gap_s'], gap)
            # Integrate only the part of the speed interval after launch onset.
            interval_start = max(previous[0], run['started'])
            if interval_start < at:
                fraction = (interval_start-previous[0])/gap
                v0 = (previous[1]+(value-previous[1])*fraction)/3.6
                v1 = value/3.6
                dt = at-interval_start
                distance = dt*(v0+v1)/2
                old_distance = run['distance_m']
                old_top = run.get('top_speed_kph', 0)
                run['distance_m'] += distance
                run['top_speed_kph'] = max(run.get('top_speed_kph', 0), value)
                for key, target in TARGETS.items():
                    if key not in run['times'] and previous[1] < target <= value:
                        crossing = previous[0]+gap*(target-previous[1])/(value-previous[1])
                        run['times'][key] = {'seconds':crossing-run['started'], 'sampling_window_s':gap+run['start_window_s']}
                for key,target in {**DISTANCE_TARGETS, 'distance':self.config['distance_m']}.items():
                    if key in run['times'] or not old_distance < target <= run['distance_m']:
                        continue
                    required = target-old_distance
                    lo, hi = 0., dt
                    for _ in range(32):
                        mid = (lo+hi)/2
                        if v0*mid+(v1-v0)*mid*mid/(2*dt) < required: lo=mid
                        else: hi=mid
                    run['times'][key] = {'seconds':interval_start+(lo+hi)/2-run['started'], 'sampling_window_s':gap+run['start_window_s']}
                if 'distance' in run['times']:
                    # A target crossed later in this same sample interval is
                    # outside the selected-distance run and must remain absent.
                    finish = run['times']['distance']['seconds']
                    run['times'] = {key:item for key,item in run['times'].items() if item['seconds'] <= finish}
                    run['distance_m'] = self.config['distance_m']
                    finish_at = run['started']+finish
                    finish_speed = previous[1]+(value-previous[1])*(finish_at-previous[0])/gap
                    run['top_speed_kph'] = max(old_top, v0*3.6, finish_speed)
                    run['average_speed_kph'] = run['distance_m']/finish*3.6 if finish>0 else None
                    self._store({**run, 'kind':'launch', 'status':'complete', 'target_m':self.config['distance_m']})
                    self.launch_status = 'complete'
                    self.launch_message = 'Estimated run saved. Re-arm at standstill for another run.'
            if self.still_since is not None and at-self.still_since >= 2:
                self._abort('Vehicle stopped before the selected distance; run incomplete.')
        self.last_speed = current

    def arm(self, now=None):
        now = time.monotonic() if now is None else now
        if self.launch_status in ('armed', 'running'):
            raise ValueError('Cancel the current run first')
        if self.speed is None or now-self.speed[0] > MAX_GAP or self.speed[1] > 1 or self.still_since is None or self.speed[0]-self.still_since < 2 or self.still_samples < 2:
            raise ValueError('Fresh speed must confirm standstill for two seconds before arming')
        self.launch = {'armed_at':now, 'started':None, 'source':self.speed[2], 'last_still_at':self.speed[0],
                       'distance_m':0., 'sample_gap_s':0., 'times':{}, 'peak_g':None}
        self.launch_status = 'armed'
        self.launch_message = 'Armed. Waiting for motion confirmed by fresh speed.'
        self.motion_candidate = self.motion_onset = None

    def cancel(self):
        self._abort('Run cancelled.')

    def start_laps(self, mode, now=None):
        now = time.monotonic() if now is None else now
        if self.lap:
            raise ValueError('Stop the current lap session first')
        if mode not in ('manual', 'gps'):
            raise ValueError('Choose manual or GPS laps')
        if mode == 'gps' and (not self.gate or not self.last_fix or now-self.last_fix['observed'] > MAX_GAP):
            raise ValueError('Set a finish line using a fresh GPS fix first')
        self.lap_mode = mode
        self.laps = []
        self.last_gate_at = None
        self.gate_approached = False
        self.lap = {'started':now, 'lap_at':now if mode=='manual' else None, 'distance_m':0., 'lap_distance_m':0., 'distance_complete':self.speed is not None}
        self.lap_message = 'Manual timing uses button arrival on the board.' if mode=='manual' else 'Waiting for the first forward crossing of the finish line.'

    def mark_lap(self, now=None, sampling_window=None):
        now = time.monotonic() if now is None else now
        if not self.lap or (self.lap_mode != 'manual' and sampling_window is None):
            raise ValueError('Start manual laps first')
        lap = self.lap
        if lap['lap_at'] is None:
            lap['lap_at'], lap['lap_distance_m'] = now, lap['distance_m']
            self.lap_message = 'GPS lap timer running.'
            return
        if now-lap['lap_at'] < (10 if self.lap_mode=='gps' else 1):
            raise ValueError('Lap marker too soon')
        item = {'kind':'lap', 'mode':self.lap_mode, 'seconds':now-lap['lap_at'], 'distance_m':lap['distance_m']-lap['lap_distance_m'],
                'distance_complete':lap['distance_complete'], 'sampling_window_s':sampling_window}
        self.laps.append(item)
        self.laps = self.laps[-100:]
        self._store(item)
        lap['lap_at'], lap['lap_distance_m'] = now, lap['distance_m']
        # A new lap can have a complete distance after an earlier speed outage.
        lap['distance_complete'] = self.speed is not None

    def stop_laps(self, now=None):
        self.lap = None
        self.gate_approached = False
        self.lap_message = 'Lap session stopped; completed laps are saved.'

    @staticmethod
    def good_fix(fix, now):
        return bool(fix and finite(fix.get('accuracyM')) and fix['accuracyM'] <= 10 and 0 <= now-fix['observed'] <= MAX_GAP)

    def set_gate(self, fix, now=None):
        now = time.monotonic() if now is None else now
        if self.lap:
            raise ValueError('Stop laps before changing the finish line')
        if not self.good_fix(fix, now) or not finite(fix.get('heading')) or fix.get('speedMs',0) < 2:
            raise ValueError('Finish line needs GPS accuracy ≤10 m and a heading while moving along the track')
        self.gate = {key:fix[key] for key in ('lat','lng','heading')}
        self.gate['half_width_m'] = 15
        self.last_fix = None
        return self.gate.copy()

    def _coordinates(self, fix):
        gate = self.gate
        east = math.radians((fix['lng']-gate['lng']+180)%360-180)*6371000*math.cos(math.radians(gate['lat']))
        north = math.radians(fix['lat']-gate['lat'])*6371000
        bearing = math.radians(gate['heading'])
        return east*math.sin(bearing)+north*math.cos(bearing), east*math.cos(bearing)-north*math.sin(bearing)

    def _gps(self, fix, now):
        if not self.good_fix(fix, now):
            if self.lap and self.lap_mode == 'gps':
                self.stop_laps(now)
                self.lap_message = 'GPS expired or accuracy exceeded 10 m; automatic laps stopped.'
            self.last_fix = None
            self.gate_approached = False
            return
        previous = self.last_fix
        if previous and fix['fixTs'] <= previous['fixTs']:
            return
        self.last_fix = fix
        if not self.lap or self.lap_mode != 'gps' or not previous:
            return
        dt = (fix['fixTs']-previous['fixTs'])/1000
        p0, x0 = self._coordinates(previous)
        p1, x1 = self._coordinates(fix)
        if not 0 < dt <= MAX_GAP or math.hypot(p1-p0,x1-x0)/dt > 100:
            self.stop_laps(now)
            self.lap_message = 'GPS gap or jump invalidated automatic lap timing.'
            return
        if p1 < -max(5,fix['accuracyM']):
            self.gate_approached = True
        if self.gate_approached and p0 < 0 <= p1 and p1 > p0:
            ratio = -p0/(p1-p0)
            if abs(x0+(x1-x0)*ratio) <= self.gate['half_width_m'] and fix.get('speedMs',0) >= 2:
                crossing = previous['observed']+dt*ratio
                if self.last_gate_at is None or crossing-self.last_gate_at >= 10:
                    self.mark_lap(crossing, dt)
                    self.last_gate_at = crossing
                self.gate_approached = False

    def snapshot(self, signals, motion, gps=None, now=None):
        now = time.monotonic() if now is None else now
        speed = speed_sample(signals, gps, now)
        rpm = signals.get('rpm', {})
        rpm_value = rpm.get('value') if rpm.get('fresh') and (rpm.get('age_ms') or 0) <= 1500 else None
        shift = self.config['shift_rpm']
        launch = copy.deepcopy(self.launch or {})
        if self.launch_status == 'running':
            elapsed = now-launch['started']
            launch['average_speed_kph'] = launch['distance_m']/elapsed*3.6 if elapsed>0 else None
        return {'config':self.config.copy(), 'speed_kph':speed[1] if speed else None, 'speed_source':speed[2] if speed else None,
                'rpm':rpm_value, 'shift':bool(shift and finite(rpm_value) and rpm_value>=shift),
                'launch':{**launch, 'status':self.launch_status, 'message':self.launch_message,
                          'elapsed_s':max(0,now-self.launch['started']) if self.launch_status=='running' else None,
                          'can_arm':bool(speed and speed[1]<=1 and self.still_since is not None and speed[0]-self.still_since>=2 and self.still_samples>=2)},
                'laps':{'active':self.lap is not None, 'mode':self.lap_mode, 'message':self.lap_message,
                        'elapsed_s':now-self.lap['lap_at'] if self.lap and self.lap['lap_at'] is not None else None,
                        'distance_m':self.lap['distance_m'] if self.lap else None, 'distance_complete':self.lap['distance_complete'] if self.lap else False,
                        'completed':copy.deepcopy(self.laps), 'gate_set':self.gate is not None,
                        'gps_ready':self.good_fix(gps, now), 'can_set_gate':bool(self.good_fix(gps,now) and finite(gps.get('heading')) and gps.get('speedMs',0)>=2)},
                'gps':{'fresh':self.good_fix(gps,now), 'accuracy_m':gps.get('accuracyM') if gps else None},
                'results':copy.deepcopy(self.results), 'g_calibrated':motion.get('calibration') is not None}
