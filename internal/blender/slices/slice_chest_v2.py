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
for p in (BLENDER_DIR, SLICE_DIR):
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
    keyframe_obj_loc,
    keyframe_obj_rot,
    smooth_all_actions,
)
# Read-only reuse of proven v1 chest props/helpers
from slice_chest import (
    build_incline_bench,
    build_cable_crossover_towers,
    attach_d_handle,
    build_olympic_barbell,
    _setup_supine_on_flat_bench,
    _attach_prop,
)


# ---------------------------------------------------------------------------
# New Commercial Gym Props for Chest v2 (self-contained in slice_chest_v2.py)
# ---------------------------------------------------------------------------

def build_decline_bench(location=(0.0, 0.0, 0.0), decline_deg=15.0):
    """Commercial 15-deg decline bench with high knee bolster and twin foam ankle-lock rollers."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("DeclineBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy steel base & T-feet
    _add_beveled_box("DB_BaseSpine", (0.0, -0.02, 0.045), (0.080, 1.32, 0.062), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("DB_FrontFoot", (0.0, -0.62, 0.032), (0.50, 0.072, 0.050), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("DB_RearFoot", (0.0, 0.58, 0.032), (0.54, 0.072, 0.050), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"DB_CapF_{sx}", (sx * 0.25, -0.62, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"DB_CapR_{sx}", (sx * 0.27, 0.58, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # High front post (knee/hip side) + shorter rear post (head side)
    _add_beveled_box("DB_FrontPost", (0.0, -0.44, 0.30), (0.068, 0.068, 0.52), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("DB_RearPost", (0.0, 0.44, 0.20), (0.068, 0.068, 0.32), mats["steel"], bevel_width=0.006, parent=root)

    # 15-degree declined backrest pad: Y=-0.36 (Z=0.59) sloping downward to Y=+0.58 (Z=0.34)
    ang = math.radians(decline_deg)
    pad_len = 1.02
    pad_center = Vector((0.0, 0.11, 0.465))
    # Rotate around X by -decline_deg so +Y slopes DOWN (-Z)
    _add_beveled_box("DB_BackPad", tuple(pad_center), (0.30, pad_len, 0.064), mats["leather"],
                     bevel_width=0.017, segments=4, rot=(-ang, 0, 0), parent=root)

    # Knee-bend bolster & twin lower ankle-lock rollers
    _add_beveled_box("DB_LegTower", (0.0, -0.58, 0.30), (0.060, 0.060, 0.50), mats["steel"], bevel_width=0.006, parent=root)
    _add_cyl("DB_KneeShaft", (0.0, -0.46, 0.56), 0.015, 0.46, mats["chrome"],
             verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    _add_cyl("DB_AnkleShaft", (0.0, -0.62, 0.34), 0.015, 0.48, mats["chrome"],
             verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        _add_cyl(f"DB_KneePad_{sx}", (sx * 0.15, -0.46, 0.56), 0.048, 0.16, mats["leather"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.012, parent=root)
        _add_cyl(f"DB_AnklePad_{sx}", (sx * 0.16, -0.62, 0.34), 0.046, 0.16, mats["leather"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.012, parent=root)

    return root


def build_barbell_rack_uprights(upright_y=0.58, upright_h=1.52, jhook_z=1.24, spotter_z=0.72):
    """Commercial barbell press rack uprights with J-hooks and chrome safety spotter arms."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("BarbellRackUprights", None)
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box("RU_CrossBase", (0.0, upright_y, 0.032), (1.30, 0.080, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"RU_Runner_{sx}", (sx * 0.58, upright_y - 0.30, 0.032), (0.075, 0.78, 0.064),
                         mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box(f"RU_Upright_{sx}", (sx * 0.58, upright_y, upright_h * 0.5 + 0.03),
                         (0.072, 0.072, upright_h), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box(f"RU_JHook_{sx}", (sx * 0.58, upright_y - 0.08, jhook_z),
                         (0.062, 0.11, 0.035), mats["chrome"], bevel_width=0.004, parent=root)
        _add_beveled_box(f"RU_Spotter_{sx}", (sx * 0.58, upright_y - 0.32, spotter_z),
                         (0.056, 0.62, 0.048), mats["steel"], bevel_width=0.005, parent=root)
    return root


def build_smith_frame_only(rail_y=0.14, safety_z=0.68):
    """Commercial Smith machine frame with vertical chrome linear guide rails at rail_y."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SmithFrameRoot", None)
    bpy.context.scene.collection.objects.link(root)

    rear_y = rail_y + 0.54
    _add_beveled_box("SF_RearBase", (0.0, rear_y, 0.034), (1.64, 0.085, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("SF_TopFront", (0.0, rail_y, 2.16), (1.64, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("SF_TopRear", (0.0, rear_y, 2.16), (1.64, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)

    for sx in (-1, 1):
        _add_beveled_box(f"SF_BaseSide_{sx}", (sx * 0.76, rail_y + 0.04, 0.034), (0.085, 1.15, 0.068), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"SF_TopSide_{sx}", (sx * 0.76, (rail_y + rear_y) * 0.5, 2.16), (0.085, 0.62, 0.080), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"SF_RearPost_{sx}", (sx * 0.76, rear_y, 1.10), (0.078, 0.078, 2.14), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box(f"SF_HookPost_{sx}", (sx * 0.76, rail_y + 0.10, 1.10), (0.072, 0.072, 2.14), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"SF_GuideRail_{sx}", (sx * 0.66, rail_y, 1.10), 0.018, 2.12, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
        _add_cyl(f"SF_SafetyStop_{sx}", (sx * 0.66, rail_y, safety_z), 0.034, 0.070, mats["rubber"], verts=24, bevel_width=0.005, parent=root)

    return root


def build_decline_chest_press_machine():
    """Commercial seated decline chest press machine with downward-converging press arms."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("DeclineMachineRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Base frame
    _add_beveled_box("DCM_BaseMain", (0.0, 0.25, 0.032), (0.12, 1.35, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("DCM_FrontFoot", (0.0, -0.34, 0.030), (0.76, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("DCM_RearFoot", (0.0, 0.88, 0.030), (0.76, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat & slightly reclined (8 deg) backrest
    _add_beveled_box("DCM_SeatPost", (0.0, -0.06, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("DCM_SeatPad", (0.0, -0.06, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    ang = math.radians(8.0)
    _add_beveled_box("DCM_BackPad", (0.0, 0.19, 0.89), (0.30, 0.068, 0.82), mats["leather"],
                     bevel_width=0.018, segments=4, rot=(-ang, 0, 0), parent=root)
    _add_beveled_box("DCM_BackPost", (0.0, 0.26, 0.84), (0.075, 0.070, 0.76), mats["steel"],
                     bevel_width=0.006, rot=(-ang, 0, 0), parent=root)

    # Rear weight stack tower
    for sx in (-1, 1):
        _add_beveled_box(f"DCM_TowerPost_{sx}", (sx * 0.26, 0.84, 0.98), (0.070, 0.070, 1.90), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"DCM_GuideRod_{sx}", (sx * 0.11, 0.84, 0.92), 0.011, 1.74, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("DCM_TopHeader", (0.0, 0.84, 1.92), (0.60, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"DCM_Plate_{i}", (0.0, 0.84, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("DCM_Pin", (0.0, 0.775, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Low rear pivot axle behind seat so lever arms sweep FORWARD & DOWNWARD (true decline press path!)
    pivot_y = 0.16
    pivot_z = 0.36
    arm_x = 0.44
    _add_beveled_box("DCM_PivotBridge", (0.0, pivot_y, pivot_z), (0.96, 0.072, 0.072), mats["steel"], bevel_width=0.006, parent=root)
    _add_cyl("DCM_PivotAxle", (0.0, pivot_y, pivot_z), 0.026, arm_x * 2.0 + 0.08, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    # Pivot controller: handles sit forward-up from low rear pivot -> rotating +X swings handles strongly forward & downward!
    pivot_ctrl = create_empty("DCM_PressPivot", (0.0, pivot_y, pivot_z))
    hy = -0.30  # relative to pivot_y=+0.16 -> world Y=-0.14 at rest (lower chest stretch)
    hz = 0.68   # relative to pivot_z=+0.36 -> world Z=+1.04 at rest
    grip_l = create_empty("DCM_Grip_L", (0.28, hy, hz), parent=pivot_ctrl)
    grip_r = create_empty("DCM_Grip_R", (-0.28, hy, hz), parent=pivot_ctrl)

    for sx in (-1, 1):
        # Angled upward lever arm rising from low pivot axle to handle
        arm_len = math.hypot(hy, hz)
        arm_ang = math.atan2(-hy, hz)
        _add_beveled_box(f"DCM_ArmBar_{sx}", (sx * arm_x, hy * 0.5, hz * 0.5),
                         (0.050, 0.056, arm_len), mats["steel"], bevel_width=0.006, rot=(arm_ang, 0, 0), parent=pivot_ctrl)
        _add_cyl(f"DCM_HandleChrome_{sx}", (sx * (arm_x - 0.09), hy, hz), 0.015, 0.20, mats["chrome"],
                 verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pivot_ctrl)
        _add_cyl(f"DCM_HandleGrip_{sx}", (sx * 0.28, hy, hz), 0.020, 0.14, mats["rubber"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=pivot_ctrl)

    return root, pivot_ctrl, grip_l, grip_r


def build_plate_loaded_iso_press():
    """Hammer-Strength style plate-loaded iso-lateral chest press with Olympic plates on moving lever horns."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("IsoPressRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Wide A-frame commercial steel base
    _add_beveled_box("ISO_BaseSpine", (0.0, 0.24, 0.032), (0.12, 1.38, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("ISO_FrontFoot", (0.0, -0.38, 0.032), (0.86, 0.080, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("ISO_RearFoot", (0.0, 0.86, 0.032), (1.06, 0.080, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Seat & 10-deg reclined backrest
    _add_beveled_box("ISO_SeatPost", (0.0, -0.06, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("ISO_SeatPad", (0.0, -0.06, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    ang = math.radians(10.0)
    _add_beveled_box("ISO_BackPad", (0.0, 0.20, 0.89), (0.30, 0.068, 0.82), mats["leather"],
                     bevel_width=0.018, segments=4, rot=(-ang, 0, 0), parent=root)
    _add_beveled_box("ISO_BackSupport", (0.0, 0.27, 0.84), (0.075, 0.070, 0.78), mats["steel"],
                     bevel_width=0.006, rot=(-ang, 0, 0), parent=root)

    # Heavy twin overhead A-frame uprights holding independent iso-lateral pivot hubs
    pivot_y = -0.18
    pivot_z = 1.80
    for sx in (-1, 1):
        _add_beveled_box(f"ISO_RearLeg_{sx}", (sx * 0.48, 0.76, 0.94), (0.075, 0.075, 1.82), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box(f"ISO_TopBoom_{sx}", (sx * 0.48, 0.28, 1.84), (0.075, 1.06, 0.075), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"ISO_PivotHub_{sx}", (sx * 0.48, pivot_y, pivot_z), 0.036, 0.14, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    _add_beveled_box("ISO_RearCross", (0.0, 0.76, 1.84), (1.02, 0.075, 0.075), mats["steel"], bevel_width=0.007, parent=root)

    # Independent L/R iso-lateral lever arms angled slightly inward for natural converging press + loaded bumper plates!
    pivots = {}
    grips = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        piv = create_empty(f"ISO_ArmPivot_{side}", (sx * 0.48, pivot_y, pivot_z))
        # Main vertical arm bar descending to chest level (local Z = -0.78 -> world Z = 1.02)
        _add_beveled_box(f"ISO_ArmVert_{side}", (0.0, 0.02, -0.39), (0.054, 0.060, 0.82), mats["steel"], bevel_width=0.006, parent=piv)
        # Inward grip bar + matte rubber handle
        _add_cyl(f"ISO_HandleChrome_{side}", (-sx * 0.09, 0.02, -0.78), 0.015, 0.20, mats["chrome"],
                 verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=piv)
        _add_cyl(f"ISO_HandleGrip_{side}", (-sx * 0.16, 0.02, -0.78), 0.021, 0.14, mats["rubber"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=piv)

        # Outward Olympic plate-loading chrome horn + 20kg matte bumper plate mounted high so chest/arms stay 100% unobstructed!
        _add_cyl(f"ISO_PlateHorn_{side}", (sx * 0.14, 0.04, -0.40), 0.024, 0.28, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv)
        _add_cyl(f"ISO_Plate_{side}", (sx * 0.12, 0.04, -0.40), 0.20, 0.052, mats["rubber"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=piv)
        _add_cyl(f"ISO_PlateHub_{side}", (sx * 0.12, 0.04, -0.40), 0.050, 0.056, mats["steel"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv)
        _add_cyl(f"ISO_PlateAccent_{side}", (sx * 0.148, 0.04, -0.40), 0.135, 0.004, mats["accent"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=piv)

        grip = create_empty(f"ISO_Grip_{side}", (-sx * 0.16, 0.02, -0.78), parent=piv)
        pivots[side] = piv
        grips[side] = grip

    return root, pivots["L"], pivots["R"], grips["L"], grips["R"]


def build_single_cable_tower(tower_x=-0.96, tower_y=0.10, pulley_z=1.28):
    """Single commercial adjustable cable column positioned beside the athlete."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SingleCableTower", None)
    bpy.context.scene.collection.objects.link(root)

    sx = 1.0 if tower_x >= 0 else -1.0
    _add_beveled_box("SCT_Base", (tower_x, tower_y, 0.032), (0.40, 0.50, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("SCT_FrontCol", (tower_x - sx * 0.06, tower_y - 0.08, 1.12), (0.070, 0.070, 2.18), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SCT_RearCol", (tower_x + sx * 0.10, tower_y + 0.08, 1.12), (0.068, 0.068, 2.18), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("SCT_TopCap", (tower_x + sx * 0.02, tower_y, 2.22), (0.34, 0.34, 0.068), mats["steel"], bevel_width=0.007, parent=root)
    _add_cyl("SCT_SlideRail", (tower_x - sx * 0.11, tower_y - 0.10, 1.10), 0.014, 2.04, mats["chrome"], verts=20, bevel_width=0.002, parent=root)

    for i in range(10):
        pz = 0.16 + i * 0.056
        _add_beveled_box(f"SCT_Plate_{i}", (tower_x + sx * 0.03, tower_y + 0.02, pz),
                         (0.14, 0.24, 0.044), mats["rubber"], bevel_width=0.004, segments=2, parent=root)
    _add_cyl("SCT_Pin", (tower_x - sx * 0.04, tower_y + 0.02, 0.16 + 4 * 0.056), 0.010, 0.040, mats["accent"],
             verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    _add_beveled_box("SCT_Carriage", (tower_x - sx * 0.11, tower_y - 0.10, pulley_z),
                     (0.072, 0.080, 0.13), mats["steel"], bevel_width=0.006, parent=root)
    _add_cyl("SCT_Pulley", (tower_x - sx * 0.16, tower_y - 0.10, pulley_z), 0.048, 0.020, mats["chrome"],
             verts=28, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root)

    anc = create_empty("SCT_PulleyAnchor", (tower_x - sx * 0.19, tower_y - 0.10, pulley_z))
    return root, anc


def build_upright_utility_bench(location=(0.0, 0.0, 0.0)):
    """Commercial 85-deg upright utility bench for seated cable presses."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("UprightBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box("UB_Spine", (0.0, 0.02, 0.045), (0.075, 0.86, 0.060), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("UB_FootF", (0.0, -0.36, 0.030), (0.46, 0.068, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("UB_FootR", (0.0, 0.38, 0.030), (0.50, 0.068, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("UB_SeatPost", (0.0, -0.08, 0.24), (0.068, 0.068, 0.38), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("UB_SeatPad", (0.0, -0.06, 0.45), (0.33, 0.36, 0.064), mats["leather"], bevel_width=0.017, segments=4, parent=root)
    ang = math.radians(6.0)
    _add_beveled_box("UB_BackPost", (0.0, 0.22, 0.72), (0.065, 0.065, 0.84), mats["steel"],
                     bevel_width=0.006, rot=(-ang, 0, 0), parent=root)
    _add_beveled_box("UB_BackPad", (0.0, 0.16, 0.88), (0.28, 0.064, 0.78), mats["leather"],
                     bevel_width=0.017, segments=4, rot=(-ang, 0, 0), parent=root)
    return root


def build_parallel_dip_station(bar_x=0.29, bar_z=1.26):
    """Commercial parallel-bar dip station / power tower with rubber grip sleeves."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("DipStationRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy H-frame floor base with rear uprights well behind athlete (Y = +0.62)
    _add_beveled_box("DIP_RearBase", (0.0, 0.62, 0.034), (0.94, 0.080, 0.068), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"DIP_Runner_{sx}", (sx * 0.43, 0.08, 0.034), (0.080, 1.16, 0.068), mats["steel"], bevel_width=0.007, parent=root)
        # Main rear upright columns
        _add_beveled_box(f"DIP_Upright_{sx}", (sx * 0.43, 0.62, 0.70), (0.075, 0.075, 1.32), mats["steel"], bevel_width=0.007, parent=root)
        # Inward bracket connecting upright to parallel dip bar
        _add_beveled_box(f"DIP_Bracket_{sx}", (sx * 0.36, 0.62, bar_z), (0.20, 0.068, 0.064), mats["steel"], bevel_width=0.006, parent=root)
        # Diagonal reinforcement gusset
        _add_beveled_box(f"DIP_Gusset_{sx}", (sx * 0.36, 0.42, bar_z - 0.22), (0.052, 0.052, 0.52),
                         mats["steel"], bevel_width=0.005, rot=(math.radians(-42), 0, 0), parent=root)
        # Parallel horizontal chrome bars extending from Y=+0.62 forward to Y=-0.42 so athlete sits cleanly BETWEEN them!
        _add_cyl(f"DIP_Bar_{sx}", (sx * bar_x, 0.10, bar_z), 0.019, 1.04, mats["chrome"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root)
        _add_cyl(f"DIP_Grip_{sx}", (sx * bar_x, -0.10, bar_z), 0.024, 0.48, mats["rubber"],
                 verts=28, rot=(math.pi / 2, 0, 0), bevel_width=0.005, parent=root)
        # Chrome end cap
        _add_cyl(f"DIP_Cap_{sx}", (sx * bar_x, -0.42, bar_z), 0.022, 0.018, mats["chrome"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root)
        # Rubber feet pads
        _add_beveled_box(f"DIP_PadF_{sx}", (sx * 0.43, -0.50, 0.024), (0.092, 0.070, 0.048), mats["rubber"], bevel_width=0.008, parent=root)
    # Rear stabilizer crossbar
    _add_beveled_box("DIP_MidCross", (0.0, 0.62, 0.48), (0.86, 0.062, 0.062), mats["steel"], bevel_width=0.006, parent=root)
    return root


def build_gym_floor_mat(location=(0.0, 0.0, 0.0), dims=(1.10, 2.05, 0.020)):
    """High-density matte obsidian studio gym floor mat."""
    mats = get_gym_materials()
    mat_obj = _add_beveled_box("GymFloorMat", (location[0], location[1], dims[2] * 0.5), dims,
                               mats["rubber"], bevel_width=0.006, segments=3)
    return mat_obj


# ---------------------------------------------------------------------------
# Shared Posture Helpers (Incline, Decline, Seated)
# ---------------------------------------------------------------------------

def _setup_seated_athletic(arm, joints, pelvis_rot=-5.0, spine_rots=(2.0, 2.0, 1.0), neck_rot=0.0, arm_y=0.0):
    arm.location = Vector((0.0, arm_y, -0.40))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    # Proven wide, parallel athletic seated knees (zero knee knock!)
    ik["IK_Foot_L"].location = Vector((0.24, -0.48 + arm_y, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.24, -0.48 + arm_y, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.55, -0.95 + arm_y, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.55, -0.95 + arm_y, 0.85))
    set_pole_angle(arm, "calf_l", -115.0)
    set_pole_angle(arm, "calf_r", -65.0)

    set_pose_bone_rot(arm, "pelvis", (pelvis_rot, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (spine_rots[0], 0, 0))
    set_pose_bone_rot(arm, "spine_02", (spine_rots[1], 0, 0))
    set_pose_bone_rot(arm, "spine_03", (spine_rots[2], 0, 0))
    set_pose_bone_rot(arm, "neck_01", (neck_rot, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    return ik


def _setup_supine_on_incline_bench(arm, joints):
    """Supine-inclined at 30 deg on incline bench with flat-planted sneakers."""
    arm.rotation_euler = Euler((math.radians(-60.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.99, 0.06))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (10, 0, 0))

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
    return ik


def _setup_supine_on_decline_bench(arm, joints):
    """Supine on 15-deg decline bench with shins hooked cleanly beneath twin ankle rollers."""
    # -105 deg around X tilts spine 15 deg downward toward +Y (head end at Y≈+0.55, Z≈0.44)
    # Pelvis (0, -0.01, 0.983) -> rotated (0, +0.952, -0.245); place pelvis at (0, -0.14, 0.635)!
    arm.rotation_euler = Euler((math.radians(-105.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.09, 0.88))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-3, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (3, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

    # Ankles hooked cleanly beneath foam ankle rollers at Y=-0.62, Z=0.34
    ik["IK_Foot_L"].location = Vector((0.16, -0.58, 0.25))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.58, 0.25))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.60, 0.98))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.60, 0.98))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (18, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (18, 0, 0))

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    return ik


# ---------------------------------------------------------------------------
# 17 New Chest v2 Exercise Recipes
# ---------------------------------------------------------------------------

def build_incline_barbell_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "triceps"),
    )
    build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0)
    build_barbell_rack_uprights(upright_y=0.58, upright_h=1.52, jhook_z=1.28, spotter_z=0.78)
    ik = _setup_supine_on_incline_bench(arm, joints)

    bar_ctrl = create_empty("IncBarCtrl", (0.0, 0.14, 1.32))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.35, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.35, 0.0, -0.025))

    # F1=Top vertical lockout over upper chest, F25=Light touch on upper sternum below clavicles
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.14, 1.32))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.10, 1.12))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.06, 0.94))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.10, 1.14))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.14, 1.32))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.04, 0.86))
        keyframe_obj_loc(p, 13, (sx * 0.78, -0.10, 0.66))
        keyframe_obj_loc(p, 25, (sx * 0.86, -0.12, 0.52))
        keyframe_obj_loc(p, 37, (sx * 0.76, -0.09, 0.68))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.04, 0.86))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.05, -1.68, 1.88), (0.0, 0.06, 0.82), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "INCLINE BARBELL BENCH PRESS"}


def build_decline_barbell_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt"),
    )
    build_decline_bench(location=(0.0, 0.0, 0.0), decline_deg=15.0)
    build_barbell_rack_uprights(upright_y=0.60, upright_h=1.22, jhook_z=0.96, spotter_z=0.55)
    ik = _setup_supine_on_decline_bench(arm, joints)

    # Shoulders on 15-deg decline sit at Y≈+0.30, Z≈0.51; lower sternum press line at Y≈+0.04
    bar_ctrl = create_empty("DecBarCtrl", (0.0, 0.06, 1.04))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.35, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.35, 0.0, -0.025))

    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.06, 1.04))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.04, 0.85))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.02, 0.67))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.04, 0.86))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.06, 1.04))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.66, -0.14, 0.64))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.22, 0.42))
        keyframe_obj_loc(p, 25, (sx * 0.88, -0.26, 0.24))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.20, 0.44))
        keyframe_obj_loc(p, 49, (sx * 0.66, -0.14, 0.64))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.95, -1.78, 1.72), (0.0, 0.00, 0.66), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DECLINE BARBELL BENCH PRESS"}


