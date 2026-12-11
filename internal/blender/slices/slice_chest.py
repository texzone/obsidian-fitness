import os
import sys
import json
import time
import math
import shutil
import hashlib
import argparse
import subprocess

SLICE_DIR = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.dirname(SLICE_DIR)
STORE_ROOT = os.path.dirname(os.path.dirname(BLENDER_DIR))
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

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


# ---------------------------------------------------------------------------
# Chest-specific Commercial Gym Equipment Props (self-contained in slice)
# ---------------------------------------------------------------------------

def build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0):
    """Commercial adjustable incline bench: seat pan angled +12 deg, backrest inclined at incline_deg."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("InclineBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Sturdy base frame & rubberized T-feet
    _add_beveled_box("IB_BaseSpine", (0.0, 0.05, 0.055), (0.080, 1.16, 0.065), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("IB_FrontFoot", (0.0, -0.46, 0.032), (0.48, 0.072, 0.050), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("IB_RearFoot", (0.0, 0.56, 0.032), (0.54, 0.072, 0.050), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"IB_CapF_{sx}", (sx * 0.24, -0.46, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"IB_CapR_{sx}", (sx * 0.27, 0.56, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # Upright pedestals
    _add_beveled_box("IB_SeatPost", (0.0, -0.34, 0.24), (0.068, 0.068, 0.36), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("IB_HingePost", (0.0, -0.04, 0.23), (0.068, 0.068, 0.34), mats["steel"], bevel_width=0.006, parent=root)

    # Angled seat pad (slopes slightly up toward front knee edge so athlete doesn't slide)
    _add_beveled_box("IB_SeatPad", (0.0, -0.24, 0.42), (0.31, 0.34, 0.062), mats["leather"],
                     bevel_width=0.016, segments=4, rot=(math.radians(-12), 0, 0), parent=root)

    # 30-degree inclined backrest pad pivoting cleanly from hinge at (0, -0.02, 0.41)
    ang = math.radians(incline_deg)
    back_len = 0.88
    back_center = Vector((0.0, -0.02 + math.cos(ang) * back_len * 0.5, 0.41 + math.sin(ang) * back_len * 0.5))
    # Rotate around X by +incline_deg so +Y slopes UP (+Z)
    _add_beveled_box("IB_BackPad", tuple(back_center), (0.29, back_len, 0.064), mats["leather"],
                     bevel_width=0.016, segments=4, rot=(ang, 0, 0), parent=root)

    # Chrome telescoping ladder support strut under backrest
    strut_top = create_empty("IB_StrutTop", (0.0, back_center.y + 0.14, back_center.z - 0.02), parent=root)
    strut_bot = create_empty("IB_StrutBot", (0.0, 0.48, 0.08), parent=root)
    create_dynamic_segment("IB_ChromeStrut", strut_bot, strut_top, 0.018, mats["chrome"])

    return root


def build_seated_chest_press_machine(incline_deg=0.0):
    """Commercial selectorized seated chest press (0 deg flat or 28 deg incline) with pivoting press arms."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("ChestPressMachineRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base chassis
    _add_beveled_box("CPM_BaseMain", (0.0, 0.25, 0.032), (0.12, 1.35, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("CPM_FrontFoot", (0.0, -0.34, 0.030), (0.76, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("CPM_RearFoot", (0.0, 0.88, 0.030), (0.76, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat pedestal + leather seat pad (top at Z = 0.48m)
    _add_beveled_box("CPM_SeatPost", (0.0, -0.06, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("CPM_SeatPad", (0.0, -0.06, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Backrest pad (vertical or reclined incline_deg backward toward +Y)
    ang = math.radians(incline_deg)
    back_h = 0.82
    hinge = Vector((0.0, 0.14, 0.48))
    back_c = Vector((0.0, hinge.y + math.sin(ang) * back_h * 0.5, hinge.z + math.cos(ang) * back_h * 0.5))
    # Rotate around X by -ang so +Z tilts toward +Y
    _add_beveled_box("CPM_BackPad", tuple(back_c), (0.30, 0.068, back_h), mats["leather"],
                     bevel_width=0.018, segments=4, rot=(-ang, 0, 0), parent=root)
    _add_beveled_box("CPM_BackSupport", (0.0, back_c.y + 0.065, back_c.z - 0.06), (0.075, 0.070, back_h * 0.85),
                     mats["steel"], bevel_width=0.006, rot=(-ang, 0, 0), parent=root)

    # Rear selectorized weight stack tower (at Y = +0.84m)
    for sx in (-1, 1):
        _add_beveled_box(f"CPM_TowerPost_{sx}", (sx * 0.26, 0.84, 0.98), (0.070, 0.070, 1.90), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"CPM_GuideRod_{sx}", (sx * 0.11, 0.84, 0.92), 0.011, 1.74, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("CPM_TopHeader", (0.0, 0.84, 1.92), (0.60, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"CPM_Plate_{i}", (0.0, 0.84, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("CPM_Pin", (0.0, 0.775, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Overhead cantilevered press-arm pivot boom positioned for true horizontal (0 deg) or 30-deg incline arc
    if incline_deg == 0.0:
        pivot_y = -0.22
        pivot_z = 1.86
        arm_x = 0.45
        handle_y_rel = 0.04
        handle_z_rel = 1.01 - pivot_z
    else:
        pivot_y = 0.44
        pivot_z = 1.76
        arm_x = 0.45
        handle_y_rel = -0.16 - pivot_y
        handle_z_rel = 0.96 - pivot_z

    _add_beveled_box("CPM_OverheadBoom", (0.0, (0.84 + pivot_y) * 0.5, pivot_z + 0.06),
                     (0.085, abs(0.84 - pivot_y) + 0.16, 0.080), mats["steel"], bevel_width=0.007, parent=root)
    _add_cyl("CPM_PivotAxle", (0.0, pivot_y, pivot_z), 0.028, arm_x * 2.0 + 0.08, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    pivot_ctrl = create_empty("CPM_PressPivot", (0.0, pivot_y, pivot_z))

    grip_l = create_empty("CPM_Grip_L", (0.31, handle_y_rel, handle_z_rel), parent=pivot_ctrl)
    grip_r = create_empty("CPM_Grip_R", (-0.31, handle_y_rel, handle_z_rel), parent=pivot_ctrl)

    for sx in (-1, 1):
        # Upper vertical lever arm outside shoulders so it never clips athlete's arms
        _add_beveled_box(f"CPM_ArmVert_{sx}", (sx * arm_x, 0.0, handle_z_rel * 0.5),
                         (0.050, 0.056, abs(handle_z_rel) + 0.04), mats["steel"], bevel_width=0.006, parent=pivot_ctrl)
        if abs(handle_y_rel) > 0.05:
            _add_beveled_box(f"CPM_ArmFwd_{sx}", (sx * arm_x, handle_y_rel * 0.5, handle_z_rel),
                             (0.050, abs(handle_y_rel) + 0.05, 0.054), mats["steel"], bevel_width=0.006, parent=pivot_ctrl)
        # Inward chrome handle bar + matte rubber grip
        _add_cyl(f"CPM_HandleChrome_{sx}", (sx * (arm_x - 0.08), handle_y_rel, handle_z_rel),
                 0.015, 0.18, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pivot_ctrl)
        _add_cyl(f"CPM_HandleGrip_{sx}", (sx * 0.31, handle_y_rel, handle_z_rel),
                 0.020, 0.14, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=pivot_ctrl)

    return root, pivot_ctrl, grip_l, grip_r


def build_pec_deck_machine():
    """Commercial selectorized Pec Deck machine with dual vertical swiveling fly arms."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("PecDeckRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Base frame
    _add_beveled_box("PD_BaseMain", (0.0, 0.26, 0.032), (0.12, 1.32, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("PD_FrontFoot", (0.0, -0.34, 0.030), (0.72, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("PD_RearFoot", (0.0, 0.86, 0.030), (0.72, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat & slim vertical backrest
    _add_beveled_box("PD_SeatPost", (0.0, -0.05, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("PD_SeatPad", (0.0, -0.05, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    _add_beveled_box("PD_BackPost", (0.0, 0.20, 0.84), (0.072, 0.072, 0.84), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("PD_BackPad", (0.0, 0.13, 0.90), (0.24, 0.065, 0.78), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Rear weight stack tower
    for sx in (-1, 1):
        _add_beveled_box(f"PD_TowerPost_{sx}", (sx * 0.25, 0.82, 0.98), (0.068, 0.068, 1.90), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"PD_GuideRod_{sx}", (sx * 0.11, 0.82, 0.92), 0.011, 1.74, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("PD_TopHeader", (0.0, 0.82, 1.92), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"PD_Plate_{i}", (0.0, 0.82, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("PD_Pin", (0.0, 0.755, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Overhead twin swivel bridge positioned cleanly above athlete's shoulders (Y = +0.02, Z = 1.78)
    _add_beveled_box("PD_Boom", (0.0, 0.42, 1.86), (0.085, 0.90, 0.078), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("PD_CrossArm", (0.0, 0.02, 1.84), (0.64, 0.082, 0.072), mats["steel"], bevel_width=0.007, parent=root)

    pivots = {}
    grips = {}
    # Each fly arm swivels around vertical Z axis at (±0.24, 0.02, 1.78) with comfortable 0.40m radius!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _add_cyl(f"PD_CamHub_{side}", (sx * 0.24, 0.02, 1.78), 0.050, 0.090, mats["chrome"], verts=28, bevel_width=0.004, parent=root)
        piv = create_empty(f"PD_Swivel_{side}", (sx * 0.24, 0.02, 1.78))
        # Radial top boom extending outward 0.40m along local ±X
        _add_beveled_box(f"PD_RadialArm_{side}", (sx * 0.20, 0.0, -0.02), (0.42, 0.050, 0.050),
                         mats["steel"], bevel_width=0.006, parent=piv)
        # Long vertical drop bar descending to chest handle height (Z = 1.02m -> local Z = -0.76m)
        _add_cyl(f"PD_DropBar_{side}", (sx * 0.40, 0.0, -0.44), 0.017, 0.86, mats["chrome"],
                 verts=20, bevel_width=0.003, parent=piv)
        # Matte rubber vertical grip sleeve at chest height
        _add_cyl(f"PD_Grip_{side}", (sx * 0.40, 0.0, -0.76), 0.023, 0.22, mats["rubber"],
                 verts=24, bevel_width=0.005, parent=piv)
        grip = create_empty(f"PD_HandGrip_{side}", (sx * 0.40, 0.0, -0.76), parent=piv)
        pivots[side] = piv
        grips[side] = grip

    return root, pivots["L"], pivots["R"], grips["L"], grips["R"]


def build_cable_crossover_towers(pulley_z=1.34, tower_x=1.08, tower_y=0.22):
    """Dual commercial cable crossover columns with adjustable pulley carriages, weight stacks & D-handles."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("CableCrossoverRoot", None)
    bpy.context.scene.collection.objects.link(root)

    anchors = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        cx = sx * tower_x
        # Base foot
        _add_beveled_box(f"CC_Base_{side}", (cx, tower_y, 0.032), (0.36, 0.46, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        # Main vertical slotted column + rear weight stack post
        _add_beveled_box(f"CC_FrontCol_{side}", (cx - sx * 0.06, tower_y - 0.08, 1.12), (0.070, 0.070, 2.18), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box(f"CC_RearCol_{side}", (cx + sx * 0.10, tower_y + 0.08, 1.12), (0.068, 0.068, 2.18), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl(f"CC_SlideRail_{side}", (cx - sx * 0.11, tower_y - 0.10, 1.10), 0.014, 2.04, mats["chrome"], verts=20, bevel_width=0.002, parent=root)

        # Weight stack plates on outer side
        for i in range(10):
            pz = 0.16 + i * 0.056
            _add_beveled_box(f"CC_Plate_{side}_{i}", (cx + sx * 0.03, tower_y + 0.02, pz),
                             (0.14, 0.24, 0.044), mats["rubber"], bevel_width=0.004, segments=2, parent=root)
        _add_cyl(f"CC_Pin_{side}", (cx - sx * 0.04, tower_y + 0.02, 0.16 + 4 * 0.056), 0.010, 0.040, mats["accent"],
                 verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Adjustable pulley carriage + swivel pulley wheel at pulley_z
        _add_beveled_box(f"CC_Carriage_{side}", (cx - sx * 0.11, tower_y - 0.10, pulley_z),
                         (0.072, 0.080, 0.13), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl(f"CC_Pulley_{side}", (cx - sx * 0.16, tower_y - 0.10, pulley_z), 0.048, 0.020, mats["chrome"],
                 verts=28, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root)

        anc = create_empty(f"CC_PulleyAnchor_{side}", (cx - sx * 0.19, tower_y - 0.10, pulley_z))
        anchors[side] = anc

    # Sleek top arch connecting both towers
    _add_beveled_box("CC_TopBridge", (0.0, tower_y + 0.02, 2.22), (tower_x * 2.0 + 0.24, 0.080, 0.076),
                     mats["steel"], bevel_width=0.008, parent=root)

    return root, anchors["L"], anchors["R"]


def attach_d_handle(name, hand_target, pulley_anchor):
    """Sleek commercial single D-handle parented to hand IK target + live taut steel cable to pulley."""
    mats = get_gym_materials()
    grip_center = create_empty(f"{name}_Root", (0.0, 0.0, 0.0), parent=hand_target)
    _add_cyl(f"{name}_Grip", (0.0, 0.0, 0.0), 0.017, 0.125, mats["rubber"], verts=20, bevel_width=0.003, parent=grip_center)
    # Chrome D-ring anchor point slightly toward pulley side
    ring_pt = create_empty(f"{name}_Ring", (0.0, 0.03, 0.0), parent=grip_center)
    _add_cyl(f"{name}_Carabiner", (0.0, 0.0, 0.0), 0.012, 0.032, mats["chrome"], verts=16, bevel_width=0.002, parent=ring_pt)
    create_dynamic_segment(f"{name}_Cable", pulley_anchor, ring_pt, 0.0042, mats["cable"])
    return grip_center


def build_olympic_barbell(bar_ctrl, plate_pairs=1):
    """Loaded commercial Olympic barbell (2.04m shaft, ribbed sleeves, matte bumper plates + cyan ring)."""
    mats = get_gym_materials()
    # Main chrome shaft along X
    _add_cyl("Bar_Shaft", (0.0, 0.0, 0.0), 0.0145, 1.36, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    for sx in (-1, 1):
        # Inner collar flange
        _add_cyl(f"Bar_CollarIn_{sx}", (sx * 0.68, 0.0, 0.0), 0.032, 0.026, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        # Olympic loading sleeve
        _add_cyl(f"Bar_Sleeve_{sx}", (sx * 0.85, 0.0, 0.0), 0.024, 0.34, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        # Matte rubber 20kg bumper plate(s) + subtle cyan trim ring
        for p in range(plate_pairs):
            px = sx * (0.735 + p * 0.062)
            _add_cyl(f"Bar_Plate_{sx}_{p}", (px, 0.0, 0.0), 0.215, 0.052, mats["rubber"],
                     verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=bar_ctrl)
            _add_cyl(f"Bar_PlateHub_{sx}_{p}", (px, 0.0, 0.0), 0.052, 0.056, mats["steel"],
                     verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=bar_ctrl)
        # Outer cyan accent rim ring on outermost plate
        outer_x = sx * (0.735 + (plate_pairs - 1) * 0.062 + 0.027)
        _add_cyl(f"Bar_AccentRing_{sx}", (outer_x, 0.0, 0.0), 0.145, 0.004, mats["accent"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=bar_ctrl)
        # Outer lock collar
        _add_cyl(f"Bar_Lock_{sx}", (sx * (0.735 + plate_pairs * 0.062 + 0.01), 0.0, 0.0), 0.034, 0.036, mats["steel"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
    return bar_ctrl


def build_barbell_bench_rack():
    """Commercial flat bench press station with twin rear rack uprights, J-hooks & safety spotter arms."""
    mats = get_gym_materials()
    bench = build_flat_bench(location=(0.0, 0.0, 0.0))
    root = bpy.data.objects.new("BenchRackRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Rear cross-base connecting twin rack uprights at Y = +0.52m
    _add_beveled_box("BR_CrossBase", (0.0, 0.52, 0.032), (1.28, 0.080, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        # Side floor runners
        _add_beveled_box(f"BR_Runner_{sx}", (sx * 0.58, 0.24, 0.032), (0.075, 0.78, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        # Vertical rack uprights with J-hooks at Z = 1.06m
        _add_beveled_box(f"BR_Upright_{sx}", (sx * 0.58, 0.52, 0.72), (0.072, 0.072, 1.38), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box(f"BR_JHook_{sx}", (sx * 0.58, 0.44, 1.04), (0.062, 0.11, 0.035), mats["chrome"], bevel_width=0.004, parent=root)
        # Horizontal safety spotter arms flanking the bench at Z = 0.61m
        _add_beveled_box(f"BR_Spotter_{sx}", (sx * 0.58, 0.20, 0.61), (0.056, 0.62, 0.048), mats["steel"], bevel_width=0.005, parent=root)
    return bench, root


def build_smith_machine_frame():
    """Commercial Smith machine frame with vertical chrome guide rails, safety stops & centered flat bench."""
    mats = get_gym_materials()
    bench = build_flat_bench(location=(0.0, 0.0, 0.0))
    root = bpy.data.objects.new("SmithMachineRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Wide commercial Smith machine perimeter base & top header
    _add_beveled_box("SM_RearBase", (0.0, 0.62, 0.034), (1.64, 0.085, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("SM_TopFront", (0.0, 0.18, 2.12), (1.64, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("SM_TopRear", (0.0, 0.62, 2.12), (1.64, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)

    for sx in (-1, 1):
        # Side base runners & side top tie beams
        _add_beveled_box(f"SM_BaseSide_{sx}", (sx * 0.76, 0.20, 0.034), (0.085, 1.05, 0.068), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"SM_TopSide_{sx}", (sx * 0.76, 0.40, 2.12), (0.085, 0.54, 0.080), mats["steel"], bevel_width=0.008, parent=root)
        # Rear structural posts
        _add_beveled_box(f"SM_RearPost_{sx}", (sx * 0.76, 0.62, 1.08), (0.078, 0.078, 2.10), mats["steel"], bevel_width=0.007, parent=root)
        # Front slotted rack-hook posts flanking guide rails
        _add_beveled_box(f"SM_HookPost_{sx}", (sx * 0.76, 0.27, 1.08), (0.072, 0.072, 2.10), mats["steel"], bevel_width=0.007, parent=root)
        # Vertical polished chrome linear guide rails at Y = +0.18m (aligned right over mid-chest!)
        _add_cyl(f"SM_GuideRail_{sx}", (sx * 0.66, 0.18, 1.08), 0.018, 2.08, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
        # Lower safety stop collars on rails
        _add_cyl(f"SM_SafetyStop_{sx}", (sx * 0.66, 0.18, 0.62), 0.034, 0.070, mats["rubber"], verts=24, bevel_width=0.005, parent=root)

    return bench, root


# ---------------------------------------------------------------------------
# Helper: Common Supine Bench Mannequin Setup
# ---------------------------------------------------------------------------

def _setup_supine_on_flat_bench(arm, joints):
    """Position mannequin supine on standard flat bench (pad top Z=0.45m) with planted flat sneakers."""
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    set_pose_bone_rot(arm, "spine_01", (-4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-5, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.23, -0.78, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.78, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.26, -0.75, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.75, 0.85))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    return ik


def _attach_prop(prop, target_obj, offset=(0, 0, 0), rot_deg=(0, 0, 0)):
    prop.parent = target_obj
    prop.location = Vector(offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")


# ---------------------------------------------------------------------------
# 10 New Chest Exercise Recipes
# ---------------------------------------------------------------------------

def build_machine_chest_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps"),
    )
    _, pivot_ctrl, grip_l, grip_r = build_seated_chest_press_machine(incline_deg=0.0)

    # Seated tall flush against vertical backrest (seat top Z=0.48m, backrest front Y=+0.10m)
    arm.location = Vector((0.0, 0.00, -0.40))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    # Planted feet shoulder-width (clean wide athletic seated knees)
    ik["IK_Foot_L"].location = Vector((0.24, -0.48, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.24, -0.48, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.55, -0.95, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.55, -0.95, 0.85))
    set_pole_angle(arm, "calf_l", -115.0)
    set_pole_angle(arm, "calf_r", -65.0)

    set_pose_bone_rot(arm, "pelvis", (-5, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (1, 0, 0))

    # Lock hands directly to pivoting press-arm rubber grips!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Dead-horizontal mid-sternum press: +9 deg back near outer chest -> -20 deg soft lockout in front of mid-chest!
    keyframe_obj_rot(pivot_ctrl, 1,  (9.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 13, (-5.5, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 25, (-20.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 37, (-5.5, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 49, (9.0, 0, 0))

    # 45-degree elbow tuck below shoulder line throughout press
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.36, 0.72))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.16, 0.72))
        keyframe_obj_loc(p, 25, (sx * 0.60, -0.02, 0.72))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.16, 0.72))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.36, 0.72))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.05), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.65, -1.85, 1.48), (0.0, 0.02, 0.92), lens=48.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "SEATED CHEST PRESS"}


def build_incline_machine_chest_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "triceps"),
    )
    _, pivot_ctrl, grip_l, grip_r = build_seated_chest_press_machine(incline_deg=26.0)

    # Seated reclined ~26 deg cleanly against angled backrest
    arm.location = Vector((0.0, 0.00, -0.40))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    ik["IK_Foot_L"].location = Vector((0.20, -0.48, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.48, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.24, -0.95, 0.54))
    ik["Pole_Knee_R"].location = Vector((-0.24, -0.95, 0.54))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Recline upper torso 26 deg flush onto inclined backrest pad
    set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (-7, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-8, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (-6, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (14, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Clean 30-deg upward press arc: +4 deg back at upper chest -> -14 deg soft-lockout press forward & up!
    keyframe_obj_rot(pivot_ctrl, 1,  (4.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 13, (-5.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 25, (-14.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 37, (-5.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 49, (4.0, 0, 0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.42, 0.62))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.22, 0.70))
        keyframe_obj_loc(p, 25, (sx * 0.62, 0.04, 0.80))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.22, 0.70))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.42, 0.62))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.05), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((-1.62, -1.85, 1.52), (0.0, 0.08, 0.92), lens=48.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "INCLINE MACHINE PRESS"}


def build_pec_deck_chest_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest", "upper_chest"),
        secondary_muscles=("front_delt", "biceps"),
    )
    _, swiv_l, swiv_r, grip_l, grip_r = build_pec_deck_machine()

    arm.location = Vector((0.0, 0.00, -0.40))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    ik["IK_Foot_L"].location = Vector((0.24, -0.48, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.24, -0.48, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.55, -0.95, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.55, -0.95, 0.85))
    set_pole_angle(arm, "calf_l", -115.0)
    set_pole_angle(arm, "calf_r", -65.0)

    set_pose_bone_rot(arm, "pelvis", (-5, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (1, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Wide horizontal hugging arc within comfortable 155-deg elbow reach (hands stay 100% locked on grips!)
    keyframe_obj_rot(swiv_l, 1,  (0, 0, -28.0))
    keyframe_obj_rot(swiv_l, 13, (0, 0, -68.0))
    keyframe_obj_rot(swiv_l, 25, (0, 0, -108.0))
    keyframe_obj_rot(swiv_l, 37, (0, 0, -68.0))
    keyframe_obj_rot(swiv_l, 49, (0, 0, -28.0))

    keyframe_obj_rot(swiv_r, 1,  (0, 0, 28.0))
    keyframe_obj_rot(swiv_r, 13, (0, 0, 68.0))
    keyframe_obj_rot(swiv_r, 25, (0, 0, 108.0))
    keyframe_obj_rot(swiv_r, 37, (0, 0, 68.0))
    keyframe_obj_rot(swiv_r, 49, (0, 0, 28.0))

    # Keep elbows high & outward in a sweeping hug (~155 deg fixed bend)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.85, 0.35, 0.96))
        keyframe_obj_loc(p, 13, (sx * 0.90, -0.05, 0.96))
        keyframe_obj_loc(p, 25, (sx * 0.78, -0.35, 0.96))
        keyframe_obj_loc(p, 37, (sx * 0.90, -0.05, 0.96))
        keyframe_obj_loc(p, 49, (sx * 0.85, 0.35, 0.96))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((1.35, -2.05, 1.72), (0.0, 0.00, 0.92), lens=48.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "PEC DECK MACHINE FLY"}


def build_incline_dumbbell_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "triceps"),
    )
    build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0)

    # Supine-inclined at 30 deg on bench: rot_x = -60 deg maps +Z along 30 deg upward slope!
    # Pelvis (local Z=0.98) -> world Y = y0 + 0.85, Z = z0 + 0.49; put pelvis at (0, -0.14, 0.54)!
    arm.rotation_euler = Euler((math.radians(-60.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.99, 0.06))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (10, 0, 0))

    # Planted flat sneakers on floor in front of incline bench
    ik["IK_Foot_L"].location = Vector((0.23, -0.66, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.66, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.26, -0.68, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.68, 0.85))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    db_l = build_hex_dumbbell("IncDB_L", scale=1.02)
    db_r = build_hex_dumbbell("IncDB_R", scale=1.02)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, 0.032), rot_deg=(0, 0, -16))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, 0.032), rot_deg=(0, 0, 16))

    # Shoulders on 30-deg incline sit at world Y ≈ +0.26, Z ≈ 0.80; press vertically straight up above upper chest!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.21, 0.14, 1.32))
        keyframe_obj_loc(h, 13, (sx * 0.30, 0.12, 1.10))
        keyframe_obj_loc(h, 25, (sx * 0.36, 0.10, 0.92))
        keyframe_obj_loc(h, 37, (sx * 0.29, 0.12, 1.12))
        keyframe_obj_loc(h, 49, (sx * 0.21, 0.14, 1.32))

        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.04, 0.84))
        keyframe_obj_loc(p, 13, (sx * 0.78, -0.10, 0.64))
        keyframe_obj_loc(p, 25, (sx * 0.86, -0.12, 0.50))
        keyframe_obj_loc(p, 37, (sx * 0.76, -0.09, 0.66))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.04, 0.84))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.88, -1.55, 1.72), (0.0, 0.04, 0.78), lens=48.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "INCLINE DUMBBELL PRESS"}


def build_dumbbell_chest_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest", "upper_chest"),
        secondary_muscles=("front_delt", "biceps"),
    )
    build_flat_bench(location=(0.0, 0.0, 0.0))
    ik = _setup_supine_on_flat_bench(arm, joints)

    # Lighter hex dumbbells held with neutral grip (handles aligned along Y axis so palms face each other!)
    db_l = build_hex_dumbbell("FlyDB_L", scale=0.88)
    db_r = build_hex_dumbbell("FlyDB_R", scale=0.88)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, 0.028), rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, 0.028), rot_deg=(0, 0, 90))

    # Wide circular fly arc over mid-chest with fixed ~155 deg slight elbow bend!
    # Shoulder world: (±0.21, +0.28, 0.56). Arm chord length with 155 deg bend ≈ 0.54m.
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.14, 0.22, 1.10))
        keyframe_obj_loc(h, 13, (sx * 0.44, 0.22, 0.96))
        keyframe_obj_loc(h, 25, (sx * 0.68, 0.20, 0.64))
        keyframe_obj_loc(h, 37, (sx * 0.44, 0.22, 0.96))
        keyframe_obj_loc(h, 49, (sx * 0.14, 0.22, 1.10))

        # Keep subtle elbow bend directed downward-outward throughout wide arc
        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.14, 0.78))
        keyframe_obj_loc(p, 13, (sx * 0.85, 0.10, 0.54))
        keyframe_obj_loc(p, 25, (sx * 0.78, 0.08, 0.28))
        keyframe_obj_loc(p, 37, (sx * 0.85, 0.10, 0.54))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.14, 0.78))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.65, -1.65, 2.15), (0.0, 0.04, 0.62), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "FLAT DUMBBELL CHEST FLY"}


def build_standing_cable_chest_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "abs"),
    )
    _, anc_l, anc_r = build_cable_crossover_towers(pulley_z=1.36, tower_x=1.08, tower_y=0.22)

    # Athletic staggered split stance centered forward of towers (athlete at Y = -0.18, facing -Y)
    arm.location = Vector((0.0, -0.18, -0.025))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "pelvis", (6, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (3, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-6, 0, 0))

    # Crisp split stance (left foot stepped forward, right foot anchored behind)
    ik["IK_Foot_L"].location = Vector((0.18, -0.44, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.08, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -1.05, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.50, 0.50))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    attach_d_handle("FlyD_L", ik["IK_Hand_L"], anc_l)
    attach_d_handle("FlyD_R", ik["IK_Hand_R"], anc_r)

    # Horizontal hugging sweep at chest/shoulder height (F1 = Wide stretch within 155 deg reach, F25 = Hands meet!)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.62, -0.22, 1.30))
        keyframe_obj_loc(h, 13, (sx * 0.44, -0.54, 1.23))
        keyframe_obj_loc(h, 25, (sx * 0.08, -0.72, 1.18))
        keyframe_obj_loc(h, 37, (sx * 0.44, -0.54, 1.23))
        keyframe_obj_loc(h, 49, (sx * 0.62, -0.22, 1.30))

        keyframe_obj_loc(p, 1,  (sx * 0.85, 0.25, 1.15))
        keyframe_obj_loc(p, 13, (sx * 0.82, -0.22, 1.10))
        keyframe_obj_loc(p, 25, (sx * 0.65, -0.52, 1.08))
        keyframe_obj_loc(p, 37, (sx * 0.82, -0.22, 1.10))
        keyframe_obj_loc(p, 49, (sx * 0.85, 0.25, 1.15))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((1.65, -2.55, 1.50), (0.0, -0.10, 1.04), lens=44.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "STANDING CABLE FLY"}


def build_low_to_high_cable_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "biceps"),
    )
    _, anc_l, anc_r = build_cable_crossover_towers(pulley_z=0.22, tower_x=1.08, tower_y=0.22)

    arm.location = Vector((0.0, -0.16, -0.020))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "pelvis", (3, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-4, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, -0.40, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.08, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -1.00, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.45, 0.50))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    attach_d_handle("LowFlyD_L", ik["IK_Hand_L"], anc_l)
    attach_d_handle("LowFlyD_R", ik["IK_Hand_R"], anc_r)

    # Diagonal low-to-high scoop from beside hips (Z=0.84) up & inward to collarbone height (Z=1.44)!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.48, -0.10, 0.88))
        keyframe_obj_loc(h, 13, (sx * 0.34, -0.54, 1.16))
        keyframe_obj_loc(h, 25, (sx * 0.09, -0.72, 1.44))
        keyframe_obj_loc(h, 37, (sx * 0.34, -0.54, 1.16))
        keyframe_obj_loc(h, 49, (sx * 0.48, -0.10, 0.88))

        keyframe_obj_loc(p, 1,  (sx * 0.58, 0.25, 1.05))
        keyframe_obj_loc(p, 13, (sx * 0.65, -0.25, 0.98))
        keyframe_obj_loc(p, 25, (sx * 0.55, -0.55, 1.12))
        keyframe_obj_loc(p, 37, (sx * 0.65, -0.25, 0.98))
        keyframe_obj_loc(p, 49, (sx * 0.58, 0.25, 1.05))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((1.65, -2.55, 1.42), (0.0, -0.10, 1.02), lens=44.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "LOW-TO-HIGH CABLE FLY"}


def build_incline_push_up(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt", "abs"),
    )
    # Sturdy flat bench positioned transversely in front of athlete (pad top at Z=0.45m, Y=-0.26m)
    build_flat_bench(location=(0.0, -0.26, 0.0), rot_z=math.pi / 2)

    # Anchor athlete's feet pivot on gym floor at Y=+0.94m; crisp rigid athletic incline plank (44 deg top -> 57.5 deg bottom hover!)
    arm.location = Vector((0.0, 0.94, 0.015))
    arm.rotation_euler = Euler((math.radians(44.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    # Rigid neutral athletic plank spine + slight chin-neutral look toward bench
    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-16, 0, 0))

    # Lock feet on floor together in plank stance
    ik["IK_Foot_L"].location = Vector((0.12, 0.92, 0.085))
    ik["IK_Foot_R"].location = Vector((-0.12, 0.92, 0.085))
    ik["Pole_Knee_L"].location = Vector((0.14, 0.30, 0.05))
    ik["Pole_Knee_R"].location = Vector((-0.14, 0.30, 0.05))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (32, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (32, 0, 0))

    # Plant hands just outside shoulder width squarely on bench pad (Z = 0.468m, Y = -0.24m)
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.28, -0.24, 0.468))
    ik["IK_Hand_R"].location = Vector((-0.28, -0.24, 0.468))

    set_finger_grip(arm, "l", 0.10)
    set_finger_grip(arm, "r", 0.10)

    # Pivot rigid plank cleanly around feet: F1 = Top straight-arm plank (44 deg), F25 = Bottom chest hover ~4cm above pad (57.5 deg)!
    keyframe_obj_rot(arm, 1,  (44.0, 0, 0))
    keyframe_obj_rot(arm, 13, (51.0, 0, 0))
    keyframe_obj_rot(arm, 25, (57.5, 0, 0))
    keyframe_obj_rot(arm, 37, (51.0, 0, 0))
    keyframe_obj_rot(arm, 49, (44.0, 0, 0))

    # Elbows tuck cleanly 45 deg back toward hips as chest lowers to bench!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.56, 0.16, 0.92))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.24, 0.88))
        keyframe_obj_loc(p, 25, (sx * 0.78, 0.30, 0.84))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.24, 0.88))
        keyframe_obj_loc(p, 49, (sx * 0.56, 0.16, 0.92))

    keyframe_muscle_pulse(mat, [(1, 2.00), (13, 1.50), (25, 1.15), (37, 1.65), (49, 2.00)])
    smooth_all_actions()

    setup_camera((1.95, -1.25, 1.28), (0.0, 0.20, 0.62), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "INCLINE PUSH-UP"}


def build_smith_machine_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps"),
    )
    build_smith_machine_frame()
    ik = _setup_supine_on_flat_bench(arm, joints)

    # Smith bar travels strictly vertically along vertical chrome guide rails at Y = +0.18m!
    bar_ctrl = create_empty("SmithBarCtrl", (0.0, 0.18, 1.11))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)
    # Add chrome linear guide bearings on bar where it rides the rails at X = ±0.66m
    mats = get_gym_materials()
    for sx in (-1, 1):
        _add_cyl(f"SM_Bearing_{sx}", (sx * 0.66, 0.0, 0.0), 0.032, 0.13, mats["steel"], verts=24, bevel_width=0.005, parent=bar_ctrl)

    # Lock hands firmly onto bar knurling (~1.3x shoulder width = ±0.34m)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.34, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.34, 0.0, -0.025))

    # Strict vertical rail travel: F1=Top lockout (Z=1.11), F25=2cm above sternum (Z=0.73), F49=Top lockout
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.18, 1.11))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.18, 0.91))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.18, 0.73))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.18, 0.92))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.18, 1.11))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.10, 0.68))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.18, 0.44))
        keyframe_obj_loc(p, 25, (sx * 0.90, -0.22, 0.28))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.17, 0.45))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.10, 0.68))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.15, -1.68, 1.88), (0.0, 0.04, 0.65), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "SMITH MACHINE BENCH PRESS"}


