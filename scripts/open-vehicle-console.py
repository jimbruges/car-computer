#!/usr/bin/env python3
"""Open the independent App Lab UI over LIVI's Wayland compositor."""
import os
import argparse
import sys
from pathlib import Path
import socket
import stat
import fcntl
import json
import re
import threading
from urllib.parse import urlparse
from console_health import console_ready
from livi_ipc import open_page

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--snapshot", type=Path, help="capture this app's web view after loading")
parser.add_argument('--touch-check-slot', help='limit the native touch check to one reading slot')
parser.add_argument('--check-native-touch-holds', action='store_true', help='check every readout using real Goodix events through Wayland/WebKit, without changing settings')
parser.add_argument('--check-projection-touch', action='store_true', help='send one bounded Goodix drag through Navigation and verify the native bridge delivers down/move/up')
parser.add_argument('--check-projection-alpha', type=Path, help='capture and check a transparent video aperture without sending any projection commands')
parser.add_argument('--snapshot-loading', type=Path, help='capture the native window before its first page load, then exit')
parser.add_argument('--reading-picker', action='store_true', help='show the first Vehicle/Race instrument replacement popup in a snapshot')
parser.add_argument("--page", choices=("vehicle", "race", "diagnostics", "recordings", "navigation", "settings"), default="vehicle")
parser.add_argument('--race-tab', choices=('monitor','motion','timing','laps'), default='monitor')
parser.add_argument("--setting", choices=("obd", "audio", "sensor", "vehicle", "appearance", "race"), default="obd", help="settings category to capture")
parser.add_argument('--settings-scroll', type=int, default=0, help='scroll Settings by this many pixels for a screenshot')
parser.add_argument("--check-stability", action="store_true", help="exercise real navigation clicks across asynchronous renders for 30 seconds")
parser.add_argument("--check-ui", action="store_true", help="exercise page/theme controls and exit after checking the live UI")
parser.add_argument('--check-ui-theme', choices=('renaultsport','renault-lcd','renault-night','arduino','rally','ice','dark','light'), help='limit layout stress checks to one theme for diagnosis')
parser.add_argument('--check-reading-edit', action='store_true', help='test three-second holds and real per-panel saves, then restore original overrides')
parser.add_argument("--check-return", action="store_true", help="also verify the Return to LIVI button closes this window")
parser.add_argument("--check-recovery", action="store_true", help="verify native recovery/exit after an externally induced backend outage")
parser.add_argument("--theme", choices=("renaultsport", "renault-lcd", "renault-night", "arduino", "rally", "ice", "dark", "light"), help="select colours for this window without changing the saved preference")
parser.add_argument("--check-download", action="store_true", help="verify the first recorded session downloads as CSV")
parser.add_argument('--check-obd-export', action='store_true', help='verify native capability JSON download and retained evidence')
args = parser.parse_args()

# WebAudio button sounds create a stopped MPRIS player. BlueZ initially assigns
# receivers the first exported player, so keep the Console on its own session bus.
# Wayland, PipeWire and the app's Unix/HTTP connections still use XDG_RUNTIME_DIR.
if os.environ.get('UNOQ_CONSOLE_PRIVATE_BUS') != '1':
    os.execvpe('dbus-run-session',
              ['dbus-run-session', '--', sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
              {**os.environ, 'UNOQ_CONSOLE_PRIVATE_BUS': '1'})

runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
os.environ["XDG_RUNTIME_DIR"] = str(runtime)
os.environ["GDK_BACKEND"] = "wayland"
instance = (runtime / "unoq-vehicle-console.lock").open("w")
try:
    fcntl.flock(instance, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit("Vehicle Console is already open")
os.environ.setdefault("FD_MESA_DEBUG", "noubwc,notile")
if not os.environ.get("WAYLAND_DISPLAY"):
    sockets = [p for p in runtime.glob("wayland-*") if stat.S_ISSOCK(p.stat().st_mode)]
    if len(sockets) != 1:
        raise SystemExit("Set WAYLAND_DISPLAY to LIVI's socket before opening the console")
    os.environ["WAYLAND_DISPLAY"] = sockets[0].name
if not console_ready():
    raise SystemExit("Vehicle Console endpoint is unavailable; staying in LIVI")

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2, GLib, Gdk

window = Gtk.Window(title="Vehicle Console")
window.set_default_size(1280, 800)
window.set_name('vehicle-console-window')
visual=window.get_screen().get_rgba_visual()
if visual:window.set_visual(visual)
window.set_decorated(False)
health_stop = threading.Event()
def destroyed(*_):
    health_stop.set()
    if 'projection_view' in globals():projection_view.close()
    if 'touch_probe' in globals():touch_probe.close()
    Gtk.main_quit()
window.connect("destroy", destroyed)
result_code = 0
returned_to_livi = False
manager = WebKit2.UserContentManager()
manager.register_script_message_handler("vehicleWindow")
manager.register_script_message_handler("vehicleError")
manager.register_script_message_handler('vehicleReadingCheck')
manager.register_script_message_handler('vehicleProjection')
manager.add_script(WebKit2.UserScript.new("window.addEventListener('error',()=>window.webkit.messageHandlers.vehicleError.postMessage('JavaScript error'));", WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserScriptInjectionTime.START, None, None))
def return_to_livi(*_, resume_projection=True):
    global returned_to_livi
    returned_to_livi = True
    # Native exit is independent of the App Lab backend and its host socket.
    def leave():
        projection_view.close()
        if resume_projection:
            try:
                open_page("projection")
            except (OSError, ValueError):
                pass
        GLib.idle_add(window.destroy)
    threading.Thread(target=leave, daemon=True).start()
manager.connect("script-message-received::vehicleWindow", return_to_livi)
view = WebKit2.WebView.new_with_user_content_manager(manager)
loading_background = Gdk.RGBA()
loading_background.parse('#000000')
# WebKit defaults to opaque white before the document's CSS has arrived.
view.set_background_color(loading_background)
stack = Gtk.Stack()
stack.set_name("vehicle-console-shell")
stack.add_named(view, "console")
recovery = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
recovery.set_name("vehicle-recovery")
css = Gtk.CssProvider()
css.load_from_data(b"#vehicle-console-shell {background-color:#000000;} #vehicle-recovery {color:#ffb047;} #vehicle-recovery button {color:#ffb047; background-image:none; background-color:#211306; border:1px solid #794918; border-radius:0; padding:12px;}")
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
recovery.set_halign(Gtk.Align.CENTER)
recovery.set_valign(Gtk.Align.CENTER)
title = Gtk.Label(label="Vehicle Console is reconnecting")
title.set_markup('<span size="xx-large">Vehicle Console is reconnecting</span>')
recovery.pack_start(title, False, False, 0)
recovery.pack_start(Gtk.Label(label="The App Lab endpoint is unavailable. You can return to LIVI at any time."), False, False, 0)
native_return = Gtk.Button(label="Return to LIVI")
native_return.set_size_request(240, 64)
native_return.connect("clicked", return_to_livi)
recovery.pack_start(native_return, False, False, 0)
retry = Gtk.Button(label="Retry console")
retry.set_size_request(240, 64)
recovery.pack_start(retry, False, False, 0)
stack.add_named(recovery, "recovery")
web_failed = False
def web_failure(*_):
    global web_failed
    web_failed = True
    if 'projection_view' in globals():projection_view.submit({'op':'stop'})
    stack.set_visible_child_name("recovery")
    return True  # Suppress WebKit's error page, which has no exit control.
view.connect("load-failed", web_failure)
def renderer_failed(webview, reason):
    print(f"Vehicle Console renderer terminated: {reason.value_nick}", flush=True)
    web_failure()
def javascript_error(*_):
    global result_code
    print("Vehicle Console JavaScript error", flush=True)
    if args.check_ui or args.check_stability or args.check_obd_export:
        result_code = 1
    web_failure()
manager.connect("script-message-received::vehicleError", javascript_error)
view.connect("web-process-terminated", renderer_failed)
from projection_view import ProjectionView
def projection_changed(result):
    def update():
        if health_stop.is_set():return False
        if result.get('exited') is True:
            return_to_livi(resume_projection=False)
            return False
        active=result.get('ok') is True
        background=Gdk.RGBA();background.parse('rgba(0,0,0,0)' if active else '#000000')
        view.set_background_color(background)
        shell=stack.get_style_context()
        if active:
            shell.add_class('projection-active');window.get_style_context().add_class('projection-active')
        else:
            shell.remove_class('projection-active');window.get_style_context().remove_class('projection-active')
        source="if(typeof projectionStatus==='function')projectionStatus("+json.dumps(result,allow_nan=False)+");"
        view.evaluate_javascript(source,-1,None,None,None,None,None)
        return False
    GLib.idle_add(update)
projection_css=Gtk.CssProvider();projection_css.load_from_data(b'#vehicle-console-window {background-color:#000000;} #vehicle-console-window.projection-active, #vehicle-console-shell.projection-active {background-color:transparent;}')
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),projection_css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+1)
projection_view=ProjectionView(runtime,projection_changed)
def projection_message(manager,result):
    try:projection_view.submit(json.loads(result.get_js_value().to_string()))
    except (ValueError,TypeError,KeyError):projection_changed({'ok':False})
