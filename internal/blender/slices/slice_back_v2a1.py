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
MANIFEST_PATH = os.path.join(SLICES_DIR, "back_v2a1_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_back_v2a1.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_back_v2a1.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "underhand-lat-pulldown",
    "single-arm-cable-lat-pulldown",
    "iso-lateral-lat-pulldown-machine",
    "assisted-chin-up-machine",
    "bodyweight-pull-up",
]

EXERCISE_LABELS = {
    "underhand-lat-pulldown": "UNDERHAND LAT PULLDOWN",
    "single-arm-cable-lat-pulldown": "SINGLE-ARM CABLE LAT PULLDOWN",
    "iso-lateral-lat-pulldown-machine": "ISO-LATERAL LAT PULLDOWN MACHINE",
    "assisted-chin-up-machine": "ASSISTED CHIN-UP MACHINE",
    "bodyweight-pull-up": "BODYWEIGHT PULL-UP",
}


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
        create_dynamic_segment,
        build_cable_tower,
        build_lat_pulldown_station,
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
        "create_dynamic_segment": create_dynamic_segment,
        "build_cable_tower": build_cable_tower,
        "build_lat_pulldown_station": build_lat_pulldown_station,
        "create_empty": create_empty,
        "setup_limb_ik": setup_limb_ik,
        "set_pole_angle": set_pole_angle,
        "set_finger_grip": set_finger_grip,
        "set_pose_bone_rot": set_pose_bone_rot,
        "keyframe_pose_bone_rot": keyframe_pose_bone_rot,
        "keyframe_obj_loc": keyframe_obj_loc,
        "keyframe_obj_rot": keyframe_obj_rot,
        "smooth_all_actions": smooth_all_actions,
    }


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


# ==============================================================================
# CUSTOM VERTICAL-PULL EQUIPMENT PROPS
# ==============================================================================

