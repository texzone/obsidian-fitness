import os
import sys
import json
import math
import time
import shutil
import hashlib
import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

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
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_quads_glutes_v2a.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_quads_glutes_v2a.png"
MANIFEST_PATH = os.path.join(SLICE_DIR, "quads_glutes_v2a_manifest.json")

CONTACT_FRAMES = [1, 13, 25, 37]

SLICE_ORDER = [
    "barbell-back-squat",
    "barbell-front-squat",
    "pendulum-squat-machine",
    "v-squat-machine",
    "horizontal-leg-press-machine",
    "single-leg-leg-press",
    "single-leg-leg-extension",
    "heel-elevated-dumbbell-squat",
    "dumbbell-sumo-squat",
]

LABELS = {
    "barbell-back-squat": "BARBELL BACK SQUAT",
    "barbell-front-squat": "BARBELL FRONT SQUAT",
    "pendulum-squat-machine": "PENDULUM SQUAT MACHINE",
    "v-squat-machine": "V-SQUAT MACHINE",
    "horizontal-leg-press-machine": "HORIZONTAL SEATED LEG PRESS",
    "single-leg-leg-press": "SINGLE-LEG 45° LEG PRESS",
    "single-leg-leg-extension": "SINGLE-LEG LEG EXTENSION",
    "heel-elevated-dumbbell-squat": "HEEL-ELEVATED DB SQUAT",
    "dumbbell-sumo-squat": "DUMBBELL SUMO SQUAT",
}


# ---------------------------------------------------------------------------
# Rig & Animation Helpers
# ---------------------------------------------------------------------------

def _in_blender():
    return bpy is not None


def _init_limb_poles(arm):
    for bname in ("calf_l", "calf_r", "lowerarm_l", "lowerarm_r"):
        set_pole_angle(arm, bname, -90.0)


def _set_secondary_strength(mat, value):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = value


def _pin_foot_world_rot(arm, side, euler_deg=(0.0, 0.0, 0.0), parent=None):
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


def _keyframe_bar_tracking_bone(scene, arm, bone_name, bar_ctrl, world_offset, sample_frames=(1, 7, 13, 19, 25, 31, 37, 43, 49)):
    """Keep a horizontal bar glued strictly to a torso bone (e.g., upper traps or front delts) across all keyframes."""
    smooth_all_actions()
    off = Vector(world_offset)
    for f in sample_frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        pb = arm.pose.bones[bone_name]
        wpos = arm.matrix_world @ pb.head
        keyframe_obj_loc(bar_ctrl, f, tuple(wpos + off))


# ---------------------------------------------------------------------------
# Custom Commercial Gym Equipment Props
# ---------------------------------------------------------------------------

