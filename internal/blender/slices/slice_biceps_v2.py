import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

STORE_ROOT = "/cursor/stores/bc-0ca243f5-6832-4372-945d-8bcd23218786"
BLENDER_DIR = os.path.join(STORE_ROOT, "internal", "blender")
SLICES_DIR = os.path.join(BLENDER_DIR, "slices")
MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
MANIFEST_PATH = os.path.join(SLICES_DIR, "biceps_v2_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_biceps_v2.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_biceps_v2.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "bayesian-cable-curl",
    "standing-barbell-bicep-curl",
    "dumbbell-spider-curl",
    "single-arm-dumbbell-preacher-curl",
    "cross-body-dumbbell-hammer-curl",
    "ez-bar-reverse-curl",
    "dumbbell-zottman-curl",
    "cable-ez-bar-bicep-curl",
    "high-cable-bicep-curl",
    "cable-preacher-curl",
    "incline-dumbbell-hammer-curl",
    "barbell-drag-curl",
]

EXERCISE_LABELS = {
    "bayesian-cable-curl": "BAYESIAN CABLE CURL",
    "standing-barbell-bicep-curl": "STANDING BARBELL CURL",
    "dumbbell-spider-curl": "DUMBBELL SPIDER CURL",
    "single-arm-dumbbell-preacher-curl": "SINGLE-ARM DB PREACHER CURL",
    "cross-body-dumbbell-hammer-curl": "CROSS-BODY HAMMER CURL",
    "ez-bar-reverse-curl": "EZ-BAR REVERSE CURL",
    "dumbbell-zottman-curl": "DUMBBELL ZOTTMAN CURL",
    "cable-ez-bar-bicep-curl": "CABLE EZ-BAR CURL",
    "high-cable-bicep-curl": "HIGH-CABLE DOUBLE CURL",
    "cable-preacher-curl": "SEATED CABLE PREACHER CURL",
    "incline-dumbbell-hammer-curl": "INCLINE DB HAMMER CURL",
    "barbell-drag-curl": "BARBELL DRAG CURL",
}


# ==============================================================================
# BLENDER-SIDE IMPORTS (read-only reuse of shared pipeline + v1 helpers)
# ==============================================================================
def _init_blender_imports():
    for p in (BLENDER_DIR, SLICES_DIR):
        if p not in sys.path:
            sys.path.insert(0, p)
    import bpy
    from mathutils import Vector, Euler
    from studio_setup import setup_obsidian_studio, setup_camera
    from mannequin_builder import build_mannequin, keyframe_muscle_pulse
    from equipment_props import (
        get_gym_materials,
        _add_beveled_box,
        _add_cyl,
        build_hex_dumbbell,
        create_dynamic_segment,
    )
    from rig_pose import (
        create_empty,
        setup_limb_ik,
        set_pole_angle,
        set_finger_grip,
        set_pose_bone_rot,
        keyframe_pose_bone_rot,
        keyframe_obj_loc,
        keyframe_obj_rot,
        smooth_all_actions,
    )
    import slice_biceps as v1
    return {
        "bpy": bpy,
        "Vector": Vector,
        "Euler": Euler,
        "setup_obsidian_studio": setup_obsidian_studio,
        "setup_camera": setup_camera,
        "build_mannequin": build_mannequin,
        "keyframe_muscle_pulse": keyframe_muscle_pulse,
        "get_gym_materials": get_gym_materials,
        "_add_beveled_box": _add_beveled_box,
        "_add_cyl": _add_cyl,
        "build_hex_dumbbell": build_hex_dumbbell,
        "create_dynamic_segment": create_dynamic_segment,
        "create_empty": create_empty,
        "setup_limb_ik": setup_limb_ik,
        "set_pole_angle": set_pole_angle,
        "set_finger_grip": set_finger_grip,
        "set_pose_bone_rot": set_pose_bone_rot,
        "keyframe_pose_bone_rot": keyframe_pose_bone_rot,
        "keyframe_obj_loc": keyframe_obj_loc,
        "keyframe_obj_rot": keyframe_obj_rot,
        "smooth_all_actions": smooth_all_actions,
        "v1": v1,
    }


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