def build_decline_dumbbell_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt"),
    )
    build_decline_bench(location=(0.0, 0.0, 0.0), decline_deg=15.0)
    ik = _setup_supine_on_decline_bench(arm, joints)

    db_l = build_hex_dumbbell("DecDB_L", scale=1.00)
    db_r = build_hex_dumbbell("DecDB_R", scale=1.00)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, 0.032), rot_deg=(0, 0, -15))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, 0.032), rot_deg=(0, 0, 15))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.16, 0.04, 1.04))
        keyframe_obj_loc(h, 13, (sx * 0.28, 0.02, 0.84))
        keyframe_obj_loc(h, 25, (sx * 0.38, 0.00, 0.64))
        keyframe_obj_loc(h, 37, (sx * 0.28, 0.02, 0.85))
        keyframe_obj_loc(h, 49, (sx * 0.16, 0.04, 1.04))

        keyframe_obj_loc(p, 1,  (sx * 0.66, -0.14, 0.64))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.22, 0.42))
        keyframe_obj_loc(p, 25, (sx * 0.88, -0.26, 0.24))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.20, 0.44))
        keyframe_obj_loc(p, 49, (sx * 0.66, -0.14, 0.64))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.82, -1.72, 1.66), (0.0, -0.02, 0.62), lens=47.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DECLINE DUMBBELL BENCH PRESS"}


