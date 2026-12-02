#!/usr/bin/env python3
"""Change the pinned LIVI release's projection frame rate through local IPC."""
import argparse

from livi_ipc import action, connect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fps", type=int, choices=(30, 60))
    parser.add_argument("--resolution", choices=("full", "low"),
                        help="full: 1280x800; low: 800x500 (480p Android Auto tier)")
    parser.add_argument("--cluster", choices=("original", "light"),
                        help="original: 1280x720/60 fps; light: 800x480/30 fps auxiliary stream")
    parser.add_argument("--apply", action="store_true",
                        help="apply immediately; connected phones briefly reconnect")
    args = parser.parse_args()
    with connect("UNO Q projection settings") as (connection, _):
        patch = {"projectionFps": args.fps}
        if args.resolution:
            width, height = (1280, 800) if args.resolution == "full" else (800, 500)
            patch.update(projectionWidth=width, projectionHeight=height)
        if args.cluster:
            width, height, fps = ((1280, 720, 60) if args.cluster == "original"
                                  else (800, 480, 30))
            patch.update(clusterWidth=width, clusterHeight=height, clusterFps=fps)
        action(connection, 1, {"kind": "setConfig", "patch": patch})
        if args.apply:
            action(connection, 2, {"kind": "applySettings"})
    print(f"Saved {args.fps} fps. " + ("Applying now; phones may reconnect."
          if args.apply else "Reconnect the phone to apply."))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ConnectionError) as error:
        raise SystemExit(f"Could not change projection frame rate: {type(error).__name__}")
