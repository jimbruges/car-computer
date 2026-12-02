# Orange LCD theme

LIVI 10.6.0 supports native UI colour overrides under **Settings → Appearance → UI Colors**, alongside dashboard layouts and palettes. This project adds a repeatable **Renault-inspired orange LCD** colour preset and a command to restore your previous appearance.

The preset changes the native navigation controls, settings and components that use LIVI's global colours. Some dashboard gauges use their own cluster palette, and some surfaces/dividers use fixed translucent colours. **Android Auto's projected interface is rendered by the phone and keeps its own styling.** CarPlay styling also has separate settings; CarPlay remains unavailable under this project's hardware constraint.

## Available now

| Preset / mode | Appearance |
| --- | --- |
| `renault-orange --mode dark` | Amber text and accents on a very dark warm background. Default mode. |
| `renault-orange --mode light` | Dark brown text on an orange background, recalling a backlit LCD. |
| `livi-default` | LIVI's standard colours with custom overrides cleared. |
| `restore` | The exact colours and dark-mode setting saved before the first theme switch. |

Run these commands **on the UNO Q as `arduino`**, while the display service is running:

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py list
python3 ~/unoq-car-computer/scripts/set-theme.py renault-orange
```

For the orange backlight treatment:

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py renault-orange --mode light
```

To restore your own previous appearance:

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py restore
```

Or select LIVI's built-in palette:

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py livi-default
```

Changes apply through LIVI's local IPC and are saved by LIVI; they do not require restarting projection. The preset sets native `darkMode` independently of the phone's appearance settings. You can switch between its two treatments through LIVI's **Appearance → Dark Mode** toggle.

The first switch saves **only eight colour fields and `darkMode`** to `~/.local/state/unoq-car-computer/appearance-before-theme.json` (or the equivalent under `XDG_STATE_HOME`). Later switches preserve that baseline. A successful restore removes it, so your next theme switch takes a new baseline. The backup is private to the board user and contains no paired devices, credentials or audio settings. An invalid/missing backup makes restore stop without changing the display.

On an existing installation, stage the latest repository with [the deployment command](setup.md#2-find-adb-and-stage-the-files). The theme files are included automatically; you do not need to rerun the root installer for a colour change. A fresh install keeps LIVI's normal palette until you select a theme.

## A fuller Renault-era LCD design

These are **original concept images**, not screenshots of the installed interface. The concept uses an original 5×7 dot-matrix alphabet, a narrow clock/status strip, large monochrome labels and rectangular touch controls. It is inspired by the era rather than a reproduction of a particular Renault unit.

| Dark amber | Orange backlight |
| --- | --- |
| ![Concept of an amber-on-dark LCD audio interface](themes/renault-dark.png) | ![Concept of a dark-on-orange backlit LCD audio interface](themes/renault-light.png) |

Open [the interactive concept](themes/preview.html) locally in your browser to switch LCD treatments and explore Audio, Vehicle and Settings pages. GitHub displays HTML source; download/open the file or use a local clone. It has no network dependencies and does not communicate with the car or board. The clock and connection labels are illustrative; vehicle readings remain `--` because there is no connected OBD adapter.

The **colour preset is implemented**. The concept's dot-matrix typography, status strip, page arrangement and buttons are **not implemented in the installed LIVI UI**. A full skin would require changes to LIVI's native Slint components and a rebuilt/pinned ARM64 application. Its Audio page could launch the existing projection interface, and its Vehicle page could consume the existing telemetry state with unavailable/stale readings shown as dashes. Android Auto would still retain the phone's interface when opened.

The PNG/SVG assets are generated from the same original scene by [render-preview.py](themes/render-preview.py); [preview.template.html](themes/preview.template.html) supplies the browser controls. To regenerate them on a development machine with Pillow installed:

```sh
python3 docs/themes/render-preview.py
```

No fonts, manufacturer logos or OEM artwork are bundled. Pillow is used only to build the documentation images, not to run the board.

## Configuration and validation

The palette is in [config/themes/renault-orange.json](../config/themes/renault-orange.json). The setter strictly allows the nine appearance keys, uses IPC protocol 11 from the pinned LIVI release and refuses incompatible protocols. It does not call `applySettings`, which would reconnect projection.

On December 2, 2026, the connected UNO Q accepted both treatments through live IPC and persisted the matching values to LIVI's configuration. Restore returned the exact original appearance in live state and on disk; all other configuration values were unchanged. The dark preset was then reapplied, retaining the original baseline. Twenty-four board tests passed, with the optional Cloud SDK test skipped because that SDK is not installed. This verifies configuration and rollback; the LCD concept remains a separate design study.

The corresponding pinned LIVI source is `native/crates/livi-ui-model/src/settings/schemas/appearance.rs` (settings), `native/crates/livi-ui-model/src/shell.rs` (colour selection), and `native/crates/livi-ui/ui/theme.slint` (native components' colour tokens), at the commit in [config/versions.json](../config/versions.json).

Run the focused IPC/isolation/rollback checks on a host:

```sh
python3 -m unittest discover -s tests -p 'test_themes.py' -v
```
