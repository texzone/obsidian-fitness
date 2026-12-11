import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time

STORE_ROOT = "/cursor/stores/bc-0ca243f5-6832-4372-945d-8bcd23218786"
BLENDER_DIR = os.path.join(STORE_ROOT, "internal", "blender")
SLICES_DIR = os.path.join(BLENDER_DIR, "slices")
EXERCISES_OUT_DIR = os.path.join(STORE_ROOT, "media", "exercises")
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_core_v2.png")
MANIFEST_PATH = os.path.join(SLICES_DIR, "core_v2_manifest.json")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_core_v2.png"
PREFLIGHT_DIR = "/tmp/core_v2_preflight_frames"
QA_FRAMES_DIR = "/tmp/core_v2_qa_frames"

CORE_V2_EXERCISE_IDS = [
    "hanging-leg-raise",
    "ab-wheel-rollout",
    "decline-bench-crunch",
    "reverse-crunch",
    "hollow-body-hold",
    "low-to-high-cable-woodchopper",
    "dumbbell-suitcase-carry",
    "weighted-russian-twist",
    "landmine-rotation",
    "cable-side-bend",
    "weighted-dead-bug",
    "mountain-climbers",
]

EXERCISE_V2_META = {
    "hanging-leg-raise": {
        "title": "HANGING LEG RAISE",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Forearms",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "ab-wheel-rollout": {
        "title": "KNEELING AB WHEEL ROLLOUT",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Lats, Front Delt, Glutes",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "decline-bench-crunch": {
        "title": "DECLINE BENCH CRUNCH",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "reverse-crunch": {
        "title": "LYING REVERSE CRUNCH",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "hollow-body-hold": {
        "title": "HOLLOW BODY HOLD",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Quads",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "low-to-high-cable-woodchopper": {
        "title": "LOW-TO-HIGH CABLE WOODCHOPPER",
        "subtitle": "Primary: Obliques, Abs  •  Secondary: Front Delt, Glutes",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "dumbbell-suitcase-carry": {
        "title": "DUMBBELL SUITCASE CARRY",
        "subtitle": "Primary: Obliques, Abs  •  Secondary: Forearms, Upper Traps, Glutes",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "weighted-russian-twist": {
        "title": "WEIGHTED RUSSIAN TWIST",
        "subtitle": "Primary: Obliques, Abs",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "landmine-rotation": {
        "title": "LANDMINE CORE ROTATION",
        "subtitle": "Primary: Obliques, Abs  •  Secondary: Front Delt, Glutes",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "cable-side-bend": {
        "title": "STANDING CABLE SIDE BEND",
        "subtitle": "Primary: Obliques  •  Secondary: Abs, Forearms",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
    "weighted-dead-bug": {
        "title": "WEIGHTED DUMBBELL DEAD BUG",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Front Delt",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 13,
    },
    "mountain-climbers": {
        "title": "MOUNTAIN CLIMBERS",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Front Delt, Quads",
        "contact_frames": [1, 13, 25, 37],
        "hero_frame": 25,
    },
}


# ---------------------------------------------------------------------------
# System-Python utilities: 4-frame QA sheet, WebP export, ffprobe + decode QA
# ---------------------------------------------------------------------------


def _load_font(size, bold=True):
    from PIL import ImageFont

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_qa_sheet_4frame(frame_dir, output_path, header_title, tile_size=220, exercise_ids=None):
    """Build a 4-keyframes-per-exercise labeled QA grid across all 12 v2 core exercises."""
    from PIL import Image, ImageDraw

    ex_ids = exercise_ids or CORE_V2_EXERCISE_IDS
    cols = 2
    rows = (len(ex_ids) + cols - 1) // cols

    pad = 16
    inner_gap = 6
    header_h = 72
    card_header_h = 42
    card_footer_h = 22
    card_w = tile_size * 4 + inner_gap * 3 + 16
    card_h = card_header_h + tile_size + card_footer_h + 10

    total_w = pad + cols * (card_w + pad)
    total_h = header_h + rows * (card_h + pad) + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_header = _load_font(24, bold=True)
    f_sub = _load_font(12, bold=False)
    f_title = _load_font(15, bold=True)
    f_meta = _load_font(11, bold=False)
    f_badge = _load_font(11, bold=True)

    draw.rectangle([pad, 16, pad + 5, 54], fill=(0, 229, 255))
    draw.text((pad + 16, 15), header_title, fill=(242, 246, 255), font=f_header)
    draw.text(
        (pad + 16, 44),
        f"CORE V2 SLICE ({len(ex_ids)} EXERCISES)  •  4 KEYFRAMES PER EXERCISE (F01 / F13 / F25 / F37)",
        fill=(130, 148, 175),
        font=f_sub,
    )

    for idx, ex_id in enumerate(ex_ids):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (card_w + pad)
        y0 = header_h + r * (card_h + pad)

        meta = EXERCISE_V2_META[ex_id]
        draw.rounded_rectangle(
            [x0, y0, x0 + card_w, y0 + card_h],
            radius=10,
            fill=(14, 18, 26),
            outline=(36, 46, 64),
            width=1,
        )
        draw.text((x0 + 10, y0 + 6), f"{idx + 1:02d}. {meta['title']}  ({ex_id})", fill=(242, 246, 255), font=f_title)
        draw.text((x0 + 10, y0 + 24), meta["subtitle"], fill=(0, 200, 235), font=f_meta)

        for sub_i, fnum in enumerate(meta["contact_frames"]):
            fpath = os.path.join(frame_dir, f"{ex_id}_f{fnum:02d}.png")
            tx = x0 + 8 + sub_i * (tile_size + inner_gap)
            ty = y0 + card_header_h
            if os.path.exists(fpath):
                im = Image.open(fpath).convert("RGB").resize((tile_size, tile_size), Image.Resampling.LANCZOS)
                canvas.paste(im, (tx, ty))
            else:
                draw.rectangle([tx, ty, tx + tile_size, ty + tile_size], fill=(35, 16, 20))
                draw.text((tx + 12, ty + tile_size // 2), "MISSING", fill=(255, 90, 90), font=f_title)
            is_hero = fnum == meta["hero_frame"]
            outline_col = (0, 229, 255) if is_hero else (40, 52, 72)
            draw.rectangle([tx - 1, ty - 1, tx + tile_size, ty + tile_size], outline=outline_col, width=1)
            tag = f"F{fnum:02d} • HERO" if is_hero else f"F{fnum:02d}"
            draw.text((tx + 4, ty + tile_size + 4), tag, fill=(0, 229, 255) if is_hero else (140, 160, 188), font=f_badge)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def convert_png_to_webp(png_path, webp_path, quality=82):
    from PIL import Image

    im = Image.open(png_path).convert("RGB")
    os.makedirs(os.path.dirname(webp_path), exist_ok=True)
    im.save(webp_path, "WEBP", quality=quality, method=6)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ffprobe_and_verify_video(path):
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,nb_frames,r_frame_rate,codec_name,profile,level,pix_fmt",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_s = float(info["format"]["duration"])
    res = {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "r_frame_rate": stream.get("r_frame_rate"),
        "codec": stream.get("codec_name"),
        "profile": stream.get("profile"),
        "level": int(stream.get("level", 0)),
        "pix_fmt": stream.get("pix_fmt"),
        "durationMs": int(round(dur_s * 1000.0)),
    }
    assert res["width"] == 640 and res["height"] == 640, f"Bad dims {path}: {res}"
    assert res["nb_frames"] == 48 and res["r_frame_rate"] == "24/1", f"Bad fps/frames {path}: {res}"
    assert res["durationMs"] == 2000, f"Bad duration {path}: {res}"
    assert res["codec"] == "h264" and res["profile"] == "High" and res["level"] == 41 and res["pix_fmt"] == "yuv420p", f"Bad codec {path}: {res}"

    # Full decode integrity check
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True, text=True)
    assert dec.returncode == 0 and not dec.stderr.strip(), f"ffmpeg decode error on {path}: {dec.stderr}"
    return res


def write_manifest_and_qa():
    from PIL import Image

    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    entries = []
    for ex_id in CORE_V2_EXERCISE_IDS:
        mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        if not os.path.exists(mp4_path):
            raise FileNotFoundError(f"Missing rendered MP4: {mp4_path}")
        if not os.path.exists(thumb_path):
            raise FileNotFoundError(f"Missing rendered WebP thumb: {thumb_path}")

        probe = _ffprobe_and_verify_video(mp4_path)
        im = Image.open(thumb_path)
        assert im.format == "WEBP" and im.size == (640, 640), f"Bad WebP {thumb_path}: {im.format} {im.size}"

        entries.append(
            {
                "id": ex_id,
                "mp4Path": mp4_path,
                "mp4Bytes": os.path.getsize(mp4_path),
                "mp4Sha256": _sha256_file(mp4_path),
                "thumbPath": thumb_path,
                "thumbBytes": os.path.getsize(thumb_path),
                "thumbSha256": _sha256_file(thumb_path),
                "durationMs": probe["durationMs"],
                "width": probe["width"],
                "height": probe["height"],
            }
        )

    with open(MANIFEST_PATH, "w") as f:
        json.dump(entries, f, indent=2)
    print(f"MANIFEST_WRITTEN {MANIFEST_PATH} ({len(entries)} exercises)")

    build_qa_sheet_4frame(
        QA_FRAMES_DIR,
        QA_SHEET_PATH,
        "OBSIDIAN FIT  •  CORE V2 STUDIO QA SHEET",
        tile_size=220,
    )


# ---------------------------------------------------------------------------
# Blender 4.2.23 LTS Helpers & New v2 Core Props (read-only reuse of v1)
# ---------------------------------------------------------------------------


def _blender_imports():
    if BLENDER_DIR not in sys.path:
        sys.path.insert(0, BLENDER_DIR)
    if SLICES_DIR not in sys.path:
        sys.path.insert(0, SLICES_DIR)
    import bpy
    from mathutils import Euler, Vector
    import studio_setup
    import mannequin_builder
    import equipment_props
    import rig_pose
    import slice_core

    return bpy, Vector, Euler, studio_setup, mannequin_builder, equipment_props, rig_pose, slice_core


def _attach_prop(prop, target_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    _, Vector, Euler, _, _, _, _, _ = _blender_imports()
    prop.parent = target_obj
    prop.location = Vector(local_offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")


def build_pullup_frame(bar_z=2.28):
    """Commercial Obsidian overhead steel pull-up bar frame with knurled grips and floor stabilizers."""
    bpy, Vector, _, _, _, eq, _, _ = _blender_imports()
    mats = eq.get_gym_materials()

    root = bpy.data.objects.new("PullupFrameRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy H-frame floor base with rubber end-caps
    for sx in (-1, 1):
        eq._add_beveled_box(f"PU_BaseRail_{sx}", (sx * 0.58, 0.0, 0.032), (0.075, 0.92, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        for sy in (-1, 1):
            eq._add_beveled_box(
                f"PU_FootCap_{sx}_{sy}",
                (sx * 0.58, sy * 0.46, 0.026),
                (0.088, 0.060, 0.052),
                mats["rubber"],
                bevel_width=0.008,
                parent=root,
            )
        # Tall vertical steel uprights
        eq._add_beveled_box(f"PU_Upright_{sx}", (sx * 0.58, 0.0, bar_z * 0.5 + 0.04), (0.074, 0.074, bar_z + 0.06), mats["steel"], bevel_width=0.007, parent=root)
        # Front & rear diagonal base stabilizer gussets (angled inward from base rail into upright)
        for sy in (-1, 1):
            eq._add_beveled_box(
                f"PU_Gusset_{sx}_{sy}",
                (sx * 0.58, sy * 0.16, 0.19),
                (0.050, 0.050, 0.42),
                mats["steel"],
                bevel_width=0.005,
                rot=(sy * math.radians(38.0), 0.0, 0.0),
                parent=root,
            )
        # Top gusset brackets bracing diagonally from upright up into overhead pull-up bar
        eq._add_beveled_box(
            f"PU_TopBracket_{sx}",
            (sx * 0.48, 0.0, bar_z - 0.10),
            (0.044, 0.044, 0.25),
            mats["steel"],
            bevel_width=0.004,
            rot=(0.0, sx * math.radians(-45.0), 0.0),
            parent=root,
        )
        # Cyan accent ring on upper column collar
        eq._add_cyl(f"PU_CollarAccent_{sx}", (sx * 0.54, 0.0, bar_z), 0.028, 0.012, mats["accent"], verts=24, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=root)
        # Matte textured grip sleeves at shoulder width
        eq._add_cyl(f"PU_GripSleeve_{sx}", (sx * 0.24, 0.0, bar_z), 0.0205, 0.22, mats["rubber"], verts=24, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.003, parent=root)

    # Rear low crossbar linking uprights cleanly behind athlete
    eq._add_beveled_box("PU_RearCross", (0.0, 0.38, 0.032), (1.16, 0.070, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    # Brushed-chrome overhead pull-up bar
    eq._add_cyl("PU_MainBar", (0.0, 0.0, bar_z), 0.017, 1.18, mats["chrome"], verts=28, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=root)
    return root


def build_ab_wheel(wheel_ctrl):
    """Commercial dual-handle matte-black ab wheel roller with cyan rim accent & spinning tire."""
    bpy, Vector, _, _, _, eq, _, _ = _blender_imports()
    mats = eq.get_gym_materials()

    # Spinning wheel sub-empty so the tire visibly rolls while handles stay upright
    spin_empty = bpy.data.objects.new("AbWheelSpin", None)
    spin_empty.parent = wheel_ctrl
    bpy.context.scene.collection.objects.link(spin_empty)

    # Outer rubber tire (radius 0.095m, width 0.056m)
    eq._add_cyl("AW_Tire", (0.0, 0.0, 0.0), 0.095, 0.056, mats["rubber"], verts=40, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.008, parent=spin_empty)
    # Inner anodized steel hub + glowing electric-cyan rim accents
    eq._add_cyl("AW_Hub", (0.0, 0.0, 0.0), 0.062, 0.062, mats["steel"], verts=32, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.003, parent=spin_empty)
    for sx in (-1, 1):
        eq._add_cyl(f"AW_CyanRim_{sx}", (sx * 0.031, 0.0, 0.0), 0.056, 0.004, mats["accent"], verts=32, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.001, parent=spin_empty)

    # Continuous brushed-chrome axle + ergonomic twin rubber handles
    eq._add_cyl("AW_Axle", (0.0, 0.0, 0.0), 0.013, 0.36, mats["chrome"], verts=20, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=wheel_ctrl)
    for sx in (-1, 1):
        eq._add_cyl(f"AW_Grip_{sx}", (sx * 0.125, 0.0, 0.0), 0.0195, 0.125, mats["rubber"], verts=24, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.004, parent=wheel_ctrl)
        eq._add_cyl(f"AW_EndCap_{sx}", (sx * 0.190, 0.0, 0.0), 0.021, 0.012, mats["chrome"], verts=20, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=wheel_ctrl)

    return spin_empty


def build_decline_ab_bench(angle_deg=25.0):
    """Commercial 25-deg decline abdominal bench along Y (-Y high knee/roller end, +Y low head end).
    Returns root and exact pad top-surface anchor helper info.
    """
    bpy, Vector, _, _, _, eq, _, _ = _blender_imports()
    mats = eq.get_gym_materials()

    root = bpy.data.objects.new("DeclineBenchRoot", None)
    bpy.context.scene.collection.objects.link(root)

    rad = math.radians(angle_deg)
    pad_center = Vector((0.0, 0.10, 0.42))
    # Tilting -rad around X maps local -Y -> UP (+Z) and local +Y -> DOWN (-Z)!
    pad_rot = (-rad, 0.0, 0.0)

    # Cushioned leather decline board (length 1.24m, width 0.34m, thickness 0.066m)
    eq._add_beveled_box("DB_Pad", pad_center, (0.34, 1.24, 0.066), mats["leather"], bevel_width=0.018, segments=4, rot=pad_rot, parent=root)
    # Under-pad steel spine beam running along incline
    spine_off = Vector((0.0, -math.sin(rad) * 0.055, -math.cos(rad) * 0.055))
    eq._add_beveled_box("DB_Spine", pad_center + spine_off, (0.074, 1.16, 0.058), mats["steel"], bevel_width=0.006, rot=pad_rot, parent=root)

    # High-end vertical support tower (Y = -0.46) & low-end rear foot post (Y = +0.58)
    eq._add_beveled_box("DB_HighPost", (0.0, -0.46, 0.34), (0.072, 0.072, 0.64), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("DB_LowPost", (0.0, 0.58, 0.10), (0.070, 0.070, 0.16), mats["steel"], bevel_width=0.006, parent=root)
    # Floor base spine & wide T-feet with rubber caps
    eq._add_beveled_box("DB_FloorSpine", (0.0, 0.04, 0.030), (0.076, 1.18, 0.056), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("DB_FrontFoot", (0.0, -0.52, 0.030), (0.54, 0.072, 0.054), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("DB_RearFoot", (0.0, 0.60, 0.030), (0.52, 0.072, 0.054), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(f"DB_CapF_{sx}", (sx * 0.27, -0.52, 0.025), (0.050, 0.084, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        eq._add_beveled_box(f"DB_CapR_{sx}", (sx * 0.26, 0.60, 0.025), (0.050, 0.084, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # Upper knee-drape foam rollers (Y = -0.49, Z = 0.72) & lower ankle-hook foam rollers (Y = -0.66, Z = 0.43)
    eq._add_beveled_box("DB_RollerArm", (0.0, -0.575, 0.575), (0.052, 0.052, 0.35), mats["steel"], bevel_width=0.005, rot=(math.radians(-30.0), 0.0, 0.0), parent=root)
    for name, ry, rz in (("Knee", -0.49, 0.72), ("Ankle", -0.66, 0.43)):
        eq._add_cyl(f"DB_{name}Bar", (0.0, ry, rz), 0.015, 0.52, mats["chrome"], verts=20, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=root)
        for sx in (-1, 1):
            eq._add_cyl(f"DB_{name}Roller_{sx}", (sx * 0.16, ry, rz), 0.048, 0.18, mats["leather"], verts=26, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.014, parent=root)

    # Subtle cyan angle-selector pin on high post
    eq._add_cyl("DB_Pin", (0.044, -0.46, 0.46), 0.011, 0.036, mats["accent"], verts=16, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=root)
    return root


def build_landmine_barbell(pivot_loc, bar_ctrl):
    """Commercial floor landmine anchor + rigid Olympic barbell with single obsidian bumper plate tracking bar_ctrl."""
    bpy, Vector, _, _, _, eq, _, _ = _blender_imports()
    mats = eq.get_gym_materials()

    base_root = bpy.data.objects.new("LandmineBaseRoot", None)
    base_root.location = Vector(pivot_loc)
    bpy.context.scene.collection.objects.link(base_root)

    # Heavy weighted steel anchor base plate + swivel clevis
    eq._add_beveled_box("LM_BasePlate", (0.0, 0.0, 0.022), (0.44, 0.44, 0.044), mats["steel"], bevel_width=0.007, parent=base_root)
    eq._add_beveled_box("LM_Clevis", (0.0, 0.0, 0.068), (0.10, 0.12, 0.070), mats["steel"], bevel_width=0.006, parent=base_root)
    eq._add_cyl("LM_PivotPin", (0.0, 0.0, 0.080), 0.014, 0.12, mats["chrome"], verts=18, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=base_root)
    eq._add_cyl("LM_BaseAccent", (0.0, 0.21, 0.024), 0.008, 0.24, mats["accent"], verts=16, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=base_root)

    # Rigid tracking barbell pivot Empty at exact swivel joint (points local +Y straight at bar_ctrl!)
    bar_pivot = bpy.data.objects.new("LandmineBarPivot", None)
    bar_pivot.location = Vector((pivot_loc[0], pivot_loc[1], pivot_loc[2] + 0.080))
    bpy.context.scene.collection.objects.link(bar_pivot)

    c_trk = bar_pivot.constraints.new(type="TRACK_TO")
    c_trk.target = bar_ctrl
    c_trk.track_axis = "TRACK_Y"
    c_trk.up_axis = "UP_Z"

    # Build Olympic barbell along local +Y of bar_pivot (compact studio scale ~1.70m, hand grip centered at Y=1.62m!)
    # 1. Steel landmine receiver sleeve (Y = 0.00..0.30m)
    eq._add_cyl("LM_Receiver", (0.0, 0.15, 0.0), 0.032, 0.30, mats["steel"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
    # 2. 28mm Olympic chrome shaft (Y = 0.30..1.26m)
    eq._add_cyl("LM_Shaft", (0.0, 0.78, 0.0), 0.0145, 0.98, mats["chrome"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.001, parent=bar_pivot)
    # 3. 50mm Olympic loading sleeve (Y = 1.26..1.71m)
    eq._add_cyl("LM_SleeveCollar", (0.0, 1.27, 0.0), 0.034, 0.028, mats["chrome"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
    eq._add_cyl("LM_Sleeve", (0.0, 1.49, 0.0), 0.025, 0.44, mats["chrome"], verts=28, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
    # 4. Commercial 10kg beveled obsidian bumper plate at Y = 1.35m + cyan inlay ring + lock collar
    eq._add_cyl("LM_BumperPlate", (0.0, 1.35, 0.0), 0.200, 0.046, mats["rubber"], verts=40, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.009, parent=bar_pivot)
    eq._add_cyl("LM_BumperHub", (0.0, 1.35, 0.0), 0.056, 0.050, mats["steel"], verts=28, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
    eq._add_cyl("LM_BumperStripe", (0.0, 1.374, 0.0), 0.142, 0.003, mats["accent"], verts=36, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.001, parent=bar_pivot)
    eq._add_cyl("LM_LockCollar", (0.0, 1.405, 0.0), 0.036, 0.032, mats["steel"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.004, parent=bar_pivot)
    # 5. Subtle dark knurled grip band at free sleeve tip (Y = 1.54..1.70m)
    eq._add_cyl("LM_GripTip", (0.0, 1.62, 0.0), 0.0265, 0.15, mats["rubber"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.004, parent=bar_pivot)

    return base_root, bar_pivot


# ---------------------------------------------------------------------------
# 12 v2 Core Exercise Scene Builders
# ---------------------------------------------------------------------------


def build_hanging_leg_raise(res=640, samples=16, frame_end=48):
    """Hanging Leg Raise: overhead pull-up bar dead hang -> controlled leg lift past horizontal + pelvic curl."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques", "forearms"),
    )
    sc._set_secondary_glow(mat, 0.58)

    build_pullup_frame(bar_z=2.28)

    # Dead hang cleanly beneath bar: shoulders at Z≈1.78, overhead wrists reach bar at Z=2.28, feet at Z≈0.42
    arm.location = Vector((0.0, 0.0, 0.34))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Active depressed scapulae away from ears, neutral gaze straight ahead
    rp.set_pose_bone_rot(arm, "clavicle_l", (0, 0, -4))
    rp.set_pose_bone_rot(arm, "clavicle_r", (0, 0, 4))
    rp.set_pose_bone_rot(arm, "neck_01", (2, 0, 0))

    # Shoulder-width overhand grip locked squarely onto overhead pull-up bar
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.24, -0.01, 2.27))
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.34, -0.35, 1.98))
        rp.set_finger_grip(arm, side.lower(), 0.94)

    # Seamless 48f leg raise loop with zero torso swing & visible posterior pelvic curl at top (F23..27)
    for f, pel_x, sp1_x, sp2_x, fy, fz, ky, kz, frot in (
        (1,    0,  0, 0,  0.00, 0.42, -0.60, 0.88, 10),
        (13,  -7,  7, 2, -0.56, 0.72, -0.92, 1.24, 14),
        (23, -18, 17, 6, -0.82, 1.44, -0.62, 1.88, 18),
        (27, -18, 17, 6, -0.82, 1.44, -0.62, 1.88, 18),
        (37,  -7,  7, 2, -0.56, 0.72, -0.92, 1.24, 14),
        (49,   0,  0, 0,  0.00, 0.42, -0.60, 0.88, 10),
    ):
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (pel_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2_x, 0, 0))
        for side, sx in (("L", 1.0), ("R", -1.0)):
            rp.keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.09, fy, fz))
            rp.keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.11, ky, kz))
            rp.keyframe_pose_bone_rot(arm, f"foot_{side.lower()}", f, (frot, 0, 0))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.35), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    # 3/4 front-right framing entire overhead pull-up station, active shoulders, and horizontal-plus leg lift
    studio.setup_camera((-2.62, -2.02, 1.56), (0.0, -0.14, 1.28), lens=40.0)
    return scene


def build_ab_wheel_rollout(res=640, samples=16, frame_end=48):
    """Kneeling Ab Wheel Rollout: simultaneous hip-and-shoulder glide from kneeling to long taut plank line."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques", "lats", "front_delt", "glutes"),
    )
    sc._set_secondary_glow(mat, 0.56)

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.24, width=0.80, thickness=0.022)

    wheel_z = 0.022 + 0.095  # mat top + wheel radius = 0.117m
    wheel_ctrl = rp.create_empty("AbWheelCtrl", (0.0, 0.14, wheel_z))
    spin_empty = build_ab_wheel(wheel_ctrl)

    # Fixed knee anchor on mat at Y=+0.56, Z=0.088; thigh length ≈ 0.448m.
    # Helper computes exact armature world location for any (thigh_pitch_deg, torso_pitch_deg) so hip stays at
    # exact fixed distance 0.448m from the planted knees -> ZERO knee slide or mat clipping!
    knee_y, knee_z = 0.56, 0.088
    thigh_len = 0.448
    hip_rest_z = 0.969

    def _arm_transform(thigh_deg, torso_deg):
        tr = math.radians(thigh_deg)
        hy = knee_y - thigh_len * math.sin(tr)
        hz = knee_z + thigh_len * math.cos(tr)
        ar = math.radians(torso_deg)
        # Under Euler((ar, 0, 0)), local (0, 0, hip_rest_z) maps to (0, -hip_rest_z*sin(ar), hip_rest_z*cos(ar))
        ay = hy + hip_rest_z * math.sin(ar)
        az = hz - hip_rest_z * math.cos(ar)
        return (0.0, ay, az), (torso_deg, 0.0, 0.0)

    loc0, rot0 = _arm_transform(14.0, 48.0)
    arm.location = Vector(loc0)
    arm.rotation_euler = Euler(tuple(math.radians(a) for a in rot0), "XYZ")
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Planted shins/feet resting behind fixed knees on mat
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Foot_{side}"].location = Vector((sx * 0.14, 0.98, 0.100))
        ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.14, 0.34, -0.42))
        rp.set_pose_bone_rot(arm, f"foot_{side.lower()}", (26, 0, 0))

    # Lock hands tightly onto dual ab-wheel rubber handles!
    ik["IK_Hand_L"].parent = wheel_ctrl
    ik["IK_Hand_L"].location = Vector((0.125, 0.0, 0.008))
    ik["IK_Hand_R"].parent = wheel_ctrl
    ik["IK_Hand_R"].location = Vector((-0.125, 0.0, 0.008))
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Seamless 48f rollout loop:
    # F1/F49 = Kneeling start (arms vertical over wheel directly under shoulders)
    # F13/F37 = Mid rollout glide (hips & shoulders move together)
    # F23..27 = Extended hollow rollout plank (long taut diagonal line, posterior pelvic tuck, zero lumbar arch!)
    y_start = 0.06
    for f, th_deg, to_deg, wy, pel_x, sp1, sp2, nk, el_y, el_z in (
        (1,  14.0, 46.0,  0.06, -4,  2,  3, -12,  0.34, 0.42),
        (13, 38.0, 62.0, -0.36, -6,  3,  4, -14, -0.02, 0.30),
        (23, 60.0, 75.0, -0.78, -8,  4,  5, -16, -0.36, 0.16),
        (27, 60.0, 75.0, -0.78, -8,  4,  5, -16, -0.36, 0.16),
        (37, 38.0, 62.0, -0.36, -6,  3,  4, -14, -0.02, 0.30),
        (49, 14.0, 46.0,  0.06, -4,  2,  3, -12,  0.34, 0.42),
    ):
        aloc, arot = _arm_transform(th_deg, to_deg)
        rp.keyframe_obj_loc(arm, f, aloc)
        rp.keyframe_obj_rot(arm, f, arot)
        rp.keyframe_obj_loc(wheel_ctrl, f, (0.0, wy, wheel_z))
        # Physical rolling angle around X: forward (-Y) travel rolls negative X
        roll_deg = math.degrees((wy - y_start) / 0.095)
        rp.keyframe_obj_rot(spin_empty, f, (roll_deg, 0.0, 0.0))
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (pel_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (nk, 0, 0))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.24, el_y, el_z))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-0.24, el_y, el_z))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.34, -0.98, 0.86), (0.0, 0.04, 0.34), lens=44.0)
    return scene


def build_decline_bench_crunch(res=640, samples=16, frame_end=48):
    """Decline Bench Crunch: supine on 25-deg decline bench, ankles hooked under rollers, thoracic rib-to-pelvis curl."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    build_decline_ab_bench(angle_deg=25.0)

    # Decline pad top normal points (+0, -sin25, +cos25); pad top at Y=-0.16 has Z≈0.57.
    # Supine tilted down 25 deg toward head (+Y): arm.rotation_euler.x = -115 deg!
    # Pelvis (0, -0.01, 0.983) at rot_x=-115 deg maps to (0, +0.895, -0.406).
    # Placing pelvis cleanly on pad at (0, -0.10, 0.61) -> arm.location = (0, -0.995, 1.016)!
    arm.rotation_euler = Euler((math.radians(-115.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.995, 1.016))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Shins hooked cleanly beneath lower foam rollers (Y=-0.66, Z=0.43), knees draped over upper rollers (Y=-0.49, Z=0.72)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Foot_{side}"].location = Vector((sx * 0.16, -0.62, 0.34))
        ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.16, -0.58, 1.15))
        rp.set_pose_bone_rot(arm, f"foot_{side.lower()}", (-14, 0, 0))

    # Pre-engaged neutral start spine before attaching crossed chest hands to spine_03
    rp.set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (5, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (6, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (6, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (8, 0, 0))
    bpy.context.view_layer.update()

    # Cross arms lightly over upper chest (parented to spine_03 so hands ride cleanly with the crunch!)
    sp3_pb = arm.pose.bones["spine_03"]
    chest_pt = arm.matrix_world @ sp3_pb.tail
    sc._parent_empty_to_bone(ik["IK_Hand_L"], arm, "spine_03", chest_pt + Vector((-0.09, 0.04, 0.14)))
    sc._parent_empty_to_bone(ik["IK_Hand_R"], arm, "spine_03", chest_pt + Vector((0.09, 0.02, 0.17)))
    rp.set_finger_grip(arm, "l", 0.25)
    rp.set_finger_grip(arm, "r", 0.25)

    # Seamless 48f decline crunch loop:
    # F1/F49 = Hovering just above pad (pre-engaged), F23..27 = Bold smooth thoracic rib-to-pelvis curl!
    for f, pel_x, sp1, sp2, sp3, nk, el_y, el_z in (
        (1,  -4,  5,  6,  6,  8,  0.14, 0.56),
        (13, -6, 12, 17, 16, 10,  0.00, 0.70),
        (23, -8, 19, 27, 26, 12, -0.14, 0.84),
        (27, -8, 19, 27, 26, 12, -0.14, 0.84),
        (37, -6, 12, 17, 16, 10,  0.00, 0.70),
        (49, -4,  5,  6,  6,  8,  0.14, 0.56),
    ):
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (pel_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (nk, 0, 0))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.34, el_y, el_z))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-0.34, el_y, el_z))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.35), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.18, -1.26, 1.12), (0.0, -0.02, 0.44), lens=44.0)
    return scene


def build_reverse_crunch(res=640, samples=16, frame_end=48):
    """Lying Reverse Crunch: supine on mat, arms flat by sides, smooth posterior pelvic curl lifting sacrum off mat."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.14, width=0.78, thickness=0.022)

    # Supine on mat
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, 0.130))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Arms resting flat palms-down beside hips on mat for stability
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.28, -0.02, 0.048))
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.34, 0.24, 0.04))
        rp.set_finger_grip(arm, side.lower(), 0.10)

    rp.set_pose_bone_rot(arm, "neck_01", (4, 0, 0))

    # Seamless 48f reverse crunch loop:
    # F1/F49 = 90/90 tabletop start, lumbar flat on mat
    # F23..27 = Pelvis & sacrum curl ~9cm upward off mat toward ribs while head & upper back stay relaxed flat on mat!
    for f, az, pel_x, sp1_x, sp2_x, sp3_x, fy, fz, ky, kz in (
        (1,  0.130,  -4,  4,  2, 0, -0.40, 0.56, 0.24, 0.94),
        (13, 0.155, -14, 11,  6, 2, -0.18, 0.62, 0.44, 0.98),
        (23, 0.195, -26, 20, 10, 4,  0.04, 0.64, 0.62, 1.02),
        (27, 0.195, -26, 20, 10, 4,  0.04, 0.64, 0.62, 1.02),
        (37, 0.155, -14, 11,  6, 2, -0.18, 0.62, 0.44, 0.98),
        (49, 0.130,  -4,  4,  2, 0, -0.40, 0.56, 0.24, 0.94),
    ):
        rp.keyframe_obj_loc(arm, f, (0.0, -0.92, az))
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (pel_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3_x, 0, 0))
        for side, sx in (("L", 1.0), ("R", -1.0)):
            rp.keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.12, fy, fz))
            rp.keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.13, ky, kz))
            rp.keyframe_pose_bone_rot(arm, f"foot_{side.lower()}", f, (12, 0, 0))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.08, -1.10, 0.92), (0.0, 0.04, 0.34), lens=45.0)
    return scene


def build_hollow_body_hold(res=640, samples=16, frame_end=48):
    """Hollow Body Hold: gymnastics concave banana-arc isometric hold with subtle breathing + pulsing abs glow."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques", "quads"),
    )

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.24, width=0.78, thickness=0.022)

    # Supine on mat with lumbar strictly glued to mat surface
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, 0.125))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    rp.set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (8, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (10, 0, 0))
    rp.set_finger_grip(arm, "l", 0.05)
    rp.set_finger_grip(arm, "r", 0.05)

    # Subtle controlled diaphragmatic breathing + micro-tension hold (zero lumbar lift!)
    for f, sp2, sp3, fz, hz in (
        (1,  12.0, 14.0, 0.36, 0.42),
        (13, 13.0, 15.0, 0.372, 0.432),
        (25, 14.0, 16.0, 0.382, 0.442),
        (37, 13.0, 15.0, 0.372, 0.432),
        (49, 12.0, 14.0, 0.36, 0.42),
    ):
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3, 0, 0))
        for side, sx in (("L", 1.0), ("R", -1.0)):
            # Straight legs hovering ~28 deg above mat with pointed toes
            rp.keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.09, -0.78, fz))
            rp.keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.10, -0.34, fz + 0.34))
            rp.keyframe_pose_bone_rot(arm, f"foot_{side.lower()}", f, (26, 0, 0))
            # Arms extended straight overhead past ears in classic gymnastics hollow line
            rp.keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * 0.15, 1.00, hz))
            rp.keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.22, 0.76, hz - 0.18))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.70), (25, 2.38), (37, 1.70), (49, 1.15)])
    sc._keyframe_secondary_pulse(mat, [(1, 0.36), (13, 0.54), (25, 0.76), (37, 0.54), (49, 0.36)])
    rp.smooth_all_actions()

    # Wide side-3/4 right framing full fingertip-to-toe concave banana-arc hollow hold
    studio.setup_camera((-2.30, -0.98, 0.82), (0.0, 0.04, 0.28), lens=44.0)
    return scene


def build_low_to_high_cable_woodchopper(res=640, samples=16, frame_end=48):
    """Low-to-High Cable Woodchopper: lowest cable pulley, upward diagonal rotational sweep with long arms."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=("front_delt", "glutes"),
    )
    sc._set_secondary_glow(mat, 0.60)

    # Adjustable cable column on screen-left (-X), facing +X, trolley set to LOWEST pulley (Z = 0.22m)!
    _, pulley_anchor = sc.build_adjustable_cable_column(location=(-1.08, -0.18, 0.0), pulley_z=0.22, rot_z=-math.pi / 2)

    arm.location = Vector((0.18, 0.04, -0.040))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    ik["IK_Foot_L"].location = Vector((0.46, 0.02, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.48, -0.58, 0.48))

    handle_ctrl = rp.create_empty("LowHighChopCtrl", (-0.22, -0.30, 0.74))
    sc.build_d_handle(handle_ctrl, pulley_anchor, handle_axis="Z")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.025, 0.0, 0.025))
    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((-0.025, 0.0, -0.025))
    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    # Low-to-High diagonal rotational arc:
    # F1/F49 = Low near right hip (-X, toward low pulley), F13/F37 = Chest center, F23..27 = High above left shoulder (+X)!
    for f, hpos, pel_y, sp1_y, sp2_y, sp3_y, sp_flex, rf_z, rf_rot, rk_x, el_l, el_r in (
        (1,  (-0.22, -0.32, 0.76), -15, -11, -14, -15,  7, 0.074, (0, 0, 0),   -0.12, (0.28, -0.18, 0.88), (-0.36, 0.06, 0.84)),
        (13, (0.16,  -0.46, 1.22),   0,   0,   0,   0,  2, 0.082, (-6, 0, 8),  -0.06, (0.62, -0.10, 0.96), (-0.24, -0.08, 0.98)),
        (23, (0.54,  -0.26, 1.66),  18,  13,  16,  17, -2, 0.105, (-18, 0, 22), 0.10, (0.74, 0.10, 1.34),  (0.18, -0.12, 1.32)),
        (27, (0.54,  -0.26, 1.66),  18,  13,  16,  17, -2, 0.105, (-18, 0, 22), 0.10, (0.74, 0.10, 1.34),  (0.18, -0.12, 1.32)),
        (37, (0.16,  -0.46, 1.22),   0,   0,   0,   0,  2, 0.082, (-6, 0, 8),  -0.06, (0.62, -0.10, 0.96), (-0.24, -0.08, 0.98)),
        (49, (-0.22, -0.32, 0.76), -15, -11, -14, -15,  7, 0.074, (0, 0, 0),   -0.12, (0.28, -0.18, 0.88), (-0.36, 0.06, 0.84)),
    ):
        rp.keyframe_obj_loc(handle_ctrl, f, hpos)
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (4, pel_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp_flex, sp1_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp_flex, sp2_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp_flex * 0.5, sp3_y, 0))
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, (-0.10, 0.04, rf_z))
        rp.keyframe_pose_bone_rot(arm, "foot_r", f, rf_rot)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, (rk_x, -0.58, 0.48))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el_l)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, el_r)

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((0.88, -3.12, 1.52), (-0.18, -0.06, 1.06), lens=42.0)
    return scene


