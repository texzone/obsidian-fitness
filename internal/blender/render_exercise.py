import os
import sys
import time
import shutil
import argparse
import subprocess

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
from exercises import EXERCISES


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--exercise", required=True, choices=list(EXERCISES.keys()))
    p.add_argument("--out-dir", required=True)
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=18)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--preview-only", action="store_true", help="Render only the 4 contact-sheet frames for rapid QA")
    return p.parse_args(argv)


def main():
    args = parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    seq_dir = f"/tmp/render_seq_{args.exercise}"
    if os.path.exists(seq_dir):
        shutil.rmtree(seq_dir)
    os.makedirs(seq_dir, exist_ok=True)

    t0 = time.time()
    scene, meta = EXERCISES[args.exercise](res=args.res, samples=args.samples, frame_end=args.frames)
    contact_frames = meta["contact_frames"]
    hero_frame = meta["hero_frame"]

    if args.preview_only:
        frame_paths = []
        for fnum in contact_frames:
            scene.frame_set(fnum)
            fpath = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
            frame_paths.append(fpath)
        hero_src = os.path.join(seq_dir, f"frame_{hero_frame:04d}.png")
        shutil.copy2(hero_src, os.path.join(args.out_dir, f"{args.exercise}_hero.png"))
        dt = time.time() - t0
        print(f"PREVIEW_DONE {args.exercise} ({len(contact_frames)} frames @ {args.res}x{args.res}): {dt:.2f}s")
    else:
        scene.frame_start = 1
        scene.frame_end = args.frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        # Copy peak contraction hero frame
        hero_src = os.path.join(seq_dir, f"frame_{hero_frame:04d}.png")
        hero_dst = os.path.join(args.out_dir, f"{args.exercise}_hero.png")
        shutil.copy2(hero_src, hero_dst)

        # Encode silky looping H.264 MP4 (hardware-decoded on every Android device via Media3)
        mp4_dst = os.path.join(args.out_dir, f"{args.exercise}.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "24",
                "-i", os.path.join(seq_dir, "frame_%04d.png"),
                "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
                "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                mp4_dst,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"FULL_RENDER_DONE {args.exercise} ({args.frames} frames @ {args.res}x{args.res}): render={dt_render:.2f}s, mp4={os.path.getsize(mp4_dst)} bytes")

    # Build 4-panel contact sheet via helper script
    contact_dst = os.path.join(args.out_dir, f"{args.exercise}_contact.png")
    c_paths = [os.path.join(seq_dir, f"frame_{f:04d}.png") for f in contact_frames]
    subprocess.run(
        [
            "python3", os.path.join(SCRIPT_DIR, "make_sheets.py"),
            "contact",
            "--title", meta["label"],
            "--frames", ",".join(str(f) for f in contact_frames),
            "--inputs", *c_paths,
            "--output", contact_dst,
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