def build_olympic_barbell(
    name="OlympicBarbell",
    shaft_len=1.34,
    sleeve_len=0.34,
    plate_count=2,
    plate_radius=0.215,
    parent=None,
):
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

        plate_thick = 0.044
        for pi in range(plate_count):
            px = sx * (shaft_len * 0.5 + 0.034 + plate_thick * 0.5 + pi * (plate_thick + 0.006))
            _add_cyl(
                f"{name}_Plate_{sx}_{pi}", (px, 0.0, 0.0), plate_radius, plate_thick, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=root,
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
    return root


def build_power_rack(location=(0.0, 0.24, 0.0), safety_z=0.66, jhook_z=1.38):
    """Commercial half-rack / open-front power rack with J-hooks & forward spotter arms (unobstructed 3/4 view)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("PowerRackRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    half_x = 0.62
    y_main = 0.00
    y_rear = 0.56
    post_h = 2.18

    for sx in (-1, 1):
        # Heavy base rails extending forward under athlete & rearward to stability posts
        _add_beveled_box(f"PR_Base_{sx}", (sx * half_x, 0.02, 0.035), (0.080, 1.32, 0.070), mats["steel"], parent=root)
        # Main front uprights (at Y = y_main, cleanly behind athlete's stepped-out squat position!)
        _add_beveled_box(f"PR_PostF_{sx}", (sx * half_x, y_main, post_h * 0.5 + 0.03), (0.072, 0.072, post_h), mats["steel"], parent=root)
        # Rear storage/stability uprights
        _add_beveled_box(f"PR_PostR_{sx}", (sx * half_x, y_rear, post_h * 0.5 + 0.03), (0.068, 0.068, post_h), mats["steel"], parent=root)
        # Side upper tie beams
        _add_beveled_box(f"PR_TopSide_{sx}", (sx * half_x, y_rear * 0.5, post_h), (0.068, y_rear + 0.08, 0.068), mats["steel"], parent=root)
        # Forward-cantilevered commercial safety spotter arms extending under barbell path!
        _add_beveled_box(f"PR_SafetyArm_{sx}", (sx * half_x, -0.34, safety_z), (0.058, 0.66, 0.062), mats["steel"], parent=root)
        _add_beveled_box(f"PR_SafetyPad_{sx}", (sx * half_x, -0.34, safety_z + 0.034), (0.060, 0.60, 0.014), mats["rubber"], parent=root)
        _add_beveled_box(f"PR_SafetyPin_{sx}", (sx * half_x, y_main - 0.044, safety_z), (0.036, 0.016, 0.028), mats["accent"], parent=root)
        # Commercial J-hooks on main uprights facing athlete (-Y)
        _add_beveled_box(f"PR_JHook_{sx}", (sx * half_x, y_main - 0.068, jhook_z), (0.058, 0.095, 0.092), mats["steel"], parent=root)
        _add_beveled_box(f"PR_JHookLip_{sx}", (sx * half_x, y_main - 0.108, jhook_z + 0.036), (0.058, 0.022, 0.055), mats["rubber"], parent=root)

    # Top rear crossbar + front chrome pull-up bar + bottom rear tie bar
    _add_beveled_box("PR_TopRear", (0.0, y_rear, post_h), (half_x * 2 + 0.08, 0.072, 0.072), mats["steel"], parent=root)
    _add_beveled_box("PR_LowRear", (0.0, y_rear, 0.08), (half_x * 2 + 0.08, 0.070, 0.070), mats["steel"], parent=root)
    _add_cyl(
        "PR_PullupBar", (0.0, y_main, post_h - 0.02), 0.016, half_x * 2 - 0.04,
        mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
    )
    return root


def build_pendulum_squat_machine():
    """Commercial plate-loaded pendulum squat machine with front-overhead pivoting swing arm.
    Returns (root, pendulum_ctrl) pivoted at (0.0, -0.60, 1.72).
    """
    mats = get_gym_materials()
    root = bpy.data.objects.new("PendulumRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy rectangular floor base frame
    for sx in (-1, 1):
        _add_beveled_box(f"PS_BaseRail_{sx}", (sx * 0.46, 0.04, 0.035), (0.078, 1.88, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"PS_CapF_{sx}", (sx * 0.46, -0.88, 0.026), (0.096, 0.10, 0.052), mats["rubber"], parent=root)
        _add_beveled_box(f"PS_CapR_{sx}", (sx * 0.46, 0.96, 0.026), (0.096, 0.10, 0.052), mats["rubber"], parent=root)
    _add_beveled_box("PS_CrossF", (0.0, -0.80, 0.035), (1.00, 0.078, 0.070), mats["steel"], parent=root)
    _add_beveled_box("PS_CrossM", (0.0, 0.06, 0.035), (1.00, 0.078, 0.070), mats["steel"], parent=root)
    _add_beveled_box("PS_CrossR", (0.0, 0.88, 0.035), (1.00, 0.078, 0.070), mats["steel"], parent=root)

    # Tall front-overhead A-frame stanchion supporting main pendulum pivot at (0, -0.60, 1.72)
    pivot_loc = (0.0, -0.60, 1.72)
    for sx in (-1, 1):
        _add_beveled_box(
            f"PS_TowerFront_{sx}", (sx * 0.46, -0.66, 0.88), (0.074, 0.080, 1.74),
            mats["steel"], rot=(math.radians(-4), 0, 0), parent=root,
        )
        # Forward-angled gusset strut (clear of athlete's glowing quads & knees!)
        _add_beveled_box(
            f"PS_TowerBrace_{sx}", (sx * 0.46, -0.80, 0.54), (0.058, 0.062, 1.12),
            mats["steel"], rot=(math.radians(-18), 0, 0), parent=root,
        )
        _add_cyl(
            f"PS_PivotDrum_{sx}", (sx * 0.46, pivot_loc[1], pivot_loc[2]), 0.074, 0.090,
            mats["steel"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=root,
        )
        _add_cyl(
            f"PS_PivotAccent_{sx}", (sx * 0.508, pivot_loc[1], pivot_loc[2]), 0.030, 0.012,
            mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
        )
    _add_cyl(
        "PS_PivotAxle", (0.0, pivot_loc[1], pivot_loc[2]), 0.026, 1.00,
        mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
    )

    # Large wide angled footplate (-32 deg around X so top +Z normal faces (+Y, +Z) toward athlete!)
    _add_beveled_box(
        "PS_Footplate", (0.0, -0.30, 0.24), (0.76, 0.62, 0.052),
        mats["steel"], bevel_width=0.010, rot=(math.radians(-32), 0, 0), parent=root,
    )
    _add_beveled_box(
        "PS_FootplateGrip", (0.0, -0.285, 0.264), (0.70, 0.56, 0.014),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-32), 0, 0), parent=root,
    )
    _add_beveled_box("PS_FootSupport", (0.0, -0.34, 0.13), (0.60, 0.34, 0.18), mats["steel"], parent=root)

    # Rear safety bumper column
    _add_beveled_box("PS_BottomStop", (0.0, 0.74, 0.26), (0.34, 0.09, 0.42), mats["steel"], parent=root)
    _add_beveled_box("PS_StopBumper", (0.0, 0.74, 0.48), (0.32, 0.08, 0.05), mats["rubber"], parent=root)

    # Overhead pivoting pendulum swing arm + carriage
    pendulum_ctrl = create_empty("PS_PendulumCtrl", pivot_loc)

    # Twin heavy angled boom arms sweeping REARWARD & DOWNWARD from pivot (0,0,0) to carriage at (0, +0.92, -0.56)
    for sx in (-1, 1):
        _add_beveled_box(
            f"PS_SwingArm_{sx}", (sx * 0.40, 0.48, -0.26), (0.064, 1.12, 0.074),
            mats["steel"], rot=(math.radians(-28), 0, 0), parent=pendulum_ctrl,
        )
        # Compact forward counterbalance arm extending past front pivot (stays cleanly inside frame!)
        _add_beveled_box(
            f"PS_CounterArm_{sx}", (sx * 0.40, -0.15, 0.05), (0.050, 0.30, 0.052),
            mats["steel"], rot=(math.radians(-20), 0, 0), parent=pendulum_ctrl,
        )

    _add_cyl(
        "PS_CounterBar", (0.0, -0.27, 0.09), 0.020, 0.86,
        mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pendulum_ctrl,
    )
    for sx in (-1, 1):
        _add_cyl(
            f"PS_CounterPlate_{sx}", (sx * 0.28, -0.27, 0.09), 0.095, 0.034,
            mats["rubber"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=pendulum_ctrl,
        )

    # Carriage chassis & backrest pad at local (0, +0.92, -0.60), tilted -22 deg
    pad_tilt = math.radians(-22)
    _add_beveled_box(
        "PS_CarriageFrame", (0.0, 1.00, -0.64), (0.80, 0.085, 0.72),
        mats["steel"], rot=(pad_tilt, 0, 0), parent=pendulum_ctrl,
    )
    _add_beveled_box(
        "PS_BackPad", (0.0, 0.91, -0.60), (0.36, 0.080, 0.84),
        mats["leather"], bevel_width=0.018, segments=4, rot=(pad_tilt, 0, 0), parent=pendulum_ctrl,
    )
    # Shoulder yoke pads positioned cleanly ABOVE athlete's upper traps + side chrome handles + weight horns
    for sx in (-1, 1):
        _add_beveled_box(
            f"PS_ShoulderPad_{sx}", (sx * 0.21, 0.94, -0.18), (0.105, 0.22, 0.074),
            mats["leather"], bevel_width=0.020, segments=4, rot=(pad_tilt, 0, 0), parent=pendulum_ctrl,
        )
        _add_cyl(
            f"PS_Handle_{sx}", (sx * 0.29, 0.76, -0.24), 0.016, 0.22,
            mats["chrome"], verts=20, rot=(pad_tilt, 0, 0), bevel_width=0.003, parent=pendulum_ctrl,
        )
        _add_cyl(
            f"PS_LoadHorn_{sx}", (sx * 0.52, 1.12, -0.64), 0.022, 0.32,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pendulum_ctrl,
        )
        for pi in range(2):
            px = sx * (0.47 + pi * 0.052)
            _add_cyl(
                f"PS_Plate_{sx}_{pi}", (px, 1.12, -0.64), 0.185, 0.042,
                mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=pendulum_ctrl,
            )
            _add_cyl(
                f"PS_PlateHub_{sx}_{pi}", (px, 1.12, -0.64), 0.048, 0.046,
                mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=pendulum_ctrl,
            )

    return root, pendulum_ctrl


def build_v_squat_machine():
    """Commercial plate-loaded V-Squat / Power Squat machine with low-front fulcrum lever arm.
    Returns (root, lever_ctrl) pivoted at front fulcrum (0.0, -0.86, 0.62).
    """
    mats = get_gym_materials()
    root = bpy.data.objects.new("VSquatRoot", None)
    bpy.context.scene.collection.objects.link(root)

    for sx in (-1, 1):
        _add_beveled_box(f"VS_BaseRail_{sx}", (sx * 0.44, -0.10, 0.035), (0.078, 1.76, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"VS_CapF_{sx}", (sx * 0.44, -0.96, 0.026), (0.096, 0.10, 0.052), mats["rubber"], parent=root)
        _add_beveled_box(f"VS_CapR_{sx}", (sx * 0.44, 0.76, 0.026), (0.096, 0.10, 0.052), mats["rubber"], parent=root)
    _add_beveled_box("VS_CrossF", (0.0, -0.88, 0.035), (0.96, 0.078, 0.070), mats["steel"], parent=root)
    _add_beveled_box("VS_CrossM", (0.0, -0.16, 0.035), (0.96, 0.078, 0.070), mats["steel"], parent=root)
    _add_beveled_box("VS_CrossR", (0.0, 0.68, 0.035), (0.96, 0.078, 0.070), mats["steel"], parent=root)

    pivot_loc = (0.0, -0.86, 0.62)
    for sx in (-1, 1):
        _add_beveled_box(f"VS_FrontPost_{sx}", (sx * 0.44, -0.86, 0.34), (0.076, 0.080, 0.62), mats["steel"], parent=root)
        _add_beveled_box(
            f"VS_FrontGusset_{sx}", (sx * 0.44, -0.68, 0.24), (0.056, 0.42, 0.060),
            mats["steel"], rot=(math.radians(46), 0, 0), parent=root,
        )
        _add_cyl(
            f"VS_PivotDrum_{sx}", (sx * 0.44, pivot_loc[1], pivot_loc[2]), 0.068, 0.088,
            mats["steel"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=root,
        )
        _add_cyl(
            f"VS_PivotAccent_{sx}", (sx * 0.488, pivot_loc[1], pivot_loc[2]), 0.028, 0.012,
            mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
        )
    _add_cyl(
        "VS_PivotAxle", (0.0, pivot_loc[1], pivot_loc[2]), 0.026, 0.96,
        mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
    )

    # Large angled footplate platform (-24 deg around X so top +Z normal faces (+Y, +Z) toward athlete!)
    _add_beveled_box(
        "VS_Footplate", (0.0, -0.20, 0.20), (0.80, 0.64, 0.052),
        mats["steel"], bevel_width=0.010, rot=(math.radians(-24), 0, 0), parent=root,
    )
    _add_beveled_box(
        "VS_FootplateGrip", (0.0, -0.188, 0.226), (0.74, 0.58, 0.014),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-24), 0, 0), parent=root,
    )
    _add_beveled_box("VS_FootSupport", (0.0, -0.22, 0.10), (0.64, 0.42, 0.14), mats["steel"], parent=root)

    for sx in (-1, 1):
        _add_beveled_box(f"VS_RearStopPost_{sx}", (sx * 0.44, 0.64, 0.40), (0.068, 0.068, 0.74), mats["steel"], parent=root)
        _add_beveled_box(f"VS_RearStopPad_{sx}", (sx * 0.44, 0.64, 0.78), (0.072, 0.090, 0.044), mats["rubber"], parent=root)

    lever_ctrl = create_empty("VS_LeverCtrl", pivot_loc)

    for sx in (-1, 1):
        _add_beveled_box(
            f"VS_MainBeam_{sx}", (sx * 0.44, 0.60, 0.26), (0.068, 1.38, 0.076),
            mats["steel"], rot=(math.radians(22), 0, 0), parent=lever_ctrl,
        )
        _add_beveled_box(
            f"VS_UpperStrut_{sx}", (sx * 0.36, 0.98, 0.72), (0.056, 0.56, 0.056),
            mats["steel"], rot=(math.radians(46), 0, 0), parent=lever_ctrl,
        )

    pad_tilt = math.radians(-22)
    _add_beveled_box(
        "VS_CarriageBack", (0.0, 1.24, 0.60), (0.86, 0.080, 0.72),
        mats["steel"], rot=(pad_tilt, 0, 0), parent=lever_ctrl,
    )
    _add_beveled_box(
        "VS_BackPad", (0.0, 1.15, 0.64), (0.36, 0.080, 0.82),
        mats["leather"], bevel_width=0.018, segments=4, rot=(pad_tilt, 0, 0), parent=lever_ctrl,
    )
    for sx in (-1, 1):
        # Shoulder yoke pads positioned cleanly ABOVE upper traps (clear of chest/neck!)
        _add_beveled_box(
            f"VS_ShoulderPad_{sx}", (sx * 0.21, 1.18, 1.06), (0.105, 0.22, 0.074),
            mats["leather"], bevel_width=0.020, segments=4, rot=(pad_tilt, 0, 0), parent=lever_ctrl,
        )
        _add_cyl(
            f"VS_Handle_{sx}", (sx * 0.29, 0.93, 0.90), 0.017, 0.26,
            mats["chrome"], verts=20, rot=(pad_tilt, 0, 0), bevel_width=0.003, parent=lever_ctrl,
        )
        _add_cyl(
            f"VS_PlateHorn_{sx}", (sx * 0.56, 1.28, 0.56), 0.022, 0.32,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_ctrl,
        )
        for pi in range(2):
            px = sx * (0.50 + pi * 0.052)
            _add_cyl(
                f"VS_Plate_{sx}_{pi}", (px, 1.28, 0.56), 0.185, 0.042,
                mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=lever_ctrl,
            )
            _add_cyl(
                f"VS_PlateHub_{sx}_{pi}", (px, 1.28, 0.56), 0.048, 0.046,
                mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=lever_ctrl,
            )

    return root, lever_ctrl


def build_horizontal_leg_press_machine():
    """Commercial selectorized horizontal seated leg press with sliding seat carriage & pin-loaded stack.
    Returns (root, seat_ctrl, stack_lift_ctrl).
    """
    mats = get_gym_materials()
    root = bpy.data.objects.new("HorizLegPressRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Long low-profile horizontal rail base frame along Y (-0.82 to +0.96)
    for sx in (-1, 1):
        _add_beveled_box(f"HLP_BaseRail_{sx}", (sx * 0.30, 0.07, 0.035), (0.072, 1.82, 0.070), mats["steel"], parent=root)
        _add_cyl(
            f"HLP_SlideRod_{sx}", (sx * 0.20, 0.16, 0.22), 0.018, 1.48,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root,
        )
    _add_beveled_box("HLP_CrossF", (0.0, -0.78, 0.035), (0.72, 0.076, 0.070), mats["steel"], parent=root)
    _add_beveled_box("HLP_CrossR", (0.0, 0.92, 0.035), (0.72, 0.076, 0.070), mats["steel"], parent=root)
    _add_beveled_box("HLP_RailEndR", (0.0, 0.90, 0.14), (0.56, 0.070, 0.22), mats["steel"], parent=root)

    # Fixed vertical commercial footplate at front (Y = -0.72, Z = 0.22..0.88, tilted -6 deg for ergonomic ankle angle)
    for sx in (-1, 1):
        _add_beveled_box(f"HLP_PlatePost_{sx}", (sx * 0.24, -0.76, 0.44), (0.072, 0.076, 0.80), mats["steel"], parent=root)
    _add_beveled_box(
        "HLP_Footplate", (0.0, -0.70, 0.56), (0.64, 0.050, 0.58),
        mats["steel"], bevel_width=0.010, rot=(math.radians(-6), 0, 0), parent=root,
    )
    _add_beveled_box(
        "HLP_FootplateGrip", (0.0, -0.668, 0.56), (0.58, 0.014, 0.52),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-6), 0, 0), parent=root,
    )

    # Side-mounted selectorized pin-loaded weight stack tower (at X = -0.78m so 3/4 front-right view is unobstructed!)
    _add_beveled_box("HLP_StackLink", (-0.42, -0.18, 0.035), (0.86, 0.46, 0.068), mats["steel"], parent=root)
    for sy in (-0.36, 0.00):
        _add_beveled_box(f"HLP_StackPost_{sy:.2f}", (-0.78, sy, 0.78), (0.064, 0.064, 1.50), mats["steel"], parent=root)
        _add_cyl(f"HLP_GuideRod_{sy:.2f}", (-0.78, (sy + 0.18) * 0.5 - 0.18, 0.74), 0.010, 1.36, mats["chrome"], verts=16, parent=root)
    _add_beveled_box("HLP_StackTop", (-0.78, -0.18, 1.54), (0.15, 0.46, 0.070), mats["steel"], parent=root)

    # Lower 5 stationary plates
    for i in range(5):
        _add_beveled_box(
            f"HLP_PlateStatic_{i}", (-0.78, -0.18, 0.16 + i * 0.055), (0.13, 0.30, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=root,
        )
    # Upper 7 animated lifting plates + cyan selector pin
    stack_lift_ctrl = create_empty("HLP_StackLiftCtrl", (0.0, 0.0, 0.0))
    for i in range(5, 12):
        _add_beveled_box(
            f"HLP_PlateMove_{i}", (-0.78, -0.18, 0.16 + i * 0.055), (0.13, 0.30, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=stack_lift_ctrl,
        )
    _add_cyl(
        "HLP_Pin", (-0.70, -0.18, 0.16 + 5 * 0.055), 0.011, 0.048,
        mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=stack_lift_ctrl,
    )
    # Pulley & top cable guide bar on stack
    _add_cyl("HLP_TopPulley", (-0.78, -0.18, 1.44), 0.048, 0.022, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), parent=root)
    _add_cyl("HLP_LowPulley", (-0.42, -0.18, 0.18), 0.048, 0.022, mats["chrome"], verts=24, rot=(math.pi / 2, 0, 0), parent=root)

    # Sliding upright seated carriage controller (glides along Y on chrome rails!)
    seat_ctrl = create_empty("HLP_SeatCtrl", (0.0, 0.06, 0.0))

    # Linear bearing blocks riding the chrome rails
    for sx in (-1, 1):
        _add_beveled_box(f"HLP_Bearing_{sx}", (sx * 0.20, 0.04, 0.22), (0.065, 0.38, 0.070), mats["steel"], parent=seat_ctrl)
    _add_beveled_box("HLP_SeatChassis", (0.0, 0.04, 0.30), (0.48, 0.44, 0.075), mats["steel"], parent=seat_ctrl)
    # Contoured seat pad (top at Z ≈ 0.44m)
    _add_beveled_box(
        "HLP_SeatPad", (0.0, -0.02, 0.405), (0.40, 0.42, 0.070),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(6), 0, 0), parent=seat_ctrl,
    )
    # Tall slightly reclined backrest (-16 deg) + headrest
    _add_beveled_box(
        "HLP_BackSpine", (0.0, 0.28, 0.72), (0.072, 0.072, 0.78),
        mats["steel"], rot=(math.radians(-16), 0, 0), parent=seat_ctrl,
    )
    _add_beveled_box(
        "HLP_BackPad", (0.0, 0.22, 0.80), (0.36, 0.075, 0.72),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(-16), 0, 0), parent=seat_ctrl,
    )
    _add_beveled_box(
        "HLP_HeadPad", (0.0, 0.34, 1.20), (0.24, 0.068, 0.18),
        mats["leather"], bevel_width=0.014, segments=3, rot=(math.radians(-16), 0, 0), parent=seat_ctrl,
    )
    # Twin side chrome grip handles mounted to carriage
    for sx in (-1, 1):
        _add_beveled_box(f"HLP_HandleArm_{sx}", (sx * 0.25, 0.02, 0.36), (0.14, 0.044, 0.044), mats["steel"], parent=seat_ctrl)
        _add_cyl(
            f"HLP_Handle_{sx}", (sx * 0.31, -0.02, 0.44), 0.016, 0.24,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=seat_ctrl,
        )

    return root, seat_ctrl, stack_lift_ctrl


def build_leg_press_45_machine():
    """Commercial 45-degree plate-loaded leg press machine. Returns (root, sled_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LegPress45Root", None)
    bpy.context.scene.collection.objects.link(root)

    for sx in (-1, 1):
        _add_beveled_box(f"LP_BaseRail_{sx}", (sx * 0.36, 0.02, 0.035), (0.075, 1.88, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"LP_FootCapF_{sx}", (sx * 0.36, -0.90, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
        _add_beveled_box(f"LP_FootCapR_{sx}", (sx * 0.36, 0.94, 0.025), (0.095, 0.10, 0.050), mats["rubber"], parent=root)
    _add_beveled_box("LP_CrossF", (0.0, -0.82, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("LP_CrossM", (0.0, 0.08, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("LP_CrossR", (0.0, 0.88, 0.035), (0.80, 0.075, 0.070), mats["steel"], parent=root)

    for sx in (-1, 1):
        _add_beveled_box(f"LP_FrontPost_{sx}", (sx * 0.36, -0.84, 0.78), (0.075, 0.075, 1.50), mats["steel"], parent=root)
    _add_beveled_box("LP_FrontTopBar", (0.0, -0.84, 1.50), (0.80, 0.080, 0.075), mats["steel"], parent=root)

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
        _add_beveled_box(f"LP_SeatPost_{sx}", (sx * 0.22, 0.44, 0.30), (0.062, 0.062, 0.56), mats["steel"], parent=root)
        _add_beveled_box(f"LP_BackPost_{sx}", (sx * 0.22, 0.84, 0.48), (0.062, 0.062, 0.92), mats["steel"], parent=root)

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

    for sx in (-1, 1):
        _add_cyl(
            f"LP_Handle_{sx}", (sx * 0.31, 0.22, 0.44), 0.016, 0.26,
            mats["chrome"], verts=20, rot=(math.radians(65), 0, 0), bevel_width=0.003, parent=root,
        )
        _add_beveled_box(
            f"LP_Latch_{sx}", (sx * 0.36, 0.06, 0.52), (0.022, 0.12, 0.026),
            mats["chrome"], bevel_width=0.004, parent=root,
        )

    sled_ctrl = create_empty("LP_SledCtrl", (0.0, -0.40, 1.19))

    _add_beveled_box(
        "LP_Footplate", (0.0, -0.055, 0.055), (0.64, 0.048, 0.50),
        mats["steel"], bevel_width=0.010, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    _add_beveled_box(
        "LP_FootplateGrip", (0.0, -0.030, 0.030), (0.58, 0.014, 0.44),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    _add_beveled_box(
        "LP_SledFrame", (0.0, -0.14, 0.14), (0.58, 0.14, 0.10),
        mats["steel"], bevel_width=0.008, rot=(math.radians(-45), 0, 0), parent=sled_ctrl,
    )
    # Single plate per side for unilateral single-leg press
    for sx in (-1, 1):
        _add_cyl(
            f"LP_PlateHorn_{sx}", (sx * 0.40, -0.16, 0.16), 0.022, 0.26,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=sled_ctrl,
        )
        px = sx * 0.36
        _add_cyl(
            f"LP_Plate_{sx}_0", (px, -0.16, 0.16), 0.175, 0.044,
            mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=sled_ctrl,
        )
        _add_cyl(
            f"LP_PlateHub_{sx}_0", (px, -0.16, 0.16), 0.048, 0.048,
            mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=sled_ctrl,
        )

    return root, sled_ctrl


def build_leg_extension_machine(pivot_loc=(0.0, -0.32, 0.56)):
    """Commercial selectorized seated leg extension machine. Returns (root, lever_ctrl, stack_lift_ctrl)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LegExtRoot", None)
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box("LE_BaseMain", (0.0, -0.02, 0.032), (0.58, 1.05, 0.064), mats["steel"], parent=root)
    _add_beveled_box("LE_BaseStack", (-0.64, -0.08, 0.032), (0.64, 0.56, 0.064), mats["steel"], parent=root)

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

    for sx in (-1, 1):
        _add_beveled_box(f"LE_HandleArm_{sx}", (sx * 0.25, 0.02, 0.46), (0.14, 0.04, 0.04), mats["steel"], parent=root)
        _add_cyl(
            f"LE_Handle_{sx}", (sx * 0.30, -0.04, 0.52), 0.016, 0.24,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )

    px, py, pz = pivot_loc
    _add_beveled_box("LE_PivotPost", (-0.28, py, pz * 0.5), (0.075, 0.075, pz), mats["steel"], parent=root)
    _add_cyl("LE_PivotDrum", (-0.28, py, pz), 0.085, 0.065, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), parent=root)
    _add_cyl("LE_PivotDot", (-0.24, py, pz), 0.024, 0.010, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), parent=root)
    _add_cyl("LE_PivotAxle", (-0.12, py, pz), 0.018, 0.34, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), parent=root)

    for sy in (-0.20, 0.16):
        _add_beveled_box(f"LE_StackPost_{sy:.2f}", (-0.68, sy, 0.72), (0.064, 0.064, 1.38), mats["steel"], parent=root)
        _add_cyl(f"LE_GuideRod_{sy:.2f}", (-0.68, sy * 0.55, 0.68), 0.010, 1.24, mats["chrome"], verts=16, parent=root)
    _add_beveled_box("LE_StackTop", (-0.68, -0.02, 1.42), (0.14, 0.44, 0.068), mats["steel"], parent=root)

    for i in range(8):
        _add_beveled_box(
            f"LE_PlateStatic_{i}", (-0.68, -0.02, 0.16 + i * 0.055), (0.13, 0.30, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=root,
        )
    stack_lift_ctrl = create_empty("LE_StackLiftCtrl", (0.0, 0.0, 0.0))
    for i in range(8, 12):
        _add_beveled_box(
            f"LE_PlateMove_{i}", (-0.68, -0.02, 0.16 + i * 0.055), (0.13, 0.30, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=stack_lift_ctrl,
        )
    _add_cyl(
        "LE_Pin", (-0.60, -0.02, 0.16 + 8 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=stack_lift_ctrl,
    )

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

    return root, lever_ctrl, stack_lift_ctrl


def build_squat_heel_wedge(location=(0.0, -0.02, 0.0), width=0.60, depth=0.30, rear_h=0.072, front_h=0.010):
    """Commercial dense rubber slant squat heel wedge sloping down toward -Y (toes)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SquatWedgeRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Create exact right-trapezoid prism mesh (high at +Y rear heel, low at -Y front forefoot)
    hw = width * 0.5
    hd = depth * 0.5
    verts = [
        (-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, hd, 0.0), (-hw, hd, 0.0),
        (-hw, -hd, front_h), (hw, -hd, front_h), (hw, hd, rear_h), (-hw, hd, rear_h),
    ]
    faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (0, 4, 7, 3),
        (1, 2, 6, 5),
    ]
    mesh = bpy.data.meshes.new("SquatWedgeMesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    wedge = bpy.data.objects.new("SquatWedgeBody", mesh)
    bpy.context.scene.collection.objects.link(wedge)
    wedge.parent = root
    bev = wedge.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.006
    bev.segments = 2
    wedge.data.polygons.foreach_set("use_smooth", [True] * len(wedge.data.polygons))
    wedge.data.materials.append(mats["rubber"])

    # Sleek cyan side stripe accent on left & right wedge flanks so wedge reads crisply on dark floor
    slope_angle = math.atan2(rear_h - front_h, depth)
    for sx in (-1, 1):
        _add_beveled_box(
            f"WedgeStripe_{sx}", (sx * (hw + 0.002), 0.0, (rear_h + front_h) * 0.5 - 0.010),
            (0.006, depth * 0.90, 0.008), mats["accent"],
            bevel_width=0.001, segments=2, rot=(slope_angle, 0, 0), parent=root,
        )
    # Rear steel end-plate lip for industrial studio polish
    _add_beveled_box(
        "WedgeRearLip", (0.0, hd + 0.006, rear_h * 0.5), (width * 0.96, 0.014, rear_h * 0.85),
        mats["steel"], bevel_width=0.003, parent=root,
    )
    return root, slope_angle


# ---------------------------------------------------------------------------
# 9 New v2 Quads & Glutes Exercise Builders
# ---------------------------------------------------------------------------

def build_barbell_back_squat_exercise(res=640, samples=16, frame_end=48):
    """1. Barbell Back Squat inside power rack: primary quads+glutes, secondary hamstrings+lower_back+abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "lower_back", "abs"),
    )
    _set_secondary_strength(mat, 0.30)

    build_power_rack(location=(0.0, 0.28, 0.0), safety_z=0.66, jhook_z=1.38)

    arm.location = Vector((0.0, -0.02, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Shoulder-width stance, toes angled ~15 deg out, heels flat throughout
    ik["IK_Foot_L"].location = Vector((0.21, -0.06, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.21, -0.06, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 15.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -15.0))

    # Knees track smoothly outward over toes
    ik["Pole_Knee_L"].location = Vector((0.46, -0.96, 0.55))
    ik["Pole_Knee_R"].location = Vector((-0.46, -0.96, 0.55))

    # Controlled deep squat below parallel (~105 deg knee flexion)
    a_top = (0.0, -0.02, -0.015)
    a_bot = (0.0, 0.24, -0.45)
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    # Neutral braced spine inclining smoothly to ~28-30 deg forward at bottom
    _kf_loop_bone_rot(arm, "pelvis", (3, 0, 0), (8, 0, 0), (13, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (2, 0, 0), (5, 0, 0), (8, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (1, 0, 0), (3, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_03", (0, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-5, 0, 0), (-14, 0, 0), (-24, 0, 0))

    # Loaded Olympic barbell resting snugly across upper trapezius shelf!
    bar_ctrl = create_empty("BackSquatBarCtrl", (0.0, 0.04, 1.44))
    build_olympic_barbell(
        "BackSquatBarbell", shaft_len=1.42, sleeve_len=0.34,
        plate_count=2, plate_radius=0.215, parent=bar_ctrl,
    )
    _keyframe_bar_tracking_bone(scene, arm, "neck_01", bar_ctrl, world_offset=(0.0, 0.072, -0.075))

    # Hands gripping bar comfortably outside shoulders, elbows angled down & slightly back
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.39, 0.0, -0.01))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.39, 0.0, -0.01))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"Pole_Elbow_{side}"].parent = bar_ctrl
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.43, 0.30, -0.44))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.20), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (~44 deg azimuth, 14 deg elevation) unobstructed view with full rack headroom
    setup_camera((2.24, -2.52, 1.48), (0.0, 0.14, 0.98), lens=40.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["barbell-back-squat"]}


def build_barbell_front_squat_exercise(res=640, samples=16, frame_end=48):
    """2. Barbell Front Squat: primary quads+glutes, secondary abs+lower_back+mid_back_rhomboids."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("abs", "lower_back", "mid_back_rhomboids"),
    )
    _set_secondary_strength(mat, 0.30)

    build_power_rack(location=(0.0, 0.30, 0.0), safety_z=0.66, jhook_z=1.36)

    arm.location = Vector((0.0, -0.04, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Shoulder-width stance, toes angled ~15 deg out
    ik["IK_Foot_L"].location = Vector((0.20, -0.08, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.08, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 15.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -15.0))

    ik["Pole_Knee_L"].location = Vector((0.44, -1.00, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.44, -1.00, 0.56))

    # Deep upright front squat (~110 deg knee flexion) with ultra-upright torso (~14 deg lean)
    a_top = (0.0, -0.04, -0.015)
    a_bot = (0.0, 0.13, -0.47)
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (2, 0, 0), (4, 0, 0), (6, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (2, 0, 0), (4, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (1, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "spine_03", (0, 0, 0), (1, 0, 0), (2, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-2, 0, 0), (-7, 0, 0), (-12, 0, 0))

    # Barbell seated securely across anterior deltoid shelf!
    bar_ctrl = create_empty("FrontSquatBarCtrl", (0.0, -0.14, 1.44))
    build_olympic_barbell(
        "FrontSquatBarbell", shaft_len=1.42, sleeve_len=0.34,
        plate_count=2, plate_radius=0.205, parent=bar_ctrl,
    )
    _keyframe_bar_tracking_bone(scene, arm, "neck_01", bar_ctrl, world_offset=(0.0, -0.105, -0.095))

    # Elevated front-rack grip: hands just outside shoulders on bar, elbows held HIGH and straight forward!
    set_finger_grip(arm, "l", 0.72)
    set_finger_grip(arm, "r", 0.72)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.255, -0.005, 0.015))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.255, -0.005, 0.015))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"Pole_Elbow_{side}"].parent = bar_ctrl
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.25, -0.60, 0.03))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.20), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (~44 deg azimuth, 14 deg elevation) unobstructed view
    setup_camera((2.22, -2.56, 1.46), (0.0, 0.14, 0.98), lens=40.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["barbell-front-squat"]}


def build_pendulum_squat_machine_exercise(res=640, samples=16, frame_end=48):
    """3. Pendulum Squat Machine: primary quads+glutes, secondary calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("calves",),
    )
    _set_secondary_strength(mat, 0.45)

    _, pendulum_ctrl = build_pendulum_squat_machine()

    # Parent athlete directly to pendulum swing carriage so back & shoulders stay 100% glued to pads!
    arm.parent = pendulum_ctrl
    arm.rotation_euler = Euler((-math.radians(22), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.363, -1.624))

    # F1 (start soft lockout ~164 deg): +6 deg; F25 (deep ~120 deg quad stretch): -24 deg!
    pendulum_ctrl.rotation_euler = Euler((math.radians(6.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "neck_01", (14, 0, 0))

    # Hands gripping chrome shoulder yoke handles (parented to pendulum_ctrl!)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = pendulum_ctrl
    ik["IK_Hand_L"].location = Vector((0.29, 0.76, -0.24))
    ik["IK_Hand_R"].parent = pendulum_ctrl
    ik["IK_Hand_R"].location = Vector((-0.29, 0.76, -0.24))
    ik["Pole_Elbow_L"].parent = pendulum_ctrl
    ik["Pole_Elbow_L"].location = Vector((0.48, 0.56, -0.58))
    ik["Pole_Elbow_R"].parent = pendulum_ctrl
    ik["Pole_Elbow_R"].location = Vector((-0.48, 0.56, -0.58))

    # Feet firmly planted flat on -32 deg angled footplate (world space!)
    ik["IK_Foot_L"].location = Vector((0.18, -0.26, 0.33))
    ik["IK_Foot_R"].location = Vector((-0.18, -0.26, 0.33))
    _pin_foot_world_rot(arm, "l", euler_deg=(-32.0, 0.0, 10.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-32.0, 0.0, -10.0))

    ik["Pole_Knee_L"].location = Vector((0.26, -0.98, 0.88))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.98, 0.88))

    # Smooth curved pendulum arc from +6 deg (F1 soft knee) -> -20 deg (F25 deep ~118 deg knee flexion)!
    _kf_loop_rot(pendulum_ctrl, (6.0, 0.0, 0.0), (-7.0, 0.0, 0.0), (-20.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.20), (13, 1.65), (25, 2.20), (37, 1.65), (49, 1.20)])
    smooth_all_actions()

    # 3/4 side-front right (~58 deg azimuth, 15 deg elevation) with full margin around overhead counterweight
    setup_camera((2.88, -1.82, 1.56), (0.0, 0.04, 1.02), lens=38.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["pendulum-squat-machine"]}


def build_v_squat_machine_exercise(res=640, samples=16, frame_end=48):
    """4. V-Squat Machine: primary quads+glutes, secondary hamstrings+calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.45)

    _, lever_ctrl = build_v_squat_machine()

    # Parent athlete directly to V-squat lever carriage (tilted -22 deg back on backrest, shoulders cleanly under pads!)
    arm.parent = lever_ctrl
    arm.rotation_euler = Euler((-math.radians(22), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.603, -0.404))

    # F1 (start soft lockout ~164 deg): +2 deg; F25 (deep parallel ~108 deg V-squat): -26 deg!
    lever_ctrl.rotation_euler = Euler((math.radians(2.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "neck_01", (12, 0, 0))

    # Hands gripping center of front-side chrome handles squarely
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = lever_ctrl
    ik["IK_Hand_L"].location = Vector((0.29, 0.93, 0.90))
    ik["IK_Hand_R"].parent = lever_ctrl
    ik["IK_Hand_R"].location = Vector((-0.29, 0.93, 0.90))
    ik["Pole_Elbow_L"].parent = lever_ctrl
    ik["Pole_Elbow_L"].location = Vector((0.48, 0.72, 0.60))
    ik["Pole_Elbow_R"].parent = lever_ctrl
    ik["Pole_Elbow_R"].location = Vector((-0.48, 0.72, 0.60))

    # Feet planted 100% flush on -24 deg angled rubber grip platform (world space!)
    ik["IK_Foot_L"].location = Vector((0.20, -0.17, 0.276))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.17, 0.276))
    _pin_foot_world_rot(arm, "l", euler_deg=(-24.0, 0.0, 10.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-24.0, 0.0, -10.0))

    ik["Pole_Knee_L"].location = Vector((0.30, -0.92, 0.82))
    ik["Pole_Knee_R"].location = Vector((-0.30, -0.92, 0.82))

    # Smooth curved V-squat arc around front fulcrum
    _kf_loop_rot(lever_ctrl, (2.0, 0.0, 0.0), (-12.0, 0.0, 0.0), (-26.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.20), (13, 1.65), (25, 2.20), (37, 1.65), (49, 1.20)])
    smooth_all_actions()

    # 3/4 front-right (~52 deg azimuth, slightly elevated) for crisp quad visibility + headroom at F01
    setup_camera((2.60, -2.02, 1.72), (0.0, 0.02, 1.00), lens=40.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["v-squat-machine"]}


def build_horizontal_leg_press_machine_exercise(res=640, samples=16, frame_end=48):
    """5. Horizontal Seated Leg Press: primary quads+glutes, secondary hamstrings+calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.45)

    _, seat_ctrl, stack_lift_ctrl = build_horizontal_leg_press_machine()

    # Parent athlete directly to gliding seat carriage (upright with -16 deg backrest recline)
    arm.parent = seat_ctrl
    arm.rotation_euler = Euler((-math.radians(16), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.22, -0.45))

    # Start (F1/F49): knees flexed ~95 deg near footplate; Peak (F25): seat glided horizontally back (~168 deg soft knee)!
    s_start = (0.0, -0.05, 0.0)
    s_peak = (0.0, 0.36, 0.0)
    seat_ctrl.location = Vector(s_start)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "neck_01", (12, 0, 0))

    # Hands gripping side chrome seat handles (parented to seat_ctrl!)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = seat_ctrl
    ik["IK_Hand_L"].location = Vector((0.31, -0.02, 0.44))
    ik["IK_Hand_R"].parent = seat_ctrl
    ik["IK_Hand_R"].location = Vector((-0.31, -0.02, 0.44))
    ik["Pole_Elbow_L"].parent = seat_ctrl
    ik["Pole_Elbow_L"].location = Vector((0.44, 0.34, 0.72))
    ik["Pole_Elbow_R"].parent = seat_ctrl
    ik["Pole_Elbow_R"].location = Vector((-0.44, 0.34, 0.72))

    # Feet firmly planted flat flush on FIXED vertical footplate (surface at Y = -0.66m, tilted -6 deg!)
    ik["IK_Foot_L"].location = Vector((0.17, -0.605, 0.56))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.605, 0.56))
    _pin_foot_world_rot(arm, "l", euler_deg=(-84.0, 0.0, 6.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-84.0, 0.0, -6.0))

    ik["Pole_Knee_L"].location = Vector((0.20, -0.32, 1.18))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.32, 1.18))

    # Horizontal seat glide + synchronized weight stack lift!
    _kf_loop_loc(seat_ctrl, s_start, _lerp3(s_start, s_peak, 0.5), s_peak)
    _kf_loop_loc(stack_lift_ctrl, (0.0, 0.0, 0.03), (0.0, 0.0, 0.19), (0.0, 0.0, 0.34))

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.85), (25, 2.20), (37, 1.75), (49, 1.25)])
    smooth_all_actions()

    # 3/4 front-right (~55 deg azimuth, 16 deg elevation)
    setup_camera((2.38, -1.66, 1.44), (-0.08, 0.02, 0.74), lens=44.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["horizontal-leg-press-machine"]}


def build_single_leg_leg_press_exercise(res=640, samples=16, frame_end=48):
    """6. Single-Leg 45-Degree Leg Press: primary quads+glutes, secondary hamstrings+calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "calves"),
    )
    _set_secondary_strength(mat, 0.45)

    _, sled_ctrl = build_leg_press_45_machine()

    # Reclined 50 deg squarely on seat & backrest
    arm.rotation_euler = Euler((-math.radians(50), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.49, -0.17))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (14, 0, 0))

    # Hands gripping side handles firmly
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.31, 0.22, 0.44))
    ik["IK_Hand_R"].location = Vector((-0.31, 0.22, 0.44))
    ik["Pole_Elbow_L"].location = Vector((0.48, 0.56, 0.52))
    ik["Pole_Elbow_R"].location = Vector((-0.48, 0.56, 0.52))

    # Working LEFT leg (+X, camera-facing!) centered cleanly under working hip line on 45-deg footplate
    ik["IK_Foot_L"].parent = sled_ctrl
    ik["IK_Foot_L"].location = Vector((0.11, 0.015, -0.015))
    _pin_foot_world_rot(arm, "l", euler_deg=(-135.0, 0.0, 6.0))

    # Non-working RIGHT leg (-X) bent cleanly OUTSIDE frame & base rail, foot planted flat on floor!
    ik["IK_Foot_R"].location = Vector((-0.54, 0.02, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -20.0))
    ik["Pole_Knee_R"].location = Vector((-0.62, -0.16, 0.58))

    # Sled slides along exact 45-deg axis: F1 soft knee (~168 deg) -> F25 deep 95-100 deg flexion!
    p_top = (0.0, -0.42, 1.23)
    p_bot = (0.0, -0.10, 0.91)
    _kf_loop_loc(sled_ctrl, p_top, _lerp3(p_top, p_bot, 0.5), p_bot)

    _kf_loop_loc(
        ik["Pole_Knee_L"],
        (0.16, -0.15, 1.38),
        (0.18, 0.02, 1.38),
        (0.20, 0.16, 1.34),
    )

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.65), (25, 2.20), (37, 1.65), (49, 1.25)])
    smooth_all_actions()

    setup_camera((2.24, -1.72, 1.62), (0.0, 0.04, 0.80), lens=43.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["single-leg-leg-press"]}


