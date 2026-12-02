#!/usr/bin/env bash
# Read-only kernel routing diagnostics; root access is on the UNO Q only.
set -euo pipefail
[[ $(uname -m) == aarch64 ]] || { echo 'Run on the UNO Q.' >&2; exit 1; }
mkdir -p "$HOME/.local/state/unoq-car-computer"
RESULT="$HOME/.local/state/unoq-car-computer/speaker-routing.txt"
echo 'Reading kernel audio routing; any sudo password requested is for the UNO Q.'
sudo -v
{
  sudo sh -c 'for file in /sys/kernel/debug/asoc/*/dapm/* /sys/kernel/debug/asoc/*/*/dapm/*; do
    [ -f "$file" ] || continue
    case "${file##*/}" in LO|LO\ PGA|LO_RDAC|HPH*|RX0|RX1|RX_AIF1*|RX_AIF2*|RX\ INT0*|RX_CODEC_DMA_RX_0*|MM_DL1|MM_DL2|Line*|Headphone*)
      printf "\n%s\n" "$file"
      cat "$file"
      ;;
    esac
  done'
  cat /proc/asound/card0/pcm0p/sub0/status /proc/asound/card0/pcm1p/sub0/status
} > "$RESULT" 2>&1
echo "Saved $RESULT"