def build_barbell_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps"),
    )
    build_barbell_bench_rack()
    ik = _setup_supine_on_flat_bench(arm, joints)

    bar_ctrl = create_empty("OlympicBarCtrl", (0.0, 0.24, 1.11))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)

    # Overhand grip ~1.4x shoulder width (±0.36m) locked directly onto bar
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.36, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.36, 0.0, -0.025))

    # Authentic slight J-curve bar path:
    # Top lockout directly over shoulder joints (Y=+0.24, Z=1.11) -> lowers smoothly to mid-lower sternum (Y=+0.13, Z=0.72)!
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.24, 1.11))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.18, 0.90))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.13, 0.72))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.19, 0.92))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.24, 1.11))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.08, 0.68))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.18, 0.44))
        keyframe_obj_loc(p, 25, (sx * 0.90, -0.24, 0.28))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.17, 0.46))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.08, 0.68))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.08, -1.48, 1.85), (0.0, 0.04, 0.68), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "FLAT BARBELL BENCH PRESS"}


CHEST_NEW_EXERCISES = [
    ("machine-chest-press", build_machine_chest_press),
    ("incline-machine-chest-press", build_incline_machine_chest_press),
    ("pec-deck-chest-fly", build_pec_deck_chest_fly),
    ("incline-dumbbell-bench-press", build_incline_dumbbell_bench_press),
    ("dumbbell-chest-fly", build_dumbbell_chest_fly),
    ("standing-cable-chest-fly", build_standing_cable_chest_fly),
    ("low-to-high-cable-fly", build_low_to_high_cable_fly),
    ("incline-push-up", build_incline_push_up),
    ("smith-machine-bench-press", build_smith_machine_bench_press),
    ("barbell-bench-press", build_barbell_bench_press),
]

