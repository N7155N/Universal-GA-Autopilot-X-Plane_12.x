"""Universal GA autopilot panel V3.1.6 — X-Plane 12.4, Windows/macOS/Linux, simulation only."""
import tkinter as tk
from tkinter import font as tkfont
import math
try:
    import winsound
except ImportError:
    winsound=None
import socket, struct, json, time, ipaddress
import subprocess, sys, os, tempfile, re, logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

IS_MAC = sys.platform == 'darwin'
IS_LINUX = sys.platform.startswith('linux')
TARGET = ('127.0.0.1', 49000)
AP = 'sim/cockpit2/autopilot/'
CMD = 'sim/autopilot/'
REFS = {k: AP+v for k,v in {
 'IAS':'airspeed_dial_kts','HDG':'heading_dial_deg_mag_pilot','ALT':'altitude_dial_ft','VS':'vvi_dial_fpm',
 'heading':'heading_status','nav':'nav_status','approach':'approach_status','bc':'backcourse_status',
 'alt':'altitude_hold_status','vs':'vvi_status','ias':'speed_status','fd':'flight_director_command_bars_pilot',
 'ap':'autopilot_on_or_cws','bank':'bank_angle_mode'}.items()}
REFS.update(yaw='sim/cockpit2/switches/yaw_damper_on', aircraft='sim/aircraft/view/acf_ui_name', bank_values=AP+'bank_angles_values')
ACTUAL = {'actual_ias': ('ACT IAS · KT', 'sim/cockpit2/gauges/indicators/airspeed_kts_pilot'),
          'actual_hdg': ('ACT HDG · °M', 'sim/cockpit2/gauges/indicators/heading_AHARS_deg_mag_pilot'),
          'actual_alt': ('ACT ALT · FT', 'sim/cockpit2/gauges/indicators/altitude_ft_pilot'),
          'qnh': ('BARO · hPa', 'sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot')}
REFS.update({k: ref for k, (_, ref) in ACTUAL.items()})
BUTTONS = [('FD','fdir_command_bars_toggle','fd'),('AP ENG','servos_toggle','ap'),('YAW ENG','sim/systems/yaw_damper_toggle','yaw'),
 ('HDG','heading','heading'),('NAV','NAV','nav'),('APPR','approach','approach'),('B/C','back_course','bc'),('TO/GA','take_off_go_around','toga'),
 ('ALT','altitude_hold','alt'),('ALT SEL','altitude_arm','alt_arm'),('VS','vertical_speed_pre_sel','vs'),('IAS','level_change','ias'),
 ('½ BANK','bank_limit_toggle','half'),('▲ UP','nose_up',None),('▼ DN','nose_down',None)]
BASE_BUTTONS=tuple(BUTTONS)
BUTTONS += [('VNV','vnav','vnav'),('LNAV','gpss','gpss'),('VNAV','FMS','fms_vnav'),
            ('A/T ARM','autothrottle_arm','at_arm'),('A/T SPD','autothrottle_on','at_speed'),
            ('A/T OFF','autothrottle_hard_off','at_off')]
STEPS={'IAS':(1,5,0,350),'HDG':(1,5,0,359),'CRS':(1,5,0,359),'ALT':(100,1000,-1000,40000),'VS':(100,500,-6000,6000)}
DIAL_COMMANDS={'IAS':'airspeed','HDG':'heading','ALT':'altitude','VS':'vertical_speed'}
# Native pilot HSI source commands. Display only confirmed simulator state.
SOURCE_NAMES={0:'NAV1',1:'NAV2',2:'GPS'}
CDI_COMMANDS={0:'sim/autopilot/hsi_select_nav_1',1:'sim/autopilot/hsi_select_nav_2',2:'sim/autopilot/hsi_select_gps'}
COURSE_COMMANDS={0:'sim/radios/obs1',1:'sim/radios/obs2',2:'sim/radios/obs_HSI'}
COURSE_REFS={0:'nav1_obs',1:'nav2_obs',2:'gps_course'}
APPROACH_COMMANDS={'NAV','approach','back_course'}
NAV_COMMANDS=set(CDI_COMMANDS.values()) | {c+suffix for c in COURSE_COMMANDS.values() for suffix in ('_up','_down')}
ALLOWED_COMMANDS={'knots_mach_toggle'} | {c for _,c,_ in BUTTONS} | {c+suffix for c in DIAL_COMMANDS.values() for suffix in ('_up','_down')} | NAV_COMMANDS
# Native Plane Maker autopilot types. These are capability templates, not
# proof that a third-party aircraft accepts every native command.
AP_MODELS={0:'CUSTOM AP',1:'AIRLINER',2:'GFC 700',3:'S-TEC 55',4:'S-TEC 55 + ALT',
           5:'KAP 140 1 AXIS',6:'KAP 140 2 AXIS',7:'KAP 140 + ALT',
           8:'PIPER AUTOCONTROL',9:'COLLINS FCS-65'}
PROFILE_NAMES=('AUTO','CLASSIC GA','MODERN GA','AIRLINER','CUSTOM')
LEGACY_PROFILES={'TRANSPORT':'AIRLINER','DIAMOND':'MODERN GA','SAAB 340':'MODERN GA',
                 'BARON':'CLASSIC GA','BOEING':'AIRLINER','AIRBUS':'AIRLINER'}
ALL_KEYS={label for label,_,_ in BUTTONS}
LATERAL_KEYS={'FD','AP ENG','HDG','NAV','APPR','B/C'}
CORE_VERT={'ALT','ALT SEL','VS','▲ UP','▼ DN'}
VERT_KEYS=CORE_VERT|{'IAS','TO/GA','VNV','VNAV'}
THRUST_KEYS={'A/T ARM','A/T SPD','A/T OFF'}
ADVANCED_KEYS=THRUST_KEYS|{'VNV','VNAV','LNAV'}
CORE_KEYS=CORE_VERT|{'AP ENG'}
KEY_COMMANDS={label:command for label,command,_ in BUTTONS}
DIAL_VERTICAL={'ALT','VS','IAS'}
DIAL_BY_COMMAND={c+suffix:k for k,c in DIAL_COMMANDS.items() for suffix in ('_up','_down')}
KEY_BY_COMMAND={c:k for k,c,_ in BUTTONS}
NATIVE_PROFILE={1:'AIRLINER',2:'MODERN GA',9:'MODERN GA',**{i:'CLASSIC GA' for i in range(3,9)}}
# Same positions for every profile. One VNAV position, with native GA or FMS command.
UNIVERSAL_LAYOUT=('FD','AP ENG','YAW ENG','HDG','LNAV',
                  'NAV','APPR','B/C','VNV','A/T ARM',
                  'ALT','ALT SEL','VS','IAS','A/T SPD',
                  'TO/GA','½ BANK','▲ UP','▼ DN','A/T OFF')
NAME_BYTES=48
def native_transport_icao(icao):
    # Retain the existing conservative A/T equipment proxy, not a separate layout.
    return bool(re.fullmatch(r'B(?:73[0-9]|3[789]M|74[0-9]|75[0-9]|76[0-9]|77[0-9]|78[0-9]|77W|78X)|A(?:31[89]|32[0-1]|20[0-9]|21[0-9]|30[0-9]|33[0-9]|34[0-9]|35[0-9]|38[0-9])|A(?:20|21|32|33)N',icao))

def key_layout(p):
    return tuple('VNAV' if k=='VNV' and p['native']==1 else k for k in UNIVERSAL_LAYOUT)

def display_label(p,k):
    return {'ALT SEL':'CAPT ALT','YAW ENG':'YD','IAS':'FLC','VNV':'VNAV'}.get(k,k)

def thrust_feedback(v):
    arm,mode,on=v.get('at_arm'),v.get('at_enabled'),v.get('at_on')
    if arm not in (0,1) or mode not in (-1,0,1,2,3) or on not in (0,1): return ('?',-1)
    if mode==-1 and arm==0 and on==0: return ('OFF',0)
    if arm==1 and on==1 and mode in (1,2,3): return ({1:'SPD',2:'REF',3:'IDLE'}[mode],2)
    if arm==1 and on==0 and mode in (0,1,2,3): return ('ARM' if mode==0 else 'NOT ACTIVE',1)
    return ('?',-1)


def aircraft_icao(v):
    chars=[]
    for i in range(4):
        x=v.get(f'icao{i}')
        if not isinstance(x,(int,float)) or not math.isfinite(x) or int(x)!=x: return ''
        if x==0: break
        if not 32<=x<127: return ''
        chars.append(chr(int(x)))
    return ''.join(chars).strip()

def aircraft_name(v):
    # Optional UDP byte indexing, not a filesystem lookup. Never invent a name
    # from missing/malformed bytes; return the verified prefix only if complete.
    data=bytearray()
    for i in range(NAME_BYTES):
        x=v.get(f'ui_name{i}')
        if not isinstance(x,(int,float)) or not math.isfinite(x) or int(x)!=x or not 0<=x<=255: return ''
        if x==0: break
        data.append(int(x))
    try: name=data.decode('utf-8').strip()
    except UnicodeDecodeError: return ''
    return name if name and all(c.isprintable() for c in name) else ''

def native_type(v):
    t=v.get('ap_type')
    return int(t) if t in AP_MODELS else None

def profile_identity(v):
    icao=aircraft_icao(v)
    name=aircraft_name(v)
    if not icao and not name: return None
    t=native_type(v)
    # Distinguish known avionics variants even when ICAO codes match.
    return json.dumps([icao,t,name],ensure_ascii=True,separators=(',',':'))

def anonymous_signature(v):
    return (native_type(v),v.get('single_axis'),v.get('ap_override'))

def aircraft_label(v):
    return aircraft_icao(v) or aircraft_name(v) or 'Unidentified aircraft'

def clean_preferences(raw):
    out={}
    if not isinstance(raw,dict): return out
    for key,entry in raw.items():
        if not isinstance(key,str) or len(key)>300 or not isinstance(entry,dict): continue
        choice=entry.get('choice')
        if not isinstance(choice,str): continue
        choice=LEGACY_PROFILES.get(choice,choice)
        if choice not in PROFILE_NAMES or choice=='AUTO': continue
        keys=entry.get('keys')
        keys=sorted({x for x in keys if isinstance(x,str) and x in ALL_KEYS}) if isinstance(keys,list) else []
        out[key]={'choice':choice,'keys':keys}
    return out

def custom_keys(keys):
    return CORE_KEYS|(set(keys)&ALL_KEYS)

def resolve_profile(v,prefs,connected=False,temporary=None):
    identity=profile_identity(v)
    t=native_type(v)
    icao=aircraft_icao(v)
    single=v.get('single_axis')==1 or t==5
    pitch_capable=(v.get('single_axis')==0 or t in (1,2,3,4,6,7,8,9)) and not single
    entry=prefs.get(identity,{}) if identity else (temporary or {} if connected else {})
    choice=entry.get('choice','AUTO')
    choice=LEGACY_PROFILES.get(choice,choice) if isinstance(choice,str) else 'AUTO'
    if choice not in PROFILE_NAMES: choice='AUTO'
    active=NATIVE_PROFILE.get(t,'CLASSIC GA') if choice=='AUTO' else choice
    native_ok=v.get('ap_override')==0
    if choice=='AUTO' and v.get('ap_override')==1: active='CLASSIC GA'
    requested=custom_keys(entry.get('keys',[])) if choice=='CUSTOM' else set(ALL_KEYS)
    keys=LATERAL_KEYS&requested
    keys.add('AP ENG')
    if pitch_capable: keys|=CORE_VERT
    # Optional native functions are capability requests, never simulated overrides.
    # Explicit Custom choice can request additional verified equipment.
    explicit=lambda k: choice=='CUSTOM' and k in requested
    modern=active in ('MODERN GA','AIRLINER') or explicit('IAS')
    if pitch_capable and modern and (native_ok and t in (1,2,9) or explicit('IAS')):
        keys.add('IAS')
    if v.get('yaw') in (0,1) and (v.get('yaw')==1 or
            (native_ok and (t in (1,9) or icao in ('TBM7','TBM8','TBM9','TBM0','SF34'))) or explicit('YAW ENG')):
        keys.add('YAW ENG')
    if pitch_capable and v.get('toga_vert') in (0,1,2) and v.get('toga_lat') in (0,2) and (
            (native_ok and t in (1,2,9)) or explicit('TO/GA')):
        keys.add('TO/GA')
    if v.get('bank') in (0,1,2,3,4,5,6) and len({v.get('bank'+str(i)) for i in range(6) if isinstance(v.get('bank'+str(i)),(int,float)) and v['bank'+str(i)]>0})>=2 and (
            (native_ok and t in (1,2,9)) or explicit('½ BANK')):
        keys.add('½ BANK')
    if pitch_capable and native_ok and t==2 and (active=='MODERN GA' or explicit('VNV') or explicit('VNAV')) and v.get('vnav') in (0,1,2):
        keys.add('VNV')
    # Airliner VNAV can use thrust; preserve existing A/T equipment guard.
    native_airliner=pitch_capable and native_ok and t==1 and v.get('single_axis')==0
    airliner_enabled=active=='AIRLINER' or choice=='CUSTOM'
    if native_airliner and airliner_enabled:
        if v.get('gpss') in (0,2): keys.add('LNAV')
        if native_transport_icao(icao) and thrust_feedback(v)[1]>=0:
            keys|=THRUST_KEYS
            if v.get('fms_vnav') in (0,1): keys.add('VNAV')
    if choice=='CUSTOM': keys&=requested|CORE_KEYS|({'VNV','VNAV'} if requested&{'VNV','VNAV'} else set())
    if single or not pitch_capable: keys-=VERT_KEYS|THRUST_KEYS
    if not identity and connected:
        # No persistent identity: allow only conservative native GA controls.
        keys &= LATERAL_KEYS|CORE_VERT
    if not identity and not connected: keys.clear()
    dials={'HDG','CRS','qnh'}
    if pitch_capable: dials|={'ALT','VS'}
    # Native units; when Mach selected, require valid Mach target readback.
    mach_capable=bool(keys&{'IAS','A/T SPD'} and pitch_capable and native_ok and (
        t==1 or (t==2 and icao in ('TBM7','TBM8','TBM9','TBM0'))) and
        v.get('mach_mode') in (0,1))
    if keys&({'IAS','A/T SPD'}) and (v.get('mach_mode')==0 or
            (mach_capable and v.get('mach_mode')==1 and 0<v.get('speed_target',0)<2)):
        dials.add('IAS')
    if not identity and not connected: dials.clear(); mach_capable=False
    return dict(identity=identity,native=t,model=AP_MODELS.get(t,'UNKNOWN AP'),choice=choice,
                active=active,single=single,keys=frozenset(keys),dials=frozenset(dials),mach=mach_capable,
                addon=v.get('ap_override')==1,name=aircraft_name(v),requested_keys=frozenset(requested))

def valid_target(host,port):
    # Native UDP is unauthenticated. Support trusted local IPv4/LAN only.
    try:
        ip=ipaddress.IPv4Address(str(host).strip())
        if not any(ip in ipaddress.IPv4Network(n) for n in
                   ('127.0.0.0/8','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','100.64.0.0/10')):
            return None
        p=int(port)
        if str(port).strip()!=str(p) or not 1<=p<=65535: return None
        return str(ip),p
    except (ValueError,TypeError): return None

COMPACT_W=1217
COMPACT_H=232
def course_state(values):
    # NAV OBS is the selected radial, even where the ILS course is fixed.
    # GPS's reported course is read-only when following a flight-plan leg.
    source=values.get('source')
    if source not in SOURCE_NAMES:
        return None,None,'NO SOURCE',False
    src=int(source)
    value=values.get(COURSE_REFS[src])
    valid=value is not None and math.isfinite(value) and 0<=value<=360
    if src==2:
        obs=values.get('gps_sequencing')==1
        if values.get('gps_wpt_valid')==0 and not obs: valid=False
        return src,value if valid else None,'GPS OBS' if obs else 'GPS DTK',valid and obs
    return src,value if valid else None,SOURCE_NAMES[src]+' OBS',valid