def build_single_leg_leg_extension_exercise(res=640, samples=16, frame_end=48):
    """7. Single-Leg Seated Leg Extension: pure quad isolation (left working leg)."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads",),
        secondary_muscles=(),
    )

    pivot_loc = (0.0, -0.32, 0.56)
    _, lever_ctrl, stack_lift_ctrl = build_leg_extension_machine(pivot_loc=pivot_loc)

    arm.location = Vector((0.0, 0.08, -0.38))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.30, -0.04, 0.54))
    ik["IK_Hand_R"].location = Vector((-0.30, -0.04, 0.54))
    ik["Pole_Elbow_L"].location = Vector((0.40, 0.34, 0.85))
    ik["Pole_Elbow_R"].location = Vector((-0.40, 0.34, 0.85))

    # Working LEFT leg (+X, camera-facing!) hooked snugly behind leather shin roller
    ik["IK_Foot_L"].parent = lever_ctrl
    ik["IK_Foot_L"].location = Vector((0.15, 0.028, -0.415))
    ik["Pole_Knee_L"].location = Vector((0.16, -0.78, 0.82))

    # Non-working RIGHT leg (-X) rests relaxed & stationary behind the moving roller arm!
    ik["IK_Foot_R"].location = Vector((-0.15, -0.20, 0.145))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.74, 0.62))
    _pin_foot_world_rot(arm, "r", euler_deg=(8.0, 0.0, 0.0))

    # Working leg extends smoothly from ~95 deg flexion (F1: +5 deg) to full straight contraction (F25: -82 deg)!
    _kf_loop_rot(lever_ctrl, (5.0, 0.0, 0.0), (-39.0, 0.0, 0.0), (-82.0, 0.0, 0.0))
    _kf_loop_loc(stack_lift_ctrl, (0.0, 0.0, 0.02), (0.0, 0.0, 0.16), (0.0, 0.0, 0.28))

    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(-6.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (-6.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (-50.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (-92.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (-50.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (-6.0, 0.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.84, -1.58, 1.36), (-0.08, -0.26, 0.68), lens=46.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["single-leg-leg-extension"]}


def build_heel_elevated_dumbbell_squat_exercise(res=640, samples=16, frame_end=48):
    """8. Heel-Elevated Dumbbell Squat on slant wedge: primary quads, secondary glutes+abs+calves."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads",),
        secondary_muscles=("glutes", "abs", "calves"),
    )
    _set_secondary_strength(mat, 0.40)

    _, slope_rad = build_squat_heel_wedge(location=(0.0, -0.02, 0.0), width=0.62, depth=0.34, rear_h=0.078, front_h=0.010)
    slope_deg = math.degrees(slope_rad)

    arm.location = Vector((0.0, 0.0, 0.025))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Heels planted securely centered on sloped rubber wedge with generous margin front & rear!
    ik["IK_Foot_L"].location = Vector((0.19, 0.01, 0.120))
    ik["IK_Foot_R"].location = Vector((-0.19, 0.01, 0.120))
    _pin_foot_world_rot(arm, "l", euler_deg=(slope_deg, 0.0, 12.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(slope_deg, 0.0, -12.0))

    # Knees track smoothly forward over toes
    ik["Pole_Knee_L"].location = Vector((0.40, -0.96, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.40, -0.96, 0.56))

    # Deep ultra-upright quad-dominant squat (~120 deg knee flexion, ~12 deg lean)
    a_top = (0.0, 0.00, 0.025)
    a_bot = (0.0, 0.18, -0.44)
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (1, 0, 0), (3, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (1, 0, 0), (2, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-1, 0, 0), (-5, 0, 0), (-9, 0, 0))

    # Vertical heavy hex dumbbell cupped tightly under top hex head at sternum (goblet hold)
    goblet_ctrl = create_empty("HeelElevGobletCtrl", (0.0, -0.21, 1.38))
    db = build_hex_dumbbell("HeelElevDumbbell", scale=1.14)
    _attach_prop(db, goblet_ctrl, local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 90, 0))

    set_finger_grip(arm, "l", 0.65)
    set_finger_grip(arm, "r", 0.65)
    ik["IK_Hand_L"].parent = goblet_ctrl
    ik["IK_Hand_L"].location = Vector((0.072, 0.005, 0.036))
    ik["IK_Hand_R"].parent = goblet_ctrl
    ik["IK_Hand_R"].location = Vector((-0.072, 0.005, 0.036))

    g_top = (0.0, -0.21, 1.38)
    g_bot = (0.0, -0.10, 0.91)
    _kf_loop_loc(goblet_ctrl, g_top, _lerp3(g_top, g_bot, 0.5), g_bot)

    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.25, -0.34, 0.96),
            (sx * 0.24, -0.28, 0.72),
            (sx * 0.22, -0.22, 0.48),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.20), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (~48 deg azimuth, 14 deg elevation) showcasing wedge + upright torso + deep knee travel
    setup_camera((1.96, -1.86, 1.30), (0.0, 0.02, 0.86), lens=45.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["heel-elevated-dumbbell-squat"]}