CHEST_MAP = dict(CHEST_NEW_EXERCISES)

ALL_CHEST_IDS = [
    "flat-dumbbell-bench-press",
    *[cid for cid, _ in CHEST_NEW_EXERCISES],
]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_approved_flat_db(exercises_dir, qa_frames_dir):
    proto_dir = os.path.join(STORE_ROOT, "media", "prototypes")
    src_mp4 = os.path.join(proto_dir, "dumbbell_bench_press.mp4")
    src_hero = os.path.join(proto_dir, "dumbbell_bench_press_hero.png")
    dst_mp4 = os.path.join(exercises_dir, "flat-dumbbell-bench-press.mp4")
    dst_thumb = os.path.join(exercises_dir, "flat-dumbbell-bench-press_thumb.webp")

    shutil.copy2(src_mp4, dst_mp4)
    subprocess.run(
        ["ffmpeg", "-y", "-i", src_hero, "-c:v", "libwebp", "-quality", "82", dst_thumb],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    # Extract stretch (frame 25 = 1.0s) & peak (frame 1 = 0.0s) for QA sheet
    os.makedirs(qa_frames_dir, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", dst_mp4, "-vf", "select=eq(n\\,24)", "-vframes", "1",
         os.path.join(qa_frames_dir, "flat-dumbbell-bench-press_stretch.png")],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    shutil.copy2(src_hero, os.path.join(qa_frames_dir, "flat-dumbbell-bench-press_peak.png"))
    print("REUSED flat-dumbbell-bench-press from approved prototype")


def _encode_mp4_and_thumb(seq_dir, ex_id, peak_frame, exercises_dir):
    dst_mp4 = os.path.join(exercises_dir, f"{ex_id}.mp4")
    dst_thumb = os.path.join(exercises_dir, f"{ex_id}_thumb.webp")
    peak_png = os.path.join(seq_dir, f"frame_{peak_frame:04d}.png")

    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", "24",
            "-i", os.path.join(seq_dir, "frame_%04d.png"),
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
            "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            dst_mp4,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", peak_png, "-c:v", "libwebp", "-quality", "82", dst_thumb],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return dst_mp4, dst_thumb


