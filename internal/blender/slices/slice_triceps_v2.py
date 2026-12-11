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
SLICE_DIR = os.path.join(BLENDER_DIR, "slices")
for p in (BLENDER_DIR, SLICE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
QA_FRAMES_DIR = "/tmp/triceps_v2_qa_frames"

ALL_TRICEPS_V2_IDS = [
    "v-bar-cable-triceps-pushdown",
    "reverse-grip-cable-triceps-pushdown",
    "single-arm-cable-triceps-pushdown",
    "single-arm-dumbbell-overhead-triceps-extension",
    "single-arm-cable-overhead-triceps-extension",
    "ez-bar-overhead-triceps-extension",
    "incline-ez-bar-skull-crusher",
    "cable-triceps-kickback",
    "close-grip-barbell-bench-press",
    "close-grip-smith-machine-bench-press",
    "seated-dip-machine",
    "diamond-push-up",
]

EXERCISE_LABELS = {
    "v-bar-cable-triceps-pushdown": "V-BAR CABLE TRICEPS PUSHDOWN",
    "reverse-grip-cable-triceps-pushdown": "REVERSE-GRIP CABLE PUSHDOWN",
    "single-arm-cable-triceps-pushdown": "SINGLE-ARM CABLE PUSHDOWN",
    "single-arm-dumbbell-overhead-triceps-extension": "SINGLE-ARM DB OVERHEAD EXT",
    "single-arm-cable-overhead-triceps-extension": "SINGLE-ARM CABLE OVERHEAD EXT",
    "ez-bar-overhead-triceps-extension": "SEATED EZ-BAR OVERHEAD EXT",
    "incline-ez-bar-skull-crusher": "INCLINE EZ-BAR SKULL CRUSHER",
    "cable-triceps-kickback": "SINGLE-ARM CABLE KICKBACK",
    "close-grip-barbell-bench-press": "CLOSE-GRIP BARBELL BENCH PRESS",
    "close-grip-smith-machine-bench-press": "CLOSE-GRIP SMITH BENCH PRESS",
    "seated-dip-machine": "SEATED TRICEPS DIP MACHINE",
    "diamond-push-up": "DIAMOND (CLOSE-GRIP) PUSH-UP",
}

HERO_FRAMES = {
    "v-bar-cable-triceps-pushdown": 25,
    "reverse-grip-cable-triceps-pushdown": 25,
    "single-arm-cable-triceps-pushdown": 25,
    "single-arm-dumbbell-overhead-triceps-extension": 1,
    "single-arm-cable-overhead-triceps-extension": 25,
    "ez-bar-overhead-triceps-extension": 1,
    "incline-ez-bar-skull-crusher": 1,
    "cable-triceps-kickback": 25,
    "close-grip-barbell-bench-press": 1,
    "close-grip-smith-machine-bench-press": 1,
    "seated-dip-machine": 25,
    "diamond-push-up": 1,
}


def _import_v1_helpers():
    import slice_triceps as v1
    return v1


def _import_blender_modules():
    v1 = _import_v1_helpers()
    return v1._import_blender_modules()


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
# NEW COMMERCIAL EQUIPMENT PROPS FOR V2 TRICEPS
# =============================================================================

def build_v_bar_attachment(b, vbar_ctrl, pulley_anchor):
    """Commercial chrome steel angled V-bar pushdown attachment with knurled rubber grips & ball stoppers."""
    mats = b["get_gym_materials"]()
    _add_cyl = b["_add_cyl"]

    # Center swivel eyelet at apex (local origin)
    _add_cyl("VB_Hub", (0.0, 0.0, 0.012), 0.018, 0.036, mats["chrome"], verts=20, bevel_width=0.003, parent=vbar_ctrl)
    _add_cyl("VB_Eye", (0.0, 0.0, 0.042), 0.011, 0.034, mats["chrome"], verts=20, bevel_width=0.002, parent=vbar_ctrl)

    angle = math.radians(36.0)
    arm_len = 0.21
    for sx in (-1, 1):
        cx = sx * math.cos(angle) * (arm_len * 0.5)
        cz = -math.sin(angle) * (arm_len * 0.5)
        rot_y = math.pi / 2 + sx * angle
        _add_cyl(f"VB_Arm_{sx}", (cx, 0.0, cz), 0.0145, arm_len, mats["chrome"],
                 verts=24, rot=(0, rot_y, 0), bevel_width=0.002, parent=vbar_ctrl)
        gx = sx * math.cos(angle) * (arm_len * 0.58)
        gz = -math.sin(angle) * (arm_len * 0.58)
        _add_cyl(f"VB_Grip_{sx}", (gx, 0.0, gz), 0.0185, 0.135, mats["rubber"],
                 verts=24, rot=(0, rot_y, 0), bevel_width=0.004, parent=vbar_ctrl)
        ex = sx * math.cos(angle) * (arm_len + 0.008)
        ez = -math.sin(angle) * (arm_len + 0.008)
        _add_cyl(f"VB_Stop_{sx}", (ex, 0.0, ez), 0.024, 0.022, mats["rubber"],
                 verts=24, rot=(0, rot_y, 0), bevel_width=0.005, parent=vbar_ctrl)

    hook = b["create_empty"]("VB_CableHook", (0.0, 0.0, 0.055), parent=vbar_ctrl)
    b["create_dynamic_segment"]("VB_CableLine", pulley_anchor, hook, 0.0045, mats["cable"])
    return vbar_ctrl


def build_d_handle_attachment(b, handle_ctrl, pulley_anchor, hook_dir=(0.0, 0.0, 0.11), grip_axis="X"):
    """Commercial single stirrup D-handle attachment with dynamic steel cable to pulley_anchor."""
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_cyl = b["_add_cyl"]

    if grip_axis == "X":
        g_rot = (0, math.pi / 2, 0)
        side_a = Vector((-0.068, 0.0, 0.0))
        side_b = Vector((0.068, 0.0, 0.0))
    else:
        g_rot = (math.pi / 2, 0, 0)
        side_a = Vector((0.0, -0.068, 0.0))
        side_b = Vector((0.0, 0.068, 0.0))

    _add_cyl("DH_Core", (0.0, 0.0, 0.0), 0.012, 0.142, mats["chrome"],
             verts=20, rot=g_rot, bevel_width=0.002, parent=handle_ctrl)
    _add_cyl("DH_Grip", (0.0, 0.0, 0.0), 0.0175, 0.115, mats["rubber"],
             verts=24, rot=g_rot, bevel_width=0.004, parent=handle_ctrl)

    apex = Vector(hook_dir)
    for idx, pt in enumerate((side_a, side_b)):
        mid = (pt + apex) * 0.5
        vec = apex - pt
        quat = vec.normalized().to_track_quat("Z", "Y")
        _add_cyl(f"DH_Strut_{idx}", mid, 0.0075, vec.length, mats["chrome"],
                 verts=16, rot=quat.to_euler(), bevel_width=0.001, parent=handle_ctrl)

    _add_cyl("DH_Swivel", apex, 0.014, 0.028, mats["chrome"], verts=20, bevel_width=0.003, parent=handle_ctrl)
    hook = b["create_empty"]("DH_CableHook", apex, parent=handle_ctrl)
    b["create_dynamic_segment"]("DH_CableLine", pulley_anchor, hook, 0.0045, mats["cable"])
    return handle_ctrl


def build_incline_bench(b, location=(0.0, 0.0, 0.0), incline_deg=35.0):
    """Commercial 35-deg adjustable incline bench with contoured seat, inclined backrest, ladder track & cyan pin."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("InclineBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy T-frame base on floor
    _add_box("IB_BaseSpine", (0.0, 0.02, 0.035), (0.078, 1.18, 0.058), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("IB_FrontFoot", (0.0, -0.52, 0.030), (0.50, 0.072, 0.050), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("IB_RearFoot", (0.0, 0.56, 0.030), (0.58, 0.072, 0.050), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        _add_box(f"IB_CapF_{sx}", (sx * 0.25, -0.52, 0.025), (0.05, 0.084, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        _add_box(f"IB_CapR_{sx}", (sx * 0.29, 0.56, 0.025), (0.05, 0.084, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # Front & rear risers supporting pivot hinge
    _add_box("IB_FrontPost", (0.0, -0.32, 0.21), (0.068, 0.068, 0.34), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("IB_RearSupport", (0.0, 0.36, 0.34), (0.064, 0.064, 0.62), mats["steel"], bevel_width=0.006,
             rot=(math.radians(-18), 0, 0), parent=root)
    _add_cyl("IB_LadderPin", (0.0, 0.41, 0.30), 0.015, 0.14, mats["accent"],
             verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Seat pad tilted back slightly (-15 deg) centered at (0, -0.22, 0.42)
    _add_box("IB_SeatFrame", (0.0, -0.22, 0.375), (0.12, 0.34, 0.042), mats["steel"], bevel_width=0.005,
             rot=(math.radians(-14), 0, 0), parent=root)
    _add_box("IB_SeatPad", (0.0, -0.22, 0.42), (0.31, 0.38, 0.064), mats["leather"], bevel_width=0.018, segments=4,
             rot=(math.radians(-14), 0, 0), parent=root)

    # 35-deg inclined backrest pad: starts near hinge (y=-0.02, z=0.45) rising up/back to (y=+0.66, z=0.93)
    ang = math.radians(incline_deg)
    pad_len = 0.84
    cy = -0.02 + math.cos(ang) * (pad_len * 0.5)
    cz = 0.44 + math.sin(ang) * (pad_len * 0.5)
    # Normal pointing backward-downward into pad thickness
    ny = math.sin(ang)
    nz = -math.cos(ang)
    _add_box("IB_BackPad", (0.0, cy + ny * 0.032, cz + nz * 0.032), (0.30, pad_len, 0.064), mats["leather"],
             bevel_width=0.018, segments=4, rot=(ang, 0, 0), parent=root)
    _add_box("IB_BackSpine", (0.0, cy + ny * 0.082, cz + nz * 0.082), (0.085, pad_len * 0.88, 0.048), mats["steel"],
             bevel_width=0.006, rot=(ang, 0, 0), parent=root)

    return root


def build_olympic_barbell(b, name="OlympicBarbell", length=2.04, plate_x=0.68):
    """Commercial 20kg Olympic chrome barbell with knurled sleeves, collars & beveled rubber bumper plates."""
    bpy = b["bpy"]
    mats = b["get_gym_materials"]()
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    _add_cyl(f"{name}_Shaft", (0.0, 0.0, 0.0), 0.0145, length, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    for sx in (-1, 1):
        # Matte knurl grip band
        _add_cyl(f"{name}_Knurl_{sx}", (sx * 0.30, 0.0, 0.0), 0.0155, 0.36, mats["steel"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        # Olympic sleeve & inner shoulder
        _add_cyl(f"{name}_Sleeve_{sx}", (sx * (plate_x + 0.14), 0.0, 0.0), 0.025, 0.34, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl(f"{name}_CollarIn_{sx}", (sx * (plate_x - 0.045), 0.0, 0.0), 0.038, 0.028, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
        # 20kg main bumper plate + cyan ring
        _add_cyl(f"{name}_Plate20_{sx}", (sx * plate_x, 0.0, 0.0), 0.215, 0.052, mats["rubber"],
                 verts=40, rot=(0, math.pi / 2, 0), bevel_width=0.010, parent=root)
        _add_cyl(f"{name}_Ring20_{sx}", (sx * (plate_x + 0.027), 0.0, 0.0), 0.095, 0.004, mats["accent"],
                 verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)
        # 10kg outer plate
        _add_cyl(f"{name}_Plate10_{sx}", (sx * (plate_x + 0.056), 0.0, 0.0), 0.165, 0.038, mats["rubber"],
                 verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=root)
        # Lockjaw clamp collar
        _add_cyl(f"{name}_Clamp_{sx}", (sx * (plate_x + 0.096), 0.0, 0.0), 0.036, 0.032, mats["steel"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    return root


def build_olympic_bench_station(b, location=(0.0, 0.0, 0.0)):
    """Flat Olympic bench press station: commercial flat bench + twin rear upright J-hook stanchions."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]

    b["build_flat_bench"](location=location)

    rack = bpy.data.objects.new("OlympicBenchRack", None)
    rack.location = Vector(location)
    bpy.context.scene.collection.objects.link(rack)

    # Rear cross-base connecting twin stanchions behind head of bench (Y = +0.52m)
    _add_box("OBR_RearBase", (0.0, 0.54, 0.032), (1.28, 0.080, 0.064), mats["steel"], bevel_width=0.007, parent=rack)
    for sx in (-1, 1):
        _add_box(f"OBR_Foot_{sx}", (sx * 0.58, 0.44, 0.032), (0.080, 0.54, 0.064), mats["steel"], bevel_width=0.007, parent=rack)
        _add_box(f"OBR_Upright_{sx}", (sx * 0.58, 0.50, 0.68), (0.072, 0.072, 1.32), mats["steel"], bevel_width=0.007,
                 rot=(math.radians(-6), 0, 0), parent=rack)
        # Upper & lower J-cup barbell catches
        for jz in (0.98, 1.14):
            _add_box(f"OBR_JHook_{sx}_{int(jz*100)}", (sx * 0.58, 0.42, jz), (0.060, 0.11, 0.032), mats["chrome"],
                     bevel_width=0.005, parent=rack)
            _add_box(f"OBR_JLip_{sx}_{int(jz*100)}", (sx * 0.58, 0.37, jz + 0.028), (0.060, 0.026, 0.065), mats["rubber"],
                     bevel_width=0.004, parent=rack)
    return rack


def build_smith_machine_frame(b, location=(0.0, 0.0, 0.0), rail_y=0.17):
    """Commercial vertical Smith machine frame with chrome linear rails, safety strips & guided barbell."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("SmithMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    half_w = 0.78
    # Heavy floor base runners & rear cross-beam
    _add_box("SM_RearBase", (0.0, rail_y + 0.46, 0.034), (half_w * 2 + 0.16, 0.085, 0.068), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_box(f"SM_SideBase_{sx}", (sx * half_w, rail_y + 0.12, 0.034), (0.085, 0.86, 0.068), mats["steel"], bevel_width=0.008, parent=root)
        # Main vertical frame columns
        _add_box(f"SM_PostRear_{sx}", (sx * half_w, rail_y + 0.46, 1.06), (0.075, 0.075, 2.04), mats["steel"], bevel_width=0.007, parent=root)
        _add_box(f"SM_PostFront_{sx}", (sx * (half_w + 0.08), rail_y - 0.08, 1.06), (0.072, 0.072, 2.04), mats["steel"], bevel_width=0.007, parent=root)
        _add_box(f"SM_SideTop_{sx}", (sx * half_w, rail_y + 0.18, 2.06), (0.075, 0.70, 0.075), mats["steel"], bevel_width=0.007, parent=root)
        # Vertical chrome linear guide rail at X = ±0.76, Y = rail_y
        _add_cyl(f"SM_GuideRail_{sx}", (sx * 0.74, rail_y, 1.05), 0.017, 1.98, mats["chrome"], verts=24, bevel_width=0.002, parent=root)
        # Safety stop pegs along side strip
        for iz in range(7):
            sz = 0.48 + iz * 0.22
            _add_box(f"SM_HookPeg_{sx}_{iz}", (sx * 0.70, rail_y - 0.07, sz), (0.032, 0.045, 0.022), mats["steel"], bevel_width=0.003, parent=root)
        # Adjustable safety catch stopper below bar range
        _add_box(f"SM_SafetyStop_{sx}", (sx * 0.74, rail_y, 0.56), (0.062, 0.072, 0.055), mats["rubber"], bevel_width=0.006, parent=root)

    # Overhead top crossbar connecting towers
    _add_box("SM_TopHeader", (0.0, rail_y + 0.46, 2.06), (half_w * 2 + 0.14, 0.082, 0.082), mats["steel"], bevel_width=0.008, parent=root)
    _add_box("SM_TopFrontBar", (0.0, rail_y - 0.08, 2.06), (half_w * 2 + 0.24, 0.070, 0.070), mats["steel"], bevel_width=0.007, parent=root)

    # Guided Smith bar assembly with linear bearing carriages riding rails
    bar_ctrl = b["create_empty"]("SmithBarCtrl", (0.0, rail_y, 1.075))
    bar = build_olympic_barbell(b, "SmithBar", length=2.14, plate_x=0.84)
    bar.parent = bar_ctrl
    for sx in (-1, 1):
        _add_box(f"SM_Carriage_{sx}", (sx * 0.74, 0.0, 0.0), (0.068, 0.082, 0.135), mats["steel"], bevel_width=0.007, parent=bar_ctrl)
        _add_box(f"SM_CarriageTrim_{sx}", (sx * 0.74, -0.043, 0.0), (0.044, 0.008, 0.042), mats["accent"], bevel_width=0.002, parent=bar_ctrl)

    return root, bar_ctrl


def build_seated_dip_machine(b, location=(0.0, 0.0, 0.0), pivot_yz=(0.36, 0.64)):
    """Commercial selectorized seated triceps dip machine with backrest, weight stack & pivoting dip levers."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]
    _add_cyl = b["_add_cyl"]

    root = bpy.data.objects.new("SeatedDipMachRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    py, pz = pivot_yz

    # Heavy base spine + feet
    _add_box("SDM_BaseSpine", (0.0, 0.14, 0.032), (0.11, 1.48, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("SDM_FrontFoot", (0.0, -0.56, 0.030), (0.64, 0.08, 0.058), mats["steel"], bevel_width=0.007, parent=root)
    _add_box("SDM_RearFoot", (0.0, 0.82, 0.030), (0.68, 0.08, 0.058), mats["steel"], bevel_width=0.007, parent=root)

    # Seat & tall vertical backrest (seat top at Z = 0.48m)
    _add_box("SDM_SeatPost", (0.0, 0.00, 0.24), (0.076, 0.076, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("SDM_SeatPad", (0.0, -0.02, 0.45), (0.36, 0.38, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    _add_box("SDM_BackPost", (0.0, 0.25, 0.64), (0.072, 0.072, 1.18), mats["steel"], bevel_width=0.006, parent=root)
    _add_box("SDM_BackPad", (0.0, 0.20, 0.90), (0.31, 0.065, 0.60), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Twin side pivot stanchions & cyan cam hubs at (X = ±0.35, Y = py, Z = pz)
    for sx in (-1, 1):
        _add_box(f"SDM_PivotPost_{sx}", (sx * 0.35, py, pz * 0.52), (0.064, 0.064, pz * 0.98), mats["steel"], bevel_width=0.006, parent=root)
        _add_box(f"SDM_PivotTie_{sx}", (sx * 0.18, py, 0.034), (0.38, 0.070, 0.060), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl(f"SDM_CamHub_{sx}", (sx * 0.35, py, pz), 0.052, 0.048, mats["steel"],
                 verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)
        _add_cyl(f"SDM_CamAccent_{sx}", (sx * 0.378, py, pz), 0.024, 0.012, mats["accent"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Rear selectorized weight stack tower (at Y = +0.76)
    for sx in (-1, 1):
        _add_box(f"SDM_TowerPost_{sx}", (sx * 0.24, 0.76, 0.92), (0.068, 0.068, 1.76), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"SDM_GuideRod_{sx}", (sx * 0.11, 0.76, 0.88), 0.011, 1.60, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_box("SDM_TowerTop", (0.0, 0.76, 1.80), (0.56, 0.088, 0.080), mats["steel"], bevel_width=0.008, parent=root)
    for i in range(12):
        wpz = 0.16 + i * 0.055
        _add_box(f"SDM_Plate_{i}", (0.0, 0.76, wpz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("SDM_WeightPin", (0.0, 0.695, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Pivoting dip lever arms extending forward (-Y) from pivot_yz to neutral parallel handles beside ribs/hips
    lever_ctrl = b["create_empty"]("SDM_LeverCtrl", (0.0, py, pz))
    for sx in (-1, 1):
        _add_box(f"SDM_LeverArm_{sx}", (sx * 0.35, -0.21, 0.0), (0.042, 0.44, 0.046), mats["steel"], bevel_width=0.006, parent=lever_ctrl)
        _add_box(f"SDM_HandleBracket_{sx}", (sx * 0.315, -0.40, 0.0), (0.085, 0.046, 0.042), mats["steel"], bevel_width=0.005, parent=lever_ctrl)
        # Neutral parallel dip handle running along Y at X = ±0.28, centered around Y = -0.39
        _add_cyl(f"SDM_HandleCore_{sx}", (sx * 0.28, -0.39, 0.0), 0.015, 0.24, mats["chrome"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=lever_ctrl)
        _add_cyl(f"SDM_HandleGrip_{sx}", (sx * 0.28, -0.39, 0.0), 0.021, 0.175, mats["rubber"],
                 verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.004, parent=lever_ctrl)

    return root, lever_ctrl


def build_exercise_mat(b, location=(0.0, 0.05, 0.0)):
    """High-density matte obsidian studio gym floor mat with subtle cyan trim stripe."""
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    _add_box = b["_add_beveled_box"]

    root = bpy.data.objects.new("StudioMatRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    _add_box("GymMat_Body", (0.0, 0.0, 0.009), (0.76, 1.98, 0.018), mats["rubber"], bevel_width=0.006, segments=3, parent=root)
    for sx in (-1, 1):
        _add_box(f"GymMat_Trim_{sx}", (sx * 0.355, 0.0, 0.0185), (0.008, 1.88, 0.002), mats["accent"], bevel_width=0.001, parent=root)
    return root


# =============================================================================
# 12 NEW V2 TRICEPS EXERCISE RECIPES
# =============================================================================

def build_v_bar_cable_triceps_pushdown(res=640, samples=16, frame_end=48):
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

    vbar_ctrl = b["create_empty"]("VBarCtrl", (0.0, -0.21, 1.33))
    build_v_bar_attachment(b, vbar_ctrl, pulley_anchor)

    ik["IK_Hand_L"].parent = vbar_ctrl
    ik["IK_Hand_L"].location = Vector((0.118, 0.015, -0.078))
    ik["IK_Hand_R"].parent = vbar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.118, 0.015, -0.078))

    b["keyframe_obj_loc"](vbar_ctrl, 1,  (0.0, -0.21, 1.34))
    b["keyframe_obj_loc"](vbar_ctrl, 13, (0.0, -0.24, 1.15))
    b["keyframe_obj_loc"](vbar_ctrl, 25, (0.0, -0.10, 0.97))
    b["keyframe_obj_loc"](vbar_ctrl, 37, (0.0, -0.24, 1.15))
    b["keyframe_obj_loc"](vbar_ctrl, 49, (0.0, -0.21, 1.34))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.50), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((1.96, 0.80, 1.38), (0.0, -0.22, 1.04), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["v-bar-cable-triceps-pushdown"],
    }


def build_reverse_grip_cable_triceps_pushdown(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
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

    b["set_pose_bone_rot"](arm, "pelvis", (5, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-7, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, 0.12, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.22, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.55, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.45, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.24, 0.65, 0.72))
    ik["Pole_Elbow_R"].location = Vector((-0.24, 0.65, 0.72))

    # Supinated (underhand / palms-up) hand roll so hands clearly cradle the bar from underneath
    b["set_pose_bone_rot"](arm, "hand_l", (0, -155, 0))
    b["set_pose_bone_rot"](arm, "hand_r", (0, 155, 0))
    b["set_finger_grip"](arm, "l", 0.90)
    b["set_finger_grip"](arm, "r", 0.90)

    bar_ctrl = b["create_empty"]("RevBarCtrl", (0.0, -0.21, 1.26))
    v1.build_straight_pushdown_bar(b, bar_ctrl, pulley_anchor)

    # Hands sit slightly underneath the straight bar for clean underhand grip
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.165, 0.020, -0.022))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.165, 0.020, -0.022))

    b["keyframe_obj_loc"](bar_ctrl, 1,  (0.0, -0.21, 1.27))
    b["keyframe_obj_loc"](bar_ctrl, 13, (0.0, -0.24, 1.09))
    b["keyframe_obj_loc"](bar_ctrl, 25, (0.0, -0.10, 0.91))
    b["keyframe_obj_loc"](bar_ctrl, 37, (0.0, -0.24, 1.09))
    b["keyframe_obj_loc"](bar_ctrl, 49, (0.0, -0.21, 1.27))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    b["smooth_all_actions"]()

    # Side-3/4 slightly forward-right so both the upturned palms-up grip and glowing triceps are crisp
    b["setup_camera"]((2.00, 0.42, 1.36), (0.0, -0.22, 1.04), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["reverse-grip-cable-triceps-pushdown"],
    }


def build_single_arm_cable_triceps_pushdown(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    # Cable tower aligned smoothly with working left arm (+X side)
    _, pulley_anchor = b["build_cable_tower"](location=(0.14, -0.82, 0.0))

    arm.location = Vector((0.0, 0.16, -0.025))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "pelvis", (5, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-7, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, 0.10, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.24, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.55, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.45, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.26, 0.65, 0.72))

    # Non-working right hand braced neatly on right hip
    ik["IK_Hand_R"].location = Vector((-0.19, 0.14, 1.00))
    ik["Pole_Elbow_R"].location = Vector((-0.56, 0.34, 1.12))
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.22)

    handle_ctrl = b["create_empty"]("SingleDHandleCtrl", (0.20, -0.20, 1.26))
    build_d_handle_attachment(b, handle_ctrl, pulley_anchor, hook_dir=(0.0, -0.02, 0.115), grip_axis="X")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.0, 0.015, 0.0))

    # Single working left arm extends cleanly beside outer hip
    b["keyframe_obj_loc"](handle_ctrl, 1,  (0.20, -0.20, 1.26))
    b["keyframe_obj_loc"](handle_ctrl, 13, (0.22, -0.22, 1.07))
    b["keyframe_obj_loc"](handle_ctrl, 25, (0.25, -0.04, 0.89))
    b["keyframe_obj_loc"](handle_ctrl, 37, (0.22, -0.22, 1.07))
    b["keyframe_obj_loc"](handle_ctrl, 49, (0.20, -0.20, 1.26))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.20), (37, 1.50), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.04, 0.78, 1.38), (0.04, -0.20, 1.04), lens=48.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["single-arm-cable-triceps-pushdown"],
    }


def build_single_arm_dumbbell_overhead_triceps_extension(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    v1.build_utility_bench(b, location=(0.0, 0.0, 0.0))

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

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)

    # Working left arm parked vertically beside left ear; free right hand resting naturally on right thigh
    ik["Pole_Elbow_L"].location = Vector((0.20, -0.58, 1.72))
    ik["IK_Hand_R"].location = Vector((-0.19, -0.28, 0.61))
    ik["Pole_Elbow_R"].location = Vector((-0.44, 0.14, 0.78))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.18)

    db_ctrl = b["create_empty"]("SingleOHDB_Ctrl", (0.17, 0.02, 1.54))
    db = b["build_hex_dumbbell"]("SingleOHDB", scale=0.88)
    _attach_prop(db, db_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = db_ctrl
    ik["IK_Hand_L"].location = Vector((0.0, -0.01, -0.02))

    # F1 = top overhead soft lockout, F25 = deep behind-head stretch
    b["keyframe_obj_loc"](db_ctrl, 1,  (0.17, 0.02, 1.54))
    b["keyframe_obj_loc"](db_ctrl, 13, (0.11, 0.10, 1.38))
    b["keyframe_obj_loc"](db_ctrl, 25, (0.04, 0.14, 1.17))
    b["keyframe_obj_loc"](db_ctrl, 37, (0.11, 0.10, 1.38))
    b["keyframe_obj_loc"](db_ctrl, 49, (0.17, 0.02, 1.54))

    b["keyframe_obj_rot"](db_ctrl, 1,  (0, 0, 0))
    b["keyframe_obj_rot"](db_ctrl, 13, (12, 26, 0))
    b["keyframe_obj_rot"](db_ctrl, 25, (20, 52, 0))
    b["keyframe_obj_rot"](db_ctrl, 37, (12, 26, 0))
    b["keyframe_obj_rot"](db_ctrl, 49, (0, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.10, 0.72, 1.60), (0.02, 0.04, 1.12), lens=45.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["single-arm-dumbbell-overhead-triceps-extension"],
    }


def build_single_arm_cable_overhead_triceps_extension(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("abs",),
    )
    _set_secondary_glow(mat, 0.45)

    # Adjustable cable tower behind athlete set at waist-to-mid height (1.14m), aligned to working left side
    _, pulley_anchor = v1.build_adjustable_cable_column(
        b, location=(0.16, 0.95, 0.0), rot_z=math.pi, pulley_height=1.14
    )

    arm.location = Vector((0.0, -0.12, -0.035))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # Split stance, ~16 deg forward torso hinge
    b["set_pose_bone_rot"](arm, "pelvis", (9, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (3, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-10, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.18, -0.38, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.14, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.92, 0.52))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.40, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_r", (14, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)

    # Working left arm overhead beside ear; free right hand braced on hip
    ik["Pole_Elbow_L"].location = Vector((0.22, -1.05, 1.38))
    ik["IK_Hand_R"].location = Vector((-0.20, -0.14, 0.98))
    ik["Pole_Elbow_R"].location = Vector((-0.56, 0.12, 1.10))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.22)

    handle_ctrl = b["create_empty"]("SingleOHCableCtrl", (0.16, -0.18, 1.58))
    build_d_handle_attachment(b, handle_ctrl, pulley_anchor, hook_dir=(0.0, 0.105, -0.025), grip_axis="X")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.0, -0.015, 0.0))

    # F1 = deep behind-head stretch, F25 = full forward-upward extension along cable line
    b["keyframe_obj_loc"](handle_ctrl, 1,  (0.16, -0.18, 1.58))
    b["keyframe_obj_loc"](handle_ctrl, 13, (0.17, -0.46, 1.71))
    b["keyframe_obj_loc"](handle_ctrl, 25, (0.18, -0.71, 1.66))
    b["keyframe_obj_loc"](handle_ctrl, 37, (0.17, -0.46, 1.71))
    b["keyframe_obj_loc"](handle_ctrl, 49, (0.16, -0.18, 1.58))

    b["keyframe_muscle_pulse"](mat, [(1, 1.20), (13, 1.60), (25, 2.20), (37, 1.55), (49, 1.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.48, -0.44, 1.56), (0.02, -0.04, 1.18), lens=44.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["single-arm-cable-overhead-triceps-extension"],
    }


def build_ez_bar_overhead_triceps_extension(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    v1.build_utility_bench(b, location=(0.0, 0.0, 0.0))

    arm.location = Vector((0.0, -0.02, -0.40))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (4, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.22, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.22, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.24, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.24, -0.95, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.18, -0.58, 1.66))
    ik["Pole_Elbow_R"].location = Vector((-0.18, -0.58, 1.66))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    ez_ctrl = b["create_empty"]("EZOH_Ctrl", (0.0, 0.03, 1.53))
    ez_bar = v1.build_ez_curl_bar(b, "EZOverheadBar")
    _attach_prop(ez_bar, ez_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = ez_ctrl
    ik["IK_Hand_L"].location = Vector((0.135, -0.015, -0.015))
    ik["IK_Hand_R"].parent = ez_ctrl
    ik["IK_Hand_R"].location = Vector((-0.135, -0.015, -0.015))

    # F1 = overhead soft lockout, F25 = deep behind-head stretch clear of neck & backrest
    b["keyframe_obj_loc"](ez_ctrl, 1,  (0.0, 0.03, 1.52))
    b["keyframe_obj_loc"](ez_ctrl, 13, (0.0, 0.12, 1.36))
    b["keyframe_obj_loc"](ez_ctrl, 25, (0.0, 0.16, 1.15))
    b["keyframe_obj_loc"](ez_ctrl, 37, (0.0, 0.12, 1.36))
    b["keyframe_obj_loc"](ez_ctrl, 49, (0.0, 0.03, 1.52))

    b["keyframe_obj_rot"](ez_ctrl, 1,  (0, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 13, (-16, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 25, (-30, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 37, (-16, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 49, (0, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.22, 0.78, 1.66), (0.0, 0.04, 1.14), lens=44.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["ez-bar-overhead-triceps-extension"],
    }


def build_incline_ez_bar_skull_crusher(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.42)

    build_incline_bench(b, location=(0.0, 0.0, 0.0), incline_deg=35.0)

    # Supine on 35-deg incline bench (-55 deg X tilts torso/head to +35 deg above horizontal!)
    arm.rotation_euler = Euler((math.radians(-55.0), 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -0.92, -0.02))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (4, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.23, -0.66, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.66, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.25, -0.78, 0.72))
    ik["Pole_Knee_R"].location = Vector((-0.25, -0.78, 0.72))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (-10, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (-10, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.22, -0.24, 1.50))
    ik["Pole_Elbow_R"].location = Vector((-0.22, -0.24, 1.50))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    ez_ctrl = b["create_empty"]("IncEZBarCtrl", (0.0, 0.42, 1.32))
    ez_bar = v1.build_ez_curl_bar(b, "InclineEZBar")
    _attach_prop(ez_bar, ez_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 0))

    ik["IK_Hand_L"].parent = ez_ctrl
    ik["IK_Hand_L"].location = Vector((0.135, 0.015, -0.022))
    ik["IK_Hand_R"].parent = ez_ctrl
    ik["IK_Hand_R"].location = Vector((-0.135, 0.015, -0.022))

    # F1 = top lockout tilted back over forehead, F25 = deep stretch cleanly behind crown of head!
    b["keyframe_obj_loc"](ez_ctrl, 1,  (0.0, 0.41, 1.32))
    b["keyframe_obj_loc"](ez_ctrl, 13, (0.0, 0.56, 1.18))
    b["keyframe_obj_loc"](ez_ctrl, 25, (0.0, 0.62, 0.97))
    b["keyframe_obj_loc"](ez_ctrl, 37, (0.0, 0.56, 1.18))
    b["keyframe_obj_loc"](ez_ctrl, 49, (0.0, 0.41, 1.32))

    b["keyframe_obj_rot"](ez_ctrl, 1,  (4, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 13, (22, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 25, (40, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 37, (22, 0, 0))
    b["keyframe_obj_rot"](ez_ctrl, 49, (4, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.18, 0.68, 1.62), (0.0, 0.08, 0.84), lens=45.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["incline-ez-bar-skull-crusher"],
    }


def build_cable_triceps_kickback(res=640, samples=16, frame_end=48):
    v1 = _import_v1_helpers()
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("rear_delt", "abs"),
    )
    _set_secondary_glow(mat, 0.45)

    # Adjustable cable column in front of athlete (-Y) set at hip height (0.86m), aligned to working left side
    _, pulley_anchor = v1.build_adjustable_cable_column(
        b, location=(0.18, -0.96, 0.0), rot_z=0.0, pulley_height=0.86
    )

    arm.location = Vector((0.0, 0.14, -0.05))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # ~46 deg forward hip hinge with flat neutral spine
    b["set_pose_bone_rot"](arm, "pelvis", (28, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (8, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (6, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-22, 0, 0))

    # Staggered athletic stance: right foot forward, left foot back
    ik["IK_Foot_R"].location = Vector((-0.18, -0.14, 0.074))
    ik["IK_Foot_L"].location = Vector((0.18, 0.34, 0.074))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.72, 0.50))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.25, 0.50))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (14, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)

    # Free right hand braced firmly on front right thigh/knee
    ik["IK_Hand_R"].location = Vector((-0.18, -0.18, 0.57))
    ik["Pole_Elbow_R"].location = Vector((-0.44, 0.08, 0.92))

    # Working left upper arm frozen parallel to torso beside ribs!
    ik["Pole_Elbow_L"].location = Vector((0.30, 0.62, 1.66))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.15)

    handle_ctrl = b["create_empty"]("KickbackCableCtrl", (0.24, 0.02, 0.93))
    build_d_handle_attachment(b, handle_ctrl, pulley_anchor, hook_dir=(0.0, -0.105, -0.015), grip_axis="X")

    ik["IK_Hand_L"].parent = handle_ctrl
    ik["IK_Hand_L"].location = Vector((0.0, 0.015, 0.0))

    # F1 = 95 deg flexed start with taut cable, F25 = crisp 174 deg straight-back horizontal lockout
    b["keyframe_obj_loc"](handle_ctrl, 1,  (0.24, 0.02, 0.93))
    b["keyframe_obj_loc"](handle_ctrl, 13, (0.25, 0.18, 1.01))
    b["keyframe_obj_loc"](handle_ctrl, 25, (0.25, 0.30, 1.18))
    b["keyframe_obj_loc"](handle_ctrl, 37, (0.25, 0.18, 1.01))
    b["keyframe_obj_loc"](handle_ctrl, 49, (0.24, 0.02, 0.93))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.55), (25, 2.25), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.34, 0.30, 1.28), (0.04, -0.16, 0.96), lens=45.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["cable-triceps-kickback"],
    }


def build_close_grip_barbell_bench_press(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    _set_secondary_glow(mat, 0.36)

    build_olympic_bench_station(b, location=(0.0, 0.0, 0.0))

    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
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

    bar_ctrl = b["create_empty"]("CGBP_BarCtrl", (0.0, 0.22, 1.075))
    bar = build_olympic_barbell(b, "CloseGripBar", length=2.04, plate_x=0.68)
    bar.parent = bar_ctrl

    # Shoulder-width close grip (X = ±0.205) locked directly onto bar
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.205, 0.0, -0.022))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.205, 0.0, -0.022))

    # F1 = top lockout over mid-lower chest, F25 = soft lower-sternum touch with tightly tucked elbows
    b["keyframe_obj_loc"](bar_ctrl, 1,  (0.0, 0.21, 1.075))
    b["keyframe_obj_loc"](bar_ctrl, 13, (0.0, 0.16, 0.88))
    b["keyframe_obj_loc"](bar_ctrl, 25, (0.0, 0.12, 0.695))
    b["keyframe_obj_loc"](bar_ctrl, 37, (0.0, 0.16, 0.88))
    b["keyframe_obj_loc"](bar_ctrl, 49, (0.0, 0.21, 1.075))

    # Tight rib-hugging elbow track (~25 deg from torso)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.34, -0.25, 0.58))
        b["keyframe_obj_loc"](p, 13, (sx * 0.36, -0.32, 0.40))
        b["keyframe_obj_loc"](p, 25, (sx * 0.36, -0.36, 0.24))
        b["keyframe_obj_loc"](p, 37, (sx * 0.36, -0.32, 0.40))
        b["keyframe_obj_loc"](p, 49, (sx * 0.34, -0.25, 0.58))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.20, -1.10, 1.82), (0.0, 0.06, 0.68), lens=44.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["close-grip-barbell-bench-press"],
    }