def _attach_prop(prop, target_obj, offset=(0, 0, 0), rot_deg=(0, 0, 0)):
    from mathutils import Vector, Euler
    prop.parent = target_obj
    prop.location = Vector(offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")


def _bone_world_head(arm, bname):
    return arm.matrix_world @ arm.pose.bones[bname].head


def _set_hand_twist(arm, side, twist_deg, pitch_deg=0.0, roll_deg=0.0):
    b = _init_blender_imports()
    b["set_pose_bone_rot"](arm, f"hand_{side}", (pitch_deg, twist_deg, roll_deg))


def _keyframe_hand_rot(arm, side, frame, euler_deg):
    b = _init_blender_imports()
    b["keyframe_pose_bone_rot"](arm, f"hand_{side}", frame, euler_deg)


# ==============================================================================
# NEW V2 EQUIPMENT PROP BUILDERS
# ==============================================================================

def build_adjustable_cable_tower(location=(0.0, -0.94, 0.0), rot_z=0.0, pulley_z=0.80, prefix="ACT"):
    """Commercial adjustable-height cable column with pulley carriage placed at arbitrary height Z."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    root = bpy.data.objects.new(f"{prefix}_Root", None)
    root.location = Vector(location)
    root.rotation_euler = (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    box(f"{prefix}_Base", (0.0, -0.06, 0.030), (0.64, 0.56, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        box(f"{prefix}_Post_{sx}", (sx * 0.24, -0.10, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        cyl(f"{prefix}_Rod_{sx}", (sx * 0.11, -0.12, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    box(f"{prefix}_TopBar", (0.0, -0.10, 2.20), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    box(f"{prefix}_FrontRail", (0.0, 0.10, 1.10), (0.062, 0.062, 2.12), mats["chrome"], bevel_width=0.005, parent=root)
    box(f"{prefix}_TopTie", (0.0, 0.00, 2.16), (0.076, 0.26, 0.068), mats["steel"], bevel_width=0.006, parent=root)

    # Adjustable sliding carriage at pulley_z
    box(f"{prefix}_Carriage", (0.0, 0.12, pulley_z), (0.095, 0.12, 0.14), mats["steel"], bevel_width=0.006, parent=root)
    box(f"{prefix}_PulleyFork", (0.0, 0.21, pulley_z), (0.048, 0.12, 0.072), mats["steel"], bevel_width=0.005, parent=root)
    cyl(f"{prefix}_PulleyWheel", (0.0, 0.24, pulley_z), 0.048, 0.020, mats["chrome"],
        verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    cyl(f"{prefix}_PopPin", (0.06, 0.12, pulley_z), 0.011, 0.042, mats["accent"],
        verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.055
        box(f"{prefix}_Plate_{i}", (0.0, -0.12, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    cyl(f"{prefix}_Pin", (0.0, -0.055, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
        verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    cyl(f"{prefix}_GuideCable", (0.0, 0.16, 1.15), 0.004, 1.98, mats["cable"], verts=12, bevel_width=0.0, parent=root)

    bpy.context.view_layer.update()
    world_exit = root.matrix_world @ Vector((0.0, 0.27, pulley_z))
    pulley_anchor = bpy.data.objects.new(f"{prefix}_PulleyAnchor", None)
    pulley_anchor.location = world_exit
    bpy.context.scene.collection.objects.link(pulley_anchor)
    return root, pulley_anchor


def build_dual_high_cable_station(half_span=1.34, pulley_z=1.56):
    """Commercial dual cable crossover station with left/right high pulleys and top arch crossbar."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    # Left (+X) tower faces -X (rot_z = +90 deg maps local +Y -> -X)
    # Right (-X) tower faces +X (rot_z = -90 deg maps local +Y -> +X)
    _, anchor_l = build_adjustable_cable_tower(
        location=(half_span, 0.0, 0.0), rot_z=math.pi / 2, pulley_z=pulley_z, prefix="DCC_L"
    )
    _, anchor_r = build_adjustable_cable_tower(
        location=(-half_span, 0.0, 0.0), rot_z=-math.pi / 2, pulley_z=pulley_z, prefix="DCC_R"
    )

    # Overhead steel crossover arch beam connecting both towers at Z = 2.22m
    span = half_span * 2.0 + 0.10
    box("DCC_ArchBeam", (0.0, 0.0, 2.22), (span, 0.092, 0.088), mats["steel"], bevel_width=0.008)
    for sx in (-1, 1):
        box(f"DCC_Gusset_{sx}", (sx * (half_span - 0.18), 0.0, 2.13), (0.28, 0.068, 0.095), mats["steel"], bevel_width=0.006)
        # Decorative overhead pull-up grip bars on arch
        cyl(f"DCC_PullupBar_{sx}", (sx * 0.34, -0.09, 2.16), 0.015, 0.26, mats["chrome"],
            verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002)
    return anchor_l, anchor_r


def build_straight_barbell(bar_ctrl, with_plates=True, plate_scale=1.0):
    """Straight commercial Olympic barbell (1.66m) with knurled shaft, chrome sleeves, rubber plates & collars."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]

    # Main straight chrome shaft (length 1.12m between inner flanges)
    cyl("BB_Shaft", (0.0, 0.0, 0.0), 0.0145, 1.14, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)

    for sx in (-1, 1):
        # Dark steel knurling grip band around shoulder-width grip zone (±0.15..±0.38m)
        cyl(f"BB_Knurl_{sx}", (sx * 0.26, 0.0, 0.0), 0.0156, 0.24, mats["steel"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=bar_ctrl)
        # Inner sleeve flange
        cyl(f"BB_Flange_{sx}", (sx * 0.56, 0.0, 0.0), 0.038, 0.024, mats["chrome"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        # Olympic 50mm loading sleeve
        cyl(f"BB_Sleeve_{sx}", (sx * 0.70, 0.0, 0.0), 0.025, 0.28, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

        if with_plates:
            r1 = 0.165 * plate_scale
            r2 = 0.132 * plate_scale
            cyl(f"BB_Plate1_{sx}", (sx * 0.610, 0.0, 0.0), r1, 0.042, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=bar_ctrl)
            cyl(f"BB_Plate1Hub_{sx}", (sx * 0.610, 0.0, 0.0), 0.048, 0.046, mats["steel"],
                verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            cyl(f"BB_Plate2_{sx}", (sx * 0.658, 0.0, 0.0), r2, 0.034, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.007, parent=bar_ctrl)
            cyl(f"BB_Collar_{sx}", (sx * 0.700, 0.0, 0.0), 0.036, 0.034, mats["chrome"],
                verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
    return bar_ctrl


def build_cable_ez_bar(bar_ctrl, pulley_anchor):
    """Compact revolving cambered EZ-curl cable attachment with dynamic steel cable to low pulley."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    seg = b["create_dynamic_segment"]
    create_empty = b["create_empty"]

    def add_bar_seg(name, p0, p1, radius=0.015, mat=None):
        v0, v1 = Vector(p0), Vector(p1)
        mid = (v0 + v1) * 0.5
        d = v1 - v0
        quat = d.normalized().to_track_quat("Z", "Y")
        cyl(name, tuple(mid), radius, d.length + 0.010, mat or mats["chrome"],
            verts=24, rot=quat.to_euler(), bevel_width=0.002, parent=bar_ctrl)

    for sx in (-1, 1):
        p_center = (0.0, 0.0, 0.016)
        p_in = (sx * 0.062, 0.0, 0.022)
        p_mid = (sx * 0.255, 0.0, -0.024)
        p_end = (sx * 0.345, 0.0, -0.002)

        add_bar_seg(f"CEZ_Center_{sx}", p_center, p_in, 0.0145)
        add_bar_seg(f"CEZ_Inner_{sx}", p_in, p_mid, 0.0155)
        g0 = Vector(p_in).lerp(Vector(p_mid), 0.16)
        g1 = Vector(p_in).lerp(Vector(p_mid), 0.86)
        add_bar_seg(f"CEZ_Grip_{sx}", tuple(g0), tuple(g1), 0.0185, mats["rubber"])
        add_bar_seg(f"CEZ_Outer_{sx}", p_mid, p_end, 0.0145)
        cyl(f"CEZ_EndCap_{sx}", p_end, 0.022, 0.018, mats["rubber"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

    # Center revolving swivel collar & eyelet protruding toward -Y (pulley direction)
    cyl("CEZ_SwivelCollar", (0.0, 0.0, 0.016), 0.021, 0.036, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    cyl("CEZ_SwivelEye", (0.0, -0.030, 0.016), 0.013, 0.044, mats["chrome"],
        verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=bar_ctrl)

    eye_anchor = create_empty("CEZ_EyeAnchor", (0.0, -0.046, 0.016), parent=bar_ctrl)
    seg("CEZ_Cable", pulley_anchor, eye_anchor, 0.0045, mats["cable"])
    return bar_ctrl


def build_named_d_handle(prefix, handle_ctrl, pulley_anchor, eye_local=(0.0, 0.095, -0.015), grip_axis="X"):
    """Commercial single D-handle supporting multiple names (for dual-pulley Hercules curls)."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    seg = b["create_dynamic_segment"]
    create_empty = b["create_empty"]

    if grip_axis == "Y":
        rot = (math.pi / 2, 0, 0)
        p_a, p_b = (0.0, 0.062, 0.0), (0.0, -0.062, 0.0)
        ring_rot = (math.pi / 2, 0, 0)
    else:
        rot = (0, math.pi / 2, 0)
        p_a, p_b = (0.062, 0.0, 0.0), (-0.062, 0.0, 0.0)
        ring_rot = (0, math.pi / 2, 0)

    cyl(f"{prefix}_Core", (0.0, 0.0, 0.0), 0.014, 0.135, mats["chrome"],
        verts=24, rot=rot, bevel_width=0.002, parent=handle_ctrl)
    cyl(f"{prefix}_Sleeve", (0.0, 0.0, 0.0), 0.018, 0.110, mats["rubber"],
        verts=24, rot=rot, bevel_width=0.003, parent=handle_ctrl)

    eye_anchor = create_empty(f"{prefix}_Eye", eye_local, parent=handle_ctrl)
    end_a = create_empty(f"{prefix}_EndA", p_a, parent=handle_ctrl)
    end_b = create_empty(f"{prefix}_EndB", p_b, parent=handle_ctrl)

    seg(f"{prefix}_StrapA", end_a, eye_anchor, 0.007, mats["rope"])
    seg(f"{prefix}_StrapB", end_b, eye_anchor, 0.007, mats["rope"])
    cyl(f"{prefix}_Ring", (0.0, 0.0, 0.0), 0.015, 0.022, mats["chrome"],
        verts=20, rot=ring_rot, bevel_width=0.002, parent=eye_anchor)
    seg(f"{prefix}_Cable", pulley_anchor, eye_anchor, 0.0045, mats["cable"])
    return handle_ctrl


# ==============================================================================
# ALL 12 V2 BICEPS EXERCISE BUILDERS
# ==============================================================================

def build_bayesian_cable_curl(res=640, samples=16, frame_end=48):
    """1. Bayesian Behind-the-Back Cable Curl (wrist-height rear pulley, ~20-deg behind-torso stretch)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    # Adjustable pulley set at wrist/low-hip height (Z = 0.82m), behind & slightly right of athlete
    _, pulley_anchor = build_adjustable_cable_tower(
        location=(-0.44, 0.94, 0.0), rot_z=math.pi - 0.20, pulley_z=0.82, prefix="BAY"
    )
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(
        sec_glow=0.45, loc=(0.0, -0.18, -0.025), staggered=True
    )

    # Free left hand braced cleanly on left hip
    ik["IK_Hand_L"].location = Vector((0.21, -0.20, 0.97))
    ik["Pole_Elbow_L"].location = Vector((0.58, 0.02, 1.10))
    b["set_finger_grip"](arm, "l", 0.30)

    # Working right arm parked ~20 deg behind torso plane (right shoulder at (-0.208, -0.202, 1.417))
    ik["Pole_Elbow_R"].location = Vector((-0.34, 0.65, 0.92))

    handle_ctrl = b["create_empty"]("BayDHandleCtrl", (-0.27, 0.02, 0.94))
    build_named_d_handle("BAY", handle_ctrl, pulley_anchor, eye_local=(-0.03, 0.095, -0.01))

    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((0.0, -0.015, 0.0))
    _set_hand_twist(arm, "r", 82)

    # Deep ~20-deg behind-torso start -> smooth curl keeping elbow parked behind torso line!
    for f, pos, rot in (
        (1,  (-0.27, 0.045, 0.950), (14, 0, -10)),
        (13, (-0.26, -0.34, 1.145), (4, 0, -10)),
        (25, (-0.23, -0.34, 1.330), (-14, 0, -10)),
        (37, (-0.26, -0.34, 1.145), (4, 0, -10)),
        (49, (-0.27, 0.045, 0.950), (14, 0, -10)),
    ):
        b["keyframe_obj_loc"](handle_ctrl, f, pos)
        b["keyframe_obj_rot"](handle_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-2.24, -1.44, 1.32), (-0.12, 0.16, 0.92), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["bayesian-cable-curl"],
    }


def build_standing_barbell_bicep_curl(res=640, samples=16, frame_end=48):
    """2. Standing Barbell Bicep Curl (straight Olympic barbell with plates, strict bilateral supinated)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(sec_glow=0.48)

    bar_ctrl = b["create_empty"]("StandingBB_Ctrl", (0.0, -0.10, 0.91))
    build_straight_barbell(bar_ctrl, with_plates=True, plate_scale=1.0)

    # Shoulder-width underhand supinated grip locked onto straight shaft
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.23, 0.015, -0.014))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.23, 0.015, -0.014))

    _set_hand_twist(arm, "l", -84)
    _set_hand_twist(arm, "r", 84)

    for f, pos in (
        (1,  (0.0, -0.10, 0.915)),
        (13, (0.0, -0.28, 1.155)),
        (25, (0.0, -0.22, 1.345)),
        (37, (0.0, -0.28, 1.155)),
        (49, (0.0, -0.10, 0.915)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.72, -2.22, 1.34), (0.0, -0.05, 0.95), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["standing-barbell-bicep-curl"],
    }


def build_dumbbell_spider_curl(res=640, samples=16, frame_end=48):
    """3. Dumbbell Spider Curl (chest-down prone on 45-deg incline bench, vertically hanging upper arms)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    Euler = b["Euler"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("biceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.45)

    # Commercial 45-deg incline bench rotated 180 deg around Z so backrest rises toward -Y!
    # Top edge of backrest sits at (0.0, -0.588, 1.053), facing up-and-back (+Y, +Z)
    bench = v1.build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=45.0)
    bench.rotation_euler = Euler((0.0, 0.0, math.pi), "XYZ")
    bpy.context.view_layer.update()

    # Prone chest-down against 45-deg pad: +45 deg around X tilts +Z (head) toward -Y/+Z parallel to pad,
    # and -Y (chest) into the leather pad!
    arm.rotation_euler = Euler((math.radians(45.0), 0.0, 0.0), "XYZ")
    # Position shoulders cleanly just over top edge of backrest (~Y=-0.58, Z=1.12) with chest flush on pad
    arm.location = Vector((0.0, 0.455, 0.115))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Neutral spine along pad + slight cervical extension looking forward-down cleanly
    b["set_pose_bone_rot"](arm, "spine_01", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-22, 0, 0))
    bpy.context.view_layer.update()

    # Feet braced solidly on floor behind incline bench (straddling rear frame cleanly)
    ik["IK_Foot_L"].location = Vector((0.26, 0.35, 0.082))
    ik["IK_Foot_R"].location = Vector((-0.26, 0.35, 0.082))
    ik["Pole_Knee_L"].location = Vector((0.32, -0.25, 0.16))
    ik["Pole_Knee_R"].location = Vector((-0.32, -0.25, 0.16))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (22, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (22, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    sh_l = _bone_world_head(arm, "upperarm_l")
    sh_r = _bone_world_head(arm, "upperarm_r")

    # Upper arms hang STRAIGHT VERTICALLY DOWN ahead of the 45-deg bench!
    ik["Pole_Elbow_L"].location = Vector((sh_l.x + 0.08, sh_l.y + 0.65, sh_l.z - 0.35))
    ik["Pole_Elbow_R"].location = Vector((sh_r.x - 0.08, sh_r.y + 0.65, sh_r.z - 0.35))

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.92)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.92)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, -0.03), rot_deg=(0, 0, 0))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, -0.03), rot_deg=(0, 0, 0))

    # Strict vertical hang (~174 deg) -> intense shortened peak contraction directly in front of shoulders
    for side, sx, sh, db in (("L", 1.0, sh_l, db_l), ("R", -1.0, sh_r, db_r)):
        h = ik[f"IK_Hand_{side}"]
        w_down = (sh.x + sx * 0.03, sh.y - 0.04, sh.z - 0.495)
        w_mid = (sh.x + sx * 0.03, sh.y - 0.26, sh.z - 0.25)
        w_peak = (sh.x + sx * 0.01, sh.y - 0.20, sh.z - 0.05)

        for f, pos, db_off, hand_rot in (
            (1,  w_down, (0.0, -0.015, -0.035), (0, sx * -78, 0)),
            (13, w_mid,  (0.0, -0.032, -0.005), (0, sx * -82, 0)),
            (25, w_peak, (0.0, -0.015, 0.025),  (0, sx * -86, 0)),
            (37, w_mid,  (0.0, -0.032, -0.005), (0, sx * -82, 0)),
            (49, w_down, (0.0, -0.015, -0.035), (0, sx * -78, 0)),
        ):
            b["keyframe_obj_loc"](h, f, pos)
            b["keyframe_obj_loc"](db, f, db_off)
            _keyframe_hand_rot(arm, side.lower(), f, hand_rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-2.18, -1.64, 1.32), (0.0, -0.18, 0.70), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["dumbbell-spider-curl"],
    }