def build_dumbbell_sumo_squat_exercise(res=640, samples=16, frame_end=48):
    """9. Dumbbell Sumo Squat: primary quads+glutes (adductors), secondary hamstrings+abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "abs"),
    )
    _set_secondary_strength(mat, 0.32)

    arm.location = Vector((0.0, 0.02, -0.065))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Wide sumo stance (~1.5x shoulder width) with toes turned out ~40 deg!
    ik["IK_Foot_L"].location = Vector((0.36, -0.02, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.36, -0.02, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 40.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -40.0))

    # Knees push WIDE tracking cleanly over 40 deg angled toes (zero valgus!)
    ik["Pole_Knee_L"].location = Vector((1.75, -0.48, 0.44))
    ik["Pole_Knee_R"].location = Vector((-1.75, -0.48, 0.44))

    # Hips lower straight down to parallel (~95-100 deg knee flexion) with tall chest
    a_top = (0.0, 0.02, -0.065)
    a_bot = (0.0, 0.18, -0.44)
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (2, 0, 0), (5, 0, 0), (8, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (3, 0, 0), (5, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-2, 0, 0), (-7, 0, 0), (-13, 0, 0))

    # Heavy vertical hex dumbbell hanging straight down between thighs with straight relaxed arms!
    sumo_ctrl = create_empty("SumoDBCtrl", (0.0, -0.14, 0.78))
    db = build_hex_dumbbell("SumoDumbbell", scale=1.20)
    _attach_prop(db, sumo_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 90, 0))

    set_finger_grip(arm, "l", 0.72)
    set_finger_grip(arm, "r", 0.72)
    ik["IK_Hand_L"].parent = sumo_ctrl
    ik["IK_Hand_L"].location = Vector((0.058, -0.01, 0.105))
    ik["IK_Hand_R"].parent = sumo_ctrl
    ik["IK_Hand_R"].location = Vector((-0.058, -0.01, 0.105))

    # Dumbbell descends vertically and hovers cleanly above floor at bottom!
    d_top = (0.0, -0.14, 0.78)
    d_bot = (0.0, -0.09, 0.41)
    _kf_loop_loc(sumo_ctrl, d_top, _lerp3(d_top, d_bot, 0.5), d_bot)

    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.28, 0.12, 1.08),
            (sx * 0.28, 0.18, 0.88),
            (sx * 0.28, 0.24, 0.68),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.20), (37, 1.60), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (~32 deg azimuth, 15 deg elevation) showcasing wide toes-out stance & hanging dumbbell
    setup_camera((1.48, -2.36, 1.32), (0.0, 0.02, 0.84), lens=45.0)
    return scene, {"hero_frame": 25, "qa_frames": CONTACT_FRAMES, "label": LABELS["dumbbell-sumo-squat"]}


SLICE_EXERCISES = {
    "barbell-back-squat": build_barbell_back_squat_exercise,
    "barbell-front-squat": build_barbell_front_squat_exercise,
    "pendulum-squat-machine": build_pendulum_squat_machine_exercise,
    "v-squat-machine": build_v_squat_machine_exercise,
    "horizontal-leg-press-machine": build_horizontal_leg_press_machine_exercise,
    "single-leg-leg-press": build_single_leg_leg_press_exercise,
    "single-leg-leg-extension": build_single_leg_leg_extension_exercise,
    "heel-elevated-dumbbell-squat": build_heel_elevated_dumbbell_squat_exercise,
    "dumbbell-sumo-squat": build_dumbbell_sumo_squat_exercise,
}


# ---------------------------------------------------------------------------
# QA Contact Sheet Stitching (4 Keyframes per Exercise) & Verification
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
        "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name,profile,level,pix_fmt:format=duration",
        "-of", "json",
        mp4_path,
    ]
    out = subprocess.check_output(cmd, text=True)
    info = json.loads(out)
    s = info["streams"][0]
    dur_ms = int(round(float(info["format"]["duration"]) * 1000))

    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", mp4_path, "-f", "null", "-"], capture_output=True, text=True)
    err_lines = [ln for ln in dec.stderr.splitlines() if ln.strip() and "libncursesw.so" not in ln]
    if dec.returncode != 0 or err_lines:
        raise RuntimeError(f"ffmpeg decode check failed for {mp4_path}: {dec.stderr}")

    return {
        "width": int(s["width"]),
        "height": int(s["height"]),
        "nb_frames": int(s.get("nb_frames", 0)),
        "fps": s["r_frame_rate"],
        "codec": s["codec_name"],
        "profile": s["profile"],
        "level": int(s["level"]),
        "pix_fmt": s["pix_fmt"],
        "durationMs": dur_ms,
    }


def _make_4frame_qa_sheet(rows_data, output_path, title, panel_size=260):
    """Build a crisp 9-row x 4-keyframe labeled QA sheet.
    rows_data: list of (ex_id, label, [(frame_num, path), ...])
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

    n_cols = 4
    n_rows = len(rows_data)
    inner_gap = 6
    pad = 14
    row_header_h = 28
    row_w = n_cols * panel_size + (n_cols - 1) * inner_gap
    row_h = row_header_h + panel_size
    header_h = 54

    total_w = pad * 2 + row_w
    total_h = header_h + pad + n_rows * (row_h + pad)

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)
    f_title = load_font(20, bold=True)
    f_row = load_font(14, bold=True)
    f_badge = load_font(11, bold=True)

    draw.rectangle([pad, 14, pad + 5, 40], fill=(0, 229, 255))
    draw.text((pad + 16, 16), title, fill=(242, 246, 255), font=f_title)

    phase_tags = {1: "START", 13: "MID", 25: "PEAK", 37: "RETURN"}

    for r_idx, (ex_id, label, frame_entries) in enumerate(rows_data):
        rx = pad
        ry = header_h + pad + r_idx * (row_h + pad)
        draw.rounded_rectangle(
            [rx - 2, ry - 2, rx + row_w + 2, ry + row_h + 2],
            radius=8, fill=(14, 18, 26), outline=(36, 46, 64), width=1,
        )
        draw.text((rx + 8, ry + 6), f"{r_idx + 1}. {label}  ({ex_id})", fill=(235, 242, 255), font=f_row)

        for c_idx, (fnum, fpath) in enumerate(frame_entries):
            fx = rx + c_idx * (panel_size + inner_gap)
            fy = ry + row_header_h
            if os.path.exists(fpath):
                im = Image.open(fpath).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
                canvas.paste(im, (fx, fy))
            tag = phase_tags.get(fnum, f"F{fnum:02d}")
            draw.rectangle([fx + 4, fy + 4, fx + 98, fy + 21], fill=(8, 11, 16))
            draw.text((fx + 8, fy + 6), f"{tag} F{fnum:02d}", fill=(0, 229, 255), font=f_badge)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})", flush=True)