def build_close_grip_smith_machine_bench_press(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    _set_secondary_glow(mat, 0.36)

    b["build_flat_bench"](location=(0.0, 0.0, 0.0))
    _, bar_ctrl = build_smith_machine_frame(b, location=(0.0, 0.0, 0.0), rail_y=0.17)

    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-4, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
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

    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.205, 0.0, -0.022))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.205, 0.0, -0.022))

    # Guided bar travels strictly vertically along Smith rails at Y = +0.17
    b["keyframe_obj_loc"](bar_ctrl, 1,  (0.0, 0.17, 1.075))
    b["keyframe_obj_loc"](bar_ctrl, 13, (0.0, 0.17, 0.885))
    b["keyframe_obj_loc"](bar_ctrl, 25, (0.0, 0.17, 0.695))
    b["keyframe_obj_loc"](bar_ctrl, 37, (0.0, 0.17, 0.885))
    b["keyframe_obj_loc"](bar_ctrl, 49, (0.0, 0.17, 1.075))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        b["keyframe_obj_loc"](p, 1,  (sx * 0.34, -0.25, 0.58))
        b["keyframe_obj_loc"](p, 13, (sx * 0.36, -0.32, 0.40))
        b["keyframe_obj_loc"](p, 25, (sx * 0.36, -0.36, 0.24))
        b["keyframe_obj_loc"](p, 37, (sx * 0.36, -0.32, 0.40))
        b["keyframe_obj_loc"](p, 49, (sx * 0.34, -0.25, 0.58))

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.50), (25, 1.15), (37, 1.55), (49, 2.20)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.42, -1.32, 1.84), (0.0, 0.06, 0.80), lens=42.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["close-grip-smith-machine-bench-press"],
    }