def build_single_arm_dumbbell_preacher_curl(res=640, samples=16, frame_end=48):
    """4. Single-Arm Dumbbell Preacher Curl (working right arm flush on 45-deg pad, free left hand bracing)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    v1.build_preacher_bench(location=(0.0, 0.0, 0.0))
    arm, obj, joints, mat, ik, pivot_world = v1._setup_preacher_seated_mannequin(sec_glow=0.45)

    # Free Left hand (+X) braced comfortably near left edge of preacher pad / left thigh
    ik["IK_Hand_L"].location = Vector((0.25, -0.18, 0.94))
    ik["Pole_Elbow_L"].location = Vector((0.52, 0.10, 0.82))
    b["set_finger_grip"](arm, "l", 0.35)
    _set_hand_twist(arm, "l", 0)

    # Working Right arm (-X) traces pure circular arc around elbow pivot on the 45-deg pad!
    arc_radius = 0.262
    px, py, pz = pivot_world
    arc_pivot = b["create_empty"]("SADB_PreacherPivot", (-0.20, py, pz))
    hand_anchor = b["create_empty"]("SADB_HandAnchor", (0.0, -arc_radius, 0.0), parent=arc_pivot)

    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.95)
    _attach_prop(db_r, hand_anchor, offset=(0.0, -0.015, 0.015), rot_deg=(0, 0, 8))

    ik["IK_Hand_R"].parent = hand_anchor
    ik["IK_Hand_R"].location = Vector((0.0, 0.015, -0.005))

    # Controlled ~165 deg stretch (+34 deg) -> strict ~55 deg peak (-56 deg, continuous tension!)
    for f, ang_x in (
        (1,  34.0),
        (13, -12.0),
        (25, -56.0),
        (37, -12.0),
        (49, 34.0),
    ):
        b["keyframe_obj_rot"](arc_pivot, f, (ang_x, 0.0, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.58, -1.72, 1.38), (-0.04, -0.14, 0.78), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["single-arm-dumbbell-preacher-curl"],
    }


def build_cross_body_dumbbell_hammer_curl(res=640, samples=16, frame_end=48):
    """5. Cross-Body Dumbbell Hammer Curl (alternating diagonal across-chest neutral hammer curl)."""
    b = _init_blender_imports()
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(sec_glow=0.62)

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.95)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.95)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, -0.015, -0.035), rot_deg=(0, -172, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.015, -0.035), rot_deg=(0, -172, 90))

    # Alternating diagonal across-chest reps:
    # Right (-X) curls F1->F13->F25 across lower chest toward left shoulder (+X),
    # Left (+X) curls F25->F37->F49 across lower chest toward right shoulder (-X)!
    r_down = (-0.255, -0.035, 0.915)
    r_mid = (-0.120, -0.255, 1.135)
    r_peak = (0.035, -0.235, 1.315)

    l_down = (0.255, -0.035, 0.915)
    l_mid = (0.120, -0.255, 1.135)
    l_peak = (-0.035, -0.235, 1.315)

    hr = ik["IK_Hand_R"]
    hl = ik["IK_Hand_L"]

    for f, pos, db_rot, db_off in (
        (1,  r_down, (0, -172, 90),  (0.0, -0.015, -0.036)),
        (7,  r_mid,  (0, -105, 60),  (0.015, -0.030, 0.000)),
        (13, r_peak, (0, -58, 38),   (0.025, -0.018, 0.026)),
        (19, r_mid,  (0, -105, 60),  (0.015, -0.030, 0.000)),
        (25, r_down, (0, -172, 90),  (0.0, -0.015, -0.036)),
        (37, r_down, (0, -172, 90),  (0.0, -0.015, -0.036)),
        (49, r_down, (0, -172, 90),  (0.0, -0.015, -0.036)),
    ):
        b["keyframe_obj_loc"](hr, f, pos)
        b["keyframe_obj_rot"](db_r, f, db_rot)
        b["keyframe_obj_loc"](db_r, f, db_off)

    for f, pos, db_rot, db_off in (
        (1,  l_down, (0, -172, 90),   (0.0, -0.015, -0.036)),
        (13, l_down, (0, -172, 90),   (0.0, -0.015, -0.036)),
        (25, l_down, (0, -172, 90),   (0.0, -0.015, -0.036)),
        (31, l_mid,  (0, -105, 120),  (-0.015, -0.030, 0.000)),
        (37, l_peak, (0, -58, 142),   (-0.025, -0.018, 0.026)),
        (43, l_mid,  (0, -105, 120),  (-0.015, -0.030, 0.000)),
        (49, l_down, (0, -172, 90),   (0.0, -0.015, -0.036)),
    ):
        b["keyframe_obj_loc"](hl, f, pos)
        b["keyframe_obj_rot"](db_l, f, db_rot)
        b["keyframe_obj_loc"](db_l, f, db_off)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 2.25), (25, 1.15), (37, 2.25), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.28, -2.30, 1.34), (0.0, -0.04, 0.95), lens=48.0)
    return scene, {
        "hero_frame": 13,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["cross-body-dumbbell-hammer-curl"],
    }


def build_ez_bar_reverse_curl(res=640, samples=16, frame_end=48):
    """6. Standing EZ-Bar Reverse Curl (overhand pronated grip, primary brachioradialis/forearms + biceps)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    # Catalog: primary brachioradialis/brachialis, secondary biceps/forearm_flexors
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(
        primary=("forearms",), secondary=("biceps",), sec_glow=0.88
    )

    bar_ctrl = b["create_empty"]("EZReverseBarCtrl", (0.0, -0.10, 0.91))
    v1.build_ez_curl_bar(bar_ctrl, with_plates=True)

    # Overhand pronated grip on outer angled bends of EZ-bar (knuckles up, palms facing down!)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.235, 0.018, 0.012))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.235, 0.018, 0.012))

    _set_hand_twist(arm, "l", 80)
    _set_hand_twist(arm, "r", -80)

    for f, pos, rot in (
        (1,  (0.0, -0.09, 0.915), (10, 0, 0)),
        (13, (0.0, -0.27, 1.150), (0, 0, 0)),
        (25, (0.0, -0.23, 1.330), (-12, 0, 0)),
        (37, (0.0, -0.27, 1.150), (0, 0, 0)),
        (49, (0.0, -0.09, 0.915), (10, 0, 0)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)
        b["keyframe_obj_rot"](bar_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.70, -2.16, 1.36), (0.0, -0.05, 0.95), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["ez-bar-reverse-curl"],
    }


