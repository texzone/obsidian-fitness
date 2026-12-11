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
MANIFEST_PATH = os.path.join(SLICES_DIR, "back_v2b_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_back_v2b.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_back_v2b.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "single-arm-seated-cable-row",
    "wide-grip-seated-cable-row",
    "high-row-machine",
    "inverted-bodyweight-row",
    "dumbbell-shrug",
    "barbell-shrug",
    "seated-back-extension-machine",
    "barbell-rack-pull",
]

EXERCISE_LABELS = {
    "single-arm-seated-cable-row": "SINGLE-ARM SEATED CABLE ROW",
    "wide-grip-seated-cable-row": "WIDE-GRIP SEATED CABLE ROW",
    "high-row-machine": "PLATE-LOADED HIGH ROW MACHINE",
    "inverted-bodyweight-row": "INVERTED BODYWEIGHT ROW",
    "dumbbell-shrug": "STANDING DUMBBELL SHRUG",
    "barbell-shrug": "STANDING BARBELL SHRUG",
    "seated-back-extension-machine": "SEATED BACK EXTENSION MACHINE",
    "barbell-rack-pull": "BARBELL RACK PULL",
}


def _blender_imports():
    if BLENDER_DIR not in sys.path:
        sys.path.insert(0, BLENDER_DIR)
    import bpy
    from mathutils import Vector, Euler, Matrix
    from studio_setup import setup_obsidian_studio, setup_camera
    from mannequin_builder import build_mannequin, keyframe_muscle_pulse
    import equipment_props as eq
    import rig_pose as rp
    return {
        "bpy": bpy,
        "Vector": Vector,
        "Euler": Euler,
        "Matrix": Matrix,
        "setup_obsidian_studio": setup_obsidian_studio,
        "setup_camera": setup_camera,
        "build_mannequin": build_mannequin,
        "keyframe_muscle_pulse": keyframe_muscle_pulse,
        "eq": eq,
        "rp": rp,
    }


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