def build_dumbbell_suitcase_carry(res=640, samples=16, frame_end=48):
    """Single-Arm Dumbbell Suitcase Carry: tall upright walking gait resisting asymmetric right-hand dumbbell load."""
    bpy, Vector, Euler, studio, mq, eq, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=("forearms", "upper_traps", "glutes"),
    )
    sc._set_secondary_glow(mat, 0.52)

    # Subtle obsidian gym turf walkway lane
    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.20, width=0.92, thickness=0.016)

    arm.location = Vector((0.0, 0.0, 0.005))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Dead-level upright posture: zero lateral droop or lean!
    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))

    # Single heavy commercial hex dumbbell in RIGHT hand, aligned front-to-back (suitcase handle along Y!)
    db = eq.build_hex_dumbbell("SuitcaseDumbbell", scale=1.18)
    _attach_prop(db, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.025), local_rot_deg=(0, 0, 90))
    rp.set_finger_grip(arm, "r", 0.94)
    rp.set_finger_grip(arm, "l", 0.20)

    # Seamless 48f full 2-step walking gait cycle in place (left stride -> mid -> right stride -> mid -> left stride)
    # Mat top is at Z=0.016, so planted ankle Z = 0.016 + 0.074 = 0.090!
    for f, bob, ly, lz, lfrot, ry, rz, rfrot, hl_y, hl_z, hr_y in (
        (1,  -0.014, -0.30, 0.090, -10,  0.28, 0.124, 22,  0.18, 0.98, -0.02),
        (13,  0.014,  0.00, 0.090,   0, -0.02, 0.175, 10,  0.00, 0.95,  0.00),
        (25, -0.014,  0.28, 0.124,  22, -0.30, 0.090, -10, -0.18, 1.00,  0.02),
        (37,  0.014, -0.02, 0.175,  10,  0.00, 0.090,   0,  0.00, 0.95,  0.00),
        (49, -0.014, -0.30, 0.090, -10,  0.28, 0.124, 22,  0.18, 0.98, -0.02),
    ):
        rp.keyframe_obj_loc(arm, f, (0.0, 0.0, 0.008 + bob))
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, (0.14, ly, lz))
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, (0.16, ly - 0.56, 0.54))
        rp.keyframe_pose_bone_rot(arm, "foot_l", f, (lfrot, 0, 0))

        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, (-0.14, ry, rz))
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, (-0.16, ry - 0.56, 0.54))
        rp.keyframe_pose_bone_rot(arm, "foot_r", f, (rfrot, 0, 0))

        # Weighted right arm hangs steady just clear of right thigh; free left arm poised out for counterbalance
        rp.keyframe_obj_loc(ik["IK_Hand_R"], f, (-0.305, hr_y, 0.895 + bob))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-0.36, 0.24, 1.18))
        rp.keyframe_obj_loc(ik["IK_Hand_L"], f, (0.38, hl_y, hl_z + bob))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.48, 0.24, 1.24))

    mq.keyframe_muscle_pulse(mat, [(1, 1.45), (13, 2.05), (25, 2.30), (37, 2.05), (49, 1.45)])
    rp.smooth_all_actions()

    # Front-3/4 right view clearly emphasizing dead-level shoulders, upright spine, stride & asymmetric right-hand dumbbell
    studio.setup_camera((-1.58, -2.28, 1.38), (0.0, 0.0, 0.94), lens=44.0)
    return scene