def build_straight_pulldown_bar(bar_ctrl, pulley_anchor, width=0.66):
    """Commercial straight chrome pulldown bar with rubber shoulder-width grip sleeves."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    create_empty = b["create_empty"]

    cyl("ULat_Swivel", (0.0, 0.0, 0.032), 0.015, 0.056, mats["chrome"], verts=20, bevel_width=0.003, parent=bar_ctrl)
    cyl("ULat_Shaft", (0.0, 0.0, 0.0), 0.0145, width, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    for sx in (-1, 1):
        cyl(f"ULat_Grip_{sx}", (sx * 0.20, 0.0, 0.0), 0.0195, 0.17, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=bar_ctrl)
        cyl(f"ULat_EndCap_{sx}", (sx * (width * 0.50), 0.0, 0.0), 0.022, 0.016, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
    cable_pt = create_empty("ULat_CablePt", (0.0, 0.0, 0.054), parent=bar_ctrl)
    b["create_dynamic_segment"]("ULat_CableLine", pulley_anchor, cable_pt, 0.0045, mats["cable"])
    return bar_ctrl


def build_single_d_handle(handle_ctrl, pulley_anchor):
    """Commercial cable single-arm stirrup D-handle oriented neutrally along Y with dynamic steel cable."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    box = b["_add_beveled_box"]
    create_empty = b["create_empty"]

    # Rubber grip cylinder along Y (centered at local origin, wrist attaches at local -Z=-0.055 so palm wraps grip!)
    cyl("DH_Core", (0.0, 0.0, 0.0), 0.013, 0.145, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=handle_ctrl)
    cyl("DH_Grip", (0.0, 0.0, 0.0), 0.0185, 0.125, mats["rubber"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=handle_ctrl)
    # Angled chrome triangle stirrup legs rising toward cable eyelet (+Z)
    for sy in (-1, 1):
        cyl(
            f"DH_Side_{sy}",
            (0.0, sy * 0.040, 0.068),
            0.008,
            0.135,
            mats["chrome"],
            verts=16,
            rot=(sy * math.radians(-26), 0.0, 0.0),
            bevel_width=0.001,
            parent=handle_ctrl,
        )
    box("DH_Apex", (0.0, 0.0, 0.128), (0.024, 0.036, 0.022), mats["chrome"], bevel_width=0.004, parent=handle_ctrl)
    cyl("DH_Swivel", (0.0, 0.0, 0.155), 0.012, 0.042, mats["chrome"], verts=18, bevel_width=0.002, parent=handle_ctrl)

    cable_pt = create_empty("DH_CablePt", (0.0, 0.0, 0.172), parent=handle_ctrl)
    b["create_dynamic_segment"]("SingleArmCableLine", pulley_anchor, cable_pt, 0.0045, mats["cable"])
    return handle_ctrl


def build_kneeling_floor_pad(location=(-0.14, 0.24, 0.0)):
    """Cushioned matte dense-foam kneeling floor pad for half-kneeling cable work."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]

    root = bpy.data.objects.new("KneelingPadRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    box("KneelingPad_Body", (0.0, 0.0, 0.024), (0.34, 0.44, 0.048), mats["leather"], bevel_width=0.014, segments=4, parent=root)
    box("KneelingPad_Trim", (0.0, 0.0, 0.004), (0.355, 0.455, 0.008), mats["rubber"], bevel_width=0.003, parent=root)
    return root


def build_isolateral_lat_machine(location=(0.0, 0.0, 0.0)):
    """Hammer Strength-style plate-loaded iso-lateral front lat pulldown machine with diverging lever arms & plates."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    Euler = b["Euler"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]
    create_empty = b["create_empty"]

    root = bpy.data.objects.new("IsoLatRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial floor base frame
    box("IL_BaseSpine", (0.0, -0.34, 0.034), (0.11, 1.38, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    box("IL_RearFoot", (0.0, 0.30, 0.032), (0.64, 0.085, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    box("IL_FrontFoot", (0.0, -0.96, 0.032), (0.86, 0.090, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        box(f"IL_SideRail_{sx}", (sx * 0.34, -0.68, 0.032), (0.072, 0.64, 0.060), mats["steel"], bevel_width=0.006, parent=root)

    # Seat post + contoured matte leather seat pad (top at Z = 0.48m)
    box("IL_SeatPost", (0.0, 0.04, 0.24), (0.076, 0.076, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    box("IL_SeatPad", (0.0, -0.01, 0.448), (0.34, 0.36, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Adjustable thigh-pad support column & twin cylindrical foam thigh rollers
    box("IL_ThighPost", (0.0, -0.44, 0.34), (0.060, 0.060, 0.60), mats["steel"], bevel_width=0.006, parent=root)
    cyl("IL_ThighChrome", (0.0, -0.34, 0.635), 0.016, 0.56, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    box("IL_ThighBrk", (0.0, -0.39, 0.635), (0.056, 0.14, 0.052), mats["steel"], bevel_width=0.005, parent=root)
    for sx in (-1, 1):
        cyl(f"IL_Roller_{sx}", (sx * 0.165, -0.34, 0.635), 0.052, 0.19, mats["leather"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=root)

    # Main angled A-frame twin front uprights supporting the dual mid-height Hammer Strength pivot hubs (Z = 1.04)
    for sx in (-1, 1):
        box(
            f"IL_UprightF_{sx}",
            (sx * 0.32, -0.78, 0.56),
            (0.080, 0.080, 1.06),
            mats["steel"],
            bevel_width=0.008,
            rot=(math.radians(-14), 0.0, 0.0),
            parent=root,
        )
        box(
            f"IL_UprightB_{sx}",
            (sx * 0.32, -0.52, 0.54),
            (0.072, 0.072, 1.02),
            mats["steel"],
            bevel_width=0.007,
            rot=(math.radians(6), 0.0, 0.0),
            parent=root,
        )
        box(f"IL_TopBracket_{sx}", (sx * 0.32, -0.56, 1.04), (0.088, 0.34, 0.088), mats["steel"], bevel_width=0.007, parent=root)
        # Rear plate storage pegs on outer base
        cyl(
            f"IL_StorageHorn_{sx}",
            (sx * 0.46, -0.92, 0.32),
            0.024,
            0.22,
            mats["chrome"],
            verts=20,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.003,
            parent=root,
        )
    box("IL_CrossHeader", (0.0, -0.62, 1.04), (0.72, 0.085, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    box("IL_LowerCross", (0.0, -0.68, 0.46), (0.70, 0.070, 0.070), mats["steel"], bevel_width=0.007, parent=root)

    # Dual independent diverging plate-loaded lever arms (Hammer Strength mid-height pivot at (±0.28, -0.50, 1.04))
    pivots = {}
    grips = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        housing = create_empty(f"IL_Housing_{side}", (sx * 0.28, -0.50, 1.04), rotation=(0.0, 0.0, sx * math.radians(-6.0)), parent=root)
        piv = create_empty(f"IL_Pivot_{side}", (0.0, 0.0, 0.0), parent=housing)

        # Heavy cylindrical bearing hub
        cyl(f"IL_Hub_{side}", (0.0, 0.0, 0.0), 0.054, 0.11, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=piv)
        cyl(f"IL_HubCap_{side}", (sx * 0.058, 0.0, 0.0), 0.026, 0.010, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=piv)

        # Curved overhead lever arm sweeping from pivot (0,0,0) up & back to handle at (sx * 0.05, +0.24, +0.42)
        box(f"IL_LeverArm1_{side}", (0.0, 0.06, 0.20), (0.054, 0.062, 0.42), mats["steel"], bevel_width=0.007, rot=(math.radians(-16), 0, 0), parent=piv)
        box(f"IL_LeverArm2_{side}", (sx * 0.02, 0.16, 0.40), (0.050, 0.20, 0.054), mats["steel"], bevel_width=0.006, rot=(math.radians(-10), 0, 0), parent=piv)

        # Ergonomic slightly angled horizontal grip handle at local (sx * 0.05, +0.24, +0.42)
        cyl(
            f"IL_HandleShaft_{side}",
            (sx * 0.05, 0.24, 0.42),
            0.0155,
            0.22,
            mats["chrome"],
            verts=24,
            rot=(0.0, math.pi / 2 + sx * math.radians(-12), 0.0),
            bevel_width=0.002,
            parent=piv,
        )
        cyl(
            f"IL_HandleGrip_{side}",
            (sx * 0.05, 0.24, 0.42),
            0.0205,
            0.16,
            mats["rubber"],
            verts=24,
            rot=(0.0, math.pi / 2 + sx * math.radians(-12), 0.0),
            bevel_width=0.004,
            parent=piv,
        )
        cyl(
            f"IL_HandleCap_{side}",
            (sx * 0.155, 0.24, 0.442),
            0.021,
            0.012,
            mats["accent"],
            verts=20,
            rot=(0.0, math.pi / 2 + sx * math.radians(-12), 0.0),
            bevel_width=0.002,
            parent=piv,
        )

        # Forward counterbalance & plate-loading arm extending toward -Y and +Z (rises smoothly as athlete pulls down!)
        box(f"IL_PlateArm_{side}", (0.0, -0.20, 0.10), (0.054, 0.44, 0.060), mats["steel"], bevel_width=0.007, rot=(math.radians(-26), 0, 0), parent=piv)
        horn_y = -0.36
        horn_z = 0.18
        cyl(f"IL_WeightHorn_{side}", (sx * 0.14, horn_y, horn_z), 0.025, 0.30, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv)
        cyl(f"IL_Plate20_{side}", (sx * 0.085, horn_y, horn_z), 0.210, 0.050, mats["rubber"], verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=piv)
        cyl(f"IL_Plate20Hub_{side}", (sx * 0.085, horn_y, horn_z), 0.060, 0.054, mats["steel"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv)
        cyl(f"IL_Plate20Acc_{side}", (sx * 0.112, horn_y, horn_z), 0.135, 0.004, mats["accent"], verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=piv)
        cyl(f"IL_Plate10_{side}", (sx * 0.140, horn_y, horn_z), 0.175, 0.040, mats["rubber"], verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=piv)
        cyl(f"IL_Collar_{side}", (sx * 0.180, horn_y, horn_z), 0.036, 0.030, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv)

        grip_emp = create_empty(f"IL_Grip_{side}", (sx * 0.05, 0.24, 0.42), parent=piv)
        pivots[side] = piv
        grips[side] = grip_emp

    return root, pivots, grips


def build_assisted_chinup_machine(location=(0.0, 0.0, 0.0)):
    """Commercial assisted chin-up/pull-up machine with clear front-right sightline and shoulder-width chin-up grips."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]
    create_empty = b["create_empty"]

    root = bpy.data.objects.new("ACU_Root", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial steel floor base
    box("ACU_BaseL", (0.46, -0.18, 0.035), (0.080, 1.16, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    box("ACU_BaseR", (-0.46, -0.18, 0.035), (0.080, 1.16, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    box("ACU_BaseFront", (0.0, -0.72, 0.035), (1.00, 0.090, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    box("ACU_BaseRear", (0.0, 0.36, 0.035), (1.00, 0.080, 0.070), mats["steel"], bevel_width=0.008, parent=root)

    # Side step-up entry treads
    for sx in (-1, 1):
        box(f"ACU_Step1_{sx}", (sx * 0.46, 0.14, 0.24), (0.14, 0.26, 0.032), mats["rubber"], bevel_width=0.005, parent=root)
        box(f"ACU_Step2_{sx}", (sx * 0.46, -0.06, 0.48), (0.14, 0.26, 0.032), mats["rubber"], bevel_width=0.005, parent=root)
        # Vertical side posts positioned cleanly forward at Y = -0.56 (integrated with weight tower, zero torso occlusion!)
        box(f"ACU_SidePost_{sx}", (sx * 0.46, -0.56, 1.18), (0.076, 0.076, 2.30), mats["steel"], bevel_width=0.008, parent=root)
        # Weight stack tower uprights at Y = -0.72
        box(f"ACU_TowerPost_{sx}", (sx * 0.24, -0.72, 1.15), (0.068, 0.068, 2.24), mats["steel"], bevel_width=0.007, parent=root)
        cyl(f"ACU_WeightRod_{sx}", (sx * 0.11, -0.72, 1.08), 0.011, 2.02, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
        # Vertical chrome carriage slide rails at Y = -0.30
        cyl(f"ACU_SlideRail_{sx}", (sx * 0.20, -0.30, 1.05), 0.016, 1.98, mats["chrome"], verts=20, bevel_width=0.002, parent=root)

    # Weight stack plates + cyan selector pin
    for i in range(12):
        pz = 0.16 + i * 0.056
        box(f"ACU_Plate_{i}", (0.0, -0.72, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    cyl("ACU_Pin", (0.0, -0.655, 0.16 + 5 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Top header & cantilevered overhead chin-up bar assembly
    box("ACU_TopHeader", (0.0, -0.72, 2.26), (0.62, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    box("ACU_TopCross", (0.0, -0.56, 2.30), (1.00, 0.085, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        box(f"ACU_TopTie_{sx}", (sx * 0.34, -0.64, 2.28), (0.068, 0.24, 0.072), mats["steel"], bevel_width=0.006, parent=root)
        # Forward-cantilevered booms reaching over athlete to Y = -0.06
        box(f"ACU_HandleBoom_{sx}", (sx * 0.46, -0.30, 2.24), (0.060, 0.56, 0.060), mats["steel"], bevel_width=0.006, parent=root)
        cyl(f"ACU_HandleDrop_{sx}", (sx * 0.46, -0.06, 2.15), 0.018, 0.17, mats["chrome"], verts=20, bevel_width=0.003, parent=root)
        # Outer wide pull-up grips
        cyl(f"ACU_OuterGrip_{sx}", (sx * 0.37, -0.06, 2.08), 0.020, 0.14, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    # Continuous straight chrome overhead chin-up crossbar at Y = -0.06, Z = 2.08 with shoulder-width rubber grips (±0.19m)
    cyl("ACU_ChinBar", (0.0, -0.06, 2.08), 0.016, 0.92, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        cyl(f"ACU_ChinGrip_{sx}", (sx * 0.19, -0.06, 2.08), 0.0205, 0.15, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    # Counterweight kneeling carriage + cushioned leather knee pad
    knee_pad_ctrl = create_empty("ACU_KneePadCtrl", (location[0], location[1], location[2] + 0.68))
    box("ACU_Carriage", (0.0, -0.28, -0.055), (0.48, 0.090, 0.075), mats["steel"], bevel_width=0.006, parent=knee_pad_ctrl)
    box("ACU_PadArm", (0.0, -0.08, -0.055), (0.14, 0.42, 0.055), mats["steel"], bevel_width=0.006, parent=knee_pad_ctrl)
    box("ACU_KneePad", (0.0, 0.06, -0.036), (0.46, 0.34, 0.072), mats["leather"], bevel_width=0.018, segments=4, parent=knee_pad_ctrl)

    return root, knee_pad_ctrl


def build_power_rack_pullup_station(location=(0.0, 0.0, 0.0)):
    """Commercial half-rack / power-rack overhead horizontal pull-up station with open rear-3/4 view."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    root = bpy.data.objects.new("PowerRackRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial 3x3 steel base runners & cross-braces
    for sx in (-1, 1):
        box(f"PR_BaseSide_{sx}", (sx * 0.66, -0.18, 0.038), (0.085, 1.32, 0.076), mats["steel"], bevel_width=0.008, parent=root)
        # Main vertical rack uprights positioned cleanly at X = ±0.66, Y = -0.22
        box(f"PR_Upright_{sx}", (sx * 0.66, -0.22, 1.21), (0.082, 0.082, 2.36), mats["steel"], bevel_width=0.008, parent=root)
        # Rear stabilizer uprights (shorter angled brace posts at Y = -0.76 for authentic commercial half-rack silhouette)
        box(f"PR_RearPost_{sx}", (sx * 0.66, -0.76, 1.18), (0.076, 0.076, 2.30), mats["steel"], bevel_width=0.007, parent=root)
        # Upper & lower side tie-beams connecting front/rear uprights
        box(f"PR_TopTie_{sx}", (sx * 0.66, -0.49, 2.30), (0.076, 0.62, 0.076), mats["steel"], bevel_width=0.007, parent=root)
        box(f"PR_MidTie_{sx}", (sx * 0.66, -0.49, 1.05), (0.068, 0.56, 0.068), mats["steel"], bevel_width=0.006, parent=root)
        # Forward cantilever brackets holding the overhead pull-up bar cleanly at Y = 0.0, Z = 2.26
        box(f"PR_BarArm_{sx}", (sx * 0.66, -0.09, 2.26), (0.072, 0.28, 0.072), mats["steel"], bevel_width=0.007, parent=root)
        # Plate storage horns on rear posts with subtle spare bumper plates for commercial gym realism
        cyl(f"PR_Horn_{sx}", (sx * 0.78, -0.76, 0.42), 0.024, 0.24, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        cyl(f"PR_SparePlate_{sx}", (sx * 0.75, -0.76, 0.42), 0.20, 0.048, mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=root)
        # Subtle cyan bolt accent caps on uprights
        cyl(f"PR_AccentCap_{sx}", (sx * 0.66, 0.055, 2.26), 0.022, 0.012, mats["accent"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Rear bottom & top crossbars tying the rack together (behind athlete's front at Y = -0.76)
    box("PR_BackBaseCross", (0.0, -0.76, 0.042), (1.38, 0.080, 0.078), mats["steel"], bevel_width=0.008, parent=root)
    box("PR_BackTopCross", (0.0, -0.76, 2.28), (1.38, 0.082, 0.082), mats["steel"], bevel_width=0.008, parent=root)
    box("PR_FrontTopCross", (0.0, -0.22, 2.34), (1.38, 0.076, 0.068), mats["steel"], bevel_width=0.007, parent=root)

    # Straight knurled horizontal pull-up bar spanning X = -0.66 .. +0.66 at Y = 0.0, Z = 2.26
    cyl("PR_PullupBar", (0.0, 0.0, 2.26), 0.0165, 1.32, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        cyl(f"PR_BarGrip_{sx}", (sx * 0.34, 0.0, 2.26), 0.0205, 0.22, mats["rubber"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    return root


# ==============================================================================
# 5 VERTICAL-PULL EXERCISE BUILDERS
# ==============================================================================

def build_underhand_lat_pulldown(res=640, samples=16, frame_end=48):
    """Underhand (Reverse-Grip) Lat Pulldown: primary lats, secondary biceps + rhomboids + forearms."""
    b = _init_blender_imports()
    bpy, Vector = b["bpy"], b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("biceps", "mid_back_rhomboids", "forearms"),
    )
    _set_secondary_glow(mat, 0.62)

    _, pulley_anchor = b["build_lat_pulldown_station"](seat_loc=(0.0, 0.0, 0.0))

    arm.location = Vector((0.0, 0.02, -0.40))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Thighs locked snugly under foam rollers, feet flat on floor
    ik["IK_Foot_L"].location = Vector((0.17, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.95, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Tall proud chest with clean ~10-degree athletic lean-back
    for bname, deg_top, deg_bot in (
        ("spine_01", -2.5, -5.0),
        ("spine_02", -2.5, -5.5),
        ("spine_03", -1.5, -4.0),
        ("neck_01",   4.0,  9.5),
    ):
        b["keyframe_pose_bone_rot"](arm, bname, 1,  (deg_top, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 13, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 25, (deg_bot, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 37, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 49, (deg_top, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 13, (0, 0, sx * 1.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 25, (0, 0, sx * -5.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 37, (0, 0, sx * 1.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 49, (0, 0, sx * 7.5))

    bar_ctrl = b["create_empty"]("UnderhandBarCtrl", (0.0, -0.24, 1.52))
    build_straight_pulldown_bar(bar_ctrl, pulley_anchor, width=0.66)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Supinated (palms facing torso) natural wrist alignment
    b["set_pose_bone_rot"](arm, "hand_l", (10.0, -25.0, 0.0))
    b["set_pose_bone_rot"](arm, "hand_r", (10.0,  25.0, 0.0))

    # Shoulder-width underhand grip locked onto rubber sleeves (±0.20m, wrist slightly below bar so curled fingers wrap bar cleanly)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.20, 0.0, -0.045))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.20, 0.0, -0.045))

    # Smooth vertical pull from full overhead stretch (F1) down to upper sternum (F25)
    b["keyframe_obj_loc"](bar_ctrl, 1,  (0.0, -0.24, 1.56))
    b["keyframe_obj_loc"](bar_ctrl, 13, (0.0, -0.22, 1.29))
    b["keyframe_obj_loc"](bar_ctrl, 25, (0.0, -0.20, 1.00))
    b["keyframe_obj_loc"](bar_ctrl, 37, (0.0, -0.22, 1.29))
    b["keyframe_obj_loc"](bar_ctrl, 49, (0.0, -0.24, 1.56))

    # Elbows stay tucked forward & drive straight down tightly against ribs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.28, -0.58, 1.18))
        b["keyframe_obj_loc"](p, 13, (sx * 0.27, -0.46, 0.86))
        b["keyframe_obj_loc"](p, 25, (sx * 0.26, -0.28, 0.54))
        b["keyframe_obj_loc"](p, 37, (sx * 0.27, -0.46, 0.86))
        b["keyframe_obj_loc"](p, 49, (sx * 0.28, -0.58, 1.18))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.52), (49, 1.15)])
    b["smooth_all_actions"]()

    # 3/4 front-right view cleanly framing entire lat pulldown tower, underhand grip, thigh lock & glowing lats/biceps
    b["setup_camera"]((-2.35, -1.52, 1.62), (0.0, -0.34, 1.04), lens=42.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["underhand-lat-pulldown"],
    }


def build_single_arm_cable_lat_pulldown(res=640, samples=16, frame_end=48):
    """Single-Arm Cable Lat Pulldown: half-kneeling, primary lats, secondary biceps + obliques + forearms."""
    b = _init_blender_imports()
    bpy, Vector = b["bpy"], b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("biceps", "obliques", "forearms"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pulley_anchor = b["build_cable_tower"](location=(0.0, -0.88, 0.0))
    build_kneeling_floor_pad(location=(-0.14, 0.16, 0.0))

    # Half-kneeling upright facing high pulley (-Y): right knee centered on floor pad, left foot planted forward
    arm.location = Vector((0.0, 0.14, -0.42))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Left leg planted forward at 90°, right knee resting cleanly ON TOP of cushioned pad with shin trailing back
    ik["IK_Foot_L"].location = Vector((0.18, -0.26, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.82, 0.52))
    ik["IK_Foot_R"].location = Vector((-0.14, 0.60, 0.095))
    ik["Pole_Knee_R"].location = Vector((-0.14, -0.05, 0.09))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_r", (52, 0, 0))

    # Tall braced upright torso (zero side-bending!), subtle chest lift at peak contraction
    b["set_pose_bone_rot"](arm, "pelvis", (2, 0, 0))
    for bname, deg_top, deg_bot in (
        ("spine_01",  0.0, -1.5),
        ("spine_02",  0.0, -2.5),
        ("spine_03",  0.0, -2.0),
        ("neck_01",   2.0,  5.0),
    ):
        b["keyframe_pose_bone_rot"](arm, bname, 1,  (deg_top, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 13, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 25, (deg_bot, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 37, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 49, (deg_top, 0, 0))

    # Right working clavicle depresses crisply from stretch -> squeeze
    b["keyframe_pose_bone_rot"](arm, "clavicle_r", 1,  (0, 0, -8.0))
    b["keyframe_pose_bone_rot"](arm, "clavicle_r", 13, (0, 0, -1.0))
    b["keyframe_pose_bone_rot"](arm, "clavicle_r", 25, (0, 0,  6.0))
    b["keyframe_pose_bone_rot"](arm, "clavicle_r", 37, (0, 0, -1.0))
    b["keyframe_pose_bone_rot"](arm, "clavicle_r", 49, (0, 0, -8.0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)

    # Non-working left hand resting steadily on forward left thigh (zero IK error)
    ik["IK_Hand_L"].location = Vector((0.19, -0.09, 0.56))
    ik["Pole_Elbow_L"].location = Vector((0.44, 0.12, 0.70))
    b["set_finger_grip"](arm, "l", 0.25)

    # Single D-handle dynamically linked to high cable pulley, held solidly inside right working palm
    handle_ctrl = b["create_empty"]("SingleArmHandleCtrl", (-0.15, -0.22, 1.44))
    build_single_d_handle(handle_ctrl, pulley_anchor)

    b["set_finger_grip"](arm, "r", 0.92)
    b["set_pose_bone_rot"](arm, "hand_r", (8.0, 20.0, 0.0))
    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, -0.055))

    # Smooth downward arc along natural line of lat fibers: extended up-forward -> elbow driven straight down beside ribs
    b["keyframe_obj_loc"](handle_ctrl, 1,  (-0.15, -0.22, 1.44))
    b["keyframe_obj_loc"](handle_ctrl, 13, (-0.21, -0.14, 1.18))
    b["keyframe_obj_loc"](handle_ctrl, 25, (-0.26, -0.05, 0.91))
    b["keyframe_obj_loc"](handle_ctrl, 37, (-0.21, -0.14, 1.18))
    b["keyframe_obj_loc"](handle_ctrl, 49, (-0.15, -0.22, 1.44))

    # Tilt D-handle naturally along cable line as it descends
    b["keyframe_obj_rot"](handle_ctrl, 1,  ( 24.0, 0.0, 0.0))
    b["keyframe_obj_rot"](handle_ctrl, 13, ( 28.0, 0.0, 0.0))
    b["keyframe_obj_rot"](handle_ctrl, 25, ( 32.0, 0.0, 0.0))
    b["keyframe_obj_rot"](handle_ctrl, 37, ( 28.0, 0.0, 0.0))
    b["keyframe_obj_rot"](handle_ctrl, 49, ( 24.0, 0.0, 0.0))

    # Right elbow drives straight down beside ribcage toward hip pocket (forearm clean & vertical outside chest)
    p_r = ik["Pole_Elbow_R"]
    b["keyframe_obj_loc"](p_r, 1,  (-0.46, -0.26, 0.98))
    b["keyframe_obj_loc"](p_r, 13, (-0.44,  0.00, 0.76))
    b["keyframe_obj_loc"](p_r, 25, (-0.40,  0.28, 0.56))
    b["keyframe_obj_loc"](p_r, 37, (-0.44,  0.00, 0.76))
    b["keyframe_obj_loc"](p_r, 49, (-0.46, -0.26, 0.98))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.52), (49, 1.15)])
    b["smooth_all_actions"]()

    # 3/4 front-right elevated view framing ENTIRE cable tower + high pulley boom + diagonal cable + half-kneeling athlete & floor pad
    b["setup_camera"]((-2.72, -0.88, 1.54), (0.0, -0.34, 1.06), lens=38.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["single-arm-cable-lat-pulldown"],
    }


def build_iso_lateral_lat_pulldown_machine(res=640, samples=16, frame_end=48):
    """Plate-Loaded Iso-Lateral Lat Pulldown Machine: primary lats, secondary rhomboids + biceps + rear_delt."""
    b = _init_blender_imports()
    bpy, Vector = b["bpy"], b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("mid_back_rhomboids", "biceps", "rear_delt"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pivots, grips = build_isolateral_lat_machine(location=(0.0, 0.0, 0.0))

    arm.location = Vector((0.0, 0.02, -0.40))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Thighs locked snugly under foam rollers, feet planted flat on floor
    ik["IK_Foot_L"].location = Vector((0.17, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.95, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Upright proud chest seated on iso-lateral station
    for bname, deg_top, deg_bot in (
        ("spine_01", -2.0, -5.0),
        ("spine_02", -2.0, -5.5),
        ("spine_03", -1.5, -4.0),
        ("neck_01",   3.0,  8.5),
    ):
        b["keyframe_pose_bone_rot"](arm, bname, 1,  (deg_top, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 13, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 25, (deg_bot, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 37, ((deg_top + deg_bot) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 49, (deg_top, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 13, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 25, (0, 0, sx * -5.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 37, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 49, (0, 0, sx * 7.5))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Lock hands directly onto the pivoting independent lever arm handles!
    # Hammer Strength sweep: +4 deg = full overhead stretch (Z≈1.48, Y≈-0.29), -50 deg = deep downward & back squeeze beside ribs (Z≈1.10, Y≈-0.04)!
    for side in ("L", "R"):
        ik[f"IK_Hand_{side}"].parent = grips[side]
        ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, -0.035))
        b["keyframe_obj_rot"](pivots[side], 1,  (  4.0, 0.0, 0.0))
        b["keyframe_obj_rot"](pivots[side], 13, (-23.0, 0.0, 0.0))
        b["keyframe_obj_rot"](pivots[side], 25, (-50.0, 0.0, 0.0))
        b["keyframe_obj_rot"](pivots[side], 37, (-23.0, 0.0, 0.0))
        b["keyframe_obj_rot"](pivots[side], 49, (  4.0, 0.0, 0.0))

    # Elbows sweep smoothly down and sharply back alongside ribcage (~95° flexion at peak!)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.62, -0.18, 1.18))
        b["keyframe_obj_loc"](p, 13, (sx * 0.56,  0.08, 0.88))
        b["keyframe_obj_loc"](p, 25, (sx * 0.44,  0.42, 0.62))
        b["keyframe_obj_loc"](p, 37, (sx * 0.56,  0.08, 0.88))
        b["keyframe_obj_loc"](p, 49, (sx * 0.62, -0.18, 1.18))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    # Rear-3/4 right elevated view showcasing glowing V-taper lats, independent plate-loaded lever arms & diverging downward arc
    b["setup_camera"]((-1.98, 1.75, 1.68), (0.0, -0.28, 1.04), lens=43.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["iso-lateral-lat-pulldown-machine"],
    }


def build_assisted_chin_up_machine(res=640, samples=16, frame_end=48):
    """Assisted Chin-Up Machine: kneeling on counterweight pad, underhand shoulder-width grip, primary lats."""
    b = _init_blender_imports()
    bpy, Vector = b["bpy"], b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("biceps", "mid_back_rhomboids", "forearms"),
    )
    _set_secondary_glow(mat, 0.62)

    _, knee_pad_ctrl = build_assisted_chinup_machine(location=(0.0, 0.0, 0.0))

    # Vertical travel on counterweight kneeling pad (bar at Z = 2.08m)
    z_bot = 0.15   # Full controlled dead-hang stretch (~170° arm extension)
    z_mid = 0.34
    z_top = 0.51   # Peak chin-up: chin cleanly clears 2.08m bar!

    arm.location = Vector((0.0, 0.04, z_bot))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Proud chest & depressed scapulae at peak chin-up
    for bname, deg_bot, deg_top in (
        ("spine_01",  0.0, -3.0),
        ("spine_02",  0.0, -4.0),
        ("spine_03",  0.0, -3.0),
        ("neck_01",   0.0,  5.0),
    ):
        b["keyframe_pose_bone_rot"](arm, bname, 1,  (deg_bot, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 13, ((deg_bot + deg_top) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 25, (deg_top, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 37, ((deg_bot + deg_top) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 49, (deg_bot, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 13, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 25, (0, 0, sx * -5.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 37, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 49, (0, 0, sx * 7.0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Natural supinated underhand wrist orientation (palms facing torso)
    b["set_pose_bone_rot"](arm, "hand_l", (10.0, -25.0, 0.0))
    b["set_pose_bone_rot"](arm, "hand_r", (10.0,  25.0, 0.0))

    # Hands locked solidly onto shoulder-width chin-up grips (±0.19, -0.06, 2.08; wrist slightly below bar)
    ik["IK_Hand_L"].location = Vector((0.19, -0.06, 2.04))
    ik["IK_Hand_R"].location = Vector((-0.19, -0.06, 2.04))

    # Synchronous vertical travel of athlete + counterweight kneeling pad + tucked calves
    for frame, dz in ((1, z_bot), (13, z_mid), (25, z_top), (37, z_mid), (49, z_bot)):
        b["keyframe_obj_loc"](arm, frame, (0.0, 0.04, dz))
        b["keyframe_obj_loc"](knee_pad_ctrl, frame, (0.0, 0.0, 0.530 + dz))
        b["keyframe_obj_loc"](ik["IK_Foot_L"], frame, (0.08, 0.46, 0.58 + dz))
        b["keyframe_obj_loc"](ik["IK_Foot_R"], frame, (-0.08, 0.46, 0.58 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_L"], frame, (0.15, -0.52, 0.52 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_R"], frame, (-0.15, -0.52, 0.52 + dz))

    # Elbows point forward & drive straight down close to ribs (classic supinated chin-up path)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.28, -0.46, 1.56))
        b["keyframe_obj_loc"](p, 13, (sx * 0.28, -0.44, 1.48))
        b["keyframe_obj_loc"](p, 25, (sx * 0.27, -0.38, 1.40))
        b["keyframe_obj_loc"](p, 37, (sx * 0.28, -0.44, 1.48))
        b["keyframe_obj_loc"](p, 49, (sx * 0.28, -0.46, 1.56))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.52), (49, 1.15)])
    b["smooth_all_actions"]()

    # 3/4 front-right elevated view framing full assisted chin-up tower, kneeling pad, underhand grip & head clearance at peak
    b["setup_camera"]((-2.55, -1.42, 1.72), (0.0, -0.18, 1.30), lens=40.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["assisted-chin-up-machine"],
    }


def build_bodyweight_pull_up(res=640, samples=16, frame_end=48):
    """Bodyweight Pull-Up: power-rack bar, pronated ~1.3x shoulder grip, hollow-body crossed ankles, primary lats."""
    b = _init_blender_imports()
    bpy, Vector = b["bpy"], b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("mid_back_rhomboids", "biceps", "forearms"),
    )
    _set_secondary_glow(mat, 0.58)

    build_power_rack_pullup_station(location=(0.0, 0.0, 0.0))

    # Overhead pull-up bar at Y = 0.0, Z = 2.26m
    # Dead hang: shoulders at 1.73m (arm.z = +0.29m) -> straight arms (~175°) gripping bar at 2.26m!
    # Peak pull-up: shoulders at 2.13m (arm.z = +0.69m) -> chin at ~2.32m cleanly above 2.26m bar!
    z_bot = 0.29
    z_mid = 0.49
    z_top = 0.69

    arm.location = Vector((0.0, 0.05, z_bot))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Subtle chest-to-bar lift at top with braced hollow-body torso (zero kipping)
    for bname, deg_bot, deg_top in (
        ("spine_01",  1.5, -2.5),
        ("spine_02",  1.0, -4.0),
        ("spine_03",  0.0, -3.5),
        ("neck_01",  -2.0,  5.0),
    ):
        b["keyframe_pose_bone_rot"](arm, bname, 1,  (deg_bot, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 13, ((deg_bot + deg_top) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 25, (deg_top, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 37, ((deg_bot + deg_top) * 0.5, 0, 0))
        b["keyframe_pose_bone_rot"](arm, bname, 49, (deg_bot, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 13, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 25, (0, 0, sx * -5.5))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 37, (0, 0, sx * 1.0))
        b["keyframe_pose_bone_rot"](arm, f"clavicle_{side}", 49, (0, 0, sx * 7.5))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Hands locked solidly onto overhead pull-up bar in overhand pronated grip (~1.3x shoulder width = ±0.34m)
    ik["IK_Hand_L"].location = Vector((0.34, 0.0, 2.23))
    ik["IK_Hand_R"].location = Vector((-0.34, 0.0, 2.23))

    # Strict vertical travel with hollow-body legs extended slightly forward & neatly crossed ankles well clear of floor
    for frame, dz in ((1, z_bot), (13, z_mid), (25, z_top), (37, z_mid), (49, z_bot)):
        b["keyframe_obj_loc"](arm, frame, (0.0, 0.05, dz))
        b["keyframe_obj_loc"](ik["IK_Foot_L"], frame, (-0.04, -0.06, 0.09 + dz))
        b["keyframe_obj_loc"](ik["IK_Foot_R"], frame, ( 0.04,  0.00, 0.08 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_L"], frame, ( 0.14, -0.64, 0.50 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_R"], frame, (-0.14, -0.64, 0.50 + dz))

    # Elbows stay in scapular plane and drive cleanly downward toward ribs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.72, 0.08, 1.72))
        b["keyframe_obj_loc"](p, 13, (sx * 0.74, 0.14, 1.66))
        b["keyframe_obj_loc"](p, 25, (sx * 0.60, 0.22, 1.56))
        b["keyframe_obj_loc"](p, 37, (sx * 0.74, 0.14, 1.66))
        b["keyframe_obj_loc"](p, 49, (sx * 0.72, 0.08, 1.72))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    # Rear-3/4 right view framing full power-rack pull-up bar, glowing wide lats, scapular depression & head clearance at peak
    b["setup_camera"]((-2.12, 2.52, 1.82), (0.0, -0.10, 1.40), lens=40.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["bodyweight-pull-up"],
    }


BUILDERS = {
    "underhand-lat-pulldown": build_underhand_lat_pulldown,
    "single-arm-cable-lat-pulldown": build_single_arm_cable_lat_pulldown,
    "iso-lateral-lat-pulldown-machine": build_iso_lateral_lat_pulldown_machine,
    "assisted-chin-up-machine": build_assisted_chin_up_machine,
    "bodyweight-pull-up": build_bodyweight_pull_up,
}


# ==============================================================================
# BLENDER WORKER ENTRYPOINT
# ==============================================================================

def _log_ik_diagnostics(ex_id, scene, frames):
    import bpy
    arm = bpy.data.objects.get("MannequinArmature")
    if not arm:
        return
    for fnum in frames:
        scene.frame_set(fnum)
        bpy.context.view_layer.update()
        parts = []
        for side in ("l", "r"):
            sh = arm.matrix_world @ arm.pose.bones[f"upperarm_{side}"].head
            ha = arm.matrix_world @ arm.pose.bones[f"lowerarm_{side}"].tail
            tgt = bpy.data.objects.get(f"IK_Hand_{side.upper()}")
            if tgt:
                tpos = tgt.matrix_world.translation
                err = (ha - tpos).length
                parts.append(f"hand_{side}:err={err:.3f}m(sh_z={sh.z:.2f},ha_z={ha.z:.2f})")
        print(f"  [DIAG {ex_id} F{fnum:02d}] " + " | ".join(parts), flush=True)


def _blender_run_one(ex_id, mode, res, samples, frames, work_dir):
    import bpy
    os.makedirs(work_dir, exist_ok=True)
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)
    c_frames = meta["contact_frames"]
    hero_f = meta["hero_frame"]

    with open(os.path.join(work_dir, f"{ex_id}_meta.json"), "w") as f:
        json.dump(meta, f)

    if mode == "preflight-one":
        _log_ik_diagnostics(ex_id, scene, c_frames)
        for idx, fnum in enumerate(c_frames):
            scene.frame_set(fnum)
            fpath = os.path.join(work_dir, f"{ex_id}_kf{idx}.png")
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s (frames={c_frames})", flush=True)
    elif mode == "render-one":
        seq_dir = f"/tmp/render_seq_{ex_id}"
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
# HOST PYTHON ORCHESTRATOR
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


def build_qa_grid_4panel(ex_ids, img_dir, output_path, title, subtitle, panel_size=260):
    """Build a crisp 1-col x 5-row card grid with 4 keyframes per exercise (20 panels total)."""
    from PIL import Image, ImageDraw

    cols_ex = 1
    rows_ex = len(ex_ids)
    inner_gap = 6
    card_pad = 12
    card_header = 28
    card_w = panel_size * 4 + inner_gap * 3 + card_pad * 2
    card_h = panel_size + card_header + card_pad * 2

    outer_pad = 18
    header_h = 68
    total_w = outer_pad + cols_ex * (card_w + outer_pad)
    total_h = header_h + rows_ex * (card_h + outer_pad) + outer_pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(21, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(14, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([outer_pad, 15, outer_pad + 5, 51], fill=(0, 229, 255))
    draw.text((outer_pad + 16, 14), title, fill=(242, 246, 255), font=f_title)
    draw.text((outer_pad + 16, 42), subtitle, fill=(130, 148, 175), font=f_sub)

    for idx, ex_id in enumerate(ex_ids):
        cx = outer_pad
        cy = header_h + idx * (card_h + outer_pad)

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
            badge_w = 84 if is_hero else 36
            badge_col = (0, 229, 255) if is_hero else (170, 186, 210)
            draw.rectangle([px + 5, py + panel_size - 20, px + 5 + badge_w, py + panel_size - 5], fill=(8, 11, 16))
            draw.text((px + 9, py + panel_size - 19), badge, fill=badge_col, font=f_tag)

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
    lines = [ln for ln in res_proc.stdout.splitlines() if ln.strip().startswith(("[DIAG", "PREFLIGHT_DONE", "FULL_DONE"))]
    return "\n".join(lines) if lines else f"DONE {ex_id}"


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
    p.add_argument("--work-dir", default="/tmp/back_v2a1_work")
    args = p.parse_args(argv)

    if in_blender:
        _blender_run_one(args.exercise, args.mode, args.res, args.samples, args.frames, args.work_dir)
        return

    ex_ids = args.only if args.only else EXERCISE_IDS
    t0 = time.time()

    if args.mode == "preflight":
        work_dir = "/tmp/back_v2a1_preflight"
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
            "OBSIDIAN FIT  •  BACK V2A1 PRE-FLIGHT QA (5 VERTICAL-PULL EXERCISES × 4 KEYFRAMES)",
            "280x280 @ 6 samples  |  4 Keyframes per Exercise (F01 Start • F13 Concentric • F25 Peak • F37 Eccentric)",
            panel_size=260,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/back_v2a1_full_qa"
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
            "OBSIDIAN FIT  •  BACK V2A1 FINAL QA SHEET (5 VERTICAL-PULL EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=260,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/back_v2a1_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BACK V2A1 FINAL QA SHEET (5 VERTICAL-PULL EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=260,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
