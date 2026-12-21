"""Universal GA autopilot panel V2.8.2 — X-Plane 12.4, Windows/macOS/Linux, simulation only."""
import tkinter as tk
from tkinter import ttk, font as tkfont
import math
try:
    import winsound
except ImportError:
    winsound=None
import socket, struct, json, time
import subprocess, sys, os, tempfile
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
 ('HDG','heading','heading'),('NAV','NAV','nav'),('APPR','approach','approach'),('B/C','back_course','bc'),('CLIMB','climb',None),
 ('ALT','altitude_hold','alt'),('ALT SEL','altitude_arm','alt_arm'),('VS','vertical_speed_pre_sel','vs'),('IAS','level_change','ias'),('DSC','descend',None),
 ('½ BANK','bank_limit_toggle','half'),('▲ UP','nose_up',None),('▼ DN','nose_down',None)]
STEPS={'IAS':(1,10,0,350),'HDG':(1,10,0,359),'ALT':(100,1000,-1000,40000),'VS':(100,500,-6000,6000)}
DIAL_COMMANDS={'IAS':'airspeed','HDG':'heading','ALT':'altitude','VS':'vertical_speed'}
CONFIG=Path.home()/'.c90_autopilot.json'
PROFILE=Path.home()/'.universal_ga_profiles.json'
COLORS={'IAS':'#55d8ff','HDG':'#e5b5ff','ALT':'#ffd166','VS':'#7ce8b1','qnh':'#ffb987','actual_ias':'#55d8ff','actual_hdg':'#e5b5ff','actual_alt':'#ffd166'}

# Native UDP packet formats validated in C90_UDP_Heading_Test.py.
REFS.pop('aircraft'); REFS.pop('bank_values')
REFS.update({f'icao{i}':f'sim/aircraft/view/acf_ICAO[{i}]' for i in range(4)})
REFS.update({f'bank{i}':AP+f'bank_angles_values[{i}]' for i in range(6)})
IDS = dict(enumerate(REFS, 1))
REQUIRED = set(REFS) - {f'bank{i}' for i in range(6)}

OPTIONAL = {'gs':AP+'glideslope_status', 'servos':AP+'servos_on',
 'ap_bits':'sim/cockpit/autopilot/autopilot_state',
 'source':'sim/cockpit2/radios/actuators/HSI_source_select_pilot',
 'gs1_flag':'sim/cockpit2/radios/indicators/nav1_flag_glideslope_mech',
 'gs2_flag':'sim/cockpit2/radios/indicators/nav2_flag_glideslope_mech',
 'gps_vertical':'sim/cockpit/radios/gps_has_glideslope'}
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

def save_geometry(path, geometry):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                        dir=path.parent, prefix=path.name+'.',
                                        delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({'geometry':geometry}, stream)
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
LAMPS = ('FD','NAV','ARM','ALT','AP','HDG','APPR','CPLD','GS','GA')
def annunciators(v):
    def active(k, target=2):
        return None if k not in v else v[k]==target
    def bit(mask):
        return None if 'ap_bits' not in v else bool(int(v['ap_bits']) & mask)
    return {'FD':active('fd',1),'NAV':active('nav',2),
            'ARM':active('nav',1),'ALT':active('alt'), 'AP':active('servos',1),
            'HDG':active('heading'),'APPR':None if 'approach' not in v else v['approach'] in (1,2),
            'CPLD':active('nav'),'GS':active('gs'),'GA':bit(32768|65536)}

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

# The native Aqua button renderer ignores custom backgrounds on macOS.
# Clam is a Tk-drawn theme and honours the same palette on every platform.
BUTTON_STYLES = {
    'GAInactive.TButton': ('#253348', '#eeeeee', '#354761', '#1c2839'),
    'GAArmed.TButton':    ('#59401d', '#ffd17b', '#705124', '#493418'),
    'GAActive.TButton':   ('#174c36', '#9af5b4', '#225e43', '#103c2a'),
    'GADisabled.TButton': ('#253348', '#a8b5c4', '#253348', '#253348'),
}