def _build_qa_grid(entries, out_png, title):
    """Build 2-frame-per-exercise (Stretch | Peak) labeled obsidian QA grid using system python3 + PIL."""
    helper = f"""
import json, os
from PIL import Image, ImageDraw, ImageFont

entries = json.loads({json.dumps(json.dumps(entries))})
out_png = {json.dumps(out_png)}
title = {json.dumps(title)}

def load_font(sz, bold=True):
    paths = ['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']
    for p in paths:
        if os.path.exists(p): return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

cols = 2  # 2 exercises per row (each exercise has Stretch + Peak pair)
pair_tile = 260
gap_in = 6
card_pad = 12
card_w = pair_tile * 2 + gap_in + card_pad * 2
card_h = pair_tile + 46 + card_pad
outer_pad = 20
header_h = 62
rows = (len(entries) + cols - 1) // cols
W = outer_pad + cols * (card_w + outer_pad)
H = header_h + rows * (card_h + outer_pad) + outer_pad

canvas = Image.new("RGB", (W, H), (7, 9, 13))
draw = ImageDraw.Draw(canvas)
f_hdr = load_font(22, True)
f_name = load_font(15, True)
f_tag = load_font(11, True)

draw.rectangle([outer_pad, 16, outer_pad + 4, 44], fill=(0, 229, 255))
draw.text((outer_pad + 14, 17), title, fill=(242, 246, 255), font=f_hdr)

for idx, e in enumerate(entries):
    r, c = divmod(idx, cols)
    x = outer_pad + c * (card_w + outer_pad)
    y = header_h + r * (card_h + outer_pad)
    draw.rounded_rectangle([x, y, x + card_w, y + card_h], radius=10, fill=(15, 19, 27), outline=(35, 44, 61), width=1)
    draw.text((x + card_pad, y + 10), f"{{idx+1:02d}}. {{e['label']}}  ({{e['id']}})", fill=(240, 245, 255), font=f_name)
    for j, (key, tag) in enumerate([("stretch", "STRETCH"), ("peak", "PEAK")]):
        im = Image.open(e[key]).convert("RGB").resize((pair_tile, pair_tile), Image.Resampling.LANCZOS)
        ix = x + card_pad + j * (pair_tile + gap_in)
        iy = y + 36
        canvas.paste(im, (ix, iy))
        draw.rectangle([ix + 6, iy + 6, ix + 74, iy + 24], fill=(7, 9, 13))
        draw.text((ix + 11, iy + 9), tag, fill=(0, 229, 255) if tag == "PEAK" else (160, 178, 205), font=f_tag)

os.makedirs(os.path.dirname(out_png), exist_ok=True)
canvas.save(out_png, "PNG")
print("SAVED QA GRID:", out_png, f"({{W}}x{{H}})")
"""
    subprocess.run(["python3", "-c", helper], check=True)