manager.connect('script-message-received::vehicleProjection',projection_message)
def health_changed(ready):
    global web_failed
    if health_stop.is_set():
        return False
    retry.set_sensitive(ready)
    if not ready:
        projection_view.submit({'op':'stop'})
        web_failed = True
        stack.set_visible_child_name("recovery")
    elif web_failed:
        web_failed = False
        view.load_uri("http://127.0.0.1:7000")
        stack.set_visible_child_name("console")
    return False
def retry_console(*_):
    retry.set_sensitive(False)
    threading.Thread(target=lambda: GLib.idle_add(health_changed, console_ready()), daemon=True).start()
retry.connect("clicked", retry_console)
def check_health():
    while not health_stop.wait(2):
        GLib.idle_add(health_changed, console_ready(timeout=1))
threading.Thread(target=check_health, daemon=True, name="vehicle-window-health").start()
def key_pressed(widget, event):
    if event.keyval == Gdk.KEY_Escape:
        return_to_livi()
        return True
    return False
window.connect("key-press-event", key_pressed)
def download_started(context, download):
    uri = urlparse(download.get_request().get_uri())
    match = re.fullmatch(r"/api/(recordings|vehicle-recordings)/([0-9a-f]{32})\.csv", uri.path)
    capability_export = uri.path == '/api/obd-capabilities.json'
    if uri.scheme != 'http' or uri.hostname != "127.0.0.1" or uri.port != 7000 or not (match or capability_export):
        download.cancel()
        return
    if capability_export:
        filename = 'obd-capabilities.json'
    else:
        kind = 'vehicle' if match[1] == 'vehicle-recordings' else 'motion'
        filename = f"{kind}-{match[2]}.csv"
    destination = Path.home() / "Downloads/VehicleConsole" / filename
    destination.parent.mkdir(parents=True, exist_ok=True)
    def decide(item, suggested):
        item.set_allow_overwrite(True)
        item.set_destination(destination.as_uri())
        return True
    def finished(item):
        global result_code
        print(f"Saved download: {destination}", flush=True)
        view.evaluate_javascript("toast(" + json.dumps(f"Saved to {destination}") + ")", -1, None, None, None, None, None, None)
        if args.check_obd_export and capability_export:
            try:
                from urllib.request import urlopen
                evidence = json.loads(destination.read_text())
                with urlopen('http://127.0.0.1:7000/api/obd-capabilities.json', timeout=3) as response:
                    expected = json.load(response)
                # Compare retained capabilities, not an export timestamp that
                # can advance between the browser and verification requests.
                checks = {'savedJson': isinstance(evidence, dict),
                          'retainedProfile': isinstance(evidence.get('profile'), dict) and evidence['profile'] == expected.get('profile'),
                          'rawEvidence': evidence.get('raw_pids') == expected.get('raw_pids'),
                          'schema': evidence.get('schema') == 1}
                print(json.dumps(checks), flush=True)
                if not all(checks.values()): result_code = 1
            except (OSError, ValueError) as error:
                result_code = 1
                print(f'Capability export check failed: {error}', flush=True)
        if args.check_download or args.check_obd_export:
            finish_check()
    def failed(item, error):
        global result_code
        print(f"Download failed: {error}")
        if args.check_download or args.check_obd_export:
            result_code = 1
            window.destroy()
    download.connect("decide-destination", decide)
    download.connect("finished", finished)
    download.connect("failed", failed)
view.get_context().connect("download-started", download_started)
def finish_check():
    if args.check_return:
        view.evaluate_javascript("document.getElementById('return').click()", -1, None, None, None, None, None)
        def expired():
            global result_code
            result_code = 1
            print("Return to LIVI did not close the window")
            window.destroy()
            return False
        GLib.timeout_add_seconds(5, expired)
    else:
        window.destroy()

def check_reading_edits():
    def completed(manager, result):
        global result_code
        try:
            checks = json.loads(result.get_js_value().to_string())
            print(json.dumps(checks), flush=True)
            if not all(checks.values()):
                result_code = 1
        except Exception as error:
            print(f'Reading edit check failed: {error}', flush=True)
            result_code = 1
        finish_check()
    manager.connect('script-message-received::vehicleReadingCheck', completed)
    # This opt-in integration check edits real display settings only. It always
    # restores each original override; no vehicle measurements are injected.
    source = """void (async () => {
      const checks={},saved={...(state.data.readings.overrides||{})};
      const layoutKey=data=>JSON.stringify(['vehicle','race_instruments'].map(name=>[data[name].mode,data[name].configured,data[name].fields]));
      const layouts=layoutKey(state.data);
      const touched=new Set(),pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
      const waitFor=async test=>{for(let i=0;i<100;i++){if(test())return;await pause(100);}throw Error('Reading save timed out');};
      async function choose(entry,metric){
        touched.add(entry.slot);openSlotPicker(entry);
        document.querySelector(`[data-reading-option="${metric}"]`).click();await waitFor(()=>!readingSaving);
        if(!document.getElementById('reading-dialog').hidden)throw Error('Reading save did not close picker');
      }
      try{
        setPage('vehicle');renderReadings(state.data);
        const entry=readoutSlots.get(document.querySelector('#vehicle-cards .editable-reading').dataset.readingSlot),card=entry.card;
        const event=new Event('touchstart',{bubbles:true,cancelable:true});
        const point={identifier:82,clientX:100,clientY:200};
        Object.defineProperties(event,{touches:{value:[point]},changedTouches:{value:[point]}});card.dispatchEvent(event);
        await pause(2800);checks.realHoldBeforeThreeSeconds=document.getElementById('reading-dialog').hidden;
        await pause(400);checks.realHoldAfterThreeSeconds=!document.getElementById('reading-dialog').hidden;
        cancelReadingHold();closeReadingPicker();
        await choose(entry,'iatC');checks.vehicleSaved=state.data.readings.overrides[entry.slot]==='iatC';
        openSlotPicker(entry);document.querySelector('[data-reading-default]').click();await waitFor(()=>!readingSaving);
        checks.vehicleOriginalRestored=!state.data.readings.overrides[entry.slot]&&entry.title.textContent===entry.defaultTitle;
        for(const [page,tab,slot,metric] of [['race','monitor','race-instruments-0','batteryV'],['race','motion','forward','rpm'],
          ['race','timing','time-100','horizontalG'],['race','laps','lap-best','coolantC'],['diagnostics','codes','mil','speedKph'],
          ['navigation','','projection-rpm','lapCurrent']]){
          setPage(page);if(page==='race')setRaceTab(tab);if(page==='diagnostics')setDiagnosticTab(tab);
          await choose(readoutSlots.get(slot),metric);
          checks[`saved_${slot}`]=state.data.readings.overrides[slot]===metric;
          openSlotPicker(readoutSlots.get(slot));checks[`original_${slot}`]=!!document.querySelector('[data-reading-default]')&&!!document.querySelector(`[data-reading-option="${readoutSlots.get(slot).defaultMetric}"]`);closeReadingPicker();
        }
        const persisted=await (await fetch('/api/state')).json();
        checks.realApiPersistence=JSON.stringify(persisted.readings.overrides)===JSON.stringify(state.data.readings.overrides);
        checks.layoutsUnchanged=layoutKey(state.data)===layouts;
      }catch(error){checks.error=error.message;checks.passed=false;}
      finally{
        closeReadingPicker();
        for(const slot of touched){
          try{await requestAction('reading_slot',{slot,metric:saved[slot]||null});}catch(error){checks[`restore_${slot}`]=false;}
        }
        await pollRaceState();
        checks.originalOverridesRestored=JSON.stringify(state.data.readings.overrides)===JSON.stringify(saved);
        window.webkit.messageHandlers.vehicleReadingCheck.postMessage(JSON.stringify(checks));
      }
    })();"""
    view.evaluate_javascript(source, -1, None, None, None, None, None)