def build_dumbbell_zottman_curl(res=640, samples=16, frame_end=48):
    """7. Dumbbell Zottman Curl (supinated curl up -> crisp top pronation flip -> slow overhand eccentric)."""
    b = _init_blender_imports()
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    # Catalog: primary biceps_brachii + brachioradialis (two-in-one!)
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(
        primary=("biceps", "forearms"), secondary=(), sec_glow=0.0
    )

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.95)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.95)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, -0.015, -0.035), rot_deg=(0, 0, 0))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.015, -0.035), rot_deg=(0, 0, 0))

    # Asymmetric authentic Zottman tempo across 48 frames:
    # F1: Bottom supinated start -> F11: Mid supinated curl -> F20: Peak supinated squeeze
    # F28: Top pronation flip (palms down!) -> F38: Slow overhand eccentric -> F45: Bottom overhand -> F49: Reset supinated
    for side, sx, db in (("L", 1.0, db_l), ("R", -1.0, db_r)):
        h = ik[f"IK_Hand_{side}"]
        s_side = side.lower()
        sup_twist = -82.0 * sx   # palms UP/forward
        pro_twist = 82.0 * sx    # palms DOWN/away

        for f, pos, db_rot, db_off, hand_twist in (
            (1,  (sx * 0.250, -0.055, 0.915), (0, 0, 0),   (0.0, -0.018, -0.032), sup_twist),
            (11, (sx * 0.235, -0.270, 1.155), (0, 0, 0),   (0.0, -0.030, -0.005), sup_twist),
            (20, (sx * 0.220, -0.225, 1.345), (0, 0, 0),   (0.0, -0.016, 0.025),  sup_twist),
            (28, (sx * 0.225, -0.235, 1.335), (0, 0, 0),   (0.0, -0.018, -0.024), pro_twist),
            (38, (sx * 0.240, -0.270, 1.145), (0, 0, 0),   (0.0, -0.030, -0.018), pro_twist),
            (45, (sx * 0.250, -0.065, 0.915), (0, 0, 0),   (0.0, -0.022, -0.028), pro_twist),
            (49, (sx * 0.250, -0.055, 0.915), (0, 0, 0),   (0.0, -0.018, -0.032), sup_twist),
        ):
            b["keyframe_obj_loc"](h, f, pos)
            b["keyframe_obj_rot"](db, f, db_rot)
            b["keyframe_obj_loc"](db, f, db_off)
            _keyframe_hand_rot(arm, s_side, f, (0.0, hand_twist, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (11, 1.65), (20, 2.25), (28, 2.15), (38, 1.80), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.58, -2.22, 1.36), (0.0, -0.04, 0.95), lens=48.0)
    return scene, {
        "hero_frame": 20,
        "contact_frames": [1, 20, 28, 38],
        "label": EXERCISE_LABELS["dumbbell-zottman-curl"],
    }


