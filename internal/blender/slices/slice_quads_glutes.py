import os
import sys
import json
import math
import time
import shutil
import hashlib
import argparse
import subprocess

SLICE_DIR = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.dirname(SLICE_DIR)
STORE_ROOT = os.path.dirname(os.path.dirname(BLENDER_DIR))
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

try:
    import bpy
    from mathutils import Vector, Euler, Matrix

    from studio_setup import setup_obsidian_studio, setup_camera
    from mannequin_builder import build_mannequin, keyframe_muscle_pulse
    from equipment_props import (
        get_gym_materials,
        _add_beveled_box,
        _add_cyl,
        build_flat_bench,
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
except ImportError:
    bpy = None

BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"
EXERCISES_OUT_DIR = os.path.join(STORE_ROOT, "media", "exercises")
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_quads_glutes.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_quads_glutes.png"
MANIFEST_PATH = os.path.join(SLICE_DIR, "quads_glutes_manifest.json")

SLICE_ORDER = [
    "leg-press-machine",
    "seated-leg-extension",
    "dumbbell-goblet-squat",
    "hack-squat-machine",
    "smith-machine-squat",
    "dumbbell-walking-lunge",
    "dumbbell-step-up",
    "bulgarian-split-squat",
    "hip-abduction-machine",
    "barbell-hip-thrust",
    "cable-glute-kickback",
]


# ---------------------------------------------------------------------------
# Rig & Animation Helpers
# ---------------------------------------------------------------------------

def _init_limb_poles(arm):
    """Apply the verified -90 deg pole angle convention across all 4 limbs."""
    for bname in ("calf_l", "calf_r", "lowerarm_l", "lowerarm_r"):
        set_pole_angle(arm, bname, -90.0)


def _set_secondary_strength(mat, value):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = value


def _pin_foot_world_rot(arm, side, euler_deg=(0.0, 0.0, 0.0), parent=None):
    """Pin foot_{side} world orientation relative to standing-flat rest pose.
    +X pitches toes DOWN (plantarflexion), -X pitches toes UP (dorsiflexion),
    +Z turns toes outward for left foot / inward for right foot.
    Returns (target_empty, rest_rot_3x3).
    """
    b_foot = arm.data.bones[f"foot_{side}"]
    rest_mat = b_foot.matrix_local.to_3x3()
    emp = bpy.data.objects.new(f"FootRot_{side}", None)
    bpy.context.scene.collection.objects.link(emp)
    if parent:
        emp.parent = parent
    _set_foot_target_rot(emp, rest_mat, euler_deg)

    pb = arm.pose.bones[f"foot_{side}"]
    c = pb.constraints.new(type="COPY_ROTATION")
    c.target = emp
    c.mix_mode = "REPLACE"
    c.owner_space = "WORLD"
    c.target_space = "WORLD"
    return emp, rest_mat


def _set_foot_target_rot(emp, rest_mat, euler_deg):
    rot = Euler(tuple(math.radians(a) for a in euler_deg), "XYZ").to_matrix() @ rest_mat
    emp.rotation_euler = rot.to_euler("XYZ")


def _keyframe_foot_rot(emp, rest_mat, frame, euler_deg):
    _set_foot_target_rot(emp, rest_mat, euler_deg)
    emp.keyframe_insert(data_path="rotation_euler", frame=frame)


def _attach_prop(prop, parent_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    prop.parent = parent_obj
    prop.location = Vector(local_offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")


def _kf_loop_loc(obj, p_start, p_mid, p_peak):
    keyframe_obj_loc(obj, 1, p_start)
    keyframe_obj_loc(obj, 13, p_mid)
    keyframe_obj_loc(obj, 25, p_peak)
    keyframe_obj_loc(obj, 37, p_mid)
    keyframe_obj_loc(obj, 49, p_start)


def _kf_loop_rot(obj, r_start, r_mid, r_peak):
    keyframe_obj_rot(obj, 1, r_start)
    keyframe_obj_rot(obj, 13, r_mid)
    keyframe_obj_rot(obj, 25, r_peak)
    keyframe_obj_rot(obj, 37, r_mid)
    keyframe_obj_rot(obj, 49, r_start)


def _kf_loop_bone_rot(arm, bone_name, r_start, r_mid, r_peak):
    keyframe_pose_bone_rot(arm, bone_name, 1, r_start)
    keyframe_pose_bone_rot(arm, bone_name, 13, r_mid)
    keyframe_pose_bone_rot(arm, bone_name, 25, r_peak)
    keyframe_pose_bone_rot(arm, bone_name, 37, r_mid)
    keyframe_pose_bone_rot(arm, bone_name, 49, r_start)


def _lerp3(a, b, t=0.5):
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


# ---------------------------------------------------------------------------
# Custom Quads & Glutes Commercial Gym Equipment Props
# ---------------------------------------------------------------------------

def build_olympic_barbell(
    name="OlympicBarbell",
    shaft_len=1.34,
    sleeve_len=0.34,
    plate_count=1,
    plate_radius=0.215,
    with_hip_pad=False,
    parent=None,
):
    """Commercial Olympic barbell aligned along local X axis with bumper plates & optional foam hip pad."""
    mats = get_gym_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    if parent:
        root.parent = parent

    _add_cyl(
        f"{name}_Shaft", (0.0, 0.0, 0.0), 0.0145, shaft_len, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
    )

    for sx in (-1, 1):
        collar_x = sx * (shaft_len * 0.5 + 0.014)
        _add_cyl(
            f"{name}_InnerCollar_{sx}", (collar_x, 0.0, 0.0), 0.036, 0.028, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
        )
        sleeve_x = sx * (shaft_len * 0.5 + 0.028 + sleeve_len * 0.5)
        _add_cyl(
            f"{name}_Sleeve_{sx}", (sleeve_x, 0.0, 0.0), 0.024, sleeve_len, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
        )

        plate_thick = 0.048
        for pi in range(plate_count):
            px = sx * (shaft_len * 0.5 + 0.034 + plate_thick * 0.5 + pi * (plate_thick + 0.006))
            _add_cyl(
                f"{name}_Plate_{sx}_{pi}", (px, 0.0, 0.0), plate_radius, plate_thick, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=root,
            )
            _add_cyl(
                f"{name}_PlateHub_{sx}_{pi}", (px, 0.0, 0.0), 0.056, plate_thick + 0.004, mats["steel"],
                verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
            )
            _add_cyl(
                f"{name}_PlateRing_{sx}_{pi}", (px, 0.0, 0.0), plate_radius * 0.78, plate_thick + 0.002, mats["steel"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
            )
            _add_cyl(
                f"{name}_PlateCore_{sx}_{pi}", (px, 0.0, 0.0), plate_radius * 0.73, plate_thick + 0.003, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
            )

        lock_x = sx * (shaft_len * 0.5 + 0.034 + plate_count * (plate_thick + 0.006) + 0.018)
        _add_cyl(
            f"{name}_LockCollar_{sx}", (lock_x, 0.0, 0.0), 0.034, 0.032, mats["steel"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
        )

    if with_hip_pad:
        _add_cyl(
            f"{name}_HipPad", (0.0, 0.0, 0.0), 0.048, 0.42, mats["leather"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.012, parent=root,
        )
    return root


def build_leg_press_machine():
    """Commercial 45-degree plate-loaded leg press machine. Returns (root, sled_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LegPressRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy steel base frame runners
    for sx in (-1, 1):
        _add_beveled_box(f"LP_BaseRail_{sx}", (sx * 0.36, 0.02, 0.035), (0.075, 1.88, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"LP_FootCapF_{sx}", (sx * 0.36, -0.90, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
        _add_beveled_box(f"LP_FootCapR_{sx}", (sx * 0.36, 0.94, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
    _add_beveled_box("LP_CrossF", (0.0, -0.82, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("LP_CrossM", (0.0, 0.08, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("LP_CrossR", (0.0, 0.88, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)

    # Front tall upright tower supporting top end of 45-degree rails (at Y = -0.84)
    for sx in (-1, 1):
        _add_beveled_box(f"LP_FrontPost_{sx}", (sx * 0.36, -0.84, 0.78), (0.075, 0.075, 1.50), mats["steel"], parent=root)
    _add_beveled_box("LP_FrontTopBar", (0.0, -0.84, 1.50), (0.80, 0.080, 0.075), mats["steel"], parent=root)

    # Twin 45-degree angled main beams & chrome linear guide rails
    # +45 deg around X tilts +Z toward (-Y, +Z): runs cleanly from bottom-rear (Y=+0.26, Z=0.38) up-forward to front tower (Y=-0.84, Z=1.48)!
    rail_rot = (math.radians(45), 0.0, 0.0)
    for sx in (-1, 1):
        _add_beveled_box(
            f"LP_RailBeam_{sx}", (sx * 0.36, -0.29, 0.93), (0.068, 0.070, 1.62),
            mats["steel"], rot=rail_rot, parent=root,
        )
        _add_cyl(
            f"LP_GuideRod_{sx}", (sx * 0.25, -0.29, 0.97), 0.018, 1.54,
            mats["chrome"], verts=20, rot=rail_rot, bevel_width=0.002, parent=root,
        )
        # Rear angled support struts under backrest
        _add_beveled_box(f"LP_SeatPost_{sx}", (sx * 0.22, 0.44, 0.30), (0.062, 0.062, 0.56), mats["steel"], parent=root)
        _add_beveled_box(f"LP_BackPost_{sx}", (sx * 0.22, 0.84, 0.48), (0.062, 0.062, 0.92), mats["steel"], parent=root)

    # Reclined seat pad (under hips) & 50-deg backrest pad (supporting entire spine & head)
    _add_beveled_box(
        "LP_SeatPad", (0.0, 0.26, 0.36), (0.40, 0.34, 0.070),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(25), 0, 0), parent=root,
    )
    _add_beveled_box(
        "LP_BackPad", (0.0, 0.66, 0.69), (0.36, 0.075, 0.86),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(-50), 0, 0), parent=root,
    )
    _add_beveled_box(
        "LP_HeadPad", (0.0, 0.98, 0.97), (0.24, 0.070, 0.20),
        mats["leather"], bevel_width=0.016, segments=3, rot=(math.radians(-50), 0, 0), parent=root,
    )

    # Side chrome grip handles + subtle safety latch levers beside seat
    for sx in (-1, 1):
        _add_cyl(
            f"LP_Handle_{sx}", (sx * 0.31, 0.22, 0.44), 0.016, 0.26,
            mats["chrome"], verts=20, rot=(math.radians(65), 0, 0), bevel_width=0.003, parent=root,
        )
        _add_beveled_box(
            f"LP_Latch_{sx}", (sx * 0.36, 0.06, 0.52), (0.022, 0.12, 0.026),
            mats["chrome"], bevel_width=0.004, parent=root,
        )

    # Animated 45-degree footplate sled controller
    sled_ctrl = create_empty("LP_SledCtrl", (0.0, -0.40, 1.19))

    # Wide footplate angled -45 deg so its surface normal points down-back (0, +0.707, -0.707) flush under soles!
    _add_beveled_box(
        "LP_Footplate", (0.0, -0.055, 0.055), (0.64, 0.048, 0.50),
        mats["steel"], bevel_width=0.010, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    _add_beveled_box(
        "LP_FootplateGrip", (0.0, -0.030, 0.030), (0.58, 0.014, 0.44),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    # Sled carriage frame + side weight horns loaded with sleek matte black rubber bumper plates
    _add_beveled_box(
        "LP_SledFrame", (0.0, -0.14, 0.14), (0.58, 0.14, 0.10),
        mats["steel"], bevel_width=0.008, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    for sx in (-1, 1):
        _add_cyl(
            f"LP_PlateHorn_{sx}", (sx * 0.42, -0.16, 0.16), 0.022, 0.30,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=sled_ctrl,
        )
        for pi in range(2):
            px = sx * (0.36 + pi * 0.054)
            _add_cyl(
                f"LP_Plate_{sx}_{pi}", (px, -0.16, 0.16), 0.175, 0.044,
                mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=sled_ctrl,
            )
            _add_cyl(
                f"LP_PlateHub_{sx}_{pi}", (px, -0.16, 0.16), 0.048, 0.048,
                mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=sled_ctrl,
            )

    return root, sled_ctrl


def build_leg_extension_machine(pivot_loc=(0.0, -0.34, 0.55)):
    """Commercial selectorized seated leg extension machine. Returns (root, lever_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LegExtRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy steel floor base frame
    _add_beveled_box("LE_BaseMain", (0.0, -0.02, 0.032), (0.58, 1.05, 0.064), mats["steel"], parent=root)
    _add_beveled_box("LE_BaseStack", (-0.64, -0.08, 0.032), (0.64, 0.56, 0.064), mats["steel"], parent=root)

    # Seat & backrest structure
    _add_beveled_box("LE_SeatPost", (0.0, 0.04, 0.26), (0.085, 0.085, 0.46), mats["steel"], parent=root)
    _add_beveled_box(
        "LE_SeatPad", (0.0, -0.06, 0.52), (0.40, 0.50, 0.075),
        mats["leather"], bevel_width=0.020, segments=4, parent=root,
    )
    _add_beveled_box("LE_BackSpine", (0.0, 0.27, 0.72), (0.070, 0.070, 0.68), mats["steel"], rot=(math.radians(-10), 0, 0), parent=root)
    _add_beveled_box(
        "LE_BackPad", (0.0, 0.21, 0.85), (0.34, 0.075, 0.58),
        mats["leather"], bevel_width=0.020, segments=4, rot=(math.radians(-10), 0, 0), parent=root,
    )

    # Side grip handles
    for sx in (-1, 1):
        _add_beveled_box(f"LE_HandleArm_{sx}", (sx * 0.25, 0.02, 0.46), (0.14, 0.04, 0.04), mats["steel"], parent=root)
        _add_cyl(
            f"LE_Handle_{sx}", (sx * 0.30, -0.04, 0.52), 0.016, 0.24,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )

    # Cam pivot post & alignment pivot hub directly aligned with athlete knee axis
    px, py, pz = pivot_loc
    _add_beveled_box("LE_PivotPost", (-0.28, py, pz * 0.5), (0.075, 0.075, pz), mats["steel"], parent=root)
    _add_cyl("LE_PivotDrum", (-0.28, py, pz), 0.085, 0.065, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), parent=root)
    _add_cyl("LE_PivotDot", (-0.24, py, pz), 0.024, 0.010, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), parent=root)
    _add_cyl("LE_PivotAxle", (-0.12, py, pz), 0.018, 0.34, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), parent=root)

    # Side-mounted selectorized weight stack tower (at X = -0.68m, cleanly framed beside machine!)
    for sy in (-0.20, 0.16):
        _add_beveled_box(f"LE_StackPost_{sy:.2f}", (-0.68, sy, 0.72), (0.064, 0.064, 1.38), mats["steel"], parent=root)
        _add_cyl(f"LE_GuideRod_{sy:.2f}", (-0.68, sy * 0.55, 0.68), 0.010, 1.24, mats["chrome"], verts=16, parent=root)
    _add_beveled_box("LE_StackTop", (-0.68, -0.02, 1.42), (0.14, 0.44, 0.068), mats["steel"], parent=root)
    for i in range(12):
        _add_beveled_box(
            f"LE_Plate_{i}", (-0.68, -0.02, 0.16 + i * 0.055), (0.13, 0.30, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=root,
        )
    _add_cyl(
        "LE_Pin", (-0.60, -0.02, 0.16 + 6 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
    )

    # Rotating shin-roller lever arm pivoted at exact knee axis
    lever_ctrl = create_empty("LE_LeverCtrl", pivot_loc)
    _add_beveled_box("LE_LeverArm", (-0.25, -0.02, -0.19), (0.042, 0.052, 0.42), mats["steel"], parent=lever_ctrl)
    _add_cyl(
        "LE_RollerBar", (-0.01, -0.046, -0.35), 0.015, 0.54,
        mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_ctrl,
    )
    _add_cyl(
        "LE_ShinRoller", (0.0, -0.046, -0.35), 0.046, 0.46,
        mats["leather"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=lever_ctrl,
    )
    for sx in (-1, 1):
        _add_cyl(
            f"LE_RollerCap_{sx}", (sx * 0.235, -0.046, -0.35), 0.042, 0.010,
            mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_ctrl,
        )

    return root, lever_ctrl


def build_hack_squat_machine():
    """Commercial 45-degree linear hack squat machine. Returns (root, sled_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("HackSquatRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    for sx in (-1, 1):
        _add_beveled_box(f"HS_BaseRail_{sx}", (sx * 0.42, 0.16, 0.035), (0.075, 1.80, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"HS_CapF_{sx}", (sx * 0.42, -0.72, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
        _add_beveled_box(f"HS_CapR_{sx}", (sx * 0.42, 1.04, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
    _add_beveled_box("HS_CrossF", (0.0, -0.64, 0.035), (0.92, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("HS_CrossR", (0.0, 0.96, 0.035), (0.92, 0.075, 0.070), mats["steel"], parent=root)

    # Rear tall upright towers supporting top of 45-deg rails (at Y = +0.96)
    for sx in (-1, 1):
        _add_beveled_box(f"HS_RearPost_{sx}", (sx * 0.42, 0.96, 0.88), (0.075, 0.075, 1.70), mats["steel"], parent=root)
    _add_beveled_box("HS_RearTopBar", (0.0, 0.96, 1.70), (0.92, 0.080, 0.075), mats["steel"], parent=root)

    # Twin 45-degree inclined guide rails rising toward (+Y, +Z) directly into top of rear upright posts!
    # -45 deg around X tilts +Z toward (+Y, +Z)!
    rail_rot = (math.radians(-45), 0.0, 0.0)
    for sx in (-1, 1):
        _add_beveled_box(
            f"HS_RailBeam_{sx}", (sx * 0.42, 0.34, 1.02), (0.070, 0.075, 1.82),
            mats["steel"], rot=rail_rot, parent=root,
        )
        _add_cyl(
            f"HS_GuideRod_{sx}", (sx * 0.32, 0.32, 1.06), 0.018, 1.74,
            mats["chrome"], verts=20, rot=rail_rot, bevel_width=0.002, parent=root,
        )

    # Wide angled footplate at front-bottom (+45 deg maps surface normal +Y to (0, +0.707, +0.707) facing athlete!)
    _add_beveled_box(
        "HS_Footplate", (0.0, -0.44, 0.21), (0.74, 0.052, 0.58),
        mats["steel"], bevel_width=0.010, rot=(math.radians(45), 0, 0), parent=root,
    )
    _add_beveled_box(
        "HS_FootplateGrip", (0.0, -0.415, 0.235), (0.68, 0.014, 0.52),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(45), 0, 0), parent=root,
    )
    _add_beveled_box("HS_PlateSupport", (0.0, -0.52, 0.14), (0.58, 0.18, 0.22), mats["steel"], parent=root)

    # Sliding carriage sled (origin at athlete's mid-back on rail!)
    sled_ctrl = create_empty("HS_SledCtrl", (0.0, 0.0, 0.0))

    # Padded backrest, twin contoured shoulder yoke pads, chrome handles & side weight horns
    _add_beveled_box(
        "HS_BackPad", (0.0, 0.16, 0.06), (0.36, 0.080, 0.84),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    _add_beveled_box(
        "HS_SledChassis", (0.0, 0.24, -0.02), (0.72, 0.090, 0.68),
        mats["steel"], bevel_width=0.008, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    for sx in (-1, 1):
        # Twin curved shoulder yoke pads resting cleanly over trapezius/shoulders (clear of head/neck!)
        _add_beveled_box(
            f"HS_ShoulderPad_{sx}", (sx * 0.20, 0.26, 0.30), (0.10, 0.22, 0.075),
            mats["leather"], bevel_width=0.020, segments=4, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
        )
        # Side chrome grip handles protruding forward from shoulder pads
        _add_cyl(
            f"HS_Handle_{sx}", (sx * 0.28, 0.12, 0.30), 0.016, 0.22,
            mats["chrome"], verts=20, rot=(math.radians(-45), 0, 0), bevel_width=0.003, parent=sled_ctrl,
        )
        # Subtle chrome safety lever tab
        _add_beveled_box(
            f"HS_SafetyLever_{sx}", (sx * 0.36, 0.06, 0.12), (0.022, 0.12, 0.026),
            mats["chrome"], bevel_width=0.004, parent=sled_ctrl,
        )
        # Plate loading horns + matte rubber bumper plates
        _add_cyl(
            f"HS_Horn_{sx}", (sx * 0.50, 0.24, -0.02), 0.022, 0.30,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=sled_ctrl,
        )
        for pi in range(2):
            px = sx * (0.43 + pi * 0.054)
            _add_cyl(
                f"HS_Plate_{sx}_{pi}", (px, 0.24, -0.02), 0.175, 0.044,
                mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=sled_ctrl,
            )
            _add_cyl(
                f"HS_PlateHub_{sx}_{pi}", (px, 0.24, -0.02), 0.048, 0.048,
                mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=sled_ctrl,
            )

    return root, sled_ctrl


def build_smith_machine(bar_y=0.06):
    """Commercial vertical Smith machine frame + sliding loaded barbell. Returns (root, bar_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SmithRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy H-base frame
    for sx in (-1, 1):
        _add_beveled_box(f"SM_Foot_{sx}", (sx * 0.86, bar_y, 0.035), (0.085, 1.18, 0.070), mats["steel"], parent=root)
        # Main vertical upright column + rear stabilizing upright + chrome linear guide rod
        _add_beveled_box(f"SM_UprightF_{sx}", (sx * 0.86, bar_y + 0.06, 1.08), (0.075, 0.075, 2.12), mats["steel"], parent=root)
        _add_beveled_box(f"SM_UprightR_{sx}", (sx * 0.86, bar_y + 0.48, 1.08), (0.068, 0.068, 2.12), mats["steel"], parent=root)
        _add_beveled_box(f"SM_SideTop_{sx}", (sx * 0.86, bar_y + 0.27, 2.12), (0.072, 0.50, 0.072), mats["steel"], parent=root)
        _add_cyl(
            f"SM_GuideRod_{sx}", (sx * 0.78, bar_y, 1.08), 0.016, 2.04,
            mats["chrome"], verts=20, bevel_width=0.002, parent=root,
        )
        # Adjustable safety catch stops with cyan accent latch
        _add_beveled_box(f"SM_SafetyStop_{sx}", (sx * 0.78, bar_y, 0.68), (0.075, 0.085, 0.075), mats["steel"], parent=root)
        _add_beveled_box(f"SM_SafetyTab_{sx}", (sx * 0.78, bar_y - 0.045, 0.68), (0.048, 0.018, 0.032), mats["accent"], parent=root)

    # Overhead & rear crossbars
    _add_beveled_box("SM_TopBar", (0.0, bar_y + 0.06, 2.12), (1.80, 0.080, 0.080), mats["steel"], parent=root)
    _add_beveled_box("SM_RearTopBar", (0.0, bar_y + 0.48, 2.12), (1.80, 0.075, 0.075), mats["steel"], parent=root)
    _add_beveled_box("SM_RearLowBar", (0.0, bar_y + 0.48, 0.08), (1.80, 0.075, 0.075), mats["steel"], parent=root)

    # Sliding Smith barbell + linear bearing housings
    bar_ctrl = create_empty("SM_BarCtrl", (0.0, bar_y, 1.44))
    build_olympic_barbell(
        "SM_Barbell", shaft_len=1.56, sleeve_len=0.30, plate_count=1,
        plate_radius=0.205, with_hip_pad=False, parent=bar_ctrl,
    )
    for sx in (-1, 1):
        _add_beveled_box(f"SM_Carriage_{sx}", (sx * 0.78, 0.0, 0.0), (0.078, 0.085, 0.14), mats["steel"], parent=bar_ctrl)

    return root, bar_ctrl


def build_plyo_box(location=(0.0, -0.44, 0.0), width=0.58, depth=0.52, height=0.44):
    """Sturdy obsidian athletic plyometric step-up box with top surface at Z = height."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("PlyoBoxRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Main dense dark box body
    _add_beveled_box(
        "PB_Body", (0.0, 0.0, height * 0.5), (width, depth, height - 0.018),
        mats["steel"], bevel_width=0.014, segments=3, parent=root,
    )
    # Textured non-slip rubber top landing pad (top flush at Z = height)
    _add_beveled_box(
        "PB_TopPad", (0.0, 0.0, height - 0.010), (width - 0.02, depth - 0.02, 0.020),
        mats["rubber"], bevel_width=0.006, segments=2, parent=root,
    )
    # Corner protective bumpers & subtle cyan trim stripe around upper perimeter
    _add_beveled_box(
        "PB_CyanStripe", (0.0, 0.0, height - 0.048), (width + 0.004, depth + 0.004, 0.012),
        mats["accent"], bevel_width=0.002, segments=2, parent=root,
    )
    for sx in (-1, 1):
        for sy in (-1, 1):
            _add_beveled_box(
                f"PB_Foot_{sx}_{sy}", (sx * (width * 0.44), sy * (depth * 0.44), 0.012),
                (0.06, 0.06, 0.024), mats["rubber"], bevel_width=0.004, parent=root,
            )
    return root


def build_hip_abduction_machine(pivot_y=0.02, pivot_z=0.52):
    """Commercial selectorized seated hip abduction machine with twin pivoting thigh-pad levers."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("HipAbdRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Base frame
    _add_beveled_box("HA_BaseMain", (0.0, -0.06, 0.032), (0.64, 1.05, 0.064), mats["steel"], parent=root)
    _add_beveled_box("HA_BaseStack", (-0.64, -0.45, 0.032), (0.64, 0.56, 0.064), mats["steel"], parent=root)

    # Contoured seat & sleek narrow thoracic backrest (leaves outer glutes clearly visible!)
    _add_beveled_box("HA_SeatPost", (0.0, 0.06, 0.25), (0.085, 0.085, 0.44), mats["steel"], parent=root)
    _add_beveled_box(
        "HA_SeatPad", (0.0, 0.00, 0.48), (0.36, 0.38, 0.065),
        mats["leather"], bevel_width=0.018, segments=4, parent=root,
    )
    _add_beveled_box("HA_BackPost", (0.0, 0.25, 0.72), (0.065, 0.065, 0.62), mats["steel"], rot=(math.radians(-10), 0, 0), parent=root)
    _add_beveled_box(
        "HA_BackPad", (0.0, 0.20, 0.90), (0.24, 0.065, 0.42),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(-10), 0, 0), parent=root,
    )

    # Side grip handles
    for sx in (-1, 1):
        _add_beveled_box(f"HA_HandleBar_{sx}", (sx * 0.25, 0.06, 0.44), (0.16, 0.042, 0.042), mats["steel"], parent=root)
        _add_cyl(
            f"HA_Handle_{sx}", (sx * 0.31, 0.00, 0.50), 0.015, 0.24,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )

    # Side-front selectorized weight stack (offset at X = -0.66m so front 3/4 view is unobstructed!)
    for sy in (-0.62, -0.28):
        _add_beveled_box(f"HA_StackPost_{sy:.2f}", (-0.66, sy, 0.66), (0.062, 0.062, 1.26), mats["steel"], parent=root)
        _add_cyl(f"HA_GuideRod_{sy:.2f}", (-0.66, (sy + 0.45) * 0.5 - 0.45, 0.62), 0.010, 1.12, mats["chrome"], verts=16, parent=root)
    _add_beveled_box("HA_StackTop", (-0.66, -0.45, 1.30), (0.14, 0.44, 0.064), mats["steel"], parent=root)
    for i in range(11):
        _add_beveled_box(
            f"HA_Plate_{i}", (-0.66, -0.45, 0.16 + i * 0.055), (0.13, 0.28, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=root,
        )
    _add_cyl(
        "HA_Pin", (-0.58, -0.45, 0.16 + 5 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
    )

    # Central under-seat cam hub
    _add_cyl("HA_CamHub", (0.0, -0.18, 0.30), 0.11, 0.08, mats["steel"], verts=28, parent=root)
    _add_cyl("HA_CamCap", (0.0, -0.18, 0.345), 0.045, 0.012, mats["accent"], verts=24, parent=root)

    # Twin pivoting abduction leg levers (pivoted right under each hip joint!)
    levers = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        piv = create_empty(f"HA_Lever_{side}", (sx * 0.11, pivot_y, pivot_z))
        # Steel swing arm under thigh extending forward to outer knee + dropping to footrest peg
        _add_beveled_box(f"HA_Arm_{side}", (sx * 0.075, -0.22, -0.16), (0.040, 0.46, 0.045), mats["steel"], parent=piv)
        _add_beveled_box(f"HA_Upright_{side}", (sx * 0.082, -0.35, -0.06), (0.038, 0.045, 0.22), mats["steel"], parent=piv)
        # Contoured outer-thigh cushion pad pressing snugly against outer knee/thigh!
        _add_beveled_box(
            f"HA_ThighPad_{side}", (sx * 0.072, -0.35, 0.02), (0.056, 0.22, 0.13),
            mats["leather"], bevel_width=0.016, segments=4, parent=piv,
        )
        # Lower drop post + textured footrest peg directly under sneaker sole
        _add_beveled_box(f"HA_FootDrop_{side}", (sx * 0.075, -0.42, -0.27), (0.038, 0.042, 0.24), mats["steel"], parent=piv)
        _add_cyl(
            f"HA_FootPeg_{side}", (sx * 0.015, -0.43, -0.355), 0.022, 0.17,
            mats["rubber"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=piv,
        )
        levers[side] = piv

    return root, levers["L"], levers["R"]


def build_low_cable_tower(location=(0.0, -0.82, 0.0)):
    """Commercial low-pulley cable column with stabilization grab bar & low pulley at Z = 0.16m."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LowCableTowerRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box("LCT_Base", (0.0, -0.10, 0.030), (0.64, 0.48, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"LCT_Post_{sx}", (sx * 0.24, -0.12, 1.08), (0.072, 0.072, 2.10), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"LCT_Rod_{sx}", (sx * 0.11, -0.14, 1.00), 0.011, 1.90, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("LCT_TopBar", (0.0, -0.12, 2.12), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    # Weight stack plates + cyan selector pin
    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"LCT_Plate_{i}", (0.0, -0.14, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl(
        "LCT_Pin", (0.0, -0.075, 0.16 + 4 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root,
    )

    # Front chrome stabilization grab bar at Z = 1.15m for hands
    for sx in (-1, 1):
        _add_beveled_box(f"LCT_GrabBrk_{sx}", (sx * 0.24, 0.04, 1.15), (0.048, 0.28, 0.048), mats["steel"], parent=root)
    _add_cyl(
        "LCT_GrabBar", (0.0, 0.16, 1.15), 0.017, 0.56,
        mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
    )

    # Low swivel pulley housing protruding toward athlete (+Y) at Z = 0.16m
    _add_beveled_box("LCT_LowHousing", (0.0, 0.08, 0.16), (0.078, 0.34, 0.090), mats["steel"], parent=root)
    _add_cyl(
        "LCT_LowPulley", (0.0, 0.21, 0.16), 0.050, 0.022,
        mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
    )

    pulley_anchor = create_empty(
        "LCT_LowPulleyAnchor",
        (location[0], location[1] + 0.24, location[2] + 0.16),
    )
    return root, pulley_anchor


def build_ankle_cuff(parent_obj, local_offset=(0.0, 0.0, 0.035)):
    """Padded Velcro ankle strap cuff with chrome D-ring & cyan trim."""
    mats = get_gym_materials()
    cuff = create_empty("AnkleCuffRoot", local_offset, parent=parent_obj)
    _add_cyl("AnkleCuffBand", (0.0, 0.0, 0.0), 0.056, 0.072, mats["leather"], verts=24, bevel_width=0.008, parent=cuff)
    _add_cyl("AnkleCuffTrim", (0.0, 0.0, 0.0), 0.058, 0.012, mats["accent"], verts=24, bevel_width=0.002, parent=cuff)
    _add_cyl(
        "AnkleDRing", (0.0, -0.068, 0.0), 0.014, 0.010,
        mats["chrome"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=cuff,
    )
    anchor = create_empty("AnkleCableAnchor", (0.0, -0.075, 0.0), parent=cuff)
    return cuff, anchor


# ---------------------------------------------------------------------------
# 11 Quads & Glutes Exercise Builders
# ---------------------------------------------------------------------------

def build_leg_press_machine_exercise(res=640, samples=16, frame_end=48):
    """1. 45-Degree Leg Press: primary quads + glutes, secondary hamstrings + calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.55)

    _, sled_ctrl = build_leg_press_machine()

    # Reclined 50 deg back against angled pad; pelvis sits squarely on seat pad
    arm.rotation_euler = Euler((-math.radians(50), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.49, -0.17))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Neutral spine pressed flat into backrest, head forward looking toward footplate
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (14, 0, 0))

    # Hands gripping side handles beside hips
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.31, 0.22, 0.44))
    ik["IK_Hand_R"].location = Vector((-0.31, 0.22, 0.44))
    ik["Pole_Elbow_L"].location = Vector((0.48, 0.56, 0.52))
    ik["Pole_Elbow_R"].location = Vector((-0.48, 0.56, 0.52))

    # Feet glued flush onto sliding 45-deg footplate (parented to sled_ctrl!)
    ik["IK_Foot_L"].parent = sled_ctrl
    ik["IK_Foot_L"].location = Vector((0.18, 0.015, -0.015))
    ik["IK_Foot_R"].parent = sled_ctrl
    ik["IK_Foot_R"].location = Vector((-0.18, 0.015, -0.015))

    # Pin sneaker soles flush against 45-deg footplate (-135 deg around X maps sole to up-forward!)
    _pin_foot_world_rot(arm, "l", euler_deg=(-135.0, 0.0, 8.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-135.0, 0.0, -8.0))

    # Sled slides along exact 45-deg axis (0, -0.707, +0.707):
    # F1/F49 = extended soft-knee (~166 deg), F25 = deep 95-deg bottom flexion!
    p_top = (0.0, -0.42, 1.23)
    p_bot = (0.0, -0.10, 0.91)
    p_mid = _lerp3(p_top, p_bot, 0.5)
    _kf_loop_loc(sled_ctrl, p_top, p_mid, p_bot)

    # Knees track slightly outward in line with toes toward upper chest
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Knee_{side}"],
            (sx * 0.24, -0.15, 1.38),
            (sx * 0.28, 0.02, 1.38),
            (sx * 0.30, 0.16, 1.34),
        )

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.65), (25, 2.15), (37, 1.70), (49, 1.25)])
    smooth_all_actions()

    setup_camera((2.42, -1.28, 1.56), (0.0, 0.04, 0.80), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "45-DEGREE LEG PRESS"}


def build_seated_leg_extension_exercise(res=640, samples=16, frame_end=48):
    """2. Seated Leg Extension Machine: primary quads (pure isolation)."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads",),
        secondary_muscles=(),
    )

    pivot_loc = (0.0, -0.32, 0.56)
    _, lever_ctrl = build_leg_extension_machine(pivot_loc=pivot_loc)

    # Seated squarely on seat pad with knee crease right at front seat edge / pivot dot!
    arm.location = Vector((0.0, 0.08, -0.38))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Slight 8-deg recline flush against backrest pad
    set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

    # Hands gripping side handles firmly
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.30, -0.04, 0.54))
    ik["IK_Hand_R"].location = Vector((-0.30, -0.04, 0.54))
    ik["Pole_Elbow_L"].location = Vector((0.40, 0.34, 0.85))
    ik["Pole_Elbow_R"].location = Vector((-0.40, 0.34, 0.85))

    # Ankles follow the rotating shin-roller lever arm on exact circular knee arc!
    ik["IK_Foot_L"].parent = lever_ctrl
    ik["IK_Foot_L"].location = Vector((0.15, 0.015, -0.435))
    ik["IK_Foot_R"].parent = lever_ctrl
    ik["IK_Foot_R"].location = Vector((-0.15, 0.015, -0.435))

    ik["Pole_Knee_L"].location = Vector((0.16, -0.78, 0.82))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.78, 0.82))

    # Rotate lever arm from ~95 deg flexion (F1: +5 deg X) to ~174 deg full extension (F25: -80 deg X)!
    _kf_loop_rot(lever_ctrl, (5.0, 0.0, 0.0), (-38.0, 0.0, 0.0), (-80.0, 0.0, 0.0))

    # Pin feet to track lever angle with crisp slight dorsiflexion (toes up at top!)
    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(-6.0, 0.0, 0.0))
    fr_emp, fr_rest = _pin_foot_world_rot(arm, "r", euler_deg=(-6.0, 0.0, 0.0))
    for emp, rmat in ((fl_emp, fl_rest), (fr_emp, fr_rest)):
        _keyframe_foot_rot(emp, rmat, 1, (-6.0, 0.0, 0.0))
        _keyframe_foot_rot(emp, rmat, 13, (-48.0, 0.0, 0.0))
        _keyframe_foot_rot(emp, rmat, 25, (-90.0, 0.0, 0.0))
        _keyframe_foot_rot(emp, rmat, 37, (-48.0, 0.0, 0.0))
        _keyframe_foot_rot(emp, rmat, 49, (-6.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.82, -1.56, 1.34), (-0.08, -0.26, 0.68), lens=46.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "SEATED LEG EXTENSION"}


def build_dumbbell_goblet_squat_exercise(res=640, samples=16, frame_end=48):
    """3. Dumbbell Goblet Squat: primary quads + glutes, secondary hamstrings + abs + lower_back."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "abs", "lower_back"),
    )
    _set_secondary_strength(mat, 0.30)

    arm.location = Vector((0.0, 0.0, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Stance slightly wider than shoulder-width, toes turned out 18 deg, planted flat throughout!
    ik["IK_Foot_L"].location = Vector((0.24, -0.02, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.24, -0.02, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 18.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -18.0))

    # Knees track cleanly outward over toes (zero valgus!)
    ik["Pole_Knee_L"].location = Vector((0.55, -0.88, 0.55))
    ik["Pole_Knee_R"].location = Vector((-0.55, -0.88, 0.55))

    # Body descends smoothly into deep parallel goblet squat (F25)
    p_arm_top = (0.0, 0.0, -0.015)
    p_arm_bot = (0.0, 0.25, -0.45)
    _kf_loop_loc(arm, p_arm_top, _lerp3(p_arm_top, p_arm_bot, 0.5), p_arm_bot)

    # Upright proud chest counterbalance with natural gentle athletic hip hinge
    _kf_loop_bone_rot(arm, "pelvis", (2, 0, 0), (5, 0, 0), (9, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (3, 0, 0), (6, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (2, 0, 0), (4, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-2, 0, 0), (-8, 0, 0), (-15, 0, 0))

    # Vertical hex dumbbell cupped tight against sternum!
    goblet_ctrl = create_empty("GobletCtrl", (0.0, -0.21, 1.34))
    db = build_hex_dumbbell("GobletDumbbell", scale=1.12)
    # Rotate handle from local X to vertical Z!
    _attach_prop(db, goblet_ctrl, local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 90, 0))

    # Palms cup underneath top hex head tightly against upper chest
    set_finger_grip(arm, "l", 0.65)
    set_finger_grip(arm, "r", 0.65)
    ik["IK_Hand_L"].parent = goblet_ctrl
    ik["IK_Hand_L"].location = Vector((0.072, 0.005, 0.055))
    ik["IK_Hand_R"].parent = goblet_ctrl
    ik["IK_Hand_R"].location = Vector((-0.072, 0.005, 0.055))

    g_top = (0.0, -0.21, 1.34)
    g_bot = (0.0, -0.08, 0.90)
    _kf_loop_loc(goblet_ctrl, g_top, _lerp3(g_top, g_bot, 0.5), g_bot)

    # Elbows tucked neatly downward beside ribcage / inner thighs at bottom
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.25, -0.34, 0.92),
            (sx * 0.24, -0.28, 0.68),
            (sx * 0.22, -0.22, 0.46),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.92, -2.35, 1.34), (0.0, 0.04, 0.86), lens=45.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "DUMBBELL GOBLET SQUAT"}


def build_hack_squat_machine_exercise(res=640, samples=16, frame_end=48):
    """4. Hack Squat Machine: primary quads + glutes, secondary hamstrings + calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.50)

    _, sled_ctrl = build_hack_squat_machine()

    # Sled top vs bottom positions along 45-deg rails (0, +0.707, +0.707)
    sled_top = (0.0, 0.46, 1.10)
    sled_bot = (0.0, 0.16, 0.80)

    # Parent athlete directly to sliding carriage so back & shoulders stay 100% glued to backrest & shoulder pads!
    arm.parent = sled_ctrl
    arm.rotation_euler = Euler((-math.radians(45), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, -0.84))
    sled_ctrl.location = Vector(sled_top)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "neck_01", (16, 0, 0))

    # Hands parented to sled gripping chrome handles right by shoulders
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = sled_ctrl
    ik["IK_Hand_L"].location = Vector((0.28, 0.12, 0.30))
    ik["IK_Hand_R"].parent = sled_ctrl
    ik["IK_Hand_R"].location = Vector((-0.28, 0.12, 0.30))
    ik["Pole_Elbow_L"].parent = sled_ctrl
    ik["Pole_Elbow_L"].location = Vector((0.46, -0.08, 0.06))
    ik["Pole_Elbow_R"].parent = sled_ctrl
    ik["Pole_Elbow_R"].location = Vector((-0.46, -0.08, 0.06))

    # Feet stay firmly planted flush on the 45-deg angled footplate (world space!)
    ik["IK_Foot_L"].location = Vector((0.18, -0.35, 0.31))
    ik["IK_Foot_R"].location = Vector((-0.18, -0.35, 0.31))
    _pin_foot_world_rot(arm, "l", euler_deg=(-45.0, 0.0, 10.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-45.0, 0.0, -10.0))

    ik["Pole_Knee_L"].location = Vector((0.26, -0.88, 0.96))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.88, 0.96))

    _kf_loop_loc(sled_ctrl, sled_top, _lerp3(sled_top, sled_bot, 0.5), sled_bot)

    keyframe_muscle_pulse(mat, [(1, 1.20), (13, 1.60), (25, 2.15), (37, 1.65), (49, 1.20)])
    smooth_all_actions()

    setup_camera((2.36, -1.80, 1.50), (0.0, 0.12, 0.88), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "HACK SQUAT MACHINE"}


def build_smith_machine_squat_exercise(res=640, samples=16, frame_end=48):
    """5. Smith Machine Squat: primary quads + glutes, secondary hamstrings + abs + lower_back."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "abs", "lower_back"),
    )
    _set_secondary_strength(mat, 0.30)

    bar_y = 0.06
    _, bar_ctrl = build_smith_machine(bar_y=bar_y)

    arm.location = Vector((0.0, 0.02, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Feet planted shoulder-width & ~18 cm forward of vertical Smith rails!
    ik["IK_Foot_L"].location = Vector((0.21, -0.18, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.21, -0.18, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 12.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -12.0))

    ik["Pole_Knee_L"].location = Vector((0.36, -0.95, 0.58))
    ik["Pole_Knee_R"].location = Vector((-0.36, -0.95, 0.58))

    # Smooth vertical bar path down the fixed Smith guide rods
    b_top = (0.0, bar_y, 1.42)
    b_bot = (0.0, bar_y, 0.99)
    _kf_loop_loc(bar_ctrl, b_top, _lerp3(b_top, b_bot, 0.5), b_bot)

    # Athlete descends with hips shifting smoothly back so upper traps stay pinned against bar!
    a_top = (0.0, 0.02, -0.015)
    a_bot = (0.0, 0.16, -0.45)
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (2, 0, 0), (5, 0, 0), (9, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (3, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (2, 0, 0), (4, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-2, 0, 0), (-7, 0, 0), (-14, 0, 0))

    # Hands locked cleanly on Smith bar outside shoulders
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.40, 0.0, -0.01))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.40, 0.0, -0.01))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"Pole_Elbow_{side}"].parent = bar_ctrl
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.44, 0.28, -0.42))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    setup_camera((2.25, -2.55, 1.48), (0.0, 0.04, 1.00), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "SMITH MACHINE SQUAT"}