CONFIG=Path.home()/'.c90_autopilot.json'
PROFILE=Path.home()/'.universal_ga_profiles.json'
LOG=Path.home()/('Library/Logs/Universal_GA_Autopilot.log' if IS_MAC else '.universal_ga_autopilot.log')
logger=logging.getLogger('UniversalGA')
logger.addHandler(logging.NullHandler())
FRESH_SECONDS=3.0
def setup_log():
    try:
        LOG.parent.mkdir(parents=True,exist_ok=True)
        handler=RotatingFileHandler(LOG,maxBytes=128*1024,backupCount=1,encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    except OSError:
        pass

COLORS={'IAS':'#55d8ff','HDG':'#e0e7e8','CRS':'#83d6e7','ALT':'#ffd166','VS':'#7ce8b1','qnh':'#ffb987','actual_ias':'#55d8ff','actual_hdg':'#e0e7e8','actual_alt':'#ffd166'}

# Native UDP packet formats validated in C90_UDP_Heading_Test.py.
REFS.pop('aircraft'); REFS.pop('bank_values')
REFS.update({f'icao{i}':f'sim/aircraft/view/acf_ICAO[{i}]' for i in range(4)})
REFS.update({f'bank{i}':AP+f'bank_angles_values[{i}]' for i in range(6)})
IDS = dict(enumerate(REFS, 1))
REQUIRED = set(REFS) - {f'bank{i}' for i in range(6)} - {f'icao{i}' for i in range(4)}

OPTIONAL = {'gs':AP+'glideslope_status', 'servos':AP+'servos_on',
 'ap_bits':'sim/cockpit/autopilot/autopilot_state',
 'source':'sim/cockpit2/radios/actuators/HSI_source_select_pilot',
 'gs1_flag':'sim/cockpit2/radios/indicators/nav1_flag_glideslope_mech',
 'gs2_flag':'sim/cockpit2/radios/indicators/nav2_flag_glideslope_mech',
 'gps_vertical':'sim/cockpit/radios/gps_has_glideslope',
 'nav1_obs':'sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot',
 'nav2_obs':'sim/cockpit2/radios/actuators/nav2_obs_deg_mag_pilot',
 'gps_course':'sim/cockpit/radios/gps_course_degtm',
 'gps_sequencing':'sim/cockpit/radios/gps_sequencing',
 # Read-only monitoring: AP side, selected receiver, signal flags, and native modes.
 'ap_side':AP+'autopilot_source',
 'source_copilot':'sim/cockpit2/radios/actuators/HSI_source_select_copilot',
 'ap_override':'sim/operation/override/override_autopilot',
 'nav_src_ref':'sim/cockpit2/radios/indicators/nav_src_ref',
 'ian_mode':'sim/cockpit2/radios/indicators/ian_mode',
 'nav1_freq':'sim/cockpit/radios/nav1_freq_hz',
 'nav2_freq':'sim/cockpit/radios/nav2_freq_hz',
 'nav1_horizontal':'sim/cockpit2/radios/indicators/nav1_display_horizontal',
 'nav2_horizontal':'sim/cockpit2/radios/indicators/nav2_display_horizontal',
 'gps_horizontal':'sim/cockpit/radios/gps_fromto',
 'gps_horizontal_copilot':'sim/cockpit/radios/gps_fromto2',
 'gps2_horizontal_copilot':'sim/cockpit/radios/gps2_fromto2',
 'gps2_vertical':'sim/cockpit/radios/gps2_has_glideslope',
 'gpss':AP+'gpss_status','vnav':AP+'vnav_status',
 'fms_vnav':AP+'fms_vnav','at_arm':AP+'autothrottle_arm','at_enabled':AP+'autothrottle_enabled','at_on':AP+'autothrottle_on',
 'mach_mode':'sim/cockpit/autopilot/airspeed_is_mach','speed_target':AP+'airspeed_dial_kts_mach',
 'roll':AP+'roll_status','pitch':AP+'pitch_status',
 'toga_lat':AP+'TOGA_lateral_status','toga_vert':AP+'TOGA_status'}
OPTIONAL.update({
 'mp_left':'sim/cockpit2/engine/indicators/MPR_in_hg[0]',
 'mp_right':'sim/cockpit2/engine/indicators/MPR_in_hg[1]',
 'gear_handle':'sim/cockpit2/controls/gear_handle_down',
 'ground':'sim/flightmodel/failures/onground_any',
 'flaps':'sim/cockpit2/controls/flap_ratio',
 'agl':'sim/flightmodel/position/y_agl',
 'master':'sim/cockpit/electrical/battery_on',
 'native_horn':'sim/cockpit2/annunciators/gear_warning_aural',
 **{f'gear{i}':f'sim/flightmodel2/gear/deploy_ratio[{i}]' for i in range(3)}})
# Optional, read-only native XP12 navigation/weather values.
RADIO_IND = 'sim/cockpit2/radios/indicators/'
OPTIONAL.update({
    # Optional readbacks: indicated VSI, source-side ILS needle, and native AP configuration.
    'actual_vs': 'sim/cockpit2/gauges/indicators/vvi_fpm_pilot',
    'ap_type': 'sim/aircraft/autopilot/preconfigured_ap_type',
    'single_axis': 'sim/aircraft/autopilot/single_axis_autopilot',
    **{f'ui_name{i}':f'sim/aircraft/view/acf_ui_name[{i}]' for i in range(NAME_BYTES)},
    **{f'gs{n}_dots_{side}': RADIO_IND+f'nav{n}_vdef_dots_{side}'
       for n in (1,2) for side in ('pilot','copilot')},
    'area_qnh_pas': 'sim/weather/aircraft/qnh_pas',
    'nav1_dme_nm': RADIO_IND+'nav1_dme_distance_nm',
    'nav1_dme_valid': RADIO_IND+'nav1_has_dme',
    'nav2_dme_nm': RADIO_IND+'nav2_dme_distance_nm',
    'nav2_dme_valid': RADIO_IND+'nav2_has_dme',
    'gps_wpt_nm': RADIO_IND+'gps_dme_distance_nm',
    'gps_wpt_valid': RADIO_IND+'gps_has_dme',
})
DISTANCE_READOUTS = (
    ('NAV1 DME', 'nav1_dme_nm', 'nav1_dme_valid'),
    ('NAV2 DME', 'nav2_dme_nm', 'nav2_dme_valid'),
    ('GPS WPT', 'gps_wpt_nm', 'gps_wpt_valid'),
)
def format_distance(values, distance_key, validity_key):
    """A confirmed absent signal/destination is zero; missing/stale data is unknown."""
    valid = values.get(validity_key)
    distance = values.get(distance_key)
    if valid == 0:
        return '0.0', '#858c8d'
    if valid == 1 and distance is not None and math.isfinite(distance) and 0 <= distance < 25000:
        return f'{distance:.1f}', '#83d6e7'
    return '---', '#858c8d'

def format_area_qnh(values):
    pressure = values.get('area_qnh_pas')
    if pressure is None or not math.isfinite(pressure) or not 80000 <= pressure <= 110000:
        return 'AREA --- hPa', '#858c8d'
    return f'AREA {pressure/100:.0f} hPa', '#83d6e7'

# Optional settings/profile files are never required for startup.
def read_json_object(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, UnicodeError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}

def load_profiles(path):
    profiles = {}
    for aircraft, entry in read_json_object(path).items():
        if not isinstance(aircraft, str) or not isinstance(entry, dict):
            continue
        clean = dict(entry)
        refs = entry.get('refs')
        if isinstance(refs, dict):
            clean['refs'] = {
                name: ref for name, ref in refs.items()
                if name in ('gps_mode','CPLD','ARM') and isinstance(ref,str)
                and ref and '\0' not in ref
                and len(ref.encode('utf-8', errors='replace')) < 400
                and not any(0xD800 <= ord(c) <= 0xDFFF for c in ref)
            }
        else:
            clean.pop('refs', None)
        for key in ('active', 'gps_modes'):
            if not isinstance(entry.get(key), dict):
                clean.pop(key, None)
        profiles[aircraft] = clean
    return profiles

def save_geometry(path, geometry, night_mode=False, preferences=None, target=None):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                        dir=path.parent, prefix=path.name+'.',
                                        delete=False) as stream:
            temporary = Path(stream.name)
            data={'geometry':geometry, 'face_version':1, 'night_mode':bool(night_mode)}
            if preferences is not None: data['adaptive_profiles']=preferences
            if target is not None: data['udp_target']={'host':target[0],'port':target[1]}
            json.dump(data, stream)
        os.replace(temporary, path)
    except OSError:
        if temporary:
            try: temporary.unlink(missing_ok=True)
            except OSError: pass

def gear_sound_path():
    # PyInstaller supplies __file__ relative to its bundle root.
    candidates = [Path(__file__).with_name('GA_GearWarning.wav')]
    if getattr(sys, 'frozen', False):
        bundle = getattr(sys, '_MEIPASS', None)
        if bundle:
            candidates.append(Path(bundle)/'GA_GearWarning.wav')
        if IS_MAC:
            candidates.append(Path(sys.executable).parent.parent/'Resources'/'GA_GearWarning.wav')
    return next((path for path in candidates if path.is_file()), None)

# Optional aircraft-specific scalar datarefs, supplied by a verified aircraft profile.
PROFILES=load_profiles(PROFILE)
for aircraft, profile in PROFILES.items():
    for name, path in profile.get('refs',{}).items():
        OPTIONAL[f'profile:{aircraft}:{name}']=path
REFS.update(OPTIONAL)
IDS = dict(enumerate(REFS, 1))
# Read-only FMA: this never generates an autopilot command, writes a dataref,
# or decides when an axis captures. Native enums and bitmask are independent
# readback channels; conflicting reports are not displayed as confirmed modes.
FMA_FIELDS=(('lat','LATERAL'),('lat_arm','ARM'),('vert','VERTICAL'),
            ('vert_arm','ARM'),('ap','AP / FD'),('appr','APPROACH'))
FMA_COLORS={-1:'#a7adad',0:'#858c8d',1:'#ffc66d',2:'#86e4a9',3:'#ff746e'}
def mode_enum(value):
    return int(value) if value in (0,1,2) else None

def ap_bitmask(v):
    value=v.get('ap_bits')
    if isinstance(value,(int,float)) and math.isfinite(value) and 0<=value<=0xffffffff and int(value)==value:
        return int(value)
    return None

def checked_mode(v,key,armed,engaged,issues):
    """Use the native state or the bitmask fallback; never invent a capture."""
    state=mode_enum(v.get(key))
    bits=ap_bitmask(v)
    other=None
    if bits is not None:
        if armed and bits&armed and bits&engaged:
            issues.add(key.upper()); return None
        other=2 if bits&engaged else 1 if armed and bits&armed else 0
    if key in v and state is None:
        issues.add(key.upper()); return None
    if state is not None and other is not None and state!=other:
        issues.add(key.upper()); return None
    return state if state is not None else other

def radio_kind(value):
    # Legacy NAV frequency is normally 11030 for 110.30 MHz. Accept full
    # 10-Hz units as well, and reject invalid/unassigned channel values.
    if not isinstance(value,(int,float)) or not math.isfinite(value): return None
    if 10800000<=value<=11795000: value=value/1000
    if not 10800<=value<=11795 or int(value)!=value or int(value)%5: return None
    return 'LOC' if value<11200 and (int(value)//10)%2 else 'VOR'

def bool_signal(value):
    return True if value==1 else False if value==0 else None

def gs_deviation(v):
    # Signed native ILS needle deviation in dots, NOT a calculated glidepath.
    # The actual AP's source/side may differ from the pilot CDI selector.
    side=v.get('ap_side')
    src=v.get('source' if side==0 else 'source_copilot') if side in (0,1) else None
    if src not in (0,1) or v.get('bc') in (1,2): return None
    if v.get('ian_mode') in (1,2) and v.get('nav_src_ref')!=2: return None
    n=int(src)+1
    if radio_kind(v.get(f'nav{n}_freq'))!='LOC' or v.get(f'gs{n}_flag')!=0:
        return None
    value=v.get(f'gs{n}_dots_'+('pilot' if side==0 else 'copilot'))
    if not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value)>99: return None
    return value

def format_gs(v):
    value=gs_deviation(v)
    if value is None: return 'GS --- dot','#858c8d'
    # Avoid a negative signed zero after rounding.
    value=0.0 if abs(value)<.05 else value
    return f'GS {value:+.1f} dot','#83d6e7'

def approach_monitor(v, pending=False, failed=False):
    issues=set()
    bits=ap_bitmask(v)
    nav=checked_mode(v,'nav',256,512,issues)
    gs=checked_mode(v,'gs',1024,2048,issues)
    hdg=checked_mode(v,'heading',0,2,issues)
    alt=checked_mode(v,'alt',32,16384,issues)
    vs=checked_mode(v,'vs',0,16,issues)
    ias=checked_mode(v,'ias',0,8|64,issues)
    gpss=checked_mode(v,'gpss',0,524288,issues)
    vnav=checked_mode(v,'vnav',131072,262144,issues)
    roll=checked_mode(v,'roll',0,4,issues)
    pitch=checked_mode(v,'pitch',0,128,issues)
    # Backcourse is a native lateral modifier of NAV, not a separate bit.
    bc=mode_enum(v.get('bc'))
    appr=mode_enum(v.get('approach'))
    side=v.get('ap_side')
    pilot=v.get('source')
    src=v.get('source' if side==0 else 'source_copilot') if side in (0,1) else None
    if src not in SOURCE_NAMES: src=None
    source_name=SOURCE_NAMES.get(src,'?')
    if side==1: source_name+=' R'
    kind='GPS' if src==2 else radio_kind(v.get('nav%d_freq'%(src+1))) if src in (0,1) else None
    horizontal=vertical=None
    vertical_label='GS/GP'
    if src in (0,1):
        horizontal=bool_signal(v.get('nav%d_horizontal'%(src+1)))
        flag=v.get('gs%d_flag'%(src+1))
        vertical=True if flag==0 else False if flag==1 else None
        # A received radio glide slope is an additional indication of LOC.
        if kind is None and horizontal is True and vertical is True: kind='LOC'
        if kind=='LOC': vertical_label='GS'
    elif src==2:
        # Copilot GPS may be a shared receiver or GPS2; if those reports
        # disagree, do not guess which receiver the aircraft is using.
        h=v.get('gps_horizontal' if side==0 else 'gps_horizontal_copilot')
        horizontal=h in (1,2) if h in (0,1,2) else None
        vertical=bool_signal(v.get('gps_vertical'))
        if side==1:
            h2=v.get('gps2_horizontal_copilot')
            second=h2 in (1,2) if h2 in (0,1,2) else None
            if horizontal!=second: horizontal=None
            if vertical!=bool_signal(v.get('gps2_vertical')): vertical=None
        vertical_label='GP'
    # Integrated approach modes may drive synthetic glidepaths, even with
    # a radio LOC laterally. Do not interpret a mechanical GS flag as GP.
    ian=v.get('ian_mode')
    ref=v.get('nav_src_ref')
    if ian in (1,2):
        if ref==1:
            vertical_label='GP'; vertical=None
            if ian==2 and src!=2: kind='NAV'; horizontal=None
        elif ref==3:
            kind='GLS'; vertical_label='GP'; horizontal=vertical=None
        elif ref==2 and src in (0,1):
            kind='LOC'; vertical_label='GS'
        elif ref not in (0,1,2,3):
            kind='NAV'; vertical_label='GS/GP'; horizontal=vertical=None
    lat_label='BC' if bc in (1,2) else (kind or 'NAV')
    # Native active mode, then separately native armed modes. A conflict
    # between axes is surfaced rather than assigning a misleading priority.
    lat_candidates=[(lat_label,nav),( 'HDG',hdg),('GPSS',gpss),('ROLL',roll)]
    vert_candidates=[(vertical_label,gs),('ALT',alt),('VS',vs),('IAS',ias),('VNAV',vnav),('PIT',pitch)]
    toga_lat=checked_mode(v,'toga_lat',0,32768,issues)
    toga_vert=checked_mode(v,'toga_vert',0,65536,issues)
    go_label='TO' if v.get('ground')==1 else 'GA'
    if bits is not None:
        lat_candidates.extend(((go_label,toga_lat),('HDG HOLD',2 if bits&1048576 else 0),
                               ('RATE',2 if bits&2097152 else 0),('TRK',2 if bits&4194304 else 0)))
        vert_candidates.extend(((go_label,toga_vert),('FPA',2 if bits&8388608 else 0),
                                ('VNAV SPD',2 if bits&8192 else 0)))
    else:
        lat_candidates.append((go_label,toga_lat))
        vert_candidates.append((go_label,toga_vert))
    # BC status can be active with a native nav engagement; label the
    # native NAV channel as BC only when the backcourse is actually active.
    if bc==1 and nav==2: lat_candidates[0]=(kind or 'NAV',nav)
    if bc==2 and nav!=2:
        issues.add('BC')
    def active_slot(candidates,axis,keys):
        names=[name for name,status in candidates if status==2]
        if issues.intersection(keys) or len(names)>1:
            if len(names)>1: issues.add(axis)
            return ('MODE ?',1)
        return (names[0],2) if names else ('---',-1) if any(status is None for _,status in candidates) else ('OFF',0)
    lat=active_slot(lat_candidates,'LAT',{'NAV','HDG','GPSS','ROLL','BC','TOGA_LAT'})
    vert=active_slot(vert_candidates,'VERT',{'GS','ALT','VS','IAS','VNAV','PITCH','TOGA_VERT'})
    lat_arm=(lat_label,1) if nav==1 or bc==1 else ('?',1) if nav is None else ('—',0)
    arms=[name for name,state in ((vertical_label,gs),('ALT',alt),('VNAV',vnav)) if state==1]
    vert_arm=('+'.join(arms),1) if arms else ('?',1) if gs is None or alt is None else ('—',0)
    if bc in (1,2) and gs in (1,2):
        # Never depict a back-course as a valid front-course ILS descent.
        issues.add('BC/GS'); vert=('MODE ?',1); vert_arm=('?',1)
    fd=v.get('fd'); servos=v.get('servos')
    ap=('AP',2) if servos==1 else ('FD',2) if fd==1 and servos==0 else ('OFF',0) if fd==0 and servos==0 else ('?',-1)
    # APPR is an independent, native status; green requires both the
    # expected lateral and vertical capture, not just an APR button state.
    appr_mode=appr
    if appr is None: appr_slot=('?',-1)
    elif appr==0: appr_slot=('OFF',0)
    elif appr==2 and nav==2 and gs==2 and bc not in (1,2) and not issues:
        appr_slot=('CAPTURED',2)
    else: appr_slot=('ARMED' if nav!=2 else 'PARTIAL',1)
    # Signal validity is distinct from a captured native mode. No synthetic
    # disconnect, no auto-arming, and no capture solely from signal validity.
    def sig(flag): return 'OK' if flag is True else 'NO SIG' if flag is False else '?'
    if not v:
        return dict(slots={k:('?',-1) for k,_ in FMA_FIELDS},nav_state=None,gs_state=None,
                    appr_state=None,bc_state=None,primary='Navigation telemetry unavailable',
                    secondary='AP source unknown',colour=-1,issues=())
    left=kind or ('NAV' if src in (0,1) else '?')
    secondary=f'AP SRC {source_name} | {left}: {sig(horizontal)} | {vertical_label}: {sig(vertical)}'
    warnings=[]; colour=0
    if nav in (1,2) and horizontal is False:
        warnings.append(f'{lat_label} SIGNAL '+('LOST' if nav==2 else 'UNAVAIL'))
        colour=3 if nav==2 else 1
    if gs in (1,2) and vertical is False and bc not in (1,2):
        # GPS_has_glideslope indicates SBAS/GBAS, not barometric VNAV.
        if vertical_label=='GP':
            warnings.append('GP NOT CONFIRMED'); colour=max(colour,1)
        else:
            warnings.append(f'{vertical_label} SIGNAL '+('LOST' if gs==2 else 'UNAVAIL'))
            colour=max(colour,3 if gs==2 else 1)
    if (nav==2 and horizontal is None) or (gs==2 and vertical is None):
        warnings.append('SIGNAL CHECK'); colour=max(colour,1)
    if issues:
        warnings.append('MODE CHECK'); colour=max(colour,1)
    if v.get('ap_override')==1:
        warnings.append('CUSTOM AP'); colour=max(colour,1)
    if pending or failed:
        warnings.append('CDI WAIT' if pending else 'CDI NOT CONFIRMED'); colour=max(colour,1)
    elif src is None:
        warnings.append('AP SRC ?'); colour=max(colour,1)
    elif side==1 and pilot in SOURCE_NAMES and src!=pilot:
        warnings.append('AP SOURCE DIFFERS'); colour=max(colour,1)
    # Place red signal warnings before lower priority advisories.
    primary=' | '.join(warnings) if warnings else secondary
    if warnings: secondary=f'AP SRC {source_name} | {left}: {sig(horizontal)} | {vertical_label}: {sig(vertical)}'
    else: secondary=f'AP reference: {source_name} | Native approach modes'
    return dict(slots=dict(lat=lat,lat_arm=lat_arm,vert=vert,vert_arm=vert_arm,ap=ap,appr=appr_slot),
                nav_state=nav,gs_state=gs,appr_state=appr_mode,bc_state=bc,primary=primary,
                secondary=secondary,colour=colour,issues=tuple(sorted(issues)))