def build_incline_smith_machine_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "triceps"),
    )
    build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0)
    build_smith_frame_only(rail_y=0.09, safety_z=0.80)
    ik = _setup_supine_on_incline_bench(arm, joints)

    bar_ctrl = create_empty("IncSmithBarCtrl", (0.0, 0.09, 1.32))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)
    mats = get_gym_materials()
    for sx in (-1, 1):
        _add_cyl(f"ISF_Bearing_{sx}", (sx * 0.66, 0.0, 0.0), 0.032, 0.13, mats["steel"], verts=24, bevel_width=0.005, parent=bar_ctrl)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.34, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.34, 0.0, -0.025))

    # Strict vertical rail travel right over upper sternum (Y=0.09)
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.09, 1.32))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.09, 1.13))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.09, 0.94))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.09, 1.13))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.09, 1.32))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.04, 0.86))
        keyframe_obj_loc(p, 13, (sx * 0.78, -0.10, 0.66))
        keyframe_obj_loc(p, 25, (sx * 0.86, -0.12, 0.52))
        keyframe_obj_loc(p, 37, (sx * 0.76, -0.09, 0.68))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.04, 0.86))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.15, -1.78, 1.92), (0.0, 0.06, 0.84), lens=45.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "INCLINE SMITH BENCH PRESS"}


