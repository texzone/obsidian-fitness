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
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
PROTOTYPES_DIR = os.path.join(STORE_ROOT, "media", "prototypes")
SLICE_DIR = os.path.join(BLENDER_DIR, "slices")
QA_FRAMES_DIR = "/tmp/triceps_qa_frames"

ALL_TRICEPS_IDS = [
    "cable-rope-triceps-pushdown",
    "straight-bar-triceps-pushdown",
    "overhead-cable-rope-triceps-extension",
    "seated-dumbbell-overhead-triceps-extension",
    "dumbbell-triceps-kickback",
    "lying-dumbbell-triceps-extension",
    "assisted-triceps-dip-machine",
    "seated-triceps-extension-machine",
    "bench-triceps-dip",
    "ez-bar-skull-crusher",
]

EXERCISE_LABELS = {
    "cable-rope-triceps-pushdown": "CABLE ROPE TRICEPS PUSHDOWN",
    "straight-bar-triceps-pushdown": "STRAIGHT-BAR TRICEPS PUSHDOWN",
    "overhead-cable-rope-triceps-extension": "OVERHEAD CABLE ROPE EXTENSION",
    "seated-dumbbell-overhead-triceps-extension": "SEATED DB OVERHEAD EXTENSION",
    "dumbbell-triceps-kickback": "DUMBBELL TRICEPS KICKBACK",
    "lying-dumbbell-triceps-extension": "LYING DB TRICEPS EXTENSION",
    "assisted-triceps-dip-machine": "ASSISTED TRICEPS DIP MACHINE",
    "seated-triceps-extension-machine": "SEATED TRICEPS EXT MACHINE",
    "bench-triceps-dip": "BENCH TRICEPS DIP",
    "ez-bar-skull-crusher": "EZ-BAR SKULL CRUSHER",
}


def _import_blender_modules():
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
        build_cable_tower,
        build_tricep_rope_rig,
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
        "build_flat_bench": build_flat_bench,
        "build_hex_dumbbell": build_hex_dumbbell,
        "build_cable_tower": build_cable_tower,
        "build_tricep_rope_rig": build_tricep_rope_rig,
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
    }


def _set_secondary_glow(mat, value):
    sec_node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if sec_node:
        sec_node.outputs[0].default_value = value