# RREF is asynchronous. Confirm a sustained OFF state instead of warning
# during the brief normal handover ALT -> GS. Never send control commands here.
VERT_LOSS_SECONDS=.6
MODE_LOG_SECONDS=.2
AP_COMMANDS={command for _,command,_ in BUTTONS}|set(CDI_COMMANDS.values())
MODE_LOG_FIELDS=('ap_bits','heading','nav','gs','approach','alt','vs','ias','pitch','vnav',
                 'roll','bc','servos','fd','source','source_copilot','ap_side','ap_type',
                 'single_axis','ap_override','toga_lat','toga_vert','yaw','mach_mode','speed_target','at_arm','at_enabled','at_on')
CONTEXT_LOG_FIELDS=('actual_alt','ALT','actual_vs','VS','actual_hdg','HDG','actual_ias',
                    'agl','ground','nav1_dme_nm','nav2_dme_nm','nav1_freq','nav2_freq',
                    'gs1_flag','gs2_flag','nav1_horizontal','nav2_horizontal')

def diagnostic_context(v):
    values={k:round(v[k],2) for k in MODE_LOG_FIELDS+CONTEXT_LOG_FIELDS
            if k in v and isinstance(v[k],(int,float)) and math.isfinite(v[k])}
    dots=gs_deviation(v)
    if dots is not None: values['gs_dots']=round(dots,2)
    return json.dumps(values,separators=(',',':'),sort_keys=True)

class ApproachDiagnostics:
    def __init__(self, log=logger):
        self.log=log
        self.aircraft=None
        self.last_vertical=None
        self.off_since=None
        self.warning=None
        self.pending_key=None
        self.pending_since=0.
        self.logged_key=None
    def reset(self):
        self.aircraft=None
        self.last_vertical=None
        self.off_since=None
        self.warning=None
        self.pending_key=None
        self.logged_key=None
    def observe(self,v,m,aircraft,now):
        # Only report fresh, coherent native readback. No overrides or auto-rearming.
        if not v:
            if self.aircraft is not None: self.log.info('AP TELEMETRY LOST aircraft=%s',self.aircraft)
            self.reset()
            return m
        if aircraft!=self.aircraft:
            self.reset()
            self.aircraft=aircraft
        slots=m['slots']
        ap_active=slots['ap']==('AP',2)
        vertical=slots['vert']
        gs_armed=m['gs_state']==1
        armed_label=slots['vert_arm'][0].split('+')[0] if gs_armed else ''
        warning=None
        if not ap_active or v.get('ground')==1:
            self.last_vertical=None
            self.off_since=None
        elif vertical[1]==2:
            self.last_vertical=vertical[0]
            self.off_since=None
        elif vertical==('OFF',0) and (gs_armed or self.last_vertical is not None):
            if self.off_since is None: self.off_since=now
            if now-self.off_since>=VERT_LOSS_SECONDS:
                if v.get('single_axis')==1 and not self.last_vertical:
                    if gs_armed: warning=('LATERAL ONLY | '+armed_label+' ARMED',1)
                else:
                    label=(self.last_vertical+' LOST') if self.last_vertical else 'NO VERT MODE'
                    warning=(label+(' | '+armed_label+' ARMED' if gs_armed else ' | NO VERT MODE'),3)
        else:
            # Unknown/conflicted telemetry is not evidence of a mode loss.
            self.off_since=None
        if warning!=self.warning:
            if warning:
                self.log.warning('AP VERTICAL ALERT aircraft=%s %s state=%s',aircraft,warning[0],diagnostic_context(v))
            elif self.warning:
                self.log.info('AP VERTICAL ALERT CLEAR aircraft=%s state=%s',aircraft,diagnostic_context(v))
            self.warning=warning
        # Log mode transitions and source changes, never per-frame altitude or needle jitter.
        key=(tuple(slots.items()),tuple(v.get(k) for k in MODE_LOG_FIELDS),m['issues'])
        if key!=self.pending_key:
            self.pending_key=key
            self.pending_since=now
        elif key!=self.logged_key and now-self.pending_since>=MODE_LOG_SECONDS:
            self.log.info('AP MODE aircraft=%s fma=%s state=%s',aircraft,
                          ' '.join(f'{k}={label}' for k,(label,_) in slots.items()),diagnostic_context(v))
            self.logged_key=key
        if not warning: return m
        # Retain native labels (OFF, ARMED, PARTIAL) rather than claiming a capture.
        # A separate red vertical OFF label and message make the loss conspicuous.
        result=dict(m)
        if m['colour']==3:
            result['secondary']=warning[0]
        else:
            result['primary']=warning[0]
            result['secondary']=m['primary']
        result['colour']=max(m['colour'],warning[1])
        result['vertical_alert']=warning[1]
        return result


GEAR_PROFILES={'PA31':(12.0,2/3),'C404':(15.0,0.5)}

def gear_warning(v, profile, test=False):
    if profile is None: return None, ['PROFILE NOT SELECTED']
    if v.get('master') == 0: return False, []
    if v.get('master') != 1: return None, ['POWER UNKNOWN']
    threshold, flap_limit = profile
    gears=[v.get(f'gear{i}') for i in range(3)]
    unsafe=any(x is not None and x<0.99 for x in gears)
    known_safe=all(x is not None and x>=0.99 for x in gears)
    reasons=[]
    if test: reasons.append('TEST')
    if v.get('ground')==1 and 0 <= v.get('agl', float('inf')) < 1.0 and v.get('gear_handle')==0: reasons.append('GROUND / UP')
    if unsafe:
        for key,label in [('mp_left','LEFT MP'),('mp_right','RIGHT MP')]:
            if key in v and v[key]<threshold: reasons.append(label)
        if 'flaps' in v and v['flaps']>flap_limit + 0.01: reasons.append('FLAPS')
    if reasons: return True,reasons
    if any(k not in v for k in ('ground','gear_handle')): return None,['GROUND DATA UNKNOWN']
    if not known_safe and (not unsafe or any(k not in v for k in ('mp_left','mp_right','flaps'))): return None,['GEAR DATA UNKNOWN']
    return False,[]

def subscription(idx, hz):
    return struct.pack('<4sxii400s', b'RREF', hz, idx, REFS[IDS[idx]].encode())

def command_packet(command):
    return b'CMND\0'+(command if command.startswith('sim/') else CMD+command).encode()+b'\0'

# The dark metal instrument face is drawn by Tk rather than platform-native
# buttons, so its raised keys, readouts and layout stay consistent on Aqua,
# Windows and Linux. No extra textures, fonts or dependencies are needed.
FACE_BG = '#323334'
# Northern Lights: a low-luminance green/teal tint for neutral materials and
# instrument illumination. Alert red/green, armed amber, AP state and GPS
# magenta remain semantically unchanged; this is appearance only.
NORTHERN_LIGHTS = {
    '#141516':'#0d1714', '#666869':'#456358', '#777979':'#55796a',
    '#323334':'#1a2a25', '#161718':'#101c18', '#353637':'#1e3029',
    '#303132':'#192923', '#818284':'#597c6a', '#202122':'#12221b',
    '#717374':'#577767', '#171819':'#111e19', '#111212':'#091611',
    '#080d10':'#071510', '#555758':'#355548', '#68696a':'#426955',
    '#252728':'#23372d', '#101112':'#0c1712', '#c8cbcb':'#9dbfa9',
    '#858786':'#688a78', '#313333':'#24392e', '#1b1c1c':'#122019',
    '#505252':'#3e594a', '#646665':'#557464', '#444646':'#304b3d',
    '#484a4a':'#365445', '#0d0e0f':'#0a1610', '#0a0b0c':'#08130f',
    '#747676':'#4c6d5d', '#151617':'#0f1a15', '#494b4c':'#30493d',
    '#7b7e7e':'#577b68', '#242626':'#13251a', '#292b2c':'#1b3125',
    '#434647':'#30483b', '#656768':'#456756', '#232526':'#172b20',
    '#777a7b':'#50745e', '#454849':'#335141', '#757777':'#587763',
    '#bbc0bf':'#a3c7b1', '#aab0ae':'#86ab96', '#a1a8a7':'#82a891',
    '#e2e6e3':'#c0e6cc', '#e0e7e8':'#b8e8ca', '#dfe1e0':'#b2cfbc',
    '#a9b1b0':'#8fae9c', '#a8d6df':'#a1ccbc', '#a9afad':'#91a69b',
    '#dadbd8':'#b4cebd', '#bfc2be':'#95b3a0', '#a8adae':'#90af9d',
    '#a7adad':'#92b19e', '#929d9d':'#839b90', '#858c8d':'#7c9689',
    '#55d8ff':'#78cdd7', '#83d6e7':'#83cdbd', '#ffd166':'#e5c07b',
    '#7ce8b1':'#7bdaa9', '#ffb987':'#dfb48b',
}
TRIBUTE='NORTHERNLITES — TEST PILOT APPROVED'
TRIBUTE_SECONDS=3.5
FACE_MIN_W, FACE_MIN_H = 720, 180
KEY_COLORS = {
    0: ('#4b4d4e', '#e6e8e8', '#292b2c'),
    1: ('#795a2e', '#ffe3a2', '#e7aa43'),
    2: ('#365e44', '#c9ffda', '#5df386'),
    -1: ('#37393a', '#999d9e', '#232526'),
}

def native_mac_window(root):
    # Tk's winfo_id is NOT an NSWindow pointer on Aqua. Identify our own
    # mapped window via AppKit instead; never touch another application's windows.
    import AppKit
    windows=list(AppKit.NSApplication.sharedApplication().windows())
    titled=[window for window in windows if str(window.title())==root.title()]
    if len(titled)==1:
        return titled[0]
    # An override-redirect window may have an empty native title.
    candidates=[window for window in windows if window.isVisible() and window.contentView() is not None]
    if len(candidates)==1:
        return candidates[0]
    raise RuntimeError('Cannot identify the native autopilot window')

def configure_mac_window(root):
    import AppKit
    window=native_mac_window(root)
    behavior=int(window.collectionBehavior())
    behavior &= ~(AppKit.NSWindowCollectionBehaviorMoveToActiveSpace |
                  AppKit.NSWindowCollectionBehaviorFullScreenPrimary |
                  AppKit.NSWindowCollectionBehaviorFullScreenNone)
    required=(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
              AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary)
    window.setCollectionBehavior_(behavior | required)
    window.setHidesOnDeactivate_(False)
    window.setLevel_(AppKit.NSFloatingWindowLevel)
    # Clear panel hide-on-deactivation without activating or refocusing the app.
    if int(window.collectionBehavior()) & required != required or window.hidesOnDeactivate():
        raise RuntimeError('macOS floating-window properties were not applied')
    return window

def configure_mac_accessory():
    # An accessory application has no separate application menu bar.
    # Do not activate the app or switch the active Spaces programmatically.
    import AppKit
    app=AppKit.NSApplication.sharedApplication()
    if app.activationPolicy()==AppKit.NSApplicationActivationPolicyAccessory:
        return True
    return bool(app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory))

def screen_rectangles(root):
    # Rectangles use Tk's top-left coordinate system, including negative
    # positions on secondary monitors. If unavailable, use the Tk virtual root.
    try:
        if IS_MAC:
            import AppKit
            screens=list(AppKit.NSScreen.screens())
            if screens:
                main=screens[0].frame()
                top=main.origin.y+main.size.height
                return [(round(r.origin.x),round(top-r.origin.y-r.size.height),
                         round(r.origin.x+r.size.width),round(top-r.origin.y))
                        for r in (screen.visibleFrame() for screen in screens)]
        elif sys.platform.startswith('win'):
            import ctypes
            from ctypes import wintypes
            rectangles=[]
            callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HMONITOR,wintypes.HDC,
                                              ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
            @callback_type
            def collect(monitor,dc,rect,data):
                r=rect.contents
                rectangles.append((r.left,r.top,r.right,r.bottom))
                return True
            enum=ctypes.windll.user32.EnumDisplayMonitors
            enum.argtypes=[wintypes.HDC,ctypes.POINTER(wintypes.RECT),callback_type,wintypes.LPARAM]
            enum.restype=wintypes.BOOL
            if enum(None,None,collect,0) and rectangles:
                return rectangles
    except Exception:
        logger.debug('Native screen information unavailable',exc_info=True)
    x,y=root.winfo_vrootx(),root.winfo_vrooty()
    return [(x,y,x+root.winfo_vrootwidth(),y+root.winfo_vrootheight())]

def parse_geometry(value):
    # Our geometry uses + followed by a signed absolute position on each axis.
    # A legacy -offset format is intentionally not restored: reset to primary.
    match=re.fullmatch(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)',value) if isinstance(value,str) else None
    if not match or any(len(part)>8 for part in match.groups()):
        return None
    return tuple(map(int,match.groups()))

def visible_geometry(geometry, screens):
    if geometry is None:
        return False
    w,h,x,y=geometry
    if w<FACE_MIN_W or h<FACE_MIN_H or w>max(r-l for l,t,r,b in screens)*2 or h>max(b-t for l,t,r,b in screens)*2:
        return False
    # Ensure the top-right close button is reachable and a usable section
    # of the instrument is visible; deliberately allow partial overlap.
    close_x=x+w-round(w*21/(COMPACT_W if w/h>=2.65 else 720))
    close_y=y+round(h*18/(COMPACT_H if w/h>=2.65 else 478))
    return any(l+5<=close_x<r-5 and t+5<=close_y<b-5
               and min(x+w,r)-max(x,l)>=min(w,300)
               and min(y+h,b)-max(y,t)>=min(h,100)
               for l,t,r,b in screens)