def build_seated_dip_machine_exercise(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("mid_chest", "front_delt"),
    )
    _set_secondary_glow(mat, 0.40)

    _, lever_ctrl = build_seated_dip_machine(b, location=(0.0, 0.0, 0.0), pivot_yz=(0.36, 0.64))

    arm.location = Vector((0.0, 0.02, -0.40))
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    b["set_pose_bone_rot"](arm, "spine_01", (1, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (1, 0, 0))

    ik["IK_Foot_L"].location = Vector((0.19, -0.44, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.19, -0.44, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.21, -0.94, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.21, -0.94, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.32, 0.85, 1.04))
    ik["Pole_Elbow_R"].location = Vector((-0.32, 0.85, 1.04))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Lock hands snugly onto neutral parallel lever handles
    ik["IK_Hand_L"].parent = lever_ctrl
    ik["IK_Hand_L"].location = Vector((0.28, -0.39, 0.015))
    ik["IK_Hand_R"].parent = lever_ctrl
    ik["IK_Hand_R"].location = Vector((-0.28, -0.39, 0.015))

    # F1 = elbows flexed ~98 deg near mid-rib height, F25 = full downward lockout (~170 deg) beside hips!
    b["keyframe_obj_rot"](lever_ctrl, 1,  (-22, 0, 0))
    b["keyframe_obj_rot"](lever_ctrl, 13, (-3, 0, 0))
    b["keyframe_obj_rot"](lever_ctrl, 25, (15, 0, 0))
    b["keyframe_obj_rot"](lever_ctrl, 37, (-3, 0, 0))
    b["keyframe_obj_rot"](lever_ctrl, 49, (-22, 0, 0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.55), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((2.14, 0.45, 1.38), (0.0, 0.12, 0.86), lens=46.0)
    return scene, {
        "hero_frame": 25,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [1, 25],
        "label": EXERCISE_LABELS["seated-dip-machine"],
    }


def build_diamond_push_up(res=640, samples=16, frame_end=48):
    b = _import_blender_modules()
    Vector = b["Vector"]
    Euler = b["Euler"]
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("triceps",),
        secondary_muscles=("mid_chest", "front_delt", "abs"),
    )
    _set_secondary_glow(mat, 0.36)

    build_exercise_mat(b, location=(0.0, -0.05, 0.0))

    def plank_arm_pose(alpha_deg):
        alpha = math.radians(alpha_deg)
        # Keep ankle rest point (0, -0.02, 0.074) anchored cleanly at world (0, +0.74, 0.125)
        y_loc = 0.74 - (-0.02 * math.sin(alpha) - 0.074 * math.cos(alpha))
        z_loc = 0.125 - (-0.02 * math.cos(alpha) + 0.074 * math.sin(alpha))
        return (0.0, y_loc, z_loc), (90.0 - alpha_deg, 0.0, 0.0)

    loc_top, rot_top = plank_arm_pose(19.0)
    arm.location = Vector(loc_top)
    arm.rotation_euler = Euler(tuple(math.radians(a) for a in rot_top), "XYZ")
    b["bpy"].context.view_layer.update()
    ik = b["setup_limb_ik"](arm, joints)

    # Neutral rigid plank spine & neck looking slightly ahead of diamond hands
    b["set_pose_bone_rot"](arm, "neck_01", (-18, 0, 0))

    # Feet anchored on tucked toes (dorsiflexed!) at rear of mat, knees locked straight
    ik["IK_Foot_L"].location = Vector((0.10, 0.74, 0.125))
    ik["IK_Foot_R"].location = Vector((-0.10, 0.74, 0.125))
    ik["Pole_Knee_L"].location = Vector((0.12, 0.20, -0.45))
    ik["Pole_Knee_R"].location = Vector((-0.12, 0.20, -0.45))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (-52, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (-52, 0, 0))

    # Narrow diamond hand base planted flat on mat directly beneath sternum
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    ik["IK_Hand_L"].location = Vector((0.068, -0.46, 0.042))
    ik["IK_Hand_R"].location = Vector((-0.068, -0.46, 0.042))
    # Elbows tucked tightly along ribcage pointing back & up
    ik["Pole_Elbow_L"].location = Vector((0.28, 0.25, 0.56))
    ik["Pole_Elbow_R"].location = Vector((-0.28, 0.25, 0.56))

    b["set_finger_grip"](arm, "l", 0.04)
    b["set_finger_grip"](arm, "r", 0.04)

    # Smooth rigid-plank pivot from high lockout (19.0 deg) down to bottom hover (7.5 deg)
    for f, ang in ((1, 19.0), (13, 13.25), (25, 7.5), (37, 13.25), (49, 19.0)):
        loc, rot = plank_arm_pose(ang)
        b["keyframe_obj_loc"](arm, f, loc)
        b["keyframe_obj_rot"](arm, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 2.20), (13, 1.55), (25, 1.15), (37, 1.60), (49, 2.20)])
    b["smooth_all_actions"]()

    # Low heroic 3/4 side-front angle framing ENTIRE body from head to tucked toes with generous margin
    b["setup_camera"]((2.32, -1.32, 0.90), (0.0, -0.14, 0.28), lens=40.0)
    return scene, {
        "hero_frame": 1,
        "qa_frames": [1, 13, 25, 37],
        "preflight_frames": [25, 1],
        "label": EXERCISE_LABELS["diamond-push-up"],
    }