def _write_manifest(exercises_dir, manifest_path):
    records = []
    for ex_id in ALL_CHEST_IDS:
        mp4 = os.path.join(exercises_dir, f"{ex_id}.mp4")
        thumb = os.path.join(exercises_dir, f"{ex_id}_thumb.webp")
        # Verify via ffprobe
        probe = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,nb_frames,duration",
             "-of", "json", mp4],
            text=True,
        )
        stream = json.loads(probe)["streams"][0]
        w = int(stream["width"])
        h = int(stream["height"])
        dur_ms = int(round(float(stream["duration"]) * 1000))
        nb = int(stream["nb_frames"])
        assert w == 640 and h == 640 and nb == 48, f"Bad stream for {ex_id}: {stream}"
        records.append({
            "id": ex_id,
            "mp4Path": mp4,
            "mp4Bytes": os.path.getsize(mp4),
            "mp4Sha256": _sha256(mp4),
            "thumbPath": thumb,
            "thumbBytes": os.path.getsize(thumb),
            "thumbSha256": _sha256(thumb),
            "durationMs": dur_ms,
            "width": w,
            "height": h,
        })
    with open(manifest_path, "w") as f:
        json.dump(records, f, indent=2)
    print(f"WROTE MANIFEST: {manifest_path} ({len(records)} exercises)")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["preflight", "render", "finalize"], required=True)
    p.add_argument("--only", nargs="*", default=None, help="Subset of exercise IDs to render")
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    return p.parse_args(argv)