# ---------------------------------------------------------------------------
# Blender Worker Entrypoint & Host Driver
# ---------------------------------------------------------------------------

def _run_blender_single(args):
    ex_id = args.exercise
    t0 = time.time()

    if args.mode == "preflight":
        out_dir = f"/tmp/preflight_qg_v2a/{ex_id}"
        os.makedirs(out_dir, exist_ok=True)
        scene, meta = SLICE_EXERCISES[ex_id](res=args.res, samples=args.samples, frame_end=args.frames)
        for fnum in meta["qa_frames"]:
            scene.frame_set(fnum)
            fpath = os.path.join(out_dir, f"f{fnum:02d}.png")
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s", flush=True)
        return

    # Full 48-frame render + MP4 + WebP + 4-keyframe QA frame cache
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    qa_dir = f"/tmp/full_qg_v2a_qa/{ex_id}"
    os.makedirs(qa_dir, exist_ok=True)

    seq_dir = f"/tmp/render_seq_qg_v2a_{ex_id}"
    if os.path.exists(seq_dir):
        shutil.rmtree(seq_dir)
    os.makedirs(seq_dir, exist_ok=True)

    scene, meta = SLICE_EXERCISES[ex_id](res=args.res, samples=args.samples, frame_end=args.frames)
    scene.frame_start = 1
    scene.frame_end = args.frames
    scene.render.filepath = os.path.join(seq_dir, "frame_")
    bpy.ops.render.render(animation=True)
    dt_render = time.time() - t0

    for fnum in meta["qa_frames"]:
        src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
        dst = os.path.join(qa_dir, f"f{fnum:02d}.png")
        shutil.copy2(src, dst)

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
        f"FULL_DONE {ex_id}: render={dt_render:.2f}s mp4={os.path.getsize(mp4_dst)}B webp={os.path.getsize(thumb_dst)}B",
        flush=True,
    )


