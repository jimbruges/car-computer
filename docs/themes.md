# Themes

[Overview](../README.md) · [Vehicle Console](vehicle-console.md)

## Vehicle Console themes

Tap **Theme** in the app header, or open **Settings → Appearance**. Both provide
the same touch picker. Changes apply immediately and save on the board in the
imported app’s `data/settings.json`, alongside mounting/source settings.
All fonts/assets are local, so theme selection works without internet.

| Preset | Appearance |
| --- | --- |
| **Renault LCD** | Orange LCD backlight, dark segmented numbers and matrix headings, inside a charcoal bezel. Default for a fresh app. |
| **Renault Night** | Amber lettering on a dim LCD with the same bezel and typography. |
| **Arduino** | Teal accents, clean system type and rounded controls. |
| **Rally** | Red accents, bright numbers and dark instruments. |
| **Ice** | Cool blue accents and a dark night palette. |
| **Classic Amber** | Original orange-on-dark console. |
| **Classic Backlight** | Original flat orange console. |

![Actual Vehicle Console theme comparison](screenshots/vehicle-console-themes.png)

*Captures of the same app on the UNO Q, December 3, 2026. Absent car readings
remain blank; the themes do not supply demonstration values.*

![Appearance settings on the UNO Q](screenshots/vehicle-console-settings-appearance.png)

The selected preset has a tick and outline. Appearance also saves the choice
for future windows and other browsers connected to the same app.

### Renault treatment

The Renault presets go beyond the earlier colour swap: a continuous LCD area
sits inside dark plastic-style controls, headings use original 5×7 matrix
lettering, and large numbers/clock use an original seven-segment font. LCD
sections are separated by fine rules rather than independent dark cards.
Body instructions retain readable system type and controls retain their touch
sizes. The backlight treatment has a static, subtle brightness variation.

These are adaptations of the 2000s Renault display style to the console’s
pages, rather than a replica of one radio or instrument cluster. No Renault
logo, OEM font or proprietary artwork is bundled. The two display fonts are
built by [build-console-fonts.py](../scripts/build-console-fonts.py), extending
this repository’s original LCD alphabet. `fontTools` is needed only to rebuild
fonts on a development computer, not to run or install the app.

The previous `dark` / `light` browser preferences remain supported and migrate
to the app’s persistent settings. Choosing a theme preserves calibration,
mounting, recording state and host Bluetooth/audio settings.

For screenshots or a temporary comparison on the board:

```sh
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --page vehicle --theme renault-lcd
python3 ~/unoq-car-computer/scripts/open-vehicle-console.py --page vehicle --theme arduino
```

`--theme` affects that window only and does not overwrite the saved appearance.
Theme IDs are `renault-lcd`, `renault-night`, `arduino`, `rally`, `ice`, `dark`
and `light`. Close the existing console window before opening another.

## LIVI’s native colours

Vehicle Console themes are separate from LIVI. The pinned stock LIVI UI supports
native colour overrides; the provided `set-theme.py` applies them without a
fork. It does not add the console’s custom fonts or layout to LIVI.
Android Auto is rendered by the phone and retains its own styling.

Run on the UNO Q as `arduino`, while LIVI is running:

```sh
python3 ~/unoq-car-computer/scripts/set-theme.py renault-orange
python3 ~/unoq-car-computer/scripts/set-theme.py renault-orange --mode light
python3 ~/unoq-car-computer/scripts/set-theme.py restore
```

| Command | Result |
| --- | --- |
| `renault-orange` | Amber native text/accents on dark. |
| `renault-orange --mode light` | Dark text on orange. |
| `livi-default` | Clear custom colour overrides. |
| `restore` | Restore the exact native appearance saved before the first switch. |
| `list` | List native presets. |

The setter allows only eight colour fields and `darkMode`, uses the pinned IPC
protocol and does not call `applySettings` or reconnect projection. The first
switch saves a private appearance-only backup at
`~/.local/state/unoq-car-computer/appearance-before-theme.json`. Restore removes
that baseline after success; audio/phone/Wi-Fi settings are not backed up or
changed by this tool. A fresh base install keeps LIVI’s normal palette.

Both native treatments and exact rollback were verified through live state and
saved configuration on December 2, 2026. Some stock dashboard gauges/dividers
have their own colours; a full native LIVI skin still requires a custom UI build.
[Native palette](../config/themes/renault-orange.json) · [Native theme tests](../tests/test_themes.py).

## Earlier design study

The [interactive LCD concept](themes/preview.html) and its PNG/SVG assets are an
earlier standalone design study, with illustrative clock/source labels. They
do not communicate with the board. The Vehicle Console screenshots above show
the implemented app; the older concept is not a screenshot or a native LIVI skin.
Regenerate that study with `python3 docs/themes/render-preview.py` and Pillow.