def main():
    args = parse_args()
    exercises_dir = os.path.join(STORE_ROOT, "media", "exercises")
    qa_dir = os.path.join(STORE_ROOT, "media", "qa")
    qa_frames_dir = "/tmp/chest_qa_frames"
    os.makedirs(exercises_dir, exist_ok=True)
    os.makedirs(qa_dir, exist_ok=True)
    os.makedirs(qa_frames_dir, exist_ok=True)

    target_list = CHEST_NEW_EXERCISES if not args.only else [(k, CHEST_MAP[k]) for k in args.only]

    if args.mode == "preflight":
        entries = []
        t_all = time.time()
        for ex_id, builder in target_list:
            t0 = time.time()
            scene, meta = builder(res=320, samples=8, frame_end=48)
            s_path = os.path.join(qa_frames_dir, f"{ex_id}_pre_stretch.png")
            p_path = os.path.join(qa_frames_dir, f"{ex_id}_pre_peak.png")
            scene.frame_set(meta["stretch_frame"])
            scene.render.filepath = s_path
            bpy.ops.render.render(write_still=True)
            scene.frame_set(meta["peak_frame"])
            scene.render.filepath = p_path
            bpy.ops.render.render(write_still=True)
            entries.append({"id": ex_id, "label": meta["label"], "stretch": s_path, "peak": p_path})
            print(f"PREFLIGHT {ex_id}: {time.time() - t0:.2f}s", flush=True)
        _build_qa_grid(entries, "/tmp/preflight_chest.png", "CHEST SLICE PREFLIGHT QA (320x320 @ 8 SAMPLES)")
        print(f"PREFLIGHT_COMPLETE total={time.time() - t_all:.1f}s")

    elif args.mode == "render":
        if not args.only or "flat-dumbbell-bench-press" in args.only:
            _copy_approved_flat_db(exercises_dir, qa_frames_dir)

        for ex_id, builder in target_list:
            seq_dir = f"/tmp/render_seq_{ex_id}"
            if os.path.exists(seq_dir):
                shutil.rmtree(seq_dir)
            os.makedirs(seq_dir, exist_ok=True)
            t0 = time.time()
            scene, meta = builder(res=args.res, samples=args.samples, frame_end=args.frames)
            scene.frame_start = 1
            scene.frame_end = args.frames
            scene.render.filepath = os.path.join(seq_dir, "frame_")
            bpy.ops.render.render(animation=True)
            dt = time.time() - t0
            mp4, thumb = _encode_mp4_and_thumb(seq_dir, ex_id, meta["peak_frame"], exercises_dir)
            shutil.copy2(os.path.join(seq_dir, f"frame_{meta['stretch_frame']:04d}.png"),
                         os.path.join(qa_frames_dir, f"{ex_id}_stretch.png"))
            shutil.copy2(os.path.join(seq_dir, f"frame_{meta['peak_frame']:04d}.png"),
                         os.path.join(qa_frames_dir, f"{ex_id}_peak.png"))
            shutil.rmtree(seq_dir, ignore_errors=True)
            print(f"RENDERED {ex_id}: {dt:.1f}s | mp4={os.path.getsize(mp4)}B | thumb={os.path.getsize(thumb)}B", flush=True)

    elif args.mode == "finalize":
        if not os.path.exists(os.path.join(qa_frames_dir, "flat-dumbbell-bench-press_peak.png")):
            _copy_approved_flat_db(exercises_dir, qa_frames_dir)
        # Ensure all stretch/peak frames exist (extract from mp4 if missing)
        labels = {"flat-dumbbell-bench-press": "FLAT DUMBBELL BENCH PRESS (PROTOTYPE)"}
        peak_frames = {"flat-dumbbell-bench-press": (25, 1)}
        for ex_id, _ in CHEST_NEW_EXERCISES:
            labels[ex_id] = ex_id.replace("-", " ").upper()
        entries = []
        for ex_id in ALL_CHEST_IDS:
            sp = os.path.join(qa_frames_dir, f"{ex_id}_stretch.png")
            pp = os.path.join(qa_frames_dir, f"{ex_id}_peak.png")
            if not (os.path.exists(sp) and os.path.exists(pp)):
                mp4 = os.path.join(exercises_dir, f"{ex_id}.mp4")
                subprocess.run(["ffmpeg", "-y", "-i", mp4, "-vf", "select=eq(n\\,0)", "-vframes", "1", sp],
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.run(["ffmpeg", "-y", "-i", mp4, "-vf", "select=eq(n\\,24)", "-vframes", "1", pp],
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            entries.append({"id": ex_id, "label": labels[ex_id], "stretch": sp, "peak": pp})

        _build_qa_grid(entries, os.path.join(qa_dir, "sheet_chest.png"),
                       "OBSIDIAN FIT  •  CHEST SLICE FINAL QA (ALL 11 EXERCISES  •  640x640)")
        _write_manifest(exercises_dir, os.path.join(SLICE_DIR, "chest_manifest.json"))


if __name__ == "__main__":
    main()