def build_cable_ez_bar_bicep_curl(res=640, samples=16, frame_end=48):
    """8. Cable EZ-Bar Bicep Curl (low cable tower + revolving cambered EZ-curl cable attachment)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    _, pulley_anchor = v1.build_low_cable_tower(location=(0.0, -0.94, 0.0), rot_z=0.0)
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(sec_glow=0.45, loc=(0.0, 0.14, -0.025))

    bar_ctrl = b["create_empty"]("CableEZBarCtrl", (0.0, -0.02, 0.915))
    build_cable_ez_bar(bar_ctrl, pulley_anchor)

    # Lock both hands snugly onto angled rubber grips of cambered cable EZ-bar
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.185, 0.015, -0.012))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.185, 0.015, -0.012))

    _set_hand_twist(arm, "l", -74)
    _set_hand_twist(arm, "r", 74)

    for f, pos, rot in (
        (1,  (0.0, -0.02, 0.915), (12, 0, 0)),
        (13, (0.0, -0.15, 1.155), (0, 0, 0)),
        (25, (0.0, -0.09, 1.345), (-14, 0, 0)),
        (37, (0.0, -0.15, 1.155), (0, 0, 0)),
        (49, (0.0, -0.02, 0.915), (12, 0, 0)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)
        b["keyframe_obj_rot"](bar_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.86, -2.04, 1.34), (0.0, -0.26, 0.94), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["cable-ez-bar-bicep-curl"],
    }


def build_high_cable_bicep_curl(res=640, samples=16, frame_end=48):
    """9. High-Cable Double Bicep Curl (dual high cable crossover station, Hercules double-biceps pose)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    anchor_l, anchor_r = build_dual_high_cable_station(half_span=1.34, pulley_z=1.56)
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(
        sec_glow=0.45, loc=(0.0, 0.0, -0.025), staggered=True
    )

    # CRITICAL for elevated T-pose / double-biceps curl:
    # Point Pole_Elbow STRAIGHT DOWN (-Z) so elbows stay elevated at shoulder height and forearms curl UP toward ears!
    ik["Pole_Elbow_L"].location = Vector((0.56, 0.10, 0.55))
    ik["Pole_Elbow_R"].location = Vector((-0.56, 0.10, 0.55))

    # Twin D-handles oriented along local Y (vertical/sagittal grip) with eyelets pointing outward toward towers!
    ctrl_l = b["create_empty"]("HighDH_L", (0.71, -0.03, 1.44))
    ctrl_r = b["create_empty"]("HighDH_R", (-0.71, -0.03, 1.44))
    build_named_d_handle("HCL", ctrl_l, anchor_l, eye_local=(0.095, 0.0, 0.015), grip_axis="Y")
    build_named_d_handle("HCR", ctrl_r, anchor_r, eye_local=(-0.095, 0.0, 0.015), grip_axis="Y")

    ik["IK_Hand_L"].parent = ctrl_l
    ik["IK_Hand_L"].location = Vector((-0.02, 0.0, -0.01))
    ik["IK_Hand_R"].parent = ctrl_r
    ik["IK_Hand_R"].location = Vector((0.02, 0.0, -0.01))

    _set_hand_twist(arm, "l", -78)
    _set_hand_twist(arm, "r", 78)

    # Wide T-pose stretch (F1) -> mid curl (F13) -> classic Hercules double-biceps peak near ears (F25)!
    for side_ctrl, sx in ((ctrl_l, 1.0), (ctrl_r, -1.0)):
        for f, pos, rot in (
            (1,  (sx * 0.71, -0.03, 1.44), (0, sx * -8, 0)),
            (13, (sx * 0.49, -0.06, 1.66), (0, sx * 12, 0)),
            (25, (sx * 0.30, -0.08, 1.61), (0, sx * 24, 0)),
            (37, (sx * 0.49, -0.06, 1.66), (0, sx * 12, 0)),
            (49, (sx * 0.71, -0.03, 1.44), (0, sx * -8, 0)),
        ):
            b["keyframe_obj_loc"](side_ctrl, f, pos)
            b["keyframe_obj_rot"](side_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.58, -3.18, 1.48), (0.0, 0.0, 1.08), lens=40.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["high-cable-bicep-curl"],
    }