def configure_button_styles(root, ui_family):
    style = ttk.Style(root)
    style.theme_use('clam')
    for name, (bg, fg, hover, pressed) in BUTTON_STYLES.items():
        style.configure(name, background=bg, foreground=fg,
                        bordercolor='#64748b', lightcolor=bg, darkcolor=bg,
                        focuscolor='#c3d4e8', font=(ui_family, 11, 'bold'),
                        padding=(4, 2), relief='flat', anchor='center')
        style.map(name,
                  background=[('disabled', '#253348'), ('pressed', pressed), ('active', hover)],
                  foreground=[('disabled', '#a8b5c4'), ('pressed', fg), ('active', fg)],
                  bordercolor=[('focus', '#c3d4e8'), ('active', '#9aacc1')],
                  lightcolor=[('disabled', '#253348'), ('pressed', pressed), ('active', hover)],
                  darkcolor=[('disabled', '#253348'), ('pressed', pressed), ('active', hover)])
    return style

def autopilot_button_style(ready, mode):
    if not ready:
        return 'GADisabled.TButton'
    return {2: 'GAActive.TButton', 1: 'GAArmed.TButton'}.get(mode, 'GAInactive.TButton')

class Panel:
    def __init__(self):
        self.root=tk.Tk(); self.root.title('Universal GA Autopilot • V2.8.2 UDP'); self.root.configure(bg='#101722'); self.root.attributes('-topmost',True)
        self.ui_family='Segoe UI' if sys.platform.startswith('win') else tkfont.nametofont('TkDefaultFont', root=self.root).actual('family')
        self.numeric_family='Consolas' if sys.platform.startswith('win') else tkfont.nametofont('TkFixedFont', root=self.root).actual('family')
        self.button_style=configure_button_styles(self.root, self.ui_family)
        self.root.geometry('650x560'); self.root.minsize(620,500)
        geometry=read_json_object(CONFIG).get('geometry')
        if isinstance(geometry,str):
            try: self.root.geometry(geometry)
            except (tk.TclError, ValueError): pass
        self.ready=False; self.allowed=False
        self.baro_pending=None
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1',0)); self.sock.setblocking(False)
        self.received={}; self.last_sub=-10.; self.last_render=0.
        self.labels={}; self.actual_labels={}; self.buttons={}; self.values={}; self.dial_frames={}; self.knobs={}; self.wheel_remainder={}
        self.status=tk.Label(self.root,text='Connecting to X-Plane…',bg='#101722',fg='#e4bd70',font=(self.ui_family,10)); self.status.pack(fill='x',pady=5)
        lamps=tk.Frame(self.root,bg='#141414'); lamps.pack(fill='x',padx=8,pady=4)
        self.lamps={}
        for i,name in enumerate(LAMPS):
            lamps.columnconfigure(i%5,weight=1,uniform='lamp')
            l=tk.Label(lamps,text=name,bg='#141414',fg='#a8b5c4',font=(self.ui_family,11,'bold'))
            l.grid(row=i//5,column=i%5,sticky='ew',pady=4); self.lamps[name]=l
        self.nav_info=tk.Label(self.root,bg='#101722',fg='#65d5ed',font=(self.ui_family,10))
        self.nav_info.pack(fill='x',pady=3)
        self._horn_process=None; self._horn_wav=gear_sound_path(); self.horn_on=False; self.test_until=0; self.sound_enabled=tk.BooleanVar(value=True)
        actual=tk.Frame(self.root,bg='#101722'); actual.pack(fill='x',padx=8,pady=(0,6))
        for i,(k,(caption,_)) in enumerate(ACTUAL.items()):
            actual.columnconfigure(i,weight=1,uniform='actual')
            f=tk.Frame(actual,bg='#1b2636'); f.grid(row=0,column=i,sticky='nsew',padx=3)
            tk.Label(f,text=caption,bg='#1b2636',fg='#aeb8b2',font=(self.ui_family,9)).pack(pady=(3,0))
            l=tk.Label(f,text='---',bg='#1b2636',fg=COLORS[k],font=(self.numeric_family,18,'bold')); l.pack(pady=(0,3)); self.actual_labels[k]=l
            if k=='qnh':
                self.dial_frames[f]='qnh'
                for widget in (f,*f.winfo_children()):
                    widget.configure(cursor='hand2')
                    widget.bind('<Button-1>',lambda e:self.nudge('qnh',1,bool(e.state&1)))
                    widget.bind('<Button-3>',lambda e:self.nudge('qnh',-1,bool(e.state&1)))
                    if IS_MAC:
                        widget.bind('<Control-Button-1>',lambda e:self.nudge('qnh',-1,bool(e.state&1)))
                        widget.bind('<Button-2>',lambda e:self.nudge('qnh',-1,bool(e.state&1)))
                        widget.bind('<Shift-Button-2>',lambda e:self.set_baro(29.92*33.8638866667))
                        widget.bind('<Shift-Button-3>',lambda e:self.set_baro(29.92*33.8638866667))
                    else:
                        widget.bind('<Button-2>',lambda e:self.set_baro(29.92*33.8638866667))
        displays=tk.Frame(self.root,bg='#101722'); displays.pack(fill='both',expand=True,padx=8)
        for i,k in enumerate(STEPS):
            displays.columnconfigure(i,weight=1,uniform='d'); f=tk.Frame(displays,bg='#1b2636'); f.grid(row=0,column=i,sticky='nsew',padx=3)
            tk.Label(f,text='SEL '+k,bg='#1b2636',fg='#aeb8b2',font=(self.ui_family,10)).pack(); l=tk.Label(f,text='---',bg='#1b2636',fg=COLORS[k],font=(self.numeric_family,22,'bold')); l.pack(); self.labels[k]=l
            knob=tk.Canvas(f,width=48,height=48,bg='#1b2636',highlightthickness=0); knob.pack(); knob.create_oval(4,4,44,44,fill='#303437',outline='#888',width=2); knob.create_line(24,8,24,18,fill=COLORS[k],width=3)
            self.dial_frames[f]=k; self.knobs[k]=knob
            knob.bind('<Button-1>',lambda e,k=k:self.nudge(k,1,bool(e.state&1)))
            knob.bind('<Button-3>',lambda e,k=k:self.nudge(k,-1,bool(e.state&1)))
            if IS_MAC:
                knob.bind('<Button-2>',lambda e,k=k:self.nudge(k,-1,bool(e.state&1)))
                knob.bind('<Control-Button-1>',lambda e,k=k:self.nudge(k,-1,bool(e.state&1)))
        self.root.bind_all('<MouseWheel>',self.adjust)
        self.root.bind_all('<Shift-MouseWheel>',self.adjust)
        if IS_LINUX:
            self.root.bind_all('<Button-4>', self.linux_wheel)
            self.root.bind_all('<Button-5>', self.linux_wheel)
            self.root.bind_all('<Shift-Button-4>', self.linux_wheel)
            self.root.bind_all('<Shift-Button-5>', self.linux_wheel)
        for group in (BUTTONS[:3],BUTTONS[3:8],BUTTONS[8:13],BUTTONS[13:]):
            row=tk.Frame(self.root,bg='#101722'); row.pack(fill='both',expand=True,padx=8,pady=3)
            for i,(label,command,state) in enumerate(group):
                row.columnconfigure(i,weight=1,uniform='b')
                b=ttk.Button(row,text=label,style='GADisabled.TButton',width=0,
                             command=lambda c=command:self.enqueue(('cmd',c)),state='disabled')
                b.grid(row=0,column=i,sticky='nsew',padx=3)
                self.buttons[label]=(b,state)
        tk.Label(self.root,text='Wheel / Shift: fine / coarse • BARO '+('Shift + secondary click: STD' if IS_MAC else 'middle click: STD'),bg='#101722',fg='#aab0b0',font=(self.ui_family,9)).pack(pady=4)
        gear_row=tk.Frame(self.root,bg='#101722')
        gear_row.pack(side='bottom',fill='x',padx=8,pady=(2,8))
        self.gear_status=tk.Label(gear_row,text='GEAR WARNING',bg='#101722',fg='#dddddd',font=(self.ui_family,12,'bold'))
        self.gear_status.pack(side='left',padx=8)
        self.gear_lights=tk.Canvas(gear_row,width=108,height=30,bg='#101722',highlightthickness=0)
        self.gear_lights.pack(side='right',padx=8)
        self.gear_dots=[self.gear_lights.create_oval(x-11,4,x+11,26,fill='#555555',outline='#777777') for x in (15,54,93)]
        self.gear_status.bind('<Button-1>',lambda e:self.test_horn())
        self.root.protocol('WM_DELETE_WINDOW',self.close); self.poll()
    def test_horn(self):
        self.test_until=time.monotonic()+2
    def update_gear(self,v,icao):
        profile=GEAR_PROFILES.get(icao)
        test=time.monotonic()<self.test_until
        warning,reasons=gear_warning(v,profile,test)
        for i,dot in enumerate(self.gear_dots):
            ratio=v.get(f'gear{i}')
            color='#555555' if ratio is None else '#24d65a' if ratio>=0.99 else '#ed2929'
            self.gear_lights.itemconfigure(dot,fill=color)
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
        if item[0] != 'cmd' or item[1] not in {c for _,c,_ in BUTTONS} | {d+suffix for d in DIAL_COMMANDS.values() for suffix in ('_up','_down')}: return
        if self.ready and self.allowed:
            try: self.sock.sendto(command_packet(item[1]),TARGET)
            except OSError: self.ready=False
    def linux_wheel(self,e):
        e.delta = 120 if e.num == 4 else -120
        return self.adjust(e)
    def adjust(self,e):
        w=self.root.winfo_containing(e.x_root,e.y_root)
        while w is not None and w not in self.dial_frames:
            w=getattr(w,'master',None)
        if w is None or not self.ready: return
        k=self.dial_frames[w]; coarse=bool(e.state&1); key=(k,coarse)
        delta=(120 if e.delta>0 else -120) if IS_MAC and 0<abs(e.delta)<120 else e.delta
        total=self.wheel_remainder.get(key,0)+delta
        steps=int(total/120)
        self.wheel_remainder[key]=total-steps*120
        if steps: self.nudge(k,steps,coarse)
        return 'break'
    def set_baro(self,hpa):
        if not self.ready or not self.allowed: return
        hpa=max(800,min(1100,hpa))
        packet=struct.pack('<5sf500s',b'DREF\0',hpa/33.8638866667,REFS['qnh'].encode())
        try:
            self.sock.sendto(packet,TARGET)
            self.baro_pending=(hpa,time.monotonic())
        except OSError:
            self.ready=False; self.baro_pending=None
    def nudge(self,k,steps,coarse):
        if not self.ready or not self.allowed: return
        if k=='qnh':
            current=self.values[k]*33.8638866667
            if self.baro_pending and time.monotonic()-self.baro_pending[1]<0.5:
                current=self.baro_pending[0]
            self.set_baro(round(current)+steps*(10 if coarse else 1))
            return
        amount=steps*(STEPS[k][1]//STEPS[k][0] if coarse else 1)
        command=DIAL_COMMANDS[k]+('_up' if amount>0 else '_down')
        for _ in range(min(abs(amount),40)):
            self.enqueue(('cmd',command))
    def poll(self):
        now=time.monotonic()
        try:
            for _ in range(200):
                try: data,addr=self.sock.recvfrom(65535)
                except BlockingIOError: break
                if addr[0]!=TARGET[0] or data[:4]!=b'RREF': continue
                for offset in range(5,len(data)-7,8):
                    idx,value=struct.unpack_from('<if',data,offset)
                    if idx in IDS and math.isfinite(value):
                        key=IDS[idx]; self.values[key]=value; self.received[key]=now
                        if key=='qnh' and self.baro_pending and abs(value*33.8638866667-self.baro_pending[0])<0.15:
                            self.baro_pending=None
            fresh=all(now-self.received.get(k,-100)<3 for k in REQUIRED)
            if (not fresh or any(now-self.received.get(k,-100)>=3 for k in OPTIONAL)) and now-self.last_sub>=2:
                for idx,key in IDS.items():
                    self.sock.sendto(subscription(idx,2 if key.startswith('icao') or key.startswith('bank') else 10),TARGET)
                self.last_sub=now
            icao=''.join(chr(int(self.values.get(f'icao{i}',0))) for i in range(4) if 32<=self.values.get(f'icao{i}',0)<127)
            self.allowed=fresh and bool(icao)
            self.ready=self.allowed
            if not self.ready: self.baro_pending=None
            if now-self.last_render>=.1:
                v={k:val for k,val in self.values.items() if now-self.received.get(k,-100)<3}
                v['bank_values']=[v.get(f'bank{i}',0) for i in range(6)]
                msg=f'{icao} • UDP connected' if self.allowed else ('Waiting for aircraft identification…' if fresh else 'Waiting for UDP telemetry…')
                self.render((self.allowed,msg,v)); self.last_render=now
        except OSError as e:
            self.allowed=False; self.render((False,'UDP: '+str(e)[:70],{}))
        self.root.after(25,self.poll)
    def render(self,event):
        if event:
            self.ready,msg,v=event; self.status.config(text=msg,fg='#78dca2' if self.ready else '#e4bd70')
            for k,l in self.labels.items():l.config(text=(f'{round(v[k]):+d}' if k=='VS' else f'{round(v[k]):03d}' if k=='HDG' else str(round(v[k]))) if self.ready else '---')
            if self.ready:
                for k,knob in self.knobs.items():
                    angle=math.radians(v[k]/STEPS[k][0]*15)
                    knob.coords(2,24+16*math.sin(angle),24-16*math.cos(angle),24+6*math.sin(angle),24-6*math.cos(angle))
            for k,l in self.actual_labels.items():
                if not self.ready: text='---'
                elif k=='qnh': text=f'{v[k]*33.8638866667:.0f}\n{v[k]:.2f} inHg'
                elif k=='actual_hdg': text=f'{round(v[k])%360:03d}'
                else: text=str(round(v[k]))
                l.config(text=text)
            icao=''.join(chr(int(v.get(f'icao{i}',0))) for i in range(4) if 32<=v.get(f'icao{i}',0)<127)
            self.update_gear(v if self.ready else {},icao)
            profile=PROFILES.get(icao,{})
            lamps=annunciators(v if self.ready else {})
            for name in ('CPLD','ARM'):
                key=f'profile:{icao}:{name}'
                if name in profile.get('refs',{}):
                    lamps[name]=None if key not in v else v[key]==profile.get('active',{}).get(name,1)
            mode_value=v.get(f'profile:{icao}:gps_mode')
            mode=profile.get('gps_modes',{}).get(str(int(mode_value)), 'UNKNOWN') if mode_value is not None else 'UNKNOWN'
            for name,on in lamps.items():
                self.lamps[name].config(text=name if on is not None else name+' ?',fg='#ffcf54' if on else '#a8b5c4' if on is False else '#a5b9d6')
            src={0:'VLOC 1',1:'VLOC 2',2:'GPS'}.get(v.get('source'),'UNKNOWN') if self.ready else 'UNKNOWN'
            flag=v.get({'VLOC 1':'gs1_flag','VLOC 2':'gs2_flag'}.get(src,''))
            signal='VALID' if flag==0 else 'NO SIGNAL' if flag==1 else 'UNKNOWN'
            gs={0:'OFF',1:'ARMED',2:'CAPTURED'}.get(v.get('gs'),'UNKNOWN') if self.ready else 'UNKNOWN'
            gps={0:'NO',1:'YES'}.get(v.get('gps_vertical'),'UNKNOWN') if self.ready else 'UNKNOWN'
            self.nav_info.config(text=f"{src} | Radio GS: {signal} | GS/GP: {gs}\nGPS vertical: {gps} | GPS mode: {mode} | {'PROFILE' if profile else 'GENERIC'}")
            for label,(b,state) in self.buttons.items():
                n=v.get(state,0)
                if state=='alt_arm':n=1 if v.get('alt')==1 else 0
                if state=='alt':n=2 if n==2 else 0
                if state=='ap':n=2 if v.get('servos')==1 else 0
                if state in ('fd','yaw'):n=2 if n else 0
                if state=='half' and self.ready:
                    angles=v['bank_values']; idx=int(v['bank'])-1; n=2 if 0<=idx<len(angles) and 0<angles[idx]<=max(angles)/2 else 0
                new_style=autopilot_button_style(self.ready,n)
                if b.cget('style')!=new_style:
                    b.configure(style=new_style)
                b.state(['!disabled'] if self.ready else ['disabled'])
    def close(self):
        if IS_MAC: self._stop_mac_horn()
        elif winsound and self.horn_on: winsound.PlaySound(None,0)
        for idx in IDS:
            try: self.sock.sendto(subscription(idx,0),TARGET)
            except OSError: pass
        self.sock.close()
        save_geometry(CONFIG,self.root.geometry())
        self.root.destroy()

if __name__=='__main__':Panel().root.mainloop()
