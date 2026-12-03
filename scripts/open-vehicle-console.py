#!/usr/bin/env python3
"""Open the independent App Lab UI over LIVI's Wayland compositor."""
import os
import argparse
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
parser.add_argument("--page", choices=("vehicle", "motion", "diagnostics", "recordings", "settings"), default="vehicle")
parser.add_argument("--setting", choices=("obd", "audio", "sensor", "appearance"), default="obd", help="settings category to capture")
parser.add_argument("--check-ui", action="store_true", help="exercise page/theme controls and exit after checking the live UI")
parser.add_argument("--check-return", action="store_true", help="also verify the Return to LIVI button closes this window")
parser.add_argument("--check-recovery", action="store_true", help="verify native recovery/exit after an externally induced backend outage")
parser.add_argument("--theme", choices=("renault-lcd", "renault-night", "arduino", "rally", "ice", "dark", "light"), help="select colours for this window without changing the saved preference")
parser.add_argument("--check-download", action="store_true", help="verify the first recorded session downloads as CSV")
args = parser.parse_args()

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
window.set_decorated(False)
health_stop = threading.Event()
def destroyed(*_):
    health_stop.set()
    Gtk.main_quit()
window.connect("destroy", destroyed)
result_code = 0
returned_to_livi = False
manager = WebKit2.UserContentManager()
manager.register_script_message_handler("vehicleWindow")
def return_to_livi(*_):
    global returned_to_livi
    returned_to_livi = True
    # Native exit is independent of the App Lab backend and its host socket.
    def leave():
        try:
            open_page("projection")
        except (OSError, ValueError):
            pass
        GLib.idle_add(window.destroy)
    threading.Thread(target=leave, daemon=True).start()
manager.connect("script-message-received::vehicleWindow", return_to_livi)
view = WebKit2.WebView.new_with_user_content_manager(manager)
stack = Gtk.Stack()
stack.set_name("vehicle-console-shell")
stack.add_named(view, "console")
recovery = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
recovery.set_name("vehicle-recovery")
css = Gtk.CssProvider()
css.load_from_data(b"#vehicle-console-shell {background-color:#130b05;} #vehicle-recovery {color:#ffb047;} #vehicle-recovery button {color:#ffb047; background-image:none; background-color:#211306; border:1px solid #794918; border-radius:0; padding:12px;}")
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
    stack.set_visible_child_name("recovery")
    return True  # Suppress WebKit's error page, which has no exit control.
view.connect("load-failed", web_failure)
def health_changed(ready):
    global web_failed
    if health_stop.is_set():
        return False
    retry.set_sensitive(ready)
    if not ready:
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
    match = re.fullmatch(r"/api/recordings/([0-9a-f]{32})\.csv", uri.path)
    if uri.hostname != "127.0.0.1" or uri.port != 7000 or not match:
        download.cancel()
        return
    destination = Path.home() / "Downloads/VehicleConsole" / f"motion-{match[1]}.csv"
    destination.parent.mkdir(parents=True, exist_ok=True)
    def decide(item, suggested):
        item.set_allow_overwrite(True)
        item.set_destination(destination.as_uri())
        return True
    def finished(item):
        print(f"Saved CSV: {destination}")
        view.evaluate_javascript("toast(" + json.dumps(f"Saved CSV to {destination}") + ")", -1, None, None, None, None, None)
        if args.check_download:
            finish_check()
    def failed(item, error):
        global result_code
        print(f"CSV download failed: {error}")
        if args.check_download:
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

if args.snapshot or args.check_ui or args.check_return or args.check_recovery or args.check_download or args.page != "vehicle" or args.theme:
    def ready():
        if args.check_recovery:
            global result_code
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
            if args.check_download:
                view.evaluate_javascript("document.querySelector('#runs a')?.click()", -1, None, None, None, None, None)
                def not_downloaded():
                    global result_code
                    result_code = 1
                    print("CSV download did not complete")
                    window.destroy()
                    return False
                GLib.timeout_add_seconds(10, not_downloaded)
            elif args.snapshot:
                GLib.timeout_add(300, capture)
            elif args.check_ui or args.check_return:
                finish_check()
        source = """(() => {
          const checks = {online: state.online, liveState: state.data?.schema === 1};
          for (const page of ['vehicle','motion','diagnostics','recordings','settings']) {
            document.querySelector(`[data-page="${page}"]`).click();
            checks[page] = !document.getElementById(page).hidden && state.page === page;
          }
          const before = state.theme;
          document.getElementById('theme').click();
          checks.themePicker = !document.getElementById('theme-dialog').hidden && document.querySelectorAll('#theme-dialog [data-theme-option]').length === CONSOLE_THEMES.length;
          document.getElementById('theme-close').click();
          checks.theme = state.theme === before && document.getElementById('theme-dialog').hidden;
          checks.stopControl = document.querySelector('#recordings [data-action="record_stop"]').disabled === !state.data?.recording.active;
          for (const category of ['obd','audio','sensor','appearance']) {
            document.querySelector(`[data-setting="${category}"]`).click();
            checks[`settings_${category}`] = !document.getElementById(`settings-${category}`).hidden && state.setting === category;
          }
          checks.deviceSettings = state.data?.settings?.available === true;
          checks.bluetoothStatus = state.data?.settings?.bluetooth?.available === true;
          checks.audioOutputs = state.data?.settings?.audio?.outputs?.length > 0;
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
          for (const theme of CONSOLE_THEMES) {
            state.theme=theme.id;showTheme();
            const css=getComputedStyle(document.documentElement);
            const colour=css.getPropertyValue('--ink').trim();
            let fits=true;
            for (const page of ['vehicle','motion','diagnostics','recordings','settings']) {
              setPage(page);
              fits = fits && document.documentElement.scrollWidth <= window.innerWidth;
            }
            checks[`palette_${theme.id}`]=!!colour && document.documentElement.dataset.theme===theme.id;
            checks[`layout_${theme.id}`]=fits;
          }
          state.theme=before;state.themeOverride=originalOverride;showTheme();
          checks.matrixFont=document.fonts.check('21px "Vehicle LCD Matrix"');
          checks.segmentFont=document.fonts.check('68px "Vehicle LCD Segments"');
          setSetting(__CATEGORY__);
          if (__THEME__) {state.themeOverride = true;state.theme = __THEME__;showTheme();document.getElementById('theme-save-status').textContent='Preview for this window · saved theme unchanged.';}
          setPage(__PAGE__);
          return JSON.stringify(checks);
        })()""".replace("__PAGE__", json.dumps(args.page)).replace("__THEME__", json.dumps(args.theme)).replace("__CATEGORY__", json.dumps(args.setting))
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
        view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, saved, None)
        return False
    GLib.timeout_add_seconds(5, ready)
view.load_uri("http://127.0.0.1:7000")
window.add(stack)
window.show_all()
Gtk.main()
if (args.check_return or args.check_recovery) and not returned_to_livi:
    result_code = 1
raise SystemExit(result_code)
