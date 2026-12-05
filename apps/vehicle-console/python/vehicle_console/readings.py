"""Shared readout catalog and per-slot display overrides for every screen.

Adding a catalog entry makes it available to every reading picker. A new UI
readout with a stable ID is discovered automatically; no per-page action API
or gesture handler is required. Overrides never alter recording/timing inputs.
"""
import re
from .vehicle import LABELS
from .signals import UNITS
from .catalog import FIELD_METADATA

CATALOG = [dict(id=field, label=label, unit=UNITS[field], group=FIELD_METADATA[field]['group'], kind='signal',
                **{key: FIELD_METADATA[field][key] for key in ('digits', 'scale', 'range', 'summary', 'format', 'enum') if key in FIELD_METADATA[field]})
           for field,label in LABELS.items()]
CATALOG += [dict(id=key, label=label, unit='g', group='Movement', kind='motion', axis=axis, digits=2)
            for key,label,axis in [('forwardG','Forward G',0),('leftG','Lateral G',1),('upG','Vertical G',2),
                                   ('horizontalG','Acceleration',None)]]
CATALOG += [dict(id='gyro'+axis, label=label, unit='°/s', group='Movement', kind='gyro', axis=index, digits=1)
            for index,(axis,label) in enumerate([('X','Rotation X'),('Y','Rotation Y'),('Z','Rotation Z')])]
CATALOG += [dict(id=key, label=label, unit='s · estimate', group='Performance', kind='launch-target', target=target, digits=2)
            for key,label,target in [('time100','0–100 km/h','0_100_kph'),('time60','0–60 mph','0_60_mph'),
                                      ('time30','0–30 mph','0_30_mph'),('time30Kph','0–30 km/h','0_30_kph'),
                                      ('time50Kph','0–50 km/h','0_50_kph'),('time100m','100 m','100_m'),
                                      ('time200m','200 m','200_m'),('timeEighth','⅛ mile','eighth_mile'),
                                      ('time400m','400 m','400_m'),('timeQuarter','¼ mile','quarter_mile'),
                                      ('time1000m','1,000 m','1000_m'),('timeDistance','Distance time','distance')]]
CATALOG += [dict(id=key,label=label,unit='km/h',group='Trip',kind='trip',target=target,digits=1)
            for key,label,target in [('averageSpeed','Average speed','average'),('topSpeed','Top speed','max')]]
CATALOG += [dict(id=key,label=label,unit='km/h',group='Performance',kind='launch-stat',target=target,digits=1)
            for key,label,target in [('runAverageSpeed','Run average','average_speed_kph'),('runTopSpeed','Run top speed','top_speed_kph')]]
CATALOG += [dict(id=key, label=label, unit=unit, group='Performance', kind=kind, digits=digits)
            for key,label,unit,kind,digits in [('launchElapsed','Elapsed','s','launch-elapsed',1),
                                              ('launchDistance','Distance','m · estimate','launch-distance',0),
                                              ('launchPeak','Peak G','horizontal g','launch-peak',2)]]
CATALOG += [dict(id=key, label=label, unit='min : sec', group='Laps', kind='lap', target=target, digits=1)
            for key,label,target in [('lapCurrent','Current lap','current'),('lapLast','Last lap','last'),
                                      ('lapBest','Best lap','best')]]
CATALOG += [dict(id=key, label=label, unit='', group='Diagnostics', kind='diagnostic', target=target, digits=0)
            for key,label,target in [('mil','Check-engine light','mil'),('codeCount','Reported code count','reported_code_count')]]
METRICS = frozenset(item['id'] for item in CATALOG)
SLOT = re.compile(r'[a-z][a-z0-9_-]{0,79}\Z')


def saved_overrides(settings):
    values=settings.get('reading_overrides', {})
    if not isinstance(values,dict):return {}
    return {slot:metric for slot,metric in list(values.items())[:128]
            if isinstance(slot,str) and SLOT.fullmatch(slot) and isinstance(metric,str) and metric in METRICS}


def update_override(settings,payload):
    if not isinstance(payload,dict) or set(payload)!={'slot','metric'}:
        raise ValueError('Choose a reading slot and metric')
    slot,metric=payload['slot'],payload['metric']
    if not isinstance(slot,str) or not SLOT.fullmatch(slot):
        raise ValueError('Invalid reading slot')
    if metric is not None and (not isinstance(metric,str) or metric not in METRICS):
        raise ValueError('Unknown reading')
    values=saved_overrides(settings)
    if metric is None:values.pop(slot,None)
    else:
        if slot not in values and len(values)>=128:raise ValueError('Too many custom reading slots')
        values[slot]=metric
    settings['reading_overrides']=values
    return values.copy()


def snapshot(settings):
    return {'catalog':[item.copy() for item in CATALOG], 'overrides':saved_overrides(settings)}