def build_weighted_russian_twist(res=640, samples=16, frame_end=48):
    """Weighted Dumbbell Russian Twist: seated reclined 42 deg on mat, heels anchored, true ribcage rotation side to side."""
    bpy, Vector, Euler, studio, mq, eq, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=(),
    )

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.04, width=0.84, thickness=0.022)

    # Seated reclined 42 deg on mat: pelvis sits at (0, 0, 0.165), glutes flush on mat top (Z=0.022), flat long spine
    arm.rotation_euler = Euler((math.radians(-42.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.65, -0.56))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Anchored heels lightly planted on mat, steady bent knees
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Foot_{side}"].location = Vector((sx * 0.14, -0.68, 0.105))
        ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.14, -0.34, 0.78))
        rp.set_pose_bone_rot(arm, f"foot_{side.lower()}", (-26, 0, 0))

    rp.set_pose_bone_rot(arm, "pelvis", (4, 0, 0))

    # Single light commercial hex dumbbell held by both hands sweeping hip-to-hip
    db_ctrl = rp.create_empty("TwistDumbbellCtrl", (-0.36, -0.22, 0.42))
    db = eq.build_hex_dumbbell("TwistDumbbell", scale=0.92)
    _attach_prop(db, db_ctrl, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = db_ctrl
    ik["IK_Hand_L"].location = Vector((0.090, 0.0, 0.0))
    ik["IK_Hand_R"].parent = db_ctrl
    ik["IK_Hand_R"].location = Vector((-0.090, 0.0, 0.0))
    rp.set_finger_grip(arm, "l", 0.88)
    rp.set_finger_grip(arm, "r", 0.88)

    # Seamless 48f side-to-side twist:
    # F1/F49 = Rotated ~48 deg right (-X), F13/F37 = Center chest, F23..27 = Rotated ~48 deg left (+X)
    for f, db_pos, db_rz, sp1_y, sp2_y, sp3_y, nk_y, el_l, el_r in (
        (1,  (-0.36, -0.22, 0.42), -44, -14, -18, -20, -12, (0.14, -0.20, 0.40), (-0.58,  0.10, 0.38)),
        (13, (0.00,  -0.34, 0.48),   0,   0,   0,   0,   0, (0.38, -0.10, 0.40), (-0.38, -0.10, 0.40)),
        (23, (0.36,  -0.22, 0.42),  44,  14,  18,  20,  12, (0.58,  0.10, 0.38), (-0.14, -0.20, 0.40)),
        (27, (0.36,  -0.22, 0.42),  44,  14,  18,  20,  12, (0.58,  0.10, 0.38), (-0.14, -0.20, 0.40)),
        (37, (0.00,  -0.34, 0.48),   0,   0,   0,   0,   0, (0.38, -0.10, 0.40), (-0.38, -0.10, 0.40)),
        (49, (-0.36, -0.22, 0.42), -44, -14, -18, -20, -12, (0.14, -0.20, 0.40), (-0.58,  0.10, 0.38)),
    ):
        rp.keyframe_obj_loc(db_ctrl, f, db_pos)
        rp.keyframe_obj_rot(db_ctrl, f, (0.0, 0.0, db_rz))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (2, sp1_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (2, sp2_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (2, sp3_y, 0))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (8, nk_y, 0))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el_l)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, el_r)

    mq.keyframe_muscle_pulse(mat, [(1, 2.25), (13, 1.35), (25, 2.35), (37, 1.35), (49, 2.25)])
    rp.smooth_all_actions()

    studio.setup_camera((-0.92, -2.06, 1.48), (0.0, -0.14, 0.36), lens=44.0)
    return scene