def build_cable_preacher_curl(res=640, samples=16, frame_end=48):
    """10. Seated Cable Preacher Curl (preacher bench aligned facing low cable pulley + EZ-bar attachment)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    v1.build_preacher_bench(location=(0.0, 0.0, 0.0))
    _, pulley_anchor = v1.build_low_cable_tower(location=(0.0, -1.38, 0.0), rot_z=0.0)
    arm, obj, joints, mat, ik, pivot_world = v1._setup_preacher_seated_mannequin(sec_glow=0.45)

    arc_radius = 0.262
    arc_pivot = b["create_empty"]("CablePreacherArcPivot", pivot_world)
    bar_ctrl = b["create_empty"]("CablePreacherEZCtrl", (0.0, -arc_radius, 0.0), parent=arc_pivot)
    build_cable_ez_bar(bar_ctrl, pulley_anchor)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.175, 0.015, -0.008))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.175, 0.015, -0.008))

    # Full continuous cable-tension preacher arc (~165 deg stretch to ~45 deg top squeeze!)
    for f, ang_x in (
        (1,  34.0),
        (13, -13.0),
        (25, -58.0),
        (37, -13.0),
        (49, 34.0),
    ):
        b["keyframe_obj_rot"](arc_pivot, f, (ang_x, 0.0, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-2.08, -2.04, 1.44), (0.0, -0.40, 0.80), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["cable-preacher-curl"],
    }


def build_incline_dumbbell_hammer_curl(res=640, samples=16, frame_end=48):
    """11. Incline Dumbbell Hammer Curl (reclined on 50-deg incline bench, neutral thumbs-up grip)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    Euler = b["Euler"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("biceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.60)

    v1.build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=50.0)

    # Reclined ~37 deg from vertical (53 deg from horizontal, flush against 50-deg backrest!)
    recline_rad = -math.radians(37.0)
    arm.rotation_euler = Euler((recline_rad, 0.0, 0.0), "XYZ")
    # Local pelvis (0, -0.01, 0.983) rotated by -37 deg -> (0, +0.584, +0.791)
    arm.location = Vector((0.0, -0.15 - 0.584, 0.505 - 0.791))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (12, 0, 0))
    bpy.context.view_layer.update()

    # Feet planted flat on floor under bent knees
    ik["IK_Foot_L"].location = Vector((0.20, -0.58, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.58, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.23, -0.88, 0.74))
    ik["Pole_Knee_R"].location = Vector((-0.23, -0.88, 0.74))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (20, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (20, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    sh_l = _bone_world_head(arm, "upperarm_l")
    sh_r = _bone_world_head(arm, "upperarm_r")

    ik["Pole_Elbow_L"].location = Vector((sh_l.x + 0.14, sh_l.y + 0.55, sh_l.z - 0.55))
    ik["Pole_Elbow_R"].location = Vector((sh_r.x - 0.14, sh_r.y + 0.55, sh_r.z - 0.55))

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.94)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.94)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, -0.015, -0.036), rot_deg=(0, -172, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.015, -0.036), rot_deg=(0, -172, 90))

    # Strict neutral thumbs-up hammer curl hanging straight down behind reclined torso!
    for side, sx, sh, db in (("L", 1.0, sh_l, db_l), ("R", -1.0, sh_r, db_r)):
        h = ik[f"IK_Hand_{side}"]
        w_down = (sh.x + sx * 0.08, sh.y + 0.03, sh.z - 0.470)
        w_mid = (sh.x + sx * 0.07, sh.y - 0.21, sh.z - 0.225)
        w_peak = (sh.x + sx * 0.04, sh.y - 0.19, sh.z - 0.035)

        for f, pos, db_rot, db_off in (
            (1,  w_down, (0, -172, 90), (0.0, -0.015, -0.036)),
            (13, w_mid,  (0, -90, 90),  (0.0, -0.034, 0.000)),
            (25, w_peak, (0, -48, 90),  (0.0, -0.016, 0.030)),
            (37, w_mid,  (0, -90, 90),  (0.0, -0.034, 0.000)),
            (49, w_down, (0, -172, 90), (0.0, -0.015, -0.036)),
        ):
            b["keyframe_obj_loc"](h, f, pos)
            b["keyframe_obj_rot"](db, f, db_rot)
            b["keyframe_obj_loc"](db, f, db_off)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-2.02, -1.56, 1.32), (0.0, 0.00, 0.74), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["incline-dumbbell-hammer-curl"],
    }


