import os
import sys
import json
import math
import time
import shutil
import hashlib
import argparse
import subprocess

BLENDER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

STORE_ROOT = "/cursor/stores/bc-0ca243f5-6832-4372-945d-8bcd23218786"
MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
PROTOTYPES_DIR = os.path.join(STORE_ROOT, "media", "prototypes")
MANIFEST_PATH = os.path.join(STORE_ROOT, "internal", "blender", "slices", "back_manifest.json")

import bpy
from mathutils import Vector, Euler

from studio_setup import setup_obsidian_studio, setup_camera
from mannequin_builder import build_mannequin, keyframe_muscle_pulse
from equipment_props import (
    get_gym_materials,
    _add_beveled_box,
    _add_cyl,
    build_flat_bench,
    build_hex_dumbbell,
    create_dynamic_segment,
    build_cable_tower,
    build_tricep_rope_rig,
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


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


def _attach_prop(prop, parent_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    prop.parent = parent_obj
    prop.location = Vector(local_offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")


# ============================================================================
# CUSTOM BACK EQUIPMENT PROPS
# ============================================================================

def build_vbar_attachment(bar_ctrl, pulley_anchor, horizontal=False):
    """Commercial chrome close-grip neutral V-bar / double-D handle with dynamic cable."""
    mats = get_gym_materials()

    if not horizontal:
        # Overhead orientation: swivel at top (+Z), angled V arms descending to two parallel neutral handles along Y
        _add_cyl("VBar_Swivel", (0.0, 0.0, 0.085), 0.015, 0.055, mats["chrome"], verts=20, bevel_width=0.003, parent=bar_ctrl)
        _add_beveled_box("VBar_Bridge", (0.0, 0.0, 0.058), (0.055, 0.030, 0.022), mats["chrome"], bevel_width=0.004, parent=bar_ctrl)
        for sx in (-1, 1):
            # Angled strut from top bridge to outer grip end
            _add_cyl(
                f"VBar_Strut_{sx}",
                (sx * 0.055, 0.0, 0.028),
                0.011,
                0.095,
                mats["chrome"],
                verts=20,
                rot=(0.0, sx * math.radians(52), 0.0),
                bevel_width=0.002,
                parent=bar_ctrl,
            )
            # Neutral parallel handle aligned along Y axis
            _add_cyl(
                f"VBar_Handle_{sx}",
                (sx * 0.088, 0.0, -0.005),
                0.0145,
                0.155,
                mats["chrome"],
                verts=24,
                rot=(math.pi / 2, 0.0, 0.0),
                bevel_width=0.002,
                parent=bar_ctrl,
            )
            _add_cyl(
                f"VBar_Grip_{sx}",
                (sx * 0.088, 0.0, -0.005),
                0.0185,
                0.115,
                mats["rubber"],
                verts=24,
                rot=(math.pi / 2, 0.0, 0.0),
                bevel_width=0.004,
                parent=bar_ctrl,
            )
        cable_target = create_empty("VBar_CablePt", (0.0, 0.0, 0.105), parent=bar_ctrl)
    else:
        # Horizontal orientation for seated cable row: swivel facing -Y, vertical neutral handles at ±X
        _add_cyl("VRow_Swivel", (0.0, -0.10, 0.0), 0.015, 0.055, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=bar_ctrl)
        for sx in (-1, 1):
            for sz in (-1, 1):
                _add_cyl(
                    f"VRow_Arm_{sx}_{sz}",
                    (sx * 0.045, -0.048, sz * 0.068),
                    0.010,
                    0.12,
                    mats["chrome"],
                    verts=16,
                    rot=(0.0, math.pi / 2, -sx * math.radians(40)),
                    bevel_width=0.002,
                    parent=bar_ctrl,
                )
            _add_cyl(
                f"VRow_Handle_{sx}",
                (sx * 0.085, 0.0, 0.0),
                0.0145,
                0.155,
                mats["chrome"],
                verts=24,
                bevel_width=0.002,
                parent=bar_ctrl,
            )
            _add_cyl(
                f"VRow_Grip_{sx}",
                (sx * 0.085, 0.0, 0.0),
                0.0185,
                0.120,
                mats["rubber"],
                verts=24,
                bevel_width=0.004,
                parent=bar_ctrl,
            )
        cable_target = create_empty("VRow_CablePt", (0.0, -0.115, 0.0), parent=bar_ctrl)

    create_dynamic_segment("VBarCableLine", pulley_anchor, cable_target, 0.0045, mats["cable"])
    return bar_ctrl


def build_straight_cable_bar(bar_ctrl, pulley_anchor, width=0.58):
    """Commercial straight chrome cable bar with center swivel and rubber grips."""
    mats = get_gym_materials()
    _add_cyl("SBar_Swivel", (0.0, 0.0, 0.032), 0.014, 0.052, mats["chrome"], verts=20, bevel_width=0.003, parent=bar_ctrl)
    _add_cyl("SBar_Shaft", (0.0, 0.0, 0.0), 0.0145, width, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    for sx in (-1, 1):
        _add_cyl(f"SBar_Grip_{sx}", (sx * (width * 0.34), 0.0, 0.0), 0.019, 0.15, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=bar_ctrl)
        _add_cyl(f"SBar_End_{sx}", (sx * (width * 0.50), 0.0, 0.0), 0.022, 0.014, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
    cable_target = create_empty("SBar_CablePt", (0.0, 0.0, 0.050), parent=bar_ctrl)
    create_dynamic_segment("StraightBarCableLine", pulley_anchor, cable_target, 0.0045, mats["cable"])
    return bar_ctrl


def build_seated_row_station(location=(0.0, 0.0, 0.0)):
    """Commercial seated low-row cable station with long bench, angled dual footplates, low pulley & weight stack."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SeatedRowStationRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Long floor spine & stabilizer feet
    _add_beveled_box("SR_Spine", (0.0, -0.35, 0.032), (0.10, 1.85, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("SR_RearFoot", (0.0, 0.52, 0.030), (0.58, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("SR_FrontFoot", (0.0, -1.20, 0.030), (0.70, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Long cushioned leather bench (pad top at Z = 0.48m, spans Y = -0.32..+0.54)
    _add_beveled_box("SR_BenchPostF", (0.0, -0.22, 0.24), (0.072, 0.072, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SR_BenchPostR", (0.0, 0.44, 0.24), (0.072, 0.072, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SR_BenchPad", (0.0, 0.11, 0.448), (0.34, 0.86, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Angled dual steel footplates (Y ≈ -0.66, Z ≈ 0.30, tilted back to brace athlete's sneakers)
    _add_beveled_box("SR_FootSupport", (0.0, -0.72, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SR_FootCross", (0.0, -0.70, 0.31), (0.48, 0.060, 0.060), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(
            f"SR_FootPlate_{sx}",
            (sx * 0.18, -0.66, 0.32),
            (0.16, 0.024, 0.30),
            mats["steel"],
            bevel_width=0.005,
            rot=(math.radians(-26), 0.0, 0.0),
            parent=root,
        )
        _add_beveled_box(
            f"SR_FootGrip_{sx}",
            (sx * 0.18, -0.645, 0.32),
            (0.13, 0.008, 0.26),
            mats["rubber"],
            bevel_width=0.003,
            rot=(math.radians(-26), 0.0, 0.0),
            parent=root,
        )

    # Front weight stack tower (at Y = -1.16)
    for sx in (-1, 1):
        _add_beveled_box(f"SR_Post_{sx}", (sx * 0.24, -1.16, 1.05), (0.072, 0.072, 2.04), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"SR_Rod_{sx}", (sx * 0.11, -1.16, 0.98), 0.011, 1.84, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("SR_TopBar", (0.0, -1.16, 2.06), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.056
        _add_beveled_box(f"SR_Plate_{i}", (0.0, -1.16, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("SR_Pin", (0.0, -1.095, 0.16 + 6 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Low-row pulley housing at waist/navel height (Y = -0.94, Z = 0.80)
    _add_beveled_box("SR_PulleyCol", (0.0, -0.96, 0.44), (0.072, 0.072, 0.80), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SR_PulleyHousing", (0.0, -0.90, 0.80), (0.068, 0.14, 0.095), mats["steel"], bevel_width=0.006, parent=root)
    _add_cyl("SR_PulleyWheel", (0.0, -0.88, 0.80), 0.055, 0.022, mats["chrome"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    pulley_anchor = create_empty("SR_PulleyAnchor", (location[0], location[1] - 0.84, location[2] + 0.80))
    return root, pulley_anchor


def build_csr_machine_prop(location=(0.0, 0.0, 0.0)):
    """Commercial selectorized chest-supported seated row machine with dual pivoting lever arms."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("CSR_Root", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    _add_beveled_box("CSR_Spine", (0.0, -0.45, 0.032), (0.10, 1.48, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("CSR_RearFoot", (0.0, 0.25, 0.030), (0.58, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("CSR_FrontFoot", (0.0, -1.10, 0.030), (0.70, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat post + matte leather seat pad (top Z = 0.48m)
    _add_beveled_box("CSR_SeatPost", (0.0, 0.04, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("CSR_SeatPad", (0.0, 0.02, 0.448), (0.34, 0.36, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Footrest crossbar & rubber pegs
    _add_beveled_box("CSR_FootBar", (0.0, -0.44, 0.14), (0.56, 0.055, 0.055), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        _add_cyl(f"CSR_FootPeg_{sx}", (sx * 0.22, -0.44, 0.14), 0.028, 0.15, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)

    # Vertical chest pad support column & cushioned sternum pad (back face at Y = -0.17, Z = 0.78..1.14)
    _add_beveled_box("CSR_PadPost", (0.0, -0.40, 0.50), (0.068, 0.068, 0.92), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("CSR_PadArm", (0.0, -0.31, 0.94), (0.055, 0.22, 0.055), mats["steel"], bevel_width=0.005, parent=root)
    _add_beveled_box(
        "CSR_ChestPad",
        (0.0, -0.22, 0.94),
        (0.24, 0.072, 0.34),
        mats["leather"],
        bevel_width=0.018,
        segments=4,
        rot=(math.radians(-6), 0.0, 0.0),
        parent=root,
    )

    # Front weight stack tower (at Y = -1.04)
    for sx in (-1, 1):
        _add_beveled_box(f"CSR_Post_{sx}", (sx * 0.24, -1.04, 0.92), (0.072, 0.072, 1.78), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"CSR_Rod_{sx}", (sx * 0.11, -1.04, 0.86), 0.011, 1.60, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("CSR_TopBar", (0.0, -1.04, 1.80), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(11):
        pz = 0.16 + i * 0.056
        _add_beveled_box(f"CSR_Plate_{i}", (0.0, -1.04, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("CSR_Pin", (0.0, -0.975, 0.16 + 5 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Overhead boom supporting twin lever-arm pivot axle at Y = -0.62, Z = 1.62
    _add_beveled_box("CSR_Boom", (0.0, -0.82, 1.68), (0.10, 0.56, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    _add_cyl("CSR_PivotAxle", (0.0, -0.62, 1.62), 0.028, 0.72, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    # Dual independent pivoting lever arms (pivot around X axis at (±0.32, -0.62, 1.62))
    pivots = {}
    grips = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        piv = create_empty(f"CSR_Pivot_{side}", (location[0] + sx * 0.32, location[1] - 0.62, location[2] + 1.62))
        piv.parent = root
        piv.location = Vector((sx * 0.32, -0.62, 1.62))

        # Pivot collar hub
        _add_cyl(f"CSR_Hub_{side}", (0.0, 0.0, 0.0), 0.042, 0.065, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=piv)
        # Main descending steel lever arm (down to Z_local = -0.72)
        _add_beveled_box(f"CSR_ArmVert_{side}", (0.0, 0.0, -0.36), (0.048, 0.058, 0.72), mats["steel"], bevel_width=0.006, parent=piv)
        # Rearward extension bar toward athlete's hands (Y_local = +0.16)
        _add_beveled_box(f"CSR_ArmHoriz_{side}", (0.0, 0.14, -0.70), (0.044, 0.30, 0.048), mats["steel"], bevel_width=0.005, parent=piv)
        # Inward chrome handle bracket + vertical neutral rubber grip
        _add_beveled_box(f"CSR_HandleBrk_{side}", (-sx * 0.04, 0.28, -0.70), (0.09, 0.036, 0.036), mats["chrome"], bevel_width=0.004, parent=piv)
        _add_cyl(f"CSR_Handle_{side}", (-sx * 0.075, 0.28, -0.70), 0.017, 0.18, mats["rubber"], verts=24, bevel_width=0.004, parent=piv)
        # Subtle cyan accent cap at handle top
        _add_cyl(f"CSR_Cap_{side}", (-sx * 0.075, 0.28, -0.605), 0.018, 0.012, mats["accent"], verts=20, bevel_width=0.002, parent=piv)

        grip_emp = create_empty(f"CSR_Grip_{side}", (-sx * 0.075, 0.28, -0.70), parent=piv)
        pivots[side] = piv
        grips[side] = grip_emp

    return root, pivots, grips


def build_assisted_pullup_machine(location=(0.0, 0.0, 0.0)):
    """Commercial assisted pull-up machine with overhead multi-grip handles, counterweight kneeling pad & guide rails."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("APU_Root", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    _add_beveled_box("APU_BaseL", (0.44, -0.15, 0.035), (0.08, 1.15, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("APU_BaseR", (-0.44, -0.15, 0.035), (0.08, 1.15, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("APU_BaseFront", (0.0, -0.68, 0.035), (0.96, 0.09, 0.070), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("APU_BaseRear", (0.0, 0.38, 0.035), (0.96, 0.08, 0.070), mats["steel"], bevel_width=0.008, parent=root)

    # Step-up entry treads on left/right sides
    for sx in (-1, 1):
        _add_beveled_box(f"APU_Step1_{sx}", (sx * 0.44, 0.14, 0.24), (0.14, 0.26, 0.032), mats["rubber"], bevel_width=0.005, parent=root)
        _add_beveled_box(f"APU_Step2_{sx}", (sx * 0.44, -0.04, 0.48), (0.14, 0.26, 0.032), mats["rubber"], bevel_width=0.005, parent=root)

    # Main tall side uprights (supporting overhead pull-up frame)
    for sx in (-1, 1):
        _add_beveled_box(f"APU_SidePost_{sx}", (sx * 0.44, -0.34, 1.18), (0.076, 0.076, 2.30), mats["steel"], bevel_width=0.008, parent=root)
        # Weight stack tower uprights at Y = -0.68
        _add_beveled_box(f"APU_TowerPost_{sx}", (sx * 0.26, -0.68, 1.15), (0.068, 0.068, 2.24), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"APU_WeightRod_{sx}", (sx * 0.12, -0.68, 1.08), 0.011, 2.02, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
        # Vertical chrome guide rails for kneeling counterweight carriage (at Y = -0.28)
        _add_cyl(f"APU_SlideRail_{sx}", (sx * 0.20, -0.28, 1.05), 0.016, 1.98, mats["chrome"], verts=20, bevel_width=0.002, parent=root)

    # Weight stack plates
    for i in range(12):
        pz = 0.16 + i * 0.056
        _add_beveled_box(f"APU_Plate_{i}", (0.0, -0.68, pz), (0.36, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("APU_Pin", (0.0, -0.615, 0.16 + 5 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Top header & cantilevered overhead pull-up bar assembly (grips at X = ±0.35, Y = -0.08, Z = 2.08)
    _add_beveled_box("APU_TopHeader", (0.0, -0.68, 2.26), (0.62, 0.09, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("APU_TopCross", (0.0, -0.34, 2.30), (0.96, 0.085, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"APU_TopTie_{sx}", (sx * 0.34, -0.51, 2.28), (0.068, 0.36, 0.072), mats["steel"], bevel_width=0.006, parent=root)
        # Forward-swept pull-up handle arms
        _add_beveled_box(f"APU_HandleBoom_{sx}", (sx * 0.44, -0.18, 2.20), (0.060, 0.34, 0.060), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl(
            f"APU_HandleDrop_{sx}",
            (sx * 0.44, -0.06, 2.13),
            0.018,
            0.13,
            mats["chrome"],
            verts=20,
            bevel_width=0.003,
            parent=root,
        )
        # Wide slightly angled pull-up grip bar (from ±0.44 inward to ±0.22 at Z = 2.08)
        _add_cyl(
            f"APU_PullBar_{sx}",
            (sx * 0.33, -0.06, 2.08),
            0.016,
            0.24,
            mats["chrome"],
            verts=24,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.002,
            parent=root,
        )
        _add_cyl(
            f"APU_Grip_{sx}",
            (sx * 0.33, -0.06, 2.08),
            0.0205,
            0.18,
            mats["rubber"],
            verts=24,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.004,
            parent=root,
        )

    # Animated counterweight kneeling carriage + cushioned leather knee pad
    knee_pad_ctrl = create_empty("APU_KneePadCtrl", (location[0], location[1], location[2] + 0.68))
    _add_beveled_box("APU_Carriage", (0.0, -0.26, -0.055), (0.48, 0.09, 0.075), mats["steel"], bevel_width=0.006, parent=knee_pad_ctrl)
    _add_beveled_box("APU_PadArm", (0.0, -0.08, -0.055), (0.14, 0.38, 0.055), mats["steel"], bevel_width=0.006, parent=knee_pad_ctrl)
    # Leather knee pad (top surface right at local Z = 0.0, centered squarely under knees!)
    _add_beveled_box("APU_KneePad", (0.0, 0.06, -0.036), (0.46, 0.34, 0.072), mats["leather"], bevel_width=0.018, segments=4, parent=knee_pad_ctrl)

    return root, knee_pad_ctrl


def build_incline_bench(location=(0.0, 0.0, 0.0), angle_deg=35.0):
    """Commercial adjustable incline weight bench angled toward -Y (backrest rises toward -Y)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("InclineBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    rad = math.radians(angle_deg)
    # Base floor runner & heavy T-feet
    _add_beveled_box("IB_Spine", (0.0, -0.02, 0.032), (0.09, 1.32, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("IB_FrontFoot", (0.0, -0.62, 0.030), (0.56, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("IB_RearFoot", (0.0, 0.56, 0.030), (0.56, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Support hinge post at (0, 0.14, 0.44)
    _add_beveled_box("IB_HingePost", (0.0, 0.14, 0.24), (0.076, 0.076, 0.42), mats["steel"], bevel_width=0.006, parent=root)

    # Lower seat pad extending toward +Y (angled gently at -12° so hips stay locked)
    _add_beveled_box(
        "IB_SeatPad",
        (0.0, 0.34, 0.46),
        (0.28, 0.34, 0.062),
        mats["leather"],
        bevel_width=0.016,
        segments=4,
        rot=(math.radians(-12), 0.0, 0.0),
        parent=root,
    )

    # Inclined backrest pad rising at `angle_deg` toward -Y from hinge (0, 0.12, 0.47)
    # Pad length 0.88m, thickness 0.064m, width 0.28m
    # Center along pad at L=0.44m from hinge:
    # dir along pad = (0, -cos(rad), sin(rad)); normal up-back = (0, sin(rad), cos(rad))
    pad_len = 0.86
    hinge = Vector((0.0, 0.12, 0.46))
    along = Vector((0.0, -math.cos(rad), math.sin(rad)))
    up_n = Vector((0.0, math.sin(rad), math.cos(rad)))
    pad_center = hinge + along * (pad_len * 0.5) - up_n * 0.032

    _add_beveled_box(
        "IB_BackPad",
        tuple(pad_center),
        (0.28, pad_len, 0.064),
        mats["leather"],
        bevel_width=0.018,
        segments=4,
        rot=(-rad, 0.0, 0.0),
        parent=root,
    )
    # Under-pad steel spine & diagonal support strut to front base
    spine_center = hinge + along * (pad_len * 0.48) - up_n * 0.080
    _add_beveled_box(
        "IB_BackSpine",
        tuple(spine_center),
        (0.072, pad_len * 0.90, 0.048),
        mats["steel"],
        bevel_width=0.006,
        rot=(-rad, 0.0, 0.0),
        parent=root,
    )
    strut_top = hinge + along * 0.62 - up_n * 0.09
    strut_bot = Vector((0.0, -0.52, 0.06))
    s_vec = strut_top - strut_bot
    s_mid = (strut_top + strut_bot) * 0.5
    s_ang = math.atan2(s_vec.y, s_vec.z)
    _add_beveled_box(
        "IB_SupportStrut",
        tuple(s_mid),
        (0.056, 0.056, s_vec.length),
        mats["steel"],
        bevel_width=0.006,
        rot=(-s_ang, 0.0, 0.0),
        parent=root,
    )
    # Chrome adjustment ladder rail along base
    _add_cyl("IB_LadderRail", (0.0, -0.25, 0.085), 0.014, 0.62, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    return root, hinge, along, up_n


def build_roman_chair_45(location=(0.0, 0.0, 0.0)):
    """Commercial 45-degree back extension / Roman chair bench with split hip pads, footplate & ankle rollers."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("RomanChairRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy floor base frame
    _add_beveled_box("RC_BaseSpine", (0.0, 0.02, 0.032), (0.095, 1.18, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("RC_FrontFoot", (0.0, -0.52, 0.030), (0.64, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("RC_RearFoot", (0.0, 0.58, 0.030), (0.64, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Diagonal 45-degree main support beam (rising toward -Y from (0, 0.42, 0.14) to (0, -0.18, 0.74))
    _add_beveled_box(
        "RC_DiagTube",
        (0.0, 0.10, 0.45),
        (0.082, 0.94, 0.082),
        mats["steel"],
        bevel_width=0.007,
        rot=(math.radians(-45), 0.0, 0.0),
        parent=root,
    )
    # Front vertical support post under upper frame
    _add_beveled_box("RC_FrontPost", (0.0, -0.26, 0.34), (0.072, 0.072, 0.62), mats["steel"], bevel_width=0.006, parent=root)

    # Angled diamond-plate steel footplate at rear (+Y) perpendicular to 45° legs
    _add_beveled_box(
        "RC_FootPlate",
        (0.0, 0.48, 0.21),
        (0.48, 0.030, 0.30),
        mats["steel"],
        bevel_width=0.005,
        rot=(math.radians(45), 0.0, 0.0),
        parent=root,
    )
    _add_beveled_box(
        "RC_FootGrip",
        (0.0, 0.465, 0.225),
        (0.42, 0.010, 0.24),
        mats["rubber"],
        bevel_width=0.003,
        rot=(math.radians(45), 0.0, 0.0),
        parent=root,
    )

    # Twin cylindrical foam ankle-lock rollers positioned behind lower calves (Y = 0.43, Z = 0.42)
    _add_cyl("RC_AnkleBar", (0.0, 0.43, 0.42), 0.016, 0.52, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        _add_cyl(f"RC_AnkleRoller_{sx}", (sx * 0.155, 0.43, 0.42), 0.048, 0.17, mats["leather"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=root)

    # Split cushioned leather thigh/hip support pads angled at 45° (top surface right under upper thighs/below hip crease)
    # Center around (0, -0.14, 0.72), angled -45° X
    for sx in (-1, 1):
        _add_beveled_box(
            f"RC_HipPad_{sx}",
            (sx * 0.125, -0.10, 0.72),
            (0.19, 0.30, 0.078),
            mats["leather"],
            bevel_width=0.020,
            segments=4,
            rot=(math.radians(-45), 0.0, 0.0),
            parent=root,
        )

    # Side grip/entry handles
    for sx in (-1, 1):
        _add_cyl(f"RC_SideHandle_{sx}", (sx * 0.28, -0.26, 0.62), 0.016, 0.28, mats["rubber"], verts=20, rot=(math.radians(45), 0, 0), bevel_width=0.004, parent=root)
        _add_beveled_box(f"RC_HandleArm_{sx}", (sx * 0.16, -0.26, 0.58), (0.24, 0.036, 0.036), mats["steel"], bevel_width=0.005, parent=root)

    return root


def build_adjustable_cable_column(location=(0.0, -1.02, 0.0), pulley_z=1.46):
    """Commercial adjustable-height cable column with sliding chrome carriage set to pulley_z."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("AdjCableColRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy steel base
    _add_beveled_box("AC_Base", (0.0, -0.06, 0.032), (0.64, 0.52, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    # Rear weight stack uprights
    for sx in (-1, 1):
        _add_beveled_box(f"AC_Post_{sx}", (sx * 0.24, -0.12, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"AC_Rod_{sx}", (sx * 0.11, -0.14, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("AC_TopBar", (0.0, -0.04, 2.20), (0.58, 0.28, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    # Weight stack plates
    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"AC_Plate_{i}", (0.0, -0.14, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("AC_Pin", (0.0, -0.075, 0.16 + 4 * 0.055), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Front chrome vertical perforated height-adjustment rail (at Y_local = +0.14)
    _add_cyl("AC_AdjRail", (0.0, 0.14, 1.12), 0.024, 2.12, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
    # Sliding carriage locked at pulley_z
    _add_beveled_box("AC_Carriage", (0.0, 0.16, pulley_z), (0.092, 0.12, 0.15), mats["steel"], bevel_width=0.007, parent=root)
    _add_cyl("AC_PopPin", (0.06, 0.14, pulley_z), 0.014, 0.045, mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    _add_cyl("AC_PulleyWheel", (0.0, 0.24, pulley_z), 0.052, 0.022, mats["chrome"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    pulley_anchor = create_empty("AC_PulleyAnchor", (location[0], location[1] + 0.27, location[2] + pulley_z))
    return root, pulley_anchor


def build_olympic_barbell(name="OlympicBarbell"):
    """Loaded commercial Olympic barbell with matte rubber bumper plates & chrome collars, centered at (0,0,0) along X."""
    mats = get_gym_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    # Brushed chrome 28mm inner shaft (1.32m)
    _add_cyl(f"{name}_Shaft", (0.0, 0.0, 0.0), 0.0145, 1.32, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
    # Dark knurled grip bands
    for sx in (-1, 1):
        _add_cyl(f"{name}_Knurl_{sx}", (sx * 0.32, 0.0, 0.0), 0.0152, 0.32, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        # Inner sleeve flange
        _add_cyl(f"{name}_Flange_{sx}", (sx * 0.66, 0.0, 0.0), 0.036, 0.024, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        # 50mm loading sleeve
        _add_cyl(f"{name}_Sleeve_{sx}", (sx * 0.84, 0.0, 0.0), 0.025, 0.34, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        # 20kg matte black rubber bumper plate (radius 0.225m, thickness 0.056m)
        _add_cyl(f"{name}_PlateOuter_{sx}", (sx * 0.715, 0.0, 0.0), 0.225, 0.056, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=root)
        # Inner steel hub ring + subtle cyan accent stripe
        _add_cyl(f"{name}_PlateHub_{sx}", (sx * 0.715, 0.0, 0.0), 0.065, 0.060, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        _add_cyl(f"{name}_PlateAccent_{sx}", (sx * 0.744, 0.0, 0.0), 0.145, 0.004, mats["accent"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        # Second 10kg bumper plate
        _add_cyl(f"{name}_Plate2_{sx}", (sx * 0.775, 0.0, 0.0), 0.195, 0.042, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=root)
        # Chrome lock collar
        _add_cyl(f"{name}_Collar_{sx}", (sx * 0.822, 0.0, 0.0), 0.038, 0.036, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    return root


# ============================================================================
# 10 NEW BACK EXERCISE BUILDERS
# ============================================================================

def build_close_grip_lat_pulldown(res=640, samples=16, frame_end=48):
    """Close-Grip V-Bar Lat Pulldown: primary lats, secondary biceps + mid_back_rhomboids + forearms."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats",),
        secondary_muscles=("biceps", "mid_back_rhomboids", "forearms"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pulley_anchor = build_lat_pulldown_station(seat_loc=(0.0, 0.0, 0.0))

    arm.location = Vector((0.0, 0.02, -0.40))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Seated thighs locked under twin thigh rollers, feet flat on floor
    ik["IK_Foot_L"].location = Vector((0.17, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.95, 0.56))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Consistent ~14-degree athletic lean-back with subtle chest lift at peak contraction
    for bname, deg_top, deg_bot in (
        ("spine_01", -3.0, -6.5),
        ("spine_02", -3.0, -7.5),
        ("spine_03", -2.0, -5.0),
        ("neck_01",   5.0, 12.0),
    ):
        keyframe_pose_bone_rot(arm, bname, 1,  (deg_top, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 13, ((deg_top + deg_bot) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 25, (deg_bot, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 37, ((deg_top + deg_bot) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 49, (deg_top, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.5))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0, sx * 1.5))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, 0, sx * -4.5))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0, sx * 1.5))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, 0, sx * 7.5))

    vbar_ctrl = create_empty("VBarCtrl", (0.0, -0.24, 1.50))
    build_vbar_attachment(vbar_ctrl, pulley_anchor, horizontal=False)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Lock hands snugly onto the parallel neutral V-bar grips
    ik["IK_Hand_L"].parent = vbar_ctrl
    ik["IK_Hand_L"].location = Vector((0.092, 0.0, -0.005))
    ik["IK_Hand_R"].parent = vbar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.092, 0.0, -0.005))

    # Seamless 48-frame vertical pull down to upper sternum
    keyframe_obj_loc(vbar_ctrl, 1,  (0.0, -0.24, 1.50))
    keyframe_obj_loc(vbar_ctrl, 13, (0.0, -0.23, 1.28))
    keyframe_obj_loc(vbar_ctrl, 25, (0.0, -0.21, 1.04))
    keyframe_obj_loc(vbar_ctrl, 37, (0.0, -0.23, 1.28))
    keyframe_obj_loc(vbar_ctrl, 49, (0.0, -0.24, 1.50))

    # Tight elbow sweep down past ribs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.42, -0.42, 1.15))
        keyframe_obj_loc(p, 13, (sx * 0.36, -0.26, 0.84))
        keyframe_obj_loc(p, 25, (sx * 0.30, -0.02, 0.54))
        keyframe_obj_loc(p, 37, (sx * 0.36, -0.26, 0.84))
        keyframe_obj_loc(p, 49, (sx * 0.42, -0.42, 1.15))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-right 3/4 elevated view showcasing glowing V-taper lats + tight elbow tuck + neutral V-bar
    setup_camera((1.68, 1.68, 1.58), (0.0, -0.24, 1.06), lens=48.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "CLOSE-GRIP LAT PULLDOWN"}


def build_seated_cable_row(res=640, samples=16, frame_end=48):
    """Seated Cable Row: primary lats + mid_back_rhomboids, secondary rear_delt + biceps + lower_back."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats", "mid_back_rhomboids"),
        secondary_muscles=("rear_delt", "biceps", "lower_back"),
    )
    _set_secondary_glow(mat, 0.55)

    _, pulley_anchor = build_seated_row_station(location=(0.0, 0.0, 0.0))

    # Seated upright on long bench pad (pad top Z = 0.48)
    arm.location = Vector((0.0, 0.16, -0.40))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Feet braced firmly against angled footplates with soft ~150° knee bend
    ik["IK_Foot_L"].location = Vector((0.17, -0.58, 0.31))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.58, 0.31))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.35, 0.96))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.35, 0.96))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (48, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (48, 0, 0))

    # Tall vertical spine with subtle scapular glide (no lower-back slouch!)
    for bname, deg_start, deg_peak in (
        ("spine_01",  2.0, -1.5),
        ("spine_02",  4.0, -3.0),
        ("spine_03",  4.0, -4.0),
        ("neck_01",  -5.0,  4.0),
    ):
        keyframe_pose_bone_rot(arm, bname, 1,  (deg_start, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 13, ((deg_start + deg_peak) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 25, (deg_peak, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 37, ((deg_start + deg_peak) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 49, (deg_start, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, sx * -10.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, sx * 10.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, sx * -10.0, 0))

    vrow_ctrl = create_empty("VRowCtrl", (0.0, -0.34, 0.86))
    build_vbar_attachment(vrow_ctrl, pulley_anchor, horizontal=True)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].parent = vrow_ctrl
    ik["IK_Hand_L"].location = Vector((0.088, 0.0, 0.0))
    ik["IK_Hand_R"].parent = vrow_ctrl
    ik["IK_Hand_R"].location = Vector((-0.088, 0.0, 0.0))

    # Seamless horizontal row from forward stretch (F1) to lower ribs/navel squeeze (F25)
    keyframe_obj_loc(vrow_ctrl, 1,  (0.0, -0.34, 0.86))
    keyframe_obj_loc(vrow_ctrl, 13, (0.0, -0.17, 0.82))
    keyframe_obj_loc(vrow_ctrl, 25, (0.0,  0.02, 0.78))
    keyframe_obj_loc(vrow_ctrl, 37, (0.0, -0.17, 0.82))
    keyframe_obj_loc(vrow_ctrl, 49, (0.0, -0.34, 0.86))

    # Elbows glide tightly past ribs directly backward
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.34, 0.10, 0.76))
        keyframe_obj_loc(p, 13, (sx * 0.32, 0.48, 0.72))
        keyframe_obj_loc(p, 25, (sx * 0.28, 0.88, 0.68))
        keyframe_obj_loc(p, 37, (sx * 0.32, 0.48, 0.72))
        keyframe_obj_loc(p, 49, (sx * 0.34, 0.10, 0.76))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-right 3/4 elevated view showcasing glowing mid-back + lats, horizontal cable, footplates & weight stack
    setup_camera((1.88, 1.55, 1.48), (0.0, -0.28, 0.74), lens=46.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "SEATED CABLE ROW"}


def build_chest_supported_row_machine(res=640, samples=16, frame_end=48):
    """Chest-Supported Seated Row Machine: primary mid_back_rhomboids + lats, secondary rear_delt + biceps."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_back_rhomboids", "lats"),
        secondary_muscles=("rear_delt", "biceps"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pivots, grips = build_csr_machine_prop(location=(0.0, 0.0, 0.0))

    # Seated facing chest pad (-Y), sternum pressed snugly against vertical leather pad
    arm.location = Vector((0.0, 0.03, -0.40))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Feet resting solidly on footrest pegs (Y = -0.44, Z = 0.14)
    ik["IK_Foot_L"].location = Vector((0.20, -0.44, 0.18))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.44, 0.18))
    ik["Pole_Knee_L"].location = Vector((0.24, -0.90, 0.58))
    ik["Pole_Knee_R"].location = Vector((-0.24, -0.90, 0.58))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Slight forward chest lean anchored firmly into pad (constant contact!)
    set_pose_bone_rot(arm, "pelvis", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

    # Scapular protraction -> retraction across mid-back
    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, sx * -10.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, sx * 12.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, sx * -10.0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Lock hands directly to the pivoting machine lever-arm grips!
    # Right-hand rule around +X: -rot_x swings lower arm FORWARD (-Y), +rot_x swings BACKWARD (+Y)!
    # F1 (START): rot_x = -20° -> arms extended forward reaching grips (Y ≈ -0.52)
    # F25 (PEAK): rot_x = +6° -> handles pulled cleanly beside chest (~95° elbow flexion, elbows driven back past ribs!)
    for side in ("L", "R"):
        ik[f"IK_Hand_{side}"].parent = grips[side]
        ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))
        keyframe_obj_rot(pivots[side], 1,  (-20.0, 0.0, 0.0))
        keyframe_obj_rot(pivots[side], 13, ( -7.0, 0.0, 0.0))
        keyframe_obj_rot(pivots[side], 25, (  6.0, 0.0, 0.0))
        keyframe_obj_rot(pivots[side], 37, ( -7.0, 0.0, 0.0))
        keyframe_obj_rot(pivots[side], 49, (-20.0, 0.0, 0.0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.36, -0.05, 0.80))
        keyframe_obj_loc(p, 13, (sx * 0.30,  0.38, 0.76))
        keyframe_obj_loc(p, 25, (sx * 0.26,  0.85, 0.74))
        keyframe_obj_loc(p, 37, (sx * 0.30,  0.38, 0.76))
        keyframe_obj_loc(p, 49, (sx * 0.36, -0.05, 0.80))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-right 3/4 elevated view showcasing glowing rhomboids & lats, chest locked on pad, pivoting lever arms
    setup_camera((1.88, 1.78, 1.66), (0.0, -0.26, 0.90), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "CHEST-SUPPORTED ROW MACHINE"}


def build_straight_arm_cable_pulldown(res=640, samples=16, frame_end=48):
    """Straight-Arm Cable Pulldown: primary lats, secondary triceps + rear_delt + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats",),
        secondary_muscles=("triceps", "rear_delt", "abs"),
    )
    _set_secondary_glow(mat, 0.50)

    _, pulley_anchor = build_cable_tower(location=(0.0, -0.98, 0.0))

    # Standing two paces back facing high cable stack (-Y)
    arm.location = Vector((0.0, 0.34, -0.03))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Shoulder-width athletic stance with soft knees
    ik["IK_Foot_L"].location = Vector((0.18, 0.34, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.34, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.30, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.30, 0.48))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Constant ~25° forward hip hinge with flat braced spine
    set_pose_bone_rot(arm, "pelvis", (18, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (3, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (1, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-16, 0, 0))

    bar_ctrl = create_empty("StraightBarCtrl", (0.0, -0.30, 1.56))
    build_straight_cable_bar(bar_ctrl, pulley_anchor, width=0.58)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.20, 0.0, 0.0))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.20, 0.0, 0.0))

    # Wide semicircular arc with fixed soft ~158° elbow bend (shoulder at Y≈0.14, Z≈1.38; radius≈0.48m):
    # F1: arms raised diagonally toward high pulley; F13: mid-arc forward; F25: bar sweeps down to upper thighs!
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, -0.30, 1.56))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, -0.34, 1.24))
    keyframe_obj_loc(bar_ctrl, 25, (0.0,  0.04, 0.91))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, -0.34, 1.24))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, -0.30, 1.56))

    # Elbow poles stay behind/below arc so slight elbow flexion is completely natural
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.36, 0.00, 1.08))
        keyframe_obj_loc(p, 13, (sx * 0.38, 0.20, 0.98))
        keyframe_obj_loc(p, 25, (sx * 0.36, 0.62, 1.05))
        keyframe_obj_loc(p, 37, (sx * 0.38, 0.20, 0.98))
        keyframe_obj_loc(p, 49, (sx * 0.36, 0.00, 1.08))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Side-rear 3/4 view showcasing full standing body, glowing lats, hinged flat torso, sweeping arc & cable tower
    setup_camera((2.35, 1.25, 1.48), (0.0, -0.22, 0.98), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "STRAIGHT-ARM CABLE PULLDOWN"}


def build_assisted_pull_up_machine(res=640, samples=16, frame_end=48):
    """Assisted Pull-Up Machine: primary lats, secondary mid_back_rhomboids + biceps + forearms."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats",),
        secondary_muscles=("mid_back_rhomboids", "biceps", "forearms"),
    )
    _set_secondary_glow(mat, 0.58)

    _, knee_pad_ctrl = build_assisted_pullup_machine(location=(0.0, 0.0, 0.0))

    # Kneeling upright on counterweight pad, hands fixed on overhead handles (Z = 2.08)
    z_bot = 0.15   # Dead hang: shoulders at 1.59, knees at 0.67
    z_mid = 0.34
    z_top = 0.51   # Peak pull-up: chin at 2.10 cleanly above 2.08 handles!

    arm.location = Vector((0.0, 0.0, z_bot))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Slight proud chest lift at peak top squeeze
    for bname, deg_bot, deg_top in (
        ("spine_01",  0.0, -3.5),
        ("spine_02",  0.0, -4.5),
        ("spine_03",  0.0, -3.5),
        ("neck_01",   0.0,  6.0),
    ):
        keyframe_pose_bone_rot(arm, bname, 1,  (deg_bot, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 13, ((deg_bot + deg_top) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 25, (deg_top, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 37, ((deg_bot + deg_top) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 49, (deg_bot, 0, 0))

    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, 0, sx * 7.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0, sx * 1.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, 0, sx * -5.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0, sx * 1.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, 0, sx * 7.0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Hands remain 100% locked onto the fixed overhead pull-up handles!
    ik["IK_Hand_L"].location = Vector((0.33, -0.06, 2.08))
    ik["IK_Hand_R"].location = Vector((-0.33, -0.06, 2.08))

    # Animate armature + counterweight knee pad + folded calves synchronously along Z
    for frame, dz in ((1, z_bot), (13, z_mid), (25, z_top), (37, z_mid), (49, z_bot)):
        keyframe_obj_loc(arm, frame, (0.0, 0.0, dz))
        # Knee pad top sits snugly right under kneecaps (knee Z ≈ 0.524 + dz, pad top at 0.525 + dz)
        keyframe_obj_loc(knee_pad_ctrl, frame, (0.0, 0.0, 0.530 + dz))
        # Calves bent ~95° behind knees, ankles tucked neatly together
        keyframe_obj_loc(ik["IK_Foot_L"], frame, (0.08, 0.42, 0.58 + dz))
        keyframe_obj_loc(ik["IK_Foot_R"], frame, (-0.08, 0.42, 0.58 + dz))
        keyframe_obj_loc(ik["Pole_Knee_L"], frame, (0.15, -0.55, 0.52 + dz))
        keyframe_obj_loc(ik["Pole_Knee_R"], frame, (-0.15, -0.55, 0.52 + dz))

    # Elbows stay in scapular plane and drive cleanly downward toward ribs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.65, 0.05, 1.55))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.10, 1.48))
        keyframe_obj_loc(p, 25, (sx * 0.56, 0.16, 1.38))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.10, 1.48))
        keyframe_obj_loc(p, 49, (sx * 0.65, 0.05, 1.55))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-right 3/4 view framing full machine, overhead handles, counterweight pad & glowing wide lats
    setup_camera((-1.95, 2.08, 1.72), (0.0, -0.15, 1.32), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "ASSISTED PULL-UP MACHINE"}


def build_single_arm_dumbbell_row(res=640, samples=16, frame_end=48):
    """Single-Arm Dumbbell Row: primary lats + mid_back_rhomboids, secondary rear_delt + biceps."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats", "mid_back_rhomboids"),
        secondary_muscles=("rear_delt", "biceps"),
    )
    _set_secondary_glow(mat, 0.55)

    # Commercial flat bench offset to +X so left knee + left palm brace cleanly on pad top (Z = 0.45m)
    build_flat_bench(location=(0.14, 0.0, 0.0))

    # Horizontal prone-facing-down torso: +82° X maps +Z (head) -> -Y, -Y (chest) -> -Z (down), +Y (back) -> +Z (up)
    arm.rotation_euler = Euler((math.radians(82.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((-0.02, 1.20, 0.77))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Neutral flat spine + head looking slightly forward-down
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-28, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Left knee & shin resting cleanly on bench pad top (Z = 0.45m -> knee joint Z ≈ 0.48, ankle at rear of bench)
    ik["IK_Foot_L"].location = Vector((0.14, 0.60, 0.48))
    ik["Pole_Knee_L"].location = Vector((0.14, 0.22, -0.15))

    # Right foot planted wide & solid on the gym floor outside the bench
    ik["IK_Foot_R"].location = Vector((-0.34, 0.42, 0.074))
    ik["Pole_Knee_R"].location = Vector((-0.34, -0.20, 0.48))
    set_pose_bone_rot(arm, "foot_r", (6, 0, 0))

    # Left brace arm planted firmly straight down onto front of flat bench pad (Z = 0.45)
    ik["IK_Hand_L"].location = Vector((0.14, -0.24, 0.47))
    ik["Pole_Elbow_L"].location = Vector((0.36, -0.05, 0.85))
    set_finger_grip(arm, "l", 0.15)

    # Right working arm holding hex dumbbell (neutral palm-in orientation along Y)
    set_finger_grip(arm, "r", 0.92)
    db_r = build_hex_dumbbell("SingleRowDumbbell", scale=1.08)
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.02), local_rot_deg=(0, 0, 90))

    # Subtle right scapular protraction -> retraction (zero torso twist!)
    keyframe_pose_bone_rot(arm, "clavicle_r", 1,  (0, 6.0, 0))
    keyframe_pose_bone_rot(arm, "clavicle_r", 13, (0, 0.0, 0))
    keyframe_pose_bone_rot(arm, "clavicle_r", 25, (0, -9.0, 0))
    keyframe_pose_bone_rot(arm, "clavicle_r", 37, (0, 0.0, 0))
    keyframe_pose_bone_rot(arm, "clavicle_r", 49, (0, 6.0, 0))

    # Arcing row path from straight vertical hang (F1) back toward right hip/pocket (F25)
    h_r = ik["IK_Hand_R"]
    p_r = ik["Pole_Elbow_R"]
    keyframe_obj_loc(h_r, 1,  (-0.26, -0.26, 0.45))
    keyframe_obj_loc(h_r, 13, (-0.28, -0.10, 0.64))
    keyframe_obj_loc(h_r, 25, (-0.28,  0.06, 0.82))
    keyframe_obj_loc(h_r, 37, (-0.28, -0.10, 0.64))
    keyframe_obj_loc(h_r, 49, (-0.26, -0.26, 0.45))

    keyframe_obj_loc(p_r, 1,  (-0.34, -0.05, 0.82))
    keyframe_obj_loc(p_r, 13, (-0.38,  0.12, 1.12))
    keyframe_obj_loc(p_r, 25, (-0.36,  0.26, 1.40))
    keyframe_obj_loc(p_r, 37, (-0.38,  0.12, 1.12))
    keyframe_obj_loc(p_r, 49, (-0.34, -0.05, 0.82))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Working-side elevated 3/4 view showcasing glowing flat back, hip-directed dumbbell sweep & 3-point bench brace
    setup_camera((-2.08, -0.62, 1.62), (0.02, 0.02, 0.65), lens=45.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "SINGLE-ARM DUMBBELL ROW"}


def build_chest_supported_incline_dumbbell_row(res=640, samples=16, frame_end=48):
    """Chest-Supported Incline Dumbbell Row: primary mid_back_rhomboids + lats, secondary rear_delt + biceps."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_back_rhomboids", "lats"),
        secondary_muscles=("rear_delt", "biceps"),
    )
    _set_secondary_glow(mat, 0.55)

    # Commercial 35° adjustable incline bench
    build_incline_bench(location=(0.0, 0.0, 0.0), angle_deg=35.0)

    # Prone on 35° incline pad: rot_x = +55° pitches spine to exact 35° above horizontal!
    arm.rotation_euler = Euler((math.radians(55.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.90, 0.25))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Neutral spine locked onto pad, chin slightly lifted clearing top of backrest
    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-18, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Feet braced solidly on studio floor behind incline bench
    ik["IK_Foot_L"].location = Vector((0.26, 0.68, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.26, 0.68, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.28, 0.05, 0.22))
    ik["Pole_Knee_R"].location = Vector((-0.28, 0.05, 0.22))
    set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    db_l = build_hex_dumbbell("IncRowDB_L", scale=1.02)
    db_r = build_hex_dumbbell("IncRowDB_R", scale=1.02)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.02), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.02), local_rot_deg=(0, 0, 90))

    # Scapular squeeze at peak contraction
    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, sx * -8.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, sx * 10.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, sx * -8.0, 0))

    # Shoulders at (~±0.21, -0.26, 1.08):
    # F1: vertical arm hang holding dumbbells cleanly outside bench pad; F25: dual elbows pulled up/back past ribs!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.31, -0.30, 0.60))
        keyframe_obj_loc(h, 13, (sx * 0.33, -0.18, 0.77))
        keyframe_obj_loc(h, 25, (sx * 0.34, -0.04, 0.92))
        keyframe_obj_loc(h, 37, (sx * 0.33, -0.18, 0.77))
        keyframe_obj_loc(h, 49, (sx * 0.31, -0.30, 0.60))

        keyframe_obj_loc(p, 1,  (sx * 0.44, 0.05, 0.92))
        keyframe_obj_loc(p, 13, (sx * 0.48, 0.22, 1.18))
        keyframe_obj_loc(p, 25, (sx * 0.48, 0.36, 1.45))
        keyframe_obj_loc(p, 37, (sx * 0.48, 0.22, 1.18))
        keyframe_obj_loc(p, 49, (sx * 0.44, 0.05, 0.92))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-right elevated 3/4 view highlighting glowing mid-back + lats, 35° chest support, dual dumbbells & grounded feet
    setup_camera((-2.08, 1.65, 1.84), (0.0, -0.02, 0.76), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "INCLINE DUMBBELL ROW"}


def build_back_extension(res=640, samples=16, frame_end=48):
    """45-Degree Back Extension: primary lower_back, secondary glutes + hamstrings."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lower_back",),
        secondary_muscles=("glutes", "hamstrings"),
    )
    _set_secondary_glow(mat, 0.72)

    # Commercial 45-degree Roman chair
    build_roman_chair_45(location=(0.0, 0.0, 0.0))

    # Position mannequin face-down along 45° line from footplate (Y≈0.48, Z≈0.20) through hip pads (Y≈-0.14, Z≈0.84)
    arm.rotation_euler = Euler((math.radians(45.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.56, 0.16))
    bpy.context.view_layer.update()

    # Only use LEG IK (feet locked on footplate) so crossed arms move rigidly via FK with the torso!
    ik = {}
    for side, j_ank, j_knee in (("L", "joint-l-ankle", "joint-l-knee"), ("R", "joint-r-ankle", "joint-r-knee")):
        s = side.lower()
        tgt = create_empty(f"IK_Foot_{side}", joints[j_ank])
        pole = create_empty(f"Pole_Knee_{side}", joints[j_knee] + Vector((0, -0.6, 0)))
        pb = arm.pose.bones[f"calf_{s}"]
        c = pb.constraints.new(type="IK")
        c.target = tgt
        c.pole_target = pole
        c.pole_angle = math.radians(-90.0)
        c.chain_count = 2
        c.iterations = 500
        ik[f"IK_Foot_{side}"] = tgt
        ik[f"Pole_Knee_{side}"] = pole

    # Lock feet squarely onto the 45° footplate with calves tucked under ankle rollers
    ik["IK_Foot_L"].location = Vector((0.15, 0.47, 0.25))
    ik["IK_Foot_R"].location = Vector((-0.15, 0.47, 0.25))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.25, 0.15))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.25, 0.15))
    set_pose_bone_rot(arm, "foot_l", (12, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (12, 0, 0))

    # Cross arms neatly over mid-chest via FK (stays 100% locked to sternum across entire 72° hip hinge!)
    set_pose_bone_rot(arm, "upperarm_l", (34, 0, -40))
    set_pose_bone_rot(arm, "lowerarm_l", (84, 15, 18))
    set_pose_bone_rot(arm, "upperarm_r", (32, 0, 40))
    set_pose_bone_rot(arm, "lowerarm_r", (84, -15, -18))
    set_finger_grip(arm, "l", 0.35)
    set_finger_grip(arm, "r", 0.35)

    # Flat neutral spine throughout (zero lumbar rounding, zero top hyperextension!)
    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-6, 0, 0))

    # Pure hip-hinge motion via pelvis X-rotation:
    # F1/F49 = hinged downward ~72° at hips; F25 = crisp straight 45° head-to-heel neutral stop!
    keyframe_pose_bone_rot(arm, "pelvis", 1,  (72.0, 0.0, 0.0))
    keyframe_pose_bone_rot(arm, "pelvis", 13, (36.0, 0.0, 0.0))
    keyframe_pose_bone_rot(arm, "pelvis", 25, (0.0, 0.0, 0.0))
    keyframe_pose_bone_rot(arm, "pelvis", 37, (36.0, 0.0, 0.0))
    keyframe_pose_bone_rot(arm, "pelvis", 49, (72.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.25), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    # Side-rear 3/4 profile showcasing 45° Roman chair, hip hinge below pad, straight top line & glowing lower back/glutes/hamstrings
    setup_camera((-2.22, 0.70, 1.40), (0.0, -0.05, 0.78), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "45-DEG BACK EXTENSION"}


def build_cable_face_pull(res=640, samples=16, frame_end=48):
    """Cable Rope Face Pull: primary mid_back_rhomboids + rear_delt, secondary upper_traps."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_back_rhomboids", "rear_delt"),
        secondary_muscles=("upper_traps",),
    )
    _set_secondary_glow(mat, 0.65)

    # Adjustable cable column locked at face height (Z = 1.48m)
    _, pulley_anchor = build_adjustable_cable_column(location=(0.0, -1.04, 0.0), pulley_z=1.48)

    # Upright staggered athletic stance facing cable column (-Y)
    arm.location = Vector((0.0, 0.24, -0.02))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Tall braced upright torso (zero backward swinging!)
    set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-1, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (-2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (2, 0, 0))

    # Staggered athletic stance
    ik["IK_Foot_L"].location = Vector((0.17, 0.14, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, 0.34, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.19, -0.50, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.19, -0.35, 0.48))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Scapular squeeze at peak contraction
    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, sx * -9.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, sx * 12.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, sx * -9.0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Braided rope rig dynamically connecting face-height pulley -> knot -> hands
    knot_ctrl = create_empty("FacePullKnot", (0.0, -0.44, 1.46))
    grip_l = create_empty("FPRopeGrip_L", (0.0, -0.02, 0.0), parent=ik["IK_Hand_L"])
    grip_r = create_empty("FPRopeGrip_R", (0.0, -0.02, 0.0), parent=ik["IK_Hand_R"])
    build_tricep_rope_rig(pulley_anchor, knot_ctrl, grip_l, grip_r)

    # Seamless 48-frame pull + external rotation into high-elbow double-bicep finish (F25):
    # Shoulders at (±0.21, 0.22, 1.42); nose/face front at (0, 0.09, 1.64) -> keep knot & rope tails cleanly IN FRONT of head!
    keyframe_obj_loc(knot_ctrl, 1,  (0.0, -0.44, 1.46))
    keyframe_obj_loc(knot_ctrl, 13, (0.0, -0.28, 1.49))
    keyframe_obj_loc(knot_ctrl, 25, (0.0, -0.14, 1.53))
    keyframe_obj_loc(knot_ctrl, 37, (0.0, -0.28, 1.49))
    keyframe_obj_loc(knot_ctrl, 49, (0.0, -0.44, 1.46))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.12, -0.25, 1.42))
        keyframe_obj_loc(h, 13, (sx * 0.25, -0.08, 1.48))
        keyframe_obj_loc(h, 25, (sx * 0.34,  0.05, 1.56))
        keyframe_obj_loc(h, 37, (sx * 0.25, -0.08, 1.48))
        keyframe_obj_loc(h, 49, (sx * 0.12, -0.25, 1.42))

        # High flared elbows at shoulder height -> crisp external rotation at F25!
        keyframe_obj_loc(p, 1,  (sx * 0.55, 0.05, 1.25))
        keyframe_obj_loc(p, 13, (sx * 0.78, 0.32, 1.28))
        keyframe_obj_loc(p, 25, (sx * 0.86, 0.58, 1.24))
        keyframe_obj_loc(p, 37, (sx * 0.78, 0.32, 1.28))
        keyframe_obj_loc(p, 49, (sx * 0.55, 0.05, 1.25))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    # Rear-right 3/4 elevated view showcasing full standing stance, glowing rear delts + rhomboids + traps & rope pull
    setup_camera((2.08, 1.82, 1.62), (0.0, -0.20, 1.04), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "CABLE ROPE FACE PULL"}


def build_barbell_bent_over_row(res=640, samples=16, frame_end=48):
    """Barbell Bent-Over Row: primary lats + mid_back_rhomboids, secondary rear_delt + biceps + lower_back + hamstrings."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats", "mid_back_rhomboids"),
        secondary_muscles=("rear_delt", "biceps", "lower_back", "hamstrings"),
    )
    _set_secondary_glow(mat, 0.55)

    # Shift hips back slightly over heels for true athletic hip-hinge balance
    arm.location = Vector((0.0, 0.14, -0.07))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Hip-width athletic stance with unlocked knees (~155°)
    ik["IK_Foot_L"].location = Vector((0.17, -0.02, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.02, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.19, -0.62, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.19, -0.62, 0.48))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Locked 45° hinged flat back throughout the entire rep (zero torso jerking!)
    set_pose_bone_rot(arm, "pelvis", (44, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (-2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-22, 0, 0))

    # Scapular squeeze at peak row
    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, sx * -6.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, sx * 10.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0.0, 0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, sx * -6.0, 0))

    barbell_ctrl = create_empty("BarbellRowCtrl", (0.0, -0.22, 0.72))
    bb = build_olympic_barbell("RowBarbell")
    _attach_prop(bb, barbell_ctrl, local_offset=(0.0, 0.0, 0.0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Overhand grip just outside shoulder-width
    ik["IK_Hand_L"].parent = barbell_ctrl
    ik["IK_Hand_L"].location = Vector((0.28, 0.0, 0.0))
    ik["IK_Hand_R"].parent = barbell_ctrl
    ik["IK_Hand_R"].location = Vector((-0.28, 0.0, 0.0))

    # Seamless 48-frame row from vertical hang below knees (F1) to lower ribs/navel (F25)
    keyframe_obj_loc(barbell_ctrl, 1,  (0.0, -0.22, 0.72))
    keyframe_obj_loc(barbell_ctrl, 13, (0.0, -0.12, 0.86))
    keyframe_obj_loc(barbell_ctrl, 25, (0.0, -0.02, 1.00))
    keyframe_obj_loc(barbell_ctrl, 37, (0.0, -0.12, 0.86))
    keyframe_obj_loc(barbell_ctrl, 49, (0.0, -0.22, 0.72))

    # Elbows drive up & back cleanly past torso
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.42, 0.08, 1.02))
        keyframe_obj_loc(p, 13, (sx * 0.44, 0.34, 1.30))
        keyframe_obj_loc(p, 25, (sx * 0.42, 0.60, 1.58))
        keyframe_obj_loc(p, 37, (sx * 0.44, 0.34, 1.30))
        keyframe_obj_loc(p, 49, (sx * 0.42, 0.08, 1.02))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Side-rear elevated 3/4 view showcasing 45° hinged flat back, glowing lats/rhomboids & full loaded Olympic barbell
    setup_camera((-2.28, 1.38, 1.62), (0.0, -0.06, 0.84), lens=44.0)
    return scene, {"hero_frame": 25, "preflight_frames": [1, 25], "label": "BARBELL BENT-OVER ROW"}


BACK_EXERCISES = {
    "close-grip-lat-pulldown": build_close_grip_lat_pulldown,
    "seated-cable-row": build_seated_cable_row,
    "chest-supported-row-machine": build_chest_supported_row_machine,
    "straight-arm-cable-pulldown": build_straight_arm_cable_pulldown,
    "assisted-pull-up-machine": build_assisted_pull_up_machine,
    "single-arm-dumbbell-row": build_single_arm_dumbbell_row,
    "chest-supported-incline-dumbbell-row": build_chest_supported_incline_dumbbell_row,
    "back-extension": build_back_extension,
    "cable-face-pull": build_cable_face_pull,
    "barbell-bent-over-row": build_barbell_bent_over_row,
}

ALL_BACK_IDS = ["wide-grip-lat-pulldown"] + list(BACK_EXERCISES.keys())


# ============================================================================
# CLI RUNNER (PREFLIGHT / FULL / SINGLE)
# ============================================================================

def _encode_mp4(seq_dir, mp4_dst):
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


def _save_webp_thumb(png_src, webp_dst):
    subprocess.run(
        [
            "python3", "-c",
            (
                "import sys; from PIL import Image; "
                "im = Image.open(sys.argv[1]).convert('RGB'); "
                "im = im.resize((640, 640), Image.Resampling.LANCZOS) if im.size != (640, 640) else im; "
                "im.save(sys.argv[2], 'WEBP', quality=82, method=6)"
            ),
            png_src,
            webp_dst,
        ],
        check=True,
    )


def _log_ik_diagnostics(ex_id, scene, frames):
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
        print(f"  [DIAG {ex_id} F{fnum:02d}] " + " | ".join(parts))


def run_preflight(ex_ids, out_dir="/tmp/preflight_frames", res=320, samples=8):
    os.makedirs(out_dir, exist_ok=True)
    for ex_id in ex_ids:
        t0 = time.time()
        scene, meta = BACK_EXERCISES[ex_id](res=res, samples=samples, frame_end=48)
        pframes = meta["preflight_frames"]
        _log_ik_diagnostics(ex_id, scene, pframes)
        for idx, fnum in enumerate(pframes):
            scene.frame_set(fnum)
            fpath = os.path.join(out_dir, f"{ex_id}_f{idx}_{fnum:02d}.png")
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s")


def run_full(ex_ids, res=640, samples=16, frames=48):
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    qa_frames_dir = "/tmp/back_qa_frames"
    os.makedirs(qa_frames_dir, exist_ok=True)

    for ex_id in ex_ids:
        t0 = time.time()
        seq_dir = f"/tmp/render_seq_{ex_id}"
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene, meta = BACK_EXERCISES[ex_id](res=res, samples=samples, frame_end=frames)
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt = time.time() - t0

        mp4_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        _encode_mp4(seq_dir, mp4_dst)

        hero_frame = meta["hero_frame"]
        hero_src = os.path.join(seq_dir, f"frame_{hero_frame:04d}.png")
        thumb_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        _save_webp_thumb(hero_src, thumb_dst)

        # Save start + peak frames for final QA grid
        for idx, fnum in enumerate(meta["preflight_frames"]):
            shutil.copy2(
                os.path.join(seq_dir, f"frame_{fnum:04d}.png"),
                os.path.join(qa_frames_dir, f"{ex_id}_f{idx}.png"),
            )

        print(
            f"FULL_DONE {ex_id}: render={dt:.1f}s | mp4={os.path.getsize(mp4_dst)}B | thumb={os.path.getsize(thumb_dst)}B",
            flush=True,
        )


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["preflight", "full"], required=True)
    p.add_argument("--exercises", nargs="*", default=None)
    p.add_argument("--res", type=int, default=None)
    p.add_argument("--samples", type=int, default=None)
    return p.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    target_ids = args.exercises if args.exercises else list(BACK_EXERCISES.keys())
    if args.mode == "preflight":
        run_preflight(target_ids, res=args.res or 320, samples=args.samples or 8)
    else:
        run_full(target_ids, res=args.res or 640, samples=args.samples or 16)