def build_landmine_rotation(res=640, samples=16, frame_end=48):
    """Standing Landmine Core Rotation: floor-anchored Olympic barbell rainbow arc hip-to-hip with smooth foot pivot."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=("front_delt", "glutes"),
    )
    sc._set_secondary_glow(mat, 0.58)

    # Constant-radius rigid arc around floor landmine pivot at (0.0, -1.36, 0.080), R = 1.62m
    pivot_loc = (0.0, -1.36, 0.0)
    piv_z = 0.080
    bar_r = 1.62

    def _arc_point(az_deg, elev_deg):
        az = math.radians(az_deg)
        el = math.radians(elev_deg)
        horiz = bar_r * math.cos(el)
        return (
            horiz * math.sin(az),
            pivot_loc[1] + horiz * math.cos(az),
            piv_z + bar_r * math.sin(el),
        )

    bar_ctrl = rp.create_empty("LandmineHandCtrl", _arc_point(-20.0, 29.0))
    build_landmine_barbell(pivot_loc, bar_ctrl)

    # Athletic shoulder-width stance facing landmine pivot (-Y)
    arm.location = Vector((0.0, 0.24, -0.040))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Both hands stacked clasping the free barbell sleeve grip tip
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.025, 0.02, 0.02))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.025, -0.02, -0.02))
    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    # Seamless 48f rainbow arc:
    # F1/F49 = Right hip deceleration (-20 deg az, 29 deg elev), left heel pivoted
    # F13/F37 = Overhead rainbow apex (0 deg az, 54 deg elev), torso square
    # F23..27 = Left hip deceleration (+20 deg az, 29 deg elev), right heel pivoted
    for f, az, el, pel_y, sp1_y, sp2_y, sp3_y, lf_z, lf_rot, rf_z, rf_rot, el_l, el_r in (
        (1,  -20.0, 29.0, -15, -11, -13, -15, 0.100, (-16, 0, -18), 0.074, (0, 0, 0),    (0.06, -0.14, 0.98), (-0.54, 0.04, 0.98)),
        (13,   0.0, 54.0,   0,   0,   0,   0, 0.074, (0, 0, 0),     0.074, (0, 0, 0),    (0.38, -0.22, 1.24), (-0.38, -0.22, 1.24)),
        (23,  20.0, 29.0,  15,  11,  13,  15, 0.074, (0, 0, 0),     0.100, (-16, 0, 18), (0.54, 0.04, 0.98),  (-0.06, -0.14, 0.98)),
        (27,  20.0, 29.0,  15,  11,  13,  15, 0.074, (0, 0, 0),     0.100, (-16, 0, 18), (0.54, 0.04, 0.98),  (-0.06, -0.14, 0.98)),
        (37,   0.0, 54.0,   0,   0,   0,   0, 0.074, (0, 0, 0),     0.074, (0, 0, 0),    (0.38, -0.22, 1.24), (-0.38, -0.22, 1.24)),
        (49, -20.0, 29.0, -15, -11, -13, -15, 0.100, (-16, 0, -18), 0.074, (0, 0, 0),    (0.06, -0.14, 0.98), (-0.54, 0.04, 0.98)),
    ):
        rp.keyframe_obj_loc(bar_ctrl, f, _arc_point(az, el))
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (4, pel_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (3, sp1_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (2, sp2_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (1, sp3_y, 0))
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, (0.24, 0.24, lf_z))
        rp.keyframe_pose_bone_rot(arm, "foot_l", f, lf_rot)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, (0.24, -0.38, 0.48))
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, (-0.24, 0.24, rf_z))
        rp.keyframe_pose_bone_rot(arm, "foot_r", f, rf_rot)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, (-0.24, -0.38, 0.48))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el_l)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, el_r)

    mq.keyframe_muscle_pulse(mat, [(1, 2.25), (13, 1.45), (25, 2.35), (37, 1.45), (49, 2.25)])
    rp.smooth_all_actions()

    # 3/4 front-right framing entire floor landmine anchor, full barbell + bumper plate & hip-to-hip rainbow arc
    studio.setup_camera((-2.18, -3.14, 1.72), (0.0, -0.44, 0.86), lens=40.0)
    return scene


def build_cable_side_bend(res=640, samples=16, frame_end=48):
    """Standing Cable Side Bend: low pulley on screen-left, pure frontal-plane lateral flexion with motionless hips."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques",),
        secondary_muscles=("abs", "forearms"),
    )
    sc._set_secondary_glow(mat, 0.56)

    # Low adjustable cable column on screen-left (-X), facing +X, lowest pulley at Z = 0.22m
    _, pulley_anchor = sc.build_adjustable_cable_column(location=(-1.05, 0.0, 0.0), pulley_z=0.22, rot_z=-math.pi / 2)

    arm.location = Vector((0.18, 0.0, -0.015))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    # Motionless level hips and square shoulder-width stance
    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    ik["IK_Foot_L"].location = Vector((0.37, 0.0, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.01, 0.0, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.38, -0.60, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.02, -0.60, 0.48))

    # Opposite (left) hand resting lightly on left waist/hip
    ik["IK_Hand_L"].location = Vector((0.35, -0.02, 0.99))
    ik["Pole_Elbow_L"].location = Vector((0.68, 0.14, 1.18))
    rp.set_finger_grip(arm, "l", 0.25)

    # Single D-handle in straight hanging right hand
    handle_ctrl = rp.create_empty("SideBendHandleCtrl", (-0.18, 0.0, 0.78))
    sc.build_d_handle(handle_ctrl, pulley_anchor, handle_axis="Z")

    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((0.02, 0.0, 0.0))
    rp.set_finger_grip(arm, "r", 0.92)

    # Pure frontal-plane lateral flexion:
    # +rot_z bends torso RIGHT (-X, stretch toward stack); -rot_z bends torso LEFT (+X, crunch away from stack!)
    for f, sp1_z, sp2_z, sp3_z, nk_z, hx, hz, el_rx, el_rz in (
        (1,   5.0,  6.0,  6.0, -5.0, -0.28, 0.76, -0.32, 1.10),
        (13, -1.8, -2.2, -2.2,  2.2, -0.17, 0.90, -0.22, 1.24),
        (23, -8.5, -10.5, -10.5, 9.5, -0.09, 1.01, -0.16, 1.34),
        (27, -8.5, -10.5, -10.5, 9.5, -0.09, 1.01, -0.16, 1.34),
        (37, -1.8, -2.2, -2.2,  2.2, -0.17, 0.90, -0.22, 1.24),
        (49,  5.0,  6.0,  6.0, -5.0, -0.28, 0.76, -0.32, 1.10),
    ):
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (0, 0, sp1_z))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (0, 0, sp2_z))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (0, 0, sp3_z))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (0, 0, nk_z))
        rp.keyframe_obj_loc(handle_ctrl, f, (hx, -0.01, hz))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (el_rx, 0.24, el_rz))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.38), (37, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((0.86, -3.02, 1.48), (-0.18, 0.0, 1.04), lens=42.0)
    return scene


def build_weighted_dead_bug(res=640, samples=16, frame_end=48):
    """Weighted Dumbbell Dead Bug: supine tabletop, both arms reach dumbbell overhead while alternating leg extends."""
    bpy, Vector, Euler, studio, mq, eq, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques", "front_delt"),
    )
    sc._set_secondary_glow(mat, 0.56)

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.18, width=0.78, thickness=0.022)

    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, 0.130))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    rp.set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (5, 0, 0))

    # Single light commercial hex dumbbell held horizontally by both hands over sternum -> overhead reach!
    db_ctrl = rp.create_empty("DeadBugDBCtrl", (0.0, 0.44, 0.67))
    db = eq.build_hex_dumbbell("DeadBugDumbbell", scale=0.88)
    _attach_prop(db, db_ctrl, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = db_ctrl
    ik["IK_Hand_L"].location = Vector((0.115, 0.0, 0.0))
    ik["IK_Hand_R"].parent = db_ctrl
    ik["IK_Hand_R"].location = Vector((-0.115, 0.0, 0.0))
    rp.set_finger_grip(arm, "l", 0.88)
    rp.set_finger_grip(arm, "r", 0.88)

    db_up = (0.0, 0.44, 0.67)
    db_ov = (0.0, 0.99, 0.24)
    el_up_l, el_up_r = (0.28, 0.20, 0.44), (-0.28, 0.20, 0.44)
    el_ov_l, el_ov_r = (0.26, 0.76, 0.06), (-0.26, 0.76, 0.06)

    foot_tab_l, knee_tab_l = (0.15, -0.38, 0.55), (0.15, 0.28, 0.92)
    foot_tab_r, knee_tab_r = (-0.15, -0.38, 0.55), (-0.15, 0.28, 0.92)
    foot_ext_l, knee_ext_l = (0.15, -0.82, 0.19), (0.15, -0.35, 0.52)
    foot_ext_r, knee_ext_r = (-0.15, -0.82, 0.19), (-0.15, -0.35, 0.52)

    # Alternating left-leg then right-leg extension synced with overhead dumbbell reach
    schedule = [
        (1,  db_up, el_up_l, el_up_r, foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
        (11, db_ov, el_ov_l, el_ov_r, foot_ext_l, knee_ext_l, foot_tab_r, knee_tab_r),
        (15, db_ov, el_ov_l, el_ov_r, foot_ext_l, knee_ext_l, foot_tab_r, knee_tab_r),
        (25, db_up, el_up_l, el_up_r, foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
        (35, db_ov, el_ov_l, el_ov_r, foot_tab_l, knee_tab_l, foot_ext_r, knee_ext_r),
        (39, db_ov, el_ov_l, el_ov_r, foot_tab_l, knee_tab_l, foot_ext_r, knee_ext_r),
        (49, db_up, el_up_l, el_up_r, foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
    ]
    for f, dbp, el, er, fl, kl, fr, kr in schedule:
        rp.keyframe_obj_loc(db_ctrl, f, dbp)
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, er)
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, fl)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, kl)
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, fr)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, kr)

    mq.keyframe_muscle_pulse(mat, [(1, 1.20), (13, 2.30), (25, 1.20), (37, 2.30), (49, 1.20)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.20, -1.24, 1.26), (0.0, 0.04, 0.30), lens=44.0)
    return scene


