#!/usr/bin/env bash
set -euo pipefail
# Direct DRM kiosk. LIVI rotates the display and input together from config.
export LIVI_HELPER_BIN=/usr/local/sbin/livi-helperd
export PATH=/usr/local/lib/unoq-car/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LIVI_COMPOSITOR_BACKEND=drm
# The QCM2290 display driver rejects the compressed/tiled modifiers selected
# by Mesa 26.1.6. Keep GPU rendering but use compatible linear buffers.
# Override explicitly after validating a future kernel/Mesa combination.
export FD_MESA_DEBUG="${FD_MESA_DEBUG:-noubwc,notile}"
exec "$HOME/LIVI/LIVI.AppImage"