def build_decline_smith_machine_bench_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt"),
    )
    build_decline_bench(location=(0.0, 0.0, 0.0), decline_deg=15.0)
    build_smith_frame_only(rail_y=0.05, safety_z=0.58)
    ik = _setup_supine_on_decline_bench(arm, joints)

    bar_ctrl = create_empty("DecSmithBarCtrl", (0.0, 0.05, 1.04))
    build_olympic_barbell(bar_ctrl, plate_pairs=1)
    mats = get_gym_materials()
    for sx in (-1, 1):
        _add_cyl(f"DSF_Bearing_{sx}", (sx * 0.66, 0.0, 0.0), 0.032, 0.13, mats["steel"], verts=24, bevel_width=0.005, parent=bar_ctrl)

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.34, 0.0, -0.025))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.34, 0.0, -0.025))

    keyframe_obj_loc(bar_ctrl, 1,  (0.0, 0.05, 1.04))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, 0.05, 0.86))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, 0.05, 0.68))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, 0.05, 0.86))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, 0.05, 1.04))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.66, -0.14, 0.64))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.22, 0.42))
        keyframe_obj_loc(p, 25, (sx * 0.88, -0.26, 0.24))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.20, 0.44))
        keyframe_obj_loc(p, 49, (sx * 0.66, -0.14, 0.64))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.05, -1.85, 1.80), (0.0, 0.02, 0.68), lens=45.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DECLINE SMITH BENCH PRESS"}


def build_decline_machine_chest_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt"),
    )
    _, pivot_ctrl, grip_l, grip_r = build_decline_chest_press_machine()
    ik = _setup_seated_athletic(arm, joints, pelvis_rot=-5.0, spine_rots=(-1.0, -1.0, 0.0), neck_rot=4.0)

    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Low rear pivot: rot_x = 0 deg -> lower chest stretch (Y=-0.14, Z=1.04); rot_x = +30 deg -> strong forward-downward decline press (Y=-0.44, Z=0.80)!
    keyframe_obj_rot(pivot_ctrl, 1,  (0.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 13, (15.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 25, (30.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 37, (15.0, 0, 0))
    keyframe_obj_rot(pivot_ctrl, 49, (0.0, 0, 0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.34, 0.82))
        keyframe_obj_loc(p, 13, (sx * 0.66, 0.10, 0.78))
        keyframe_obj_loc(p, 25, (sx * 0.56, -0.10, 0.76))
        keyframe_obj_loc(p, 37, (sx * 0.66, 0.10, 0.78))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.34, 0.82))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.05), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.75, -1.92, 1.46), (0.0, 0.02, 0.90), lens=47.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "DECLINE CHEST PRESS MACHINE"}


def build_plate_loaded_iso_lateral_chest_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps"),
    )
    _, piv_l, piv_r, grip_l, grip_r = build_plate_loaded_iso_press()
    ik = _setup_seated_athletic(arm, joints, pelvis_rot=-6.0, spine_rots=(-2.0, -2.0, 0.0), neck_rot=5.0)

    ik["IK_Hand_L"].parent = grip_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
    ik["IK_Hand_R"].parent = grip_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Symmetrical converging iso-lateral press: X swings forward (-22 deg), subtle Y converges inward (±7 deg)!
    keyframe_obj_rot(piv_l, 1,  (8.0,  0.0, 0.0))
    keyframe_obj_rot(piv_l, 13, (-7.0, 4.0, 0.0))
    keyframe_obj_rot(piv_l, 25, (-22.0, 8.0, 0.0))
    keyframe_obj_rot(piv_l, 37, (-7.0, 4.0, 0.0))
    keyframe_obj_rot(piv_l, 49, (8.0,  0.0, 0.0))

    keyframe_obj_rot(piv_r, 1,  (8.0,  0.0, 0.0))
    keyframe_obj_rot(piv_r, 13, (-7.0, -4.0, 0.0))
    keyframe_obj_rot(piv_r, 25, (-22.0, -8.0, 0.0))
    keyframe_obj_rot(piv_r, 37, (-7.0, -4.0, 0.0))
    keyframe_obj_rot(piv_r, 49, (8.0,  0.0, 0.0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.36, 0.72))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.16, 0.72))
        keyframe_obj_loc(p, 25, (sx * 0.60, -0.02, 0.74))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.16, 0.72))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.36, 0.72))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.05), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((-2.06, -2.18, 1.64), (0.0, 0.08, 0.98), lens=45.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "ISO-LATERAL CHEST PRESS"}