def build_mountain_climbers(res=640, samples=16, frame_end=48):
    """Mountain Climbers: rock-solid high push-up plank with crisp alternating knee-to-chest drives."""
    bpy, Vector, Euler, studio, mq, _, rp, sc = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques", "front_delt", "quads"),
    )
    sc._set_secondary_glow(mat, 0.52)

    sc.build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.14, width=0.78, thickness=0.022)

    # Crisp high push-up plank: shoulders at Z≈0.56 directly over wrists (Z=0.046), hips steady at Z≈0.44!
    arm.rotation_euler = Euler((math.radians(72.5), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.84, 0.165))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    sc._set_all_poles_neg90(arm)
    sc._set_straight_knee_poles(arm)

    rp.set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-16, 0, 0))

    # Straight vertical arms stacked cleanly beneath shoulders on mat
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.20, -0.54, 0.046))
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.26, -0.22, 0.28))
        rp.set_finger_grip(arm, side.lower(), 0.08)

    # Alternating controlled knee drives (F1/F49 = Right knee tucked under chest, F25 = Left knee tucked under chest)
    foot_back_l, knee_back_l = (0.13, 0.76, 0.148), (0.14, 0.34, -0.25)
    foot_back_r, knee_back_r = (-0.13, 0.76, 0.148), (-0.14, 0.34, -0.25)

    foot_mid_l, knee_mid_l = (0.13, 0.38, 0.160), (0.14, -0.14, 0.10)
    foot_mid_r, knee_mid_r = (-0.13, 0.38, 0.160), (-0.14, -0.14, 0.10)

    foot_in_l, knee_in_l = (0.13, -0.08, 0.175), (0.14, -0.74, 0.26)
    foot_in_r, knee_in_r = (-0.13, -0.08, 0.175), (-0.14, -0.74, 0.26)

    schedule = [
        (1,  foot_back_l, knee_back_l, 22, foot_in_r,   knee_in_r,   10),
        (13, foot_mid_l,  knee_mid_l,  16, foot_mid_r,  knee_mid_r,  16),
        (25, foot_in_l,   knee_in_l,   10, foot_back_r, knee_back_r, 22),
        (37, foot_mid_l,  knee_mid_l,  16, foot_mid_r,  knee_mid_r,  16),
        (49, foot_back_l, knee_back_l, 22, foot_in_r,   knee_in_r,   10),
    ]
    for f, fl, kl, frl, fr, kr, frr in schedule:
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, fl)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, kl)
        rp.keyframe_pose_bone_rot(arm, "foot_l", f, (frl, 0, 0))
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, fr)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, kr)
        rp.keyframe_pose_bone_rot(arm, "foot_r", f, (frr, 0, 0))

    mq.keyframe_muscle_pulse(mat, [(1, 2.25), (13, 1.45), (25, 2.35), (37, 1.45), (49, 2.25)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.44, -1.12, 0.88), (0.0, -0.02, 0.34), lens=44.0)
    return scene


