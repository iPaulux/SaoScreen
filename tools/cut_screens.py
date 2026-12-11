"""Extract screenshots from a video file for the bot.

Saves one frame every STEP seconds as 0.jpg, 1.jpg, 2.jpg... in the output folder.

    pip install opencv-python
    python tools/cut_screens.py episode1.mp4 screen/ep1
    python tools/cut_screens.py movie.mkv screen/ep97 --step 5 --png
"""

import argparse
from pathlib import Path

import cv2  # pylint: disable=import-error


def cut(video, out_dir, step, ext):
    out_dir.mkdir(parents=True, exist_ok=True)
    cam = cv2.VideoCapture(str(video))
    if not cam.isOpened():
        raise SystemExit(f"Can't open {video}")
    fps = cam.get(cv2.CAP_PROP_FPS) or 24
    every = max(1, round(step * fps))

    frame_index, saved = 0, 0
    while True:
        ok, frame = cam.read()
        if not ok:
            break
        if frame_index % every == 0:
            cv2.imwrite(str(out_dir / f"{saved}{ext}"), frame)
            saved += 1
        frame_index += 1
    cam.release()
    print(f"{saved} screenshots saved in {out_dir}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path, help="video file (mp4, mkv...)")
    parser.add_argument("out_dir", type=Path, help="output folder, e.g. screen/ep1")
    parser.add_argument("--step", type=float, default=5, help="seconds between frames (5)")
    parser.add_argument("--png", action="store_true", help="save .png instead of .jpg")
    args = parser.parse_args()
    cut(args.video, args.out_dir, args.step, ".png" if args.png else ".jpg")


if __name__ == "__main__":
    main()