def build_high_to_low_cable_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("front_delt", "abs"),
    )
    _, anc_l, anc_r = build_cable_crossover_towers(pulley_z=1.92, tower_x=1.08, tower_y=0.22)

    arm.location = Vector((0.0, -0.18, -0.025))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    # 15-deg forward torso hinge, athletic staggered split stance
    set_pose_bone_rot(arm, "pelvis", (9, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (3, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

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

    attach_d_handle("HiLoD_L", ik["IK_Hand_L"], anc_l)
    attach_d_handle("HiLoD_R", ik["IK_Hand_R"], anc_r)

    # High-to-low hugging sweep: wide high (Z=1.42) with slight soft elbow bend -> hands meet in front of lower torso/waist (Z=0.90)!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.56, -0.22, 1.42))
        keyframe_obj_loc(h, 13, (sx * 0.40, -0.50, 1.16))
        keyframe_obj_loc(h, 25, (sx * 0.07, -0.58, 0.90))
        keyframe_obj_loc(h, 37, (sx * 0.40, -0.50, 1.16))
        keyframe_obj_loc(h, 49, (sx * 0.56, -0.22, 1.42))

        keyframe_obj_loc(p, 1,  (sx * 0.85, 0.25, 1.38))
        keyframe_obj_loc(p, 13, (sx * 0.78, -0.20, 1.14))
        keyframe_obj_loc(p, 25, (sx * 0.58, -0.42, 0.98))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.20, 1.14))
        keyframe_obj_loc(p, 49, (sx * 0.85, 0.25, 1.38))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((1.68, -2.76, 1.56), (0.0, -0.06, 1.06), lens=44.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "HIGH-TO-LOW CABLE FLY"}


def build_incline_cable_chest_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0)
    _, anc_l, anc_r = build_cable_crossover_towers(pulley_z=0.22, tower_x=1.18, tower_y=0.24)
    ik = _setup_supine_on_incline_bench(arm, joints)

    attach_d_handle("IncFlyD_L", ik["IK_Hand_L"], anc_l)
    attach_d_handle("IncFlyD_R", ik["IK_Hand_R"], anc_r)

    # Wide stretch at torso plane (F1) -> upward hugging sweep directly above upper sternum (F25)!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.65, 0.14, 0.82))
        keyframe_obj_loc(h, 13, (sx * 0.42, 0.14, 1.14))
        keyframe_obj_loc(h, 25, (sx * 0.10, 0.14, 1.32))
        keyframe_obj_loc(h, 37, (sx * 0.42, 0.14, 1.14))
        keyframe_obj_loc(h, 49, (sx * 0.65, 0.14, 0.82))

        keyframe_obj_loc(p, 1,  (sx * 0.82, 0.04, 0.44))
        keyframe_obj_loc(p, 13, (sx * 0.82, 0.04, 0.72))
        keyframe_obj_loc(p, 25, (sx * 0.68, 0.04, 0.94))
        keyframe_obj_loc(p, 37, (sx * 0.82, 0.04, 0.72))
        keyframe_obj_loc(p, 49, (sx * 0.82, 0.04, 0.44))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((2.06, -2.42, 1.92), (0.0, 0.06, 0.88), lens=43.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "INCLINE BENCH CABLE FLY"}


def build_single_arm_cable_chest_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "obliques", "abs"),
    )
    # Single cable tower further left (X = -1.18m) so taut cable is 100% clearly visible even at full stretch!
    _, anc_r = build_single_cable_tower(tower_x=-1.18, tower_y=0.14, pulley_z=1.30)

    arm.location = Vector((0.18, -0.14, -0.020))
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "pelvis", (3, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))

    # Anti-rotation staggered split stance
    ik["IK_Foot_L"].location = Vector((0.36, -0.36, 0.074))
    ik["IK_Foot_R"].location = Vector((0.00, 0.10, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.38, -0.98, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.02, -0.45, 0.50))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "r", 0.92)
    set_finger_grip(arm, "l", 0.35)

    # Free left hand braced cleanly on left hip!
    ik["IK_Hand_L"].location = Vector((0.36, -0.14, 1.00))
    ik["Pole_Elbow_L"].location = Vector((0.78, 0.15, 1.15))

    # Working right hand gripping D-handle sweeping across midline sternum with generous visible cable tension!
    attach_d_handle("SingleD_R", ik["IK_Hand_R"], anc_r)
    h = ik["IK_Hand_R"]
    p = ik["Pole_Elbow_R"]
    keyframe_obj_loc(h, 1,  (-0.38, -0.18, 1.28))
    keyframe_obj_loc(h, 13, (-0.14, -0.54, 1.25))
    keyframe_obj_loc(h, 25, ( 0.28, -0.60, 1.22))
    keyframe_obj_loc(h, 37, (-0.14, -0.54, 1.25))
    keyframe_obj_loc(h, 49, (-0.38, -0.18, 1.28))

    keyframe_obj_loc(p, 1,  (-0.66, 0.24, 1.18))
    keyframe_obj_loc(p, 13, (-0.60, -0.22, 1.15))
    keyframe_obj_loc(p, 25, (-0.30, -0.55, 1.12))
    keyframe_obj_loc(p, 37, (-0.60, -0.22, 1.15))
    keyframe_obj_loc(p, 49, (-0.66, 0.24, 1.18))

    keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.10), (37, 1.55), (49, 1.10)])
    smooth_all_actions()

    setup_camera((1.55, -2.55, 1.50), (-0.18, -0.04, 1.04), lens=44.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "SINGLE-ARM CABLE FLY"}


def build_seated_cable_chest_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps"),
    )
    build_upright_utility_bench(location=(0.0, 0.0, 0.0))
    # Dual cable towers positioned behind seated bench at seated chest height (Z = 1.02m)
    _, anc_l, anc_r = build_cable_crossover_towers(pulley_z=1.02, tower_x=1.18, tower_y=0.52)
    ik = _setup_seated_athletic(arm, joints, pelvis_rot=-5.0, spine_rots=(1.0, 1.0, 0.0), neck_rot=2.0)

    attach_d_handle("SeatPressD_L", ik["IK_Hand_L"], anc_l)
    attach_d_handle("SeatPressD_R", ik["IK_Hand_R"], anc_r)

    # Converging horizontal cable press: hands start outside pecs -> press forward & slightly inward at Z=1.00m!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.34, -0.14, 1.00))
        keyframe_obj_loc(h, 13, (sx * 0.25, -0.34, 1.00))
        keyframe_obj_loc(h, 25, (sx * 0.14, -0.54, 1.00))
        keyframe_obj_loc(h, 37, (sx * 0.25, -0.34, 1.00))
        keyframe_obj_loc(h, 49, (sx * 0.34, -0.14, 1.00))

        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.34, 0.68))
        keyframe_obj_loc(p, 13, (sx * 0.68, 0.12, 0.68))
        keyframe_obj_loc(p, 25, (sx * 0.56, -0.06, 0.72))
        keyframe_obj_loc(p, 37, (sx * 0.68, 0.12, 0.68))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.34, 0.68))

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.05), (37, 1.55), (49, 1.15)])
    smooth_all_actions()

    setup_camera((1.92, -2.45, 1.58), (0.0, 0.08, 0.94), lens=43.0)
    return scene, {"stretch_frame": 1, "peak_frame": 25, "label": "SEATED CABLE CHEST PRESS"}