CORE_V2_EXERCISES = {
    "hanging-leg-raise": build_hanging_leg_raise,
    "ab-wheel-rollout": build_ab_wheel_rollout,
    "decline-bench-crunch": build_decline_bench_crunch,
    "reverse-crunch": build_reverse_crunch,
    "hollow-body-hold": build_hollow_body_hold,
    "low-to-high-cable-woodchopper": build_low_to_high_cable_woodchopper,
    "dumbbell-suitcase-carry": build_dumbbell_suitcase_carry,
    "weighted-russian-twist": build_weighted_russian_twist,
    "landmine-rotation": build_landmine_rotation,
    "cable-side-bend": build_cable_side_bend,
    "weighted-dead-bug": build_weighted_dead_bug,
    "mountain-climbers": build_mountain_climbers,
}


# ---------------------------------------------------------------------------
# Blender Runners: Preflight (4 keyframes) & Full 48-frame Studio Render
# ---------------------------------------------------------------------------


def run_preflight(exercise_ids, res=320, samples=8):
    bpy, _, _, _, _, _, _, _ = _blender_imports()
    os.makedirs(PREFLIGHT_DIR, exist_ok=True)
    t_all = time.time()
    for ex_id in exercise_ids:
        t0 = time.time()
        meta = EXERCISE_V2_META[ex_id]
        scene = CORE_V2_EXERCISES[ex_id](res=res, samples=samples, frame_end=48)
        for fnum in meta["contact_frames"]:
            scene.frame_set(fnum)
            out_png = os.path.join(PREFLIGHT_DIR, f"{ex_id}_f{fnum:02d}.png")
            scene.render.filepath = out_png
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_V2_OK {ex_id} ({time.time() - t0:.2f}s)")
    print(f"PREFLIGHT_V2_BATCH_DONE {len(exercise_ids)} exercises in {time.time() - t_all:.2f}s")