def _attach_prop(b, prop, parent_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    prop.parent = parent_obj
    prop.location = b["Vector"](local_offset)
    prop.rotation_euler = b["Euler"](tuple(math.radians(a) for a in local_rot_deg), "XYZ")


# ==============================================================================
# SELF-CONTAINED BACK V2B EQUIPMENT PROPS
# ==============================================================================

def build_seated_row_station(b, location=(0.0, 0.0, 0.0), pulley_z=0.80):
    """Commercial seated low-row cable station with long bench, dual footplates, pulley & weight stack."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("SeatedRowStationRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    eq._add_beveled_box("SR_Spine", (0.0, -0.35, 0.032), (0.10, 1.85, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("SR_RearFoot", (0.0, 0.52, 0.030), (0.58, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("SR_FrontFoot", (0.0, -1.20, 0.030), (0.70, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    eq._add_beveled_box("SR_BenchPostF", (0.0, -0.22, 0.24), (0.072, 0.072, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SR_BenchPostR", (0.0, 0.44, 0.24), (0.072, 0.072, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SR_BenchPad", (0.0, 0.11, 0.448), (0.34, 0.86, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    eq._add_beveled_box("SR_FootSupport", (0.0, -0.72, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SR_FootCross", (0.0, -0.70, 0.31), (0.48, 0.060, 0.060), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"SR_FootPlate_{sx}", (sx * 0.18, -0.66, 0.32), (0.16, 0.024, 0.30),
            mats["steel"], bevel_width=0.005, rot=(math.radians(-26), 0.0, 0.0), parent=root,
        )
        eq._add_beveled_box(
            f"SR_FootGrip_{sx}", (sx * 0.18, -0.645, 0.32), (0.13, 0.008, 0.26),
            mats["rubber"], bevel_width=0.003, rot=(math.radians(-26), 0.0, 0.0), parent=root,
        )

    for sx in (-1, 1):
        eq._add_beveled_box(f"SR_Post_{sx}", (sx * 0.24, -1.16, 1.05), (0.072, 0.072, 2.04), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_cyl(f"SR_Rod_{sx}", (sx * 0.11, -1.16, 0.98), 0.011, 1.84, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    eq._add_beveled_box("SR_TopBar", (0.0, -1.16, 2.06), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.056
        eq._add_beveled_box(f"SR_Plate_{i}", (0.0, -1.16, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    eq._add_cyl("SR_Pin", (0.0, -1.095, 0.16 + 6 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    eq._add_beveled_box("SR_PulleyCol", (0.0, -0.96, pulley_z * 0.55), (0.072, 0.072, pulley_z + 0.04), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SR_PulleyHousing", (0.0, -0.90, pulley_z), (0.068, 0.14, 0.095), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_cyl("SR_PulleyWheel", (0.0, -0.88, pulley_z), 0.055, 0.022, mats["chrome"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    pulley_anchor = rp.create_empty("SR_PulleyAnchor", (location[0], location[1] - 0.84, location[2] + pulley_z))
    return root, pulley_anchor


def build_single_d_handle_horizontal(b, handle_ctrl, pulley_anchor):
    """Commercial stirrup D-handle with vertical neutral rubber grip (along Z) and swivel facing -Y pulley."""
    eq, rp = b["eq"], b["rp"]
    mats = eq.get_gym_materials()

    eq._add_cyl("SDH_Grip", (0.0, 0.0, 0.0), 0.0175, 0.138, mats["rubber"], verts=24, bevel_width=0.004, parent=handle_ctrl)
    eq._add_cyl("SDH_Core", (0.0, 0.0, 0.0), 0.013, 0.155, mats["chrome"], verts=20, bevel_width=0.002, parent=handle_ctrl)
    for sz in (-1, 1):
        eq._add_cyl(
            f"SDH_Arm_{sz}", (0.0, -0.052, sz * 0.048), 0.0065, 0.125, mats["chrome"],
            verts=16, rot=(math.radians(90 + sz * 26), 0.0, 0.0), bevel_width=0.001, parent=handle_ctrl,
        )
    eq._add_cyl("SDH_Swivel", (0.0, -0.112, 0.0), 0.015, 0.036, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=handle_ctrl)
    cable_pt = rp.create_empty("SDH_CablePt", (0.0, -0.125, 0.0), parent=handle_ctrl)
    eq.create_dynamic_segment("SingleDHandleCable", pulley_anchor, cable_pt, 0.0045, mats["cable"])
    return handle_ctrl


def build_wide_row_bar(b, bar_ctrl, pulley_anchor, width=0.92):
    """Wide ergonomic commercial lat/row bar for wide-grip seated cable row with horizontal swivel facing -Y."""
    eq, rp = b["eq"], b["rp"]
    mats = eq.get_gym_materials()

    eq._add_cyl("WRB_Swivel", (0.0, -0.042, 0.0), 0.015, 0.062, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=bar_ctrl)
    eq._add_cyl("WRB_Center", (0.0, 0.0, 0.0), 0.0145, width * 0.68, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    angle = math.radians(16)
    arm_len = 0.22
    for sx in (-1, 1):
        cx = sx * (width * 0.34 + math.cos(angle) * arm_len * 0.5)
        cy = math.sin(angle) * arm_len * 0.5
        rot_z = -sx * angle
        eq._add_cyl(
            f"WRB_Wing_{sx}", (cx, cy, 0.0), 0.0145, arm_len, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, rot_z), bevel_width=0.002, parent=bar_ctrl,
        )
        eq._add_cyl(
            f"WRB_Grip_{sx}", (cx, cy, 0.0), 0.0195, 0.165, mats["rubber"],
            verts=24, rot=(0, math.pi / 2, rot_z), bevel_width=0.004, parent=bar_ctrl,
        )
        eq._add_cyl(
            f"WRB_Cap_{sx}", (sx * (width * 0.34 + math.cos(angle) * arm_len), math.sin(angle) * arm_len, 0.0),
            0.022, 0.014, mats["chrome"], verts=20, rot=(0, math.pi / 2, rot_z), bevel_width=0.002, parent=bar_ctrl,
        )
    cable_pt = rp.create_empty("WRB_CablePt", (0.0, -0.068, 0.0), parent=bar_ctrl)
    eq.create_dynamic_segment("WideRowCableLine", pulley_anchor, cable_pt, 0.0045, mats["cable"])
    return bar_ctrl


def build_hammer_high_row_machine(b, location=(0.0, 0.0, 0.0)):
    """Commercial Hammer Strength plate-loaded iso-lateral high row machine with chest pad & plate horns."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("HighRowMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial H-base frame
    eq._add_beveled_box("HR_BaseSpine", (0.0, -0.46, 0.034), (0.11, 1.48, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("HR_RearFoot", (0.0, 0.24, 0.032), (0.68, 0.085, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("HR_FrontFoot", (0.0, -1.14, 0.032), (0.94, 0.085, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(f"HR_SideRunner_{sx}", (sx * 0.42, -0.62, 0.032), (0.072, 1.04, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Seat post + contoured seat pad (pad top Z = 0.48m)
    eq._add_beveled_box("HR_SeatPost", (0.0, 0.04, 0.24), (0.078, 0.078, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("HR_SeatPad", (0.0, 0.02, 0.448), (0.34, 0.36, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Footrest crossbar & rubber pegs
    eq._add_beveled_box("HR_FootBar", (0.0, -0.44, 0.14), (0.56, 0.055, 0.055), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        eq._add_cyl(f"HR_FootPeg_{sx}", (sx * 0.22, -0.44, 0.14), 0.028, 0.15, mats["rubber"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)

    # Chest support column & angled sternum pad (flush with athlete's chest at Y = -0.22, Z = 0.94)
    eq._add_beveled_box("HR_ChestPost", (0.0, -0.40, 0.50), (0.070, 0.070, 0.92), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("HR_ChestArm", (0.0, -0.31, 0.94), (0.058, 0.22, 0.058), mats["steel"], bevel_width=0.005, parent=root)
    eq._add_beveled_box(
        "HR_ChestPad", (0.0, -0.22, 0.94), (0.25, 0.074, 0.36), mats["leather"],
        bevel_width=0.018, segments=4, rot=(math.radians(-6), 0.0, 0.0), parent=root,
    )

    # Twin heavy front A-frame uprights supporting the dual iso-lateral pivot axle at (Y=-0.52, Z=0.88)
    for sx in (-1, 1):
        eq._add_beveled_box(f"HR_FrontPost_{sx}", (sx * 0.42, -0.92, 0.62), (0.074, 0.074, 1.18), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_beveled_box(
            f"HR_DiagBrace_{sx}", (sx * 0.42, -0.70, 0.52), (0.068, 0.068, 0.96), mats["steel"],
            bevel_width=0.006, rot=(math.radians(-30), 0.0, 0.0), parent=root,
        )
        eq._add_beveled_box(f"HR_PivotTower_{sx}", (sx * 0.42, -0.52, 0.46), (0.072, 0.072, 0.88), mats["steel"], bevel_width=0.007, parent=root)
        # Rear plate storage horn on base
        eq._add_cyl(f"HR_StoreHorn_{sx}", (sx * 0.52, -0.92, 0.42), 0.024, 0.22, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    eq._add_beveled_box("HR_FrontCross", (0.0, -0.92, 1.16), (0.90, 0.078, 0.078), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_cyl("HR_PivotAxle", (0.0, -0.52, 0.88), 0.028, 0.96, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

    # Dual independent iso-lateral lever arms pivoting around X at (±0.35, -0.52, 0.88)
    # Local handle at (-sx*0.07, +0.11, +0.51):
    #   theta = 0°   -> world (±0.28, -0.41, 1.39) [high forward reach!]
    #   theta = -64° -> world (±0.28, -0.01, 1.00) [diagonal pull down & back to ribs!]
    pivots = {}
    grips = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        piv = rp.create_empty(f"HR_Pivot_{side}", (sx * 0.35, -0.52, 0.88), parent=root)
        # Pivot bearing hub
        eq._add_cyl(f"HR_Hub_{side}", (0.0, 0.0, 0.0), 0.048, 0.072, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=piv)
        eq._add_cyl(f"HR_HubAccent_{side}", (sx * 0.038, 0.0, 0.0), 0.032, 0.006, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=piv)

        # Upper sweeping handle lever arm rising up/back to (0, 0.11, 0.51)
        eq._add_beveled_box(
            f"HR_UpperArm_{side}", (0.0, 0.055, 0.255), (0.052, 0.060, 0.54), mats["steel"],
            bevel_width=0.006, rot=(math.radians(-12), 0.0, 0.0), parent=piv,
        )
        # Inward chrome handle mount + ergonomic angled rubber grip
        eq._add_beveled_box(f"HR_GripBrk_{side}", (-sx * 0.04, 0.11, 0.51), (0.095, 0.038, 0.038), mats["chrome"], bevel_width=0.004, parent=piv)
        eq._add_cyl(
            f"HR_Grip_{side}", (-sx * 0.075, 0.11, 0.51), 0.018, 0.175, mats["rubber"],
            verts=24, rot=(0, math.radians(78), 0), bevel_width=0.004, parent=piv,
        )
        eq._add_cyl(
            f"HR_GripCap_{side}", (-sx * 0.155, 0.11, 0.49), 0.019, 0.012, mats["accent"],
            verts=20, rot=(0, math.radians(78), 0), bevel_width=0.002, parent=piv,
        )

        # Forward counter-arm extending downward-forward to (-Y, -Z) holding chrome weight horn + 2x 20kg bumper plates!
        eq._add_beveled_box(
            f"HR_PlateArm_{side}", (0.0, -0.22, -0.02), (0.052, 0.46, 0.058), mats["steel"],
            bevel_width=0.006, rot=(math.radians(-6), 0.0, 0.0), parent=piv,
        )
        # Chrome Olympic loading horn projecting outward (±X) at authentic mid-height
        eq._add_cyl(
            f"HR_PlateHorn_{side}", (sx * 0.14, -0.40, -0.05), 0.024, 0.28, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=piv,
        )
        # Two loaded 20kg matte rubber bumper plates with cyan accent stripe!
        eq._add_cyl(
            f"HR_Plate1_{side}", (sx * 0.085, -0.40, -0.05), 0.21, 0.048, mats["rubber"],
            verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=piv,
        )
        eq._add_cyl(
            f"HR_Plate2_{side}", (sx * 0.142, -0.40, -0.05), 0.19, 0.044, mats["rubber"],
            verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=piv,
        )
        eq._add_cyl(
            f"HR_PlateAccent_{side}", (sx * 0.165, -0.40, -0.05), 0.135, 0.004, mats["accent"],
            verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=piv,
        )
        eq._add_cyl(
            f"HR_Collar_{side}", (sx * 0.190, -0.40, -0.05), 0.036, 0.030, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=piv,
        )

        grip_emp = rp.create_empty(f"HR_GripEmp_{side}", (-sx * 0.085, 0.11, 0.51), parent=piv)
        pivots[side] = piv
        grips[side] = grip_emp

    return root, pivots, grips


def build_smith_machine_locked_bar(b, rail_y=0.06, bar_z=1.02):
    """Commercial Smith machine frame with chrome Olympic bar locked cleanly at waist height (bar_z)."""
    bpy, eq = b["bpy"], b["eq"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("SmithInvertedRoot", None)
    bpy.context.scene.collection.objects.link(root)

    rear_y = rail_y + 0.56
    eq._add_beveled_box("SM_RearBase", (0.0, rear_y, 0.034), (1.68, 0.085, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("SM_TopFront", (0.0, rail_y, 2.12), (1.68, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("SM_TopRear", (0.0, rear_y, 2.12), (1.68, 0.085, 0.080), mats["steel"], bevel_width=0.008, parent=root)

    for sx in (-1, 1):
        eq._add_beveled_box(f"SM_BaseSide_{sx}", (sx * 0.78, rail_y + 0.04, 0.034), (0.085, 1.24, 0.068), mats["steel"], bevel_width=0.008, parent=root)
        eq._add_beveled_box(f"SM_TopSide_{sx}", (sx * 0.78, (rail_y + rear_y) * 0.5, 2.12), (0.085, 0.64, 0.080), mats["steel"], bevel_width=0.008, parent=root)
        eq._add_beveled_box(f"SM_RearPost_{sx}", (sx * 0.78, rear_y, 1.08), (0.078, 0.078, 2.10), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_beveled_box(f"SM_HookPost_{sx}", (sx * 0.78, rail_y + 0.10, 1.08), (0.072, 0.072, 2.10), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_cyl(f"SM_GuideRail_{sx}", (sx * 0.68, rail_y, 1.08), 0.018, 2.08, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
        # Linear carriage sleeve locked on hook at bar_z
        eq._add_cyl(f"SM_Carriage_{sx}", (sx * 0.68, rail_y, bar_z), 0.034, 0.14, mats["steel"], verts=24, bevel_width=0.005, parent=root)
        eq._add_beveled_box(f"SM_HookCatch_{sx}", (sx * 0.73, rail_y + 0.05, bar_z), (0.09, 0.10, 0.036), mats["accent"], bevel_width=0.004, parent=root)
        # Safety stop below carriage
        eq._add_cyl(f"SM_SafetyStop_{sx}", (sx * 0.68, rail_y, 0.58), 0.032, 0.065, mats["rubber"], verts=24, bevel_width=0.005, parent=root)

    # Locked Olympic Smith bar spanning guide rails at (0, rail_y, bar_z)
    eq._add_cyl("SM_BarShaft", (0.0, rail_y, bar_z), 0.0155, 1.38, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    for sx in (-1, 1):
        eq._add_cyl(f"SM_BarKnurl_{sx}", (sx * 0.30, rail_y, bar_z), 0.0165, 0.30, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        eq._add_cyl(f"SM_Sleeve_{sx}", (sx * 0.86, rail_y, bar_z), 0.025, 0.30, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    return root


def build_olympic_barbell(b, name="OlympicBarbell", double_plates=True):
    """Loaded commercial 20kg Olympic barbell with rubber bumper plates & cyan accent rings, centered at (0,0,0)."""
    bpy, eq = b["bpy"], b["eq"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    eq._add_cyl(f"{name}_Shaft", (0.0, 0.0, 0.0), 0.0145, 1.32, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
    for sx in (-1, 1):
        eq._add_cyl(f"{name}_Knurl_{sx}", (sx * 0.32, 0.0, 0.0), 0.0152, 0.32, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        eq._add_cyl(f"{name}_Flange_{sx}", (sx * 0.66, 0.0, 0.0), 0.036, 0.024, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        eq._add_cyl(f"{name}_Sleeve_{sx}", (sx * 0.84, 0.0, 0.0), 0.025, 0.34, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        eq._add_cyl(f"{name}_Plate1_{sx}", (sx * 0.715, 0.0, 0.0), 0.225, 0.056, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=root)
        eq._add_cyl(f"{name}_PlateHub_{sx}", (sx * 0.715, 0.0, 0.0), 0.065, 0.060, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        eq._add_cyl(f"{name}_PlateAccent_{sx}", (sx * 0.744, 0.0, 0.0), 0.145, 0.004, mats["accent"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        if double_plates:
            eq._add_cyl(f"{name}_Plate2_{sx}", (sx * 0.775, 0.0, 0.0), 0.210, 0.048, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=root)
            eq._add_cyl(f"{name}_Collar_{sx}", (sx * 0.822, 0.0, 0.0), 0.038, 0.036, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        else:
            eq._add_cyl(f"{name}_Collar_{sx}", (sx * 0.768, 0.0, 0.0), 0.038, 0.036, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    return root


def build_power_rack_prop(b, front_y=-0.38, rear_y=0.44, half_width=0.56, safety_z=0.47, height=2.16, open_front_top=False):
    """Commercial 4-post power rack with horizontal chrome/steel safety pins at safety_z."""
    bpy, eq = b["bpy"], b["eq"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("PowerRackRoot", None)
    bpy.context.scene.collection.objects.link(root)

    depth = rear_y - front_y
    mid_y = (front_y + rear_y) * 0.5
    span_x = half_width * 2.0 + 0.08

    # Heavy floor side rails & rear cross-tie
    eq._add_beveled_box("PR_RearBase", (0.0, rear_y, 0.035), (span_x, 0.080, 0.070), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("PR_TopRear", (0.0, rear_y, height), (span_x, 0.082, 0.082), mats["steel"], bevel_width=0.008, parent=root)
    if not open_front_top:
        eq._add_beveled_box("PR_TopFront", (0.0, front_y, height), (span_x, 0.082, 0.082), mats["steel"], bevel_width=0.008, parent=root)

    for sx in (-1, 1):
        eq._add_beveled_box(f"PR_SideBase_{sx}", (sx * half_width, mid_y, 0.035), (0.080, depth + 0.34, 0.070), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_beveled_box(f"PR_TopSide_{sx}", (sx * half_width, mid_y, height), (0.080, depth + 0.08, 0.080), mats["steel"], bevel_width=0.008, parent=root)
        # Front & rear heavy square steel uprights
        eq._add_beveled_box(f"PR_PostF_{sx}", (sx * half_width, front_y, height * 0.5), (0.072, 0.072, height), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_beveled_box(f"PR_PostR_{sx}", (sx * half_width, rear_y, height * 0.5), (0.072, 0.072, height), mats["steel"], bevel_width=0.007, parent=root)
        # Horizontal chrome safety pins spanning front-to-rear at safety_z (top surface at safety_z + 0.020)
        eq._add_cyl(
            f"PR_SafetyPin_{sx}", (sx * half_width, mid_y, safety_z), 0.020, depth + 0.14, mats["chrome"],
            verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )
        # Cyan accent pin-lock collar at front of each safety bar
        eq._add_cyl(
            f"PR_PinLock_{sx}", (sx * half_width, front_y - 0.055, safety_z), 0.026, 0.028, mats["accent"],
            verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )
        # J-hooks higher up on front posts for realistic rack detail
        eq._add_beveled_box(f"PR_JHook_{sx}", (sx * half_width, front_y - 0.055, 1.38), (0.064, 0.095, 0.040), mats["steel"], bevel_width=0.004, parent=root)

    return root


def build_seated_back_ext_prop(b, location=(0.0, 0.0, 0.0)):
    """Commercial selectorized seated back extension machine with lap roller, footplates, handles & pivoting back roller."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("SeatedBackExtRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    eq._add_beveled_box("SBE_Spine", (0.0, -0.18, 0.032), (0.12, 1.24, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("SBE_FrontFoot", (0.0, -0.76, 0.030), (0.68, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box("SBE_RearFoot", (0.0, 0.42, 0.030), (0.68, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    # Crossbar linking seat frame to left-side weight stack tower (kept on +X so right-side camera is 100% unobstructed!)
    eq._add_beveled_box("SBE_StackBridge", (0.34, -0.22, 0.032), (0.68, 0.12, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Seat post + leather seat pad (top at Z = 0.48m) + fixed lower-pelvis/sacrum support bumper
    eq._add_beveled_box("SBE_SeatPost", (0.0, 0.04, 0.24), (0.080, 0.080, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SBE_SeatPad", (0.0, 0.00, 0.448), (0.38, 0.40, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    eq._add_beveled_box("SBE_PelvisPost", (0.0, 0.24, 0.46), (0.068, 0.068, 0.34), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SBE_PelvisPad", (0.0, 0.19, 0.56), (0.36, 0.065, 0.16), mats["leather"], bevel_width=0.016, segments=4, parent=root)

    # Angled commercial dual footplates (Y = -0.60, Z = 0.22)
    eq._add_beveled_box("SBE_FootPost", (0.0, -0.66, 0.18), (0.075, 0.075, 0.30), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box(
        "SBE_FootPlate", (0.0, -0.58, 0.23), (0.50, 0.028, 0.28), mats["steel"],
        bevel_width=0.005, rot=(math.radians(-30), 0.0, 0.0), parent=root,
    )
    eq._add_beveled_box(
        "SBE_FootTread", (0.0, -0.565, 0.23), (0.44, 0.008, 0.24), mats["rubber"],
        bevel_width=0.003, rot=(math.radians(-30), 0.0, 0.0), parent=root,
    )

    # Thigh / lap restraint roller pad anchoring thighs snugly (Y = -0.24, Z = 0.64)
    eq._add_beveled_box("SBE_LapPost", (0.28, -0.24, 0.34), (0.056, 0.056, 0.62), mats["steel"], bevel_width=0.005, parent=root)
    eq._add_cyl("SBE_LapBar", (0.04, -0.24, 0.64), 0.016, 0.52, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    eq._add_cyl("SBE_LapRoller", (0.0, -0.24, 0.64), 0.052, 0.40, mats["leather"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=root)

    # Twin side stabilization grab handles at hip level (±0.28, -0.05, 0.58)
    for sx in (-1, 1):
        eq._add_beveled_box(f"SBE_HdlPost_{sx}", (sx * 0.24, -0.05, 0.52), (0.14, 0.038, 0.038), mats["steel"], bevel_width=0.004, parent=root)
        eq._add_cyl(
            f"SBE_HdlGrip_{sx}", (sx * 0.29, -0.05, 0.58), 0.017, 0.19, mats["rubber"],
            verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=root,
        )

    # Selectorized weight stack tower positioned cleanly on athlete's left (+X = +0.62, Y = -0.22)
    sx_t = 0.64
    sy_t = -0.22
    for dy in (-0.22, 0.22):
        eq._add_beveled_box(f"SBE_TPost_{dy:+.2f}", (sx_t, sy_t + dy, 0.88), (0.070, 0.070, 1.70), mats["steel"], bevel_width=0.007, parent=root)
    for dy in (-0.10, 0.10):
        eq._add_cyl(f"SBE_TRod_{dy:+.2f}", (sx_t, sy_t + dy, 0.82), 0.011, 1.54, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    eq._add_beveled_box("SBE_TTop", (sx_t, sy_t, 1.72), (0.10, 0.54, 0.082), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(11):
        pz = 0.16 + i * 0.055
        eq._add_beveled_box(f"SBE_Plate_{i}", (sx_t, sy_t, pz), (0.11, 0.34, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    eq._add_cyl("SBE_Pin", (sx_t - 0.065, sy_t, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Hip-axis pivot axle + rotating upper-back roller pad arm (pivots around X at (0, 0.04, 0.57))
    piv_y = 0.04
    piv_z = 0.57
    eq._add_beveled_box("SBE_PivPostL", (0.34, piv_y, piv_z * 0.5), (0.068, 0.068, piv_z), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("SBE_PivPostR", (-0.34, piv_y, piv_z * 0.5), (0.068, 0.068, piv_z), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_cyl("SBE_PivAxle", (0.0, piv_y, piv_z), 0.026, 0.78, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    # Cam wheel with cyan accent on pivot axis
    eq._add_cyl("SBE_CamWheel", (0.40, piv_y, piv_z), 0.13, 0.028, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)
    eq._add_cyl("SBE_CamAccent", (-0.39, piv_y, piv_z), 0.045, 0.010, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Animated back-pad lever arm parented at hip pivot (0, 0.04, 0.57)
    back_pivot = rp.create_empty("SBE_BackPivot", (0.0, piv_y, piv_z), parent=root)
    for sx in (-1, 1):
        # Sweeping steel side arm rising to upper-back roller (local Y=+0.175, Z=+0.41)
        eq._add_beveled_box(
            f"SBE_Lever_{sx}", (sx * 0.29, 0.09, 0.205), (0.044, 0.056, 0.44), mats["steel"],
            bevel_width=0.005, rot=(math.radians(-22), 0.0, 0.0), parent=back_pivot,
        )
    # Cylindrical matte leather upper-back roller pad resting across upper-mid back (mid-scapula)
    eq._add_cyl("SBE_BackRollerCore", (0.0, 0.175, 0.41), 0.018, 0.60, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=back_pivot)
    eq._add_cyl("SBE_BackRollerPad", (0.0, 0.175, 0.41), 0.064, 0.46, mats["leather"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.016, parent=back_pivot)

    return root, back_pivot


# ==============================================================================
# 8 BACK V2B EXERCISE BUILDERS
# ==============================================================================

def build_single_arm_seated_cable_row(res=640, samples=16, frame_end=48):
    """1. Single-Arm Seated Cable Row: primary lats; secondary mid_back_rhomboids, biceps, obliques."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("mid_back_rhomboids", "biceps", "obliques"),
    )
    _set_secondary_glow(mat, 0.56)

    _, pulley_anchor = build_seated_row_station(b, location=(0.0, 0.0, 0.0), pulley_z=0.78)

    arm.location = Vector((0.0, 0.16, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Feet braced firmly against angled footplates with soft ~150° knee bend
    ik["IK_Foot_L"].location = Vector((0.17, -0.58, 0.31))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.58, 0.31))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.35, 0.96))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.35, 0.96))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (48, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (48, 0, 0))

    # Tall upright anti-rotation torso (minimal controlled scapular glide, zero wild twisting)
    for bname, deg_s, deg_p in (
        ("spine_01", (1.5, 0.0, 0.0),  (-1.0, 0.0, 0.0)),
        ("spine_02", (2.5, -2.5, 0.0), (-2.0, 2.5, 0.0)),
        ("spine_03", (2.5, -2.5, 0.0), (-2.5, 2.5, 0.0)),
        ("neck_01",  (-4.0, 0.0, 0.0), (3.0, 0.0, 0.0)),
    ):
        mid = tuple((a + c) * 0.5 for a, c in zip(deg_s, deg_p))
        for f, d in ((1, deg_s), (13, mid), (25, deg_p), (37, mid), (49, deg_s)):
            rp.keyframe_pose_bone_rot(arm, bname, f, d)

    # Right working scapula protracts forward on X (+10°) -> retracts cleanly (-12°)
    for f, deg in ((1, (10.0, 0.0, 0.0)), (13, (0.0, 0.0, 0.0)), (25, (-12.0, 0.0, -3.0)), (37, (0.0, 0.0, 0.0)), (49, (10.0, 0.0, 0.0))):
        rp.keyframe_pose_bone_rot(arm, "clavicle_r", f, deg)

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)

    # Free LEFT hand resting cleanly on left hip / upper thigh
    ik["IK_Hand_L"].location = Vector((0.23, 0.04, 0.67))
    ik["Pole_Elbow_L"].location = Vector((0.52, 0.30, 0.80))
    rp.set_finger_grip(arm, "l", 0.25)

    # Working RIGHT hand holding single D-handle in neutral grip
    rp.set_finger_grip(arm, "r", 0.92)
    dh_ctrl = rp.create_empty("SingleDHandleCtrl", (-0.15, -0.36, 0.84))
    build_single_d_handle_horizontal(b, dh_ctrl, pulley_anchor)

    ik["IK_Hand_R"].parent = dh_ctrl
    ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

    # Seamless rib-hugging unilateral pull from full stretch (F1) back toward hip pocket (F25)
    for f, pos in (
        (1,  (-0.14, -0.38, 0.85)),
        (13, (-0.19, -0.14, 0.80)),
        (25, (-0.23,  0.10, 0.74)),
        (37, (-0.19, -0.14, 0.80)),
        (49, (-0.14, -0.38, 0.85)),
    ):
        rp.keyframe_obj_loc(dh_ctrl, f, pos)

    p_r = ik["Pole_Elbow_R"]
    for f, pos in (
        (1,  (-0.34, 0.08, 0.78)),
        (13, (-0.34, 0.48, 0.74)),
        (25, (-0.30, 0.90, 0.70)),
        (37, (-0.34, 0.48, 0.74)),
        (49, (-0.34, 0.08, 0.78)),
    ):
        rp.keyframe_obj_loc(p_r, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    rp.smooth_all_actions()

    # Rear-3/4 right (135° azimuth, 18° elevation) showcasing working right arm, glowing right lat & single cable
    b["setup_camera"]((-1.90, 1.62, 1.48), (0.0, -0.26, 0.74), lens=45.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["single-arm-seated-cable-row"],
    }


def build_wide_grip_seated_cable_row(res=640, samples=16, frame_end=48):
    """2. Wide-Grip Seated Cable Row: primary mid_back_rhomboids; secondary rear_delt, lats, biceps."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids",),
        secondary_muscles=("rear_delt", "lats", "biceps"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pulley_anchor = build_seated_row_station(b, location=(0.0, 0.0, 0.0), pulley_z=0.90)

    arm.location = Vector((0.0, 0.16, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Feet braced on angled footplates, knees softly bent
    ik["IK_Foot_L"].location = Vector((0.17, -0.58, 0.31))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.58, 0.31))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.35, 0.96))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.35, 0.96))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (48, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (48, 0, 0))

    # Tall stationary upright spine with strong scapular retraction at peak
    for bname, deg_s, deg_p in (
        ("spine_01", 1.5, -1.5),
        ("spine_02", 3.0, -3.0),
        ("spine_03", 3.5, -3.5),
        ("neck_01", -4.5,  4.0),
    ):
        mid = (deg_s + deg_p) * 0.5
        for f, d in ((1, deg_s), (13, mid), (25, deg_p), (37, mid), (49, deg_s)):
            rp.keyframe_pose_bone_rot(arm, bname, f, (d, 0, 0))

    for side in ("l", "r"):
        for f, xdeg in ((1, 10.0), (13, 0.0), (25, -13.0), (37, 0.0), (49, 10.0)):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (xdeg, 0.0, 0.0))

    wbar_ctrl = rp.create_empty("WideRowBarCtrl", (0.0, -0.32, 0.96))
    build_wide_row_bar(b, wbar_ctrl, pulley_anchor, width=0.92)

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Wide overhand grip (~1.4x shoulder width) on angled outer rubber grips
    ik["IK_Hand_L"].parent = wbar_ctrl
    ik["IK_Hand_L"].location = Vector((0.39, 0.025, 0.0))
    ik["IK_Hand_R"].parent = wbar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.39, 0.025, 0.0))

    # High horizontal pull toward mid-sternum (Z ≈ 0.96..0.98)
    for f, pos in (
        (1,  (0.0, -0.35, 0.96)),
        (13, (0.0, -0.17, 0.965)),
        (25, (0.0,  0.02, 0.97)),
        (37, (0.0, -0.17, 0.965)),
        (49, (0.0, -0.35, 0.96)),
    ):
        rp.keyframe_obj_loc(wbar_ctrl, f, pos)

    # Elbows flared out comfortably at ~60° angle from torso (classic upper-back/rhomboid row!)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.66, 0.06, 0.96)),
            (13, (sx * 0.78, 0.36, 0.94)),
            (25, (sx * 0.84, 0.68, 0.92)),
            (37, (sx * 0.78, 0.36, 0.94)),
            (49, (sx * 0.66, 0.06, 0.96)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    rp.smooth_all_actions()

    # Rear-3/4 right (140° azimuth, 20° elevation) highlighting wide bar, 60° elbow flare & glowing rhomboids/mid-traps
    b["setup_camera"]((-1.92, 1.64, 1.56), (0.0, -0.26, 0.78), lens=45.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["wide-grip-seated-cable-row"],
    }


def build_high_row_machine(res=640, samples=16, frame_end=48):
    """3. Plate-Loaded High Row Machine: primary mid_back_rhomboids + lats; secondary rear_delt + biceps."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids", "lats"),
        secondary_muscles=("rear_delt", "biceps"),
    )
    _set_secondary_glow(mat, 0.58)

    _, pivots, grips = build_hammer_high_row_machine(b, location=(0.0, 0.0, 0.0))

    # Seated facing chest pad (-Y), sternum flush against front pad
    arm.location = Vector((0.0, 0.03, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Feet firmly on footrest pegs
    ik["IK_Foot_L"].location = Vector((0.20, -0.44, 0.18))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.44, 0.18))
    ik["Pole_Knee_L"].location = Vector((0.24, -0.90, 0.58))
    ik["Pole_Knee_R"].location = Vector((-0.24, -0.90, 0.58))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    # Chest anchored snugly into pad throughout the entire diagonal pull
    rp.set_pose_bone_rot(arm, "pelvis", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (4, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

    # Scapular upward-forward stretch -> strong downward-backward retraction & depression
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, rot in (
            (1,  (10.0, 0.0, sx * 8.0)),
            (13, (0.0,  0.0, sx * 1.0)),
            (25, (-12.0, 0.0, sx * -6.0)),
            (37, (0.0,  0.0, sx * 1.0)),
            (49, (10.0, 0.0, sx * 8.0)),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, rot)

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Lock hands directly to independent pivoting Hammer Strength high-row handles!
    # rot_x = 0°   -> high forward reach (Y=-0.41, Z=1.39)
    # rot_x = -76° -> deep diagonal downward-backward pull (Y=0.00, Z=0.89), lifting front weight plates upward!
    for side in ("L", "R"):
        ik[f"IK_Hand_{side}"].parent = grips[side]
        ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))
        for f, rx in ((1, 0.0), (13, -38.0), (25, -76.0), (37, -38.0), (49, 0.0)):
            rp.keyframe_obj_rot(pivots[side], f, (rx, 0.0, 0.0))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.48, -0.18, 1.04)),
            (13, (sx * 0.44,  0.24, 0.86)),
            (25, (sx * 0.34,  0.82, 0.64)),
            (37, (sx * 0.44,  0.24, 0.86)),
            (49, (sx * 0.48, -0.18, 1.04)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    rp.smooth_all_actions()

    # Rear-3/4 right (138° azimuth, 20° elevation) showcasing glowing upper back/lats, chest pad & plate-loaded lever arms
    b["setup_camera"]((-1.98, 1.72, 1.66), (0.0, -0.32, 0.92), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["high-row-machine"],
    }


def build_inverted_bodyweight_row(res=640, samples=16, frame_end=48):
    """4. Inverted Bodyweight Row: primary mid_back_rhomboids; secondary lats, rear_delt, biceps, glutes."""
    b = _blender_imports()
    bpy, Vector, Euler, rp = b["bpy"], b["Vector"], b["Euler"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids",),
        secondary_muscles=("lats", "rear_delt", "biceps", "glutes"),
    )
    _set_secondary_glow(mat, 0.58)

    bar_y = 0.06
    bar_z = 1.02
    build_smith_machine_locked_bar(b, rail_y=bar_y, bar_z=bar_z)

    # Rest-pose ankle center in local armature space
    ank_l = joints["joint-l-ankle"]
    ank_r = joints["joint-r-ankle"]
    ank_mid = (ank_l + ank_r) * 0.5
    heel_world = Vector((0.0, -1.02, 0.078))

    def _arm_loc_for_rx(rx_deg):
        rot_m = Euler((math.radians(rx_deg), 0.0, 0.0), "XYZ").to_matrix()
        return heel_world - (rot_m @ ank_mid)

    # Rigid reverse plank beneath waist-high bar:
    # rx = -70.5° (body 19.5° above floor) -> straight hanging arms (~170°, 0.000m IK lock!);
    # rx = -55° (body 35° above floor) -> lower sternum hovers cleanly beneath bar with clear head clearance!
    rx_bot = -70.5
    rx_mid = -62.75
    rx_top = -55.0

    arm.rotation_euler = Euler((math.radians(rx_bot), 0.0, 0.0), "XYZ")
    arm.location = _arm_loc_for_rx(rx_bot)
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Rigid plank alignment (zero hip sag, neutral neck!)
    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

    # Feet pinned solidly on heels on studio floor
    ik["IK_Foot_L"].location = Vector((0.14, heel_world.y, heel_world.z))
    ik["IK_Foot_R"].location = Vector((-0.14, heel_world.y, heel_world.z))
    ik["Pole_Knee_L"].location = Vector((0.16, -0.55, 0.90))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.55, 0.90))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    # Hands locked overhand onto Smith bar (~1.3x shoulder width = ±0.30m)
    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    ik["IK_Hand_L"].location = Vector((0.30, bar_y, bar_z))
    ik["IK_Hand_R"].location = Vector((-0.30, bar_y, bar_z))

    # Animate rigid reverse-plank body pivoting cleanly around grounded heels!
    for f, rx in ((1, rx_bot), (13, rx_mid), (25, rx_top), (37, rx_mid), (49, rx_bot)):
        rp.keyframe_obj_rot(arm, f, (rx, 0.0, 0.0))
        rp.keyframe_obj_loc(arm, f, _arm_loc_for_rx(rx))

    # Scapular protraction at bottom hang -> crisp retraction at chest-to-bar peak
    for side in ("l", "r"):
        for f, xdeg in ((1, 8.0), (13, 0.0), (25, -12.0), (37, 0.0), (49, 8.0)):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (xdeg, 0.0, 0.0))

    # Elbows drive downward & slightly back (~45° from torso) past ribcage
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.56, 0.16, 0.34)),
            (13, (sx * 0.62, 0.12, 0.30)),
            (25, (sx * 0.64, 0.08, 0.24)),
            (37, (sx * 0.62, 0.12, 0.30)),
            (49, (sx * 0.56, 0.16, 0.34)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    rp.smooth_all_actions()

    # 3/4 front-right low angle (45° azimuth, 16° elevation) unobstructed by Smith upright, showing full reverse plank
    b["setup_camera"]((-2.12, -2.05, 1.12), (0.0, -0.18, 0.66), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["inverted-bodyweight-row"],
    }


def build_dumbbell_shrug(res=640, samples=16, frame_end=48):
    """5. Standing Dumbbell Shrug: primary upper_traps; secondary mid_back_rhomboids, forearms."""
    b = _blender_imports()
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("upper_traps",),
        secondary_muscles=("mid_back_rhomboids", "forearms"),
    )
    _set_secondary_glow(mat, 0.56)

    arm.location = Vector((0.0, 0.0, 0.0))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Tall athletic hip-width stance, soft knees, neutral cervical spine
    ik["IK_Foot_L"].location = Vector((0.16, 0.0, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.16, 0.0, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.60, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.60, 0.50))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (0, 0, 0))

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Pair of commercial rubber hex dumbbells hanging cleanly at sides in neutral grip (handles along Y)
    db_l = eq.build_hex_dumbbell("ShrugDB_L", scale=1.08)
    db_r = eq.build_hex_dumbbell("ShrugDB_R", scale=1.08)
    _attach_prop(b, db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.025), local_rot_deg=(0, 0, 90))
    _attach_prop(b, db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.025), local_rot_deg=(0, 0, 90))

    # Strict vertical scapular elevation via clavicle Z-axis:
    # Depressed start (F1): clavicle_l Z=-9°, clavicle_r Z=+9° (shoulder Z ≈ 1.412)
    # Peak shrug (F25):     clavicle_l Z=+16°, clavicle_r Z=-16° (shoulder Z ≈ 1.494, crisp ~8.2cm anatomical elevation!)
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, xdeg, zdeg in (
            (1,   0.0, sx *  -9.0),
            (13, -1.5, sx *   3.5),
            (25, -3.0, sx *  16.0),
            (37, -1.5, sx *   3.5),
            (49,  0.0, sx *  -9.0),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (xdeg, 0.0, zdeg))

    # Hands track exact vertical elevation so arms remain completely straight (~175°) with zero elbow bend!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        for f, z_h in ((1, 0.892), (13, 0.934), (25, 0.974), (37, 0.934), (49, 0.892)):
            rp.keyframe_obj_loc(h, f, (sx * 0.285, -0.02, z_h))
        p.location = Vector((sx * 0.34, 0.38, 1.18))

    b["keyframe_muscle_pulse"](mat, [(1, 1.10), (13, 1.65), (25, 2.35), (37, 1.60), (49, 1.10)])
    rp.smooth_all_actions()

    # 3/4 front-right elevated view framing full head-to-sneakers stance, straight arms & glowing upper traps
    b["setup_camera"]((-1.66, -2.36, 1.62), (0.0, 0.0, 0.96), lens=45.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["dumbbell-shrug"],
    }


def build_barbell_shrug(res=640, samples=16, frame_end=48):
    """6. Standing Barbell Shrug: primary upper_traps; secondary mid_back_rhomboids, forearms, lower_back."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("upper_traps",),
        secondary_muscles=("mid_back_rhomboids", "forearms", "lower_back"),
    )
    _set_secondary_glow(mat, 0.56)

    # Commercial power rack positioned cleanly behind lifter (lifter stepped out in front of rack safeties!)
    build_power_rack_prop(b, front_y=0.28, rear_y=0.96, half_width=0.58, safety_z=0.72, height=2.16)

    arm.location = Vector((0.0, -0.10, 0.0))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Tall braced stance hip-width in front of rack
    ik["IK_Foot_L"].location = Vector((0.16, -0.10, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.10, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.70, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.70, 0.50))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (0, 0, 0))

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    bar_ctrl = rp.create_empty("ShrugBarCtrl", (0.0, -0.25, 0.875))
    bb = build_olympic_barbell(b, "ShrugBarbell", double_plates=True)
    _attach_prop(b, bb, bar_ctrl, local_offset=(0.0, 0.0, 0.0))

    # Overhand grip just outside thigh width
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.27, 0.0, 0.0))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.27, 0.0, 0.0))

    # Strict vertical scapular elevation toward ears (zero rolling, zero elbow bend!)
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, xdeg, zdeg in (
            (1,   0.0, sx *  -9.0),
            (13, -1.5, sx *   3.5),
            (25, -3.0, sx *  16.0),
            (37, -1.5, sx *   3.5),
            (49,  0.0, sx *  -9.0),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (xdeg, 0.0, zdeg))

    # Barbell travels purely vertically with straight arms (0.000m IK lock!)
    for f, z_b in ((1, 0.902), (13, 0.944), (25, 0.985), (37, 0.944), (49, 0.902)):
        rp.keyframe_obj_loc(bar_ctrl, f, (0.0, -0.25, z_b))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.34, 0.35, 1.16))

    b["keyframe_muscle_pulse"](mat, [(1, 1.10), (13, 1.65), (25, 2.35), (37, 1.60), (49, 1.10)])
    rp.smooth_all_actions()

    # 3/4 front-right elevated view showcasing full stance, barbell across thighs, rack behind & glowing upper traps
    b["setup_camera"]((-1.82, -2.44, 1.64), (0.0, -0.04, 0.96), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["barbell-shrug"],
    }


def build_seated_back_extension_machine(res=640, samples=16, frame_end=48):
    """7. Seated Back Extension Machine: primary lower_back; secondary glutes, mid_back_rhomboids."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lower_back",),
        secondary_muscles=("glutes", "mid_back_rhomboids"),
    )
    _set_secondary_glow(mat, 0.62)

    _, back_pivot = build_seated_back_ext_prop(b, location=(0.0, 0.0, 0.0))

    # Seated securely on seat pad (pad top Z = 0.48m), thighs anchored under lap roller
    arm.location = Vector((0.0, 0.04, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Feet braced solidly on angled front footplate
    ik["IK_Foot_L"].location = Vector((0.15, -0.50, 0.24))
    ik["IK_Foot_R"].location = Vector((-0.15, -0.50, 0.24))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.30, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.30, 0.85))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (40, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (40, 0, 0))

    # Hands locked onto side stabilization handles at hip level (±0.29, -0.05, 0.58)
    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)
    ik["IK_Hand_L"].location = Vector((0.29, -0.05, 0.58))
    ik["IK_Hand_R"].location = Vector((-0.29, -0.05, 0.58))

    # Smooth controlled torso extension arc:
    # F1 (Start): hinged forward ~36° against upper-back roller pad (pelvis +26°, spine +10° total)
    # F25 (Peak): extended smoothly back to tall upright neutral (~100° hip angle: pelvis -8°, spine -3° total, ZERO hyperextension!)
    for bname, deg_s, deg_p in (
        ("pelvis",   26.0, -8.0),
        ("spine_01",  5.0, -1.5),
        ("spine_02",  3.5, -1.5),
        ("spine_03",  1.5,  0.0),
        ("neck_01", -14.0,  6.0),
    ):
        mid = (deg_s + deg_p) * 0.5
        for f, d in ((1, deg_s), (13, mid), (25, deg_p), (37, mid), (49, deg_s)):
            rp.keyframe_pose_bone_rot(arm, bname, f, (d, 0.0, 0.0))

    # Synchronize pivoting upper-back roller pad arm flush against upper-mid back across entire arc!
    # Right-hand rule around +X: +rot_x tilts vertical arm (+Z) toward -Y (forward)!
    for f, rx in ((1, 34.0), (13, 12.0), (25, -10.0), (37, 12.0), (49, 34.0)):
        rp.keyframe_obj_rot(back_pivot, f, (rx, 0.0, 0.0))

    # Keep elbow poles naturally tucked behind/outside side handles throughout torso arc
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.44, 0.16, 0.72)),
            (13, (sx * 0.42, 0.30, 0.72)),
            (25, (sx * 0.40, 0.44, 0.72)),
            (37, (sx * 0.42, 0.30, 0.72)),
            (49, (sx * 0.44, 0.16, 0.72)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.55), (49, 1.10)])
    rp.smooth_all_actions()

    # Side-3/4 right view (showing unobstructed lap pad, footplates, handles, pivoting upper-back roller & glowing lower back!)
    b["setup_camera"]((-2.38, 0.78, 1.38), (0.05, -0.14, 0.76), lens=42.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["seated-back-extension-machine"],
    }


def build_barbell_rack_pull(res=640, samples=16, frame_end=48):
    """8. Barbell Rack Pull: primary lower_back + upper_traps + mid_back_rhomboids; secondary glutes, hamstrings, lats, forearms."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lower_back", "upper_traps", "mid_back_rhomboids"),
        secondary_muscles=("glutes", "hamstrings", "lats", "forearms"),
    )
    _set_secondary_glow(mat, 0.56)

    # Commercial 4-post power rack with safety pins set at knee height (pin center Z=0.50, top Z=0.52)
    pin_z = 0.50
    bar_rest_z = 0.535  # 28mm barbell shaft rests cleanly flush on top of safety pins!
    build_power_rack_prop(b, front_y=-0.46, rear_y=0.46, half_width=0.56, safety_z=pin_z, height=2.16)

    # Start hinged back over heels inside power rack
    loc_bot = (0.0, 0.16, -0.16)
    loc_mid = (0.0, 0.08, -0.08)
    loc_top = (0.0, 0.00,  0.00)

    arm.location = Vector(loc_bot)
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Hip-width athletic stance planted solidly on studio floor (shins right near bar at Y=-0.16)
    ik["IK_Foot_L"].location = Vector((0.16, -0.02, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.02, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.18, -0.68, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.18, -0.68, 0.48))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    # Animate armature hip translation + braced flat-back hip hinge -> tall upright lockout!
    for f, loc in ((1, loc_bot), (13, loc_mid), (25, loc_top), (37, loc_mid), (49, loc_bot)):
        rp.keyframe_obj_loc(arm, f, loc)

    for bname, deg_s, deg_p in (
        ("pelvis",   54.0,  0.0),
        ("spine_01",  3.0,  0.0),
        ("spine_02",  0.0, -1.0),
        ("spine_03", -2.0, -1.0),
        ("neck_01", -24.0,  0.0),
    ):
        mid = (deg_s + deg_p) * 0.5
        for f, d in ((1, deg_s), (13, mid), (25, deg_p), (37, mid), (49, deg_s)):
            rp.keyframe_pose_bone_rot(arm, bname, f, (d, 0.0, 0.0))

    # Lats packed & upper back locked tight at tall upright finish
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, rot in (
            (1,  (4.0,  0.0, sx * -4.0)),
            (13, (-2.0, 0.0, 0.0)),
            (25, (-8.0, 0.0, sx * 2.0)),
            (37, (-2.0, 0.0, 0.0)),
            (49, (4.0,  0.0, sx * -4.0)),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, rot)

    bar_ctrl = rp.create_empty("RackPullBarCtrl", (0.0, -0.17, bar_rest_z))
    bb = build_olympic_barbell(b, "RackPullBarbell", double_plates=True)
    _attach_prop(b, bb, bar_ctrl, local_offset=(0.0, 0.0, 0.0))

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Overhand grip just outside thighs
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.26, 0.0, 0.0))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.26, 0.0, 0.0))

    # Barbell lifts vertically straight off knee-height pins (Z=0.535) to crisp upper-thigh lockout (Z=0.945)!
    for f, pos in (
        (1,  (0.0, -0.17, bar_rest_z)),
        (13, (0.0, -0.16, 0.78)),
        (25, (0.0, -0.15, 0.945)),
        (37, (0.0, -0.16, 0.78)),
        (49, (0.0, -0.17, bar_rest_z)),
    ):
        rp.keyframe_obj_loc(bar_ctrl, f, pos)

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.34, 0.35, 0.88)),
            (13, (sx * 0.34, 0.38, 1.08)),
            (25, (sx * 0.34, 0.42, 1.22)),
            (37, (sx * 0.34, 0.38, 1.08)),
            (49, (sx * 0.34, 0.35, 0.88)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    # Side-3/4 right elevated view showing full power rack safety pins, braced hinge, crisp upright lockout & glowing posterior chain
    b["setup_camera"]((-2.68, 1.15, 1.54), (0.0, -0.02, 1.00), lens=41.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["barbell-rack-pull"],
    }


BUILDERS = {
    "single-arm-seated-cable-row": build_single_arm_seated_cable_row,
    "wide-grip-seated-cable-row": build_wide_grip_seated_cable_row,
    "high-row-machine": build_high_row_machine,
    "inverted-bodyweight-row": build_inverted_bodyweight_row,
    "dumbbell-shrug": build_dumbbell_shrug,
    "barbell-shrug": build_barbell_shrug,
    "seated-back-extension-machine": build_seated_back_extension_machine,
    "barbell-rack-pull": build_barbell_rack_pull,
}


# ==============================================================================
# BLENDER WORKER (PREFLIGHT-ONE / RENDER-ONE)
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

    meta_path = os.path.join(work_dir, f"{ex_id}_meta.json")
    with open(meta_path, "w") as mf:
        json.dump({"contact_frames": c_frames, "hero_frame": hero_f, "label": meta["label"]}, mf)

    if mode == "preflight-one":
        _log_ik_diagnostics(ex_id, scene, c_frames)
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
# HOST PYTHON ORCHESTRATOR (PARALLEL RUNNER + 4-KEYFRAME QA SHEET + MANIFEST)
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
    """Build a crisp 2-col x 4-row card grid with 4 keyframes per exercise (32 panels total)."""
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
    lines = [
        ln for ln in res_proc.stdout.splitlines()
        if ln.startswith(("  [DIAG", "PREFLIGHT_DONE", "FULL_DONE"))
    ]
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
    p.add_argument("--work-dir", default="/tmp/back_v2b_work")
    args = p.parse_args(argv)

    if in_blender:
        try:
            _blender_run_one(args.exercise, args.mode, args.res, args.samples, args.frames, args.work_dir)
        except Exception:
            import traceback
            traceback.print_exc()
            sys.exit(1)
        return

    ex_ids = args.only if args.only else EXERCISE_IDS
    t0 = time.time()

    if args.mode == "preflight":
        work_dir = "/tmp/back_v2b_preflight"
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
            "OBSIDIAN FIT  •  BACK V2B PRE-FLIGHT QA (8 EXERCISES × 4 KEYFRAMES)",
            "280x280 @ 6 samples  |  4 Keyframes per Exercise (Start • Concentric • Peak • Eccentric)",
            panel_size=220,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/back_v2b_full_qa"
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
            "OBSIDIAN FIT  •  BACK V2B FINAL QA SHEET (8 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=240,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/back_v2b_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BACK V2B FINAL QA SHEET (8 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=240,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