def _run_host_driver(args):
    from PIL import Image

    exercises = [x.strip() for x in args.exercises.split(",") if x.strip()] if args.exercises else list(SLICE_ORDER)
    script_path = os.path.abspath(__file__)

    if args.mode in ("preflight", "full"):
        res = 320 if args.mode == "preflight" else 640
        samples = 8 if args.mode == "preflight" else 16
        threads = max(1, (os.cpu_count() or 8) // args.workers)

        def run_one(ex_id):
            cmd = [
                args.blender, "--background", "--threads", str(threads),
                "--python", script_path, "--",
                "--mode", args.mode,
                "--exercise", ex_id,
                "--res", str(res),
                "--samples", str(samples),
                "--frames", "48",
            ]
            t0 = time.time()
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"Blender failed on {ex_id}:\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}")
            lines = [ln for ln in proc.stdout.splitlines() if ln.startswith(("PREFLIGHT_DONE", "FULL_DONE"))]
            msg = lines[-1] if lines else f"{ex_id} ok ({time.time() - t0:.1f}s)"
            print(msg, flush=True)
            return ex_id

        t_all = time.time()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(run_one, ex_id) for ex_id in exercises]
            for fut in as_completed(futs):
                fut.result()
        print(f"BATCH_{args.mode.upper()}_COMPLETE ({len(exercises)} exercises) in {time.time() - t_all:.1f}s", flush=True)

    if args.mode == "preflight":
        rows = []
        for ex_id in SLICE_ORDER:
            entries = [(fnum, f"/tmp/preflight_qg_v2a/{ex_id}/f{fnum:02d}.png") for fnum in CONTACT_FRAMES]
            if all(os.path.exists(p) for _, p in entries):
                rows.append((ex_id, LABELS[ex_id], entries))
        _make_4frame_qa_sheet(
            rows, PREFLIGHT_SHEET_PATH,
            "PREFLIGHT QA v2a  •  QUADS & GLUTES (320px @ 8spp • 4 KEYFRAMES)",
            panel_size=260,
        )
        return

    # Finalize QA sheet & manifest from verified shipped MP4s + WebPs
    rows = []
    manifest = []
    for ex_id in SLICE_ORDER:
        mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        if not (os.path.exists(mp4_path) and os.path.exists(thumb_path)):
            continue

        probe = _ffprobe_verify(mp4_path)
        assert probe["codec"] == "h264" and probe["profile"] == "High" and probe["level"] == 41, f"Bad codec {ex_id}: {probe}"
        assert probe["pix_fmt"] == "yuv420p" and probe["width"] == 640 and probe["height"] == 640, f"Bad geom {ex_id}: {probe}"
        assert probe["nb_frames"] == 48 and probe["fps"] == "24/1" and probe["durationMs"] == 2000, f"Bad timing {ex_id}: {probe}"

        im = Image.open(thumb_path)
        assert im.size == (640, 640) and im.format == "WEBP", f"Bad thumb {ex_id}: {im.size} {im.format}"

        qa_dir = f"/tmp/full_qg_v2a_qa/{ex_id}"
        os.makedirs(qa_dir, exist_ok=True)
        entries = []
        for fnum in CONTACT_FRAMES:
            p_out = os.path.join(qa_dir, f"f{fnum:02d}.png")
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
            entries.append((fnum, p_out))
        rows.append((ex_id, LABELS[ex_id], entries))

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

    if len(rows) == len(SLICE_ORDER):
        _make_4frame_qa_sheet(
            rows, QA_SHEET_PATH,
            "FINAL STUDIO QA v2a  •  QUADS & GLUTES (640px • 48f @ 24fps • 4 KEYFRAMES)",
            panel_size=260,
        )
    if len(manifest) == len(SLICE_ORDER):
        with open(MANIFEST_PATH, "w") as f:
            json.dump(manifest, f, indent=2)
        print(f"MANIFEST_SAVED {MANIFEST_PATH} ({len(manifest)} exercises verified)", flush=True)


def main():
    if _in_blender():
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        p = argparse.ArgumentParser()
        p.add_argument("--mode", required=True, choices=["preflight", "full"])
        p.add_argument("--exercise", required=True, choices=SLICE_ORDER)
        p.add_argument("--res", type=int, default=640)
        p.add_argument("--samples", type=int, default=16)
        p.add_argument("--frames", type=int, default=48)
        _run_blender_single(p.parse_args(argv))
    else:
        p = argparse.ArgumentParser()
        p.add_argument("--mode", required=True, choices=["preflight", "full", "finalize"])
        p.add_argument("--blender", default=BLENDER_BIN)
        p.add_argument("--workers", type=int, default=4)
        p.add_argument("--exercises", default="", help="Optional comma-separated subset of exercise IDs")
        _run_host_driver(p.parse_args())


if __name__ == "__main__":
    main()