def run_full_render(exercise_ids, res=640, samples=16, frames=48):
    bpy, _, _, _, _, _, _, _ = _blender_imports()
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)

    for ex_id in exercise_ids:
        t0 = time.time()
        meta = EXERCISE_V2_META[ex_id]
        seq_dir = f"/tmp/render_seq_core_v2_{ex_id}"
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene = CORE_V2_EXERCISES[ex_id](res=res, samples=samples, frame_end=frames)
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        # Save all 4 QA contact keyframes
        for fnum in meta["contact_frames"]:
            shutil.copy2(
                os.path.join(seq_dir, f"frame_{fnum:04d}.png"),
                os.path.join(QA_FRAMES_DIR, f"{ex_id}_f{fnum:02d}.png"),
            )

        # Peak contraction hero frame -> 640x640 WebP q=82
        hero_png = os.path.join(seq_dir, f"frame_{meta['hero_frame']:04d}.png")
        thumb_webp = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "python3",
                os.path.abspath(__file__),
                "--mode",
                "webp",
                "--src",
                hero_png,
                "--dst",
                thumb_webp,
            ],
            check=True,
        )

        # Encode H.264 MP4 (High 4.1, CRF 20, yuv420p, +faststart)
        mp4_dst = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                "24",
                "-i",
                os.path.join(seq_dir, "frame_%04d.png"),
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.1",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                mp4_dst,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        shutil.rmtree(seq_dir, ignore_errors=True)
        print(
            f"FULL_RENDER_V2_OK {ex_id}: render={dt_render:.2f}s "
            f"mp4={os.path.getsize(mp4_dst)}B webp={os.path.getsize(thumb_webp)}B",
            flush=True,
        )


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Core v2 slice 3D exercise renderer & QA runner")
    p.add_argument(
        "--mode",
        required=True,
        choices=["preflight", "preflight-sheet", "render", "webp", "qa-and-manifest"],
    )
    p.add_argument("--exercises", nargs="*", default=None)
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--src", default=None)
    p.add_argument("--dst", default=None)
    return p.parse_args(argv)


def main():
    args = parse_args()
    ex_ids = args.exercises if args.exercises else CORE_V2_EXERCISE_IDS

    if args.mode == "preflight":
        run_preflight(ex_ids, res=args.res if args.res != 640 else 320, samples=args.samples if args.samples != 16 else 8)
    elif args.mode == "preflight-sheet":
        build_qa_sheet_4frame(
            PREFLIGHT_DIR,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  CORE V2 PRE-FLIGHT QA",
            tile_size=200,
            exercise_ids=ex_ids,
        )
    elif args.mode == "render":
        run_full_render(ex_ids, res=args.res, samples=args.samples, frames=args.frames)
    elif args.mode == "webp":
        convert_png_to_webp(args.src, args.dst, quality=82)
    elif args.mode == "qa-and-manifest":
        write_manifest_and_qa()


if __name__ == "__main__":
    main()