def build_dumbbell_walking_lunge_exercise(res=640, samples=16, frame_end=48):
    """6. Dumbbell Walking Lunge: primary quads + glutes, secondary hamstrings + calves + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves", "abs"),
    )
    _set_secondary_strength(mat, 0.28)

    arm.location = Vector((0.0, 0.0, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Pair of beveled hex dumbbells hanging at sides (handles along Y for neutral grip!)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    db_l = build_hex_dumbbell("LungeDB_L", scale=1.00)
    db_r = build_hex_dumbbell("LungeDB_R", scale=1.00)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))

    # Standing tall (F1) -> Crisp dual-90 deg lunge (F25, vertical front shin, back knee hovering 4cm off floor) -> Stand (F49)
    a_start = (0.0, 0.0, -0.015)
    a_mid = (0.0, -0.07, -0.18)
    a_bot = (0.0, -0.11, -0.42)
    _kf_loop_loc(arm, a_start, a_mid, a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (1, 0, 0), (3, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (0, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (0, 0, 0), (-4, 0, 0), (-7, 0, 0))

    # Railroad-track hip-width stance (X = ±0.16m):
    # Front RIGHT leg (-X) steps forward into crisp vertical shin; rear LEFT leg (+X) rolls onto toes!
    _kf_loop_loc(ik["IK_Foot_R"], (-0.16, 0.00, 0.074), (-0.16, -0.38, 0.082), (-0.16, -0.44, 0.074))
    _kf_loop_loc(ik["IK_Foot_L"], (0.16, 0.00, 0.074), (0.16, 0.22, 0.115), (0.16, 0.34, 0.150))

    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 0.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))
    # Rear left foot pitches smoothly onto toes at bottom of lunge
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (0.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (35.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (62.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (35.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (0.0, 0.0, 0.0))

    ik["Pole_Knee_R"].location = Vector((-0.18, -1.05, 0.55))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.18, -0.60, 0.50), (0.18, -0.45, 0.32), (0.18, -0.30, 0.16))

    # Arms hang naturally straight beside hips/outer thighs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"IK_Hand_{side}"],
            (sx * 0.28, -0.02, 0.82),
            (sx * 0.28, -0.09, 0.65),
            (sx * 0.28, -0.13, 0.42),
        )
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.34, 0.26, 1.12),
            (sx * 0.34, 0.19, 0.96),
            (sx * 0.34, 0.15, 0.72),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    setup_camera((2.24, -1.88, 1.26), (0.0, -0.06, 0.86), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "DUMBBELL WALKING LUNGE"}


def build_dumbbell_step_up_exercise(res=640, samples=16, frame_end=48):
    """7. Dumbbell Bench Step-Up: primary quads + glutes, secondary hamstrings + calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.45)

    box_h = 0.44
    build_plyo_box(location=(0.0, -0.44, 0.0), width=0.58, depth=0.52, height=box_h)

    # Start with working LEFT foot planted flat atop plyo box, right foot on floor behind
    a_bot = (0.0, 0.02, -0.04)
    a_top = (0.0, -0.36, box_h - 0.015)
    arm.location = Vector(a_bot)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    db_l = build_hex_dumbbell("StepDB_L", scale=0.98)
    db_r = build_hex_dumbbell("StepDB_R", scale=0.98)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))

    # Body drives smoothly forward & straight up atop the box (F25)
    _kf_loop_loc(arm, a_bot, _lerp3(a_bot, a_top, 0.5), a_top)

    # Athletic ~14 deg forward lean at start over working foot -> tall upright lockout at top!
    _kf_loop_bone_rot(arm, "pelvis", (8, 0, 0), (4, 0, 0), (1, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (4, 0, 0), (2, 0, 0), (0, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (3, 0, 0), (1, 0, 0), (0, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-12, 0, 0), (-6, 0, 0), (0, 0, 0))

    # Working LEFT foot stays glued flat on top of plyo box (Z = 0.44 + 0.074 = 0.514)!
    ik["IK_Foot_L"].location = Vector((0.15, -0.38, box_h + 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 0.0))

    # Trailing RIGHT foot rises from floor to light tap beside left foot on box top
    _kf_loop_loc(ik["IK_Foot_R"], (-0.15, 0.10, 0.085), (-0.15, -0.06, 0.34), (-0.15, -0.36, box_h + 0.082))
    fr_emp, fr_rest = _pin_foot_world_rot(arm, "r", euler_deg=(18.0, 0.0, 0.0))
    _keyframe_foot_rot(fr_emp, fr_rest, 1, (18.0, 0.0, 0.0))
    _keyframe_foot_rot(fr_emp, fr_rest, 13, (12.0, 0.0, 0.0))
    _keyframe_foot_rot(fr_emp, fr_rest, 25, (0.0, 0.0, 0.0))
    _keyframe_foot_rot(fr_emp, fr_rest, 37, (12.0, 0.0, 0.0))
    _keyframe_foot_rot(fr_emp, fr_rest, 49, (18.0, 0.0, 0.0))

    ik["Pole_Knee_L"].location = Vector((0.18, -0.98, 0.96))
    _kf_loop_loc(ik["Pole_Knee_R"], (-0.18, -0.55, 0.55), (-0.18, -0.70, 0.78), (-0.18, -0.95, 0.96))

    # Dumbbells travel vertically alongside outer thighs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"IK_Hand_{side}"],
            (sx * 0.27, -0.06, 0.78),
            (sx * 0.27, -0.22, 1.02),
            (sx * 0.27, -0.36, 1.25),
        )
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.34, 0.22, 1.08),
            (sx * 0.34, 0.06, 1.32),
            (sx * 0.34, -0.08, 1.54),
        )

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.75), (25, 2.15), (37, 1.70), (49, 1.25)])
    smooth_all_actions()

    # Side-3/4 camera with generous vertical headroom for top of box (Z = 2.23m) & zero box occlusion!
    setup_camera((2.75, -1.48, 1.52), (0.0, -0.20, 1.12), lens=42.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "DUMBBELL BENCH STEP-UP"}