def build_incline_dumbbell_fly(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    build_incline_bench(location=(0.0, 0.0, 0.0), incline_deg=30.0)
    ik = _setup_supine_on_incline_bench(arm, joints)

    db_l = build_hex_dumbbell("IncFlyDB_L", scale=0.88)
    db_r = build_hex_dumbbell("IncFlyDB_R", scale=0.88)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, 0.028), rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, 0.028), rot_deg=(0, 0, 90))

    # Wide circular fly arc over 30-deg incline upper chest (fixed ~150 deg soft elbow bend)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.14, 0.14, 1.32))
        keyframe_obj_loc(h, 13, (sx * 0.44, 0.14, 1.14))
        keyframe_obj_loc(h, 25, (sx * 0.66, 0.14, 0.84))
        keyframe_obj_loc(h, 37, (sx * 0.44, 0.14, 1.14))
        keyframe_obj_loc(h, 49, (sx * 0.14, 0.14, 1.32))

        keyframe_obj_loc(p, 1,  (sx * 0.72, 0.04, 0.96))
        keyframe_obj_loc(p, 13, (sx * 0.84, 0.04, 0.70))
        keyframe_obj_loc(p, 25, (sx * 0.82, 0.04, 0.46))
        keyframe_obj_loc(p, 37, (sx * 0.84, 0.04, 0.70))
        keyframe_obj_loc(p, 49, (sx * 0.72, 0.04, 0.96))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.75, -1.78, 1.98), (0.0, 0.04, 0.80), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "INCLINE DUMBBELL CHEST FLY"}


def build_dumbbell_squeeze_press(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "triceps", "front_delt"),
    )
    build_flat_bench(location=(0.0, 0.0, 0.0))
    ik = _setup_supine_on_flat_bench(arm, joints)

    # Neutral grip hex dumbbells tightly crushed flat-side-to-flat-side along midline!
    # Head radius is ~0.072m -> placing handles at X = ±0.074m presses flat hex faces flush together!
    db_l = build_hex_dumbbell("HexSqDB_L", scale=0.95)
    db_r = build_hex_dumbbell("HexSqDB_R", scale=0.95)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, 0.030), rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, 0.030), rot_deg=(0, 0, 90))

    # Strict vertical midline squeeze press with close-tucked elbows (~30 deg from ribs)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.075, 0.19, 1.11))
        keyframe_obj_loc(h, 13, (sx * 0.075, 0.17, 0.92))
        keyframe_obj_loc(h, 25, (sx * 0.075, 0.15, 0.74))
        keyframe_obj_loc(h, 37, (sx * 0.075, 0.17, 0.92))
        keyframe_obj_loc(h, 49, (sx * 0.075, 0.19, 1.11))

        keyframe_obj_loc(p, 1,  (sx * 0.45, -0.18, 0.66))
        keyframe_obj_loc(p, 13, (sx * 0.54, -0.26, 0.44))
        keyframe_obj_loc(p, 25, (sx * 0.60, -0.32, 0.30))
        keyframe_obj_loc(p, 37, (sx * 0.54, -0.26, 0.44))
        keyframe_obj_loc(p, 49, (sx * 0.45, -0.18, 0.66))

    keyframe_muscle_pulse(mat, [(1, 2.10), (13, 1.65), (25, 1.35), (37, 1.75), (49, 2.10)])
    smooth_all_actions()

    setup_camera((1.88, -1.35, 1.85), (0.0, 0.00, 0.64), lens=48.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DUMBBELL SQUEEZE PRESS"}


def build_dumbbell_pullover(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest", "upper_chest"),
        secondary_muscles=("lats", "triceps", "abs"),
    )
    build_flat_bench(location=(0.0, 0.0, 0.0))
    ik = _setup_supine_on_flat_bench(arm, joints)

    # Single vertical hex dumbbell cupped by both hands along a true circular shoulder-flexion arc!
    # Pivot centered cleanly at shoulder axis (0.0, +0.26, 0.56), radius = 0.55m!
    arc_pivot = create_empty("PulloverArcPivot", (0.0, 0.26, 0.56))
    db_holder = create_empty("PulloverDBHolder", (0.0, 0.0, 0.55), parent=arc_pivot)

    db = build_hex_dumbbell("PulloverDB", scale=1.08)
    # Orient dumbbell shaft radially along local Z so top hex head sits cleanly in cupped palms!
    _attach_prop(db, db_holder, offset=(0.0, 0.0, -0.08), rot_deg=(0, 90, 0))

    # Both hands cup inner face of top dumbbell plate
    ik["IK_Hand_L"].parent = db_holder
    ik["IK_Hand_L"].location = Vector((0.065, 0.0, 0.0))
    ik["IK_Hand_R"].parent = db_holder
    ik["IK_Hand_R"].location = Vector((-0.065, 0.0, 0.0))
    set_finger_grip(arm, "l", 0.55)
    set_finger_grip(arm, "r", 0.55)

    # Rotate arc_pivot around X:
    # rot_x = +12 deg -> directly over mid-chest (Y=+0.15, Z=1.10) [PEAK!]
    # rot_x = -88 deg -> deep overhead stretch behind head just below bench level (Y=+0.81, Z=0.58) [STRETCH!]
    keyframe_obj_rot(arc_pivot, 1,  (12.0, 0, 0))
    keyframe_obj_rot(arc_pivot, 13, (-38.0, 0, 0))
    keyframe_obj_rot(arc_pivot, 25, (-88.0, 0, 0))
    keyframe_obj_rot(arc_pivot, 37, (-38.0, 0, 0))
    keyframe_obj_rot(arc_pivot, 49, (12.0, 0, 0))

    # Keep gentle ~155 deg elbow flare outward along the pullover arc
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.52, -0.05, 0.80))
        keyframe_obj_loc(p, 13, (sx * 0.56, 0.44, 0.96))
        keyframe_obj_loc(p, 25, (sx * 0.54, 0.65, 0.62))
        keyframe_obj_loc(p, 37, (sx * 0.56, 0.44, 0.96))
        keyframe_obj_loc(p, 49, (sx * 0.52, -0.05, 0.80))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.50), (25, 1.15), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    # Side-3/4 right camera showcasing the entire overhead pullover arc clearly!
    setup_camera((2.28, -0.68, 1.48), (0.0, 0.14, 0.66), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DUMBBELL CHEST PULLOVER"}


def build_parallel_bar_chest_dip(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("triceps", "front_delt", "abs"),
    )
    bar_x = 0.29
    bar_z = 1.26
    build_parallel_dip_station(bar_x=bar_x, bar_z=bar_z)

    # Suspended cleanly BETWEEN parallel dip bars with ~22 deg forward chest-dip torso lean!
    # At rot_x=+22 deg, shoulder local (0,0,1.44) -> (0, -0.54, +1.335).
    # Placing arm at (0, +0.40, +0.42) puts shoulders at Y=-0.14, Z=1.755 directly over hands at Y=-0.10, Z=1.275!
    arm.location = Vector((0.0, 0.40, 0.42))
    arm.rotation_euler = Euler((math.radians(22.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

    # Hands locked stationary onto the parallel rubber dip grips directly beneath the shoulders!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((bar_x, -0.10, bar_z + 0.015))
    ik["IK_Hand_R"].location = Vector((-bar_x, -0.10, bar_z + 0.015))

    # Knees bent cleanly behind with ankles neatly crossed, moving smoothly in lockstep with body!
    ik["IK_Foot_L"].parent = arm
    ik["IK_Foot_R"].parent = arm
    ik["Pole_Knee_L"].parent = arm
    ik["Pole_Knee_R"].parent = arm
    ik["IK_Foot_L"].location = Vector((-0.02, 0.30, 0.42))
    ik["IK_Foot_R"].location = Vector((0.04, 0.34, 0.40))
    ik["Pole_Knee_L"].location = Vector((0.16, -0.60, 0.52))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.60, 0.52))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Animate suspended body descending smoothly (-0.29m) between the bars into deep chest dip & pressing back up!
    keyframe_obj_loc(arm, 1,  (0.0, 0.40, 0.42))
    keyframe_obj_loc(arm, 13, (0.0, 0.38, 0.275))
    keyframe_obj_loc(arm, 25, (0.0, 0.36, 0.13))
    keyframe_obj_loc(arm, 37, (0.0, 0.38, 0.275))
    keyframe_obj_loc(arm, 49, (0.0, 0.40, 0.42))

    # Elbows angle ~35 deg outward & backward as chest drops smoothly between parallel bars
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.48, 0.42, 1.62))
        keyframe_obj_loc(p, 13, (sx * 0.62, 0.48, 1.58))
        keyframe_obj_loc(p, 25, (sx * 0.72, 0.54, 1.54))
        keyframe_obj_loc(p, 37, (sx * 0.62, 0.48, 1.58))
        keyframe_obj_loc(p, 49, (sx * 0.48, 0.42, 1.62))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.50), (25, 1.15), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((2.08, -2.18, 1.76), (0.0, 0.04, 1.30), lens=44.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "PARALLEL-BAR CHEST DIP"}