TRICEPS_V2_BUILDERS = {
    "v-bar-cable-triceps-pushdown": build_v_bar_cable_triceps_pushdown,
    "reverse-grip-cable-triceps-pushdown": build_reverse_grip_cable_triceps_pushdown,
    "single-arm-cable-triceps-pushdown": build_single_arm_cable_triceps_pushdown,
    "single-arm-dumbbell-overhead-triceps-extension": build_single_arm_dumbbell_overhead_triceps_extension,
    "single-arm-cable-overhead-triceps-extension": build_single_arm_cable_overhead_triceps_extension,
    "ez-bar-overhead-triceps-extension": build_ez_bar_overhead_triceps_extension,
    "incline-ez-bar-skull-crusher": build_incline_ez_bar_skull_crusher,
    "cable-triceps-kickback": build_cable_triceps_kickback,
    "close-grip-barbell-bench-press": build_close_grip_barbell_bench_press,
    "close-grip-smith-machine-bench-press": build_close_grip_smith_machine_bench_press,
    "seated-dip-machine": build_seated_dip_machine_exercise,
    "diamond-push-up": build_diamond_push_up,
}


# =============================================================================
# SHEET BUILDERS (2-FRAME PREFLIGHT & 4-FRAME FINAL QA), WEBP & VERIFICATION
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