def build_barbell_drag_curl(res=640, samples=16, frame_end=48):
    """12. Barbell Drag Curl (straight vertical torso-skimming path + backward elbow draw)."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    v1 = b["v1"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    # Catalog: primary biceps_brachii, secondary brachialis + forearm_flexors + posterior_deltoid
    arm, obj, joints, mat, ik = v1._setup_standing_mannequin(
        primary=("biceps",), secondary=("forearms", "rear_delt"), sec_glow=0.55
    )

    bar_ctrl = b["create_empty"]("DragBB_Ctrl", (0.0, -0.145, 0.91))
    build_straight_barbell(bar_ctrl, with_plates=True, plate_scale=0.84)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.23, 0.015, -0.014))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.23, 0.015, -0.014))

    _set_hand_twist(arm, "l", -82)
    _set_hand_twist(arm, "r", 82)

    # Straight vertical torso-skimming bar path (Y stays cleanly skimming front of thighs/abdomen/lower chest!)
    for f, pos in (
        (1,  (0.0, -0.145, 0.910)),
        (13, (0.0, -0.170, 1.080)),
        (25, (0.0, -0.172, 1.245)),
        (37, (0.0, -0.170, 1.080)),
        (49, (0.0, -0.145, 0.910)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)

    # Elbows glide straight BACKWARD behind the ribs as bar drags vertically up the shirt!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, ppos in (
            (1,  (sx * 0.28, 0.65, 1.02)),
            (13, (sx * 0.27, 0.85, 1.15)),
            (25, (sx * 0.26, 0.95, 1.28)),
            (37, (sx * 0.27, 0.85, 1.15)),
            (49, (sx * 0.28, 0.65, 1.02)),
        ):
            b["keyframe_obj_loc"](p, f, ppos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
    b["smooth_all_actions"]()

    # Side-3/4 right (60 deg azimuth) to clearly showcase vertical torso-skimming bar & backward elbow draw!
    b["setup_camera"]((-2.10, -1.26, 1.34), (0.0, -0.02, 0.96), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["barbell-drag-curl"],
    }


BUILDERS = {
    "bayesian-cable-curl": build_bayesian_cable_curl,
    "standing-barbell-bicep-curl": build_standing_barbell_bicep_curl,
    "dumbbell-spider-curl": build_dumbbell_spider_curl,
    "single-arm-dumbbell-preacher-curl": build_single_arm_dumbbell_preacher_curl,
    "cross-body-dumbbell-hammer-curl": build_cross_body_dumbbell_hammer_curl,
    "ez-bar-reverse-curl": build_ez_bar_reverse_curl,
    "dumbbell-zottman-curl": build_dumbbell_zottman_curl,
    "cable-ez-bar-bicep-curl": build_cable_ez_bar_bicep_curl,
    "high-cable-bicep-curl": build_high_cable_bicep_curl,
    "cable-preacher-curl": build_cable_preacher_curl,
    "incline-dumbbell-hammer-curl": build_incline_dumbbell_hammer_curl,
    "barbell-drag-curl": build_barbell_drag_curl,
}


def _blender_run_one(ex_id, mode, res, samples, frames, work_dir):
    import bpy
    os.makedirs(work_dir, exist_ok=True)
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)

    c_frames = meta["contact_frames"]
    hero_f = meta["hero_frame"]

    # Save frame metadata for sheet builder
    meta_path = os.path.join(work_dir, f"{ex_id}_meta.json")
    with open(meta_path, "w") as mf:
        json.dump({"contact_frames": c_frames, "hero_frame": hero_f, "label": meta["label"]}, mf)

    if mode == "preflight-one":
        for idx, fnum in enumerate(c_frames):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(work_dir, f"{ex_id}_kf{idx}.png")
            bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        print(f"PREFLIGHT_DONE {ex_id}: {dt:.2f}s (frames={c_frames}, hero=F{hero_f})", flush=True)
    elif mode == "render-one":
        seq_dir = os.path.join(work_dir, f"seq_{ex_id}")
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
        mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "24",
                "-i", os.path.join(seq_dir, "frame_%04d.png"),
                "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
                "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                mp4_path,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Save all 4 QA keyframes + hero PNG for WebP & 4-panel QA contact sheet
        for idx, fnum in enumerate(c_frames):
            shutil.copy2(
                os.path.join(seq_dir, f"frame_{fnum:04d}.png"),
                os.path.join(work_dir, f"{ex_id}_kf{idx}.png"),
            )
        shutil.copy2(
            os.path.join(seq_dir, f"frame_{hero_f:04d}.png"),
            os.path.join(work_dir, f"{ex_id}_hero.png"),
        )

        shutil.rmtree(seq_dir, ignore_errors=True)
        print(
            f"FULL_DONE {ex_id}: render={dt_render:.2f}s, mp4={os.path.getsize(mp4_path)} bytes "
            f"(frames={c_frames}, hero=F{hero_f})",
            flush=True,
        )


# ==============================================================================
# HOST PYTHON ORCHESTRATOR (parallel runner + 4-panel-per-exercise QA sheet + manifest)
# ==============================================================================

def _load_font(size, bold=True):
    from PIL import ImageFont
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        if bold
        else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_qa_grid_4panel(ex_ids, img_dir, output_path, title, subtitle, panel_size=220):
    """Build a crisp 2-col x 6-row card grid with 4 keyframes per exercise (48 panels total)."""
    from PIL import Image, ImageDraw

    cols_ex = 2
    rows_ex = math.ceil(len(ex_ids) / cols_ex)
    inner_gap = 5
    card_pad = 10
    card_header = 26
    card_w = panel_size * 4 + inner_gap * 3 + card_pad * 2
    card_h = panel_size + card_header + card_pad * 2

    outer_pad = 18
    header_h = 66
    total_w = outer_pad + cols_ex * (card_w + outer_pad)
    total_h = header_h + rows_ex * (card_h + outer_pad) + outer_pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(13, bold=True)
    f_tag = _load_font(10, bold=True)

    draw.rectangle([outer_pad, 15, outer_pad + 5, 49], fill=(0, 229, 255))
    draw.text((outer_pad + 16, 14), title, fill=(242, 246, 255), font=f_title)
    draw.text((outer_pad + 16, 41), subtitle, fill=(130, 148, 175), font=f_sub)

    for idx, ex_id in enumerate(ex_ids):
        c = idx % cols_ex
        r = idx // cols_ex
        cx = outer_pad + c * (card_w + outer_pad)
        cy = header_h + r * (card_h + outer_pad)

        meta_path = os.path.join(img_dir, f"{ex_id}_meta.json")
        if os.path.exists(meta_path):
            meta = json.load(open(meta_path))
            c_frames = meta["contact_frames"]
            hero_f = meta["hero_frame"]
        else:
            c_frames = [1, 13, 25, 37]
            hero_f = 25

        draw.rounded_rectangle(
            [cx, cy, cx + card_w, cy + card_h],
            radius=9,
            fill=(14, 18, 26),
            outline=(38, 48, 66),
            width=1,
        )
        label = f"{idx + 1:02d}. {EXERCISE_LABELS.get(ex_id, ex_id)}  ({ex_id})"
        draw.text((cx + card_pad, cy + 7), label, fill=(240, 245, 255), font=f_card)

        for j in range(4):
            px = cx + card_pad + j * (panel_size + inner_gap)
            py = cy + card_header + card_pad // 2
            img_path = os.path.join(img_dir, f"{ex_id}_kf{j}.png")
            if os.path.exists(img_path):
                im = Image.open(img_path).convert("RGB").resize(
                    (panel_size, panel_size), Image.Resampling.LANCZOS
                )
                canvas.paste(im, (px, py))
            fnum = c_frames[j]
            is_hero = (fnum == hero_f)
            border_col = (0, 229, 255) if is_hero else (35, 44, 61)
            draw.rectangle([px, py, px + panel_size - 1, py + panel_size - 1], outline=border_col, width=1)
            badge = f"F{fnum:02d} • PEAK" if is_hero else f"F{fnum:02d}"
            badge_w = 78 if is_hero else 34
            badge_col = (0, 229, 255) if is_hero else (170, 186, 210)
            draw.rectangle([px + 4, py + panel_size - 18, px + 4 + badge_w, py + panel_size - 4], fill=(8, 11, 16))
            draw.text((px + 8, py + panel_size - 17), badge, fill=badge_col, font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})", flush=True)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ffprobe_and_decode_check(path):
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name,profile,level,pix_fmt:format=duration",
            "-of", "json", path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_s = float(info["format"]["duration"])
    # Decode integrity test
    dec = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    err_lines = [ln for ln in dec.stderr.splitlines() if "no version information available" not in ln and ln.strip()]
    assert not err_lines, f"ffmpeg decode errors on {path}: {err_lines}"
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "durationMs": int(round(dur_s * 1000)),
        "codec": stream.get("codec_name"),
        "profile": stream.get("profile"),
        "level": int(stream.get("level", 0)),
        "pix_fmt": stream.get("pix_fmt"),
        "nb_frames": int(stream.get("nb_frames", 0)),
    }


def _export_webp_thumbs(ex_ids, img_dir):
    from PIL import Image
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    for ex_id in ex_ids:
        src = os.path.join(img_dir, f"{ex_id}_hero.png")
        dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        im = Image.open(src).convert("RGB")
        if im.size != (640, 640):
            im = im.resize((640, 640), Image.Resampling.LANCZOS)
        im.save(dst, "WEBP", quality=82, method=6)
        print(f"THUMB_SAVED {dst} ({os.path.getsize(dst)} bytes)", flush=True)


def _write_manifest(ex_ids):
    from PIL import Image
    entries = []
    for ex_id in ex_ids:
        mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        probe = _ffprobe_and_decode_check(mp4_path)
        assert probe["width"] == 640 and probe["height"] == 640, f"{ex_id} bad dims: {probe}"
        assert probe["durationMs"] == 2000, f"{ex_id} bad durationMs: {probe}"
        assert probe["pix_fmt"] == "yuv420p" and probe["codec"] == "h264", f"{ex_id} bad codec: {probe}"
        assert probe["nb_frames"] == 48, f"{ex_id} bad nb_frames: {probe}"
        im = Image.open(thumb_path)
        assert im.size == (640, 640) and im.format == "WEBP", f"{ex_id} bad thumb: {im.size} {im.format}"
        entries.append({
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
        })
    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    with open(MANIFEST_PATH, "w") as f:
        json.dump(entries, f, indent=2)
    print(f"MANIFEST_SAVED {MANIFEST_PATH} ({len(entries)} verified exercises)", flush=True)
    return entries


def _spawn_blender(ex_id, mode, res, samples, frames, work_dir, threads):
    script_path = os.path.abspath(__file__)
    cmd = [
        BLENDER_BIN, "-b", "-t", str(threads), "-P", script_path, "--",
        "--mode", mode,
        "--exercise", ex_id,
        "--res", str(res),
        "--samples", str(samples),
        "--frames", str(frames),
        "--work-dir", work_dir,
    ]
    res_proc = subprocess.run(cmd, capture_output=True, text=True)
    if res_proc.returncode != 0:
        raise RuntimeError(f"Blender failed for {ex_id}:\nSTDOUT:\n{res_proc.stdout}\nSTDERR:\n{res_proc.stderr}")
    for line in res_proc.stdout.splitlines():
        if line.startswith(("PREFLIGHT_DONE", "FULL_DONE")):
            return line
    return f"DONE {ex_id}"


def main():
    in_blender = "bpy" in sys.modules
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]

    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True, choices=["preflight", "render", "sheet", "preflight-one", "render-one"])
    p.add_argument("--exercise", default=None)
    p.add_argument("--only", nargs="*", default=None)
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--work-dir", default="/tmp/biceps_v2_work")
    args = p.parse_args(argv)

    if in_blender:
        _blender_run_one(args.exercise, args.mode, args.res, args.samples, args.frames, args.work_dir)
        return

    ex_ids = args.only if args.only else EXERCISE_IDS
    t0 = time.time()

    if args.mode == "preflight":
        work_dir = "/tmp/biceps_v2_preflight"
        os.makedirs(work_dir, exist_ok=True)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(_spawn_blender, ex_id, "preflight-one", 280, 6, 48, work_dir, args.threads): ex_id
                for ex_id in ex_ids
            }
            for fut in as_completed(futs):
                print(fut.result(), flush=True)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS V2 PRE-FLIGHT QA (12 EXERCISES × 4 KEYFRAMES)",
            "280x280 @ 6 samples  |  4 Keyframes per Exercise (Start • Concentric • Peak • Eccentric)",
            panel_size=200,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/biceps_v2_full_qa"
        os.makedirs(work_dir, exist_ok=True)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(_spawn_blender, ex_id, "render-one", args.res, args.samples, args.frames, work_dir, args.threads): ex_id
                for ex_id in ex_ids
            }
            for fut in as_completed(futs):
                print(fut.result(), flush=True)
        _export_webp_thumbs(ex_ids, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS V2 FINAL QA SHEET (12 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=220,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/biceps_v2_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS V2 FINAL QA SHEET (12 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=220,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