def build_standard_push_up(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest",),
        secondary_muscles=("upper_chest", "front_delt", "triceps", "abs"),
    )
    build_gym_floor_mat(location=(0.0, 0.05, 0.0), dims=(1.10, 2.15, 0.020))

    # Rigid head-to-heel floor plank pivoting cleanly at toes (Y = +0.94, Z = 0.045)
    # At rot_x = 71.0 deg: shoulders at Z ≈ 0.51m (straight-arm top plank);
    # At rot_x = 81.5 deg: shoulders at Z ≈ 0.26m (~80 deg elbow bend, vertical forearms, chest ~7cm above mat, zero clipping!)
    arm.location = Vector((0.0, 0.94, 0.045))
    arm.rotation_euler = Euler((math.radians(71.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.12, 0.92, 0.095))
    ik["IK_Foot_R"].location = Vector((-0.12, 0.92, 0.095))
    ik["Pole_Knee_L"].location = Vector((0.14, 0.25, -0.35))
    ik["Pole_Knee_R"].location = Vector((-0.14, 0.25, -0.35))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (42, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (42, 0, 0))

    # Hands planted firmly on gym mat slightly wider than shoulders (X = ±0.34m) so forearms stay vertical at bottom!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.34, -0.44, 0.040))
    ik["IK_Hand_R"].location = Vector((-0.34, -0.44, 0.040))
    set_finger_grip(arm, "l", 0.08)
    set_finger_grip(arm, "r", 0.08)

    keyframe_obj_rot(arm, 1,  (71.0, 0, 0))
    keyframe_obj_rot(arm, 13, (76.2, 0, 0))
    keyframe_obj_rot(arm, 25, (81.5, 0, 0))
    keyframe_obj_rot(arm, 37, (76.2, 0, 0))
    keyframe_obj_rot(arm, 49, (71.0, 0, 0))

    # Elbows tuck cleanly at ~45 deg arrow angle back toward hips (Y > 0, moderate Z)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.56, 0.04, 0.42))
        keyframe_obj_loc(p, 13, (sx * 0.66, 0.14, 0.40))
        keyframe_obj_loc(p, 25, (sx * 0.72, 0.22, 0.36))
        keyframe_obj_loc(p, 37, (sx * 0.66, 0.14, 0.40))
        keyframe_obj_loc(p, 49, (sx * 0.56, 0.04, 0.42))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.50), (25, 1.15), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.78, -1.68, 0.96), (0.0, 0.08, 0.32), lens=46.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "STANDARD PUSH-UP"}