def build_preflight_sheet(pairs, output_path, header_title, header_sub, panel_size=260):
    """2-panel-per-exercise preflight QA sheet (3 columns x 4 rows)."""
    from PIL import Image, ImageDraw

    cols = 3
    rows = math.ceil(len(pairs) / cols)
    pad = 14
    gap = 6
    cpad = 8
    chdr = 26
    card_w = cpad * 2 + panel_size * 2 + gap
    card_h = chdr + panel_size + cpad + 18
    header_h = 64

    total_w = pad + cols * (card_w + pad)
    total_h = header_h + rows * (card_h + pad) + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)
    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(12, bold=True)
    f_tag = _load_font(10, bold=True)

    draw.rectangle([pad, 15, pad + 5, 48], fill=(0, 229, 255))
    draw.text((pad + 16, 14), header_title, fill=(242, 246, 255), font=f_title)
    draw.text((pad + 16, 40), header_sub, fill=(130, 148, 175), font=f_sub)

    for idx, (ex_id, label, start_p, peak_p) in enumerate(pairs):
        r = idx // cols
        c = idx % cols
        cx = pad + c * (card_w + pad)
        cy = header_h + r * (card_h + pad)
        draw.rounded_rectangle([cx, cy, cx + card_w, cy + card_h], radius=8, fill=(15, 19, 27), outline=(38, 48, 66), width=1)
        draw.text((cx + cpad, cy + 6), f"{idx + 1:02d}. {label}", fill=(240, 245, 255), font=f_card)
        for p_idx, (img_path, tag) in enumerate(((start_p, "STRETCH / START"), (peak_p, "PEAK CONTRACTION"))):
            px = cx + cpad + p_idx * (panel_size + gap)
            py = cy + chdr
            img = Image.open(img_path).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            canvas.paste(img, (px, py))
            draw.rectangle([px, py, px + panel_size, py + panel_size], outline=(42, 54, 74), width=1)
            draw.text((px + 3, py + panel_size + 3), tag, fill=(0, 229, 255) if p_idx == 1 else (140, 162, 194), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"PREFLIGHT_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def build_4frame_qa_sheet(entries, output_path, header_title, header_sub, panel_size=220):
    """4-keyframes-per-exercise final QA sheet (2 columns x 6 rows = 48 panels)."""
    from PIL import Image, ImageDraw

    cols = 2
    rows = math.ceil(len(entries) / cols)
    pad = 16
    gap = 6
    cpad = 10
    chdr = 28
    card_w = cpad * 2 + panel_size * 4 + gap * 3
    card_h = chdr + panel_size + cpad + 18
    header_h = 68

    total_w = pad + cols * (card_w + pad)
    total_h = header_h + rows * (card_h + pad) + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)
    f_title = _load_font(24, bold=True)
    f_sub = _load_font(13, bold=False)
    f_card = _load_font(13, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([pad, 16, pad + 5, 52], fill=(0, 229, 255))
    draw.text((pad + 16, 15), header_title, fill=(242, 246, 255), font=f_title)
    draw.text((pad + 16, 43), header_sub, fill=(130, 148, 175), font=f_sub)

    for idx, (ex_id, label, hero_f, frame_items) in enumerate(entries):
        r = idx // cols
        c = idx % cols
        cx = pad + c * (card_w + pad)
        cy = header_h + r * (card_h + pad)
        draw.rounded_rectangle([cx, cy, cx + card_w, cy + card_h], radius=10, fill=(15, 19, 27), outline=(38, 48, 66), width=1)
        draw.text((cx + cpad, cy + 7), f"{idx + 1:02d}. {label}", fill=(240, 245, 255), font=f_card)

        for p_idx, (fnum, img_path) in enumerate(frame_items):
            px = cx + cpad + p_idx * (panel_size + gap)
            py = cy + chdr
            img = Image.open(img_path).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            canvas.paste(img, (px, py))
            is_hero = (fnum == hero_f)
            draw.rectangle([px, py, px + panel_size, py + panel_size], outline=(0, 229, 255) if is_hero else (42, 54, 74), width=2 if is_hero else 1)
            tag = f"F{fnum:02d} • PEAK HERO" if is_hero else f"FRAME {fnum:02d}"
            draw.text((px + 4, py + panel_size + 4), tag, fill=(0, 229, 255) if is_hero else (140, 162, 194), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"FINAL_QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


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
            "-show_entries", "stream=codec_name,profile,pix_fmt,width,height,nb_frames,r_frame_rate",
            "-of", "json", path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_ms = int(round(float(info["format"]["duration"]) * 1000))
    return {
        "codec_name": stream.get("codec_name"),
        "profile": stream.get("profile"),
        "pix_fmt": stream.get("pix_fmt"),
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "r_frame_rate": stream.get("r_frame_rate"),
        "durationMs": dur_ms,
    }


def run_preflight(only_ids, res, samples, output_path):
    import bpy
    pre_dir = "/tmp/preflight_triceps_v2_frames"
    os.makedirs(pre_dir, exist_ok=True)
    ids = only_ids if only_ids else ALL_TRICEPS_V2_IDS

    t_all = time.time()
    for ex_id in ids:
        t0 = time.time()
        scene, meta = TRICEPS_V2_BUILDERS[ex_id](res=res, samples=samples, frame_end=48)
        f_start, f_peak = meta["preflight_frames"]
        p_start = os.path.join(pre_dir, f"{ex_id}_start.png")
        p_peak = os.path.join(pre_dir, f"{ex_id}_peak.png")
        for fnum, fpath in ((f_start, p_start), (f_peak, p_peak)):
            scene.frame_set(fnum)
            scene.render.filepath = fpath
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_OK {ex_id} (frames {f_start},{f_peak}) in {time.time() - t0:.2f}s", flush=True)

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
    pre_dir = "/tmp/preflight_triceps_v2_frames"
    pairs = []
    for ex_id in ALL_TRICEPS_V2_IDS:
        p_start = os.path.join(pre_dir, f"{ex_id}_start.png")
        p_peak = os.path.join(pre_dir, f"{ex_id}_peak.png")
        if os.path.exists(p_start) and os.path.exists(p_peak):
            pairs.append((ex_id, EXERCISE_LABELS[ex_id], p_start, p_peak))
    build_preflight_sheet(
        pairs,
        output_path,
        "TRICEPS V2 SLICE  •  PRE-FLIGHT VISUAL QA (12 EXERCISES)",
        f"Blender 4.2.23 LTS  |  {res}x{res} @ {samples} samples  |  Start/Stretch + Peak Contraction",
        panel_size=260,
    )


def run_render_one(ex_id, res, samples, frames):
    import bpy
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)

    seq_dir = f"/tmp/render_seq_v2_{ex_id}"
    if os.path.exists(seq_dir):
        shutil.rmtree(seq_dir)
    os.makedirs(seq_dir, exist_ok=True)

    t0 = time.time()
    scene, meta = TRICEPS_V2_BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.filepath = os.path.join(seq_dir, "frame_")
    bpy.ops.render.render(animation=True)
    dt_render = time.time() - t0

    for fnum in meta["qa_frames"]:
        src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
        shutil.copy2(src, os.path.join(QA_FRAMES_DIR, f"{ex_id}_f{fnum:02d}.png"))

    hero_frame = meta["hero_frame"]
    hero_src = os.path.join(seq_dir, f"frame_{hero_frame:04d}.png")
    thumb_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
    save_webp_thumb(hero_src, thumb_dst, size=res, quality=82)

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
    from PIL import Image
    os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
    os.makedirs(MEDIA_QA_DIR, exist_ok=True)
    os.makedirs(QA_FRAMES_DIR, exist_ok=True)
    os.makedirs(SLICE_DIR, exist_ok=True)

    # 1. Build 4-keyframes-per-exercise final QA sheet for all 12 v2 triceps exercises
    qa_entries = []
    for ex_id in ALL_TRICEPS_V2_IDS:
        frame_items = []
        for fnum in (1, 13, 25, 37):
            fpath = os.path.join(QA_FRAMES_DIR, f"{ex_id}_f{fnum:02d}.png")
            if not os.path.exists(fpath):
                # Fallback: extract directly from MP4 if needed
                mp4_p = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
                subprocess.run(
                    ["ffmpeg", "-y", "-i", mp4_p, "-vf", f"select=eq(n\\,{fnum - 1})", "-vframes", "1", fpath],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            frame_items.append((fnum, fpath))
        qa_entries.append((ex_id, EXERCISE_LABELS[ex_id], HERO_FRAMES[ex_id], frame_items))

    qa_sheet_path = os.path.join(MEDIA_QA_DIR, "sheet_triceps_v2.png")
    build_4frame_qa_sheet(
        qa_entries,
        qa_sheet_path,
        "OBSIDIAN FIT  •  TRICEPS V2 FINAL QA SHEET (12/12 • 4 KEYFRAMES EACH)",
        "640x640  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + Intel OIDN + FOG_GLOW Bloom",
        panel_size=220,
    )

    # 2. Verify all 12 MP4s (ffprobe + ffmpeg decode check) & WebPs and emit triceps_v2_manifest.json
    manifest = []
    for ex_id in ALL_TRICEPS_V2_IDS:
        mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        if not os.path.exists(mp4_path) or not os.path.exists(thumb_path):
            raise FileNotFoundError(f"Missing output for {ex_id}")

        info = probe_mp4(mp4_path)
        assert info["codec_name"] == "h264", f"Bad codec for {ex_id}: {info}"
        assert info["pix_fmt"] == "yuv420p", f"Bad pix_fmt for {ex_id}: {info}"
        assert info["width"] == 640 and info["height"] == 640, f"Bad dims for {ex_id}: {info}"
        assert info["nb_frames"] == 48 and info["durationMs"] == 2000, f"Bad timing for {ex_id}: {info}"

        # Full stream decode check with ffmpeg -v error -i <mp4> -f null -
        dec = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", mp4_path, "-f", "null", "-"],
            capture_output=True, text=True, check=True,
        )
        assert dec.stderr.strip() == "", f"ffmpeg decode errors on {ex_id}: {dec.stderr}"

        im = Image.open(thumb_path)
        assert im.format == "WEBP" and im.size == (640, 640), f"Bad WebP for {ex_id}: {im.format} {im.size}"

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

    manifest_path = os.path.join(SLICE_DIR, "triceps_v2_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"MANIFEST_V2_SAVED {manifest_path} ({len(manifest)} entries, all ffprobe+ffmpeg+webp verified)")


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
    p.add_argument("--output", default="/tmp/preflight_triceps_v2.png")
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
        if not args.exercise or args.exercise not in TRICEPS_V2_BUILDERS:
            raise ValueError(f"Unknown --exercise: {args.exercise}")
        run_render_one(args.exercise, res=args.res, samples=args.samples, frames=args.frames)
    elif args.mode == "finalize":
        run_finalize()


if __name__ == "__main__":
    main()