if args.check_projection_touch or args.check_native_touch_holds or args.check_projection_alpha or args.snapshot or args.check_ui or args.check_reading_edit or args.check_return or args.check_recovery or args.check_download or args.check_obd_export or args.check_stability or args.page != "vehicle" or args.theme:
    def ready():
        global result_code, touch_probe
        if args.check_projection_touch:
            view.evaluate_javascript("setPage('navigation');",-1,None,None,None,None,None)
            def begin_touch():
                def positioned(webview,result,*_):
                    global result_code,touch_probe
                    try:
                        target=json.loads(webview.evaluate_javascript_finish(result).to_string())
                        if not target['visible']:raise ValueError('Navigation projection is not visible')
                        before=projection_view.request({'op':'status'})
                        if not before['active']:raise ValueError('Projection lease is not active')
                        from console_touch_probe import TouchProbe
                        touch_probe=TouchProbe()
                        r=target['rect']
                        x,y=r['x']+r['w']/2,r['y']+r['h']/2
                        touch_probe.hold(x,y,target['w'],target['h'],duration=.4,move_to=(x+40,y-20))
                        def delivered():
                            global result_code
                            try:
                                after=projection_view.request({'op':'status'})
                                checks={phase:after['native_touch_contacts'][phase]>before['native_touch_contacts'][phase] for phase in ('down','move','up')}
                                print(json.dumps({'physicalNavigationTouch':checks}),flush=True)
                                if not all(checks.values()):result_code=1
                            except (OSError,ValueError,KeyError):result_code=1
                            finish_check();return False
                        GLib.timeout_add(1500,delivered)
                    except (OSError,ValueError,KeyError) as error:
                        result_code=1;print(f'Navigation touch check failed: {error}',flush=True);window.destroy()
                view.evaluate_javascript("JSON.stringify({visible:projectionVisible,rect:projectionRect,w:innerWidth,h:innerHeight})",-1,None,None,None,positioned,None)
                return False
            GLib.timeout_add(1500,begin_touch)
            return False
        if args.check_native_touch_holds:
            from console_touch_probe import TouchProbe
            try:touch_probe=TouchProbe()
            except (OSError,ValueError) as error:
                result_code=1;print(f'Native touch probe unavailable: {error}',flush=True);window.destroy();return False
            def touch_check(manager,result):
                global result_code
                try:
                    message=json.loads(result.get_js_value().to_string())
                    if 'target' in message:
                        target=message['target']
                        if args.touch_check_slot:print(json.dumps({'touchTarget':target}),flush=True)
                        touch_probe.hold(target['x'],target['y'],target['w'],target['h'])
                    else:
                        print(json.dumps(message),flush=True)
                        if not all(message['checks'].values()):result_code=1
                        if message.get('done'):finish_check()
                except (OSError,ValueError,KeyError):
                    result_code=1;window.destroy()
            manager.register_script_message_handler('vehicleTouchCheck')
            manager.connect('script-message-received::vehicleTouchCheck',touch_check)
            source="""void (async()=>{
              const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
              renderReadings(state.data);
              let observed=null;document.addEventListener('touchstart',event=>{const t=event.changedTouches[0];observed={slot:event.target.closest('[data-reading-slot]')?.dataset.readingSlot,tag:event.target.tagName,page:state.page,dialogHidden:document.getElementById('reading-dialog').hidden,x:t.clientX,y:t.clientY};},{capture:true});
              const cases=[...readoutSlots.values()].map(entry=>({slot:entry.slot,page:entry.page,tab:entry.card.closest('[data-race-panel]')?.dataset.racePanel})).filter(item=>!window.touchCheckSlot||item.slot===window.touchCheckSlot);
              for(const item of cases){
                setPage(item.page);if(item.page==='race')setRaceTab(item.tab);if(item.page==='diagnostics')setDiagnosticTab('codes');
                closeReadingPicker();await pause(150);
                const card=readoutSlots.get(item.slot).card,r=card.getBoundingClientRect();
                if(!r.width||!r.height){window.webkit.messageHandlers.vehicleTouchCheck.postMessage(JSON.stringify({slot:item.slot,checks:{readingVisible:false}}));continue;}
                window.webkit.messageHandlers.vehicleTouchCheck.postMessage(JSON.stringify({target:{slot:item.slot,x:r.x+r.width/2,y:r.y+r.height/2,w:innerWidth,h:innerHeight}}));
                await pause(800);
                const checks={touchOnlyStarted:readingPress?.kind==='touch',progressVisible:card.classList.contains('reading-held'),beforeThreeSeconds:document.getElementById('reading-dialog').hidden};
                await pause(2500);
                checks.pickerAfterThreeSeconds=!document.getElementById('reading-dialog').hidden&&readingChoice?.slot===item.slot;
                await pause(400);closeReadingPicker();
                window.webkit.messageHandlers.vehicleTouchCheck.postMessage(JSON.stringify({slot:item.slot,checks,...(Object.values(checks).every(Boolean)?{}:{observed})}));
              }
              window.webkit.messageHandlers.vehicleTouchCheck.postMessage(JSON.stringify({done:true,checks:{allReadoutsExercised:window.touchCheckSlot?cases.length===1:cases.length>=20}}));
            })();"""
            source='window.touchCheckSlot='+json.dumps(args.touch_check_slot)+';'+source
            view.evaluate_javascript(source,-1,None,None,None,None,None)
            return False
        if args.check_projection_alpha:
            def aperture(webview,result,*_):
                global result_code
                try:
                    requested=json.loads(webview.evaluate_javascript_finish(result).to_string())
                    from projection_view import relay
                    _,actual=relay.placement(relay.rectangle(requested),'videocfg main main 0 0 1280 720 1280 720')
                    projection_changed({'ok':True,'rect':actual})
                except Exception:
                    result_code=1;window.destroy();return
                def capture_aperture():
                    def captured(webview,result,*_):
                        global result_code
                        try:
                            surface=webview.get_snapshot_finish(result)
                            surface.write_to_png(str(args.check_projection_alpha))
                            surface.flush();pixels=surface.get_data();stride=surface.get_stride()
                            def alpha(x,y):return pixels[int(y)*stride+int(x)*4+3]
                            # Native-endian Cairo ARGB32 on the UNO Q. Sample
                            # the hole and every surrounding side, away from borders.
                            x,y,w,h=(actual[k] for k in ('x','y','w','h'))
                            hole=[alpha(x+w*a,y+h*b) for a in (.2,.5,.8) for b in (.2,.5,.8)]
                            surround=[alpha(10,10),alpha(1270,400),alpha(640,790),alpha(10,400)]
                            checks={'transparentVideo':all(v==0 for v in hole),'opaqueSurround':all(v==255 for v in surround),
                                    'nativeTransparent':view.get_background_color().alpha==0,'windowRgba':visual is not None}
                            print(json.dumps(checks),flush=True)
                            if not all(checks.values()):result_code=1
                        except Exception as error:
                            print(f'Projection aperture check failed: {error}',flush=True);result_code=1
                        window.destroy()
                    view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE,WebKit2.SnapshotOptions.NONE,None,captured,None)
                    return False
                GLib.timeout_add(300,capture_aperture)
            # Isolated rendering check: freeze only this native window's projection
            # renderer. Keep actual backend readings and never place the real video.
            source="renderProjection=function(){};setPage('navigation');const r=document.getElementById('projection-viewport').getBoundingClientRect();JSON.stringify({x:r.x,y:r.y,w:r.width,h:r.height,canvas_w:innerWidth,canvas_h:innerHeight});"
            view.evaluate_javascript(source,-1,None,None,None,aperture,None)
            return False
        if args.check_recovery:
            checks = {"endpointUnavailable": not console_ready(),
                      "nativeRecoveryVisible": stack.get_visible_child_name() == "recovery",
                      "nativeExitEnabled": native_return.get_sensitive()}
            print(json.dumps(checks), flush=True)
            if all(checks.values()):
                native_return.clicked()
            else:
                result_code = 1
                window.destroy()
            return False
        def inspected(webview, result, *_):
            global result_code
            try:
                value = webview.evaluate_javascript_finish(result)
                checks = json.loads(value.to_string())
                if args.check_ui:
                    print(json.dumps(checks))
                    if not all(checks.values()):
                        result_code = 1
            except Exception as error:
                print(f"UI check failed: {error}")
                result_code = 1
            if args.check_reading_edit:
                check_reading_edits()
            elif args.check_download or args.check_obd_export:
                source = "setPage('settings');setSetting('vehicle');document.querySelector('a[href=\"/api/obd-capabilities.json\"]').click()" if args.check_obd_export else "document.querySelector('#runs a')?.click()"
                view.evaluate_javascript(source, -1, None, None, None, None, None)
                def not_downloaded():
                    global result_code
                    result_code = 1
                    print("Download did not complete")
                    window.destroy()
                    return False
                GLib.timeout_add_seconds(10, not_downloaded)
            elif args.check_stability:
                step = 0
                def exercise_navigation():
                    nonlocal step
                    step += 1
                    source = """(() => {
                      document.querySelector('.main-nav button[data-page="race"]').click();
                      document.querySelectorAll('[data-race-tab]')[__STEP__ % 4].click();
                      return JSON.stringify({online:state.online,page:state.page,view:raceTab,visible:!document.getElementById(`race-${raceTab}`).hidden});
                    })()""".replace('__STEP__',str(step))
                    def examined(webview,result,*_):
                        global result_code
                        try:
                            value=json.loads(webview.evaluate_javascript_finish(result).to_string())
                            if not value['online'] or value['page']!='race' or not value['visible']: result_code=1
                        except Exception as error:
                            result_code=1
                            print(f"Navigation stability failed: {error}",flush=True)
                        if step>=30:
                            print(f"30 live Race Monitor navigation/render cycles: {'passed' if not result_code else 'failed'}",flush=True)
                            finish_check()
                    view.evaluate_javascript(source,-1,None,None,None,examined,None)
                    return step<30
                GLib.timeout_add_seconds(1,exercise_navigation)
            elif args.snapshot:
                GLib.timeout_add(300, capture)
            elif args.check_ui or args.check_return:
                finish_check()
        source = """(() => {
          const checks = {online: state.online, liveState: state.data?.schema === 1};
          for (const page of ['vehicle','race','diagnostics','navigation','settings']) {
            document.querySelector(`button[data-page="${page}"]`).click();
            checks[page] = !document.getElementById(page).hidden && state.page === page;
          }
          checks.recordingsNested=document.getElementById('recordings').closest('#diagnostics')!==null&&!document.querySelector('.main-nav [data-page="recordings"]');
          setPage('recordings');checks.recordingsAlias=state.page==='diagnostics'&&diagnosticTab==='recordings'&&!document.getElementById('recordings').hidden;
          checks.diagnosticControlsHidden=document.getElementById('diagnostic-actions').hidden&&document.getElementById('diagnostic-pager').hidden;
          setDiagnosticTab('codes');checks.diagnosticControlsRestored=!document.getElementById('diagnostic-actions').hidden&&!document.getElementById('diagnostic-pager').hidden;
          checks.gforcesMerged=document.getElementById('gplot').closest('#race-motion')!==null && document.querySelectorAll('.main-nav [data-page]').length===4;
          checks.noGpsControls=!document.getElementById('lap-gate')&&!document.getElementById('lap-auto');
          const before = state.theme;
          document.getElementById('theme').click();
          checks.themePicker = !document.getElementById('theme-dialog').hidden && document.querySelectorAll('#theme-dialog [data-theme-option]').length === CONSOLE_THEMES.length;
          document.getElementById('theme-close').click();
          checks.theme = state.theme === before && document.getElementById('theme-dialog').hidden;
          checks.tripResetInHeader=document.getElementById('trip-reset').closest('header')!==null;
          const tripBefore=state.data.trip?.id;
          document.getElementById('trip-reset').click();
          checks.tripDialog=!document.getElementById('trip-dialog').hidden;
          document.getElementById('trip-cancel').click();
          checks.tripCancel=!document.getElementById('trip-dialog').hidden===false && state.data.trip?.id===tripBefore;
          checks.settingsInHeader=document.getElementById('settings-button').closest('header')!==null;
          setPage('settings');setSetting('vehicle');
          const exportLink=document.querySelector('a[href="/api/obd-capabilities.json"]'),exportBounds=exportLink.getBoundingClientRect();
          checks.capabilityExportTouch=exportBounds.height>=58&&exportBounds.width>=200&&exportLink.hasAttribute('download');
          for(const tab of ['monitor','motion','timing','laps']){setRaceTab(tab);checks[`race_${tab}`]=!document.getElementById(`race-${tab}`).hidden;}
          checks.motionValues=state.data.motion.fresh ? document.getElementById('forward').textContent!=='--' && document.getElementById('left').textContent!=='--' : true;
          checks.stopControl = document.querySelector('#recordings [data-action="record_stop"]').disabled === !state.data?.recording.active;
          for (const category of ['obd','audio','sensor','vehicle','appearance','race']) {
            document.querySelector(`[data-setting="${category}"]`).click();
            checks[`settings_${category}`] = !document.getElementById(`settings-${category}`).hidden && state.setting === category;
          }
          checks.deviceSettings = state.data?.settings?.available === true;
          checks.bluetoothStatus = state.data?.settings?.bluetooth?.available === true;
          // Exercise cancel-only receiver controls even away from the car.
          const realDevices=state.data.settings.bluetooth.devices;
          state.data.settings.bluetooth.devices=[...realDevices,{address:'AA:BB:CC:DD:EE:FF',name:'UI test receiver',paired:true,connected:false,audio:true,serial:false,phone:false}];
          render(state.data);
          checks.deviceReleaseControls=[...document.querySelectorAll('[data-device-forget]')].length>=2&&[...document.querySelectorAll('[data-device-disconnect]')].length>=2;
          setPage('settings');setSetting('obd');
          const settingsBefore=JSON.stringify(state.data.settings);
          document.querySelector('#obd-devices [data-device-forget]').click();
          checks.forgetConfirmation=!document.getElementById('forget-dialog').hidden&&forgetDevice?.purpose==='obd';
          document.getElementById('forget-cancel').click();
          checks.forgetCancelUnchanged=document.getElementById('forget-dialog').hidden&&forgetDevice===null&&JSON.stringify(state.data.settings)===settingsBefore;
          setSetting('audio');document.querySelector('#audio-devices [data-device-forget]').click();
          checks.forgetAudioTarget=forgetDevice?.purpose==='audio';document.getElementById('forget-cancel').click();
          state.data.settings.bluetooth.devices=realDevices;render(state.data);
          setSetting('vehicle');
          checks.vehicleCapabilities=state.data.vehicle?.catalog?.length>=9&&state.data.vehicle.catalog.every(item=>state.data.readings.catalog.some(reading=>reading.id===item.id));
          checks.vehicleCards=document.querySelectorAll('#vehicle-cards [data-signal]').length===state.data.vehicle.fields.length;
          const vehicleForm=document.getElementById('vehicle-layout');
          document.querySelector('[data-vehicle-mode="custom"]').click();
          pickerButtons.get(vehicleForm.elements.slot1).click();
          checks.vehiclePicker=!document.getElementById('option-picker').hidden;
          document.querySelector('#option-list [data-value="iatC"]').click();
          render(state.data);render(state.data);
          checks.vehicleDraft=vehicleForm.elements.slot1.value==='iatC'&&vehicleDraft;
          document.getElementById('vehicle-layout-cancel').click();
          checks.vehicleDiscard=!vehicleDraft&&vehicleForm.elements.slot1.value===(state.data.vehicle.configured[0]||'');
          setPage('settings');setSetting('vehicle');document.querySelector('[data-instrument-target="race_instruments"]').click();
          checks.raceReadingEntry=state.page==='settings'&&state.setting==='vehicle'&&instrumentTarget==='race_instruments';
          checks.raceSlotCount=[...vehicleForm.querySelectorAll('label')].filter(label=>!label.hidden).length===4;
          document.querySelector('[data-vehicle-mode="custom"]').click();
          pickerButtons.get(vehicleForm.elements.slot1).click();document.querySelector('#option-list [data-value="iatC"]').click();
          render(state.data);render(state.data);
          checks.raceDraft=vehicleMode==='custom'&&vehicleForm.elements.slot1.value==='iatC';
          setInstrumentTarget('vehicle');setInstrumentTarget('race_instruments');
          checks.raceDraftAcrossTargets=vehicleForm.elements.slot1.value==='iatC';
          document.getElementById('vehicle-layout-cancel').click();setInstrumentTarget('vehicle');
          checks.noDedicatedReadingButtons=!document.getElementById('race-readings')&&!document.getElementById('vehicle-configure');
          setPage('vehicle');
          const readingCard=document.querySelector('#vehicle-cards .editable-reading');
          const layoutBefore=JSON.stringify(state.data.vehicle);
          const originalTimeout=window.setTimeout,originalClearTimeout=window.clearTimeout;
          const holds=new Map();let holdId=1000000;
          window.setTimeout=(callback,delay,...args)=>{if(delay===3000){const id=holdId++;holds.set(id,()=>callback(...args));return id;}return originalTimeout(callback,delay,...args);};
          window.clearTimeout=id=>{if(holds.has(id))holds.delete(id);else originalClearTimeout(id);};
          const pointer=(name,x=100)=>readingCard.dispatchEvent(new PointerEvent(name,{bubbles:true,isPrimary:true,pointerId:81,pointerType:'touch',button:0,clientX:x,clientY:200}));
          try{
            pointer('pointerdown');checks.readingWaitsThreeSeconds=holds.size===1&&document.getElementById('reading-dialog').hidden;
            pointer('pointerup');checks.readingShortTapCancels=holds.size===0&&document.getElementById('reading-dialog').hidden;
            pointer('pointerdown');pointer('pointermove',125);checks.readingMoveCancels=holds.size===0;
            pointer('pointerdown');pointer('pointercancel');checks.readingCancelCancels=holds.size===0;
            pointer('pointerdown');pointer('lostpointercapture');checks.readingCaptureLossCancels=holds.size===0;
            pointer('pointerdown');setPage('race');[...holds.values()].forEach(callback=>callback());checks.readingHiddenCardCancels=document.getElementById('reading-dialog').hidden;
            setPage('vehicle');pointer('pointerdown');[...holds.values()].forEach(callback=>callback());
            checks.readingHoldPicker=!document.getElementById('reading-dialog').hidden&&readingChoice.target==='vehicle';
            checks.readingChoiceCatalog=document.querySelectorAll('[data-reading-option]').length===state.data.readings.catalog.length&&document.querySelector('#reading-options [aria-pressed="true"]').dataset.readingOption===state.data.vehicle.fields[0];
            document.getElementById('reading-available').click();
            checks.availableReadingFilter=[...document.querySelectorAll('[data-reading-option]')].every(button=>!button.hidden||button.dataset.readingAvailable!=='true')&&!!document.querySelector('[data-reading-default]')&&!document.querySelector('[data-reading-default]').hidden;
            document.getElementById('reading-all').click();checks.allReadingFilter=[...document.querySelectorAll('[data-reading-option]')].every(button=>!button.hidden);
            document.getElementById('reading-close').click();checks.readingCancelUnchanged=document.getElementById('reading-dialog').hidden&&JSON.stringify(state.data.vehicle)===layoutBefore;
            readingCard.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));checks.readingKeyboardPicker=!document.getElementById('reading-dialog').hidden;
            document.querySelector('#reading-options [aria-pressed="true"]').click();checks.readingCurrentUnchanged=document.getElementById('reading-dialog').hidden&&JSON.stringify(state.data.vehicle)===layoutBefore;
            const wasOnline=state.online;state.online=false;pointer('pointerdown');checks.readingOfflineBlocked=holds.size===0;state.online=wasOnline;
            const touch=(type,x=100)=>{
              const event=new Event(type,{bubbles:true,cancelable:true});
              const point={identifier:91,clientX:x,clientY:200};
              Object.defineProperties(event,{touches:{value:type==='touchend'||type==='touchcancel'?[]:[point]},changedTouches:{value:[point]}});
              readingCard.dispatchEvent(event);return event;
            };
            touch('touchstart');checks.touchOnlyHoldStarts=holds.size===1&&readingPress.kind==='touch';
            pointer('pointercancel');checks.touchIgnoresEmulatedPointerCancel=holds.size===1;
            touch('touchend');checks.touchShortReleaseCancels=holds.size===0;
            touch('touchstart');touch('touchmove',125);checks.touchMoveCancels=holds.size===0;
            touch('touchstart');touch('touchcancel');checks.touchCancelCancels=holds.size===0;
            const touchStart=touch('touchstart');checks.touchPreventsNativeMenu=touchStart.defaultPrevented;
            [...holds.values()].forEach(callback=>callback());checks.touchOnlyHoldPicker=!document.getElementById('reading-dialog').hidden;closeReadingPicker();
            setPage('race');setRaceTab('monitor');const raceCard=document.querySelector('#race-values .editable-reading');
            raceCard.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));checks.raceReadingHoldPicker=!document.getElementById('reading-dialog').hidden&&readingChoice.target==='race_instruments';closeReadingPicker();
          }finally{window.setTimeout=originalTimeout;window.clearTimeout=originalClearTimeout;closeReadingPicker();}
          const allPanels=[];
          for(const page of ['vehicle','race','navigation','diagnostics']){
            setPage(page);
            const tabs=page==='race'?['monitor','motion','timing','laps']:page==='diagnostics'?['codes','readiness']:[''];
            for(const tab of tabs){
              if(page==='race')setRaceTab(tab);if(page==='diagnostics')setDiagnosticTab(tab);
              for(const value of document.querySelectorAll('section.screen .reading')){
                if(!value.getClientRects().length)continue;
                const card=value.closest('[data-reading-slot]');
                allPanels.push(!!card&&card.classList.contains('editable-reading')&&readoutSlots.get(card.dataset.readingSlot)?.page===page);
                card?.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
                allPanels.push(!document.getElementById('reading-dialog').hidden&&readingChoice?.slot===card?.dataset.readingSlot);
                const original=readoutSlots.get(card?.dataset.readingSlot);
                allPanels.push(document.querySelector('[data-reading-default]')?.textContent.startsWith('Original: '+original?.defaultTitle)&&!!document.querySelector(`[data-reading-option="${original?.defaultMetric}"]`));
                closeReadingPicker();
              }
            }
          }
          checks.allReadingsEditable=allPanels.length>30&&allPanels.every(Boolean);
          const future=document.createElement('article');future.innerHTML='<h2>Future metric</h2><p id="future-reading" data-reading-metric="rpm" class="reading">--</p><span>rpm</span>';
          document.getElementById('navigation').append(future);renderReadings(state.data);
          checks.futureReadingAutoDiscovered=readoutSlots.has('future-reading')&&future.classList.contains('editable-reading');
          const futureLive=JSON.parse(JSON.stringify(state.data));futureLive.signals.rpm={value:1234,fresh:true,source:'mcu-can'};renderReadings(futureLive);
          checks.futureReadingLiveValue=document.getElementById('future-reading').textContent==='1234';
          future.remove();renderReadings(state.data);
          checks.settingsAllPanels=document.getElementById('readout-layout').elements.slot.options.length===readoutSlots.size;
          setRecordingsTab('vehicle');checks.vehicleLogs=!document.getElementById('vehicle-runs').hidden;
          checks.audioOutputs = state.data?.settings?.audio?.outputs?.length > 0;
          checks.buttonSounds=document.querySelectorAll('[data-button-sound]').length===4&&BUTTON_SOUNDS.some(sound=>sound.id===state.data.feedback?.sound)&&!document.getElementById('sound-volume').disabled;
          const soundSlider=document.getElementById('sound-volume'),savedSoundVolume=soundSlider.value;
          soundSlider.value='45';soundSlider.dispatchEvent(new Event('input',{bubbles:true}));render(state.data);
          checks.soundDraftPersists=soundSlider.value==='45';feedbackEditing=false;render(state.data);
          checks.soundDraftRestored=soundSlider.value===savedSoundVolume;
          const cachedBuffers=new Map(clickBuffers);clickBuffers.clear();
          const soundContext={sampleRate:48000,createBuffer:(channels,length,rate)=>{const samples=new Float32Array(length);return {duration:length/rate,getChannelData:()=>samples};}};
          checks.soundLevels=['soft','lcd','chime'].every(name=>{const buffer=clickBuffer(soundContext,name),samples=buffer.getChannelData(0);let peak=0,power=0;for(const sample of samples){if(!Number.isFinite(sample))return false;peak=Math.max(peak,Math.abs(sample));power+=sample*sample;}return peak>.91&&peak<.93&&Math.sqrt(power/samples.length)>.3&&buffer.duration<=.2&&samples[0]===0;});
          clickBuffers.clear();cachedBuffers.forEach((buffer,name)=>clickBuffers.set(name,buffer));
          const pin = document.getElementById('obd-options').elements.pin;
          const originalPin = pin.value;
          pin.value = 'custom';pin.dispatchEvent(new Event('change'));
          document.querySelector('#pin-keys button').click();
          checks.pinKeypad = !document.getElementById('pin-pad').hidden && document.getElementById('pin-value').textContent === '1';
          document.getElementById('pin-cancel').click();pin.value=originalPin;
          setPage('settings');setSetting('sensor');
          const axes = document.getElementById('settings-axes');
          const originals = ['forward','left','up'].map(name => axes.elements[name].value);
          for (const [name,target] of [['forward','2'],['left','-1'],['up','3']]) {
            pickerButtons.get(axes.elements[name]).click();
            checks[`picker_${name}`] = !document.getElementById('option-picker').hidden;
            document.querySelector(`#option-list [data-value="${target}"]`).click();
            checks[`choice_${name}`] = axes.elements[name].value === target;
          }
          render(state.data);render(state.data);
          checks.axisDraftPersists = ['forward','left','up'].map(name=>axes.elements[name].value).join(',') === '2,-1,3';
          ['forward','left','up'].forEach((name,index)=>{axes.elements[name].value=originals[index];});syncPickers();
          const originalOverride = state.themeOverride;
          state.themeOverride = true;
          const liveData=state.data;
          // Browser-only stress state; never send fixture values to the backend.
          const fixture=JSON.parse(JSON.stringify(liveData));
          fixture.livi={available:true,dark:true,navigation_enabled:true,navigation:{active:true,status:'active',source:'androidauto',instruction:'At the roundabout take the third exit toward the motorway',road:'A very long road name to verify that navigation text fits above the instruments',distance:'999.9 km',eta:'23:59',remaining:'1,065 km'}};
          fixture.vehicle.fields=['speedKph','rpm','coolantC','batteryV','fuelPct','throttlePct'];
          fixture.vehicle.page_fields=[...new Set([...fixture.vehicle.fields,...fixture.readings.catalog.filter(item=>item.kind==='signal').map(item=>item.id)])];
          vehiclePage=0;
          fixture.vehicle.connected=true;
          fixture.race_instruments.fields=['speedKph','rpm','throttlePct','coolantC'];
          for(const [name,value] of Object.entries({speedKph:350,rpm:15000,coolantC:215,batteryV:40,fuelPct:100,throttlePct:100}))fixture.signals[name]={value,source:'bluetooth-obd',fresh:true,age_ms:0};
          for(const item of fixture.readings.catalog.filter(item=>item.kind==='signal')){
            if(fixture.signals[item.id]?.fresh)continue;
            const longest=item.enum?Object.entries(item.enum).sort((a,b)=>b[1].length-a[1].length)[0]:null;
            const value=longest?Number(longest[0]):item.format==='dtc'?65535:item.format==='hex'?255:item.range?.[1]??item.scale?.[1]??100;
            fixture.signals[item.id]={value,source:'bluetooth-obd',fresh:true,age_ms:0};
          }
          fixture.trip={id:'browser-fixture',elapsed_s:72000,vehicle:Object.fromEntries(Object.entries(fixture.signals).map(([name,s])=>[name,{average:s.value,max:s.value,min:s.value,samples:100}])),g:Object.fromEntries(['forward','left','up','horizontal'].map(name=>[name,{average:-3.99,average_abs:3.99,min:-3.99,max:3.99,peak_abs:3.99,samples:100}]))};
          fixture.motion.mapped_raw_g=[-3.99,-3.99,-3.99];fixture.motion.relative_g=null;fixture.motion.calibration=null;
          fixture.motion.calibration_error='Keep the vehicle and mounted sensor stationary, then retry calibration.';
          const codes=Array.from({length:20},()=> 'P0300');
          fixture.diagnostics={status:'complete',report:{scanned_at:1796313600,descriptions:{P0300:'Random/Multiple Cylinder Misfire Detected'},codes:Object.fromEntries(['stored','pending','permanent'].map(name=>[name,{status:'ok',values:codes}])),readiness:{mil:true,reported_code_count:20,monitors:Array.from({length:11},(_,i)=>({name:'Oxygen sensor heater',supported:true,ready:i%2===0}))}}};
          fixture.vehicle_runs=Array.from({length:20},(_,i)=>({id:String(i),started:1796313600,count:100000,ended:true,reason:'time-limit'}));
          fixture.runs=Array.from({length:20},(_,i)=>({id:String(i),started:1796313600,count:15000,peak_g:3.99,ended:true,reason:'sensor-calibration-lost'}));
          fixture.race.rpm=15000;fixture.race.speed_kph=350;fixture.race.speed_source='bluetooth-obd';
          fixture.race.launch={status:'running',can_arm:false,elapsed_s:119.9,distance_m:999.9,peak_g:3.99,average_speed_kph:350,top_speed_kph:350,message:'Measuring from timestamped speed samples.',times:Object.fromEntries(['0_30_mph','0_30_kph','0_50_kph','0_100_kph','0_60_mph','100_m','200_m','eighth_mile','400_m','quarter_mile','distance'].map(key=>[key,{seconds:119.9,sampling_window_s:3.9}]))};
          fixture.race.laps={active:true,mode:'manual',elapsed_s:7199.9,distance_m:999999,distance_complete:true,completed:[{seconds:7199.9}]};
          fixture.race.results=Array.from({length:20},()=>({kind:'launch',status:'invalid',reason:'Speed source changed, jumped or missed samples; run invalid.'}));
          render(fixture);
          checks.navigationStrip=!document.getElementById('navigation-strip').hidden&&document.getElementById('connection').hidden&&document.getElementById('navigation-distance').textContent==='999.9 km';
          renderNavigation({...fixture,livi:{...fixture.livi,navigation_enabled:false}});
          checks.navigationDisabled=document.getElementById('navigation-strip').hidden;
          renderNavigation({...fixture,livi:{...fixture.livi,available:false}});
          checks.navigationDisconnected=document.getElementById('navigation-strip').hidden&&document.getElementById('navigation-instruction').textContent==='';
          renderNavigation(fixture);
          const standardRaceFields=fixture.race_instruments.fields.slice();
          fixture.race_instruments.fields=['iatC','batteryV','fuelPct','ambientC'];
          fixture.signals.iatC={value:65,source:'bluetooth-obd',fresh:true,age_ms:0};
          fixture.signals.ambientC={value:-10,source:'bluetooth-obd',fresh:true,age_ms:0};
          render(fixture);
          checks.customRaceMain=document.querySelector('[data-race-reading="iatC"]').textContent==='65';
          checks.customRaceVoltage=document.querySelector('[data-race-reading="batteryV"]').textContent==='40.0';
          checks.customRaceBars=[...document.querySelectorAll('[data-race-bar]')].map(bar=>bar.dataset.raceBar).join(',')==='batteryV,fuelPct,ambientC';
          checks.noUnsupportedGear=!document.querySelector('[data-race-gear]');
          const gearCapability=fixture.race_instruments.catalog.find(item=>item.id==='gear');
          gearCapability.available=true;fixture.signals.gear={value:6,source:'mcu-can',fresh:true,age_ms:0};
          fixture.race_instruments.fields=standardRaceFields;render(fixture);
          checks.optionalGearEditable=readoutSlots.has('race-gear')&&readoutSlots.get('race-gear').defaultMetric==='gear';
          const gearEntry=readoutSlots.get('race-gear');openSlotPicker(gearEntry);
          checks.optionalGearRestorable=!!document.querySelector('[data-reading-default]')&&!!document.querySelector('[data-reading-option="gear"]');closeReadingPicker();
          gearCapability.available=false;
          fixture.race_instruments.fields=standardRaceFields;render(fixture);
          for (const theme of CONSOLE_THEMES.filter(theme=>!__CHECK_THEME__||theme.id===__CHECK_THEME__)) {
            state.theme=theme.id;showTheme();
            const css=getComputedStyle(document.documentElement);
            const colour=css.getPropertyValue('--ink').trim();
            let fits=true,touch=true,stressMetric='base';
            function screenFits(){
              const main=document.querySelector('main');
              const visible=[...main.querySelectorAll('*')].filter(el=>el.getClientRects().length>0);
              const bounds=main.getBoundingClientRect();
              const fitting=main.scrollHeight<=main.clientHeight+1 && main.scrollWidth<=main.clientWidth+1 && visible.every(el=>{const r=el.getBoundingClientRect();const panel=el.closest('article');const p=panel?.getBoundingClientRect();return r.bottom<=bounds.bottom+1&&r.right<=bounds.right+1&&(el.closest('#navigation-strip')||el.scrollWidth<=el.clientWidth+1)&&(!p||el===panel||r.top>=p.top+8&&r.bottom<=p.bottom-8);});
              if(!fitting){checks[`overflow_${theme.id}_${state.page}_${raceTab}`]=JSON.stringify({metric:stressMetric,elements:visible.filter(el=>{const r=el.getBoundingClientRect(),panel=el.closest('article'),p=panel?.getBoundingClientRect();return r.bottom>bounds.bottom+1||r.right>bounds.right+1||!el.closest('#navigation-strip')&&el.scrollWidth>el.clientWidth+1||p&&el!==panel&&(r.top<p.top+8||r.bottom>p.bottom-8);}).map(el=>{const r=el.getBoundingClientRect(),p=el.closest('article')?.getBoundingClientRect();return {id:el.id||el.className||el.tagName,text:el.textContent.slice(0,60),top:r.top,bottom:r.bottom,width:r.width,panelTop:p?.top,panelBottom:p?.bottom};})});}
              return fitting;
            }
            function touchFits(){return [...document.querySelectorAll('button,a')].filter(el=>el.getClientRects().length>0).every(el=>el.getBoundingClientRect().height>=58);}
            for (const page of ['vehicle','race','diagnostics','navigation']) {
              setPage(page);
              fits=screenFits()&&fits;touch=touchFits()&&touch;
              if(page==='vehicle'){
                const seen=new Set();
                do{
                  render(fixture);fits=screenFits()&&fits;touch=touchFits()&&touch;
                  for(const value of document.querySelectorAll('#vehicle-cards [data-signal]'))seen.add(value.dataset.signal);
                  if(document.getElementById('vehicle-next').disabled)break;
                  document.getElementById('vehicle-next').click();
                }while(vehiclePage<50);
                checks[`vehiclePaging_${theme.id}`]=seen.size===fixture.vehicle.page_fields.length;
                const pageSlot=[...readoutSlots.values()].find(entry=>entry.slot.startsWith('vehicle-sensor-'));
                checks[`vehiclePageSlots_${theme.id}`]=!!pageSlot&&[...readoutSlots.values()].filter(entry=>entry.card===pageSlot.card).length===1;
                if(pageSlot){openSlotPicker(pageSlot);checks[`vehiclePagePicker_${theme.id}`]=!!document.querySelector('[data-reading-default]')&&!!document.querySelector('[data-reading-option="timeQuarter"]');closeReadingPicker();}
                vehiclePage=0;render(fixture);
              }
              if(page==='race'){
                for(const tab of ['monitor','motion','timing','laps']){setRaceTab(tab);fits=screenFits()&&fits;touch=touchFits()&&touch;}
                setRaceTab('monitor');
                fixture.race_instruments.fields=['iatC','batteryV','fuelPct','ambientC'];render(fixture);fits=screenFits()&&fits;touch=touchFits()&&touch;
                fixture.race_instruments.fields=['gear'];fixture.signals.gear={value:6,source:'mcu-can',fresh:true,age_ms:0};render(fixture);fits=screenFits()&&fits;touch=touchFits()&&touch;
                fixture.race_instruments.fields=standardRaceFields;render(fixture);
                const card=document.querySelector('#race-values .editable-reading');openReadingPicker('race_instruments',0,card);
                const modal=document.querySelector('#reading-dialog article'),box=modal.getBoundingClientRect();
                const popupBackground=getComputedStyle(modal).backgroundColor;
                checks[`readingPopup_${theme.id}`]=popupBackground!=='transparent'&&popupBackground!=='rgba(0, 0, 0, 0)'&&box.top>=0&&box.bottom<=innerHeight&&modal.scrollHeight<=modal.clientHeight+1&&modal.scrollWidth<=modal.clientWidth+1&&[...modal.querySelectorAll('button')].every(button=>button.getBoundingClientRect().height>=58);
                closeReadingPicker();
              }
              if(page==='diagnostics'){
                for(const tab of ['codes','readiness']){setDiagnosticTab(tab);document.getElementById('diagnostic-next').click();fits=screenFits()&&fits;touch=touchFits()&&touch;checks.diagnosticPaging=document.getElementById('diagnostic-page').textContent.startsWith('2 /');}
                codeDetail={code:'P0300',title:'Random/Multiple Cylinder Misfire Detected',description:'A diagnostic code records the condition detected by the engine control module. '.repeat(15),reference:'OBDex · generic reference'};
                setDiagnosticTab('detail');fits=screenFits()&&fits;touch=touchFits()&&touch;document.getElementById('diagnostic-next').click();checks.codeDetails=document.getElementById('diagnostic-page').textContent.startsWith('2 /');
                document.getElementById('code-detail-back').click();
                clearConfirmation='ui-test-only';document.getElementById('clear-engine-check').hidden=false;document.getElementById('clear-engine-off').checked=false;
                document.getElementById('clear-engine-note').hidden=false;document.getElementById('clear-engine-note').textContent='The ECU reports 244 RPM with engine-off pressure/load. Confirm the engine is physically off; fresh checks must remain unchanged for five seconds.';
                document.getElementById('clear-dialog').hidden=false;renderDiagnostics(fixture.diagnostics);
                const clearBox=document.querySelector('#clear-dialog article'),clearBounds=clearBox.getBoundingClientRect();
                checks[`clearHeldConfirm_${theme.id}`]=document.getElementById('clear-confirm').disabled&&clearBounds.top>=0&&clearBounds.bottom<=innerHeight&&clearBox.scrollHeight<=clearBox.clientHeight+1;
                document.getElementById('clear-engine-off').click();checks[`clearHeldCheckbox_${theme.id}`]=!document.getElementById('clear-confirm').disabled;
                document.getElementById('clear-cancel').click();
              }
              if(page==='diagnostics'){setDiagnosticTab('recordings');for(const tab of ['vehicle','motion','race']){setRecordingsTab(tab);document.getElementById('recordings-next').click();fits=screenFits()&&fits;touch=touchFits()&&touch;checks.recordingsPaging=document.getElementById('recordings-page').textContent==='2 / 7';}}
            }
            const originalOverrides={...(fixture.readings?.overrides||{})};
            fixture.readings={...fixture.readings,overrides:{...originalOverrides,'projection-rpm':'coolantC','forward':'rpm','time-100':'codeCount','lap-current':'speedKph','mil':'launchDistance'}};
            for(const page of ['navigation','race','diagnostics']){
              setPage(page);
              const tabs=page==='race'?['motion','timing','laps']:[''];
              for(const tab of tabs){if(tab)setRaceTab(tab);if(page==='diagnostics')setDiagnosticTab('codes');renderReadings(fixture);fits=screenFits()&&fits;touch=touchFits()&&touch;}
            }
            checks[`crossPanelMetric_${theme.id}`]=document.getElementById('forward').textContent==='15000'&&document.getElementById('projection-rpm').textContent==='215'&&document.getElementById('lap-current').textContent==='350';
            for(const page of ['navigation','race','diagnostics']){
              setPage(page);if(page==='race')setRaceTab('motion');if(page==='diagnostics')setDiagnosticTab('codes');
              const entries=[...readoutSlots.values()].filter(entry=>entry.card.getClientRects().length);
              for(const metric of fixture.readings.catalog){
                stressMetric=metric.id;
                fixture.readings.overrides=Object.fromEntries(entries.map(entry=>[entry.slot,metric.id]));
                renderReadings(fixture);fits=screenFits()&&fits;touch=touchFits()&&touch;
              }
            }
            fixture.readings.overrides=originalOverrides;render(fixture);
            const originalPanels=[...readoutSlots.values()].map(entry=>({slot:entry.slot,title:entry.title?.textContent,value:entry.value.textContent,unit:entry.unit?.textContent,unitVisible:entry.unit?!entry.unit.hidden:false,extras:entry.extras.map(([el])=>el.hidden)}));
            fixture.readings.overrides=Object.fromEntries(originalPanels.map(entry=>[entry.slot,'rpm']));render(fixture);
            fixture.readings.overrides=originalOverrides;render(fixture);
            checks[`originalPanelRestore_${theme.id}`]=originalPanels.every(before=>{
              const entry=readoutSlots.get(before.slot);
              return entry.title?.textContent===before.title&&entry.value.textContent===before.value&&
                (entry.unit?.textContent||'')===(before.unit||'')&&(entry.unit?!entry.unit.hidden:false)===before.unitVisible&&
                JSON.stringify(entry.extras.map(([el])=>el.hidden))===JSON.stringify(before.extras);
            });
            checks[`palette_${theme.id}`]=!!colour && document.documentElement.dataset.theme===theme.id;
            checks[`layout_${theme.id}`]=fits;
            checks[`touch_${theme.id}`]=touch;
            const header=document.querySelector('header'),buttons=[...header.querySelectorAll('button')],bounds=header.getBoundingClientRect();
            checks[`header_${theme.id}`]=buttons.every(button=>{const r=button.getBoundingClientRect();return r.right<=bounds.right+1&&r.left>=bounds.left;})&&document.getElementById('page-title').getBoundingClientRect().right<=document.querySelector('.header-right').getBoundingClientRect().left;
          }
          checks.tripMarkers=[...document.querySelectorAll('[data-trip-graph] .trip-average')].every(marker=>!marker.hidden);
          checks.tripMeanText=document.querySelector('[data-trip-summary="speedKph"]').textContent==='AVG 350 / MAX 350';
          checks.gTripPeak=document.querySelector('[data-g-peak="left"]').textContent==='Peak 3.99';
          const originalToken=state.token;
          offline();
          renderNavigation(state.data);
          checks.navigationOffline=document.getElementById('navigation-strip').hidden&&document.getElementById('navigation-toggle').disabled;
          checks.offlineTrip=document.getElementById('trip-reset').disabled&&document.getElementById('trip-confirm').disabled&&[...document.querySelectorAll('.trip-fill')].every(fill=>parseFloat(fill.style.width)===0)&&document.querySelector('[data-trip-summary="speedKph"]').textContent==='AVG 350 / MAX 350'&&!document.querySelector('[data-trip-graph="speedKph"] .trip-average').hidden;
          state.token=originalToken;
          fixture.signals.coolantC.value=-30;fixture.trip.vehicle.coolantC={average:-20,max:-10,min:-40,samples:100};render(fixture);
          const coolantGraphs=[...document.querySelectorAll('[data-trip-graph="coolantC"]')];
          checks.negativeCoolant=coolantGraphs.every(graph=>Math.abs(parseFloat(graph.firstElementChild.style.width)-1000/190)<.01&&Math.abs(parseFloat(graph.querySelector('.trip-average').style.left)-2000/190)<.01);
          render(liveData);state.theme=before;state.themeOverride=originalOverride;showTheme();
          checks.matrixFont=document.fonts.check('21px "Vehicle LCD Matrix"');
          if(!__CHECK_THEME__||__CHECK_THEME__.startsWith('renault-'))checks.segmentFont=document.fonts.check('68px "Vehicle LCD Segments"');
          setRecordingsTab('motion');setDiagnosticTab('codes');
          setSetting(__CATEGORY__);
          setRaceTab(__RACE_TAB__);
          if (__THEME__) {state.themeOverride = true;state.theme = __THEME__;showTheme();document.getElementById('theme-save-status').textContent='Preview for this window · saved theme unchanged.';}
          setPage(__PAGE__);
          document.querySelectorAll('.pin-modal').forEach(el=>el.hidden=true);
          checks.mainNavigation=state.page==='settings'||document.querySelector('.main-nav [aria-current="page"]')?.dataset.page===state.page;
          return JSON.stringify(checks);
        })()""".replace("__PAGE__", json.dumps(args.page)).replace("__THEME__", json.dumps(args.theme)).replace("__CATEGORY__", json.dumps(args.setting)).replace('__RACE_TAB__',json.dumps(args.race_tab)).replace('__CHECK_THEME__',json.dumps(args.check_ui_theme))
        if not args.check_ui:
            source = "setPage("+json.dumps(args.page)+");setRaceTab("+json.dumps(args.race_tab)+");setSetting("+json.dumps(args.setting)+");"
            if args.theme:
                source += "state.themeOverride=true;state.theme="+json.dumps(args.theme)+";showTheme();"
            source += "JSON.stringify({online:state.online});"
        view.evaluate_javascript(source, -1, None, None, None, inspected, None)
        return False
    def capture():
        def saved(webview, result, *_):
            global result_code
            try:
                surface = webview.get_snapshot_finish(result)
                surface.write_to_png(str(args.snapshot))
                print("Captured Vehicle Console web view")
            except Exception as error:
                print(f"Snapshot failed: {error}")
                result_code = 1
            if args.check_ui or args.check_return:
                finish_check()
        def positioned(webview,result,*_):
            view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, saved, None)
        position = "setPage("+json.dumps(args.page)+");setRaceTab("+json.dumps(args.race_tab)+");setSetting("+json.dumps(args.setting)+");document.querySelectorAll('.pin-modal').forEach(el=>el.hidden=true);"
        position += 'document.getElementById("toast").hidden=true;'
        if args.page == 'settings':
            position += 'document.querySelector("main").scrollTop='+str(max(0,args.settings_scroll))+';'
        if args.reading_picker and args.page in ('vehicle', 'race'):
            target = 'vehicle' if args.page == 'vehicle' else 'race_instruments'
            container = 'vehicle-cards' if args.page == 'vehicle' else 'race-values'
            position += "openReadingPicker("+json.dumps(target)+",0,document.querySelector('#"+container+" .editable-reading'));"
        view.evaluate_javascript(position,-1,None,None,None,positioned,None)
        return False
    GLib.timeout_add_seconds(5, ready)
if not args.snapshot_loading:
    view.load_uri("http://127.0.0.1:7000")
window.add(stack)
window.show_all()
if args.snapshot_loading:
    def capture_loading():
        import cairo
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, window.get_allocated_width(), window.get_allocated_height())
        window.draw(cairo.Context(surface))
        surface.write_to_png(str(args.snapshot_loading))
        print('Captured native window before first page load', flush=True)
        window.destroy()
        return False
    GLib.timeout_add(250, capture_loading)
Gtk.main()
if (args.check_return or args.check_recovery) and not returned_to_livi:
    result_code = 1
raise SystemExit(result_code)