def _attach_prop(prop, parent_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    from mathutils import Vector, Euler
    prop.parent = parent_obj
    prop.location = Vector(local_offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")


# =============================================================================
# CUSTOM COMMERCIAL TRICEPS EQUIPMENT PROPS
# =============================================================================

def build_straight_pushdown_bar(b, bar_ctrl, pulley_anchor):
    mats = b["get_gym_materials"]()
    _add_cyl = b["_add_cyl"]

    _add_cyl("SPB_Shaft", (0.0, 0.0, 0.0), 0.014, 0.48, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    _add_cyl("SPB_SwivelBase", (0.0, 0.0, 0.018), 0.018, 0.036, mats["chrome"],
             verts=20, bevel_width=0.003, parent=bar_ctrl)
    _add_cyl("SPB_SwivelEye", (0.0, 0.0, 0.044), 0.011, 0.036, mats["chrome"],
             verts=20, bevel_width=0.002, parent=bar_ctrl)

    for sx in (-1, 1):
        _add_cyl(f"SPB_Grip_{sx}", (sx * 0.145, 0.0, 0.0), 0.0175, 0.145, mats["rubber"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        _add_cyl(f"SPB_EndCap_{sx}", (sx * 0.242, 0.0, 0.0), 0.022, 0.018, mats["rubber"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=bar_ctrl)

    cable_top_ctrl = b["create_empty"]("SPB_CableHook", (0.0, 0.0, 0.052), parent=bar_ctrl)
    b["create_dynamic_segment"]("SPB_CableLine", pulley_anchor, cable_top_ctrl, 0.0045, mats["cable"])
    return bar_ctrl


def build_adjustable_cable_column(b, location=(0.0, 0.92, 0.0), rot_z=math.pi, pulley_height=1.34):
    """Commercial adjustable cable column with sliding pulley carriage at pulley_height."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("AdjCableColRoot", None)
    root.location = Vector(location)
    root.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    _add_box("ACC_Base", (0.0, -0.06, 0.030), (0.62, 0.52, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_box(f"ACC_Post_{sx}", (sx * 0.23, -0.10, 1.12), (0.070, 0.070, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"ACC_Guide_{sx}", (sx * 0.11, -0.12, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    _add_box("ACC_TopBar", (0.0, -0.10, 2.20), (0.56, 0.088, 0.080), mats["steel"], bevel_width=0.008, parent=root)

    # Front vertical adjustment rail (+Y in local space points toward athlete when rotated by pi!)
    _add_cyl("ACC_SlideRail", (0.0, 0.14, 1.10), 0.022, 2.08, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
    _add_box("ACC_TopBracket", (0.0, 0.02, 2.14), (0.085, 0.28, 0.055), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("ACC_BotBracket", (0.0, 0.02, 0.08), (0.085, 0.28, 0.055), mats["steel"], bevel_width=0.006, parent=root)

    # Sliding pulley carriage at pulley_height
    _add_box("ACC_Carriage", (0.0, 0.16, pulley_height), (0.085, 0.11, 0.14), mats["steel"], bevel_width=0.007, parent=root)
    _add_cyl("ACC_PopPin", (0.062, 0.16, pulley_height), 0.014, 0.045, mats["accent"],
             verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    _add_cyl("ACC_PulleyWheel", (0.0, 0.25, pulley_height), 0.052, 0.022, mats["chrome"],
             verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    _add_cyl("ACC_PulleyHub", (0.0, 0.25, pulley_height), 0.018, 0.042, mats["steel"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_box(f"ACC_Plate_{i}", (0.0, -0.12, pz), (0.32, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("ACC_WeightPin", (0.0, -0.055, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # World-space anchor right at the front lip of the pulley wheel
    bpy.context.view_layer.update()
    local_exit = Vector((0.0, 0.29, pulley_height))
    world_exit = root.matrix_world @ local_exit
    pulley_anchor = b["create_empty"]("ACC_PulleyAnchor", world_exit)
    return root, pulley_anchor


def build_utility_bench(b, location=(0.0, 0.0, 0.0)):
    """Seated upright utility bench with short low-mid backrest (top at Z=0.92m) so overhead DB clears cleanly."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("UtilityBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Frame base
    _add_box("UB_Spine", (0.0, 0.02, 0.036), (0.075, 0.86, 0.056), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("UB_FrontFoot", (0.0, -0.36, 0.030), (0.48, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("UB_RearFoot", (0.0, 0.42, 0.030), (0.56, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        _add_box(f"UB_CapF_{sx}", (sx * 0.24, -0.36, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        _add_box(f"UB_CapR_{sx}", (sx * 0.28, 0.42, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # Seat support post & contoured leather seat pad (top at Z=0.48m)
    _add_box("UB_SeatPost", (0.0, -0.04, 0.24), (0.072, 0.072, 0.40), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("UB_SeatPad", (0.0, -0.04, 0.45), (0.34, 0.40, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Short backrest post & low-back leather pad (slight 6 deg recline, top at Z=0.91m)
    _add_box("UB_BackPost", (0.0, 0.24, 0.44), (0.068, 0.068, 0.78), mats["steel"], bevel_width=0.006,
             rot=(math.radians(-6), 0, 0), parent=root)
    _add_box("UB_BackPad", (0.0, 0.19, 0.72), (0.29, 0.065, 0.40), mats["leather"], bevel_width=0.018, segments=4,
             rot=(math.radians(-6), 0, 0), parent=root)
    _add_cyl("UB_Knob", (0.0, 0.285, 0.36), 0.016, 0.04, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)
    return root


def build_assisted_dip_machine(b, location=(0.0, 0.0, 0.0), pad_z_init=0.80):
    """Commercial assisted dip machine with weight tower, parallel narrow handles, guide rails & animated knee pad."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("AssistedDipRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    _add_box("AD_BaseFront", (0.0, -0.66, 0.032), (0.94, 0.38, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_box(f"AD_BaseRunner_{sx}", (sx * 0.40, -0.10, 0.032), (0.082, 1.18, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        # Side step-up platforms
        _add_box(f"AD_StepLow_{sx}", (sx * 0.40, 0.26, 0.26), (0.14, 0.28, 0.032), mats["rubber"], bevel_width=0.006, parent=root)
        _add_box(f"AD_StepPost_{sx}", (sx * 0.40, 0.26, 0.14), (0.055, 0.055, 0.22), mats["steel"], bevel_width=0.005, parent=root)

    # Front weight stack tower (at Y = -0.72)
    for sx in (-1, 1):
        _add_box(f"AD_TowerPost_{sx}", (sx * 0.26, -0.72, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"AD_TowerRod_{sx}", (sx * 0.12, -0.72, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_box("AD_TowerTop", (0.0, -0.72, 2.20), (0.62, 0.090, 0.084), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.056
        _add_box(f"AD_Plate_{i}", (0.0, -0.72, pz), (0.36, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("AD_Pin", (0.0, -0.655, 0.16 + 6 * 0.056), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Twin side dip stanchions + narrow parallel dip handles at X = ±0.27, Z = 1.25
    for sx in (-1, 1):
        _add_box(f"AD_SidePost_{sx}", (sx * 0.40, -0.22, 0.72), (0.074, 0.074, 1.36), mats["steel"], bevel_width=0.007, parent=root)
        _add_box(f"AD_TieBar_{sx}", (sx * 0.34, -0.47, 1.22), (0.062, 0.56, 0.062), mats["steel"], bevel_width=0.006, parent=root)
        # Inward bracket to narrow triceps handle spacing (X = ±0.27)
        _add_box(f"AD_HandleBracket_{sx}", (sx * 0.335, -0.18, 1.25), (0.14, 0.055, 0.050), mats["steel"], bevel_width=0.006, parent=root)
        # Chrome dip bar core + matte rubber grip sleeve running along Y from -0.18 to +0.26
        _add_cyl(f"AD_HandleCore_{sx}", (sx * 0.27, 0.04, 1.25), 0.017, 0.44, mats["chrome"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root)
        _add_cyl(f"AD_HandleGrip_{sx}", (sx * 0.27, 0.05, 1.25), 0.022, 0.34, mats["rubber"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.005, parent=root)

    # Vertical chrome guide rails for the kneeling counterweight platform (at Y = -0.34)
    for sx in (-1, 1):
        _add_cyl(f"AD_KneeRail_{sx}", (sx * 0.16, -0.34, 0.68), 0.015, 1.24, mats["chrome"], verts=20, bevel_width=0.001, parent=root)
    _add_box("AD_RailTop", (0.0, -0.34, 1.30), (0.44, 0.055, 0.050), mats["steel"], bevel_width=0.006, parent=root)

    # Animated kneeling counterweight pad controller (top surface at pad_ctrl.location.z)
    pad_ctrl = b["create_empty"]("AD_KneePadCtrl", (0.0, 0.0, pad_z_init))
    _add_box("AD_KneeCarriage", (0.0, -0.34, -0.055), (0.40, 0.085, 0.095), mats["steel"], bevel_width=0.006, parent=pad_ctrl)
    _add_box("AD_KneeArm", (0.0, -0.12, -0.055), (0.095, 0.46, 0.055), mats["steel"], bevel_width=0.006, parent=pad_ctrl)
    _add_box("AD_KneePad", (0.0, 0.08, -0.032), (0.42, 0.30, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=pad_ctrl)
    _add_box("AD_KneeTrim", (0.0, 0.23, -0.032), (0.36, 0.010, 0.012), mats["accent"], bevel_width=0.002, parent=pad_ctrl)

    return root, pad_ctrl


def build_seated_triceps_machine(b, location=(0.0, 0.0, 0.0), pivot_yz=(-0.26, 1.00)):
    """Commercial selectorized seated triceps extension machine with elbow deck, cam pivot axle & rotating handle arms."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("SeatedTricepsMachRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    py, pz = pivot_yz

    # Heavy base frame running from front foot (-0.64) to rear weight tower (+0.78)
    _add_box("STM_BaseSpine", (0.0, 0.08, 0.032), (0.11, 1.48, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("STM_FrontFoot", (0.0, -0.60, 0.030), (0.64, 0.08, 0.058), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("STM_RearFoot", (0.0, 0.76, 0.030), (0.68, 0.08, 0.058), mats["steel"], bevel_width=0.007, parent=root)

    # Seat & upright backrest (seat top at Z = 0.48m)
    _add_box("STM_SeatPost", (0.0, 0.00, 0.24), (0.076, 0.076, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("STM_SeatPad", (0.0, -0.02, 0.45), (0.36, 0.38, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    _add_box("STM_BackPost", (0.0, 0.25, 0.62), (0.072, 0.072, 1.12), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("STM_BackPad", (0.0, 0.20, 0.88), (0.31, 0.065, 0.56), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Front arm-deck stanchion + cushioned angled elbow pad (supports elbows right at pivot_yz!)
    _add_box("STM_ArmPost", (0.0, py - 0.10, pz * 0.48), (0.078, 0.078, pz * 0.92), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("STM_ArmDeckBracket", (0.0, py + 0.04, pz - 0.095), (0.48, 0.28, 0.042), mats["steel"], bevel_width=0.006,
             rot=(math.radians(10), 0, 0), parent=root)
    # Contoured leather elbow support pad (top surface sits right under elbows at Z ≈ pz - 0.038)
    _add_box("STM_ElbowPad", (0.0, py + 0.05, pz - 0.068), (0.56, 0.26, 0.060), mats["leather"], bevel_width=0.018, segments=4,
             rot=(math.radians(10), 0, 0), parent=root)

    # Side pivot stanchions + cyan cam pivot hubs aligned exactly on (py, pz)!
    for sx in (-1, 1):
        _add_box(f"STM_PivotArm_{sx}", (sx * 0.34, py, pz - 0.14), (0.048, 0.058, 0.28), mats["steel"], bevel_width=0.005, parent=root)
        _add_box(f"STM_PivotCross_{sx}", (sx * 0.18, py - 0.06, pz - 0.24), (0.36, 0.055, 0.055), mats["steel"], bevel_width=0.005, parent=root)
        _add_cyl(f"STM_PivotHub_{sx}", (sx * 0.34, py, pz), 0.048, 0.044, mats["steel"],
                 verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)
        _add_cyl(f"STM_PivotAccent_{sx}", (sx * 0.365, py, pz), 0.022, 0.012, mats["accent"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Rear selectorized weight stack tower (at Y = +0.72)
    for sx in (-1, 1):
        _add_box(f"STM_TowerPost_{sx}", (sx * 0.24, 0.72, 0.88), (0.068, 0.068, 1.68), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"STM_GuideRod_{sx}", (sx * 0.11, 0.72, 0.84), 0.011, 1.52, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_box("STM_TowerTop", (0.0, 0.72, 1.72), (0.56, 0.088, 0.080), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(11):
        wpz = 0.16 + i * 0.055
        _add_box(f"STM_Plate_{i}", (0.0, 0.72, wpz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("STM_WeightPin", (0.0, 0.655, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Pivoting lever arms + ergonomic rubber handles rotating cleanly around (0, py, pz)
    pivot_ctrl = b["create_empty"]("STM_PivotCtrl", (0.0, py, pz))
    for sx in (-1, 1):
        # Side steel lever bar rising from pivot axle (Z=0) to handle level (Z=+0.268)
        _add_box(f"STM_Lever_{sx}", (sx * 0.30, 0.0, 0.135), (0.036, 0.042, 0.285), mats["steel"], bevel_width=0.005, parent=pivot_ctrl)
        # Inward chrome handle shaft & ergonomic rubber grip centered at X = ±0.21, Z = +0.268
        _add_cyl(f"STM_HandleCore_{sx}", (sx * 0.225, 0.0, 0.268), 0.015, 0.16, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pivot_ctrl)
        _add_cyl(f"STM_HandleGrip_{sx}", (sx * 0.21, 0.0, 0.268), 0.020, 0.125, mats["rubber"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=pivot_ctrl)
        _add_cyl(f"STM_HandleCap_{sx}", (sx * 0.145, 0.0, 0.268), 0.024, 0.014, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pivot_ctrl)

    return root, pivot_ctrl


def build_ez_curl_bar(b, name="EZCurlBar"):
    """Commercial cambered W-shaped EZ-curl barbell with inner angled grips, chrome collars & rubber plates."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    # Cambered W-profile points in (X, Y) plane (Z = 0), bar runs along X, camber bows along Y!
    pts = [
        Vector((-0.44, 0.00, 0.0)),
        Vector((-0.26, 0.00, 0.0)),
        Vector((-0.18, 0.048, 0.0)),
        Vector((-0.07, -0.028, 0.0)),
        Vector((0.00, 0.018, 0.0)),
        Vector((0.07, -0.028, 0.0)),
        Vector((0.18, 0.048, 0.0)),
        Vector((0.26, 0.00, 0.0)),
        Vector((0.44, 0.00, 0.0)),
    ]

    for idx in range(len(pts) - 1):
        a, c = pts[idx], pts[idx + 1]
        mid = (a + c) * 0.5
        vec = c - a
        length = vec.length + 0.012
        quat = vec.normalized().to_track_quat("Z", "Y")
        _add_cyl(f"{name}_Seg_{idx}", mid, 0.0145, length, mats["chrome"],
                 verts=20, rot=quat.to_euler(), bevel_width=0.001, parent=root)

    # Dark rubberized knurled grip accents on inner angled grip segments (idx 2 and 5)
    for idx in (2, 5):
        a, c = pts[idx], pts[idx + 1]
        mid = (a + c) * 0.5
        vec = c - a
        quat = vec.normalized().to_track_quat("Z", "Y")
        _add_cyl(f"{name}_Grip_{idx}", mid, 0.017, vec.length * 0.78, mats["rubber"],
                 verts=20, rot=quat.to_euler(), bevel_width=0.002, parent=root)

    # Outer Olympic sleeves, collars & beveled rubber weight plates
    for sx in (-1, 1):
        _add_cyl(f"{name}_Sleeve_{sx}", (sx * 0.53, 0.0, 0.0), 0.024, 0.19, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl(f"{name}_InnerCollar_{sx}", (sx * 0.445, 0.0, 0.0), 0.036, 0.022, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        # Main rubber plate (10kg / 25lb commercial bumper look)
        _add_cyl(f"{name}_Plate1_{sx}", (sx * 0.485, 0.0, 0.0), 0.145, 0.044, mats["rubber"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=root)
        _add_cyl(f"{name}_PlateTrim_{sx}", (sx * 0.508, 0.0, 0.0), 0.068, 0.004, mats["accent"],
                 verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        # Secondary smaller outer plate
        _add_cyl(f"{name}_Plate2_{sx}", (sx * 0.530, 0.0, 0.0), 0.108, 0.032, mats["rubber"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=root)
        # Spring/lock outer clamp collar
        _add_cyl(f"{name}_OuterCollar_{sx}", (sx * 0.562, 0.0, 0.0), 0.034, 0.026, mats["steel"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    return root


# =============================================================================
# 9 NEW TRICEPS EXERCISE RECIPES
# =============================================================================

def build_straight_bar_triceps_pushdown(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    _, pulley_anchor = b["build_cable_tower"](location=(0.0, -0.82, 0.0))

    arm.location = Vector((0.0, 0.16, -0.025))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # Slight 10-deg athletic hip hinge + soft knees
    b["set_pose_bone_rot"](arm, "pelvis", (6, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-9, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, 0.10, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.24, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.55, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.45, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.24, 0.65, 0.72))
    ik["Pole_Elbow_R"].location = Vector((-0.24, 0.65, 0.72))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Short straight chrome bar attached to pulley cable; hands locked shoulder-width on bar grips
    bar_ctrl = b["create_empty"]("StraightBarCtrl", (0.0, -0.22, 1.24))
    build_straight_pushdown_bar(b, bar_ctrl, pulley_anchor)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.155, 0.015, 0.0))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.155, 0.015, 0.0))

    # F1=top (~100 deg flexion), F25=full bottom extension (~172 deg across front of upper thighs)
    b["keyframe_obj_loc"](bar_ctrl, 1,  (0.0, -0.21, 1.26))
    b["keyframe_obj_loc"](bar_ctrl, 13, (0.0, -0.24, 1.07))
    b["keyframe_obj_loc"](bar_ctrl, 25, (0.0, -0.10, 0.89))
    b["keyframe_obj_loc"](bar_ctrl, 37, (0.0, -0.24, 1.07))
    b["keyframe_obj_loc"](bar_ctrl, 49, (0.0, -0.21, 1.26))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.50), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((1.96, 0.85, 1.38), (0.0, -0.22, 1.04), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 25],
        "label": EXERCISE_LABELS["straight-bar-triceps-pushdown"],
    }


def build_overhead_cable_rope_triceps_extension(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("abs", "front_delt"),
    )
    _set_secondary_glow(mat, 0.46)

    # Adjustable cable column BEHIND athlete at Y=+0.95 facing -Y, pulley set at mid-torso/chest height (1.30m)
    _, pulley_anchor = build_adjustable_cable_column(b, location=(0.0, 0.95, 0.0), rot_z=math.pi, pulley_height=1.30)

    # Athlete stands facing -Y (away from column) in staggered split stance with ~26 deg forward hinge
    arm.location = Vector((0.0, -0.12, -0.035))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "pelvis", (14, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (5, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (5, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-12, 0, 0))

    # Stable split stance
    ik["IK_Foot_L"].location = Vector((0.18, -0.40, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.14, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.95, 0.52))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.40, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_r", (14, 0, 0))

    # Elbows stay pointed forward & up alongside head!
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.20, -1.05, 1.25))
    ik["Pole_Elbow_R"].location = Vector((-0.20, -1.05, 1.25))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Braided rope running from pulley behind athlete over shoulder/neck to hands
    knot_ctrl = b["create_empty"]("OH_RopeKnot", (0.0, -0.14, 1.50))
    grip_l = b["create_empty"]("OH_RopeGrip_L", (0.0, 0.0, 0.0), parent=ik["IK_Hand_L"])
    grip_r = b["create_empty"]("OH_RopeGrip_R", (0.0, 0.0, 0.0), parent=ik["IK_Hand_R"])
    grip_l.location = Vector((0.0, 0.02, -0.01))
    grip_r.location = Vector((0.0, 0.02, -0.01))
    b["build_tricep_rope_rig"](pulley_anchor, knot_ctrl, grip_l, grip_r)

    # Shoulders around (±0.20, -0.34, 1.36); pinned elbows around (±0.18, -0.52, 1.52)
    # F1 = deep behind-head stretch, F25 = full forward-upward overhead lockout!
    b["keyframe_obj_loc"](knot_ctrl, 1,  (0.0, -0.14, 1.50))
    b["keyframe_obj_loc"](knot_ctrl, 13, (0.0, -0.44, 1.62))
    b["keyframe_obj_loc"](knot_ctrl, 25, (0.0, -0.66, 1.56))
    b["keyframe_obj_loc"](knot_ctrl, 37, (0.0, -0.44, 1.62))
    b["keyframe_obj_loc"](knot_ctrl, 49, (0.0, -0.14, 1.50))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        b["keyframe_obj_loc"](h, 1,  (sx * 0.12, -0.24, 1.57))
        b["keyframe_obj_loc"](h, 13, (sx * 0.14, -0.53, 1.67))
        b["keyframe_obj_loc"](h, 25, (sx * 0.18, -0.77, 1.59))
        b["keyframe_obj_loc"](h, 37, (sx * 0.14, -0.53, 1.67))
        b["keyframe_obj_loc"](h, 49, (sx * 0.12, -0.24, 1.57))

    b["keyframe_muscle_pulse"](mat, [(1, 1.20), (13, 1.60), (25, 2.15), (37, 1.55), (49, 1.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.48, -0.48, 1.56), (0.0, -0.06, 1.16), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 25],
        "label": EXERCISE_LABELS["overhead-cable-rope-triceps-extension"],
    }


def build_seated_dumbbell_overhead_triceps_extension(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("front_delt", "abs"),
    )
    _set_secondary_glow(mat, 0.45)

    build_utility_bench(b, location=(0.0, 0.0, 0.0))

    # Seated tall on utility bench
    arm.location = Vector((0.0, -0.02, -0.40))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (4, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.20, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.22, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.22, -0.95, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Elbows stay tucked forward & upright beside ears
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.16, -0.52, 1.68))
    ik["Pole_Elbow_R"].location = Vector((-0.16, -0.52, 1.68))

    b["set_finger_grip"](arm, "l", 0.72)
    b["set_finger_grip"](arm, "r", 0.72)

    # Single vertical hex dumbbell cupped under top inner plate by both hands
    db_ctrl = b["create_empty"]("OH_DB_Ctrl", (0.0, 0.06, 1.48))
    db = b["build_hex_dumbbell"]("OverheadDB", scale=1.00)
    _attach_prop(db, db_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 90, 0))

    # Hands cup snugly underneath top hex head (top head center at local z = +0.13)
    ik["IK_Hand_L"].parent = db_ctrl
    ik["IK_Hand_L"].location = Vector((0.068, -0.015, 0.055))
    ik["IK_Hand_R"].parent = db_ctrl
    ik["IK_Hand_R"].location = Vector((-0.068, -0.015, 0.055))

    # F1=top peak lockout overhead, F25=deep behind-neck stretch (vertical DB hanging behind neck!)
    b["keyframe_obj_loc"](db_ctrl, 1,  (0.0, 0.06, 1.48))
    b["keyframe_obj_loc"](db_ctrl, 13, (0.0, 0.11, 1.33))
    b["keyframe_obj_loc"](db_ctrl, 25, (0.0, 0.13, 1.15))
    b["keyframe_obj_loc"](db_ctrl, 37, (0.0, 0.11, 1.33))
    b["keyframe_obj_loc"](db_ctrl, 49, (0.0, 0.06, 1.48))

    b["keyframe_obj_rot"](db_ctrl, 1,  (0, 0, 0))
    b["keyframe_obj_rot"](db_ctrl, 13, (4, 0, 0))
    b["keyframe_obj_rot"](db_ctrl, 25, (8, 0, 0))
    b["keyframe_obj_rot"](db_ctrl, 37, (4, 0, 0))
    b["keyframe_obj_rot"](db_ctrl, 49, (0, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.15), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.15)])
    b["smooth_all_actions"]()

    # Elevated side-rear 3/4 view showcasing glowing cyan triceps + vertical hex dumbbell + generous headroom
    b["setup_camera"]((2.12, 0.72, 1.62), (0.0, 0.04, 1.12), lens=45.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [25, 1],
        "label": EXERCISE_LABELS["seated-dumbbell-overhead-triceps-extension"],
    }


def build_dumbbell_triceps_kickback(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("rear_delt", "abs"),
    )
    _set_secondary_glow(mat, 0.46)

    b["build_flat_bench"](location=(0.0, 0.0, 0.0))

    # Three-point horizontal hinge over bench: +82 deg X tilts head toward -Y, chest down toward bench (-Z)
    arm.rotation_euler = Euler((math.radians(82.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((-0.11, 1.22, 0.76))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # Neutral flat back, head aligned neutrally looking slightly forward-down
    b["set_pose_bone_rot"](arm, "spine_01", (-3, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-28, 0, 0))

    # Left knee anchored firmly on bench pad, left shin resting back along bench; right foot grounded on floor!
    ik["IK_Foot_L"].location = Vector((0.02, 0.64, 0.485))
    ik["Pole_Knee_L"].location = Vector((0.02, 0.16, 0.10))
    ik["IK_Foot_R"].location = Vector((-0.34, 0.34, 0.074))
    ik["Pole_Knee_R"].location = Vector((-0.36, -0.35, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (38, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (6, 0, 0))

    # Left palm braced squarely on front of flat bench pad (Z=0.45m)
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.04, -0.28, 0.472))
    ik["Pole_Elbow_L"].location = Vector((0.25, 0.15, 0.72))

    # Right upper arm locked parallel to torso beside ribs; elbow stays frozen high!
    ik["Pole_Elbow_R"].location = Vector((-0.38, 0.52, 1.48))

    b["set_finger_grip"](arm, "l", 0.10)
    b["set_finger_grip"](arm, "r", 0.92)

    # Light hex dumbbell attached squarely in right palm
    db_r = b["build_hex_dumbbell"]("KickbackDB", scale=0.86)
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 90))

    # F1=90 deg vertical hang, F25=full backward horizontal lockout (~174 deg)!
    h_r = ik["IK_Hand_R"]
    b["keyframe_obj_loc"](h_r, 1,  (-0.34, 0.05, 0.69))
    b["keyframe_obj_loc"](h_r, 13, (-0.34, 0.22, 0.78))
    b["keyframe_obj_loc"](h_r, 25, (-0.34, 0.30, 0.96))
    b["keyframe_obj_loc"](h_r, 37, (-0.34, 0.22, 0.78))
    b["keyframe_obj_loc"](h_r, 49, (-0.34, 0.05, 0.69))

    # Keep dumbbell handle aligned naturally perpendicular to forearm along pendulum
    b["keyframe_obj_rot"](h_r, 1,  (0, 0, 0))
    b["keyframe_obj_rot"](h_r, 13, (40, 0, 0))
    b["keyframe_obj_rot"](h_r, 25, (84, 0, 0))
    b["keyframe_obj_rot"](h_r, 37, (40, 0, 0))
    b["keyframe_obj_rot"](h_r, 49, (0, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    # Right side profile (-X side) showing flat back, bench support, pendulum arc & glowing triceps!
    b["setup_camera"]((-2.18, -0.10, 1.12), (-0.10, 0.02, 0.68), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 25],
        "label": EXERCISE_LABELS["dumbbell-triceps-kickback"],
    }


def build_lying_dumbbell_triceps_extension(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    b["build_flat_bench"](location=(0.0, 0.0, 0.0))

    # Proven supine flat-bench posture
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-3, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (6, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.23, -0.78, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.78, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.26, -0.75, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.75, 0.85))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (-12, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (-12, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Neutral palms-in hex dumbbells (handle along Y)
    db_l = b["build_hex_dumbbell"]("LyingDB_L", scale=0.92)
    db_r = b["build_hex_dumbbell"]("LyingDB_R", scale=0.92)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, 0.032), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.032), local_rot_deg=(0, 0, 90))

    # Upper arms stay tilted ~10 deg back (+Y) for constant tension; forearms hinge beside ears!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        p.location = Vector((sx * 0.22, -0.18, 1.38))

        b["keyframe_obj_loc"](h, 1,  (sx * 0.215, 0.37, 1.08))
        b["keyframe_obj_loc"](h, 13, (sx * 0.215, 0.52, 0.94))
        b["keyframe_obj_loc"](h, 25, (sx * 0.22,  0.54, 0.67))
        b["keyframe_obj_loc"](h, 37, (sx * 0.215, 0.52, 0.94))
        b["keyframe_obj_loc"](h, 49, (sx * 0.215, 0.37, 1.08))

        # Tilt neutral dumbbells gently with forearm angle
        b["keyframe_obj_rot"](h, 1,  (0, 0, 0))
        b["keyframe_obj_rot"](h, 13, (24, 0, 0))
        b["keyframe_obj_rot"](h, 25, (48, 0, 0))
        b["keyframe_obj_rot"](h, 37, (24, 0, 0))
        b["keyframe_obj_rot"](h, 49, (0, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.15), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.15)])
    b["smooth_all_actions"]()

    # 3/4 side-head angle showcasing glowing posterior/lateral triceps + dumbbells beside ears
    b["setup_camera"]((1.94, 0.85, 1.55), (0.0, 0.14, 0.68), lens=48.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [25, 1],
        "label": EXERCISE_LABELS["lying-dumbbell-triceps-extension"],
    }


def build_assisted_triceps_dip_machine(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    _set_secondary_glow(mat, 0.50)

    _, pad_ctrl = build_assisted_dip_machine(b, location=(0.0, 0.0, 0.0), pad_z_init=0.80)

    # Start at top lockout (F1)
    arm.location = Vector((0.0, 0.02, 0.30))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # Nearly upright triceps-focused dip posture (~6 deg lean), shoulders depressed
    b["set_pose_bone_rot"](arm, "pelvis", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-5, 0, 0))

    # Fixed hands gripping narrow parallel dip bars at X = ±0.27, Y = 0.04, Z = 1.26
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.27, 0.04, 1.26))
    ik["IK_Hand_R"].location = Vector((-0.27, 0.04, 1.26))
    ik["Pole_Elbow_L"].location = Vector((0.30, 0.85, 1.56))
    ik["Pole_Elbow_R"].location = Vector((-0.30, 0.85, 1.56))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (35, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (35, 0, 0))

    # Vertical dip travel: 0.21m down (F1 top lockout -> F25 90-deg dip bottom -> F49 top)
    dz_map = {1: 0.0, 13: -0.105, 25: -0.21, 37: -0.105, 49: 0.0}
    for f, dz in dz_map.items():
        b["keyframe_obj_loc"](arm, f, (0.0, 0.02 + (-dz * 0.10), 0.30 + dz))
        b["keyframe_obj_loc"](pad_ctrl, f, (0.0, 0.0, 0.80 + dz))
        # Knees rest dead-center on moving counterweight pad; shins folded back neatly
        b["keyframe_obj_loc"](ik["IK_Foot_L"], f, (0.14, 0.44, 0.88 + dz))
        b["keyframe_obj_loc"](ik["IK_Foot_R"], f, (-0.14, 0.44, 0.88 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_L"], f, (0.15, -0.55, 0.78 + dz))
        b["keyframe_obj_loc"](ik["Pole_Knee_R"], f, (-0.15, -0.55, 0.78 + dz))

    b["keyframe_muscle_pulse"](mat, [(1, 2.15), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.15)])
    b["smooth_all_actions"]()

    # Side-rear 3/4 view showcasing glowing cyan triceps, vertical elbows, moving knee pad & generous headroom
    b["setup_camera"]((2.45, 1.15, 1.72), (0.0, -0.14, 1.24), lens=44.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [25, 1],
        "label": EXERCISE_LABELS["assisted-triceps-dip-machine"],
    }


def build_seated_triceps_extension_machine(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    pivot_y, pivot_z = -0.25, 0.97
    _, pivot_ctrl = build_seated_triceps_machine(b, location=(0.0, 0.0, 0.0), pivot_yz=(pivot_y, pivot_z))

    # Seated upright against backrest
    arm.location = Vector((0.0, 0.02, -0.40))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (2, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, -0.42, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, -0.42, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.92, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.92, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Elbows press down solidly onto angled elbow pad aligned with cam pivot axle
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.22, pivot_y, 0.30))
    ik["Pole_Elbow_R"].location = Vector((-0.22, pivot_y, 0.30))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Lock hands snugly onto the dual pivoting machine handles
    ik["IK_Hand_L"].parent = pivot_ctrl
    ik["IK_Hand_L"].location = Vector((0.205, 0.0, 0.265))
    ik["IK_Hand_R"].parent = pivot_ctrl
    ik["IK_Hand_R"].location = Vector((-0.205, 0.0, 0.265))

    # F1 = deep elbow flexion (~112 deg near shoulders), F25 = full forward-downward cam extension (~172 deg)
    b["keyframe_obj_rot"](pivot_ctrl, 1,  (-6, 0, 0))
    b["keyframe_obj_rot"](pivot_ctrl, 13, (46, 0, 0))
    b["keyframe_obj_rot"](pivot_ctrl, 25, (98, 0, 0))
    b["keyframe_obj_rot"](pivot_ctrl, 37, (46, 0, 0))
    b["keyframe_obj_rot"](pivot_ctrl, 49, (-6, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    # Side-profile 3/4 view showcasing glowing triceps underside, cam pivot hub, downward press arc & stack
    b["setup_camera"]((2.15, -0.52, 1.24), (0.0, 0.02, 0.88), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 25],
        "label": EXERCISE_LABELS["seated-triceps-extension-machine"],
    }


def build_bench_triceps_dip(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("front_delt", "mid_chest"),
    )
    _set_secondary_glow(mat, 0.32)

    # Commercial flat bench rotated 90 deg so long front edge lies along X at Y = +0.09m, top Z = 0.45m
    b["build_flat_bench"](location=(0.0, 0.24, 0.0), rot_z=math.pi / 2)

    # Top lockout posture right in front of bench edge
    arm.location = Vector((0.0, -0.06, -0.51))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "pelvis", (-6, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-2, 0, 0))

    # Feet planted flat on floor in front with ~90-deg knee bend
    ik["IK_Foot_L"].location = Vector((0.16, -0.62, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.62, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.62, 0.90))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.62, 0.90))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Hands planted shoulder-width on front edge of bench pad (Z=0.45m), elbows driving straight back
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.23, 0.11, 0.468))
    ik["IK_Hand_R"].location = Vector((-0.23, 0.11, 0.468))
    ik["Pole_Elbow_L"].location = Vector((0.26, 0.85, 0.78))
    ik["Pole_Elbow_R"].location = Vector((-0.26, 0.85, 0.78))

    b["set_finger_grip"](arm, "l", 0.25)
    b["set_finger_grip"](arm, "r", 0.25)

    # Smooth vertical dip grazing front of bench (F1 top lockout -> F25 90-deg dip bottom -> F49 top)
    b["keyframe_obj_loc"](arm, 1,  (0.0, -0.06, -0.51))
    b["keyframe_obj_loc"](arm, 13, (0.0, -0.07, -0.61))
    b["keyframe_obj_loc"](arm, 25, (0.0, -0.08, -0.71))
    b["keyframe_obj_loc"](arm, 37, (0.0, -0.07, -0.61))
    b["keyframe_obj_loc"](arm, 49, (0.0, -0.06, -0.51))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.55), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    # Side-rear 3/4 angle showcasing glowing cyan triceps horseshoe, elbows tucked straight back & 90-deg knees
    b["setup_camera"]((1.94, 0.42, 1.16), (0.0, -0.10, 0.56), lens=48.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [25, 1],
        "label": EXERCISE_LABELS["bench-triceps-dip"],
    }


def build_ez_bar_skull_crusher(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    b["build_flat_bench"](location=(0.0, 0.0, 0.0))

    # Supine on flat bench
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-3, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (6, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.23, -0.78, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.78, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.26, -0.75, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.75, 0.85))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (-12, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (-12, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.21, -0.18, 1.38))
    ik["Pole_Elbow_R"].location = Vector((-0.21, -0.18, 1.38))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Cambered EZ-curl barbell with hands locked onto inner angled grips
    ez_ctrl = b["create_empty"]("EZBarCtrl", (0.0, 0.37, 1.075))
    ez_bar = build_ez_curl_bar(b, "EZCurlBar")
    _attach_prop(ez_bar, ez_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = ez_ctrl
    ik["IK_Hand_L"].location = Vector((0.135, 0.015, -0.025))
    ik["IK_Hand_R"].parent = ez_ctrl
    ik["IK_Hand_R"].location = Vector((-0.135, 0.015, -0.025))

    # F1 = top lockout tilted ~10 deg back, F25 = deep stretch hovering behind crown of head!
    b["keyframe_obj_loc"](ez_ctrl, 1,  (0.0, 0.37, 1.075))
    b["keyframe_obj_loc"](ez_ctrl, 13, (0.0, 0.54, 0.94))
    b["keyframe_obj_loc"](ez_ctrl, 25, (0.0, 0.61, 0.715))
    b["keyframe_obj_loc"](ez_ctrl, 37, (0.0, 0.54, 0.94))
    b["keyframe_obj_loc"](ez_ctrl, 49, (0.0, 0.37, 1.075))

    b["keyframe_obj_rot"](ez_ctrl, 1,  (8, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 13, (28, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 25, (45, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 37, (28, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 49, (8, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.15), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((1.98, 0.88, 1.56), (0.0, 0.14, 0.68), lens=48.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [25, 1],
        "label": EXERCISE_LABELS["ez-bar-skull-crusher"],
    }


TRICEPS_BUILDERS = {
    "straight-bar-triceps-pushdown": build_straight_bar_triceps_pushdown,
    "overhead-cable-rope-triceps-extension": build_overhead_cable_rope_triceps_extension,
    "seated-dumbbell-overhead-triceps-extension": build_seated_dumbbell_overhead_triceps_extension,
    "dumbbell-triceps-kickback": build_dumbbell_triceps_kickback,
    "lying-dumbbell-triceps-extension": build_lying_dumbbell_triceps_extension,
    "assisted-triceps-dip-machine": build_assisted_triceps_dip_machine,
    "seated-triceps-extension-machine": build_seated_triceps_extension_machine,
    "bench-triceps-dip": build_bench_triceps_dip,
    "ez-bar-skull-crusher": build_ez_bar_skull_crusher,
}


# =============================================================================
# SHEET BUILDER, THUMBNAIL CONVERSION & MANIFEST VERIFICATION (NO BPY NEEDED)
# =============================================================================

def _load_font(size, bold=True):
    from PIL import ImageFont
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        if bold
        else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_qa_sheet(pairs, output_path, header_title, header_sub, panel_size=300):
    """pairs = list of (exercise_id, label, start_png, peak_png). Renders a 2-column-of-pairs (4 panels wide) grid."""
    from PIL import Image, ImageDraw

    cols_of_pairs = 2
    rows = math.ceil(len(pairs) / cols_of_pairs)
    pad = 16
    pair_gap = 8
    card_pad = 10
    card_hdr = 28
    card_w = card_pad * 2 + panel_size * 2 + pair_gap
    card_h = card_hdr + panel_size + card_pad + 20
    header_h = 68

    total_w = pad + cols_of_pairs * (card_w + pad)
    total_h = header_h + rows * (card_h + pad) + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(13, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([pad, 16, pad + 5, 50], fill=(0, 229, 255))
    draw.text((pad + 16, 15), header_title, fill=(242, 246, 255), font=f_title)
    draw.text((pad + 16, 42), header_sub, fill=(130, 148, 175), font=f_sub)

    for idx, (ex_id, label, start_p, peak_p) in enumerate(pairs):
        r = idx // cols_of_pairs
        c = idx % cols_of_pairs
        cx = pad + c * (card_w + pad)
        cy = header_h + r * (card_h + pad)

        draw.rounded_rectangle(
            [cx, cy, cx + card_w, cy + card_h],
            radius=10,
            fill=(15, 19, 27),
            outline=(38, 48, 66),
            width=1,
        )
        draw.text((cx + card_pad, cy + 7), f"{idx + 1:02d}. {label}", fill=(240, 245, 255), font=f_card)

        for p_idx, (img_path, tag) in enumerate(((start_p, "STRETCH / START"), (peak_p, "PEAK CONTRACTION"))):
            px = cx + card_pad + p_idx * (panel_size + pair_gap)
            py = cy + card_hdr
            img = Image.open(img_path).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            canvas.paste(img, (px, py))
            draw.rectangle([px, py, px + panel_size, py + panel_size], outline=(42, 54, 74), width=1)
            tag_col = (0, 229, 255) if p_idx == 1 else (140, 162, 194)
            draw.text((px + 4, py + panel_size + 4), tag, fill=tag_col, font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def save_webp_thumb(src_png, dst_webp, size=640, quality=82):
    try:
        from PIL import Image
    except ImportError:
        subprocess.run(
            [
                "python3", os.path.abspath(__file__),
                "--mode", "webp",
                "--src", src_png,
                "--output", dst_webp,
                "--res", str(size),
                "--quality", str(quality),
            ],
            check=True,
        )
        return
    im = Image.open(src_png).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), Image.Resampling.LANCZOS)
    os.makedirs(os.path.dirname(dst_webp), exist_ok=True)
    im.save(dst_webp, "WEBP", quality=quality)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_mp4(path):
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-show_entries", "stream=width,height,nb_frames,r_frame_rate",
            "-of", "json", path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_ms = int(round(float(info["format"]["duration"]) * 1000))
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "durationMs": dur_ms,
    }


def run_preflight(only_ids, res, samples, output_path):
    import bpy
    pre_dir = "/tmp/preflight_triceps_frames"
    os.makedirs(pre_dir, exist_ok=True)
    ids = only_ids if only_ids else list(TRICEPS_BUILDERS.keys())

    pairs = []
    t_all = time.time()
    for ex_id in ids:
        t0 = time.time()
        scene, meta = TRICEPS_BUILDERS[ex_id](res=res, samples=samples, frame_end=48)
        f_start, f_peak = meta["qa_frames"]
        p_start = os.path.join(pre_dir, f"{ex_id}_start.png")
        p_peak = os.path.join(pre_dir, f"{ex_id}_peak.png")
        for fnum, fpath in ((f_start, p_start), (f_peak, p_peak)):
            scene.frame_set(fnum)
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_OK {ex_id} (frames {f_start},{f_peak}) in {time.time() - t0:.2f}s", flush=True)
        pairs.append((ex_id, meta["label"], p_start, p_peak))

    # Stitch sheet via system python3 (which has Pillow installed)
    subprocess.run(
        [
            "python3", os.path.abspath(__file__),
            "--mode", "stitch-preflight",
            "--res", str(res),
            "--samples", str(samples),
            "--output", output_path,
        ],
        check=True,
    )
    print(f"PREFLIGHT_TOTAL {len(ids)} exercises in {time.time() - t_all:.2f}s", flush=True)


def run_stitch_preflight(res, samples, output_path):
    pre_dir = "/tmp/preflight_triceps_frames"
    pairs = []
    for ex_id in TRICEPS_BUILDERS.keys():
        p_start = os.path.join(pre_dir, f"{ex_id}_start.png")
        p_peak = os.path.join(pre_dir, f"{ex_id}_peak.png")
        if os.path.exists(p_start) and os.path.exists(p_peak):
            pairs.append((ex_id, EXERCISE_LABELS[ex_id], p_start, p_peak))
    build_qa_sheet(
        pairs,
        output_path,
        "TRICEPS SLICE  •  PRE-FLIGHT VISUAL QA",
        f"Blender 4.2.23 LTS  |  {res}x{res} @ {samples} samples  |  Start/Stretch + Peak Contraction",
        panel_size=280,
    )


def run_render_one(ex_id, res, samples, frames):
    import bpy
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)

    seq_dir = f"/tmp/render_seq_{ex_id}"
    if os.path.exists(seq_dir):
        shutil.rmtree(seq_dir)
    os.makedirs(seq_dir, exist_ok=True)

    t0 = time.time()
    scene, meta = TRICEPS_BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.filepath = os.path.join(seq_dir, "frame_")
    bpy.ops.render.render(animation=True)
    dt_render = time.time() - t0

    f_start, f_peak = meta["qa_frames"]
    hero_frame = meta["hero_frame"]

    start_src = os.path.join(seq_dir, f"frame_{f_start:04d}.png")
    peak_src = os.path.join(seq_dir, f"frame_{f_peak:04d}.png")
    hero_src = os.path.join(seq_dir, f"frame_{hero_frame:04d}.png")

    shutil.copy2(start_src, os.path.join(QA_FRAMES_DIR, f"{ex_id}_start.png"))
    shutil.copy2(peak_src, os.path.join(QA_FRAMES_DIR, f"{ex_id}_peak.png"))

    # Save 640x640 WebP q=82 peak contraction thumbnail
    thumb_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
    save_webp_thumb(hero_src, thumb_dst, size=res, quality=82)

    # Encode seamless 2.00s H.264 MP4
    mp4_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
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
    info = probe_mp4(mp4_dst)
    print(
        f"RENDER_DONE {ex_id}: render={dt_render:.1f}s mp4={os.path.getsize(mp4_dst)}B "
        f"thumb={os.path.getsize(thumb_dst)}B {info['width']}x{info['height']} {info['durationMs']}ms",
        flush=True,
    )


def run_finalize():
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    os.makedirs(MEDIA_QA_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)
    os.makedirs(SLICE_DIR, exist_ok=True)

    # 1. Ensure approved prototype #1 is copied & converted
    proto_mp4 = os.path.join(PROTOTYPES_DIR, "cable_tricep_pushdown.mp4")
    proto_hero = os.path.join(PROTOTYPES_DIR, "cable_tricep_pushdown_hero.png")
    ex1_mp4 = os.path.join(MEDIA_EXERCISES_DIR, "cable-rope-triceps-pushdown.mp4")
    ex1_thumb = os.path.join(MEDIA_EXERCISES_DIR, "cable-rope-triceps-pushdown_thumb.webp")
    shutil.copy2(proto_mp4, ex1_mp4)
    save_webp_thumb(proto_hero, ex1_thumb, size=640, quality=82)

    # Extract start (frame 0) and peak (frame 24, 0-indexed) from prototype mp4 for final 10-exercise QA sheet
    ex1_start = os.path.join(QA_FRAMES_DIR, "cable-rope-triceps-pushdown_start.png")
    ex1_peak = os.path.join(QA_FRAMES_DIR, "cable-rope-triceps-pushdown_peak.png")
    subprocess.run(
        ["ffmpeg", "-y", "-i", ex1_mp4, "-vf", "select=eq(n\\,0)", "-vframes", "1", ex1_start],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    shutil.copy2(proto_hero, ex1_peak)

    # 2. Build final 10-exercise 2-frame QA sheet
    pairs = []
    for ex_id in ALL_TRICEPS_IDS:
        p_start = os.path.join(QA_FRAMES_DIR, f"{ex_id}_start.png")
        p_peak = os.path.join(QA_FRAMES_DIR, f"{ex_id}_peak.png")
        if not (os.path.exists(p_start) and os.path.exists(p_peak)):
            raise FileNotFoundError(f"Missing QA frames for {ex_id}: {p_start}, {p_peak}")
        pairs.append((ex_id, EXERCISE_LABELS[ex_id], p_start, p_peak))

    qa_sheet_path = os.path.join(MEDIA_QA_DIR, "sheet_triceps.png")
    build_qa_sheet(
        pairs,
        qa_sheet_path,
        "OBSIDIAN FIT  •  TRICEPS SLICE FINAL QA SHEET (10/10)",
        "640x640  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW Bloom",
        panel_size=300,
    )

    # 3. Verify all 10 MP4s & WebPs and build triceps_manifest.json
    manifest = []
    for ex_id in ALL_TRICEPS_IDS:
        mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        if not os.path.exists(mp4_path) or not os.path.exists(thumb_path):
            raise FileNotFoundError(f"Missing output for {ex_id}")
        info = probe_mp4(mp4_path)
        assert info["width"] == 640 and info["height"] == 640, f"Bad dims for {ex_id}: {info}"
        assert info["durationMs"] == 2000, f"Bad duration for {ex_id}: {info}"
        manifest.append(
            {
                "id": ex_id,
                "mp4Path": mp4_path,
                "mp4Bytes": os.path.getsize(mp4_path),
                "mp4Sha256": sha256_file(mp4_path),
                "thumbPath": thumb_path,
                "thumbBytes": os.path.getsize(thumb_path),
                "thumbSha256": sha256_file(thumb_path),
                "durationMs": info["durationMs"],
                "width": info["width"],
                "height": info["height"],
            }
        )

    manifest_path = os.path.join(SLICE_DIR, "triceps_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"MANIFEST_SAVED {manifest_path} ({len(manifest)} entries)")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--mode", required=True, choices=["preflight", "stitch-preflight", "webp", "render", "finalize"])
    p.add_argument("--exercise", default=None)
    p.add_argument("--only", default=None, help="Comma-separated exercise IDs for targeted preflight")
    p.add_argument("--src", default=None)
    p.add_argument("--quality", type=int, default=82)
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--output", default="/tmp/preflight_triceps.png")
    return p.parse_args(argv)


def main():
    args = parse_args()
    if args.mode == "preflight":
        only_ids = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else None
        run_preflight(only_ids, res=args.res, samples=args.samples, output_path=args.output)
    elif args.mode == "stitch-preflight":
        run_stitch_preflight(res=args.res, samples=args.samples, output_path=args.output)
    elif args.mode == "webp":
        save_webp_thumb(args.src, args.output, size=args.res, quality=args.quality)
    elif args.mode == "render":
        if not args.exercise or args.exercise not in TRICEPS_BUILDERS:
            raise ValueError(f"Unknown --exercise: {args.exercise}")
        run_render_one(args.exercise, res=args.res, samples=args.samples, frames=args.frames)
    elif args.mode == "finalize":
        run_finalize()


if __name__ == "__main__":
    main()