def build_bulgarian_split_squat_exercise(res=640, samples=16, frame_end=48):
    """8. Dumbbell Bulgarian Split Squat: primary quads + glutes, secondary hamstrings + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "abs"),
    )
    _set_secondary_strength(mat, 0.28)

    # Standard flat bench placed transversely behind athlete at Y = +0.58m (pad top Z = 0.45m)
    build_flat_bench(location=(0.0, 0.58, 0.0), rot_z=math.pi / 2)

    a_top = (0.0, -0.10, -0.04)
    a_bot = (0.0, -0.06, -0.41)
    arm.location = Vector(a_top)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    db_l = build_hex_dumbbell("BSS_DB_L", scale=0.98)
    db_r = build_hex_dumbbell("BSS_DB_R", scale=0.98)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))

    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (6, 0, 0), (8, 0, 0), (11, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (3, 0, 0), (4, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (2, 0, 0), (3, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-10, 0, 0), (-12, 0, 0), (-15, 0, 0))

    # Front working RIGHT foot (-X) planted flat ahead (vertical shin at bottom!); rear LEFT foot on bench!
    ik["IK_Foot_R"].location = Vector((-0.16, -0.30, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))

    ik["IK_Foot_L"].location = Vector((0.16, 0.45, 0.505))
    # Rear sneaker resting tucked-toes cleanly on horizontal bench pad (Z=0.45)
    _pin_foot_world_rot(arm, "l", euler_deg=(82.0, 0.0, 0.0))

    ik["Pole_Knee_R"].location = Vector((-0.18, -0.98, 0.55))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.18, -0.10, 0.42), (0.18, -0.15, 0.25), (0.18, -0.22, 0.12))

    # Dumbbells drop straight down beside front thigh with generous floor clearance
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"IK_Hand_{side}"],
            (sx * 0.28, -0.15, 0.78),
            (sx * 0.28, -0.14, 0.59),
            (sx * 0.28, -0.13, 0.41),
        )
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.34, 0.16, 1.08),
            (sx * 0.34, 0.17, 0.90),
            (sx * 0.34, 0.18, 0.72),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    setup_camera((2.38, -1.86, 1.32), (0.0, 0.08, 0.84), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "BULGARIAN SPLIT SQUAT"}


def build_hip_abduction_machine_exercise(res=640, samples=16, frame_end=48):
    """9. Seated Hip Abduction Machine: primary glutes, secondary quads."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("quads",),
    )
    _set_secondary_strength(mat, 0.32)

    _, lever_l, lever_r = build_hip_abduction_machine(pivot_y=0.04, pivot_z=0.54)

    # Seated squarely on hip abduction pad with slight athletic forward hinge (exposes glowing glute medius/max!)
    arm.location = Vector((0.0, 0.05, -0.43))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "pelvis", (10, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-12, 0, 0))

    # Hands gripping side handles steadily
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.31, -0.02, 0.52))
    ik["IK_Hand_R"].location = Vector((-0.31, -0.02, 0.52))
    ik["Pole_Elbow_L"].location = Vector((0.40, 0.30, 0.86))
    ik["Pole_Elbow_R"].location = Vector((-0.40, 0.30, 0.86))

    # Parent feet & knee poles directly to the twin pivoting thigh-pad levers!
    ik["IK_Foot_L"].parent = lever_l
    ik["IK_Foot_L"].location = Vector((0.015, -0.42, -0.28))
    ik["Pole_Knee_L"].parent = lever_l
    ik["Pole_Knee_L"].location = Vector((0.02, -0.82, 0.25))

    ik["IK_Foot_R"].parent = lever_r
    ik["IK_Foot_R"].location = Vector((-0.015, -0.42, -0.28))
    ik["Pole_Knee_R"].parent = lever_r
    ik["Pole_Knee_R"].location = Vector((-0.02, -0.82, 0.25))

    # Symmetrical abduction arc: knees open from ~6 deg (F1) out to ~42 deg each side (F25)!
    _kf_loop_rot(lever_l, (0.0, 0.0, 6.0), (0.0, 0.0, 24.0), (0.0, 0.0, 42.0))
    _kf_loop_rot(lever_r, (0.0, 0.0, -6.0), (0.0, 0.0, -24.0), (0.0, 0.0, -42.0))

    # Foot yaw follows each lever smoothly on footrest pegs
    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 6.0))
    fr_emp, fr_rest = _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -6.0))
    for emp, rmat, sgn in ((fl_emp, fl_rest, 1.0), (fr_emp, fr_rest, -1.0)):
        _keyframe_foot_rot(emp, rmat, 1, (0.0, 0.0, sgn * 6.0))
        _keyframe_foot_rot(emp, rmat, 13, (0.0, 0.0, sgn * 24.0))
        _keyframe_foot_rot(emp, rmat, 25, (0.0, 0.0, sgn * 42.0))
        _keyframe_foot_rot(emp, rmat, 37, (0.0, 0.0, sgn * 24.0))
        _keyframe_foot_rot(emp, rmat, 49, (0.0, 0.0, sgn * 6.0))

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.75), (25, 2.35), (37, 1.75), (49, 1.25)])
    smooth_all_actions()

    # Side-elevated 3/4 showcasing BOTH the wide abduction arc AND glowing cyan outer glutes!
    setup_camera((2.18, -0.45, 1.54), (-0.05, -0.06, 0.64), lens=45.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "HIP ABDUCTION MACHINE"}