def default_geometry(root,screens):
    sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
    # Primary display in Tk coordinates; macOS uses the usable screen frame.
    l,t,r,b=(screens[0] if IS_MAC and screens else next((rect for rect in screens if rect[0]<=0<rect[2] and rect[1]<=0<rect[3]),(0,0,sw,sh)))
    width=max(FACE_MIN_W,min(1250,r-l-30))
    height=220
    return width,height,l+max(0,(r-l-width)//2),t+max(0,b-t-height-65)

def geometry_string(geometry):
    w,h,x,y=geometry
    return f'{w}x{h}+{x}+{y}'

def shade(hex_color, factor):
    values = [int(hex_color[i:i+2], 16) for i in (1,3,5)]
    return '#' + ''.join(f'{max(0,min(255,round(v*factor))):02x}' for v in values)

class InstrumentFace:
    def __init__(self, panel):
        self.panel = panel
        self.root = panel.root
        self.canvas = tk.Canvas(self.root, bg='#141516', bd=0, highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.ready = False
        self.status = 'Waiting for UDP telemetry…'
        self.nav = ('Navigation source unknown', 'GPS mode unknown')
        self.values = {}
        self.monitor=approach_monitor({})
        self.modes = {label:0 for label,_,_ in BUTTONS}
        self.gear = [None]*3
        self.press = None
        self.right_press = None
        self.right_scrolled = False
        self.right_emulated = False
        self.dial_hint=None
        self.operation = None
        self.redraw_job = None
        self.size = None
        self.hits = []
        self.texts = {}
        self.key_parts = {}
        self.key_cache = {}
        self.knob_parts = {}
        self.gear_parts = {}
        self.fonts = {}
        self.canvas.bind('<Configure>', self.resized)
        self.canvas.bind('<Button-1>', self.left_down)
        self.canvas.bind('<B1-Motion>', self.drag)
        self.canvas.bind('<ButtonRelease-1>', self.left_up)
        self.canvas.bind('<Motion>', self.motion)
        self.canvas.bind('<Leave>', self.leave)
        self.canvas.bind('<FocusOut>', self.cancel_secondary)
        # Tk Aqua numbers the physical right and middle buttons differently.
        aqua=self.root.tk.call('tk','windowingsystem')=='aqua'
        right=2 if aqua else 3
        self.right_mask=0x100 << (right-1)
        self.canvas.bind(f'<Button-{right}>', self.secondary)
        self.canvas.bind(f'<ButtonRelease-{right}>', self.secondary_up)
        self.canvas.bind('<Button-3>' if aqua else '<Button-2>', self.middle)
        if aqua:
            self.canvas.bind('<Control-Button-1>', lambda e:self.secondary(e,emulated=True))
            self.canvas.bind('<Control-ButtonRelease-1>', self.secondary_up)
        self.canvas.bind('<MouseWheel>', self.wheel)
        self.canvas.bind('<Shift-MouseWheel>', self.wheel)
        if IS_LINUX:
            for event in ('<Button-4>','<Button-5>','<Shift-Button-4>','<Shift-Button-5>'):
                self.canvas.bind(event, self.linux_wheel)

    def resized(self, event):
        if self.redraw_job is None:
            self.redraw_job = self.root.after_idle(self.draw)

    def colour(self, value):
        return NORTHERN_LIGHTS.get(value,value) if self.panel.night_mode else value

    def colours(self, options):
        return {key:self.colour(value) if key in ('fill','outline') else value
                for key,value in options.items()}

    def coords(self, x, y, w=0, h=0):
        return (x*self.sx, y*self.sy, (x+w)*self.sx, (y+h)*self.sy)

    def rect(self, x, y, w, h, **kw):
        return self.canvas.create_rectangle(*self.coords(x,y,w,h), **self.colours(kw))

    def line(self, points, **kw):
        return self.canvas.create_line(*[value*([self.sx,self.sy][i%2]) for i,value in enumerate(points)], **self.colours(kw))

    def oval(self,x,y,w,h,**kw):
        return self.canvas.create_oval(*self.coords(x,y,w,h), **self.colours(kw))

    def circle(self,cx,cy,r,**kw):
        cx,cy=cx*self.sx,cy*self.sy
        r*=min(self.sx,self.sy)
        return self.canvas.create_oval(cx-r,cy-r,cx+r,cy+r,**self.colours(kw))

    def rounded(self,x,y,w,h,r,**kw):
        r=min(r,w/2,h/2)
        pts=(x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,
             x+w-r,y+h,x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y)
        return self.canvas.create_polygon(*[v*([self.sx,self.sy][i%2]) for i,v in enumerate(pts)],
                                          smooth=True,splinesteps=12,**self.colours(kw))

    def font(self, size, bold=False, mono=False):
        px=max(8,round(size*min(self.sx,self.sy)))
        key=(px,bold,mono)
        if key not in self.fonts:
            self.fonts[key]=tkfont.Font(root=self.root,
                family=self.panel.numeric_family if mono else self.panel.ui_family,
                size=-px,weight='bold' if bold else 'normal')
        return self.fonts[key]

    def label(self,key,x,y,value,size=12,fg='#e8e9e7',bold=False,mono=False,anchor='center',maxwidth=None):
        f=self.font(size,bold,mono)
        if maxwidth is not None and not key:
            while f.measure(value)>maxwidth*self.sx and size>8:
                size-=1; f=self.font(size,bold,mono)
        item=self.canvas.create_text(x*self.sx,y*self.sy,text=value,fill=self.colour(fg),font=f,anchor=anchor)
        if key:
            self.texts[key]=(item,f,None if maxwidth is None else maxwidth*self.sx)
        return item

    def set_text(self,key,value,fg=None):
        if key not in self.texts: return
        item,font,limit=self.texts[key]
        value=str(value)
        if limit is not None and font.measure(value)>limit:
            # Long aircraft/profile names must not run into the close button.
            while len(value)>1 and font.measure(value+'…')>limit:
                value=value[:-1]
            value+='…'
        options={}
        if self.canvas.itemcget(item,'text')!=value: options['text']=value
        if fg and self.canvas.itemcget(item,'fill')!=self.colour(fg): options['fill']=self.colour(fg)
        if options: self.canvas.itemconfigure(item,**options)

    def hit(self,action,x,y,w,h):
        self.hits.append((action,self.coords(x,y,w,h)))

    def at(self,x,y):
        for action,(x1,y1,x2,y2) in reversed(self.hits):
            if x1<=x<=x2 and y1<=y<=y2: return action
        return None

    def bezel(self):
        w,h=self.base_w,self.base_h
        self.rect(0,0,w,h,fill='#141516',outline='')
        self.rounded(2,2,w-4,h-4,9,fill='#666869',outline='#777979')
        self.rounded(4,4,w-8,h-8,8,fill=FACE_BG,outline='#161718')
        # Subtle horizontal micro-texture, comparable to dark anodised metal.
        for y in range(9,int(h)-8,3):
            self.line((9,y,w-9,y),fill=('#353637' if y%2 else '#303132'))
        self.line((13,6,w-13,6),fill='#818284')
        self.line((10,h-6,w-10,h-6),fill='#202122')
        # Tiny corner grip makes custom resizing discoverable.
        for k in range(3):
            self.line((w-8-5*k,h-7,w-7,h-8-5*k),fill='#717374')

    def screen(self,x,y,w,h):
        self.rounded(x,y,w,h,5,fill='#171819',outline='#111212')
        self.rounded(x+2,y+2,w-4,h-4,4,fill='#080d10',outline='#555758')
        self.line((x+7,y+h-2,x+w-7,y+h-2),fill='#68696a')

    def top_row(self):
        w=self.base_w
        self.label('status',15,11,self.status,11,'#e2b65e',True,anchor='w',maxwidth=170 if self.compact else 140)
        self.label('profile_status',15,24,'AUTO • PROFILE ▾',10,'#83d6e7',True,anchor='w',maxwidth=170 if self.compact else 140)
        self.hit(('profile',None),9,15,170 if self.compact else 140,16)
        # Annunciators share a recessed black strip.
        x=190 if self.compact else 160
        lamp_w=(w-x-66)/len(FMA_FIELDS)
        self.screen(x,7,w-x-66,24)
        for i,(key,caption) in enumerate(FMA_FIELDS):
            cx=x+(i+.5)*lamp_w
            if i: self.line((x+i*lamp_w,9,x+i*lamp_w,29),fill='#555758')
            self.label(None,cx,12,caption,8,'#a8adae',True,maxwidth=lamp_w-4)
            self.label('fma:'+key,cx,23,'?',12 if self.compact else 11,
                       '#a8adae',True,maxwidth=lamp_w-4)
        # Tiny recessed NL engraving. Click to toggle the optional illumination.
        # It is neither an operational annunciator nor a simulator command.
        self.label(None,w-50,19.5,'NL',11,'#101112',True)
        self.label(None,w-50,18,'NL',11,'#8fbca3' if self.panel.night_mode else '#858786',True)
        self.hit(('night',None),w-65,7,30,23)
        # Close is intentionally small, inside the bezel, not a title bar.
        self.rounded(w-32,8,22,21,4,fill='#252728',outline='#101112')
        self.line((w-26,13,w-16,23),fill='#c8cbcb',width=max(1,round(min(self.sx,self.sy)*1.6)))
        self.line((w-16,13,w-26,23),fill='#c8cbcb',width=max(1,round(min(self.sx,self.sy)*1.6)))
        self.hit(('close',None),w-33,7,24,23)

    def dial(self,k,x,y,w,h):
        is_baro=k=='qnh'
        color=COLORS[k]
        self.screen(x,y,w,h)
        self.label(None,x+w/2,y+10,{'IAS':'IAS · KT','HDG':'HDG · °M','CRS':'CRS · °M','ALT':'ALT · FT','VS':'VS · FPM','qnh':'BARO'}[k],
                   11,'#bbc0bf',True)
        if is_baro:
            self.label('actual:qnh',x+w/2,y+29,'---',20,color,True,True,maxwidth=w-10)
            self.label('baro_inches',x+w/2,y+47,'---',11,color,True,True,maxwidth=w-10)
            self.label('area_qnh',x+w/2,y+66,'AREA --- hPa',11,'#83d6e7',True,True,maxwidth=w-10)
            self.label(None,x+w/2,y+h-10,'STD: middle click',9,'#aab0ae',maxwidth=w-10)
        elif k=='CRS':
            self.label('course_source',x+w/2,y+29,'NO SOURCE',12,'#83d6e7',True,maxwidth=w-10)
            self.label('sel:CRS',x+w/2,y+51,'---',23,color,True,True,maxwidth=w-10)
            self.label('gs_deviation',x+w/2,y+72,'GS --- dot',10,'#858c8d',True,True,maxwidth=w-8)
            self.label(None,x+w/2,y+h-10,'PUSH: CDI',9,'#aab0ae',maxwidth=w-10)
        else:
            self.label(None,x+10,y+29,'ACT',9,'#a1a8a7',True,anchor='w')
            self.label('actual:'+{'IAS':'actual_ias','HDG':'actual_hdg','ALT':'actual_alt','VS':'actual_vs'}[k],
                       x+w-9,y+29,'---',17,'#e2e6e3',True,True,anchor='e',maxwidth=w-34)
            self.label('ias_sel_label' if k=='IAS' else None,x+10,y+51,'SEL',9,'#a1a8a7',True,anchor='w')
            self.label('sel:'+k,x+w-9,y+51,'---',23,color,True,True,anchor='e',maxwidth=w-34)
        if k=='IAS': self.label('speed_hint',x+w/2,y+h-10,'1 / 5 KT',9,'#aab0ae',maxwidth=w-10)
        if k in ('HDG','ALT','VS'):
            self.label('step:'+k,x+w/2,y+h-10,{'HDG':'1° / 5°','ALT':'100 / 1000 FT','VS':'100 / 500 FPM'}[k],
                       9,'#aab0ae',maxwidth=w-10)
        # Concentric encoder. Knurled outer ring = coarse; inner cap = fine.
        cx=x+w/2; cy=y+h-44; r=min(23,(h-72)/2)
        if is_baro: cy-=3
        self.circle(cx,cy+2,r+3,fill='#020303',outline='#191b1c')
        self.circle(cx,cy,r,fill='#737776',outline='#101112')
        self.circle(cx,cy,r-2,fill='#414445',outline='#777b7b')
        for i in range(24):
            a=i*math.tau/24
            scale=min(self.sx,self.sy)
            self.canvas.create_line(cx*self.sx+(r-6)*scale*math.sin(a),cy*self.sy-(r-6)*scale*math.cos(a),
                                    cx*self.sx+(r-2)*scale*math.sin(a),cy*self.sy-(r-2)*scale*math.cos(a),
                                    fill=self.colour('#202324'))
        inner=r*.56
        self.circle(cx,cy+1,inner+2,fill='#151718',outline='#101112')
        self.circle(cx,cy,inner,fill='#575a5b',outline='#858989')
        self.circle(cx,cy-1,inner-3,fill='#444748',outline='#4e5152')
        pointer=self.line((cx,cy-inner+3,cx,cy-3),fill=color,width=max(2,round(min(self.sx,self.sy)*2)))
        self.knob_parts[k]=(pointer,cx,cy,r)
        self.hit(('dial',k),x,y,w,h)
        if is_baro: self.hit(('readout','area_qnh'),x+4,y+57,w-8,18)
        if k=='CRS': self.hit(('readout','gs_deviation'),x+4,y+64,w-8,17)
        self.hit(('knob',k),cx-r-8,cy-r-4,2*r+16,2*r+8)

    def key(self,label,x,y,w,h):
        self.rounded(x,y+3,w,h,7,fill='#0d0e0f',outline='#0a0b0c')
        rim=self.rounded(x+1,y,w-2,h-1,7,fill='#747676',outline='#151617')
        face=self.rounded(x+3,y+2,w-6,h-6,5,fill='#494b4c',outline='')
        bands=[]
        inner_h=h-7
        for i in range(12):
            rel=(i+.5)/12
            d=min(rel,1-rel)*inner_h
            inset=5-math.sqrt(max(0,25-(5-d)**2)) if d<5 else 0
            bands.append(self.rect(x+4+inset,y+2.5+i*inner_h/12,w-8-2*inset,inner_h/12+.4,fill='#494b4c',outline=''))
        top=self.line((x+9,y+2.5,x+w-9,y+2.5),fill='#7b7e7e')
        bottom=self.line((x+8,y+h-4,x+w-8,y+h-4),fill='#242626')
        led=self.rounded(x+10,y+h-8,w-20,2,1,fill='#292b2c',outline='')
        txt=self.label(None,x+w/2,y+(h-4)/2,display_label(self.panel.active_profile,label),12,'#dfe1e0',True,maxwidth=w-14)
        self.key_parts[label]=(rim,face,bands,top,bottom,led,txt)
        self.hit(('key',label),x,y,w,h)

    def distances(self,x,y,w):
        self.screen(x,y,w,32)
        pitch=w/3
        for i,(caption,key,_) in enumerate(DISTANCE_READOUTS):
            cx=x+(i+.5)*pitch
            if i:
                self.line((x+i*pitch,y+5,x+i*pitch,y+27),fill='#454849')
            self.label(None,cx,y+8,caption+' · NM',9,'#a9b1b0',True,maxwidth=pitch-8)
            self.label('dist:'+key,cx,y+22,'---',15,'#83d6e7',True,True,maxwidth=pitch-8)

    def footer(self,y):
        w=self.base_w
        gear_width=190
        # CDI is a distinct physical-style button; source is shown on its face.
        self.rounded(13,y-9,91,31,5,fill='#141516',outline='#656768')
        self.rounded(15,y-7,87,27,4,fill='#434647',outline='#232526')
        self.line((19,y-5,98,y-5),fill='#777a7b')
        self.line((19,y+18,98,y+18),fill='#101112')
        self.label(None,58.5,y-1,'CDI',9,'#c7cccd',True)
        self.label('cdi_source',58.5,y+11,'---',12,'#83d6e7',True,True,maxwidth=81)
        self.hit(('cdi',None),13,y-9,91,31)
        nav_x=113
        nav_width=425 if self.compact else w-gear_width-nav_x-12
        self.label('nav0',nav_x,y,self.nav[0],11,'#a8d6df',anchor='w',maxwidth=nav_width)
        self.label('nav1',nav_x,y+15,self.nav[1],10,'#a9afad',anchor='w',maxwidth=nav_width)
        if self.compact:
            self.distances(555,y-9,w-gear_width-565)
        gx=w-gear_width+3
        self.label(None,gx,y,'GEAR WARNING',11,'#dadbd8',True,anchor='w')
        self.hit(('horn',None),gx-3,y-9,111,22)
        for i in range(3):
            x=w-69+i*21
            self.circle(x,y,9,fill='#171819',outline='#757777')
            self.gear_parts[i]=self.circle(x,y,6,fill='#555555',outline='#242525')
        self.label(None,w-15,y+15,'Outer / right hold: coarse',10,'#bfc2be',anchor='e')

    def draw(self):
        self.redraw_job=None
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if w<10 or h<10 or self.size==(w,h): return
        self.size=None
        self.compact=w/h>=2.65
        self.base_w,self.base_h=(COMPACT_W,COMPACT_H) if self.compact else (720,478)
        self.sx,self.sy=w/self.base_w,h/self.base_h
        self.canvas.configure(bg=self.colour('#141516'))
        self.canvas.delete('all')
        self.hits.clear(); self.texts.clear(); self.key_parts.clear(); self.key_cache.clear()
        self.knob_parts.clear(); self.gear_parts.clear(); self.fonts.clear()
        self.bezel(); self.top_row()
        self.drawn_layout=(key_layout(self.panel.active_profile),self.panel.active_profile['active'],self.panel.active_profile['native'])
        keys=list(STEPS)+['qnh']
        if self.compact:
            dial_x=13; dial_y=39; dial_w=113; dial_h=148
            for i,k in enumerate(keys): self.dial(k,dial_x+i*117,dial_y,dial_w,dial_h)
            # 5 x 4 mode keys, with adequate pitch for touch/mouse operation.
            start=723; cell_w=(self.base_w-start-12)/5; cell_h=37
            for i,label in enumerate(key_layout(self.panel.active_profile)):
                if label is not None: self.key(label,start+(i%5)*cell_w,39+(i//5)*cell_h,cell_w-5,cell_h-5)
            self.footer(204)
        else:
            dial_x=13; dial_y=39; pitch=(self.base_w-26)/len(keys)
            for i,k in enumerate(keys): self.dial(k,dial_x+i*pitch,dial_y,pitch-5,159)
            pitch=(self.base_w-26)/5
            for i,label in enumerate(key_layout(self.panel.active_profile)):
                if label is not None: self.key(label,13+(i%5)*pitch,211+(i//5)*45,pitch-6,39)
            self.distances(13,396,self.base_w-26)
            self.footer(449)
        self.update_face()
        self.size=(w,h)

    def update_face(self):
        p=self.panel.active_profile
        layout=(key_layout(p),p['active'],p['native'])
        if self.size is not None and getattr(self,'drawn_layout',None)!=layout:
            self.size=None; self.draw(); return
        self.set_text('status',self.status,'#95e4ad' if self.ready else '#e5bf77')
        p=self.panel.active_profile
        token=('AUTO' if p['choice']=='AUTO' else 'MAN')+' • '+p['active']+' ▾'
        self.set_text('profile_status',token if self.ready else 'PROFILE / UDP ▾',
                      '#83d6e7' if p['choice']=='AUTO' else '#ffc66d')
        self.set_text('nav0',self.nav[0],FMA_COLORS.get(self.monitor['colour'],'#a8d6df') if self.monitor['colour'] else '#a8d6df')
        # Brief decorative credit only in the secondary navigation text row.
        # Connection, GS/GP, AP modes, source, course and all warnings stay visible.
        tribute=time.monotonic()<self.panel.tribute_until and not self.monitor.get('vertical_alert')
        at=thrust_feedback(self.values)[0]
        secondary=self.nav[1]
        if p['active']=='AIRLINER':
            if p['native']!=1 or p['addon']: at='UNVERIFIED'
            secondary='A/T '+at+' | '+secondary
        self.set_text('nav1',TRIBUTE if tribute else secondary,
                      '#a4d8bc' if tribute else '#a9afad')
        v=self.values
        source,course,course_label,course_writable=course_state(v if self.ready else {})
        switching=self.panel.source_pending is not None or self.panel.source_failed is not None
        self.set_text('course_source',course_label,'#83d6e7' if course is not None else '#858c8d')
        self.set_text('cdi_source',SOURCE_NAMES.get(source,'---'),'#ffcc78' if switching else '#b693f2' if source==2 else '#83d6e7' if source is not None else '#858c8d')
        self.set_text('sel:CRS',f'{round(course)%360:03d}' if course is not None else '---',
                      COLORS['CRS'] if course_writable and not switching else '#a9afad')
        for k in STEPS:
            if k=='CRS': continue
            if self.ready and k in v:
                value=f'{round(v[k]):+d}' if k=='VS' else f'{round(v[k])%360:03d}' if k=='HDG' else str(round(v[k]))
            else: value='---'
            if k=='IAS' and v.get('mach_mode')==1:
                target=v.get('speed_target')
                value=f'M{target:.2f}' if isinstance(target,(int,float)) and 0<target<2 else '---'
            writable=k in self.panel.active_profile['dials'] and not (k=='IAS' and self.panel.speed_pending)
            self.set_text('sel:'+k,value,COLORS[k] if writable else '#858c8d')
        self.set_text('speed_hint','KT/M: middle click' if p['mach'] else '1 / 5 KT', '#aab0ae')
        for k,normal,fine,coarse in (('HDG','1° / 5°','1° FINE','5° COARSE'),
                                     ('ALT','100 / 1000 FT','100 FT FINE','1000 FT COARSE'),
                                     ('VS','100 / 500 FPM','100 FPM','500 FPM')):
            hint=self.dial_hint
            if k in self.panel.dial_failed:
                self.set_text('step:'+k,'NOT CONFIRMED','#ffc66d')
            elif hint and hint[0]==k:
                self.set_text('step:'+k,coarse if hint[1] else fine,'#ffc66d' if hint[1] else '#83d6e7')
            else: self.set_text('step:'+k,normal,'#aab0ae')
        for k in ACTUAL:
            if not self.ready or k not in v: value='---'
            elif k=='qnh': value=f'{v[k]*33.8638866667:.0f}'
            elif k=='actual_hdg': value=f'{round(v[k])%360:03d}'
            else: value=str(round(v[k]))
            self.set_text('actual:'+k,value)
        self.set_text('baro_inches',f'{v["qnh"]:.2f} inHg' if self.ready and 'qnh' in v else '---')
        readouts=v if self.ready else {}
        actual_vs=readouts.get('actual_vs')
        self.set_text('actual:actual_vs',f'{round(actual_vs):+d}' if actual_vs is not None else '---')
        gs_text,gs_color=format_gs(readouts)
        self.set_text('gs_deviation',gs_text,gs_color)
        area_text,area_color=format_area_qnh(readouts)
        self.set_text('area_qnh',area_text,area_color)
        for _,key,valid in DISTANCE_READOUTS:
            distance_text,distance_color=format_distance(readouts,key,valid)
            self.set_text('dist:'+key,distance_text,distance_color)
        for k,(pointer,x,y,r) in self.knob_parts.items():
            angle=math.radians(course or 0) if k=='CRS' else math.radians((v.get(k,0)*33.8638866667 if k=='qnh' else v.get(k,0)/STEPS[k][0])*15) if self.ready else 0
            scale=min(self.sx,self.sy)
            cx,cy=x*self.sx,y*self.sy
            self.canvas.coords(pointer,cx+(r*.56-3)*scale*math.sin(angle),cy-(r*.56-3)*scale*math.cos(angle),
                               cx+3*scale*math.sin(angle),cy-3*scale*math.cos(angle))
        for name,(label,mode) in self.monitor['slots'].items():
            color=self.monitor.get('vertical_alert',mode) if name=='vert' else mode
            if name=='vert' and label=='IAS': label=display_label(p,'IAS')
            if name=='lat' and label=='GPSS' and p['native']==1: label='LNAV'
            self.set_text('fma:'+name,label,FMA_COLORS[color])
        for label in self.key_parts: self.paint_key(label)
        for i,dot in self.gear_parts.items():
            ratio=self.gear[i]
            self.canvas.itemconfigure(dot,fill='#555555' if ratio is None else '#24d65a' if ratio>=0.99 else '#ed2929')

    def paint_key(self,label):
        if label not in self.key_parts: return
        mode=self.modes.get(label,0) if self.ready else -1
        # Keep native active/armed lamps visible even if the selected policy
        # disables their command. The key label is muted and click is blocked.
        enabled=label in self.panel.active_profile['keys']
        if not enabled and mode not in (1,2): mode=-1
        if label in ('NAV','APPR','B/C') and (self.panel.source_pending is not None or self.panel.source_failed is not None
            or self.values.get('source') not in SOURCE_NAMES):
            # Inhibit new mode requests while retaining the actual FMA modes.
            mode=-1
        face_color,fg,light=KEY_COLORS.get(mode,KEY_COLORS[0])
        if self.panel.night_mode and mode in (0,-1):
            # Only inactive/disabled keys are tinted; armed/active modes unchanged.
            face_color,fg,light=('#30483b','#b5d6c1','#1b3125') if mode==0 else ('#24382e','#849e8e','#14271d')
        pressed=self.press==('key',label) and self.ready and enabled
        if self.key_cache.get(label)==(mode,pressed,enabled): return
        self.key_cache[label]=(mode,pressed,enabled)
        rim,face,bands,top,bottom,led,txt=self.key_parts[label]
        self.canvas.itemconfigure(rim,fill=shade(face_color,1.30 if not pressed else .65))
        self.canvas.itemconfigure(face,fill=shade(face_color,.78 if pressed else 1))
        for i,band in enumerate(bands):
            factor=(.82 if pressed else 1)*(1.22-.33*i/(len(bands)-1))
            self.canvas.itemconfigure(band,fill=shade(face_color,factor))
        self.canvas.itemconfigure(top,fill=shade(face_color,.7 if pressed else 1.55))
        self.canvas.itemconfigure(bottom,fill=shade(face_color,1.25 if pressed else .55))
        self.canvas.itemconfigure(led,fill=light)
        self.canvas.itemconfigure(txt,fill=fg if enabled else '#777c7c')

    def edge(self,x,y):
        margin=7
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        return ('w' if x<margin else 'e' if x>=w-margin else '')+('n' if y<margin else 's' if y>=h-margin else '')

    def motion(self,e):
        if self.operation: return
        edge=self.edge(e.x,e.y)
        cursors={'w':'sb_h_double_arrow','e':'sb_h_double_arrow','n':'sb_v_double_arrow','s':'sb_v_double_arrow',
                 'wn':'top_left_corner','en':'top_right_corner','ws':'bottom_left_corner','es':'bottom_right_corner'}
        action=self.at(e.x,e.y)
        if action and action[0] in ('dial','knob') and action[1] in ('HDG','ALT','VS'):
            self.show_dial_hint(action[1],bool(e.state&(1|self.right_mask)) or bool(self.right_press) or self.outer_ring(action[1],e.x,e.y))
        elif self.dial_hint is not None: self.show_dial_hint(None)
        cursor=cursors.get(edge, '' if action and action[0]=='readout' else 'hand2' if action else 'fleur')
        try: self.canvas.configure(cursor=cursor)
        except tk.TclError: self.canvas.configure(cursor='')

    def outer_ring(self,k,x,y):
        part=self.knob_parts.get(k)
        if not part: return False
        _,cx,cy,r=part
        distance=math.hypot(x-cx*self.sx,y-cy*self.sy)
        scale=min(self.sx,self.sy)
        # Include the full visible rim/shadow and a small hit tolerance.
        return r*.56*scale < distance <= (r+4)*scale

    def show_dial_hint(self,k,coarse=False):
        hint=(k,coarse) if k else None
        if hint!=self.dial_hint:
            self.dial_hint=hint
            if self.size is not None: self.update_face()

    def cancel_secondary(self,e=None):
        self.right_press=None
        self.right_scrolled=False
        self.right_emulated=False

    def leave(self,e):
        self.canvas.configure(cursor='')
        self.cancel_secondary()
        self.show_dial_hint(None)

    def left_down(self,e):
        edge=self.edge(e.x,e.y)
        action=None if edge else self.at(e.x,e.y)
        if action:
            kind,k=action
            if kind=='key' and (not self.ready or k not in self.panel.active_profile['keys']): return 'break'
            self.press=action
            if kind=='key': self.paint_key(k)
        else:
            self.operation=(edge,e.x_root,e.y_root,self.root.winfo_x(),self.root.winfo_y(),
                            self.canvas.winfo_width(),self.canvas.winfo_height())
        return 'break'

    def drag(self,e):
        if not self.operation: return 'break'
        edge,sx,sy,x,y,w,h=self.operation
        dx,dy=e.x_root-sx,e.y_root-sy
        if not edge:
            x+=dx; y+=dy
        else:
            if 'e' in edge: w=max(FACE_MIN_W,w+dx)
            if 's' in edge: h=max(FACE_MIN_H,h+dy)
            if 'w' in edge:
                new=max(FACE_MIN_W,w-dx); x+=w-new; w=new
            if 'n' in edge:
                new=max(FACE_MIN_H,h-dy); y+=h-new; h=new
        # Tk's +x+y form supports negative absolute coordinates on multiple monitors.
        self.root.geometry(f'{w}x{h}+{x}+{y}')
        return 'break'

    def left_up(self,e):
        if self.right_emulated: return self.secondary_up(e)
        if self.operation:
            self.operation=None
            return 'break'
        action=self.press
        self.press=None
        if action and action[0]=='key': self.paint_key(action[1])
        if not action or action!=self.at(e.x,e.y): return 'break'
        kind,k=action
        if kind=='close': self.panel.close()
        elif kind=='horn': self.panel.test_horn()
        elif kind=='cdi': self.panel.cycle_source()
        elif kind=='night': self.panel.toggle_night()
        elif kind=='profile': self.panel.show_settings()
        elif kind=='key':
            command=next(c for label,c,_ in BUTTONS if label==k)
            self.panel.enqueue(('cmd',command))
        elif kind=='knob' or (kind=='dial' and k in ('qnh','CRS')):
            self.panel.nudge(k,1,bool(e.state&1) or self.outer_ring(k,e.x,e.y))
        return 'break'

    def secondary(self,e,emulated=False):
        self.press=None
        self.cancel_secondary()
        action=self.at(e.x,e.y)
        if action and action[0] in ('dial','knob'):
            # Defer the old right-click decrement until release. A wheel
            # gesture consumes the click, preventing an unwanted extra step.
            self.right_press=(action,bool(e.state&1))
            self.right_emulated=emulated
        return 'break'

    def secondary_up(self,e):
        pending=self.right_press
        scrolled=self.right_scrolled
        self.cancel_secondary()
        if not pending or scrolled or pending[0]!=self.at(e.x,e.y): return 'break'
        (kind,k),shift=pending
        if IS_MAC and k=='qnh' and shift: self.panel.set_baro(29.92*33.8638866667)
        elif IS_MAC and k=='CRS' and shift: self.panel.cycle_source()
        elif IS_MAC and k=='IAS' and shift: self.panel.toggle_speed_units()
        else: self.panel.nudge(k,-1,shift or self.outer_ring(k,e.x,e.y))
        return 'break'

    def middle(self,e):
        self.press=None
        self.cancel_secondary()
        action=self.at(e.x,e.y)
        if action and action[0] in ('dial','knob'):
            if action[1]=='qnh': self.panel.set_baro(29.92*33.8638866667)
            elif action[1]=='CRS': self.panel.cycle_source()
            elif action[1]=='IAS': self.panel.toggle_speed_units()
        elif action and action[0]=='cdi': self.panel.cycle_source()
        return 'break'

    def linux_wheel(self,e):
        e.delta=120 if e.num==4 else -120
        return self.wheel(e)

    def wheel(self,e):
        if self.right_press: self.right_scrolled=True
        if not self.ready: return 'break'
        # Canvas-local event coordinates avoid screen-origin/DPI mismatch
        # for Windows and mixed-DPI multi-monitor setups.
        x,y=e.x,e.y
        action=self.at(x,y)
        if not action or action[0] not in ('dial','knob'): return 'break'
        k=action[1]
        coarse=bool(e.state&(1|self.right_mask)) or bool(self.right_press) or self.outer_ring(k,x,y)
        if k in ('HDG','ALT','VS'): self.show_dial_hint(k,coarse)
        key=(k,coarse)
        delta=(120 if e.delta>0 else -120) if IS_MAC and 0<abs(e.delta)<120 else e.delta
        total=self.panel.wheel_remainder.get(key,0)+delta
        steps=int(total/120)
        self.panel.wheel_remainder[key]=total-steps*120
        if steps: self.panel.nudge(k,steps,coarse)
        return 'break'

class Panel:
    def __init__(self):
        self.root=tk.Tk()
        self.root.withdraw()
        self.root.title('Universal GA Autopilot • V3.1.6 UDP')
        self.root.configure(bg='#141516')
        self.closing=False
        self.last_error_log=-10.
        self.last_screen_check=0.
        self.mac_native=False
        self.mac_accessory=False
        self.safe_window=IS_MAC and '--safe-window' in sys.argv
        self.root.overrideredirect(not self.safe_window)
        try: self.root.attributes('-topmost',True)
        except tk.TclError: logger.warning('Tk topmost flag unsupported')
        self.ui_family='Segoe UI' if sys.platform.startswith('win') else tkfont.nametofont('TkDefaultFont',root=self.root).actual('family')
        self.numeric_family='Consolas' if sys.platform.startswith('win') else tkfont.nametofont('TkFixedFont',root=self.root).actual('family')
        self.screens=screen_rectangles(self.root)
        settings=read_json_object(CONFIG)
        self.night_mode=settings.get('night_mode') is True
        self.preferences=clean_preferences(settings.get('adaptive_profiles'))
        self.temporary_profile=None
        stored=settings.get('udp_target')
        self.target=valid_target(stored.get('host'),stored.get('port')) if isinstance(stored,dict) else None
        self.target=self.target or TARGET
        self.active_profile=resolve_profile({},self.preferences)
        self.settings_window=None
        self.tribute_until=time.monotonic()+TRIBUTE_SECONDS
        geometry=parse_geometry(settings.get('geometry')) if settings.get('face_version')==1 else None
        if not visible_geometry(geometry,self.screens):
            if geometry is not None: logger.info('Recovering off-screen window')
            geometry=default_geometry(self.root,self.screens)
        self.root.geometry(geometry_string(geometry))
        self.root.minsize(FACE_MIN_W,FACE_MIN_H)
        self.ready=False; self.allowed=False
        self.baro_pending=None
        self.speed_pending=None
        self.source_pending=None
        self.source_failed=None
        self.sock=self.new_socket(self.target)
        self.received={}; self.last_sub=-10.; self.last_render=0.; self.poll_job=None
        self.values={}; self.wheel_remainder={}
        self.dial_pending={}; self.dial_failed=set()
        self._horn_process=None; self._horn_wav=gear_sound_path(); self.horn_on=False
        self.test_until=0; self.sound_enabled=tk.BooleanVar(value=True)
        self.diagnostics=ApproachDiagnostics()
        self.face=InstrumentFace(self)
        self.root.report_callback_exception=self.callback_exception
        self.root.protocol('WM_DELETE_WINDOW',self.close)
        self.root.bind('<Alt-F4>',lambda e:self.close())
        if IS_MAC: self.root.bind('<Command-w>',lambda e:self.close())
        self.root.deiconify()
        if IS_MAC and not self.safe_window:
            self.root.update_idletasks()
            self.apply_mac_window()
            # Reapply when Aqua remaps the window, without grabbing focus.
            self.root.bind('<Map>',self.mac_mapped,add='+')
        logger.info('v3.1.6 started: platform=%s, Tk=%s, native_mac=%s',
                    sys.platform,self.root.tk.call('info','patchlevel'),self.mac_native)
        self.poll()
    def new_socket(self,target):
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            sock.bind(('127.0.0.1' if target[0].startswith('127.') else '0.0.0.0',0))
            sock.setblocking(False)
            return sock
        except OSError:
            sock.close()
            raise
    def persist(self):
        save_geometry(CONFIG,geometry_string((self.root.winfo_width(),self.root.winfo_height(),
                      self.root.winfo_x(),self.root.winfo_y())),self.night_mode,self.preferences,self.target)
    def change_target(self,target):
        if target==self.target: return
        new=self.new_socket(target) # don't tear down an existing connection on bind failure
        for idx in IDS:
            try: self.sock.sendto(subscription(idx,0),self.target)
            except OSError: pass
        self.sock.close()
        self.sock=new
        self.target=target
        self.wheel_remainder.clear()
        self.active_profile=resolve_profile({},self.preferences)
        self.invalidate('Waiting for UDP telemetry…')
        logger.info('UDP target changed to %s:%s',*target)
    def fresh_values(self,now=None):
        if now is None: now=time.monotonic()
        return {k:v for k,v in self.values.items() if now-self.received.get(k,float('-inf'))<FRESH_SECONDS}
    def current_policy(self,v):
        identity=profile_identity(v)
        if identity or (self.temporary_profile and self.temporary_profile[0]!=anonymous_signature(v)):
            self.temporary_profile=None
        temporary=self.temporary_profile[1] if self.temporary_profile else None
        return resolve_profile(v,self.preferences,connected=True,temporary=temporary)
    def set_profile_choice(self,identity,choice,keys=()):
        if not self.commands_allowed() or choice not in PROFILE_NAMES:
            return False
        v=self.fresh_values()
        if identity!=profile_identity(v): return False
        entry={'choice':choice,'keys':sorted(set(keys)&ALL_KEYS)}
        if identity:
            if choice=='AUTO': self.preferences.pop(identity,None)
            else: self.preferences[identity]=entry
        else:
            self.temporary_profile=None if choice=='AUTO' else (anonymous_signature(v),entry)
        self.active_profile=self.current_policy(v)
        self.face.press=None
        self.last_render=0.
        self.face.update_face()
        self.persist()
        logger.info('PROFILE selection=%s native=%s effective=%s',choice,self.active_profile['model'],self.active_profile['active'])
        return True
    def show_settings(self):
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.lift();return
        p=self.active_profile
        connected=self.ready and self.telemetry_fresh()
        identity=p['identity'] if connected else None
        signature=anonymous_signature(self.fresh_values()) if connected else None
        win=tk.Toplevel(self.root)
        self.settings_window=win
        win.title('Universal GA • Profile & UDP')
        win.configure(bg='#202528')
        win.resizable(False,False)
        try: win.attributes('-topmost',True)
        except tk.TclError: pass
        win.transient(self.root)
        win.geometry(f'+{max(0,self.root.winfo_x()+12)}+{max(0,self.root.winfo_y()+34)}')
        bg='#202528'; fg='#e2e6e5'; muted='#aab7b9'
        body=tk.Frame(win,bg=bg,padx=16,pady=13);body.pack(fill='both',expand=True)
        def label(text,colour=fg,**kw):
            return tk.Label(body,text=text,bg=bg,fg=colour,anchor='w',justify='left',**kw)
        label('AUTOPILOT PROFILE',font=(self.ui_family,13,'bold')).pack(fill='x')
        aircraft=aircraft_label(self.face.values) if connected else 'Not connected'
        label(f"{aircraft}  |  Native: {p['model']}",'#85d4a9').pack(fill='x',pady=(4,0))
        if p['name'] and p['name']!=aircraft: label(p['name'],muted,wraplength=385).pack(fill='x')
        if p['single']: label('Single-axis AP: vertical commands are blocked.','#ffc66d').pack(fill='x')
        if p['addon']: label('Custom AP override: native capability may differ.','#ffc66d').pack(fill='x')
        if p['active']=='AIRLINER': label('Native equivalents only. Custom FMGS/FMS requires an aircraft adapter.',muted,wraplength=385).pack(fill='x')
        if not connected: label('Connect to the simulator to select a profile.',muted).pack(fill='x')
        elif not identity: label('Unidentified aircraft: session-only profile, basic native modes.',muted,wraplength=385).pack(fill='x')
        choice=tk.StringVar(win,value=p['choice'])
        options=tk.Frame(body,bg=bg);options.pack(fill='x',pady=(6,0))
        custom=tk.Frame(body,bg='#171b1d',padx=7,pady=6)
        variables={k:tk.BooleanVar(win,value=k in (p['keys']|CORE_KEYS)) for k in ALL_KEYS}
        error=tk.StringVar(win,value='')
        def refresh():
            if choice.get()=='CUSTOM' and connected:
                if not custom.winfo_ismapped(): custom.pack(fill='x',before=network,pady=(5,0))
            else: custom.pack_forget()
        for name in PROFILE_NAMES:
            title='AUTO — native recognition' if name=='AUTO' else name
            tk.Radiobutton(options,text=title,variable=choice,value=name,command=refresh,
                           bg=bg,fg=fg,activebackground=bg,activeforeground=fg,selectcolor='#131719',
                           state='normal' if connected else 'disabled',anchor='w').pack(fill='x')
        for i,key in enumerate(key_layout(p)):
            state='disabled' if key in CORE_KEYS or (p['single'] and key in VERT_KEYS) else 'normal'
            tk.Checkbutton(custom,text=display_label(p,key),variable=variables[key],bg='#171b1d',fg=fg,
                           activebackground='#171b1d',activeforeground=fg,selectcolor='#111415',
                           state=state,anchor='w').grid(row=i//4,column=i%4,sticky='w',padx=2)
        network=tk.Frame(body,bg=bg);network.pack(fill='x',pady=(12,0))
        tk.Label(network,text='SIMULATOR UDP',bg=bg,fg=fg,font=(self.ui_family,12,'bold')).grid(row=0,column=0,columnspan=2,sticky='w')
        host=tk.StringVar(win,value=self.target[0]); port=tk.StringVar(win,value=str(self.target[1]))
        for row,caption,var,width in ((1,'IPv4 address',host,23),(2,'Port',port,9)):
            tk.Label(network,text=caption,bg=bg,fg=muted).grid(row=row,column=0,sticky='w',pady=3)
            tk.Entry(network,textvariable=var,width=width,bg='#101619',fg=fg,insertbackground=fg).grid(row=row,column=1,sticky='w',padx=9)
        label('Local / trusted LAN only. Default: 127.0.0.1 : 49000.',muted,wraplength=380).pack(fill='x',pady=(4,0))
        tk.Label(body,textvariable=error,bg=bg,fg='#ff746e',wraplength=390,justify='left').pack(fill='x')
        bar=tk.Frame(body,bg=bg);bar.pack(fill='x',pady=(7,0))
        def dismiss():
            self.settings_window=None
            win.destroy()
        def apply():
            dest=valid_target(host.get(),port.get())
            if dest is None:
                error.set('Enter a trusted local IPv4 address and valid port.');return
            current=self.fresh_values()
            if connected and (not self.telemetry_fresh() or identity!=profile_identity(current) or signature!=anonymous_signature(current)):
                error.set('Aircraft changed or telemetry expired. Reopen settings.');return
            try:
                if connected and not self.set_profile_choice(identity,choice.get(),[k for k,x in variables.items() if x.get()]):
                    error.set('Profile not saved: aircraft unavailable.');return
                self.change_target(dest)
                self.persist()
            except OSError:
                error.set('Could not open UDP connection. Check the address.');return
            dismiss()
        tk.Button(bar,text='Cancel',command=dismiss).pack(side='right',padx=(5,0))
        tk.Button(bar,text='Apply',command=apply,bg='#365e44',fg='white').pack(side='right')
        win.protocol('WM_DELETE_WINDOW',dismiss)
        win.bind('<Escape>',lambda e:dismiss())
        refresh()
    def toggle_night(self):
        # UI only. No UDP commands, subscription changes, or AP state changes.
        self.night_mode=not self.night_mode
        if self.night_mode:
            self.tribute_until=time.monotonic()+TRIBUTE_SECONDS
        else:
            self.tribute_until=0.
        self.face.size=None
        if self.face.redraw_job is None:
            self.face.redraw_job=self.root.after_idle(self.face.draw)
    def apply_mac_window(self):
        try:
            configure_mac_window(self.root)
            self.mac_native=True
            try:
                self.mac_accessory=configure_mac_accessory()
                logger.info('macOS menu-bar-free accessory mode: %s',self.mac_accessory)
            except Exception:
                logger.warning('Could not apply accessory mode; keeping floating window',exc_info=True)
        except Exception:
            logger.exception('Native macOS window setup failed; using managed floating window')
            self.mac_native=False
            self.safe_window=True
            if self.mac_accessory:
                try:
                    import AppKit
                    AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
                except Exception: logger.warning('Failed to restore regular application mode',exc_info=True)
                self.mac_accessory=False
            # A visible normal window is better than an invisible borderless one.
            self.root.withdraw()
            self.root.overrideredirect(False)
            self.root.deiconify()
            try: self.root.attributes('-topmost',True)
            except tk.TclError: pass
    def mac_mapped(self,event):
        if event.widget is self.root and not self.closing and not self.safe_window:
            self.root.after_idle(self.reapply_mac_window)
    def reapply_mac_window(self):
        if not self.closing and not self.safe_window:
            self.apply_mac_window()
    def check_screen_change(self,now):
        if now-self.last_screen_check<2: return
        self.last_screen_check=now
        screens=screen_rectangles(self.root)
        if screens != self.screens and not self.face.operation:
            self.screens=screens
            current=(self.root.winfo_width(),self.root.winfo_height(),
                     self.root.winfo_x(),self.root.winfo_y())
            if not visible_geometry(current,screens):
                self.root.geometry(geometry_string(default_geometry(self.root,screens)))
                logger.info('Recovered window after display configuration changed')
    def telemetry_fresh(self,now=None):
        if now is None: now=time.monotonic()
        return all(now-self.received.get(k,float('-inf'))<FRESH_SECONDS for k in REQUIRED)
    def commands_allowed(self):
        if self.closing or not self.ready or not self.allowed:
            return False
        if not self.telemetry_fresh():
            self.allowed=self.ready=False
            self.dial_pending.clear(); self.dial_failed.clear()
            self.temporary_profile=None
            self.baro_pending=None
            self.source_pending=None
            self.source_failed=None
            self.speed_pending=None
            return False
        return True
    def log_error(self,context,exc_info):
        now=time.monotonic()
        if now-self.last_error_log>=5:
            logger.error(context,exc_info=exc_info)
            self.last_error_log=now
    def invalidate(self,message):
        self.ready=self.allowed=False
        self.dial_pending.clear(); self.dial_failed.clear()
        self.temporary_profile=None
        self.received.clear()
        self.values.clear()
        self.baro_pending=None
        self.source_pending=None
        self.source_failed=None
        self.speed_pending=None
        self.last_sub=-10.
        self.last_render=0.
        self.active_profile=resolve_profile({},self.preferences)
        self.face.ready=False
        self.face.cancel_secondary()
        self.wheel_remainder.clear()
        self.face.status=message
        self.face.values={}
        self.face.nav=('Navigation source unknown','GPS mode unknown')
        self.face.monitor=self.diagnostics.observe({},approach_monitor({}),'',time.monotonic())
        self.face.gear=[None]*3
        try:
            self.update_gear({},'')
        except Exception:
            self.log_error('Error stopping gear warning',sys.exc_info())
        try:
            self.face.update_face()
        except Exception:
            self.log_error('Error clearing instrument face',sys.exc_info())
        # Rebuild a partially drawn canvas even if its dimensions have not changed.
        self.face.size=None
        if self.face.redraw_job is None and not self.closing:
            self.face.redraw_job=self.root.after(250,self.face.draw)
    def callback_exception(self,exc,value,tb):
        if self.closing: return
        self.log_error('Tk callback failed',(exc,value,tb))
        self.invalidate('Recovering connection…')
    def test_horn(self):
        self.test_until=time.monotonic()+2
    def update_gear(self,v,icao):
        profile=GEAR_PROFILES.get(icao)
        test=time.monotonic()<self.test_until
        warning,reasons=gear_warning(v,profile,test)
        self.face.gear=[v.get(f'gear{i}') for i in range(3)]
        # Native annunciation does not prove sound playback. User may disable supplemental horn.
        if IS_MAC:
            play=bool(warning and self.sound_enabled.get() and self._horn_wav)
            if not play:
                self._stop_mac_horn()
                return
            if self._horn_process is None or self._horn_process.poll() is not None:
                try:
                    self._horn_process=subprocess.Popen(
                        ['/usr/bin/afplay',str(self._horn_wav)],
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    self.horn_on=True
                except OSError:
                    self.horn_on=False
        else:
            play=bool(warning and self.sound_enabled.get() and winsound and self._horn_wav)
            if play != self.horn_on:
                try:
                    if play: winsound.PlaySound(str(self._horn_wav),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_LOOP)
                    elif winsound: winsound.PlaySound(None,0)
                    self.horn_on=play
                except RuntimeError: self.horn_on=False
    def _stop_mac_horn(self):
        proc=self._horn_process
        self._horn_process=None
        self.horn_on=False
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                proc.kill()
                try: proc.wait(timeout=0.2)
                except subprocess.TimeoutExpired: pass
            except OSError:
                pass
    def enqueue(self,item):
        if item[0] != 'cmd' or item[1] not in ALLOWED_COMMANDS: return False
        if self.commands_allowed():
            policy=self.current_policy(self.fresh_values())
            # Validate against fresh telemetry again, not just rendered state.
            if item[1] in KEY_BY_COMMAND and KEY_BY_COMMAND[item[1]] not in policy['keys']: return False
            if item[1] in DIAL_BY_COMMAND and DIAL_BY_COMMAND[item[1]] not in policy['dials']: return False
            fresh=self.fresh_values()
            if item[1]=='knots_mach_toggle' and (not policy['mach'] or self.speed_pending): return False
            if item[1] in ('airspeed_up','airspeed_down') and self.speed_pending: return False
            if item[1]=='NAV' and policy['native']==1:
                src=fresh.get('source')
                if fresh.get('ap_side')!=0 or src not in (0,1): return False
            if item[1]=='autothrottle_on' and fresh.get('at_arm')!=1: return False
            if item[1] in ('autothrottle_arm','autothrottle_on') and fresh.get('at_enabled') not in (-1,0,1,2,3): return False
            if item[1] in APPROACH_COMMANDS and (self.source_pending is not None or self.source_failed is not None
                    or self.fresh_navigation().get('source') not in SOURCE_NAMES):
                return False
            try:
                self.sock.sendto(command_packet(item[1]),self.target)
                if item[1] in AP_COMMANDS:
                    logger.info('AP CMD sent=%s state=%s',item[1],diagnostic_context({k:v for k,v in self.values.items()
                                if time.monotonic()-self.received.get(k,float('-inf'))<FRESH_SECONDS}))
                return True
            except OSError: self.ready=False
        return False
    def fresh_navigation(self,now=None):
        if now is None: now=time.monotonic()
        return {k:self.values[k] for k in ('source','nav1_obs','nav2_obs','gps_course','gps_sequencing','gps_wpt_valid')
                if k in self.values and now-self.received.get(k,float('-inf'))<FRESH_SECONDS}
    def cycle_source(self):
        if not self.commands_allowed() or self.source_pending is not None: return
        source=self.fresh_navigation().get('source')
        if source not in SOURCE_NAMES: return
        target=(int(source)+1)%3
        if self.enqueue(('cmd',CDI_COMMANDS[target])):
            self.source_pending=(target,time.monotonic())
            self.source_failed=None
            self.last_render=0.
            self.face.monitor=approach_monitor(self.face.values,pending=True)
            self.face.nav=(self.face.monitor['primary'],self.face.monitor['secondary'])
            self.face.update_face()
    def nudge_course(self,steps,coarse):
        if not self.commands_allowed() or self.source_pending is not None or self.source_failed is not None: return
        source,value,_,writable=course_state(self.fresh_navigation())
        if not writable: return
        amount=steps*(STEPS['CRS'][1] if coarse else 1)
        if not amount: return
        command=COURSE_COMMANDS[source]+('_up' if amount>0 else '_down')
        for _ in range(min(abs(amount),40)):
            if not self.enqueue(('cmd',command)): break
    def set_baro(self,hpa):
        if not self.commands_allowed(): return
        hpa=max(800,min(1100,hpa))
        packet=struct.pack('<5sf500s',b'DREF\0',hpa/33.8638866667,REFS['qnh'].encode())
        try:
            self.sock.sendto(packet,self.target)
            self.baro_pending=(hpa,time.monotonic())
        except OSError:
            self.ready=False; self.baro_pending=None
    def toggle_speed_units(self):
        v=self.fresh_values()
        if self.enqueue(('cmd','knots_mach_toggle')):
            self.speed_pending=(1-int(v['mach_mode']),time.monotonic())

    def dial_context(self,v):
        return (profile_identity(v),anonymous_signature(v))

    def set_selected_dial(self,k,steps,coarse,v):
        # Only write the two documented writable native selector targets.
        # Never write mode, servo, override or aircraft control datarefs.
        if k not in ('HDG','ALT') or k not in v or not steps: return
        now=time.monotonic()
        context=self.dial_context(v)
        current=v[k]
        pending=self.dial_pending.get(k)
        # Accumulate consecutive physical gestures while waiting for readback.
        # The displayed value remains the actual simulator readback.
        if pending and pending[2]==context and now-pending[1]<.75:
            current=pending[0]
        change=max(-40,min(40,steps)) * STEPS[k][1 if coarse else 0]
        target=round(current)+change
        target=target%360 if k=='HDG' else max(-1000,min(60000,target))
        if target==current: return
        try:
            packet=struct.pack('<5sf500s',b'DREF\0',target,REFS[k].encode())
            self.sock.sendto(packet,self.target)
            self.dial_pending[k]=(target,now,context)
            self.dial_failed.discard(k)
            logger.info('AP SELECT %s %s step=%s prior=%s request=%s',k,'COARSE' if coarse else 'FINE',change,v[k],target)
            self.last_render=0.
        except OSError:
            self.ready=False; self.dial_pending.clear()

    def check_dial_readback(self,v,now):
        context=self.dial_context(v)
        for k,(target,sent,original) in list(self.dial_pending.items()):
            if context!=original or k not in v or k not in self.current_policy(v)['dials']:
                self.dial_pending.pop(k,None); self.dial_failed.discard(k)
                continue
            delta=abs((v[k]-target+180)%360-180) if k=='HDG' else abs(v[k]-target)
            if delta<.1:
                self.dial_pending.pop(k,None); self.dial_failed.discard(k)
                logger.info('AP SELECT %s confirmed=%s',k,v[k])
            elif now-sent>=.75:
                self.dial_pending.pop(k,None); self.dial_failed.add(k)
                logger.info('AP SELECT %s NOT CONFIRMED target=%s readback=%s',k,target,v[k])
                self.last_render=0.

    def nudge(self,k,steps,coarse):
        if not self.commands_allowed(): return
        v=self.fresh_values()
        if k not in self.current_policy(v)['dials']: return
        if k in ('HDG','ALT'):
            self.set_selected_dial(k,steps,coarse,v)
            return
        if k=='CRS':
            self.nudge_course(steps,coarse)
            return
        if k=='qnh':
            current=self.values[k]*33.8638866667
            if self.baro_pending and time.monotonic()-self.baro_pending[1]<0.5:
                current=self.baro_pending[0]
            self.set_baro(round(current)+steps*(10 if coarse else 1))
            return
        amount=steps*(STEPS[k][1]//STEPS[k][0] if coarse else 1)
        command=DIAL_COMMANDS[k]+('_up' if amount>0 else '_down')
        sent=0
        for _ in range(min(abs(amount),40)):
            if not self.enqueue(('cmd',command)): break
            sent+=1
        if sent and k in ('ALT','VS'):
            logger.info('AP DIAL sent=%s count=%d prior_selected=%s',command,sent,self.values.get(k))
    def poll(self):
        self.poll_job=None
        if self.closing: return
        now=time.monotonic()
        delay=25
        try:
            for _ in range(200):
                try: data,addr=self.sock.recvfrom(65535)
                except BlockingIOError: break
                if addr[0]!=self.target[0] or data[:4]!=b'RREF': continue
                for offset in range(5,len(data)-7,8):
                    idx,value=struct.unpack_from('<if',data,offset)
                    if idx in IDS and math.isfinite(value):
                        key=IDS[idx]; self.values[key]=value; self.received[key]=now
                        if key=='source' and ((self.source_pending and value==self.source_pending[0])
                                             or (self.source_failed is not None and value==self.source_failed)):
                            self.source_pending=None
                            self.source_failed=None
                            self.last_render=0.
                        if key=='qnh' and self.baro_pending and abs(value*33.8638866667-self.baro_pending[0])<0.15:
                            self.baro_pending=None
            if self.speed_pending and (self.values.get('mach_mode')==self.speed_pending[0] or now-self.speed_pending[1]>1.5):
                self.speed_pending=None
            fresh=self.telemetry_fresh(now)
            if (not fresh or any(now-self.received.get(k,float('-inf'))>=FRESH_SECONDS for k in OPTIONAL
                                 if not k.startswith('ui_name')) or now-self.last_sub>=15) and now-self.last_sub>=2:
                for idx,key in IDS.items():
                    self.sock.sendto(subscription(idx,1 if key.startswith('ui_name') else 2 if key.startswith('icao') or key.startswith('bank') or key in ('ap_type','single_axis') else 10),self.target)
                self.last_sub=now
            self.allowed=fresh
            self.ready=self.allowed
            if self.ready: self.check_dial_readback(self.fresh_values(now),now)
            if not self.ready:
                self.face.cancel_secondary()
                self.dial_pending.clear(); self.dial_failed.clear()
                self.wheel_remainder.clear()
                self.temporary_profile=None
                self.baro_pending=None
                self.source_pending=None
                self.source_failed=None
                self.speed_pending=None
            elif self.source_pending and (now-self.source_pending[1]>1.25 or 'source' not in self.fresh_navigation(now)):
                self.source_failed=self.source_pending[0]
                self.source_pending=None
                self.last_render=0.
            if now-self.last_render>=.1:
                v={k:val for k,val in self.values.items() if now-self.received.get(k,float('-inf'))<FRESH_SECONDS}
                v['bank_values']=[v.get(f'bank{i}',0) for i in range(6)]
                msg=f'{aircraft_label(v)} • UDP connected' if self.allowed else 'Waiting for UDP telemetry…'
                self.render((self.allowed,msg,v)); self.last_render=now
            self.check_screen_change(now)
        except Exception:
            self.log_error('Telemetry/update loop failed',sys.exc_info())
            delay=250
            self.invalidate('Recovering connection…')
        finally:
            if not self.closing:
                self.poll_job=self.root.after(delay,self.poll)
    def render(self,event):
        if event:
            self.ready,msg,v=event
            self.face.ready=self.ready
            self.face.status=msg
            self.face.values=v
            icao=aircraft_icao(v)
            current=self.current_policy(v) if self.ready else resolve_profile({},self.preferences)
            if current!=self.active_profile:
                if current['identity']!=self.active_profile['identity']:
                    self.speed_pending=None
                    self.dial_pending.clear(); self.dial_failed.clear()
                self.active_profile=current
                self.face.press=None
                logger.info('PROFILE aircraft=%s native=%s selection=%s effective=%s single_axis=%s',
                            icao,current['model'],current['choice'],current['active'],current['single'])
            self.update_gear(v if self.ready else {},icao)
            profile=PROFILES.get(icao,{})
            monitor=approach_monitor(v if self.ready else {},self.source_pending is not None,self.source_failed is not None)
            monitor=self.diagnostics.observe(v if self.ready else {},monitor,icao,time.monotonic())
            self.face.monitor=monitor
            # Optional aircraft profiles remain supplementary; never use a
            # custom lamp alone to claim a native LOC/GS capture.
            extras=[]
            for name in ('CPLD','ARM'):
                key=f'profile:{icao}:{name}'
                if name in profile.get('refs',{}) and key in v:
                    if v[key]==profile.get('active',{}).get(name,1): extras.append(name)
            mode_value=v.get(f'profile:{icao}:gps_mode')
            mode=profile.get('gps_modes',{}).get(str(int(mode_value))) if mode_value is not None else None
            if mode: extras.append(str(mode))
            self.face.nav=(monitor['primary'],monitor['secondary']+(' | '+', '.join(extras) if extras else ''))
            for label,_,state in BUTTONS:
                n=v.get(state,0)
                if state in ('nav','approach','bc'):
                    n=monitor[{'nav':'nav_state','approach':'appr_state','bc':'bc_state'}[state]]
                    if n is None: n=-1
                    if state in ('nav','bc') and n==2 and monitor['slots']['lat'][1]!=2: n=-1
                    if state=='approach' and n==2 and monitor['slots']['appr'][1]!=2: n=1
                if state=='toga':
                    tl=checked_mode(v,'toga_lat',0,32768,set());tv=checked_mode(v,'toga_vert',0,65536,set())
                    n=-1 if tl is None or tv is None else 2 if tl==2 and tv==2 else 1 if tl==2 or tv in (1,2) else 0
                if state=='alt_arm':
                    confirmed=checked_mode(v,'alt',32,16384,set())
                    n=1 if confirmed==1 else -1 if confirmed is None else 0
                if state=='alt':n=2 if n==2 else 0
                if state=='ap':n=2 if v.get('servos')==1 else 0 if v.get('servos')==0 else -1
                if state in ('fd','yaw'):n=2 if n else 0
                if state=='at_arm': n=thrust_feedback(v)[1]
                if state=='at_speed': n=2 if thrust_feedback(v)==('SPD',2) else -1 if thrust_feedback(v)[1]<0 else 0
                if state=='at_off': n=0 if thrust_feedback(v)[1]>=0 else -1
                if state=='fms_vnav': n=2 if v.get('fms_vnav')==1 and monitor['slots']['vert'][0] in ('VNAV','VNAV SPD') else 1 if v.get('fms_vnav')==1 else 0 if v.get('fms_vnav')==0 else -1
                if state=='half' and self.ready:
                    angles=v['bank_values']; idx=int(v['bank'])-1
                    n=2 if 0<=idx<len(angles) and 0<angles[idx]<=max(angles)/2 else 0
                self.face.modes[label]=n
            self.face.update_face()
    def close(self):
        if self.closing: return
        self.closing=True
        self.allowed=self.ready=False
        for pending in (self.poll_job,self.face.redraw_job):
            if pending is not None:
                try: self.root.after_cancel(pending)
                except tk.TclError: pass
        try:
            if IS_MAC: self._stop_mac_horn()
            elif winsound and self.horn_on: winsound.PlaySound(None,0)
        except Exception:
            logger.exception('Error stopping gear warning at exit')
        for idx in IDS:
            try: self.sock.sendto(subscription(idx,0),self.target)
            except OSError: pass
        self.sock.close()
        self.persist()
        self.root.destroy()

def adaptive_self_test():
    def plane(code,t,single=0,**kwargs):
        v={f'icao{i}':ord(c) for i,c in enumerate(code.ljust(4,'\0'))}
        v.update(ap_type=t,single_axis=single,ap_override=0,yaw=0,toga_lat=0,toga_vert=0,
                 bank=1,bank0=10,bank1=20,vnav=0,gpss=0,fms_vnav=0,at_arm=0,at_enabled=-1,at_on=0,mach_mode=0,speed_target=120)
        v.update(kwargs);return v
    for code,t in [('BE58',0),('BE58',8),('C172',3),('DA62',2),('SF34',9),('TBM9',2),('B738',1),('A320',1)]:
        v=plane(code,t)
        for choice in PROFILE_NAMES:
            pref={profile_identity(v):{'choice':choice,'keys':sorted(ALL_KEYS)}}
            r=resolve_profile(v,pref)
            assert CORE_VERT<=r['keys'] and CORE_VERT<=set(key_layout(r))
            assert {'ALT','VS'}<=r['dials'] and len(key_layout(r))==20
            assert {'TO/GA','YAW ENG','A/T SPD'}<=set(key_layout(r))
            assert not resolve_profile(dict(v,single_axis=1),pref)['keys']&VERT_KEYS
        assert resolve_profile(v,{})['active']==NATIVE_PROFILE.get(t,'CLASSIC GA')
    tbm=resolve_profile(plane('TBM9',2),{})
    assert {'IAS','VNV','YAW ENG','TO/GA','B/C','½ BANK'}<=tbm['keys'] and tbm['mach']
    assert not tbm['keys']&THRUST_KEYS
    assert 'IAS' in resolve_profile(plane('TBM9',2,mach_mode=1,speed_target=.6),{})['dials']
    assert 'IAS' not in resolve_profile(plane('TBM9',2,mach_mode=1,speed_target=120),{})['dials']
    a=plane('B738',1)
    assert THRUST_KEYS|{'LNAV','VNAV','IAS'}<=resolve_profile(a,{})['keys']
    assert not resolve_profile(dict(a,ap_override=1),{})['keys']&ADVANCED_KEYS
    assert not resolve_profile(dict(a,at_arm=2),{})['keys']&THRUST_KEYS
    assert not resolve_profile(plane('C172',2,at_arm=1,at_enabled=1,at_on=1),{})['keys']&THRUST_KEYS
    assert not resolve_profile(plane('C172',5,1),{})['keys']&VERT_KEYS
    ambiguous=plane('BE58',0);ambiguous.pop('single_axis')
    assert 'ALT' not in resolve_profile(ambiguous,{})['dials']
    assert resolve_profile({}, {})['keys']==set()
    unknown=plane('',0)
    assert profile_identity(unknown) is None
    assert not any(k.startswith('icao') for k in REQUIRED)
    assert not resolve_profile(unknown,{})['keys']
    assert {'AP ENG','HDG','ALT','VS','ALT SEL'}<=resolve_profile(unknown,{},connected=True)['keys']
    assert not resolve_profile(dict(unknown,single_axis=1),{},connected=True)['keys']&VERT_KEYS
    assert not resolve_profile(plane('',1),{},connected=True)['keys']&ADVANCED_KEYS
    named=dict(unknown,**{f'ui_name{i}':ord(c) for i,c in enumerate('Dornier DO27\0')})
    assert aircraft_name(named)=='Dornier DO27' and profile_identity(named)
    assert profile_identity(named)!=profile_identity(unknown)
    assert resolve_profile(named,{profile_identity(named):{'choice':'CLASSIC GA'}})['choice']=='CLASSIC GA'
    assert resolve_profile(unknown,{},connected=True,temporary={'choice':'CLASSIC GA'})['choice']=='CLASSIC GA'
    assert resolve_profile(unknown,{},connected=True,temporary={'choice':'AIRLINER'})['keys']<=LATERAL_KEYS|CORE_VERT
    assert clean_preferences({'old':{'choice':'BOEING','keys':['HDG']}})['old']['choice']=='AIRLINER'
    assert clean_preferences({'old':{'choice':'BARON','keys':[]}})['old']['choice']=='CLASSIC GA'
    assert clean_preferences({'old':{'choice':'DIAMOND','keys':[]}})['old']['choice']=='MODERN GA'
    assert valid_target('127.0.0.1','49000')==('127.0.0.1',49000)
    assert valid_target('192.168.1.22',49000)==('192.168.1.22',49000)
    assert valid_target('8.8.8.8',49000) is None
    assert valid_target('127.0.0.1',0) is None
    assert valid_target('not-an-ip',49000) is None
    pref={profile_identity(a):{'choice':'CLASSIC GA','keys':[]}}
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'settings.json'
        save_geometry(path,'1200x230+0+0',True,pref,('192.168.1.22',49000))
        data=read_json_object(path)
        assert data['night_mode'] and clean_preferences(data['adaptive_profiles'])==pref
        assert valid_target(**data['udp_target'])==('192.168.1.22',49000)
    assert thrust_feedback(dict(at_arm=1,at_enabled=1,at_on=1))==('SPD',2)
    assert thrust_feedback(dict(at_arm=1,at_enabled=2,at_on=1))==('REF',2)
    assert thrust_feedback(dict(at_arm=1,at_enabled=3,at_on=1))==('IDLE',2)
    assert thrust_feedback(dict(at_arm=1,at_enabled=1,at_on=0))==('NOT ACTIVE',1)
    assert thrust_feedback({})==('?',-1)
    print('PASS: universal layout, three capability profiles, legacy migration, core vertical modes, optional native commands and stale guards',flush=True)

def fma_self_test():
    adaptive_self_test()
    """Deterministic mode/readback tests; simulation data only, no socket or GUI."""
    base=dict(source=0,ap_side=0,source_copilot=1,nav1_freq=11030,
              nav2_freq=11390,nav1_horizontal=1,nav2_horizontal=1,
              gs1_flag=0,gs2_flag=1,gps_horizontal=1,gps_vertical=1,
              fd=1,servos=1,heading=2,alt=2,nav=0,gs=0,approach=0,
              bc=0,vs=0,ias=0,gpss=0,vnav=0,roll=0,pitch=0,ap_bits=2|16384)
    def check(expected,**changes):
        sample={**base,**changes}
        m=approach_monitor(sample)
        for field,pair in expected.items():
            assert m['slots'][field]==pair,(field,pair,m)
        return m
    check(dict(lat=('HDG',2),vert=('ALT',2),ap=('AP',2),appr=('OFF',0)))
    check(dict(lat=('HDG',2),lat_arm=('LOC',1),vert=('ALT',2),vert_arm=('GS',1),appr=('ARMED',1)),
          nav=1,gs=1,approach=1,ap_bits=2|16384|256|1024)
    check(dict(lat=('LOC',2),vert=('ALT',2),vert_arm=('GS',1),appr=('PARTIAL',1)),
          heading=0,nav=2,gs=1,approach=1,ap_bits=512|16384|1024)
    captured=dict(heading=0,alt=0,nav=2,gs=2,approach=2,ap_bits=512|2048)
    check(dict(lat=('LOC',2),vert=('GS',2),appr=('CAPTURED',2)),**captured)
    lost=check(dict(lat=('LOC',2),vert=('GS',2)),**captured,nav1_horizontal=0,gs1_flag=1)
    assert lost['colour']==3 and 'LOC SIGNAL LOST' in lost['primary'] and 'GS SIGNAL LOST' in lost['primary']
    check(dict(lat=('GPS',2),vert=('GP',2),appr=('CAPTURED',2)),source=2,**captured)
    check(dict(lat=('VOR',2),vert=('ALT',2),appr=('OFF',0)),
          source=1,heading=0,nav=2,ap_bits=512|16384)
    check(dict(lat=('LOC',2),vert=('GS',2)),source=1,nav2_freq=10990,gs2_flag=0,**captured)
    mismatch=check(dict(lat=('VOR',2),vert=('ALT',2)),ap_side=1,heading=0,nav=2,ap_bits=512|16384)
    assert 'AP SOURCE DIFFERS' in mismatch['primary']
    check(dict(lat=('BC',2),vert=('ALT',2)),heading=0,nav=2,bc=2,ap_bits=512|16384)
    check(dict(lat=('BC',2),vert=('MODE ?',1)),**captured,bc=2)
    bad=check(dict(lat=('MODE ?',1)),nav=2,ap_bits=2|16384)
    assert 'MODE CHECK' in bad['primary']
    unknown=approach_monitor({})
    assert all(pair==('?',-1) for pair in unknown['slots'].values())
    partial={**base,**captured};partial.pop('ap_bits')
    assert approach_monitor(partial)['slots']['vert']==('GS',2)
    partial.pop('gs')
    assert approach_monitor(partial)['slots']['vert'][1]!=2
    assert 'CDI WAIT' in approach_monitor(base,pending=True)['primary']
    assert 'CDI NOT CONFIRMED' in approach_monitor(base,failed=True)['primary']
    # No artificial hold or capture on valid reception, or from invalid enums.
    check(dict(lat=('HDG',2),vert=('ALT',2)),nav1_horizontal=1,gs1_flag=0)
    check(dict(lat=('MODE ?',1)),nav=9)
    assert command_packet('NAV')==b'CMND\0sim/autopilot/NAV\0'
    assert command_packet('approach')==b'CMND\0sim/autopilot/approach\0'
    # Test the actual v2.9.5 Warrior II symptom: loss of ALT while GS is armed.
    class CaptureLog:
        def __init__(self): self.entries=[]
        def info(self,fmt,*args): self.entries.append(fmt%args)
        def warning(self,fmt,*args): self.entries.append(fmt%args)
    logs=CaptureLog()
    diag=ApproachDiagnostics(logs)
    loc_alt={**base,'heading':0,'nav':2,'gs':1,'approach':1,
             'ap_bits':512|16384|1024,'actual_alt':1795,'ALT':1800,'actual_vs':0,'VS':0,
             'gs1_dots_pilot':.6,'ground':0,'single_axis':0,'ap_type':8}
    off={**loc_alt,'alt':0,'ap_bits':512|1024,'actual_alt':459,'actual_vs':-700,'VS':-700}
    gs_cap={**loc_alt,**captured,'actual_alt':1027,'actual_vs':-350,'gs1_dots_pilot':-.1}
    def observe(v,t,aircraft='P28A'):
        return diag.observe(v,approach_monitor(v),aircraft,t)
    assert 'vertical_alert' not in observe(loc_alt,0.)
    observe(loc_alt,.25)
    assert 'AP MODE' in logs.entries[-1] and 'actual_alt' in logs.entries[-1]
    # A clean, short native handover never alerts.
    assert 'vertical_alert' not in observe(off,.3)
    assert 'vertical_alert' not in observe(gs_cap,.55)
    observe(loc_alt,1.);observe(loc_alt,1.25)
    assert 'vertical_alert' not in observe(off,1.3)
    assert 'vertical_alert' not in observe(off,1.55)
    warn=observe(off,2.)
    assert warn['vertical_alert']==3 and warn['colour']==3 and 'ALT LOST | GS ARMED' in warn['primary']
    assert warn['slots']['vert']==('OFF',0) and warn['slots']['appr']==('PARTIAL',1)
    assert any('AP VERTICAL ALERT' in x and '"actual_vs":-700' in x for x in logs.entries)
    count=len(logs.entries)
    observe(dict(off,actual_vs=-680,actual_alt=450),2.2)
    assert len(logs.entries)==count # no per-frame writes
    recovered=observe(gs_cap,2.3)
    assert recovered['slots']['vert']==('GS',2) and 'vertical_alert' not in recovered
    assert 'AP VERTICAL ALERT CLEAR' in logs.entries[-1]
    # Deliberate AP disengage, stale/conflicting data, ground and single-axis.
    observe({},3.)
    assert 'vertical_alert' not in observe(off,3.1)
    assert 'vertical_alert' not in observe(dict(off,servos=0),4.)
    assert 'vertical_alert' not in observe(dict(off,ground=1),5.)
    assert 'vertical_alert' not in observe(dict(off,alt=2),6.)
    single=dict(off,single_axis=1)
    observe(single,7.)
    assert observe(single,7.7)['vertical_alert']==1
    observe({},8.)
    observe(off,9.)
    assert observe(off,9.7)['vertical_alert']==3
    assert 'vertical_alert' not in observe(off,9.8,aircraft='C172')
    assert gs_deviation(loc_alt)==.6 and format_gs(gs_cap)[0]=='GS -0.1 dot'
    assert gs_deviation(dict(loc_alt,gs1_flag=1)) is None
    assert gs_deviation(dict(loc_alt,bc=2)) is None
    assert gs_deviation(dict(loc_alt,source=2)) is None
    assert gs_deviation(dict(loc_alt,ian_mode=1,nav_src_ref=1)) is None
    assert gs_deviation(dict(loc_alt,ap_side=1,source_copilot=1,nav2_freq=10990,
                             gs2_flag=0,gs2_dots_copilot=-.8))==-.8
    assert gs_deviation(dict(loc_alt,nav1_freq=11390)) is None
    assert gs_deviation(dict(loc_alt,gs1_dots_pilot=float('nan'))) is None
    assert format_gs({})[0]=='GS --- dot'
    assert 'actual_vs' in OPTIONAL and 'actual_vs' not in REQUIRED
    print('PASS: native FMA, source/CDI, normal capture vs sustained vertical loss, recovery, single-axis, stale/unknown, GS deviation and transition diagnostics',flush=True)

def native_smoke_test(folder):
    # Internal build check: real bundled GUI and AppKit, isolated settings/UDP.
    # Not a required user step and never sends commands to X-Plane.
    global CONFIG,LOG,TARGET
    CONFIG=Path(folder)/'smoke-settings.json'
    LOG=Path(folder)/'smoke.log'
    setup_log()
    server=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    server.bind(('127.0.0.1',0))
    TARGET=server.getsockname()
    panel=None
    try:
        panel=Panel()
        panel.root.update()
        if not panel.root.winfo_viewable() or not panel.root.overrideredirect():
            raise RuntimeError('Bundled instrument window is not visible/borderless')
        if len(panel.face.key_parts)!=len(UNIVERSAL_LAYOUT) or 'CRS' not in panel.face.knob_parts:
            raise RuntimeError('Bundled instrument did not draw')
        if not any(action[0]=='cdi' for action,_ in panel.face.hits):
            raise RuntimeError('Bundled CDI button is missing')
        if IS_MAC and not panel.mac_native:
            raise RuntimeError('Bundled AppKit floating-window setup failed')
        if panel._horn_wav is None:
            raise RuntimeError('Bundled gear warning WAV missing')
        # Verify the actual native Tk middle-button mapping and UDP source command.
        server.setblocking(False)
        def drain():
            packets=[]
            while True:
                try: packets.append(server.recv(65535))
                except BlockingIOError: return packets
        values={k:0 for k in REFS}
        values.update({f'icao{i}':ord(c) for i,c in enumerate('C172')})
        values.update(source=0,nav1_obs=359,nav2_obs=123,gps_course=220,
                      gps_sequencing=0,gps_wpt_valid=1,qnh=29.92,
                      ap_side=0,nav1_freq=11030,nav1_horizontal=1,gs1_flag=0,
                      servos=1,fd=1,heading=2,alt=2,ap_bits=2|16384,ap_type=2,single_axis=0)
        def feed():
            previous=panel.received.get('source',float('-inf'))
            server.sendto(b'RREF\0'+b''.join(struct.pack('<if',i,float(values[k])) for i,k in IDS.items()),
                          panel.sock.getsockname())
            panel.last_render=0.
            # Local UDP delivery is asynchronous on Darwin as well as other OSs.
            # Let the real scheduled polling callback run, not a one-shot recv.
            deadline=time.monotonic()+1.
            while time.monotonic()<deadline:
                panel.root.update()
                if (panel.ready and panel.received.get('source',float('-inf'))>previous
                    and panel.values.get('source')==values['source']):
                    return
                time.sleep(.01)
            raise RuntimeError('Native UDP mock did not receive expected source telemetry')
        def center(action):
            bounds=next(bounds for candidate,bounds in panel.face.hits if candidate==action)
            return int((bounds[0]+bounds[2])/2),int((bounds[1]+bounds[3])/2)
        def click(action):
            x,y=center(action)
            panel.face.canvas.event_generate('<Button-1>',x=x,y=y)
            panel.face.canvas.event_generate('<ButtonRelease-1>',x=x,y=y)
            panel.root.update()
        def no_writes():
            if any(packet.startswith((b'CMND',b'DREF')) for packet in drain()):
                raise RuntimeError('Unexpected UDP write during FMA monitoring')
        def fma_value(field,expected):
            value=panel.face.canvas.itemcget(panel.face.texts['fma:'+field][0],'text')
            if value!=expected: raise RuntimeError(f'Native FMA {field}: {value} != {expected}')
        drain()
        feed()
        if not panel.ready: raise RuntimeError('Native UDP mock did not connect')
        fma_value('lat','HDG'); fma_value('vert','ALT')
        if panel.active_profile['active']!='MODERN GA': raise RuntimeError('GFC AUTO recognition failed')
        drain()
        # Open the actual profile selector and apply a manual choice.
        click(('profile',None))
        if panel.settings_window is None or not panel.settings_window.winfo_exists():
            raise RuntimeError('Profile settings did not open')
        def widgets(w):
            for child in w.winfo_children():
                yield child
                yield from widgets(child)
        next(w for w in widgets(panel.settings_window) if isinstance(w,tk.Radiobutton) and w.cget('text')=='CLASSIC GA').invoke()
        next(w for w in widgets(panel.settings_window) if isinstance(w,tk.Button) and w.cget('text')=='Apply').invoke()
        panel.root.update()
        if panel.active_profile['choice']!='CLASSIC GA' or panel.settings_window is not None:
            raise RuntimeError('Manual profile selection failed')
        no_writes()
        # Missing ICAO is not a lost UDP link; anonymous override is session-only.
        saved_icao={f'icao{i}':values[f'icao{i}'] for i in range(4)}
        values.update({k:0 for k in saved_icao})
        values.update(ap_type=0,single_axis=0)
        feed();drain()
        if not panel.ready or panel.active_profile['identity'] is not None:
            raise RuntimeError('Missing ICAO incorrectly locks fresh UDP')
        click(('profile',None))
        next(w for w in widgets(panel.settings_window) if isinstance(w,tk.Radiobutton) and w.cget('text')=='CLASSIC GA').invoke()
        next(w for w in widgets(panel.settings_window) if isinstance(w,tk.Button) and w.cget('text')=='Apply').invoke()
        panel.root.update()
        if panel.active_profile['choice']!='CLASSIC GA' or panel.temporary_profile is None:
            raise RuntimeError('Anonymous manual selection failed')
        no_writes()
        click(('key','AP ENG'))
        if command_packet('servos_toggle') not in drain(): raise RuntimeError('Anonymous AP command blocked')
        click(('key','ALT SEL'))
        if command_packet('altitude_arm') not in drain(): raise RuntimeError('Anonymous CAPT ALT blocked')
        values.update({f'ui_name{i}':ord(c) for i,c in enumerate('Dornier DO27\0')})
        feed();drain()
        if not panel.active_profile['identity'] or panel.temporary_profile is not None:
            raise RuntimeError('Aircraft name fallback not recognized or anonymous choice leaked')
        if not panel.set_profile_choice(panel.active_profile['identity'],'CLASSIC GA'):
            raise RuntimeError('Named, no-ICAO profile could not be saved')
        no_writes()
        values.update({f'ui_name{i}':0 for i in range(NAME_BYTES)})
        values.update(saved_icao,ap_type=2,single_axis=0)
        feed();drain()
        # Switching native AP type must not inherit the previous variant's override.
        values.update(ap_type=5,single_axis=1,alt=0,ap_bits=2)
        feed()
        if panel.active_profile['active']!='CLASSIC GA' or panel.active_profile['choice']!='AUTO':
            raise RuntimeError('Native variant detection failed')
        click(('key','ALT'));click(('key','IAS'))
        if panel.enqueue(('cmd','vertical_speed_pre_sel')) or panel.enqueue(('cmd','altitude_up')):
            raise RuntimeError('Single-axis command safety guard failed')
        no_writes()
        identity=panel.active_profile['identity']
        if not panel.set_profile_choice(identity,'AIRLINER'): raise RuntimeError('Manual single-axis profile failed')
        if panel.enqueue(('cmd','altitude_hold')): raise RuntimeError('Manual profile bypassed native single-axis guard')
        no_writes()
        values.update(ap_type=2,single_axis=0,alt=2,ap_bits=2|16384)
        feed()
        if panel.active_profile['choice']!='CLASSIC GA': raise RuntimeError('Saved manual preference not restored')
        if not panel.set_profile_choice(panel.active_profile['identity'],'AUTO'): raise RuntimeError('AUTO reset failed')
        if panel.active_profile['active']!='MODERN GA': raise RuntimeError('AUTO profile not restored')
        no_writes()
        drain()
        click(('key','APPR'))
        if command_packet('approach') not in drain(): raise RuntimeError('Native APPR command failed')
        values.update(nav=1,gs=1,approach=1,ap_bits=2|16384|256|1024)
        feed(); fma_value('lat_arm','LOC'); fma_value('vert_arm','GS'); no_writes()
        values.update(heading=0,nav=2,ap_bits=512|16384|1024,actual_vs=-120,VS=-700,gs1_dots_pilot=.7)
        feed(); fma_value('lat','LOC'); fma_value('vert_arm','GS'); no_writes()
        def displayed(key):
            return panel.face.canvas.itemcget(panel.face.texts[key][0],'text')
        if displayed('actual:actual_vs')!='-120' or displayed('sel:VS')!='-700':
            raise RuntimeError('Actual and selected VSI readback failed')
        if displayed('gs_deviation')!='GS +0.7 dot': raise RuntimeError('GS deviation readback failed')
        # Induce the sustained native ALT-loss/GS-arm state, not an AP command.
        values.update(alt=0,ap_bits=512|1024,actual_vs=-700)
        feed(); fma_value('vert','OFF'); no_writes()
        deadline=time.monotonic()+1.2
        while time.monotonic()<deadline and panel.face.monitor.get('vertical_alert')!=3:
            time.sleep(.08); feed()
        if panel.face.monitor.get('vertical_alert')!=3 or 'ALT LOST' not in displayed('nav0'):
            raise RuntimeError('Sustained vertical-mode loss warning failed')
        no_writes()
        values.update(alt=0,gs=2,approach=2,ap_bits=512|2048,gs1_dots_pilot=-.1)
        feed(); fma_value('lat','LOC'); fma_value('vert','GS'); fma_value('appr','CAPTURED'); no_writes()
        if panel.face.monitor.get('vertical_alert'): raise RuntimeError('Mode loss alert did not clear on GS capture')
        values.update(nav1_horizontal=0,gs1_flag=1)
        feed(); fma_value('lat','LOC'); fma_value('vert','GS'); no_writes()
        if panel.face.monitor['colour']!=3: raise RuntimeError('Native FMA signal loss not shown')
        values.update(nav=0,gs=0,approach=0,heading=2,alt=2,ap_bits=2|16384,nav1_horizontal=1,gs1_flag=0)
        feed(); no_writes()
        x,y=center(('knob','CRS'))
        middle='<Button-3>' if panel.root.tk.call('tk','windowingsystem')=='aqua' else '<Button-2>'
        panel.face.canvas.event_generate(middle,x=x,y=y)
        panel.root.update()
        if command_packet(CDI_COMMANDS[1]) not in drain() or panel.source_pending is None:
            raise RuntimeError('Native middle-click CDI command failed')
        click(('key','NAV')); click(('key','APPR')); click(('key','B/C')); no_writes()
        values['source']=1
        feed()
        if panel.source_pending is not None: raise RuntimeError('Native CDI confirmation failed')
        click(('key','NAV'))
        if command_packet('NAV') not in drain(): raise RuntimeError('Native NAV blocked after confirmed CDI')

        x,y=center(('cdi',None))
        panel.face.canvas.event_generate('<Button-1>',x=x,y=y)
        panel.face.canvas.event_generate('<ButtonRelease-1>',x=x,y=y)
        panel.root.update()
        if command_packet(CDI_COMMANDS[2]) not in drain():
            raise RuntimeError('Native CDI button command failed')
        click(('key','APPR')); no_writes()
        values['source']=2
        feed(); no_writes()
        x,y=center(('night',None))
        initial=panel.night_mode
        panel.face.canvas.event_generate('<Button-1>',x=x,y=y)
        panel.face.canvas.event_generate('<ButtonRelease-1>',x=x,y=y)
        panel.root.update()
        if panel.night_mode==initial or any(packet.startswith((b'CMND',b'DREF')) for packet in drain()):
            raise RuntimeError('NL lighting toggle failed or sent simulator command')
        # Real GUI and UDP command dispatch for family-specific layout.
        values.update({f'icao{i}':ord(c) for i,c in enumerate('B738')})
        values.update(ap_type=1,single_axis=0,ap_override=0,mach_mode=0,
                      at_arm=0,at_enabled=-1,at_on=0,fms_vnav=0,gpss=0,source=0)
        feed(); drain()
        if panel.active_profile['active']!='AIRLINER' or 'A/T ARM' not in panel.face.key_parts:
            raise RuntimeError('Boeing adaptive layout missing')
        click(('key','A/T SPD'));no_writes()
        click(('key','A/T ARM'))
        if command_packet('autothrottle_arm') not in drain(): raise RuntimeError('A/T arm request failed')
        values.update(at_arm=1,at_enabled=0);feed();drain()
        click(('key','A/T SPD'))
        if command_packet('autothrottle_on') not in drain(): raise RuntimeError('Native A/T speed request failed')
        values.update(at_enabled=1,at_on=1);feed();drain()
        if panel.face.modes['A/T SPD']!=2: raise RuntimeError('Native thrust readback absent')
        click(('key','A/T OFF'))
        if command_packet('autothrottle_hard_off') not in drain(): raise RuntimeError('A/T hard off failed')
        click(('key','VNAV'))
        if command_packet('FMS') not in drain(): raise RuntimeError('Native FMS VNAV request failed')
        click(('key','LNAV'))
        if command_packet('gpss') not in drain(): raise RuntimeError('Native LNAV request failed')
        values.update(ap_override=1);feed();drain()
        click(('key','A/T SPD'))
        if panel.enqueue(('cmd','FMS')) or panel.enqueue(('cmd','autothrottle_on')):
            raise RuntimeError('Custom override allowed native advanced commands')
        no_writes()
        values.update({f'icao{i}':ord(c) for i,c in enumerate('DA62')})
        values.update(ap_type=2,ap_override=0,at_arm=1,at_enabled=0,at_on=0,vnav=0)
        feed();drain()
        if panel.active_profile['active']!='MODERN GA' or 'VNV' not in panel.face.key_parts or 'A/T SPD' in panel.active_profile['keys']:
            raise RuntimeError('Diamond adaptive layout missing')
        click(('key','IAS'))
        if command_packet('level_change') not in drain(): raise RuntimeError('Native FLC request failed')
        click(('key','VNV'))
        if command_packet('vnav') not in drain(): raise RuntimeError('Native GA VNV request failed')
        if panel.enqueue(('cmd','autothrottle_on')): raise RuntimeError('GA autothrottle guard failed')
        values.update({f'icao{i}':ord(c) for i,c in enumerate('TBM9')})
        values.update(yaw=0,toga_lat=0,toga_vert=0,mach_mode=0,speed_target=120,ground=0)
        feed();drain()
        click(('key','YAW ENG'))
        if command_packet('sim/systems/yaw_damper_toggle') not in drain(): raise RuntimeError('TBM YD command missing')
        values['yaw']=1;feed();drain()
        if panel.face.modes['YAW ENG']!=2: raise RuntimeError('YD readback missing')
        click(('key','TO/GA'))
        if command_packet('take_off_go_around') not in drain(): raise RuntimeError('Native TOGA command missing')
        if panel.face.modes['TO/GA']!=0: raise RuntimeError('Premature TOGA indication')
        values.update(toga_lat=2,toga_vert=2,heading=0,alt=0,nav=0,gs=0,approach=0,ap_bits=32768|65536)
        feed();drain();fma_value('lat','GA');fma_value('vert','GA')
        if panel.face.modes['TO/GA']!=2: raise RuntimeError('TOGA native readback missing')
        # Native units command with no speculative change, then native speed increment.
        x,y=center(('knob','IAS'))
        panel.face.canvas.event_generate(middle,x=x,y=y);panel.root.update()
        if command_packet('knots_mach_toggle') not in drain(): raise RuntimeError('Mach toggle command missing')
        panel.nudge('IAS',1,False);no_writes()
        values.update(mach_mode=1,speed_target=.55);feed();drain()
        if panel.face.canvas.itemcget(panel.face.texts['sel:IAS'][0],'text')!='M0.55': raise RuntimeError('Mach target readback missing')
        if panel.speed_pending or 'IAS' not in resolve_profile(panel.fresh_values(),panel.preferences)['dials']:
            raise RuntimeError('Native Mach acknowledgement not ready for adjustment')
        panel.nudge('IAS',1,False)
        # UDP can be delivered just after sendto returns on macOS; wait for
        # receipt without resending the command or bypassing dispatch guards.
        packets=[]
        deadline=time.monotonic()+.4
        while time.monotonic()<deadline and command_packet('airspeed_up') not in packets:
            packets.extend(drain())
            if command_packet('airspeed_up') not in packets: time.sleep(.01)
        if command_packet('airspeed_up') not in packets: raise RuntimeError('Native Mach increment missing')
        values.update(toga_lat=0,toga_vert=0,mach_mode=0,speed_target=120)
        feed();drain()
        # Regression: generic/Baron ALT hold without ALT SEL used to lock
        # the encoder. Both fine and coarse gestures write only the native
        # selected altitude target and never capture, mode or servo state.
        values.update({f'icao{i}':ord(c) for i,c in enumerate('BE58')})
        values.update(ap_type=0,single_axis=0,ap_override=0,ALT=370,actual_alt=372,alt=0,ap_bits=128|4)
        feed();drain()
        if not {'ALT','VS'}<=panel.active_profile['dials'] or not CORE_VERT<=panel.active_profile['keys']:
            raise RuntimeError('Baron core vertical controls locked')
        click(('key','VS'))
        if [p for p in drain() if p.startswith((b'CMND',b'DREF'))]!=[command_packet('vertical_speed_pre_sel')]:
            raise RuntimeError('Baron VS command failed')
        click(('key','ALT SEL'))
        if [p for p in drain() if p.startswith((b'CMND',b'DREF'))]!=[command_packet('altitude_arm')]:
            raise RuntimeError('Baron CAPT ALT command failed')
        if panel.face.modes['ALT SEL']!=0: raise RuntimeError('Altitude arm annunciated before native confirmation')
        values.update(alt=1,ap_bits=4|16|32,vs=2);feed();drain()
        if panel.face.modes['ALT SEL']!=1: raise RuntimeError('Native altitude arm not annunciated')
        values.update(alt=0,ap_bits=128|4,vs=0);feed();drain()
        def expect_selected(k,target):
            packets=[]
            deadline=time.monotonic()+.4
            while time.monotonic()<deadline:
                packets.extend(p for p in drain() if p.startswith((b'CMND',b'DREF')))
                if packets: break
                time.sleep(.01)
            expected=struct.pack('<5sf500s',b'DREF\0',target,REFS[k].encode())
            if packets!=[expected]: raise RuntimeError(f'Expected exactly one {k} selector write for {target}')
        click(('knob','ALT'))
        expect_selected('ALT',470)
        if panel.face.canvas.itemcget(panel.face.texts['sel:ALT'][0],'text')!='370':
            raise RuntimeError('Altitude readout changed before simulator acknowledgement')
        # Simulator-authoritative readback, not optimistic local update.
        values['ALT']=470;feed();drain()
        if panel.face.canvas.itemcget(panel.face.texts['sel:ALT'][0],'text')!='470':
            raise RuntimeError('Altitude readback did not update')
        assert not panel.dial_pending
        values.update(HDG=358,ALT=2500);feed();drain()
        def wheel_at(k,outer=False,shift=False,down=False):
            _,cx,cy,r=panel.face.knob_parts[k]
            x=round(cx*panel.face.sx+(r*.78*min(panel.face.sx,panel.face.sy) if outer else 0))
            y=round(cy*panel.face.sy)
            if IS_LINUX:
                event=('<Shift-Button-' if shift else '<Button-')+('5' if down else '4')+'>'
                panel.face.canvas.event_generate(event,x=x,y=y)
            else:
                panel.face.canvas.event_generate('<Shift-MouseWheel>' if shift else '<MouseWheel>',x=x,y=y,delta=-120 if down else 120)
            panel.root.update()
        def expect_dial(command,count):
            packets=[]
            deadline=time.monotonic()+.4
            while time.monotonic()<deadline:
                packets.extend(p for p in drain() if p.startswith((b'CMND',b'DREF')))
                if len(packets)>=count: break
                time.sleep(.01)
            if packets!=[command_packet(command)]*count:
                raise RuntimeError(f'Concentric encoder {command}: expected {count}, got {len(packets)}')
        wheel_at('HDG');expect_selected('HDG',359)
        wheel_at('HDG',outer=True);expect_selected('HDG',4)
        wheel_at('HDG',shift=True,down=True);expect_selected('HDG',359)
        values['HDG']=359;feed();drain()
        wheel_at('ALT');expect_selected('ALT',2600)
        wheel_at('ALT',outer=True);expect_selected('ALT',3600)
        if displayed('sel:ALT')!='2500': raise RuntimeError('Unconfirmed selected altitude shown')
        values['ALT']=3600;feed();drain()
        x,y=center(('knob','ALT'))
        right=2 if panel.root.tk.call('tk','windowingsystem')=='aqua' else 3
        panel.face.canvas.event_generate(f'<Button-{right}>',x=x,y=y)
        no_writes()
        wheel_at('ALT',down=True);expect_selected('ALT',2600)
        panel.face.canvas.event_generate(f'<ButtonRelease-{right}>',x=x,y=y)
        no_writes()
        wheel_at('ALT');expect_selected('ALT',2700)
        panel.face.canvas.event_generate(f'<Button-{right}>',x=x,y=y)
        panel.face.canvas.event_generate(f'<ButtonRelease-{right}>',x=x,y=y)
        expect_selected('ALT',2600)
        values['ALT']=2600;feed();drain()
        wheel_at('HDG',outer=True);expect_selected('HDG',4)
        # Simulate an aircraft that ignores the selector write.
        time.sleep(.8);feed();no_writes()
        if 'HDG' not in panel.dial_failed or displayed('sel:HDG')!='359':
            raise RuntimeError('Missing selector acknowledgement not detected')
        wheel_at('VS',outer=True);expect_dial('vertical_speed_up',5)
        wheel_at('CRS',outer=True);expect_dial('sim/radios/obs1_up',5)
        values['single_axis']=1;feed();drain()
        wheel_at('ALT',outer=True);no_writes()
        click(('knob','ALT'));click(('key','ALT SEL'));click(('key','VS'));no_writes()
        if panel.enqueue(('cmd','altitude_up')):
            raise RuntimeError('Confirmed single-axis AP allowed altitude change')
        # Switching simulator endpoints invalidates the old state before any command.
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as peer:
            peer.bind(('127.0.0.1',0))
            old_socket=panel.sock
            panel.change_target(peer.getsockname())
            if old_socket.fileno()!=-1 or panel.ready or panel.target!=peer.getsockname() or panel.enqueue(('cmd','NAV')):
                raise RuntimeError('UDP endpoint switch failed or allowed stale commands')
        logger.info('PASS: bundled native window, AppKit, adaptive profiles, UDP endpoint switch, FMA ILS and signal loss, native NAV/APPR/CDI interlock, NL lighting, concentric rotary gestures, and WAV; accessory=%s',panel.mac_accessory)
        (Path(folder)/'smoke-passed').write_text('OK',encoding='utf-8')
    except Exception:
        logger.exception('Native smoke check failed')
        raise
    finally:
        if panel is not None: panel.close()
        server.close()

if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1]=='--fma-self-test':
        fma_self_test()
    elif len(sys.argv)==3 and sys.argv[1]=='--native-smoke-test':
        native_smoke_test(sys.argv[2])
    else:
        setup_log()
        try:
            Panel().root.mainloop()
        except Exception:
            logger.exception('Fatal application startup/runtime error')
            raise

