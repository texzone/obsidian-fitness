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
EXERCISES_OUT_DIR = os.path.join(STORE_ROOT, "media", "exercises")
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_core.png")
MANIFEST_PATH = os.path.join(BLENDER_DIR, "slices", "core_manifest.json")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_core.png"
PREFLIGHT_DIR = "/tmp/core_preflight_frames"
QA_FRAMES_DIR = "/tmp/core_qa_frames"

CORE_EXERCISE_IDS = [
    "forearm-plank",
    "side-plank",
    "dead-bug",
    "bird-dog",
    "kneeling-cable-crunch",
    "cable-pallof-press",
    "cable-woodchopper",
    "ab-crunch-machine",
    "captains-chair-knee-raise",
    "bicycle-crunch",
]

EXERCISE_DISPLAY_META = {
    "forearm-plank": {
        "title": "FOREARM PLANK",
        "subtitle": "Primary: Abs  •  Secondary: Obliques, Glutes, Front Delt",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "side-plank": {
        "title": "SIDE PLANK",
        "subtitle": "Primary: Obliques  •  Secondary: Abs, Glutes, Side Delt",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "dead-bug": {
        "title": "DEAD BUG",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "start_frame": 1,
        "peak_frame": 13,
        "hero_frame": 13,
    },
    "bird-dog": {
        "title": "BIRD DOG",
        "subtitle": "Primary: Abs, Lower Back  •  Secondary: Glutes, Obliques, Rear Delt",
        "start_frame": 1,
        "peak_frame": 13,
        "hero_frame": 13,
    },
    "kneeling-cable-crunch": {
        "title": "KNEELING CABLE CRUNCH",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "cable-pallof-press": {
        "title": "CABLE PALLOF PRESS",
        "subtitle": "Primary: Obliques, Abs  •  Secondary: Glutes, Front Delt",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "cable-woodchopper": {
        "title": "CABLE WOODCHOPPER",
        "subtitle": "Primary: Obliques  •  Secondary: Abs, Front Delt, Glutes",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "ab-crunch-machine": {
        "title": "AB CRUNCH MACHINE",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "captains-chair-knee-raise": {
        "title": "CAPTAIN'S CHAIR KNEE RAISE",
        "subtitle": "Primary: Abs  •  Secondary: Obliques",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
    "bicycle-crunch": {
        "title": "BICYCLE CRUNCH",
        "subtitle": "Primary: Abs, Obliques",
        "start_frame": 1,
        "peak_frame": 25,
        "hero_frame": 25,
    },
}


# ---------------------------------------------------------------------------
# System-Python utilities: QA sheets, WebP export, ffprobe manifest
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


def build_qa_sheet(frame_dir, output_path, header_title, tile_size=260, exercise_ids=None):
    from PIL import Image, ImageDraw

    ex_ids = exercise_ids or CORE_EXERCISE_IDS
    cols = 2
    rows = (len(ex_ids) + cols - 1) // cols

    pad = 18
    inner_gap = 8
    header_h = 74
    card_header_h = 44
    card_footer_h = 24
    card_w = tile_size * 2 + inner_gap + 16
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

    draw.rectangle([pad, 18, pad + 5, 56], fill=(0, 229, 255))
    draw.text((pad + 16, 17), header_title, fill=(242, 246, 255), font=f_header)
    draw.text(
        (pad + 16, 46),
        f"CORE SLICE ({len(ex_ids)} EXERCISES)  •  START & PEAK CONTRACTION KEYFRAMES",
        fill=(130, 148, 175),
        font=f_sub,
    )

    for idx, ex_id in enumerate(ex_ids):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (card_w + pad)
        y0 = header_h + r * (card_h + pad)

        meta = EXERCISE_DISPLAY_META[ex_id]
        draw.rounded_rectangle(
            [x0, y0, x0 + card_w, y0 + card_h],
            radius=10,
            fill=(14, 18, 26),
            outline=(36, 46, 64),
            width=1,
        )
        draw.text((x0 + 10, y0 + 7), f"{idx + 1:02d}. {meta['title']}  ({ex_id})", fill=(242, 246, 255), font=f_title)
        draw.text((x0 + 10, y0 + 26), meta["subtitle"], fill=(0, 200, 235), font=f_meta)

        start_path = os.path.join(frame_dir, f"{ex_id}_start.png")
        peak_path = os.path.join(frame_dir, f"{ex_id}_peak.png")
        for sub_i, (fpath, tag, fnum) in enumerate(
            [
                (start_path, "START", meta["start_frame"]),
                (peak_path, "PEAK", meta["peak_frame"]),
            ]
        ):
            tx = x0 + 8 + sub_i * (tile_size + inner_gap)
            ty = y0 + card_header_h
            if os.path.exists(fpath):
                im = Image.open(fpath).convert("RGB").resize((tile_size, tile_size), Image.Resampling.LANCZOS)
                canvas.paste(im, (tx, ty))
            else:
                draw.rectangle([tx, ty, tx + tile_size, ty + tile_size], fill=(35, 16, 20))
                draw.text((tx + 12, ty + tile_size // 2), "MISSING", fill=(255, 90, 90), font=f_title)
            draw.rectangle([tx - 1, ty - 1, tx + tile_size, ty + tile_size], outline=(40, 52, 72), width=1)
            draw.text((tx + 4, ty + tile_size + 5), f"{tag}  •  F{fnum:02d}", fill=(0, 229, 255), font=f_badge)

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


def _ffprobe_video(path):
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,nb_frames,r_frame_rate,codec_name,profile,pix_fmt",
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
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "codec": stream.get("codec_name"),
        "profile": stream.get("profile"),
        "pix_fmt": stream.get("pix_fmt"),
        "durationMs": int(round(dur_s * 1000.0)),
    }


def write_manifest_and_qa():
    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    entries = []
    for ex_id in CORE_EXERCISE_IDS:
        mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        if not os.path.exists(mp4_path):
            raise FileNotFoundError(f"Missing rendered MP4: {mp4_path}")
        if not os.path.exists(thumb_path):
            raise FileNotFoundError(f"Missing rendered WebP thumb: {thumb_path}")

        probe = _ffprobe_video(mp4_path)
        assert probe["width"] == 640 and probe["height"] == 640, f"{ex_id} bad dims: {probe}"
        assert probe["durationMs"] == 2000, f"{ex_id} bad duration: {probe}"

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

    build_qa_sheet(
        QA_FRAMES_DIR,
        QA_SHEET_PATH,
        "OBSIDIAN FIT  •  CORE SLICE STUDIO QA SHEET",
        tile_size=320,
    )


# ---------------------------------------------------------------------------
# Blender 4.2.23 LTS Scene Builders (Core Props + 10 Exercise Recipes)
# ---------------------------------------------------------------------------


def _blender_imports():
    if BLENDER_DIR not in sys.path:
        sys.path.insert(0, BLENDER_DIR)
    import bpy
    from mathutils import Euler, Vector
    import studio_setup
    import mannequin_builder
    import equipment_props
    import rig_pose

    return bpy, Vector, Euler, studio_setup, mannequin_builder, equipment_props, rig_pose


def _get_core_materials():
    bpy, _, _, _, _, eq, _ = _blender_imports()
    mats = eq.get_gym_materials()
    mats["mat_foam"] = eq._make_mat(
        "ObsidianExerciseMatFoam",
        (0.026, 0.031, 0.042),
        metallic=0.04,
        roughness=0.72,
        coat=0.06,
    )
    mats["mat_trim"] = eq._make_mat(
        "ObsidianMatTrim",
        (0.012, 0.015, 0.022),
        metallic=0.10,
        roughness=0.55,
    )
    return mats


def build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.04, width=0.76, thickness=0.022, rot_z=0.0):
    """Sleek beveled obsidian athletic exercise mat aligned along Y (top surface at Z = thickness)."""
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = _get_core_materials()

    root = bpy.data.objects.new("ExerciseMatRoot", None)
    root.location = Vector(location)
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    eq._add_beveled_box(
        "ExerciseMatBody",
        (0.0, 0.0, thickness * 0.5),
        (width, length, thickness),
        mats["mat_foam"],
        bevel_width=0.008,
        segments=3,
        parent=root,
    )
    # Subtle recessed cyan alignment strips near head & foot edges
    for sy in (-1, 1):
        eq._add_beveled_box(
            f"ExerciseMatAccent_{sy}",
            (0.0, sy * (length * 0.5 - 0.065), thickness + 0.0005),
            (width - 0.10, 0.009, 0.002),
            mats["accent"],
            bevel_width=0.0006,
            segments=1,
            parent=root,
        )
    return root


def build_knee_pad(location=(0.0, 0.0, 0.0), width=0.50, depth=0.32, thickness=0.032):
    """Dense obsidian foam kneeling pad (top surface at Z = thickness)."""
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = _get_core_materials()

    root = bpy.data.objects.new("KneePadRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    eq._add_beveled_box(
        "KneePadBody",
        (0.0, 0.0, thickness * 0.5),
        (width, depth, thickness),
        mats["mat_foam"],
        bevel_width=0.010,
        segments=3,
        parent=root,
    )
    return root


def build_adjustable_cable_column(location=(-1.12, -0.30, 0.0), pulley_z=1.24, rot_z=math.pi / 2):
    """Commercial adjustable cable column with sliding chrome trolley at pulley_z.
    In local space, pulley faces +Y; rot_z = -pi/2 faces +X, rot_z = +pi/2 faces -X.
    """
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = eq.get_gym_materials()

    root = bpy.data.objects.new("AdjCableColumnRoot", None)
    root.location = Vector(location)
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    eq._add_beveled_box("AC_Base", (0.0, -0.08, 0.030), (0.64, 0.56, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(f"AC_RearPost_{sx}", (sx * 0.23, -0.18, 1.12), (0.068, 0.068, 2.18), mats["steel"], bevel_width=0.006, parent=root)
        eq._add_cyl(f"AC_GuideRod_{sx}", (sx * 0.11, -0.18, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    # Front vertical brushed-chrome adjustable slider rail
    eq._add_beveled_box("AC_SliderCol", (0.0, 0.14, 1.12), (0.065, 0.065, 2.16), mats["chrome"], bevel_width=0.005, parent=root)
    eq._add_beveled_box("AC_TopBridge", (0.0, -0.02, 2.20), (0.56, 0.44, 0.075), mats["steel"], bevel_width=0.007, parent=root)

    # Weight stack plates + cyan selector pin
    for i in range(12):
        pz = 0.16 + i * 0.055
        eq._add_beveled_box(f"AC_Plate_{i}", (0.0, -0.18, pz), (0.32, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    eq._add_cyl(
        "AC_Pin",
        (0.0, -0.115, 0.16 + 5 * 0.055),
        0.011,
        0.045,
        mats["accent"],
        verts=16,
        rot=(math.pi / 2, 0, 0),
        bevel_width=0.002,
        parent=root,
    )

    # Sliding trolley carriage & swivel pulley wheel at pulley_z
    eq._add_beveled_box("AC_Carriage", (0.0, 0.16, pulley_z), (0.105, 0.125, 0.16), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_cyl(
        "AC_PopPin",
        (0.065, 0.16, pulley_z),
        0.014,
        0.036,
        mats["accent"],
        verts=16,
        rot=(0, math.pi / 2, 0),
        bevel_width=0.002,
        parent=root,
    )
    eq._add_cyl(
        "AC_PulleyWheel",
        (0.0, 0.25, pulley_z),
        0.050,
        0.020,
        mats["chrome"],
        verts=28,
        rot=(0, math.pi / 2, 0),
        bevel_width=0.002,
        parent=root,
    )

    pulley_anchor = bpy.data.objects.new("AC_PulleyAnchor", None)
    pulley_anchor.parent = root
    pulley_anchor.location = Vector((0.0, 0.28, pulley_z))
    bpy.context.scene.collection.objects.link(pulley_anchor)
    bpy.context.view_layer.update()
    return root, pulley_anchor


def build_d_handle(handle_ctrl, pulley_anchor, handle_axis="Z"):
    """Commercial stirrup D-handle parented to handle_ctrl with live steel cable to pulley_anchor."""
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = eq.get_gym_materials()

    rot_grip = (0.0, 0.0, 0.0) if handle_axis == "Z" else (0.0, math.pi / 2, 0.0)
    # Rubber grip cylinder
    eq._add_cyl("DHandle_Grip", (0.0, 0.0, 0.0), 0.017, 0.135, mats["rubber"], verts=20, rot=rot_grip, bevel_width=0.003, parent=handle_ctrl)
    # Chrome end caps & triangular stirrup pointing toward -X (cable side)
    if handle_axis == "Z":
        for sz in (-1, 1):
            eq._add_cyl(
                f"DHandle_Side_{sz}",
                (-0.048, 0.0, sz * 0.048),
                0.0055,
                0.115,
                mats["chrome"],
                verts=14,
                rot=(0.0, math.radians(90 - sz * 26), 0.0),
                bevel_width=0.001,
                parent=handle_ctrl,
            )
        swivel = bpy.data.objects.new("DHandle_Swivel", None)
        swivel.parent = handle_ctrl
        swivel.location = Vector((-0.105, 0.0, 0.0))
        bpy.context.scene.collection.objects.link(swivel)
    else:
        for sx in (-1, 1):
            eq._add_cyl(
                f"DHandle_Side_{sx}",
                (sx * 0.048, 0.0, 0.048),
                0.0055,
                0.115,
                mats["chrome"],
                verts=14,
                rot=(0.0, sx * math.radians(26), 0.0),
                bevel_width=0.001,
                parent=handle_ctrl,
            )
        swivel = bpy.data.objects.new("DHandle_Swivel", None)
        swivel.parent = handle_ctrl
        swivel.location = Vector((0.0, 0.0, 0.105))
        bpy.context.scene.collection.objects.link(swivel)

    eq._add_cyl("DHandle_SwivelRing", (0.0, 0.0, 0.0), 0.014, 0.022, mats["chrome"], verts=18, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=swivel)
    eq.create_dynamic_segment("DHandle_CableLine", pulley_anchor, swivel, 0.0042, mats["cable"])
    return swivel


def build_ab_crunch_machine_prop(location=(0.0, 0.0, 0.0)):
    """Commercial selectorized seated abdominal crunch machine with animated pivot cam arm & handles."""
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = eq.get_gym_materials()

    root = bpy.data.objects.new("AbCrunchMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base runners connecting front foot bar -> seat -> rear weight stack
    eq._add_beveled_box("ACM_BaseSpine", (0.0, 0.22, 0.032), (0.12, 1.38, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("ACM_FrontFoot", (0.0, -0.44, 0.030), (0.64, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("ACM_RearFoot", (0.0, 0.84, 0.030), (0.72, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat support post & contoured leather seat pad (top at Z = 0.48m)
    eq._add_beveled_box("ACM_SeatPost", (0.0, 0.02, 0.24), (0.080, 0.080, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("ACM_SeatPad", (0.0, -0.02, 0.4475), (0.38, 0.40, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    # Fixed lumbar / lower pelvis support pad behind hips
    eq._add_beveled_box("ACM_LumbarPost", (0.0, 0.22, 0.56), (0.068, 0.068, 0.36), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("ACM_LumbarPad", (0.0, 0.165, 0.65), (0.34, 0.065, 0.20), mats["leather"], bevel_width=0.016, segments=3, parent=root)

    # Front foot / ankle hook rollers (Y = -0.42, Z = 0.16)
    eq._add_beveled_box("ACM_FootPost", (0.0, -0.42, 0.16), (0.060, 0.060, 0.26), mats["steel"], bevel_width=0.005, parent=root)
    eq._add_cyl("ACM_FootBar", (0.0, -0.42, 0.19), 0.016, 0.54, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        eq._add_cyl(
            f"ACM_FootRoller_{sx}",
            (sx * 0.165, -0.42, 0.19),
            0.044,
            0.18,
            mats["leather"],
            verts=24,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.012,
            parent=root,
        )

    # Side pivot pedestals holding main crunch cam axis at (0, +0.06, 0.66)
    pivot_loc = Vector((0.0, 0.06, 0.66))
    for sx in (-1, 1):
        eq._add_beveled_box(f"ACM_SidePillar_{sx}", (sx * 0.32, 0.06, 0.36), (0.062, 0.085, 0.66), mats["steel"], bevel_width=0.006, parent=root)
        eq._add_cyl(f"ACM_PivotCap_{sx}", (sx * 0.32, 0.06, 0.66), 0.060, 0.055, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)
        eq._add_cyl(f"ACM_PivotAccent_{sx}", (sx * 0.352, 0.06, 0.66), 0.022, 0.010, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Rear weight stack tower (at Y = +0.78m)
    for sx in (-1, 1):
        eq._add_beveled_box(f"ACM_StackPost_{sx}", (sx * 0.24, 0.78, 0.76), (0.065, 0.065, 1.46), mats["steel"], bevel_width=0.006, parent=root)
        eq._add_cyl(f"ACM_StackRod_{sx}", (sx * 0.11, 0.78, 0.72), 0.010, 1.32, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    eq._add_beveled_box("ACM_StackTop", (0.0, 0.78, 1.50), (0.56, 0.085, 0.070), mats["steel"], bevel_width=0.007, parent=root)

    # Weight stack plates (bottom 5 static + top 6 animated stack block!)
    for i in range(5):
        pz = 0.14 + i * 0.052
        eq._add_beveled_box(f"ACM_StaticPlate_{i}", (0.0, 0.78, pz), (0.34, 0.11, 0.042), mats["rubber"], bevel_width=0.005, segments=2, parent=root)

    stack_ctrl = bpy.data.objects.new("ACM_ActiveStack", None)
    stack_ctrl.parent = root
    stack_ctrl.location = Vector((0.0, 0.78, 0.40))
    bpy.context.scene.collection.objects.link(stack_ctrl)
    for i in range(6):
        pz = i * 0.052
        eq._add_beveled_box(f"ACM_LiftPlate_{i}", (0.0, 0.0, pz), (0.34, 0.11, 0.042), mats["rubber"], bevel_width=0.005, segments=2, parent=stack_ctrl)
    eq._add_cyl(
        "ACM_StackPin",
        (0.0, -0.065, 0.0),
        0.011,
        0.045,
        mats["accent"],
        verts=16,
        rot=(math.pi / 2, 0, 0),
        bevel_width=0.002,
        parent=stack_ctrl,
    )

    # Overhead pulley connecting cam lever to active stack
    eq._add_cyl("ACM_TopPulley", (0.0, 0.72, 1.43), 0.048, 0.020, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    stack_pulley = bpy.data.objects.new("ACM_StackPulley", None)
    stack_pulley.parent = root
    stack_pulley.location = Vector((0.0, 0.76, 1.43))
    bpy.context.scene.collection.objects.link(stack_pulley)
    stack_top_anchor = bpy.data.objects.new("ACM_StackTopAnchor", None)
    stack_top_anchor.parent = stack_ctrl
    stack_top_anchor.location = Vector((0.0, 0.0, 0.30))
    bpy.context.scene.collection.objects.link(stack_top_anchor)
    eq.create_dynamic_segment("ACM_StackCableVert", stack_pulley, stack_top_anchor, 0.0042, mats["cable"])

    # Center-spine pivoting upper crunch assembly (Technogym/Hammer Strength style: clear unobstructed view of abs!)
    crunch_pivot = bpy.data.objects.new("ACM_CrunchPivot", None)
    crunch_pivot.parent = root
    crunch_pivot.location = pivot_loc
    bpy.context.scene.collection.objects.link(crunch_pivot)

    # Center anodized steel spine arm rising behind the backrest pad to upper shoulder level
    eq._add_beveled_box("ACM_CenterArm", (0.0, 0.19, 0.28), (0.072, 0.064, 0.58), mats["steel"], bevel_width=0.006, parent=crunch_pivot)
    # Upper back / shoulder bolster pad mounted cleanly on front of spine arm (behind athlete's upper back)
    eq._add_beveled_box("ACM_UpperBackPad", (0.0, 0.135, 0.44), (0.36, 0.068, 0.24), mats["leather"], bevel_width=0.018, segments=4, parent=crunch_pivot)
    # Upper shoulder crossbar spanning behind shoulders
    eq._add_beveled_box("ACM_ShoulderCross", (0.0, 0.175, 0.56), (0.58, 0.052, 0.052), mats["steel"], bevel_width=0.006, parent=crunch_pivot)

    # Twin over-shoulder curved handle arms sweeping forward beside shoulders to ergonomic chest-height grips
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"ACM_OverShoulderArm_{sx}",
            (sx * 0.26, -0.02, 0.56),
            (0.040, 0.40, 0.040),
            mats["steel"],
            bevel_width=0.005,
            parent=crunch_pivot,
        )
        # Sleek angled padded shoulder bolster cushion resting gently above clavicle
        eq._add_cyl(
            f"ACM_ShoulderRoller_{sx}",
            (sx * 0.21, -0.04, 0.51),
            0.036,
            0.14,
            mats["leather"],
            verts=24,
            rot=(0.0, math.pi / 2, 0.0),
            bevel_width=0.010,
            parent=crunch_pivot,
        )
        # Ergonomic vertical rubber grip handles right in front of upper chest/shoulders
        eq._add_cyl(
            f"ACM_HandleGrip_{sx}",
            (sx * 0.24, -0.22, 0.50),
            0.020,
            0.16,
            mats["rubber"],
            verts=20,
            rot=(math.radians(-10), 0.0, 0.0),
            bevel_width=0.004,
            parent=crunch_pivot,
        )
        eq._add_cyl(
            f"ACM_HandleCap_{sx}",
            (sx * 0.24, -0.22, 0.585),
            0.022,
            0.014,
            mats["chrome"],
            verts=20,
            bevel_width=0.002,
            parent=crunch_pivot,
        )

    # Rear cam cable link from center spine arm to stack pulley
    cam_anchor = bpy.data.objects.new("ACM_CamCableAnchor", None)
    cam_anchor.parent = crunch_pivot
    cam_anchor.location = Vector((0.0, 0.23, 0.46))
    bpy.context.scene.collection.objects.link(cam_anchor)
    eq.create_dynamic_segment("ACM_CamCableLink", cam_anchor, stack_pulley, 0.0042, mats["cable"])

    # Exact hand grip Empties parented to crunch_pivot
    grip_l = bpy.data.objects.new("ACM_Grip_L", None)
    grip_l.parent = crunch_pivot
    grip_l.location = Vector((0.24, -0.22, 0.49))
    bpy.context.scene.collection.objects.link(grip_l)

    grip_r = bpy.data.objects.new("ACM_Grip_R", None)
    grip_r.parent = crunch_pivot
    grip_r.location = Vector((-0.24, -0.22, 0.49))
    bpy.context.scene.collection.objects.link(grip_r)

    bpy.context.view_layer.update()
    return root, crunch_pivot, stack_ctrl, grip_l, grip_r


def build_captains_chair(location=(0.0, 0.0, 0.0)):
    """Commercial Obsidian Captain's Chair / Vertical Knee Raise (VKR) station."""
    bpy, Vector, _, _, _, eq, _ = _blender_imports()
    mats = eq.get_gym_materials()

    root = bpy.data.objects.new("CaptainsChairRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy H-frame base with rubber end-caps
    for sx in (-1, 1):
        eq._add_beveled_box(f"CC_BaseRail_{sx}", (sx * 0.40, -0.02, 0.032), (0.075, 1.06, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        for sy in (-1, 1):
            eq._add_beveled_box(
                f"CC_FootCap_{sx}_{sy}",
                (sx * 0.40, -0.02 + sy * 0.53, 0.026),
                (0.088, 0.06, 0.052),
                mats["rubber"],
                bevel_width=0.008,
                parent=root,
            )
    eq._add_beveled_box("CC_BaseCross", (0.0, 0.24, 0.032), (0.82, 0.075, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Twin main vertical uprights rising behind athlete + structural crossbars
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"CC_Upright_{sx}",
            (sx * 0.34, 0.24, 0.96),
            (0.072, 0.078, 1.84),
            mats["steel"],
            bevel_width=0.007,
            rot=(math.radians(-3.0), 0.0, 0.0),
            parent=root,
        )
        # Diagonal front-base stabilizer gussets
        eq._add_beveled_box(
            f"CC_Gusset_{sx}",
            (sx * 0.37, 0.06, 0.28),
            (0.056, 0.056, 0.56),
            mats["steel"],
            bevel_width=0.005,
            rot=(math.radians(32.0), 0.0, 0.0),
            parent=root,
        )
        # Step-up foot pegs tucked cleanly outside leg path
        eq._add_beveled_box(f"CC_StepPeg_{sx}", (sx * 0.44, -0.14, 0.34), (0.14, 0.075, 0.028), mats["rubber"], bevel_width=0.005, parent=root)

    eq._add_beveled_box("CC_MidCross", (0.0, 0.23, 0.95), (0.68, 0.065, 0.065), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("CC_TopCross", (0.0, 0.20, 1.72), (0.68, 0.065, 0.065), mats["steel"], bevel_width=0.006, parent=root)
    # Subtle cyan accent strip along top header
    eq._add_beveled_box("CC_HeaderAccent", (0.0, 0.165, 1.72), (0.36, 0.008, 0.012), mats["accent"], bevel_width=0.002, parent=root)

    # Plush vertical leather backrest (front surface at Y = +0.11m, Z = 0.92..1.60m)
    eq._add_beveled_box("CC_BackPlate", (0.0, 0.185, 1.26), (0.36, 0.045, 0.68), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("CC_BackPad", (0.0, 0.145, 1.26), (0.34, 0.072, 0.66), mats["leather"], bevel_width=0.020, segments=4, parent=root)

    # Twin forward-cantilevered forearm support arms & plush elbow pads (pad top at Z = 1.375m)
    for sx in (-1, 1):
        eq._add_beveled_box(f"CC_ArmBeam_{sx}", (sx * 0.28, -0.10, 1.305), (0.056, 0.66, 0.052), mats["steel"], bevel_width=0.006, parent=root)
        eq._add_beveled_box(
            f"CC_ArmBrace_{sx}",
            (sx * 0.28, 0.08, 1.15),
            (0.048, 0.048, 0.38),
            mats["steel"],
            bevel_width=0.005,
            rot=(math.radians(-42.0), 0.0, 0.0),
            parent=root,
        )
        # Beveled matte leather forearm cushion pad (top Z = 1.378m, width 0.125m, length 0.34m)
        eq._add_beveled_box(
            f"CC_ArmPad_{sx}",
            (sx * 0.275, -0.15, 1.348),
            (0.125, 0.34, 0.060),
            mats["leather"],
            bevel_width=0.016,
            segments=4,
            parent=root,
        )
        # Vertical chrome + rubber hand grip handle at front tip of forearm arm
        eq._add_cyl(f"CC_HandlePost_{sx}", (sx * 0.275, -0.40, 1.43), 0.014, 0.22, mats["chrome"], verts=20, bevel_width=0.002, parent=root)
        eq._add_cyl(f"CC_HandleGrip_{sx}", (sx * 0.275, -0.40, 1.445), 0.021, 0.15, mats["rubber"], verts=20, bevel_width=0.004, parent=root)

    return root


# ---------------------------------------------------------------------------
# Shared Rig Helpers
# ---------------------------------------------------------------------------


def _set_all_poles_neg90(arm):
    _, _, _, _, _, _, rp = _blender_imports()
    for bname in ("lowerarm_l", "lowerarm_r", "calf_l", "calf_r"):
        rp.set_pole_angle(arm, bname, -90.0)


def _set_straight_knee_poles(arm):
    """Compensate MakeHuman mirrored thigh bone roll (±28 deg) so knees track dead-straight forward."""
    _, _, _, _, _, _, rp = _blender_imports()
    rp.set_pole_angle(arm, "calf_l", -145.0)
    rp.set_pole_angle(arm, "calf_r", -35.0)


def _parent_empty_to_bone(emp, arm_obj, bone_name, world_pos):
    """Attach an Empty cleanly to a bone at the exact desired current world_pos."""
    bpy, Vector, _, _, _, _, _ = _blender_imports()
    bpy.context.view_layer.update()
    emp.parent = arm_obj
    emp.parent_type = "BONE"
    emp.parent_bone = bone_name
    pb = arm_obj.pose.bones[bone_name]
    bone_tail_mat = (arm_obj.matrix_world @ pb.matrix).copy()
    bone_tail_mat.translation = arm_obj.matrix_world @ pb.tail
    emp.matrix_parent_inverse = bone_tail_mat.inverted()
    emp.location = Vector(world_pos)


def _keyframe_secondary_pulse(mat, keyframes):
    val_node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if not val_node:
        return
    for frame, strength in keyframes:
        val_node.outputs[0].default_value = strength
        val_node.outputs[0].keyframe_insert(data_path="default_value", frame=frame)


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


# ---------------------------------------------------------------------------
# 10 Core Exercise Scene Builders
# ---------------------------------------------------------------------------


def build_forearm_plank(res=640, samples=16, frame_end=48):
    """Forearm Plank: prone isometric hold with subtle realistic breathing/core bracing + pulsing abs/obliques glow."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs", "obliques"),
        secondary_muscles=("glutes", "front_delt"),
    )

    build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.12, width=0.78, thickness=0.022)

    # Straight plank tilt (~9.5 deg from ankles up to shoulders), head facing -Y, toes at +Y
    arm.rotation_euler = Euler((math.radians(80.5), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.86, 0.145))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    # Neutral elongated neck looking gently down at mat between hands
    rp.set_pose_bone_rot(arm, "neck_01", (-18, 0, 0))
    rp.set_pose_bone_rot(arm, "head", (-6, 0, 0))

    # Forearms parallel on mat: elbows stacked directly under shoulders (y ≈ -0.58, z ≈ 0.068), wrists forward
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.16, -0.84, 0.054))
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.21, -0.30, -0.22))
        rp.set_pose_bone_rot(arm, f"hand_{side.lower()}", (12, 0, 0))
        rp.set_finger_grip(arm, side.lower(), 0.45)

        # Toes tucked vertically on mat hip-width apart, legs laser-straight
        ik[f"IK_Foot_{side}"].location = Vector((sx * 0.13, 0.77, 0.165))
        ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.13, 0.35, -0.30))
        rp.set_pose_bone_rot(arm, f"foot_{side.lower()}", (22, 0, 0))

    # Subtle realistic diaphragmatic breathing + core micro-brace across 48f loop (zero hip sag!)
    for f, dz, sp1, sp2, sp3, clav in (
        (1,  0.000, -1.0,  0.5,  1.0,  0.0),
        (13, 0.006, -1.8,  1.2,  2.2,  2.0),
        (25, 0.011, -2.5,  2.0,  3.2,  3.5),
        (37, 0.005, -1.6,  1.1,  2.0,  1.8),
        (49, 0.000, -1.0,  0.5,  1.0,  0.0),
    ):
        rp.keyframe_obj_loc(arm, f, (0.0, 0.86, 0.145 + dz))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "clavicle_l", f, (0, 0, clav))
        rp.keyframe_pose_bone_rot(arm, "clavicle_r", f, (0, 0, -clav))

    # Purposeful rhythmic electric-cyan core bracing pulse
    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.65), (49, 1.15)])
    _keyframe_secondary_pulse(mat, [(1, 0.45), (13, 0.72), (25, 1.05), (37, 0.72), (49, 0.45)])
    rp.smooth_all_actions()

    # Wide low side-3/4 right angle showing full head-to-toes alignment, forearms, mat & glowing cyan abs/obliques
    studio.setup_camera((-2.52, -1.08, 0.72), (0.0, -0.02, 0.24), lens=44.0)
    return scene


def build_side_plank(res=640, samples=16, frame_end=48):
    """Side Plank: lateral isometric hold on right forearm with pulsing obliques/abs glow & subtle breathing."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=("glutes", "side_delt"),
    )

    build_exercise_mat(location=(0.0, 0.0, 0.0), length=0.82, width=2.14, thickness=0.022)

    # Side-lying diagonal straight line on RIGHT forearm (head toward -X, feet toward +X, chest square to -Y)
    # Right shoulder sits at Z≈0.32m so upper arm (0.26m) drops vertically onto elbow on mat (Z=0.055m)!
    arm.rotation_euler = Euler((0.0, math.radians(-78.5), 0.0), "XYZ")
    arm.location = Vector((0.88, 0.0, 0.145))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    # Keep head/neck cleanly aligned in straight diagonal line with spine
    rp.set_pose_bone_rot(arm, "neck_01", (0, 0, 2))
    rp.set_pose_bone_rot(arm, "head", (0, 0, 2))

    # Right (bottom) forearm flat on mat: elbow stacked vertically below right shoulder, forearm angled cleanly forward-left
    ik["IK_Hand_R"].location = Vector((-0.66, -0.25, 0.048))
    ik["Pole_Elbow_R"].location = Vector((-0.44, 0.36, -0.22))
    rp.set_finger_grip(arm, "r", 0.20)

    # Left (top) hand resting confidently on top hip crest with elbow pointing cleanly up
    ik["IK_Hand_L"].location = Vector((-0.06, -0.02, 0.47))
    ik["Pole_Elbow_L"].location = Vector((-0.26, 0.08, 0.88))
    rp.set_finger_grip(arm, "l", 0.30)

    # Feet stacked/staggered cleanly on mat
    ik["IK_Foot_R"].location = Vector((0.77, 0.04, 0.080))
    ik["IK_Foot_L"].location = Vector((0.74, -0.10, 0.098))
    ik["Pole_Knee_R"].location = Vector((0.36, -0.45, 0.12))
    ik["Pole_Knee_L"].location = Vector((0.34, -0.52, 0.24))

    # Subtle realistic isometric breathing & lateral rib/hip micro-brace (zero hip sag!)
    for f, dz, lat_bend in (
        (1,  0.000, 0.0),
        (13, 0.006, 1.0),
        (25, 0.011, 1.8),
        (37, 0.005, 0.9),
        (49, 0.000, 0.0),
    ):
        rp.keyframe_obj_loc(arm, f, (0.88, 0.0, 0.145 + dz))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (0, 0, -lat_bend))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (0, 0, -lat_bend * 0.8))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.65), (49, 1.15)])
    _keyframe_secondary_pulse(mat, [(1, 0.48), (13, 0.72), (25, 1.05), (37, 0.72), (49, 0.48)])
    rp.smooth_all_actions()

    # Wide front-3/4 camera framing full head-to-feet diagonal plank, stacked forearm on mat & glowing cyan obliques
    studio.setup_camera((-0.58, -2.62, 0.78), (0.02, 0.0, 0.30), lens=44.0)
    return scene


def build_dead_bug(res=640, samples=16, frame_end=48):
    """Dead Bug: supine tabletop on mat, alternating contralateral arm overhead + opposite leg extension."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.14, width=0.78, thickness=0.022)

    # Supine on mat: -90 deg X maps head -> +Y, feet -> -Y, back -> -Z (down on mat), abs -> +Z (up)
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, 0.130))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    # Lower back pressed flat into mat, head relaxed on mat
    rp.set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (5, 0, 0))

    rp.set_finger_grip(arm, "l", 0.15)
    rp.set_finger_grip(arm, "r", 0.15)

    hand_up_l = (0.20, 0.50, 0.67)
    hand_up_r = (-0.20, 0.50, 0.67)
    elbow_up_l = (0.28, 0.22, 0.42)
    elbow_up_r = (-0.28, 0.22, 0.42)

    hand_ext_l = (0.20, 1.03, 0.16)
    hand_ext_r = (-0.20, 1.03, 0.16)
    elbow_ext_l = (0.24, 0.78, 0.04)
    elbow_ext_r = (-0.24, 0.78, 0.04)

    foot_tab_l = (0.15, -0.38, 0.55)
    foot_tab_r = (-0.15, -0.38, 0.55)
    knee_tab_l = (0.15, 0.28, 0.92)
    knee_tab_r = (-0.15, 0.28, 0.92)

    foot_ext_l = (0.15, -0.82, 0.18)
    foot_ext_r = (-0.15, -0.82, 0.18)
    knee_ext_l = (0.15, -0.35, 0.52)
    knee_ext_r = (-0.15, -0.35, 0.52)

    schedule = [
        (1,  hand_up_l,  elbow_up_l,  hand_up_r,  elbow_up_r,  foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
        (11, hand_up_l,  elbow_up_l,  hand_ext_r, elbow_ext_r, foot_ext_l, knee_ext_l, foot_tab_r, knee_tab_r),
        (15, hand_up_l,  elbow_up_l,  hand_ext_r, elbow_ext_r, foot_ext_l, knee_ext_l, foot_tab_r, knee_tab_r),
        (25, hand_up_l,  elbow_up_l,  hand_up_r,  elbow_up_r,  foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
        (35, hand_ext_l, elbow_ext_l, hand_up_r,  elbow_up_r,  foot_tab_l, knee_tab_l, foot_ext_r, knee_ext_r),
        (39, hand_ext_l, elbow_ext_l, hand_up_r,  elbow_up_r,  foot_tab_l, knee_tab_l, foot_ext_r, knee_ext_r),
        (49, hand_up_l,  elbow_up_l,  hand_up_r,  elbow_up_r,  foot_tab_l, knee_tab_l, foot_tab_r, knee_tab_r),
    ]
    for f, hl, el, hr, er, fl, kl, fr, kr in schedule:
        rp.keyframe_obj_loc(ik["IK_Hand_L"], f, hl)
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el)
        rp.keyframe_obj_loc(ik["IK_Hand_R"], f, hr)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, er)
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, fl)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, kl)
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, fr)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, kr)

    mq.keyframe_muscle_pulse(mat, [(1, 1.25), (13, 2.20), (25, 1.25), (37, 2.20), (49, 1.25)])
    rp.smooth_all_actions()

    # Generous side-3/4 elevated view fitting full extended fingertip-to-sneaker span inside frame
    studio.setup_camera((-2.14, -1.26, 1.28), (0.0, 0.04, 0.30), lens=44.0)
    return scene


def build_bird_dog(res=640, samples=16, frame_end=48):
    """Bird Dog: quadruped tabletop on mat, alternating horizontal right-arm + left-leg extension."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs", "lower_back"),
        secondary_muscles=("glutes", "obliques", "rear_delt"),
    )

    build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.08, width=0.78, thickness=0.022)

    arm.rotation_euler = Euler((math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.85, 0.535))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-12, 0, 0))
    rp.set_pose_bone_rot(arm, "head", (-6, 0, 0))

    rp.set_finger_grip(arm, "l", 0.10)
    rp.set_finger_grip(arm, "r", 0.10)

    hand_plt_l = (0.18, -0.58, 0.046)
    hand_plt_r = (-0.18, -0.58, 0.046)
    elbow_plt_l = (0.24, -0.18, 0.28)
    elbow_plt_r = (-0.24, -0.18, 0.28)

    hand_ext_l = (0.16, -1.09, 0.53)
    hand_ext_r = (-0.16, -1.09, 0.53)
    elbow_ext_l = (0.26, -0.82, 0.24)
    elbow_ext_r = (-0.26, -0.82, 0.24)

    foot_plt_l = (0.14, 0.34, 0.090)
    foot_plt_r = (-0.14, 0.34, 0.090)
    knee_plt_l = (0.14, -0.18, -0.45)
    knee_plt_r = (-0.14, -0.18, -0.45)

    foot_ext_l = (0.13, 0.77, 0.53)
    foot_ext_r = (-0.13, 0.77, 0.53)
    knee_ext_l = (0.13, 0.32, 0.05)
    knee_ext_r = (-0.13, 0.32, 0.05)

    schedule = [
        (1,  hand_plt_l, elbow_plt_l, hand_plt_r, elbow_plt_r, foot_plt_l, knee_plt_l, foot_plt_r, knee_plt_r, 32, 32),
        (11, hand_plt_l, elbow_plt_l, hand_ext_r, elbow_ext_r, foot_ext_l, knee_ext_l, foot_plt_r, knee_plt_r, -12, 32),
        (15, hand_plt_l, elbow_plt_l, hand_ext_r, elbow_ext_r, foot_ext_l, knee_ext_l, foot_plt_r, knee_plt_r, -12, 32),
        (25, hand_plt_l, elbow_plt_l, hand_plt_r, elbow_plt_r, foot_plt_l, knee_plt_l, foot_plt_r, knee_plt_r, 32, 32),
        (35, hand_ext_l, elbow_ext_l, hand_plt_r, elbow_plt_r, foot_plt_l, knee_plt_l, foot_ext_r, knee_ext_r, 32, -12),
        (39, hand_ext_l, elbow_ext_l, hand_plt_r, elbow_plt_r, foot_plt_l, knee_plt_l, foot_ext_r, knee_ext_r, 32, -12),
        (49, hand_plt_l, elbow_plt_l, hand_plt_r, elbow_plt_r, foot_plt_l, knee_plt_l, foot_plt_r, knee_plt_r, 32, 32),
    ]
    for f, hl, el, hr, er, fl, kl, fr, kr, frot_l, frot_r in schedule:
        rp.keyframe_obj_loc(ik["IK_Hand_L"], f, hl)
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el)
        rp.keyframe_obj_loc(ik["IK_Hand_R"], f, hr)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, er)
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, fl)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, kl)
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, fr)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, kr)
        rp.keyframe_pose_bone_rot(arm, "foot_l", f, (frot_l, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "foot_r", f, (frot_r, 0, 0))

    mq.keyframe_muscle_pulse(mat, [(1, 1.20), (13, 2.15), (25, 1.20), (37, 2.15), (49, 1.20)])
    rp.smooth_all_actions()

    # Generous 3/4 front-right elevated camera giving crisp margin beyond fingertips and heel
    studio.setup_camera((-2.38, -1.35, 1.04), (0.0, -0.22, 0.34), lens=42.0)
    return scene


def build_kneeling_cable_crunch(res=640, samples=16, frame_end=48):
    """Kneeling Cable Rope Crunch: kneeling upright facing high cable tower, true spinal curl with stationary hips."""
    bpy, Vector, Euler, studio, mq, eq, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    _, pulley_anchor = eq.build_cable_tower(location=(0.0, -0.82, 0.0))
    build_knee_pad(location=(0.0, 0.14, 0.0), width=0.52, depth=0.34, thickness=0.032)

    arm.location = Vector((0.0, 0.14, -0.436))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Foot_{side}"].location = Vector((sx * 0.15, 0.59, 0.095))
        ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.15, -0.45, 0.04))
        rp.set_pose_bone_rot(arm, f"foot_{side.lower()}", (26, 0, 0))

    rp.set_pose_bone_rot(arm, "pelvis", (6, 0, 0))

    # Pin hands & rope knot cleanly to spine_03 with knot forward enough that cable always clears forehead
    _parent_empty_to_bone(ik["IK_Hand_L"], arm, "spine_03", (0.15, -0.05, 1.15))
    _parent_empty_to_bone(ik["IK_Hand_R"], arm, "spine_03", (-0.15, -0.05, 1.15))

    knot_ctrl = rp.create_empty("CrunchRopeKnot", (0.0, -0.22, 1.32))
    _parent_empty_to_bone(knot_ctrl, arm, "spine_03", (0.0, -0.22, 1.32))

    grip_l = rp.create_empty("CrunchGrip_L", (0.0, -0.02, -0.01), parent=ik["IK_Hand_L"])
    grip_r = rp.create_empty("CrunchGrip_R", (0.0, -0.02, -0.01), parent=ik["IK_Hand_R"])
    eq.build_tricep_rope_rig(pulley_anchor, knot_ctrl, grip_l, grip_r)

    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    for f, sp1, sp2, sp3, nk, el_y, el_z in (
        (1,   2,  3,  4,  6, -0.58, 0.88),
        (12, 13, 16, 17, 10, -0.68, 0.62),
        (23, 24, 28, 30, 14, -0.74, 0.34),
        (27, 24, 28, 30, 14, -0.74, 0.34),
        (38, 13, 16, 17, 10, -0.68, 0.62),
        (49,  2,  3,  4,  6, -0.58, 0.88),
    ):
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (nk, 0, 0))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.22, el_y, el_z))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-0.22, el_y, el_z))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (12, 1.55), (25, 2.25), (38, 1.55), (49, 1.15)])
    rp.smooth_all_actions()

    # Side-3/4 right camera framing BOTH the sleek high cable tower + weight stack AND the kneeling athlete cleanly
    studio.setup_camera((-2.35, -0.95, 1.24), (0.0, -0.34, 0.84), lens=42.0)
    return scene


def build_cable_pallof_press(res=640, samples=16, frame_end=48):
    """Standing Cable Pallof Press: sideways to mid-chest cable column, anti-rotation straight midline press."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques", "abs"),
        secondary_muscles=("glutes", "front_delt"),
    )
    _set_secondary_glow(mat, 0.55)

    _, pulley_anchor = build_adjustable_cable_column(location=(-1.05, -0.34, 0.0), pulley_z=1.24, rot_z=-math.pi / 2)

    arm.location = Vector((0.18, 0.04, -0.045))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)
    _set_straight_knee_poles(arm)

    rp.set_pose_bone_rot(arm, "pelvis", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.39, 0.04, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.03, 0.04, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.40, -0.60, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.04, -0.60, 0.48))

    handle_ctrl = rp.create_empty("PallofHandleCtrl", (0.18, -0.22, 1.24))
    build_d_handle(handle_ctrl, pulley_anchor, handle_axis="Z")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.028, 0.0, 0.025))
    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((-0.028, 0.0, -0.025))

    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    for f, hy, el_y, el_z in (
        (1,  -0.22, 0.35, 0.96),
        (12, -0.37, 0.20, 0.96),
        (22, -0.52, 0.08, 0.98),
        (28, -0.52, 0.08, 0.98),
        (38, -0.37, 0.20, 0.96),
        (49, -0.22, 0.35, 0.96),
    ):
        rp.keyframe_obj_loc(handle_ctrl, f, (0.18, hy, 1.24))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.64, el_y, el_z))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-0.28, el_y, el_z))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (12, 1.65), (25, 2.30), (38, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((1.22, -2.52, 1.44), (-0.16, -0.10, 0.98), lens=45.0)
    return scene


def build_cable_woodchopper(res=640, samples=16, frame_end=48):
    """Standing Cable Woodchopper: high-to-low diagonal rotational chop with long arms and smooth back-heel pivot."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("obliques",),
        secondary_muscles=("abs", "front_delt", "glutes"),
    )
    _set_secondary_glow(mat, 0.65)

    _, pulley_anchor = build_adjustable_cable_column(location=(-1.08, -0.18, 0.0), pulley_z=2.04, rot_z=-math.pi / 2)

    arm.location = Vector((0.18, 0.04, -0.045))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)
    _set_straight_knee_poles(arm)

    ik["IK_Foot_L"].location = Vector((0.46, 0.02, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.48, -0.58, 0.48))

    handle_ctrl = rp.create_empty("ChopHandleCtrl", (-0.24, -0.26, 1.62))
    build_d_handle(handle_ctrl, pulley_anchor, handle_axis="Z")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.025, 0.0, -0.025))
    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((-0.025, 0.0, 0.025))

    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    for f, hpos, pel_y, sp1_y, sp2_y, sp3_y, sp_flex, rf_z, rf_rot, rk_x, el_l, el_r in (
        (1,  (-0.24, -0.26, 1.62), -14, -12, -14, -16, -2, 0.074, (0, 0, 0),   -0.18, (0.28, -0.02, 1.24), (-0.42, 0.14, 1.38)),
        (13, (0.14,  -0.46, 1.20),   0,   0,   0,   0,  3, 0.082, (-6, 0, 8),  -0.06, (0.62, -0.10, 0.96), (-0.24, -0.08, 0.98)),
        (23, (0.54,  -0.32, 0.78),  18,  13,  16,  17,  7, 0.105, (-18, 0, 22), 0.12, (0.72, 0.08, 0.84),  (0.18, -0.20, 0.88)),
        (27, (0.54,  -0.32, 0.78),  18,  13,  16,  17,  7, 0.105, (-18, 0, 22), 0.12, (0.72, 0.08, 0.84),  (0.18, -0.20, 0.88)),
        (37, (0.14,  -0.46, 1.20),   0,   0,   0,   0,  3, 0.082, (-6, 0, 8),  -0.06, (0.62, -0.10, 0.96), (-0.24, -0.08, 0.98)),
        (49, (-0.24, -0.26, 1.62), -14, -12, -14, -16, -2, 0.074, (0, 0, 0),   -0.18, (0.28, -0.02, 1.24), (-0.42, 0.14, 1.38)),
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

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((0.96, -2.72, 1.48), (-0.12, -0.06, 1.00), lens=44.0)
    return scene


def build_ab_crunch_machine(res=640, samples=16, frame_end=48):
    """Seated Ab Crunch Machine: seated forward spinal flexion synced with pivoting crunch cam arm & weight stack."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    _, crunch_pivot, stack_ctrl, grip_l, grip_r = build_ab_crunch_machine_prop(location=(0.0, 0.0, 0.0))

    arm.location = Vector((0.0, 0.02, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)
    _set_straight_knee_poles(arm)

    ik["IK_Foot_L"].location = Vector((0.16, -0.34, 0.125))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.34, 0.125))
    ik["Pole_Knee_L"].location = Vector((0.16, -0.88, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.88, 0.56))
    rp.set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    # Lock hands snugly onto pivoting machine rubber handles
    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    # Synchronized forward spinal crunch + center-spine machine pivot rotation!
    # Elbows stay tucked forward/down cleanly in front of ribs, zero obstruction of glowing cyan abs!
    for f, piv_deg, sp1, sp2, sp3, nk, stk_dz, el_x, el_y, el_z in (
        (1,   0.0,  0,  0,  0,  0, 0.00, 0.26, -0.58, 0.78),
        (12, 16.0,  6,  8,  7,  2, 0.09, 0.26, -0.68, 0.66),
        (23, 33.0, 12, 16, 15,  5, 0.18, 0.26, -0.78, 0.50),
        (27, 33.0, 12, 16, 15,  5, 0.18, 0.26, -0.78, 0.50),
        (38, 16.0,  6,  8,  7,  2, 0.09, 0.26, -0.68, 0.66),
        (49,  0.0,  0,  0,  0,  0, 0.00, 0.26, -0.58, 0.78),
    ):
        rp.keyframe_obj_rot(crunch_pivot, f, (piv_deg, 0.0, 0.0))
        rp.keyframe_obj_loc(stack_ctrl, f, (0.0, 0.78, 0.40 + stk_dz))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (sp2, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (sp3, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "neck_01", f, (nk, 0, 0))
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, (el_x, el_y, el_z))
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-el_x, el_y, el_z))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (12, 1.60), (25, 2.25), (38, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((-2.02, -1.46, 1.32), (0.0, 0.14, 0.84), lens=45.0)
    return scene


def build_captains_chair_knee_raise(res=640, samples=16, frame_end=48):
    """Captain's Chair Knee Raise: forearms supported on VKR pads, depressed shoulders, controlled knee raise + pelvic curl."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs",),
        secondary_muscles=("obliques",),
    )

    build_captains_chair(location=(0.0, 0.0, 0.0))

    # Suspended cleanly with forearms resting flush ON TOP of leather pads (Z=1.378) and back flush against backrest
    arm.location = Vector((0.0, -0.025, 0.222))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)
    _set_straight_knee_poles(arm)

    rp.set_pose_bone_rot(arm, "clavicle_l", (0, 0, -4))
    rp.set_pose_bone_rot(arm, "clavicle_r", (0, 0, 4))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.275, -0.39, 1.425))
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.280, -0.04, 1.00))
        rp.set_finger_grip(arm, side.lower(), 0.92)

    for f, pel_x, sp1_x, f_x, f_y, f_z, k_x, k_y, k_z, frot in (
        (1,    0,  0, 0.14,  0.02, 0.31, 0.14, -0.60, 0.74,  6),
        (12,  -5,  5, 0.14, -0.24, 0.58, 0.15, -0.78, 1.12, 10),
        (23, -12, 13, 0.14, -0.38, 0.86, 0.15, -0.68, 1.62, 14),
        (27, -12, 13, 0.14, -0.38, 0.86, 0.15, -0.68, 1.62, 14),
        (38,  -5,  5, 0.14, -0.24, 0.58, 0.15, -0.78, 1.12, 10),
        (49,   0,  0, 0.14,  0.02, 0.31, 0.14, -0.60, 0.74,  6),
    ):
        rp.keyframe_pose_bone_rot(arm, "pelvis", f, (pel_x, 0, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_01", f, (sp1_x, 0, 0))
        for side, sx in (("L", 1.0), ("R", -1.0)):
            rp.keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * f_x, f_y, f_z))
            rp.keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * k_x, k_y, k_z))
            rp.keyframe_pose_bone_rot(arm, f"foot_{side.lower()}", f, (frot, 0, 0))

    mq.keyframe_muscle_pulse(mat, [(1, 1.15), (12, 1.60), (25, 2.30), (38, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    studio.setup_camera((-1.82, -2.14, 1.42), (0.0, -0.02, 1.02), lens=44.0)
    return scene


def build_bicycle_crunch(res=640, samples=16, frame_end=48):
    """Bicycle Crunch: supine on mat, fingertips lightly beside ears, wide elbows, alternating shoulder-to-knee crossover."""
    bpy, Vector, Euler, studio, mq, _, rp = _blender_imports()
    scene = studio.setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = mq.build_mannequin(
        primary_muscles=("abs", "obliques"),
        secondary_muscles=(),
    )

    build_exercise_mat(location=(0.0, 0.0, 0.0), length=2.14, width=0.78, thickness=0.022)

    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, 0.130))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)
    _set_all_poles_neg90(arm)

    # Establish lifted crunch curl FIRST before evaluating exact world temple positions for hand parenting!
    rp.set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (10, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (15, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (16, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (8, 0, 0))
    bpy.context.view_layer.update()

    head_pb = arm.pose.bones["head"]
    head_center = arm.matrix_world @ ((head_pb.head + head_pb.tail) * 0.5)
    # Place wrists/fingertips cleanly beside ears/temples
    _parent_empty_to_bone(ik["IK_Hand_L"], arm, "head", head_center + Vector((0.15, -0.02, 0.01)))
    _parent_empty_to_bone(ik["IK_Hand_R"], arm, "head", head_center + Vector((-0.15, -0.02, 0.01)))
    rp.set_finger_grip(arm, "l", 0.15)
    rp.set_finger_grip(arm, "r", 0.15)
    rp.set_pose_bone_rot(arm, "foot_l", (14, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (14, 0, 0))

    foot_in_l = (0.14, -0.14, 0.44)
    knee_in_l = (0.14, 0.36, 0.90)
    foot_out_l = (0.15, -0.82, 0.22)
    knee_out_l = (0.15, -0.32, 0.56)

    foot_in_r = (-0.14, -0.14, 0.44)
    knee_in_r = (-0.14, 0.36, 0.90)
    foot_out_r = (-0.15, -0.82, 0.22)
    knee_out_r = (-0.15, -0.32, 0.56)

    foot_mid_l = (0.15, -0.44, 0.44)
    knee_mid_l = (0.15, 0.10, 0.82)
    foot_mid_r = (-0.15, -0.44, 0.44)
    knee_mid_r = (-0.15, 0.10, 0.82)

    # Wide textbook bicycle-crunch elbows pointing outward/forward toward incoming opposite knee
    schedule = [
        # (f, sp2_y, sp3_y, fl, kl, fr, kr, el_l, el_r)
        (1,   16,  22, foot_in_l,  knee_in_l,  foot_out_r, knee_out_r, (0.78, 0.24, 0.18), (-0.42, 0.10, 0.64)),
        (13,   0,   0, foot_mid_l, knee_mid_l, foot_mid_r, knee_mid_r, (0.78, 0.22, 0.34), (-0.78, 0.22, 0.34)),
        (25, -16, -22, foot_out_l, knee_out_l, foot_in_r,  knee_in_r,  (0.42, 0.10, 0.64), (-0.78, 0.24, 0.18)),
        (37,   0,   0, foot_mid_l, knee_mid_l, foot_mid_r, knee_mid_r, (0.78, 0.22, 0.34), (-0.78, 0.22, 0.34)),
        (49,  16,  22, foot_in_l,  knee_in_l,  foot_out_r, knee_out_r, (0.78, 0.24, 0.18), (-0.42, 0.10, 0.64)),
    ]
    for f, sp2_y, sp3_y, fl, kl, fr, kr, el_l, el_r in schedule:
        rp.keyframe_pose_bone_rot(arm, "spine_02", f, (15, sp2_y, 0))
        rp.keyframe_pose_bone_rot(arm, "spine_03", f, (16, sp3_y, 0))
        rp.keyframe_obj_loc(ik["IK_Foot_L"], f, fl)
        rp.keyframe_obj_loc(ik["Pole_Knee_L"], f, kl)
        rp.keyframe_obj_loc(ik["IK_Foot_R"], f, fr)
        rp.keyframe_obj_loc(ik["Pole_Knee_R"], f, kr)
        rp.keyframe_obj_loc(ik["Pole_Elbow_L"], f, el_l)
        rp.keyframe_obj_loc(ik["Pole_Elbow_R"], f, el_r)

    mq.keyframe_muscle_pulse(mat, [(1, 2.25), (13, 1.35), (25, 2.25), (37, 1.35), (49, 2.25)])
    rp.smooth_all_actions()

    # Generous elevated front-right 3/4 view fitting full mat, extended sneaker, wide elbows & twisting core
    studio.setup_camera((-1.92, -1.56, 1.40), (0.0, 0.04, 0.28), lens=44.0)
    return scene


CORE_EXERCISES = {
    "forearm-plank": build_forearm_plank,
    "side-plank": build_side_plank,
    "dead-bug": build_dead_bug,
    "bird-dog": build_bird_dog,
    "kneeling-cable-crunch": build_kneeling_cable_crunch,
    "cable-pallof-press": build_cable_pallof_press,
    "cable-woodchopper": build_cable_woodchopper,
    "ab-crunch-machine": build_ab_crunch_machine,
    "captains-chair-knee-raise": build_captains_chair_knee_raise,
    "bicycle-crunch": build_bicycle_crunch,
}


# ---------------------------------------------------------------------------
# Blender Runners: Preflight & Full Render
# ---------------------------------------------------------------------------


def run_preflight(exercise_ids, res=320, samples=8):
    bpy, _, _, _, _, _, _ = _blender_imports()
    os.makedirs(PREFLIGHT_DIR, exist_ok=True)
    t_all = time.time()
    for ex_id in exercise_ids:
        t0 = time.time()
        meta = EXERCISE_DISPLAY_META[ex_id]
        scene = CORE_EXERCISES[ex_id](res=res, samples=samples, frame_end=48)
        for tag, fnum in (("start", meta["start_frame"]), ("peak", meta["peak_frame"])):
            scene.frame_set(fnum)
            out_png = os.path.join(PREFLIGHT_DIR, f"{ex_id}_{tag}.png")
            scene.render.filepath = out_png
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_OK {ex_id} ({time.time() - t0:.2f}s)")
    print(f"PREFLIGHT_BATCH_DONE {len(exercise_ids)} exercises in {time.time() - t_all:.2f}s")


def run_full_render(exercise_ids, res=640, samples=16, frames=48):
    bpy, _, _, _, _, _, _ = _blender_imports()
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)

    for ex_id in exercise_ids:
        t0 = time.time()
        meta = EXERCISE_DISPLAY_META[ex_id]
        seq_dir = f"/tmp/render_seq_core_{ex_id}"
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene = CORE_EXERCISES[ex_id](res=res, samples=samples, frame_end=frames)
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        # Copy start + peak frames for final QA sheet
        shutil.copy2(
            os.path.join(seq_dir, f"frame_{meta['start_frame']:04d}.png"),
            os.path.join(QA_FRAMES_DIR, f"{ex_id}_start.png"),
        )
        shutil.copy2(
            os.path.join(seq_dir, f"frame_{meta['peak_frame']:04d}.png"),
            os.path.join(QA_FRAMES_DIR, f"{ex_id}_peak.png"),
        )

        # Convert peak contraction hero frame to 640x640 WebP q=82 via system python3 (PIL)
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

        # Encode H.264 MP4 (high profile 4.1, crf 20, yuv420p, faststart)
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
            f"FULL_RENDER_OK {ex_id}: render={dt_render:.2f}s "
            f"mp4={os.path.getsize(mp4_dst)}B webp={os.path.getsize(thumb_webp)}B"
        )


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Core slice 3D exercise renderer & QA runner")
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
    ex_ids = args.exercises if args.exercises else CORE_EXERCISE_IDS

    if args.mode == "preflight":
        run_preflight(ex_ids, res=args.res if args.res != 640 else 320, samples=args.samples if args.samples != 16 else 8)
    elif args.mode == "preflight-sheet":
        build_qa_sheet(
            PREFLIGHT_DIR,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  CORE SLICE PRE-FLIGHT QA",
            tile_size=260,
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
