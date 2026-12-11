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
MANIFEST_PATH = os.path.join(SLICES_DIR, "back_v2a2_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_back_v2a2.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_back_v2a2.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "machine-pullover",
    "chest-supported-t-bar-row",
    "landmine-t-bar-row",
    "pendlay-barbell-row",
]

EXERCISE_LABELS = {
    "machine-pullover": "MACHINE LAT PULLOVER",
    "chest-supported-t-bar-row": "CHEST-SUPPORTED T-BAR ROW",
    "landmine-t-bar-row": "LANDMINE T-BAR ROW",
    "pendlay-barbell-row": "PENDLAY BARBELL ROW",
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
# SELF-CONTAINED BACK V2A2 EQUIPMENT PROPS
# ==============================================================================

def build_nautilus_pullover_machine(b, location=(0.0, 0.0, 0.0), cam_y=0.02, cam_z=1.04):
    """Commercial Nautilus/Hammer Strength seated cam pullover machine with lap belt, pivot cam & padded elbow bar."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("PulloverMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial H-base frame
    eq._add_beveled_box("PO_BaseSpine", (0.0, 0.14, 0.034), (0.12, 1.56, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("PO_FrontFoot", (0.0, -0.58, 0.032), (0.76, 0.085, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("PO_RearFoot", (0.0, 0.88, 0.032), (0.86, 0.085, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(f"PO_SideRunner_{sx}", (sx * 0.36, 0.14, 0.032), (0.072, 1.44, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Seat support post & contoured matte leather seat pad (top at Z = 0.48m)
    eq._add_beveled_box("PO_SeatPost", (0.0, 0.02, 0.24), (0.078, 0.078, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("PO_SeatPad", (0.0, 0.00, 0.448), (0.36, 0.38, 0.064), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Upright cushioned backrest pad (front face cleanly behind torso at Y = +0.16, Z = 0.56..1.18)
    eq._add_beveled_box("PO_BackPost", (0.0, 0.24, 0.62), (0.072, 0.072, 1.14), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box(
        "PO_BackPad", (0.0, 0.185, 0.88), (0.28, 0.068, 0.60), mats["leather"],
        bevel_width=0.018, segments=4, rot=(math.radians(3), 0.0, 0.0), parent=root,
    )

    # Secured nylon lap seatbelt + brushed chrome buckle snugly across upper thighs
    eq._add_beveled_box("PO_BeltStrapTop", (0.0, -0.06, 0.652), (0.34, 0.048, 0.010), mats["rope"], bevel_width=0.003, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"PO_BeltSide_{sx}", (sx * 0.172, -0.05, 0.562), (0.009, 0.046, 0.175), mats["rope"],
            bevel_width=0.002, rot=(0.0, sx * math.radians(-5), 0.0), parent=root,
        )
    eq._add_beveled_box("PO_BeltBuckle", (0.0, -0.065, 0.658), (0.054, 0.056, 0.018), mats["chrome"], bevel_width=0.003, parent=root)
    eq._add_beveled_box("PO_BeltButton", (0.0, -0.065, 0.668), (0.024, 0.020, 0.006), mats["accent"], bevel_width=0.002, parent=root)

    # Flat commercial rubberized footrest platform at front (-Y) so feet sit 100% flat & flush
    eq._add_beveled_box("PO_FootPost", (0.0, -0.45, 0.088), (0.072, 0.072, 0.115), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("PO_FootPlate", (0.0, -0.45, 0.150), (0.50, 0.30, 0.024), mats["steel"], bevel_width=0.005, parent=root)
    eq._add_beveled_box("PO_FootTread", (0.0, -0.45, 0.164), (0.44, 0.25, 0.008), mats["rubber"], bevel_width=0.003, parent=root)

    # Rear selectorized weight stack tower (positioned cleanly behind seat at Y = +0.76 so side-3/4 view is unobstructed!)
    for sx in (-1, 1):
        eq._add_beveled_box(f"PO_TowerPost_{sx}", (sx * 0.25, 0.76, 0.90), (0.072, 0.072, 1.74), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_cyl(f"PO_GuideRod_{sx}", (sx * 0.11, 0.76, 0.84), 0.011, 1.58, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    eq._add_beveled_box("PO_TopHeader", (0.0, 0.76, 1.76), (0.60, 0.092, 0.086), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(12):
        pz = 0.16 + i * 0.056
        eq._add_beveled_box(f"PO_Plate_{i}", (0.0, 0.76, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    eq._add_cyl("PO_Pin", (0.0, 0.695, 0.16 + 7 * 0.056), 0.011, 0.045, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Rear-mounted cantilevered cam pivot frame (keeps torso/lat area below Z=1.00 100% open & unobstructed!)
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"PO_RearCamPost_{sx}", (sx * 0.36, 0.44, 0.53), (0.064, 0.068, 1.00), mats["steel"],
            bevel_width=0.007, parent=root,
        )
        eq._add_beveled_box(
            f"PO_CamTie_{sx}", (sx * 0.36, 0.39, 1.04), (0.058, 0.78, 0.064), mats["steel"],
            bevel_width=0.006, parent=root,
        )
        eq._add_cyl(
            f"PO_Bearing_{sx}", (sx * 0.36, cam_y, cam_z), 0.050, 0.074, mats["steel"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=root,
        )

    # Nautilus spiral cam wheel + chrome chain/belt guide on LEFT side (+X = +0.41) + clean accent ring on RIGHT (-X = -0.398)
    eq._add_cyl("PO_CamWheel_L", (0.41, cam_y, cam_z), 0.155, 0.032, mats["steel"], verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.006, parent=root)
    eq._add_cyl("PO_CamAccent_L", (0.428, cam_y, cam_z), 0.065, 0.008, mats["accent"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    eq._add_cyl("PO_CamDial_R", (-0.398, cam_y, cam_z), 0.038, 0.008, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    eq._add_cyl("PO_CamDialCap_R", (-0.402, cam_y, cam_z), 0.026, 0.008, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    # Drive cable/belt running from left cam back to weight stack top pulley
    eq._add_cyl("PO_TopPulley", (0.28, 0.68, 1.68), 0.050, 0.022, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    cam_top_emp = rp.create_empty("PO_CamBeltTop", (0.39, cam_y + 0.06, cam_z + 0.14), parent=root)
    stack_pulley_emp = rp.create_empty("PO_StackBeltPt", (0.28, 0.68, 1.68), parent=root)
    eq.create_dynamic_segment("PO_DriveCable", cam_top_emp, stack_pulley_emp, 0.0055, mats["cable"])

    # Animated pullover lever assembly pivoting directly around shoulder axis (0.0, cam_y, cam_z)
    # Local coords: -Z runs from shoulder to elbow (L=0.26m), -Y runs from elbow forward along forearm to crossbar (L=0.31m).
    pullover_pivot = rp.create_empty("PO_PulloverPivot", (0.0, cam_y, cam_z), parent=root)

    for sx in (-1, 1):
        # Sweeping steel lever arm descending from pivot (±0.33, 0, 0) down to elbow pad carrier (±0.33, 0.04, -0.27)
        eq._add_beveled_box(
            f"PO_LeverVert_{sx}", (sx * 0.33, 0.02, -0.14), (0.040, 0.048, 0.32), mats["steel"],
            bevel_width=0.005, rot=(math.radians(8), 0.0, 0.0), parent=pullover_pivot,
        )
        # Forward forearm extension arm carrying horizontal hand grip crossbar
        eq._add_beveled_box(
            f"PO_LeverFore_{sx}", (sx * 0.33, -0.14, -0.282), (0.036, 0.38, 0.040), mats["steel"],
            bevel_width=0.005, parent=pullover_pivot,
        )
        # Contoured matte leather elbow/triceps roller pad resting cleanly behind each elbow (+Y face of elbow!)
        eq._add_cyl(
            f"PO_ElbowPad_{sx}", (sx * 0.25, 0.052, -0.255), 0.042, 0.155, mats["leather"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.012, parent=pullover_pivot,
        )
        eq._add_cyl(
            f"PO_ElbowPadCore_{sx}", (sx * 0.27, 0.052, -0.255), 0.016, 0.18, mats["chrome"],
            verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pullover_pivot,
        )

    # Full-width brushed chrome horizontal pullover hand bar connecting left & right lever arms at local (0, -0.315, -0.282)
    eq._add_cyl(
        "PO_HandBar", (0.0, -0.315, -0.282), 0.016, 0.68, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pullover_pivot,
    )
    for sx in (-1, 1):
        eq._add_cyl(
            f"PO_HandGrip_{sx}", (sx * 0.22, -0.315, -0.282), 0.0205, 0.15, mats["rubber"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=pullover_pivot,
        )

    return root, pullover_pivot


def build_chest_supported_tbar_machine(b, location=(0.0, 0.0, 0.0), pivot_y=-1.04, pivot_z=0.80):
    """Commercial plate-loaded chest-supported T-bar row machine with 35° chest pad, angled footplates & dual-grip lever."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("ChestTBarMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial H-frame steel base spanning front pivot to rear footplates
    eq._add_beveled_box("CTB_BaseSpine", (0.0, -0.18, 0.034), (0.11, 2.02, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("CTB_FrontFoot", (0.0, -1.12, 0.032), (0.86, 0.088, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    eq._add_beveled_box("CTB_RearFoot", (0.0, 0.78, 0.032), (0.88, 0.088, 0.064), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(f"CTB_SideRail_{sx}", (sx * 0.39, -0.18, 0.032), (0.068, 1.92, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Rear elevated dual angled footplates (Y ≈ +0.63, Z ≈ 0.22, angled to brace wide sneakers 100% flush!)
    eq._add_beveled_box("CTB_FootBeam", (0.0, 0.66, 0.14), (0.82, 0.072, 0.22), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        eq._add_beveled_box(
            f"CTB_FootPlate_{sx}", (sx * 0.28, 0.64, 0.22), (0.22, 0.36, 0.026), mats["steel"],
            bevel_width=0.005, rot=(math.radians(35), 0.0, 0.0), parent=root,
        )
        eq._add_beveled_box(
            f"CTB_FootTread_{sx}", (sx * 0.28, 0.63, 0.235), (0.18, 0.31, 0.008), mats["rubber"],
            bevel_width=0.003, rot=(math.radians(35), 0.0, 0.0), parent=root,
        )

    # Angled 35° chest-support pad mounted on twin diagonal steel spine posts (top sits just below collarbone!)
    # Torso prone at 35° above horizontal: pad along direction (0, -cos35, +sin35), normal (0, +sin35, +cos35)
    rad = math.radians(35.0)
    hinge = Vector((0.0, 0.14, 0.56))
    along = Vector((0.0, -math.cos(rad), math.sin(rad)))
    up_n = Vector((0.0, math.sin(rad), math.cos(rad)))
    pad_len = 0.72
    pad_center = hinge + along * (pad_len * 0.5) - up_n * 0.034

    eq._add_beveled_box(
        "CTB_ChestPad", tuple(pad_center), (0.25, pad_len, 0.066), mats["leather"],
        bevel_width=0.018, segments=4, rot=(-rad, 0.0, 0.0), parent=root,
    )
    spine_center = hinge + along * (pad_len * 0.48) - up_n * 0.082
    eq._add_beveled_box(
        "CTB_PadSpine", tuple(spine_center), (0.074, pad_len * 0.92, 0.052), mats["steel"],
        bevel_width=0.006, rot=(-rad, 0.0, 0.0), parent=root,
    )
    # Main pedestal column supporting the chest pad spine cleanly from floor
    eq._add_beveled_box("CTB_PadPostR", (0.0, 0.12, 0.28), (0.080, 0.080, 0.52), mats["steel"], bevel_width=0.007, parent=root)
    eq._add_beveled_box(
        "CTB_PadDiag", (0.0, -0.08, 0.36), (0.068, 0.068, 0.72), mats["steel"],
        bevel_width=0.006, rot=(math.radians(-22), 0.0, 0.0), parent=root,
    )

    # Front A-frame stanchion holding the heavy T-bar lever pivot at (0, pivot_y, pivot_z)
    for sx in (-1, 1):
        eq._add_beveled_box(f"CTB_FrontPost_{sx}", (sx * 0.20, pivot_y, pivot_z * 0.52), (0.068, 0.068, pivot_z + 0.06), mats["steel"], bevel_width=0.007, parent=root)
        eq._add_beveled_box(
            f"CTB_FrontBrace_{sx}", (sx * 0.20, pivot_y + 0.20, pivot_z * 0.44), (0.054, 0.054, pivot_z * 0.92), mats["steel"],
            bevel_width=0.006, rot=(math.radians(26), 0.0, 0.0), parent=root,
        )
    eq._add_cyl("CTB_PivotAxle", (0.0, pivot_y, pivot_z), 0.026, 0.50, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    eq._add_cyl("CTB_PivotAccent", (-0.255, pivot_y, pivot_z), 0.036, 0.008, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Rubber lever rest stop on front frame
    eq._add_beveled_box("CTB_RestPost", (0.0, -0.66, 0.22), (0.068, 0.068, 0.40), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_beveled_box("CTB_RestBumper", (0.0, -0.66, 0.43), (0.12, 0.10, 0.036), mats["rubber"], bevel_width=0.006, parent=root)

    # Animated plate-loaded T-bar lever arm pivoting around +X at (0.0, pivot_y, pivot_z)
    # Local +Y extends rearward toward athlete's hands! +rot_x lifts the lever UP toward athlete's chest!
    lever_pivot = rp.create_empty("CTB_LeverPivot", (0.0, pivot_y, pivot_z), parent=root)

    # Heavy tubular T-bar boom running along local +Y (from 0 to +0.58m), then splitting into wide & narrow dual-grip U-head
    eq._add_cyl("CTB_LeverHub", (0.0, 0.0, 0.0), 0.044, 0.14, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=lever_pivot)
    eq._add_beveled_box("CTB_MainBoom", (0.0, 0.28, 0.0), (0.068, 0.58, 0.068), mats["steel"], bevel_width=0.007, parent=lever_pivot)
    # Crossbar for wide neutral grip handles (at local Y = +0.58m, spanning X = ±0.34m)
    eq._add_beveled_box("CTB_HandleCross", (0.0, 0.58, 0.0), (0.72, 0.056, 0.056), mats["steel"], bevel_width=0.006, parent=lever_pivot)

    grips = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        # Wide neutral grip handles (extending slightly rearward from crossbar to Y = +0.70m, X = ±0.34m)
        eq._add_cyl(
            f"CTB_WideBar_{side}", (sx * 0.34, 0.67, 0.0), 0.0155, 0.20, mats["chrome"],
            verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_WideGrip_{side}", (sx * 0.34, 0.69, 0.0), 0.0205, 0.15, mats["rubber"],
            verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_WideCap_{side}", (sx * 0.34, 0.77, 0.0), 0.021, 0.012, mats["accent"],
            verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=lever_pivot,
        )
        # Inner secondary narrow neutral handles (authentic dual-grip commercial T-bar detail!)
        eq._add_cyl(
            f"CTB_NarrowGrip_{side}", (sx * 0.13, 0.67, 0.0), 0.0185, 0.14, mats["rubber"],
            verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=lever_pivot,
        )
        grips[side] = rp.create_empty(f"CTB_GripEmp_{side}", (sx * 0.34, 0.70, 0.0), parent=lever_pivot)

    # Dual lateral Olympic plate-loading horns with loaded 20kg + 10kg matte rubber bumper plates & cyan rings!
    eq._add_beveled_box("CTB_HornMount", (0.0, 0.32, -0.075), (0.10, 0.08, 0.14), mats["steel"], bevel_width=0.006, parent=lever_pivot)
    eq._add_cyl("CTB_PlateHorn", (0.0, 0.32, -0.115), 0.024, 0.76, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
    for sx in (-1, 1):
        eq._add_cyl(
            f"CTB_Plate1_{sx}", (sx * 0.16, 0.32, -0.115), 0.215, 0.052, mats["rubber"],
            verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_Plate2_{sx}", (sx * 0.22, 0.32, -0.115), 0.190, 0.044, mats["rubber"],
            verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_PlateAccent_{sx}", (sx * 0.243, 0.32, -0.115), 0.132, 0.004, mats["accent"],
            verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_PlateCap_{sx}", (sx * 0.246, 0.32, -0.115), 0.120, 0.004, mats["rubber"],
            verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_PlateHub_{sx}", (sx * 0.249, 0.32, -0.115), 0.056, 0.006, mats["steel"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot,
        )
        eq._add_cyl(
            f"CTB_Collar_{sx}", (sx * 0.278, 0.32, -0.115), 0.036, 0.032, mats["chrome"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=lever_pivot,
        )

    return root, lever_pivot, grips


def build_landmine_tbar_prop(b, pivot_loc=(0.0, 1.08, 0.075)):
    """Landmine floor anchor plate + universal pivot + 20kg Olympic barbell + 3x 25-lb plates + hooked V-bar handle."""
    bpy, Vector, eq, rp = b["bpy"], b["Vector"], b["eq"], b["rp"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("LandmineRoot", None)
    root.location = Vector((pivot_loc[0], pivot_loc[1], 0.0))
    bpy.context.scene.collection.objects.link(root)

    # Heavy commercial floor landmine base + 20kg rubber anchor plate sitting flat on floor
    eq._add_beveled_box("LM_BasePlate", (0.0, 0.0, 0.018), (0.40, 0.40, 0.036), mats["steel"], bevel_width=0.006, parent=root)
    eq._add_cyl("LM_AnchorPlate", (0.0, 0.12, 0.056), 0.195, 0.042, mats["rubber"], verts=40, bevel_width=0.008, parent=root)
    eq._add_cyl("LM_AnchorPost", (0.0, 0.12, 0.100), 0.024, 0.13, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
    eq._add_beveled_box("LM_PivotBracket", (0.0, 0.0, 0.062), (0.095, 0.095, 0.066), mats["steel"], bevel_width=0.005, parent=root)
    eq._add_cyl("LM_PivotPin", (0.0, 0.0, 0.075), 0.018, 0.12, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    eq._add_cyl("LM_PivotAccent", (-0.062, 0.0, 0.075), 0.022, 0.006, mats["accent"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)

    # Animated barbell pivot at world (pivot_loc) extending along local -Y!
    # Negative -rot_x lifts the front (-Y) end of the barbell UP (+Z)!
    bar_pivot = rp.create_empty("LM_BarPivot", pivot_loc)

    # Landmine swivel sleeve holding rear end of Olympic barbell
    eq._add_cyl("LM_SwivelSleeve", (0.0, -0.14, 0.0), 0.034, 0.28, mats["steel"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=bar_pivot)
    # 20kg Olympic barbell shaft extending forward along -Y
    eq._add_cyl("LM_BarShaft", (0.0, -0.76, 0.0), 0.015, 1.32, mats["chrome"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.001, parent=bar_pivot)
    eq._add_cyl("LM_BarKnurl", (0.0, -1.06, 0.0), 0.0158, 0.36, mats["steel"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.001, parent=bar_pivot)
    # Front inner sleeve flange & 50mm loading sleeve
    eq._add_cyl("LM_Flange", (0.0, -1.42, 0.0), 0.036, 0.026, mats["chrome"], verts=28, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=bar_pivot)
    eq._add_cyl("LM_FrontSleeve", (0.0, -1.58, 0.0), 0.025, 0.32, mats["chrome"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=bar_pivot)

    # Three loaded 25-lb (330mm / R=0.165m for extra ROM!) matte rubber plates + crisp cyan ring + chrome collar
    for idx, py in enumerate((-1.47, -1.525, -1.58)):
        eq._add_cyl(
            f"LM_Plate25_{idx}", (0.0, py, 0.0), 0.165, 0.046, mats["rubber"],
            verts=40, rot=(math.pi / 2, 0, 0), bevel_width=0.008, parent=bar_pivot,
        )
        eq._add_cyl(
            f"LM_PlateHub_{idx}", (0.0, py, 0.0), 0.054, 0.049, mats["steel"],
            verts=28, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=bar_pivot,
        )
    eq._add_cyl("LM_PlateAccent", (0.0, -1.605, 0.0), 0.112, 0.004, mats["accent"], verts=40, rot=(math.pi / 2, 0, 0), bevel_width=0.001, parent=bar_pivot)
    eq._add_cyl("LM_PlateCap", (0.0, -1.608, 0.0), 0.100, 0.004, mats["rubber"], verts=40, rot=(math.pi / 2, 0, 0), bevel_width=0.001, parent=bar_pivot)
    eq._add_cyl("LM_Collar", (0.0, -1.635, 0.0), 0.038, 0.034, mats["chrome"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=bar_pivot)

    # Close-grip V-bar handle hooked cleanly beneath barbell shaft just behind front flange (local Y = -1.32m)
    v_hook = rp.create_empty("LM_VHandleHook", (0.0, -1.32, 0.0), parent=bar_pivot)
    # Under-bar U-cradle & vertical riser keeping barbell shaft comfortably clear below thighs/groin!
    eq._add_cyl("LM_VCradle", (0.0, 0.0, -0.024), 0.014, 0.075, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=v_hook)
    for sx in (-1, 1):
        eq._add_cyl(
            f"LM_VStrutF_{sx}", (sx * 0.055, -0.055, 0.055), 0.010, 0.185, mats["chrome"],
            verts=16, rot=(0.0, sx * math.radians(36), 0.0), bevel_width=0.002, parent=v_hook,
        )
        eq._add_cyl(
            f"LM_VStrutR_{sx}", (sx * 0.055, 0.055, 0.055), 0.010, 0.185, mats["chrome"],
            verts=16, rot=(0.0, sx * math.radians(36), 0.0), bevel_width=0.002, parent=v_hook,
        )
        # Parallel neutral handles aligned along Y axis at X = ±0.105m, Z = +0.130m
        eq._add_cyl(
            f"LM_VHandle_{sx}", (sx * 0.105, 0.0, 0.130), 0.0145, 0.155, mats["chrome"],
            verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=v_hook,
        )
        eq._add_cyl(
            f"LM_VGrip_{sx}", (sx * 0.105, 0.0, 0.130), 0.019, 0.118, mats["rubber"],
            verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=v_hook,
        )

    grips = {
        "L": rp.create_empty("LM_GripL", (0.105, 0.0, 0.130), parent=v_hook),
        "R": rp.create_empty("LM_GripR", (-0.105, 0.0, 0.130), parent=v_hook),
    }
    return root, bar_pivot, grips


def build_lifting_platform(b, location=(0.0, -0.06, 0.0), thickness=0.026):
    """Sleek commercial obsidian lifting platform with steel border frame & matte rubber side drop zones."""
    bpy, Vector, eq = b["bpy"], b["Vector"], b["eq"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new("LiftingPlatformRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Outer brushed steel border frame (1.92m wide x 1.18m deep x thickness)
    eq._add_beveled_box("LP_Frame", (0.0, 0.0, thickness * 0.5), (1.94, 1.20, thickness), mats["steel"], bevel_width=0.005, parent=root)
    # Center matte slate/obsidian stance deck (width 0.96m)
    eq._add_beveled_box("LP_CenterDeck", (0.0, 0.0, thickness * 0.5 + 0.001), (0.96, 1.12, thickness), mats["leather"], bevel_width=0.004, parent=root)
    # Left & right dense rubber bumper drop zones
    for sx in (-1, 1):
        eq._add_beveled_box(f"LP_DropZone_{sx}", (sx * 0.71, 0.0, thickness * 0.5 + 0.001), (0.44, 1.12, thickness), mats["rubber"], bevel_width=0.004, parent=root)
    # Subtle cyan front alignment strip
    eq._add_beveled_box("LP_AccentLine", (0.0, -0.59, thickness * 0.5), (0.96, 0.008, 0.006), mats["accent"], bevel_width=0.001, parent=root)
    return root


def build_olympic_barbell(b, name="PendlayBarbell", double_plates=True):
    """Loaded commercial 20kg Olympic barbell with standard 450mm (R=0.225m) bumper plates & cyan accent rings."""
    bpy, eq = b["bpy"], b["eq"]
    mats = eq.get_gym_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    eq._add_cyl(f"{name}_Shaft", (0.0, 0.0, 0.0), 0.0145, 1.32, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
    for sx in (-1, 1):
        eq._add_cyl(f"{name}_Knurl_{sx}", (sx * 0.33, 0.0, 0.0), 0.0152, 0.34, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        eq._add_cyl(f"{name}_Flange_{sx}", (sx * 0.66, 0.0, 0.0), 0.036, 0.024, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        eq._add_cyl(f"{name}_Sleeve_{sx}", (sx * 0.84, 0.0, 0.0), 0.025, 0.34, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        eq._add_cyl(f"{name}_Plate1_{sx}", (sx * 0.715, 0.0, 0.0), 0.225, 0.056, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=root)
        eq._add_cyl(f"{name}_PlateHub_{sx}", (sx * 0.715, 0.0, 0.0), 0.065, 0.060, mats["steel"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        eq._add_cyl(f"{name}_PlateAccent_{sx}", (sx * 0.744, 0.0, 0.0), 0.145, 0.004, mats["accent"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        if double_plates:
            eq._add_cyl(f"{name}_Plate2_{sx}", (sx * 0.775, 0.0, 0.0), 0.225, 0.044, mats["rubber"], verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=root)
            eq._add_cyl(f"{name}_Collar_{sx}", (sx * 0.822, 0.0, 0.0), 0.038, 0.036, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        else:
            eq._add_cyl(f"{name}_Collar_{sx}", (sx * 0.768, 0.0, 0.0), 0.038, 0.036, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    return root


# ==============================================================================
# 4 BACK V2A2 EXERCISE BUILDERS
# ==============================================================================

def build_machine_pullover(res=640, samples=16, frame_end=48):
    """1. Machine Lat Pullover: primary lats; secondary mid_chest, triceps, abs."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("lats",),
        secondary_muscles=("mid_chest", "triceps", "abs"),
    )
    _set_secondary_glow(mat, 0.56)

    # Seated upright against backrest pad (pad top Z = 0.48m), shoulders aligned directly with cam pivot (Y=0.02, Z=1.04)
    cam_y = 0.02
    cam_z = 1.04
    _, pullover_pivot = build_nautilus_pullover_machine(b, location=(0.0, 0.0, 0.0), cam_y=cam_y, cam_z=cam_z)

    arm.location = Vector((0.0, 0.04, -0.40))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Feet planted 100% flat & flush on horizontal rubberized footrest platform (top at Z=0.168)
    ik["IK_Foot_L"].location = Vector((0.16, -0.44, 0.242))
    ik["IK_Foot_R"].location = Vector((-0.16, -0.44, 0.242))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.92, 0.58))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.92, 0.58))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (0, 0, 0))

    # Braced upright torso glued to backrest pad (zero rib flare or lower-back arching!)
    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (-1, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (-1, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (4, 0, 0))

    # Subtle scapular elevation at overhead stretch -> strong scapular depression at bottom lat squeeze
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, zdeg in ((1, sx * 7.0), (13, sx * 1.5), (25, sx * -5.0), (37, sx * 1.5), (49, sx * 7.0)):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (0.0, 0.0, zdeg))

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.90)
    rp.set_finger_grip(arm, "r", 0.90)

    # Parent hands AND elbow poles directly to pullover_pivot so elbows stay 100% seated on elbow pads & palms wrap crossbar!
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"IK_Hand_{side}"].parent = pullover_pivot
        ik[f"IK_Hand_{side}"].location = Vector((sx * 0.22, -0.245, -0.278))
        ik[f"Pole_Elbow_{side}"].parent = pullover_pivot
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.28, 0.28, -0.62))

    # Massive 140° elbow-driven pullover sweep:
    # F01 (Start): rot_x = -142° (arms overhead in deep lat stretch, crossbar clears crown cleanly!)
    # F13 (Mid):   rot_x =  -72° (sweeping forward & downward!)
    # F25 (Peak):  rot_x =   -2° (elbows driven firmly down against front of abdomen/hips, intense lat squeeze!)
    # F37 (Return):rot_x =  -72° (controlled eccentric return!)
    # F49 (Loop):  rot_x = -142°
    for f, rx in ((1, -142.0), (13, -72.0), (25, -2.0), (37, -72.0), (49, -142.0)):
        rp.keyframe_obj_rot(pullover_pivot, f, (rx, 0.0, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    # Side-3/4 right (65° azimuth, 16° elevation) framing entire weight stack, cam axis, elbow pads & glowing lat cleanly
    b["setup_camera"]((-2.58, -1.20, 1.66), (0.0, 0.14, 0.94), lens=42.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["machine-pullover"],
    }


def build_chest_supported_t_bar_row(res=640, samples=16, frame_end=48):
    """2. Chest-Supported T-Bar Row: primary mid_back_rhomboids; secondary lats, rear_delt, biceps, forearms."""
    b = _blender_imports()
    bpy, Vector, Euler, rp = b["bpy"], b["Vector"], b["Euler"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids",),
        secondary_muscles=("lats", "rear_delt", "biceps", "forearms"),
    )
    _set_secondary_glow(mat, 0.60)

    _, lever_pivot, grips = build_chest_supported_tbar_machine(b, location=(0.0, 0.0, 0.0), pivot_y=-1.04, pivot_z=0.80)

    # Prone on 35° angled chest-support pad (rot_x = +55° aligns spine to exact 35° above horizontal!)
    arm.rotation_euler = Euler((math.radians(55.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, 0.80, 0.30))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Neutral spine glued flush to chest pad, neutral neck clearing top of pad
    rp.set_pose_bone_rot(arm, "pelvis", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-18, 0, 0))

    # Wide feet planted firmly & flush on elevated angled footplates
    ik["IK_Foot_L"].location = Vector((0.28, 0.62, 0.30))
    ik["IK_Foot_R"].location = Vector((-0.28, 0.62, 0.30))
    ik["Pole_Knee_L"].location = Vector((0.36, 0.02, 0.28))
    ik["Pole_Knee_R"].location = Vector((-0.36, 0.02, 0.28))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)
    rp.set_pose_bone_rot(arm, "foot_l", (8, 0, 0))
    rp.set_pose_bone_rot(arm, "foot_r", (8, 0, 0))

    # Strong scapular protraction at stretch -> firm retraction & depression at peak squeeze
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, rot in (
            (1,  (10.0, 0.0, sx *  4.0)),
            (13, (0.0,  0.0, 0.0)),
            (25, (-13.0, 0.0, sx * -4.0)),
            (37, (0.0,  0.0, 0.0)),
            (49, (10.0, 0.0, sx *  4.0)),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, rot)

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Lock hands directly to the wide neutral T-bar lever grips!
    for side in ("L", "R"):
        ik[f"IK_Hand_{side}"].parent = grips[side]
        ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))

    # Lever arm sweep:
    # F01: rx = -17° -> grips at (Y=-0.37, Z=0.60), arms extended straight down (~168° stretch!)
    # F25: rx = +14° -> grips at (Y=-0.36, Z=0.97), elbows pulled high & back past torso (~90° flexion!)
    for f, rx in ((1, -17.0), (13, -1.5), (25, 14.0), (37, -1.5), (49, -17.0)):
        rp.keyframe_obj_rot(lever_pivot, f, (rx, 0.0, 0.0))

    # Elbows pull smoothly back & slightly flared (~50°) past torso plane
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.48, -0.02, 0.92)),
            (13, (sx * 0.56,  0.16, 1.28)),
            (25, (sx * 0.64,  0.36, 1.62)),
            (37, (sx * 0.56,  0.16, 1.28)),
            (49, (sx * 0.48, -0.02, 0.92)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.35), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    # Rear-3/4 right (135° azimuth, 22° elevation) framing angled chest pad, plate-loaded T-bar lever & glowing rhomboids/mid-traps
    b["setup_camera"]((-2.12, 2.02, 1.98), (0.0, -0.14, 0.80), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["chest-supported-t-bar-row"],
    }


def build_landmine_t_bar_row(res=640, samples=16, frame_end=48):
    """3. Landmine T-Bar Row: primary mid_back_rhomboids + lats; secondary lower_back, rear_delt, biceps, forearms."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids", "lats"),
        secondary_muscles=("lower_back", "rear_delt", "biceps", "forearms"),
    )
    _set_secondary_glow(mat, 0.58)

    # Landmine floor pivot positioned behind athlete's stance so barbell passes cleanly below thighs/groin & fits in frame!
    _, bar_pivot, grips = build_landmine_tbar_prop(b, pivot_loc=(0.0, 1.08, 0.075))

    # Hips shifted slightly back & down over heels for rock-solid 45° athletic hip hinge
    arm.location = Vector((0.0, 0.14, -0.10))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Shoulder-width straddle stance planted firmly on floor with outward knee tracking (ZERO knee valgus!)
    ik["IK_Foot_L"].location = Vector((0.23, 0.00, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, 0.00, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.46, -0.58, 0.48))
    ik["Pole_Knee_R"].location = Vector((-0.46, -0.58, 0.48))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    # Rigid flat neutral 45° hip hinge throughout entire rep (zero lower-back rounding or torso heave!)
    rp.set_pose_bone_rot(arm, "pelvis", (45, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (-2, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-22, 0, 0))

    # Scapular protraction -> strong retraction at peak row
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, rot in (
            (1,  (8.0,   0.0, sx *  3.0)),
            (13, (0.0,   0.0, 0.0)),
            (25, (-11.0, 0.0, sx * -3.0)),
            (37, (0.0,   0.0, 0.0)),
            (49, (8.0,   0.0, sx *  3.0)),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, rot)

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Hands locked onto close-grip V-bar handle hooked beneath landmine barbell collar!
    for side in ("L", "R"):
        ik[f"IK_Hand_{side}"].parent = grips[side]
        ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))

    # Smooth landmine barbell arc (shaft stays comfortably clear below thighs/groin while V-handle pulls to lower sternum!):
    # F01: rx = -22.0° -> straight ~168° arms holding V-handle down (0.000m IK lock)!
    # F25: rx = -32.5° -> V-handle drawn tightly into lower sternum/upper stomach!
    for f, rx in ((1, -22.0), (13, -27.25), (25, -32.5), (37, -27.25), (49, -22.0)):
        rp.keyframe_obj_rot(bar_pivot, f, (rx, 0.0, 0.0))

    # Elbows tucked moderately close and driven cleanly up & back past ribcage
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.36, 0.08, 1.00)),
            (13, (sx * 0.36, 0.34, 1.28)),
            (25, (sx * 0.34, 0.62, 1.54)),
            (37, (sx * 0.36, 0.34, 1.28)),
            (49, (sx * 0.36, 0.08, 1.00)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.60), (49, 1.15)])
    rp.smooth_all_actions()

    # Rear-3/4 right (135° azimuth, 18° elevation) framing ENTIRE landmine floor base, straddled bar, V-handle & glowing back!
    b["setup_camera"]((-2.36, 2.24, 1.84), (0.0, 0.22, 0.70), lens=40.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["landmine-t-bar-row"],
    }


def build_pendlay_barbell_row(res=640, samples=16, frame_end=48):
    """4. Pendlay Barbell Row: primary mid_back_rhomboids + lats; secondary lower_back, rear_delt, hamstrings, biceps."""
    b = _blender_imports()
    bpy, Vector, rp = b["bpy"], b["Vector"], b["rp"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("mid_back_rhomboids", "lats"),
        secondary_muscles=("lower_back", "rear_delt", "hamstrings", "biceps"),
    )
    _set_secondary_glow(mat, 0.58)

    platform_h = 0.026
    build_lifting_platform(b, location=(0.0, -0.06, 0.0), thickness=platform_h)

    # Standard 450mm bumper plates (R=0.225m) resting completely dead-stop on top of lifting platform!
    bar_floor_z = platform_h + 0.225  # 0.251m
    bar_y = -0.22

    # Deep athletic hip-hinge over barbell: hips back & down slightly, torso near-parallel (~11° above horizontal!)
    arm.location = Vector((0.0, 0.20, -0.23))
    bpy.context.view_layer.update()

    ik = rp.setup_limb_ik(arm, joints)

    # Hip-width stance planted squarely on platform with outward knee tracking (ZERO knee valgus!)
    foot_z = platform_h + 0.074
    ik["IK_Foot_L"].location = Vector((0.18, -0.05, foot_z))
    ik["IK_Foot_R"].location = Vector((-0.18, -0.05, foot_z))
    ik["Pole_Knee_L"].location = Vector((0.46, -0.68, 0.44))
    ik["Pole_Knee_R"].location = Vector((-0.46, -0.68, 0.44))
    rp.set_pole_angle(arm, "calf_l", -90.0)
    rp.set_pole_angle(arm, "calf_r", -90.0)

    # Near-parallel flat braced torso (~11° above horizontal), 100% locked across the entire explosive row!
    rp.set_pose_bone_rot(arm, "pelvis", (78, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
    rp.set_pose_bone_rot(arm, "spine_03", (-1, 0, 0))
    rp.set_pose_bone_rot(arm, "neck_01", (-28, 0, 0))

    # Scapular stretch at floor dead-stop -> strong retraction at lower-chest peak
    for side, sx in (("l", 1.0), ("r", -1.0)):
        for f, rot in (
            (1,  (10.0,  0.0, sx *  3.0)),
            (5,  (10.0,  0.0, sx *  3.0)),
            (13, (0.0,   0.0, 0.0)),
            (25, (-12.0, 0.0, sx * -3.0)),
            (37, (2.0,   0.0, sx *  1.0)),
            (45, (10.0,  0.0, sx *  3.0)),
            (49, (10.0,  0.0, sx *  3.0)),
        ):
            rp.keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, rot)

    bar_ctrl = rp.create_empty("PendlayBarCtrl", (0.0, bar_y, bar_floor_z))
    bb = build_olympic_barbell(b, "PendlayBarbell", double_plates=True)
    _attach_prop(b, bb, bar_ctrl, local_offset=(0.0, 0.0, 0.0))

    rp.set_pole_angle(arm, "lowerarm_l", -90.0)
    rp.set_pole_angle(arm, "lowerarm_r", -90.0)
    rp.set_finger_grip(arm, "l", 0.92)
    rp.set_finger_grip(arm, "r", 0.92)

    # Overhand grip slightly wider than shoulder-width (±0.31m); wrist (+0.036m Z) puts curled fingers cleanly around bar shaft!
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.31, 0.0, 0.036))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.31, 0.0, 0.036))

    # Strict vertical Pendlay row path with authentic dead-stop pause on platform:
    # F01..F05: full dead stop on platform (Z = 0.251)
    # F13:      explosive mid-pull upward (Z = 0.47)
    # F25:      crisp peak touch at lower sternum / upper abdomen (Z = 0.65)
    # F37:      controlled lowering (Z = 0.44)
    # F45..F49: full dead stop back on platform (Z = 0.251)
    for f, pos in (
        (1,  (0.0, bar_y, bar_floor_z)),
        (5,  (0.0, bar_y, bar_floor_z)),
        (13, (0.0, bar_y + 0.02, 0.47)),
        (25, (0.0, bar_y + 0.04, 0.65)),
        (37, (0.0, bar_y + 0.02, 0.44)),
        (45, (0.0, bar_y, bar_floor_z)),
        (49, (0.0, bar_y, bar_floor_z)),
    ):
        rp.keyframe_obj_loc(bar_ctrl, f, pos)

    # Elbows drive sharply upward & slightly out (~45°) past parallel torso
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        for f, pos in (
            (1,  (sx * 0.48, -0.06, 0.68)),
            (5,  (sx * 0.48, -0.06, 0.68)),
            (13, (sx * 0.56,  0.04, 1.02)),
            (25, (sx * 0.64,  0.14, 1.36)),
            (37, (sx * 0.54,  0.02, 0.96)),
            (45, (sx * 0.48, -0.06, 0.68)),
            (49, (sx * 0.48, -0.06, 0.68)),
        ):
            rp.keyframe_obj_loc(p, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.10), (5, 1.15), (13, 1.70), (25, 2.35), (37, 1.55), (45, 1.10), (49, 1.10)])
    rp.smooth_all_actions()

    # Side-3/4 rear-right (125° azimuth, 16° elevation) framing entire lifting platform, dead-stop plates & near-parallel flat back
    b["setup_camera"]((-2.50, 1.75, 1.56), (0.0, -0.06, 0.62), lens=41.0)
    return scene, {
        "hero_frame": 25,
        "contact_frames": [1, 13, 25, 37],
        "label": EXERCISE_LABELS["pendlay-barbell-row"],
    }


BUILDERS = {
    "machine-pullover": build_machine_pullover,
    "chest-supported-t-bar-row": build_chest_supported_t_bar_row,
    "landmine-t-bar-row": build_landmine_t_bar_row,
    "pendlay-barbell-row": build_pendlay_barbell_row,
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
            el = arm.matrix_world @ arm.pose.bones[f"lowerarm_{side}"].head
            ha = arm.matrix_world @ arm.pose.bones[f"lowerarm_{side}"].tail
            tgt = bpy.data.objects.get(f"IK_Hand_{side.upper()}")
            if tgt:
                tpos = tgt.matrix_world.translation
                err = (ha - tpos).length
                parts.append(
                    f"hand_{side}:err={err:.3f}m(sh=({sh.y:+.2f},{sh.z:.2f}),el=({el.y:+.2f},{el.z:.2f}),ha=({ha.y:+.2f},{ha.z:.2f}))"
                )
        for side in ("l", "r"):
            ft = arm.matrix_world @ arm.pose.bones[f"calf_{side}"].tail
            ftgt = bpy.data.objects.get(f"IK_Foot_{side.upper()}")
            if ftgt:
                ferr = (ft - ftgt.matrix_world.translation).length
                if ferr > 0.01:
                    parts.append(f"foot_{side}:err={ferr:.3f}m")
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


def build_qa_grid_4panel(ex_ids, img_dir, output_path, title, subtitle, panel_size=260):
    """Build a crisp 2-col x 2-row card grid with 4 keyframes per exercise (16 panels total)."""
    from PIL import Image, ImageDraw

    cols_ex = 2
    rows_ex = math.ceil(len(ex_ids) / cols_ex)
    inner_gap = 6
    card_pad = 12
    card_header = 28
    card_w = panel_size * 4 + inner_gap * 3 + card_pad * 2
    card_h = panel_size + card_header + card_pad * 2

    outer_pad = 20
    header_h = 68
    total_w = outer_pad + cols_ex * (card_w + outer_pad)
    total_h = header_h + rows_ex * (card_h + outer_pad) + outer_pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(14, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([outer_pad, 15, outer_pad + 5, 51], fill=(0, 229, 255))
    draw.text((outer_pad + 16, 14), title, fill=(242, 246, 255), font=f_title)
    draw.text((outer_pad + 16, 42), subtitle, fill=(130, 148, 175), font=f_sub)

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
        draw.text((cx + card_pad, cy + 8), label, fill=(240, 245, 255), font=f_card)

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
            badge_w = 82 if is_hero else 36
            badge_col = (0, 229, 255) if is_hero else (170, 186, 210)
            draw.rectangle([px + 4, py + panel_size - 20, px + 4 + badge_w, py + panel_size - 4], fill=(8, 11, 16))
            draw.text((px + 8, py + panel_size - 18), badge, fill=badge_col, font=f_tag)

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
        "r_frame_rate": stream.get("r_frame_rate"),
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
        assert probe["profile"] == "High" and probe["level"] == 41, f"{ex_id} bad profile/level: {probe}"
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
    p.add_argument("--work-dir", default="/tmp/back_v2a2_work")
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
        work_dir = "/tmp/back_v2a2_preflight"
        os.makedirs(work_dir, exist_ok=True)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(_spawn_blender, ex_id, "preflight-one", 300, 6, 48, work_dir, args.threads): ex_id
                for ex_id in ex_ids
            }
            for fut in as_completed(futs):
                print(fut.result(), flush=True)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  BACK V2A2 PRE-FLIGHT QA (4 EXERCISES × 4 KEYFRAMES)",
            "300x300 @ 6 samples  |  4 Keyframes per Exercise (Start • Concentric • Peak • Eccentric)",
            panel_size=260,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/back_v2a2_full_qa"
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
            "OBSIDIAN FIT  •  BACK V2A2 FINAL QA SHEET (4 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=260,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/back_v2a2_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BACK V2A2 FINAL QA SHEET (4 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=260,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