def build_barbell_hip_thrust_exercise(res=640, samples=16, frame_end=48):
    """10. Barbell Glute Hip Thrust: primary glutes, secondary hamstrings + quads + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("hamstrings", "quads", "abs"),
    )
    _set_secondary_strength(mat, 0.35)

    # Anchored flat weight bench placed transversely at Y = +0.44m (front edge at Y = +0.29m, top Z = 0.45m)
    build_flat_bench(location=(0.0, 0.44, 0.0), rot_z=math.pi / 2)

    # Rigid torso hinges around lower scapular pivot (spine_03 at z_local = 1.28 -> pinned near (0, +0.28, 0.51)):
    # F1 (bottom hinge, 46 deg from vertical), F13 (mid, 67 deg), F25 (horizontal tabletop, 88 deg!)
    def _arm_pose_for_deg(deg):
        rad = math.radians(deg)
        py_piv, pz_piv = 0.28, 0.505
        z_local = 1.28
        return (0.0, py_piv - z_local * math.sin(rad), pz_piv - z_local * math.cos(rad))

    a_bot = _arm_pose_for_deg(46.0)
    a_mid = _arm_pose_for_deg(67.0)
    a_top = _arm_pose_for_deg(88.0)

    arm.location = Vector(a_top)
    arm.rotation_euler = Euler((-math.radians(88.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    _kf_loop_loc(arm, a_bot, a_mid, a_top)
    _kf_loop_rot(arm, (-46.0, 0.0, 0.0), (-67.0, 0.0, 0.0), (-88.0, 0.0, 0.0))

    # Chin gently tucked looking forward throughout (never throwing head back over bench!)
    _kf_loop_bone_rot(arm, "neck_01", (24, 0, 0), (26, 0, 0), (30, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))

    # Feet planted flat shoulder-width so shins are strictly vertical (~90 deg knees) at top tabletop!
    ik["IK_Foot_L"].location = Vector((0.19, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.19, -0.46, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 6.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -6.0))

    ik["Pole_Knee_L"].location = Vector((0.22, -0.50, 1.25))
    ik["Pole_Knee_R"].location = Vector((-0.22, -0.50, 1.25))

    # Padded Olympic barbell resting squarely across hip crease (compact bumper plates keep glutes clearly visible!)
    bar_ctrl = create_empty("HipThrustBarCtrl", (0.0, -0.04, 0.61))
    build_olympic_barbell(
        "HipThrustBarbell", shaft_len=1.34, sleeve_len=0.30, plate_count=1,
        plate_radius=0.180, with_hip_pad=True, parent=bar_ctrl,
    )
    _kf_loop_loc(bar_ctrl, (0.0, 0.02, 0.40), (0.0, -0.01, 0.51), (0.0, -0.04, 0.61))

    # Hands locked cleanly on bar outside hip pad
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.34, 0.0, 0.0))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.34, 0.0, 0.0))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.44, 0.25, 0.42),
            (sx * 0.44, 0.22, 0.44),
            (sx * 0.44, 0.20, 0.46),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
    smooth_all_actions()

    # Side-3/4 angle showcasing bench shoulder pivot, vertical shins, tabletop lockout & glowing glutes!
    setup_camera((2.24, -0.58, 0.96), (0.0, -0.02, 0.46), lens=46.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "BARBELL HIP THRUST"}


def build_cable_glute_kickback_exercise(res=640, samples=16, frame_end=48):
    """11. Standing Cable Glute Kickback: primary glutes, secondary hamstrings + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("hamstrings", "abs"),
    )
    _set_secondary_strength(mat, 0.35)

    _, pulley_anchor = build_low_cable_tower(location=(0.0, -0.82, 0.0))

    # Standing facing cable tower, slight 20-deg forward torso hinge
    arm.location = Vector((0.0, 0.14, -0.025))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "pelvis", (11, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-15, 0, 0))

    # Both hands snapped squarely onto front chrome stabilization grab bar (Y = -0.66, Z = 1.15)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.20, -0.65, 1.15))
    ik["IK_Hand_R"].location = Vector((-0.20, -0.65, 1.15))
    ik["Pole_Elbow_L"].location = Vector((0.36, -0.20, 0.92))
    ik["Pole_Elbow_R"].location = Vector((-0.36, -0.20, 0.92))

    # Standing RIGHT foot (-X) planted solidly flat on floor with soft knee
    ik["IK_Foot_R"].location = Vector((-0.14, 0.16, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.48, 0.50))

    # Working LEFT foot (+X) wears Velcro ankle strap clipped to taut low cable!
    _, cable_cuff_anchor = build_ankle_cuff(ik["IK_Foot_L"], local_offset=(0.0, 0.0, 0.04))
    mats = get_gym_materials()
    create_dynamic_segment("KickbackCableLine", pulley_anchor, cable_cuff_anchor, 0.0045, mats["cable"])

    # Sweep working left leg smoothly backward into ~38 deg hip extension with soft ~164 deg knee
    _kf_loop_loc(ik["IK_Foot_L"], (0.14, 0.02, 0.115), (0.14, 0.40, 0.17), (0.14, 0.72, 0.29))
    ik["Pole_Knee_L"].location = Vector((0.16, -0.45, 0.52))

    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (0.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (22.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (36.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (22.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (0.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
    smooth_all_actions()

    # Side-rear 3/4 with clean headroom + full extended kicking foot + low cable tower!
    setup_camera((2.46, 0.80, 1.24), (0.0, -0.02, 0.92), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": [1, 25], "label": "CABLE GLUTE KICKBACK"}


SLICE_EXERCISES = {
    "leg-press-machine": build_leg_press_machine_exercise,
    "seated-leg-extension": build_seated_leg_extension_exercise,
    "dumbbell-goblet-squat": build_dumbbell_goblet_squat_exercise,
    "hack-squat-machine": build_hack_squat_machine_exercise,
    "smith-machine-squat": build_smith_machine_squat_exercise,
    "dumbbell-walking-lunge": build_dumbbell_walking_lunge_exercise,
    "dumbbell-step-up": build_dumbbell_step_up_exercise,
    "bulgarian-split-squat": build_bulgarian_split_squat_exercise,
    "hip-abduction-machine": build_hip_abduction_machine_exercise,
    "barbell-hip-thrust": build_barbell_hip_thrust_exercise,
    "cable-glute-kickback": build_cable_glute_kickback_exercise,
}


# ---------------------------------------------------------------------------
# QA Sheet Stitching, Encoding & Manifest Verification (Host Python via PIL/ffmpeg)
# ---------------------------------------------------------------------------

def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ffprobe_verify(mp4_path):
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name:format=duration",
        "-of", "json",
        mp4_path,
    ]
    out = subprocess.check_output(cmd, text=True)
    info = json.loads(out)
    stream = info["streams"][0]
    dur_s = float(info["format"]["duration"])
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "codec": stream.get("codec_name", ""),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "durationMs": int(round(dur_s * 1000)),
    }


def _make_qa_grid(rows, output_path, title="QUADS & GLUTES — QA CONTACT SHEET", cell_size=320):
    """Build a crisp 2-column-per-exercise labeled QA grid (4 exercise pairs per row -> compact readable sheet).
    rows: list of (ex_id, label, frame_a_path, frame_a_num, frame_b_path, frame_b_num)
    """
    from PIL import Image, ImageDraw, ImageFont

    def load_font(size, bold=True):
        cands = (
            ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
            if bold
            else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        )
        for p in cands:
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()

    # Lay out 3 exercises per row (each exercise has 2 frames side-by-side -> 6 frames wide)
    cols_per_row = 3
    n_rows = math.ceil(len(rows) / cols_per_row)
    inner_gap = 6
    card_pad = 14
    card_w = cell_size * 2 + inner_gap
    card_header_h = 30
    card_h = card_header_h + cell_size
    header_h = 56

    total_w = card_pad + cols_per_row * (card_w + card_pad)
    total_h = header_h + card_pad + n_rows * (card_h + card_pad)

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(22, bold=True)
    f_card = load_font(14, bold=True)
    f_badge = load_font(12, bold=True)

    draw.rectangle([card_pad, 14, card_pad + 5, 42], fill=(0, 229, 255))
    draw.text((card_pad + 16, 16), title, fill=(242, 246, 255), font=f_title)

    for idx, (ex_id, label, pa, fa, pb, fb) in enumerate(rows):
        r = idx // cols_per_row
        c = idx % cols_per_row
        cx = card_pad + c * (card_w + card_pad)
        cy = header_h + card_pad + r * (card_h + card_pad)

        draw.rounded_rectangle(
            [cx - 2, cy - 2, cx + card_w + 2, cy + card_h + 2],
            radius=8, fill=(14, 18, 26), outline=(36, 46, 64), width=1,
        )
        draw.text((cx + 8, cy + 7), f"{idx + 1}. {label}  ({ex_id})", fill=(235, 242, 255), font=f_card)

        for fi, (fpath, fnum, tag) in enumerate(((pa, fa, "START"), (pb, fb, "PEAK"))):
            fx = cx + fi * (cell_size + inner_gap)
            fy = cy + card_header_h
            if os.path.exists(fpath):
                im = Image.open(fpath).convert("RGB").resize((cell_size, cell_size), Image.Resampling.LANCZOS)
                canvas.paste(im, (fx, fy))
            draw.rectangle([fx + 4, fy + 4, fx + 92, fy + 22], fill=(8, 11, 16))
            draw.text((fx + 8, fy + 6), f"{tag} F{fnum:02d}", fill=(0, 229, 255), font=f_badge)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


# ---------------------------------------------------------------------------
# Blender Worker Entrypoint
# ---------------------------------------------------------------------------

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True, choices=["preflight", "full", "finalize"])
    p.add_argument("--exercises", default="", help="Comma-separated subset of exercise IDs (default: all 11)")
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    return p.parse_args(argv)


def _render_preflight(ex_ids):
    pre_dir = "/tmp/preflight_qg_frames"
    os.makedirs(pre_dir, exist_ok=True)
    t_all = time.time()
    for ex_id in ex_ids:
        t0 = time.time()
        scene, meta = SLICE_EXERCISES[ex_id](res=320, samples=8, frame_end=48)
        for fnum in meta["qa_frames"]:
            scene.frame_set(fnum)
            fpath = os.path.join(pre_dir, f"{ex_id}_f{fnum:02d}.png")
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s", flush=True)
    print(f"PREFLIGHT_BATCH_DONE ({len(ex_ids)} exercises): {time.time() - t_all:.2f}s", flush=True)


def _render_full(ex_ids, res=640, samples=16, frames=48):
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    qa_cache = "/tmp/full_qg_qa_frames"
    os.makedirs(qa_cache, exist_ok=True)

    t_all = time.time()
    for ex_id in ex_ids:
        t0 = time.time()
        seq_dir = f"/tmp/render_seq_qg_{ex_id}"
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene, meta = SLICE_EXERCISES[ex_id](res=res, samples=samples, frame_end=frames)
        scene.frame_start = 1
        scene.frame_end = frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        # Cache QA frames (start + peak)
        for fnum in meta["qa_frames"]:
            src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
            dst = os.path.join(qa_cache, f"{ex_id}_f{fnum:02d}.png")
            shutil.copy2(src, dst)

        # Encode H.264 MP4 (2.00s seamless loop @ 24fps)
        mp4_dst = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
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

        # Export 640x640 WebP q=82 peak contraction hero thumbnail via ffmpeg/PIL
        hero_src = os.path.join(seq_dir, f"frame_{meta['hero_frame']:04d}.png")
        thumb_dst = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "python3", "-c",
                f"from PIL import Image; Image.open({hero_src!r}).convert('RGB').save({thumb_dst!r}, 'WEBP', quality=82, method=6)",
            ],
            check=True,
        )

        shutil.rmtree(seq_dir, ignore_errors=True)
        print(
            f"FULL_DONE {ex_id}: render={dt_render:.2f}s, mp4={os.path.getsize(mp4_dst)}B, webp={os.path.getsize(thumb_dst)}B",
            flush=True,
        )
    print(f"FULL_BATCH_DONE ({len(ex_ids)} exercises): {time.time() - t_all:.2f}s", flush=True)


def _finalize_sheet_and_manifest(use_preflight=False):
    """Run via system python3 (has PIL + ffprobe) to stitch QA grid and build verified manifest."""
    labels = {
        "leg-press-machine": ("45-DEGREE LEG PRESS", [1, 25]),
        "seated-leg-extension": ("SEATED LEG EXTENSION", [1, 25]),
        "dumbbell-goblet-squat": ("DUMBBELL GOBLET SQUAT", [1, 25]),
        "hack-squat-machine": ("HACK SQUAT MACHINE", [1, 25]),
        "smith-machine-squat": ("SMITH MACHINE SQUAT", [1, 25]),
        "dumbbell-walking-lunge": ("DUMBBELL WALKING LUNGE", [1, 25]),
        "dumbbell-step-up": ("DUMBBELL BENCH STEP-UP", [1, 25]),
        "bulgarian-split-squat": ("BULGARIAN SPLIT SQUAT", [1, 25]),
        "hip-abduction-machine": ("HIP ABDUCTION MACHINE", [1, 25]),
        "barbell-hip-thrust": ("BARBELL HIP THRUST", [1, 25]),
        "cable-glute-kickback": ("CABLE GLUTE KICKBACK", [1, 25]),
    }

    if use_preflight:
        pre_dir = "/tmp/preflight_qg_frames"
        rows = []
        for ex_id in SLICE_ORDER:
            lbl, (fa, fb) = labels[ex_id]
            rows.append((
                ex_id, lbl,
                os.path.join(pre_dir, f"{ex_id}_f{fa:02d}.png"), fa,
                os.path.join(pre_dir, f"{ex_id}_f{fb:02d}.png"), fb,
            ))
        _make_qa_grid(rows, PREFLIGHT_SHEET_PATH, title="QUADS & GLUTES — PRE-FLIGHT QA (320px @ 8spp)", cell_size=320)
        return

    # Extract start & peak frames from final MP4s if not cached so finalize always reflects exact shipped MP4s!
    qa_cache = "/tmp/full_qg_qa_frames"
    os.makedirs(qa_cache, exist_ok=True)
    rows = []
    manifest = []
    for ex_id in SLICE_ORDER:
        lbl, (fa, fb) = labels[ex_id]
        mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")

        probe = _ffprobe_verify(mp4_path)
        assert probe["width"] == 640 and probe["height"] == 640, f"Bad dims for {ex_id}: {probe}"
        assert probe["durationMs"] == 2000, f"Bad duration for {ex_id}: {probe}"

        # Ensure QA frames exist (extract directly from mp4 if missing)
        pa = os.path.join(qa_cache, f"{ex_id}_f{fa:02d}.png")
        pb = os.path.join(qa_cache, f"{ex_id}_f{fb:02d}.png")
        for fnum, p_out in ((fa, pa), (fb, pb)):
            if not os.path.exists(p_out):
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", mp4_path,
                        "-vf", f"select=eq(n\\,{fnum - 1})",
                        "-vframes", "1", p_out,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

        rows.append((ex_id, lbl, pa, fa, pb, fb))
        manifest.append({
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

    _make_qa_grid(rows, QA_SHEET_PATH, title="QUADS & GLUTES — FINAL STUDIO QA SHEET (640px • 48f @ 24fps)", cell_size=320)
    with open(MANIFEST_PATH, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"MANIFEST_SAVED {MANIFEST_PATH} ({len(manifest)} exercises verified)")


def main():
    args = parse_args()
    ex_ids = [x.strip() for x in args.exercises.split(",") if x.strip()] if args.exercises else list(SLICE_ORDER)
    if args.mode == "preflight":
        _render_preflight(ex_ids)
        subprocess.run(
            ["python3", os.path.abspath(__file__), "--", "--mode", "finalize", "--exercises", "PREFLIGHT"],
            check=True,
        )
    elif args.mode == "full":
        _render_full(ex_ids, res=args.res, samples=args.samples, frames=args.frames)
        if not args.exercises:
            subprocess.run(
                ["python3", os.path.abspath(__file__), "--", "--mode", "finalize"],
                check=True,
            )
    elif args.mode == "finalize":
        _finalize_sheet_and_manifest(use_preflight=(args.exercises == "PREFLIGHT"))


if __name__ == "__main__":
    # When invoked with system python3 for --mode finalize, avoid importing bpy at module top?
    main()