def build_decline_push_up(res=640, samples=16, frame_end=48):
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("upper_chest",),
        secondary_muscles=("mid_chest", "front_delt", "triceps", "abs"),
    )
    build_gym_floor_mat(location=(0.0, -0.25, 0.0), dims=(1.10, 1.65, 0.020))
    # Flat bench transversely behind athlete elevating feet at Z=0.45m, Y=+0.95m
    build_flat_bench(location=(0.0, 0.96, 0.0), rot_z=math.pi / 2)

    # Pivot rigid downward-sloping decline plank from elevated toes on bench pad (Y=+0.86, Z=0.47)!
    # At rot_x = 89.5 deg: straight-arm decline plank (shoulders Z ≈ 0.48m, feet at 0.47m)
    # At rot_x = 98.5 deg: shoulders at Z ≈ 0.26m (~80 deg elbow bend, vertical forearms, upper chest ~7cm above mat!)
    arm.location = Vector((0.0, 0.86, 0.47))
    arm.rotation_euler = Euler((math.radians(89.5), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()
    ik = setup_limb_ik(arm, joints)

    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

    # Toes anchored cleanly atop flat bench pad
    ik["IK_Foot_L"].location = Vector((0.12, 0.86, 0.50))
    ik["IK_Foot_R"].location = Vector((-0.12, 0.86, 0.50))
    ik["Pole_Knee_L"].location = Vector((0.14, 0.25, 0.05))
    ik["Pole_Knee_R"].location = Vector((-0.14, 0.25, 0.05))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)
    set_pose_bone_rot(arm, "foot_l", (40, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (40, 0, 0))

    # Hands planted on gym mat slightly wider than shoulders (X = ±0.34m) directly under shoulders (Y = -0.56m)!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.34, -0.56, 0.040))
    ik["IK_Hand_R"].location = Vector((-0.34, -0.56, 0.040))
    set_finger_grip(arm, "l", 0.08)
    set_finger_grip(arm, "r", 0.08)

    keyframe_obj_rot(arm, 1,  (89.5, 0, 0))
    keyframe_obj_rot(arm, 13, (94.0, 0, 0))
    keyframe_obj_rot(arm, 25, (98.5, 0, 0))
    keyframe_obj_rot(arm, 37, (94.0, 0, 0))
    keyframe_obj_rot(arm, 49, (89.5, 0, 0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.56, -0.08, 0.44))
        keyframe_obj_loc(p, 13, (sx * 0.66,  0.02, 0.42))
        keyframe_obj_loc(p, 25, (sx * 0.72,  0.10, 0.38))
        keyframe_obj_loc(p, 37, (sx * 0.66,  0.02, 0.42))
        keyframe_obj_loc(p, 49, (sx * 0.56, -0.08, 0.44))

    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.50), (25, 1.15), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    setup_camera((1.98, -1.72, 1.18), (0.0, 0.14, 0.40), lens=45.0)
    return scene, {"stretch_frame": 25, "peak_frame": 1, "label": "DECLINE PUSH-UP"}


# ---------------------------------------------------------------------------
# Registry of all 17 v2 Chest Exercises
# ---------------------------------------------------------------------------

CHEST_V2_EXERCISES = [
    ("incline-barbell-bench-press", build_incline_barbell_bench_press),
    ("decline-barbell-bench-press", build_decline_barbell_bench_press),
    ("decline-dumbbell-bench-press", build_decline_dumbbell_bench_press),
    ("incline-smith-machine-bench-press", build_incline_smith_machine_bench_press),
    ("decline-smith-machine-bench-press", build_decline_smith_machine_bench_press),
    ("decline-machine-chest-press", build_decline_machine_chest_press),
    ("plate-loaded-iso-lateral-chest-press", build_plate_loaded_iso_lateral_chest_press),
    ("high-to-low-cable-fly", build_high_to_low_cable_fly),
    ("incline-cable-chest-fly", build_incline_cable_chest_fly),
    ("single-arm-cable-chest-fly", build_single_arm_cable_chest_fly),
    ("seated-cable-chest-press", build_seated_cable_chest_press),
    ("incline-dumbbell-fly", build_incline_dumbbell_fly),
    ("dumbbell-squeeze-press", build_dumbbell_squeeze_press),
    ("dumbbell-pullover", build_dumbbell_pullover),
    ("parallel-bar-chest-dip", build_parallel_bar_chest_dip),
    ("standard-push-up", build_standard_push_up),
    ("decline-push-up", build_decline_push_up),
]

CHEST_V2_MAP = dict(CHEST_V2_EXERCISES)
ALL_CHEST_V2_IDS = [cid for cid, _ in CHEST_V2_EXERCISES]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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


def _build_qa_grid(entries, out_png, title, frames_per_row=2):
    """Build either 2-frame (preflight) or 4-frame (final) labeled obsidian QA grid via PIL."""
    helper = f"""
import json, os
from PIL import Image, ImageDraw, ImageFont

entries = json.loads({json.dumps(json.dumps(entries))})
out_png = {json.dumps(out_png)}
title = {json.dumps(title)}
fpr = {int(frames_per_row)}

def load_font(sz, bold=True):
    paths = ['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']
    for p in paths:
        if os.path.exists(p): return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

cols = 2 if fpr == 2 else 1
tile = 230 if fpr == 2 else 256
gap_in = 6
card_pad = 10
card_w = tile * fpr + gap_in * (fpr - 1) + card_pad * 2
card_h = tile + 40 + card_pad
outer_pad = 18
header_h = 56
rows = (len(entries) + cols - 1) // cols
W = outer_pad + cols * (card_w + outer_pad)
H = header_h + rows * (card_h + outer_pad) + outer_pad

canvas = Image.new("RGB", (W, H), (7, 9, 13))
draw = ImageDraw.Draw(canvas)
f_hdr = load_font(20, True)
f_name = load_font(14, True)
f_tag = load_font(11, True)

draw.rectangle([outer_pad, 14, outer_pad + 4, 40], fill=(0, 229, 255))
draw.text((outer_pad + 14, 16), title, fill=(242, 246, 255), font=f_hdr)

for idx, e in enumerate(entries):
    r, c = divmod(idx, cols)
    x = outer_pad + c * (card_w + outer_pad)
    y = header_h + r * (card_h + outer_pad)
    draw.rounded_rectangle([x, y, x + card_w, y + card_h], radius=10, fill=(15, 19, 27), outline=(35, 44, 61), width=1)
    card_title = f"{{idx+1:02d}}. {{e['label']}}" if fpr == 2 else f"{{idx+1:02d}}. {{e['label']}}  ({{e['id']}})"
    draw.text((x + card_pad, y + 9), card_title, fill=(240, 245, 255), font=f_name)
    for j, (fpath, tag, is_peak) in enumerate(e["panels"]):
        im = Image.open(fpath).convert("RGB").resize((tile, tile), Image.Resampling.LANCZOS)
        ix = x + card_pad + j * (tile + gap_in)
        iy = y + 32
        canvas.paste(im, (ix, iy))
        bw = 74 if len(tag) <= 7 else 92
        draw.rectangle([ix + 6, iy + 6, ix + bw, iy + 23], fill=(7, 9, 13))
        draw.text((ix + 10, iy + 8), tag, fill=(0, 229, 255) if is_peak else (165, 182, 210), font=f_tag)

os.makedirs(os.path.dirname(out_png), exist_ok=True)
canvas.save(out_png, "PNG")
print("SAVED QA GRID:", out_png, f"({{W}}x{{H}})")
"""
    subprocess.run(["python3", "-c", helper], check=True)


def _write_manifest(exercises_dir, manifest_path):
    records = []
    for ex_id in ALL_CHEST_V2_IDS:
        mp4 = os.path.join(exercises_dir, f"{ex_id}.mp4")
        thumb = os.path.join(exercises_dir, f"{ex_id}_thumb.webp")
        # Full decode verification via ffmpeg -v error -i <mp4> -f null -
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", mp4, "-f", "null", "-"],
            check=True,
        )
        # ffprobe MP4 stream check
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
        assert w == 640 and h == 640 and nb == 48 and dur_ms == 2000, f"Bad MP4 stream for {ex_id}: {stream}"

        # Verify WebP thumbnail is valid 640x640
        tprobe = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height",
             "-of", "json", thumb],
            text=True,
        )
        ts = json.loads(tprobe)["streams"][0]
        assert int(ts["width"]) == 640 and int(ts["height"]) == 640, f"Bad WebP for {ex_id}: {ts}"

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
    p.add_argument("--only", nargs="*", default=None)
    p.add_argument("--res", type=int, default=640)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--frames", type=int, default=48)
    return p.parse_args(argv)


def main():
    args = parse_args()
    exercises_dir = os.path.join(STORE_ROOT, "media", "exercises")
    qa_dir = os.path.join(STORE_ROOT, "media", "qa")
    qa_frames_dir = "/tmp/chest_v2_qa_frames"
    os.makedirs(exercises_dir, exist_ok=True)
    os.makedirs(qa_dir, exist_ok=True)
    os.makedirs(qa_frames_dir, exist_ok=True)

    target_list = CHEST_V2_EXERCISES if not args.only else [(k, CHEST_V2_MAP[k]) for k in args.only]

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
            entries.append({
                "id": ex_id,
                "label": meta["label"],
                "panels": [(s_path, "STRETCH", False), (p_path, "PEAK", True)],
            })
            print(f"PREFLIGHT {ex_id}: {time.time() - t0:.2f}s", flush=True)
        _build_qa_grid(entries, "/tmp/preflight_chest_v2.png",
                       "CHEST V2 PREFLIGHT QA (320x320 @ 8 SAMPLES)", frames_per_row=2)
        print(f"PREFLIGHT_COMPLETE total={time.time() - t_all:.1f}s")

    elif args.mode == "render":
        for ex_id, builder in target_list:
            seq_dir = f"/tmp/render_seq_v2_{ex_id}"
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
            # Save all 4 QA keyframes (1, 13, 25, 37) for final 4-panel sheet_chest_v2.png
            for kf in (1, 13, 25, 37):
                shutil.copy2(os.path.join(seq_dir, f"frame_{kf:04d}.png"),
                             os.path.join(qa_frames_dir, f"{ex_id}_f{kf:02d}.png"))
            shutil.rmtree(seq_dir, ignore_errors=True)
            print(f"RENDERED {ex_id}: {dt:.1f}s | mp4={os.path.getsize(mp4)}B | thumb={os.path.getsize(thumb)}B", flush=True)

    elif args.mode == "finalize":
        # Extract any missing QA keyframes directly from encoded MP4s so re-running finalize is always safe
        entries = []
        for ex_id, _ in CHEST_V2_EXERCISES:
            mp4 = os.path.join(exercises_dir, f"{ex_id}.mp4")
            panels = []
            for idx_0, kf in ((0, 1), (12, 13), (24, 25), (36, 37)):
                fpath = os.path.join(qa_frames_dir, f"{ex_id}_f{kf:02d}.png")
                if not os.path.exists(fpath):
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", mp4, "-vf", f"select=eq(n\\,{idx_0})", "-vframes", "1", fpath],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                panels.append((fpath, f"FRAME {kf:02d}", kf in (1, 25)))
            entries.append({
                "id": ex_id,
                "label": ex_id.replace("-", " ").upper(),
                "panels": panels,
            })

        _build_qa_grid(entries, os.path.join(qa_dir, "sheet_chest_v2.png"),
                       "OBSIDIAN FIT  •  CHEST V2 FINAL QA (17 EXERCISES  •  4 KEYFRAMES EACH  •  640x640)",
                       frames_per_row=4)
        _write_manifest(exercises_dir, os.path.join(SLICE_DIR, "chest_v2_manifest.json"))


if __name__ == "__main__":
    main()
