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
MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
MANIFEST_PATH = os.path.join(BLENDER_DIR, "slices", "biceps_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_biceps.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_biceps.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "standing-dumbbell-bicep-curl",
    "dumbbell-hammer-curl",
    "incline-dumbbell-curl",
    "dumbbell-concentration-curl",
    "cable-straight-bar-bicep-curl",
    "cable-rope-hammer-curl",
    "machine-preacher-curl",
    "ez-bar-preacher-curl",
    "standing-ez-bar-curl",
    "single-arm-cable-curl",
]

EXERCISE_LABELS = {
    "standing-dumbbell-bicep-curl": "STANDING ALT. DUMBBELL CURL",
    "dumbbell-hammer-curl": "DUMBBELL HAMMER CURL",
    "incline-dumbbell-curl": "INCLINE DUMBBELL CURL",
    "dumbbell-concentration-curl": "DUMBBELL CONCENTRATION CURL",
    "cable-straight-bar-bicep-curl": "CABLE STRAIGHT-BAR CURL",
    "cable-rope-hammer-curl": "CABLE ROPE HAMMER CURL",
    "machine-preacher-curl": "MACHINE PREACHER CURL",
    "ez-bar-preacher-curl": "EZ-BAR PREACHER CURL",
    "standing-ez-bar-curl": "STANDING EZ-BAR CURL",
    "single-arm-cable-curl": "SINGLE-ARM CABLE CURL",
}


# ==============================================================================
# BLENDER-SIDE CODE (only executed inside Blender)
# ==============================================================================
def _init_blender_imports():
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


def _set_secondary_glow(mat, val):
    node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if node:
        node.outputs[0].default_value = val


def _attach_prop(prop, target_obj, offset=(0, 0, 0), rot_deg=(0, 0, 0)):
    from mathutils import Vector, Euler
    prop.parent = target_obj
    prop.location = Vector(offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")


def _bone_world_head(arm, bname):
    return arm.matrix_world @ arm.pose.bones[bname].head


def _bone_world_tail(arm, bname):
    return arm.matrix_world @ arm.pose.bones[bname].tail


def _set_hand_twist(arm, side, twist_deg, pitch_deg=0.0, roll_deg=0.0):
    b = _init_blender_imports()
    b["set_pose_bone_rot"](arm, f"hand_{side}", (pitch_deg, twist_deg, roll_deg))


def _keyframe_hand_rot(arm, side, frame, euler_deg):
    b = _init_blender_imports()
    b["keyframe_pose_bone_rot"](arm, f"hand_{side}", frame, euler_deg)


# ------------------------------------------------------------------------------
# CUSTOM BICEPS EQUIPMENT PROPS
# ------------------------------------------------------------------------------

def build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=45.0):
    """Commercial 45-deg adjustable incline weight bench facing -Y (athlete reclines toward +Y)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    root = bpy.data.objects.new("InclineBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy steel main base spine & T-stabilizers
    box("IB_BaseSpine", (0.0, 0.14, 0.036), (0.075, 1.18, 0.064), mats["steel"], bevel_width=0.006, parent=root)
    box("IB_FrontFoot", (0.0, -0.42, 0.032), (0.48, 0.072, 0.056), mats["steel"], bevel_width=0.006, parent=root)
    box("IB_RearFoot", (0.0, 0.70, 0.032), (0.56, 0.072, 0.056), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        box(f"IB_CapF_{sx}", (sx * 0.24, -0.42, 0.026), (0.05, 0.084, 0.052), mats["rubber"], bevel_width=0.008, parent=root)
        box(f"IB_CapR_{sx}", (sx * 0.28, 0.70, 0.026), (0.05, 0.084, 0.052), mats["rubber"], bevel_width=0.008, parent=root)

    # Upright support post under hinge (Y = -0.02, Z up to 0.42)
    box("IB_MidPost", (0.0, -0.06, 0.22), (0.072, 0.072, 0.36), mats["steel"], bevel_width=0.006, parent=root)
    box("IB_FrontPost", (0.0, -0.34, 0.24), (0.064, 0.064, 0.39), mats["steel"], bevel_width=0.006, parent=root)

    # Seat pad (angled slightly backward by 12 deg so hips sit naturally)
    seat_angle = math.radians(12.0)
    box("IB_SeatPad", (0.0, -0.22, 0.435), (0.30, 0.36, 0.065), mats["leather"],
        bevel_width=0.018, segments=4, rot=(seat_angle, 0, 0), parent=root)
    box("IB_SeatPlate", (0.0, -0.22, 0.398), (0.14, 0.30, 0.022), mats["steel"],
        bevel_width=0.004, rot=(seat_angle, 0, 0), parent=root)

    # Backrest pad (45 deg incline toward +Y, narrow 0.25m width so arms hang freely behind torso!)
    rad = math.radians(backrest_deg)
    hinge_y, hinge_z = -0.02, 0.445
    pad_len = 0.86
    cx = 0.0
    cy = hinge_y + math.cos(rad) * (pad_len * 0.5)
    cz = hinge_z + math.sin(rad) * (pad_len * 0.5)
    # Local Y aligns along backrest when rotated by +rad around X
    box("IB_BackPad", (cx, cy, cz), (0.25, pad_len, 0.065), mats["leather"],
        bevel_width=0.018, segments=4, rot=(rad, 0, 0), parent=root)
    # Under-pad steel spine & ladder adjustment strut
    box("IB_BackSpine", (cx, cy + 0.030, cz - 0.030), (0.065, pad_len * 0.88, 0.045), mats["steel"],
        bevel_width=0.005, rot=(rad, 0, 0), parent=root)

    # Chrome ladder rack on base spine + angled diagonal brace holding backrest
    box("IB_LadderRail", (0.0, 0.36, 0.088), (0.055, 0.56, 0.048), mats["chrome"], bevel_width=0.004, parent=root)
    # Brace from (0, 0.46, 0.09) to backrest spine midpoint (0, cy+0.03, cz-0.03)
    p0 = Vector((0.0, 0.48, 0.095))
    p1 = Vector((0.0, hinge_y + math.cos(rad) * 0.48 + 0.03, hinge_z + math.sin(rad) * 0.48 - 0.03))
    mid = (p0 + p1) * 0.5
    diff = p1 - p0
    brace_len = diff.length
    brace_angle = math.atan2(diff.y, diff.z)
    box("IB_Brace", tuple(mid), (0.048, 0.048, brace_len), mats["steel"],
        bevel_width=0.005, rot=(-brace_angle, 0, 0), parent=root)
    cyl("IB_HingePin", (0.0, hinge_y, hinge_z - 0.02), 0.016, 0.14, mats["chrome"],
        verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    return root


def build_low_cable_tower(location=(0.0, -0.92, 0.0), rot_z=0.0):
    """Commercial cable column with weight stack + low swivel pulley exit (Z=0.16m)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    root = bpy.data.objects.new("LowCableTowerRoot", None)
    root.location = Vector(location)
    root.rotation_euler = (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    # Base frame
    box("LCT_Base", (0.0, -0.06, 0.030), (0.64, 0.56, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    # Twin main uprights & guide rods
    for sx in (-1, 1):
        box(f"LCT_Post_{sx}", (sx * 0.24, -0.10, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        cyl(f"LCT_Rod_{sx}", (sx * 0.11, -0.12, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    # Top header & decorative top pulley
    box("LCT_TopBar", (0.0, -0.10, 2.20), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    # Center front adjustable trolley rail (commercial functional trainer column!)
    box("LCT_FrontColumn", (0.0, 0.10, 1.10), (0.062, 0.062, 2.12), mats["chrome"], bevel_width=0.005, parent=root)
    box("LCT_TopTie", (0.0, 0.00, 2.16), (0.076, 0.26, 0.068), mats["steel"], bevel_width=0.006, parent=root)

    # Low pulley carriage & swivel bracket (protruding toward +Y in local space)
    box("LCT_Carriage", (0.0, 0.12, 0.18), (0.095, 0.12, 0.14), mats["steel"], bevel_width=0.006, parent=root)
    box("LCT_PulleyFork", (0.0, 0.21, 0.16), (0.048, 0.12, 0.072), mats["steel"], bevel_width=0.005, parent=root)
    cyl("LCT_LowPulleyWheel", (0.0, 0.24, 0.16), 0.048, 0.020, mats["chrome"],
        verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    cyl("LCT_CarriagePin", (0.06, 0.12, 0.18), 0.011, 0.042, mats["accent"],
        verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Weight stack plates (12 plates + cyan selector pin)
    for i in range(12):
        pz = 0.16 + i * 0.055
        box(f"LCT_Plate_{i}", (0.0, -0.12, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    cyl("LCT_Pin", (0.0, -0.055, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
        verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Static vertical guide cable inside column
    cyl("LCT_GuideCable", (0.0, 0.16, 1.15), 0.004, 1.98, mats["cable"], verts=12, bevel_width=0.0, parent=root)

    # World-space low pulley anchor Empty (local +Y = 0.27, Z = 0.16)
    bpy.context.view_layer.update()
    local_exit = Vector((0.0, 0.27, 0.16))
    world_exit = root.matrix_world @ local_exit
    pulley_anchor = bpy.data.objects.new("LCT_PulleyAnchor", None)
    pulley_anchor.location = world_exit
    bpy.context.scene.collection.objects.link(pulley_anchor)

    return root, pulley_anchor


def build_straight_curl_bar(bar_ctrl, pulley_anchor):
    """Short commercial chrome straight curl bar with center swivel eye & dynamic steel cable."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    seg = b["create_dynamic_segment"]
    create_empty = b["create_empty"]

    # Main chrome bar along X (0.58m wide)
    cyl("SCB_Shaft", (0.0, 0.0, 0.0), 0.0145, 0.58, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    # Rubber knurled grips around ±0.20m
    for sx in (-1, 1):
        cyl(f"SCB_Grip_{sx}", (sx * 0.20, 0.0, 0.0), 0.0185, 0.145, mats["rubber"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        cyl(f"SCB_EndCap_{sx}", (sx * 0.295, 0.0, 0.0), 0.022, 0.016, mats["rubber"],
            verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
    # Center swivel shackle protruding slightly toward -Y (pulley direction)
    cyl("SCB_CenterCollar", (0.0, 0.0, 0.0), 0.021, 0.036, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
    cyl("SCB_Eye", (0.0, -0.028, 0.0), 0.013, 0.042, mats["chrome"],
        verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=bar_ctrl)

    eye_anchor = create_empty("SCB_EyeAnchor", (0.0, -0.042, 0.0), parent=bar_ctrl)
    seg("SCB_Cable", pulley_anchor, eye_anchor, 0.0045, mats["cable"])
    return bar_ctrl


def build_low_cable_rope_rig(pulley_anchor, knot_ctrl, hand_l_grip, hand_r_grip):
    """Dual-end braided rope attachment for low cable hammer curls."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    seg = b["create_dynamic_segment"]

    seg("LowRope_Cable", pulley_anchor, knot_ctrl, 0.0045, mats["cable"])
    cyl("LowRope_Hub", (0.0, 0.0, 0.0), 0.018, 0.052, mats["chrome"],
        verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=knot_ctrl)

    seg("LowRope_TailL", knot_ctrl, hand_l_grip, 0.0155, mats["rope"])
    seg("LowRope_TailR", knot_ctrl, hand_r_grip, 0.0155, mats["rope"])

    for side, grip in (("L", hand_l_grip), ("R", hand_r_grip)):
        cyl(f"LowRope_Stopper_{side}", (0.0, 0.0, 0.045), 0.025, 0.038, mats["rubber"],
            verts=24, bevel_width=0.006, parent=grip)


def build_d_handle(handle_ctrl, pulley_anchor, eye_local=(0.0, 0.095, -0.02)):
    """Single-arm commercial cable D-handle / stirrup with dynamic steel cable."""
    b = _init_blender_imports()
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]
    seg = b["create_dynamic_segment"]
    create_empty = b["create_empty"]

    # Grip tube along local X (0.125m wide)
    cyl("DH_GripCore", (0.0, 0.0, 0.0), 0.014, 0.135, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=handle_ctrl)
    cyl("DH_GripSleeve", (0.0, 0.0, 0.0), 0.018, 0.110, mats["rubber"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=handle_ctrl)

    eye_anchor = create_empty("DH_EyeAnchor", eye_local, parent=handle_ctrl)
    end_l = create_empty("DH_EndL", (0.062, 0.0, 0.0), parent=handle_ctrl)
    end_r = create_empty("DH_EndR", (-0.062, 0.0, 0.0), parent=handle_ctrl)

    # Stirrup straps connecting grip ends to D-ring eyelet
    seg("DH_StrapL", end_l, eye_anchor, 0.007, mats["rope"])
    seg("DH_StrapR", end_r, eye_anchor, 0.007, mats["rope"])
    cyl("DH_Ring", (0.0, 0.0, 0.0), 0.015, 0.022, mats["chrome"],
        verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=eye_anchor)

    # Dynamic steel cable from pulley anchor to D-handle eyelet
    seg("DH_Cable", pulley_anchor, eye_anchor, 0.0045, mats["cable"])
    return handle_ctrl


def build_ez_curl_bar(bar_ctrl, with_plates=True, grip_x=0.19):
    """Authentic cambered W-shaped EZ-curl barbell with beveled rubber plates & chrome collars."""
    b = _init_blender_imports()
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    cyl = b["_add_cyl"]

    # Helper to place a chrome cylinder segment connecting local points p0 -> p1
    def add_bar_seg(name, p0, p1, radius=0.0145, mat=None):
        v0, v1 = Vector(p0), Vector(p1)
        mid = (v0 + v1) * 0.5
        d = v1 - v0
        length = d.length
        quat = d.normalized().to_track_quat("Z", "Y")
        cyl(name, tuple(mid), radius, length + 0.010, mat or mats["chrome"],
            verts=24, rot=quat.to_euler(), bevel_width=0.002, parent=bar_ctrl)

    # W-shaped cambered profile in X-Z plane (symmetrical across X=0)
    # Center V-peak at (0, 0, +0.022), inner angled grip from x=0.055..0.245, outer rise 0.245..0.34, sleeves 0.34..0.60
    for sx in (-1, 1):
        p_center = (0.0, 0.0, 0.020)
        p_in = (sx * 0.065, 0.0, 0.026)
        p_mid = (sx * 0.255, 0.0, -0.024)
        p_out = (sx * 0.345, 0.0, 0.005)
        p_sleeve_end = (sx * 0.60, 0.0, 0.005)

        add_bar_seg(f"EZ_Center_{sx}", p_center, p_in, 0.0145)
        add_bar_seg(f"EZ_InnerGrip_{sx}", p_in, p_mid, 0.0155)
        # Subtle knurled dark steel grip band along inner angled grip
        g0 = Vector(p_in).lerp(Vector(p_mid), 0.18)
        g1 = Vector(p_in).lerp(Vector(p_mid), 0.85)
        add_bar_seg(f"EZ_Knurl_{sx}", tuple(g0), tuple(g1), 0.0172, mats["steel"])
        add_bar_seg(f"EZ_OuterBend_{sx}", p_mid, p_out, 0.0145)
        add_bar_seg(f"EZ_Sleeve_{sx}", p_out, p_sleeve_end, 0.024, mats["chrome"])

        # Inner flange collar
        cyl(f"EZ_Flange_{sx}", (sx * 0.365, 0.0, 0.005), 0.036, 0.022, mats["chrome"],
            verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

        if with_plates:
            # Sleek matte obsidian rubber weight plates (10kg + 5kg) with subtle cyan ring accent
            cyl(f"EZ_Plate1_{sx}", (sx * 0.415, 0.0, 0.005), 0.150, 0.038, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=bar_ctrl)
            cyl(f"EZ_Plate1Hub_{sx}", (sx * 0.415, 0.0, 0.005), 0.048, 0.042, mats["steel"],
                verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            cyl(f"EZ_Plate2_{sx}", (sx * 0.460, 0.0, 0.005), 0.122, 0.032, mats["rubber"],
                verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.007, parent=bar_ctrl)
            # Outer chrome locking collar
            cyl(f"EZ_Collar_{sx}", (sx * 0.500, 0.0, 0.005), 0.034, 0.032, mats["chrome"],
                verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

    return bar_ctrl


def build_preacher_bench(location=(0.0, 0.0, 0.0)):
    """Standalone commercial preacher curl bench with 45-deg arm pad and front J-cup bar catches."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]

    root = bpy.data.objects.new("PreacherBenchRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy H-frame steel base (seat at Y=+0.18, pad at Y=-0.28, bar catch at Y=-0.52)
    box("PB_BaseSpine", (0.0, -0.14, 0.032), (0.085, 1.06, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    box("PB_RearFoot", (0.0, 0.36, 0.032), (0.64, 0.075, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    box("PB_FrontFoot", (0.0, -0.62, 0.032), (0.68, 0.075, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    for sx in (-1, 1):
        box(f"PB_CapR_{sx}", (sx * 0.32, 0.36, 0.026), (0.05, 0.088, 0.052), mats["rubber"], bevel_width=0.008, parent=root)
        box(f"PB_CapF_{sx}", (sx * 0.34, -0.62, 0.026), (0.05, 0.088, 0.052), mats["rubber"], bevel_width=0.008, parent=root)

    # Seat support post & contoured leather seat pad (top at Z = 0.48m)
    box("PB_SeatPost", (0.0, 0.20, 0.24), (0.072, 0.072, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    box("PB_SeatPad", (0.0, 0.18, 0.448), (0.34, 0.34, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Angled front upright supporting the 45-deg preacher pad
    box("PB_PadPost", (0.0, -0.24, 0.42), (0.078, 0.078, 0.78), mats["steel"], bevel_width=0.007, parent=root)
    # 45-deg wide preacher arm pad sloping downward & forward (-Y, -Z) away from athlete's chest!
    # Rotating by -45 deg around X maps local +Z normal -> (0, -0.707, +0.707) (up & forward)
    # and local -Y -> (0, -0.707, -0.707) (down & forward)!
    # Center at (0, -0.22, 0.83) -> top edge at (0, -0.07, 0.98) right under armpits, bottom at (0, -0.37, 0.68)
    pad_angle = -math.radians(45.0)
    box("PB_ArmPad", (0.0, -0.22, 0.83), (0.58, 0.44, 0.068), mats["leather"],
        bevel_width=0.020, segments=4, rot=(pad_angle, 0, 0), parent=root)
    box("PB_ArmBacking", (0.0, -0.195, 0.805), (0.52, 0.38, 0.024), mats["steel"],
        bevel_width=0.005, rot=(pad_angle, 0, 0), parent=root)

    # Front twin chrome J-cup bar catch racks (offset at X=±0.26, Y=-0.52, Z=0.58)
    box("PB_CatchCross", (0.0, -0.52, 0.50), (0.56, 0.060, 0.060), mats["steel"], bevel_width=0.006, parent=root)
    box("PB_CatchPost", (0.0, -0.52, 0.27), (0.068, 0.068, 0.46), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        box(f"PB_JCup_{sx}", (sx * 0.25, -0.54, 0.56), (0.036, 0.088, 0.065), mats["chrome"], bevel_width=0.005, parent=root)
        box(f"PB_JLip_{sx}", (sx * 0.25, -0.58, 0.59), (0.036, 0.022, 0.055), mats["rubber"], bevel_width=0.004, parent=root)

    return root


def build_preacher_curl_machine(location=(0.0, 0.0, 0.0), pivot_world=(0.0, -0.25, 0.86), arm_radius=0.265):
    """Selectorized seated preacher curl machine with animated pivoting cam, lever arm, and side weight stack."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    mats = b["get_gym_materials"]()
    box = b["_add_beveled_box"]
    cyl = b["_add_cyl"]
    create_empty = b["create_empty"]

    root = bpy.data.objects.new("PreacherMachineRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Main obsidian steel base frame
    box("PM_BaseSpine", (0.0, -0.14, 0.032), (0.095, 1.12, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    box("PM_RearFoot", (0.0, 0.38, 0.032), (0.64, 0.075, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    box("PM_FrontFoot", (0.0, -0.66, 0.032), (0.72, 0.075, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    # Cross-runner connecting to side weight stack tower on +X (athlete's left, out of front-right camera's way!)
    box("PM_StackRunner", (0.42, -0.34, 0.032), (0.78, 0.085, 0.064), mats["steel"], bevel_width=0.007, parent=root)

    # Adjustable seat post & leather seat pad (top at Z=0.48m)
    box("PM_SeatPost", (0.0, 0.20, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    box("PM_SeatPad", (0.0, 0.18, 0.448), (0.34, 0.34, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # 45-deg preacher arm pad (sloping down-and-forward away from chest: -45 deg around X!)
    pad_angle = -math.radians(45.0)
    box("PM_PadPost", (0.0, -0.24, 0.42), (0.080, 0.080, 0.78), mats["steel"], bevel_width=0.007, parent=root)
    box("PM_ArmPad", (0.0, -0.22, 0.83), (0.58, 0.44, 0.068), mats["leather"],
        bevel_width=0.020, segments=4, rot=(pad_angle, 0, 0), parent=root)
    box("PM_ArmBacking", (0.0, -0.195, 0.805), (0.52, 0.38, 0.024), mats["steel"],
        bevel_width=0.005, rot=(pad_angle, 0, 0), parent=root)

    # Pivot bearing housing & chrome cam wheel on +X side aligned with elbow pivot axis
    px, py, pz = pivot_world
    box("PM_PivotUpright", (0.36, py, pz * 0.5), (0.068, 0.076, pz), mats["steel"], bevel_width=0.006, parent=root)
    cyl("PM_PivotHousing", (0.34, py, pz), 0.055, 0.095, mats["steel"],
        verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.005, parent=root)
    cyl("PM_CamWheel", (0.41, py, pz), 0.115, 0.028, mats["chrome"],
        verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
    cyl("PM_PivotCap", (0.43, py, pz), 0.032, 0.022, mats["accent"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Selectorized weight stack tower on +X side (X = +0.76, Y = -0.34)
    sx_t, sy_t = 0.76, -0.34
    for dy in (-0.22, 0.22):
        box(f"PM_TowerPost_{dy:.2f}", (sx_t, sy_t + dy, 0.78), (0.064, 0.064, 1.50), mats["steel"], bevel_width=0.006, parent=root)
    box("PM_TowerTop", (sx_t, sy_t, 1.54), (0.14, 0.52, 0.072), mats["steel"], bevel_width=0.007, parent=root)
    for dy in (-0.11, 0.11):
        cyl(f"PM_GuideRod_{dy:.2f}", (sx_t, sy_t + dy, 0.76), 0.010, 1.44, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    for i in range(11):
        box(f"PM_Plate_{i}", (sx_t, sy_t, 0.16 + i * 0.055), (0.11, 0.34, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    cyl("PM_Pin", (sx_t - 0.065, sy_t, 0.16 + 5 * 0.055), 0.011, 0.045, mats["accent"],
        verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    # Clean steel strut + guide pulley routing cable from cam wheel into weight stack tower
    box("PM_CamTieBar", (0.56, py, pz - 0.18), (0.40, 0.055, 0.055), mats["steel"], bevel_width=0.005, parent=root)
    cyl("PM_StackPulley", (sx_t - 0.06, sy_t, pz + 0.06), 0.042, 0.018, mats["chrome"],
        verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)
    seg_p0 = create_empty("PM_CableA", (0.41, py, pz + 0.105), parent=root)
    seg_p1 = create_empty("PM_CableB", (sx_t - 0.06, sy_t, pz + 0.095), parent=root)
    b["create_dynamic_segment"]("PM_StackCable", seg_p0, seg_p1, 0.0045, mats["cable"])

    # Animated pivoting lever arm rooted right at pivot_world!
    # Local -Y points forward toward the handle bar at distance arm_radius.
    # Rotating pivot_ctrl around local X rotates handle bar smoothly in the Y-Z plane!
    # Positive X rotation moves -Y toward -Z (down); Negative X rotation moves -Y toward +Z (up)!
    pivot_ctrl = create_empty("PM_LeverPivot", pivot_world)
    # Side boom arm on +X = +0.34 extending forward from (0.34, 0, 0) to (0.34, -arm_radius, 0)
    box("PM_LeverSideArm", (0.34, -arm_radius * 0.5, 0.0), (0.042, arm_radius + 0.04, 0.048), mats["steel"],
        bevel_width=0.005, parent=pivot_ctrl)
    # Crossbar connecting side boom to dual ergonomic curl handles at Y = -arm_radius
    cyl("PM_HandleCross", (0.04, -arm_radius, 0.0), 0.017, 0.62, mats["chrome"],
        verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=pivot_ctrl)
    # Angled rubber-gripped handles for left (+X) & right (-X) hands
    for sx in (-1, 1):
        cyl(f"PM_Grip_{sx}", (sx * 0.19, -arm_radius, 0.0), 0.020, 0.15, mats["rubber"],
            verts=24, rot=(0, math.pi / 2 + sx * math.radians(12), 0), bevel_width=0.004, parent=pivot_ctrl)

    handle_l = create_empty("PM_Handle_L", (0.19, -arm_radius, 0.0), parent=pivot_ctrl)
    handle_r = create_empty("PM_Handle_R", (-0.19, -arm_radius, 0.0), parent=pivot_ctrl)
    return root, pivot_ctrl, handle_l, handle_r


# ------------------------------------------------------------------------------
# HELPER: STANDARD STANDING ATHLETE SETUP
# ------------------------------------------------------------------------------
def _setup_standing_mannequin(primary=("biceps",), secondary=("forearms",), sec_glow=0.45,
                              loc=(0.0, 0.0, -0.025), rot_z=0.0, staggered=False):
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    Euler = b["Euler"]

    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=primary,
        secondary_muscles=secondary,
    )
    _set_secondary_glow(mat, sec_glow)

    arm.location = Vector(loc)
    arm.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Tall athletic posture (chest up, soft knees, neutral head)
    b["set_pose_bone_rot"](arm, "pelvis", (2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (1, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (1, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (-1, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-2, 0, 0))

    if staggered:
        ik["IK_Foot_L"].location = Vector((loc[0] + 0.17, loc[1] - 0.13, 0.074))
        ik["IK_Foot_R"].location = Vector((loc[0] - 0.17, loc[1] + 0.15, 0.074))
        ik["Pole_Knee_L"].location = Vector((loc[0] + 0.19, loc[1] - 0.65, 0.50))
        ik["Pole_Knee_R"].location = Vector((loc[0] - 0.19, loc[1] - 0.45, 0.50))
    else:
        ik["IK_Foot_L"].location = Vector((loc[0] + 0.18, loc[1] + 0.01, 0.074))
        ik["IK_Foot_R"].location = Vector((loc[0] - 0.18, loc[1] + 0.01, 0.074))
        ik["Pole_Knee_L"].location = Vector((loc[0] + 0.20, loc[1] - 0.60, 0.50))
        ik["Pole_Knee_R"].location = Vector((loc[0] - 0.20, loc[1] - 0.60, 0.50))

    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)

    # Pinned elbows pointing cleanly backward/downward beside ribs
    ik["Pole_Elbow_L"].location = Vector((loc[0] + 0.28, loc[1] + 0.68, 1.05))
    ik["Pole_Elbow_R"].location = Vector((loc[0] - 0.28, loc[1] + 0.68, 1.05))

    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)
    return arm, obj, joints, mat, ik


# ==============================================================================
# ALL 10 BICEPS EXERCISE BUILDERS
# ==============================================================================

def build_standing_dumbbell_bicep_curl(res=640, samples=16, frame_end=48):
    """1. Standing Alternating Dumbbell Bicep Curl (supinating alternating reps)."""
    b = _init_blender_imports()
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(sec_glow=0.45)

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.96)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.96)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, -0.025, -0.03), rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.025, -0.03), rot_deg=(0, 0, 90))

    # Alternating curl over 48 frames:
    # F1: Both down (neutral) -> F13: Right arm peak supinated curl -> F25: Both down -> F37: Left arm peak -> F49: Both down
    r_down = (-0.255, -0.035, 0.915)
    r_mid = (-0.235, -0.265, 1.155)
    r_peak = (-0.215, -0.225, 1.345)

    l_down = (0.255, -0.035, 0.915)
    l_mid = (0.235, -0.265, 1.155)
    l_peak = (0.215, -0.225, 1.345)

    hr = ik["IK_Hand_R"]
    hl = ik["IK_Hand_L"]

    # Right arm curls F1->F13->F25, rests F25->F49
    for f, pos, db_rot, db_off, hand_rot in (
        (1,  r_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (7,  r_mid,  (0, 0, 35),  (0.0, -0.030, -0.010), (0, 50, 0)),
        (13, r_peak, (0, 0, 5),   (0.0, -0.015, 0.025),  (0, 82, 0)),
        (19, r_mid,  (0, 0, 35),  (0.0, -0.030, -0.010), (0, 50, 0)),
        (25, r_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (37, r_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (49, r_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
    ):
        b["keyframe_obj_loc"](hr, f, pos)
        b["keyframe_obj_rot"](db_r, f, db_rot)
        b["keyframe_obj_loc"](db_r, f, db_off)
        _keyframe_hand_rot(arm, "r", f, hand_rot)

    # Left arm rests F1->F25, curls F25->F37->F49
    for f, pos, db_rot, db_off, hand_rot in (
        (1,  l_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (13, l_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (25, l_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
        (31, l_mid,  (0, 0, -35), (0.0, -0.030, -0.010), (0, -50, 0)),
        (37, l_peak, (0, 0, -5),  (0.0, -0.015, 0.025),  (0, -82, 0)),
        (43, l_mid,  (0, 0, -35), (0.0, -0.030, -0.010), (0, -50, 0)),
        (49, l_down, (0, 0, 90),  (0.0, -0.020, -0.035), (0, 0, 0)),
    ):
        b["keyframe_obj_loc"](hl, f, pos)
        b["keyframe_obj_rot"](db_l, f, db_rot)
        b["keyframe_obj_loc"](db_l, f, db_off)
        _keyframe_hand_rot(arm, "l", f, hand_rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 2.20), (25, 1.15), (37, 2.20), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.58, -2.22, 1.32), (0.0, -0.04, 0.94), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 13, "label": EXERCISE_LABELS["standing-dumbbell-bicep-curl"]}


def build_dumbbell_hammer_curl(res=640, samples=16, frame_end=48):
    """2. Standing Dumbbell Hammer Curl (bilateral neutral thumbs-up grip)."""
    b = _init_blender_imports()
    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(sec_glow=0.60)

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.98)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.98)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, -0.020, -0.035), rot_deg=(0, -172, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.020, -0.035), rot_deg=(0, -172, 90))

    # Neutral hammer grip: thumb axis rotates smoothly from forward (-172) -> straight up (-90) -> up-back toward shoulder (-48)!
    for side, sx, db in (("L", 1.0, db_l), ("R", -1.0, db_r)):
        h = ik[f"IK_Hand_{side}"]
        for f, pos, db_rot, db_off in (
            (1,  (sx * 0.255, -0.035, 0.915), (0, -172, 90), (0.0, -0.015, -0.036)),
            (13, (sx * 0.240, -0.270, 1.155), (0, -90, 90),  (0.0, -0.034, 0.000)),
            (25, (sx * 0.220, -0.225, 1.345), (0, -48, 90),  (0.0, -0.016, 0.030)),
            (37, (sx * 0.240, -0.270, 1.155), (0, -90, 90),  (0.0, -0.034, 0.000)),
            (49, (sx * 0.255, -0.035, 0.915), (0, -172, 90), (0.0, -0.015, -0.036)),
        ):
            b["keyframe_obj_loc"](h, f, pos)
            b["keyframe_obj_rot"](db, f, db_rot)
            b["keyframe_obj_loc"](db, f, db_off)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.66, -2.14, 1.32), (0.0, -0.04, 0.94), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["dumbbell-hammer-curl"]}


def build_incline_dumbbell_curl(res=640, samples=16, frame_end=48):
    """3. Incline Bench Dumbbell Curl (reclined 45-deg, upper arms hanging behind torso)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]
    Euler = b["Euler"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("biceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.45)

    build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=45.0)

    # Recline mannequin smoothly against 45-deg backrest pad:
    # -42 deg around X tilts +Z (torso) backward toward +Y by 42 deg!
    recline_rad = -math.radians(42.0)
    arm.rotation_euler = Euler((recline_rad, 0.0, 0.0), "XYZ")
    # Seat hips squarely on seat pad (Y=-0.16, Z=0.50) so buttocks & upper back rest flush on leather pads
    arm.location = Vector((0.0, -0.16 - 0.650, 0.505 - 0.737))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Slight thoracic relaxation into pad & head resting naturally looking forward/up
    b["set_pose_bone_rot"](arm, "spine_01", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (-2, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (14, 0, 0))
    bpy.context.view_layer.update()

    # Feet planted flat on floor directly under bent knees (natural ~95 deg knee flexion!)
    ik["IK_Foot_L"].location = Vector((0.20, -0.58, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.20, -0.58, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.23, -0.88, 0.74))
    ik["Pole_Knee_R"].location = Vector((-0.23, -0.88, 0.74))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)
    b["set_pose_bone_rot"](arm, "foot_l", (22, 0, 0))
    b["set_pose_bone_rot"](arm, "foot_r", (22, 0, 0))

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)

    # Query exact world shoulder positions after recline!
    sh_l = _bone_world_head(arm, "upperarm_l")
    sh_r = _bone_world_head(arm, "upperarm_r")

    # Elbows hang straight down & slightly back behind the reclined chest!
    ik["Pole_Elbow_L"].location = Vector((sh_l.x + 0.14, sh_l.y + 0.55, sh_l.z - 0.55))
    ik["Pole_Elbow_R"].location = Vector((sh_r.x - 0.14, sh_r.y + 0.55, sh_r.z - 0.55))

    db_l = b["build_hex_dumbbell"]("DB_L", scale=0.92)
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.92)
    _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, -0.03), rot_deg=(0, 0, 0))
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, -0.03), rot_deg=(0, 0, 0))

    # Upperarm hangs straight down: elbow sits behind torso line, dumbbells clear floor cleanly
    for side, sx, sh, db in (("L", 1.0, sh_l, db_l), ("R", -1.0, sh_r, db_r)):
        h = ik[f"IK_Hand_{side}"]
        w_down = (sh.x + sx * 0.08, sh.y + 0.03, sh.z - 0.465)
        w_mid = (sh.x + sx * 0.07, sh.y - 0.21, sh.z - 0.22)
        w_peak = (sh.x + sx * 0.04, sh.y - 0.19, sh.z - 0.03)

        for f, pos, db_rot, db_off, hand_rot in (
            (1,  w_down, (0, 0, sx * -20), (0.0, -0.015, -0.035), (0, sx * -60, 0)),
            (13, w_mid,  (0, 0, sx * -8),  (0.0, -0.030, -0.005), (0, sx * -75, 0)),
            (25, w_peak, (0, 0, 0),        (0.0, -0.015, 0.025),  (0, sx * -85, 0)),
            (37, w_mid,  (0, 0, sx * -8),  (0.0, -0.030, -0.005), (0, sx * -75, 0)),
            (49, w_down, (0, 0, sx * -20), (0.0, -0.015, -0.035), (0, sx * -60, 0)),
        ):
            b["keyframe_obj_loc"](h, f, pos)
            b["keyframe_obj_rot"](db, f, db_rot)
            b["keyframe_obj_loc"](db, f, db_off)
            _keyframe_hand_rot(arm, side.lower(), f, hand_rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.98, -1.58, 1.32), (0.0, 0.00, 0.72), lens=46.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["incline-dumbbell-curl"]}


def build_dumbbell_concentration_curl(res=640, samples=16, frame_end=48):
    """4. Seated Dumbbell Concentration Curl (right tricep braced squarely on inner right thigh)."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("biceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, 0.45)

    # Flat bench extending behind seated athlete (pad top Z = 0.45m, front edge at Y = -0.28m)
    b["build_flat_bench"](location=(0.0, 0.35, 0.0))

    # Sit near front end of flat bench (buttocks squarely on pad Z=0.45m)
    arm.location = Vector((0.0, -0.06, -0.42))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Wide seated stance (knees wide apart to create clean space for concentration curl)
    ik["IK_Foot_L"].location = Vector((0.36, -0.48, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.36, -0.48, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.68, -0.92, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.68, -0.92, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Forward athletic hinge (~28 deg total) + slight turn toward working right arm
    b["set_pose_bone_rot"](arm, "pelvis", (14, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (8, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (8, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (6, 0, -4))
    b["set_pose_bone_rot"](arm, "neck_01", (-18, 0, -6))
    bpy.context.view_layer.update()

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "r", 0.92)
    b["set_finger_grip"](arm, "l", 0.35)

    # Query exact posed thigh/knee & shoulder landmarks!
    knee_l = _bone_world_head(arm, "calf_l")
    knee_r = _bone_world_head(arm, "calf_r")
    sh_r = _bone_world_head(arm, "upperarm_r")

    # Left (non-working) hand braced squarely on top of left thigh
    ik["IK_Hand_L"].location = Vector((knee_l.x * 0.85, knee_l.y + 0.06, knee_l.z + 0.065))
    ik["Pole_Elbow_L"].location = Vector((knee_l.x + 0.35, knee_l.y + 0.25, knee_l.z + 0.38))

    # Right (working) elbow anchored snugly against inner right thigh (slightly above & medial of knee!)
    elbow_anchor = Vector((knee_r.x + 0.085, knee_r.y + 0.13, knee_r.z + 0.04))
    ik["Pole_Elbow_R"].location = Vector((elbow_anchor.x - 0.38, elbow_anchor.y + 0.32, elbow_anchor.z - 0.12))

    # Single hex dumbbell in right hand
    db_r = b["build_hex_dumbbell"]("DB_R", scale=0.95)
    _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, -0.02, -0.02), rot_deg=(0, 0, 12))

    # Clean isolated curl between wide knees: suspended clear of floor/ankle at start, tight squeeze at peak!
    w_down = (elbow_anchor.x + 0.055, elbow_anchor.y - 0.06, elbow_anchor.z - 0.22)
    w_mid = (elbow_anchor.x + 0.04, elbow_anchor.y - 0.21, elbow_anchor.z + 0.05)
    w_peak = (sh_r.x + 0.08, sh_r.y - 0.15, sh_r.z - 0.07)

    hr = ik["IK_Hand_R"]
    for f, pos, db_rot, db_off, hand_rot in (
        (1,  w_down, (0, 0, 18),  (0.0, -0.015, -0.032), (0, 75, 0)),
        (13, w_mid,  (0, 0, 14),  (0.0, -0.028, -0.005), (0, 82, 0)),
        (25, w_peak, (0, 0, 20),  (0.0, -0.015, 0.025),  (0, 88, 0)),
        (37, w_mid,  (0, 0, 14),  (0.0, -0.028, -0.005), (0, 82, 0)),
        (49, w_down, (0, 0, 18),  (0.0, -0.015, -0.032), (0, 75, 0)),
    ):
        b["keyframe_obj_loc"](hr, f, pos)
        b["keyframe_obj_rot"](db_r, f, db_rot)
        b["keyframe_obj_loc"](db_r, f, db_off)
        _keyframe_hand_rot(arm, "r", f, hand_rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.30, -1.86, 1.28), (-0.02, -0.20, 0.68), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["dumbbell-concentration-curl"]}


def build_cable_straight_bar_bicep_curl(res=640, samples=16, frame_end=48):
    """5. Cable Straight-Bar Bicep Curl (low cable pulley + straight curl bar)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    _, pulley_anchor = build_low_cable_tower(location=(0.0, -0.94, 0.0), rot_z=0.0)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(sec_glow=0.45, loc=(0.0, 0.14, -0.025))

    bar_ctrl = b["create_empty"]("StraightBarCtrl", (0.0, -0.08, 0.91))
    build_straight_curl_bar(bar_ctrl, pulley_anchor)

    # Lock both hands cleanly onto straight bar grips (underhand supinated)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.20, 0.015, -0.015))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.20, 0.015, -0.015))

    _set_hand_twist(arm, "l", -82)
    _set_hand_twist(arm, "r", 82)

    # Smooth constant-tension curl arc with elbows pinned at ribs (athlete at Y=+0.14)
    for f, pos in (
        (1,  (0.0, -0.02, 0.915)),
        (13, (0.0, -0.15, 1.155)),
        (25, (0.0, -0.09, 1.345)),
        (37, (0.0, -0.15, 1.155)),
        (49, (0.0, -0.02, 0.915)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.88, -1.98, 1.32), (0.0, -0.26, 0.94), lens=46.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["cable-straight-bar-bicep-curl"]}


def build_cable_rope_hammer_curl(res=640, samples=16, frame_end=48):
    """6. Cable Rope Hammer Curl (low cable pulley + braided rope neutral grip)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    _, pulley_anchor = build_low_cable_tower(location=(0.0, -0.94, 0.0), rot_z=0.0)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(sec_glow=0.58, loc=(0.0, 0.14, -0.025))

    knot_ctrl = b["create_empty"]("LowRopeKnot", (0.0, -0.20, 0.76))
    grip_l = b["create_empty"]("RopeGrip_L", (0.0, -0.02, 0.0), parent=ik["IK_Hand_L"])
    grip_r = b["create_empty"]("RopeGrip_R", (0.0, -0.02, 0.0), parent=ik["IK_Hand_R"])
    build_low_cable_rope_rig(pulley_anchor, knot_ctrl, grip_l, grip_r)

    # Neutral thumbs-up grip throughout, constant-length braided rope V-tails toward low pulley
    for f, kpos, hx, hy, hz in (
        (1,  (0.0, -0.20, 0.76),  0.12, -0.04, 0.92),
        (13, (0.0, -0.29, 0.99),  0.16, -0.15, 1.15),
        (25, (0.0, -0.23, 1.17),  0.24, -0.09, 1.34),
        (37, (0.0, -0.29, 0.99),  0.16, -0.15, 1.15),
        (49, (0.0, -0.20, 0.76),  0.12, -0.04, 0.92),
    ):
        b["keyframe_obj_loc"](knot_ctrl, f, kpos)
        b["keyframe_obj_loc"](ik["IK_Hand_L"], f, (hx, hy, hz))
        b["keyframe_obj_loc"](ik["IK_Hand_R"], f, (-hx, hy, hz))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.88, -1.98, 1.32), (0.0, -0.26, 0.94), lens=46.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["cable-rope-hammer-curl"]}


def _setup_preacher_seated_mannequin(sec_glow=0.45):
    """Shared seated preacher posture with armpits over pad edge and upper arms flat on 45-deg pad."""
    b = _init_blender_imports()
    bpy = b["bpy"]
    Vector = b["Vector"]

    arm, obj, joints, mat = b["build_mannequin"](
        primary_muscles=("biceps",),
        secondary_muscles=("forearms",),
    )
    _set_secondary_glow(mat, sec_glow)

    # Seat at Y=+0.18, pad top at Z=0.48 -> arm.location = (0, 0.16, -0.39)
    arm.location = Vector((0.0, 0.16, -0.39))
    bpy.context.view_layer.update()

    ik = b["setup_limb_ik"](arm, joints)

    # Plant feet firmly on floor on either side of front frame
    ik["IK_Foot_L"].location = Vector((0.23, -0.36, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.36, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.30, -0.82, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.30, -0.82, 0.56))
    b["set_pole_angle"](arm, "calf_l", -90.0)
    b["set_pole_angle"](arm, "calf_r", -90.0)

    # Lean torso gently forward so chest rests snugly against top edge of 45-deg preacher pad
    b["set_pose_bone_rot"](arm, "pelvis", (10, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_01", (6, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_02", (6, 0, 0))
    b["set_pose_bone_rot"](arm, "spine_03", (4, 0, 0))
    b["set_pose_bone_rot"](arm, "neck_01", (-12, 0, 0))
    bpy.context.view_layer.update()

    b["set_pole_angle"](arm, "lowerarm_l", -90.0)
    b["set_pole_angle"](arm, "lowerarm_r", -90.0)
    b["set_finger_grip"](arm, "l", 0.92)
    b["set_finger_grip"](arm, "r", 0.92)
    _set_hand_twist(arm, "l", -82)
    _set_hand_twist(arm, "r", 82)

    # Compute exact elbow pivot resting cleanly ON TOP of the 45-deg preacher pad surface!
    # Pad center = (0, -0.22, 0.83), normal = (0, -0.707, +0.707), half-thick = 0.034 -> top surface center = (0, -0.244, 0.854)
    # Adding arm radius (~0.048m along normal) puts elbow center cleanly at (0, -0.275, 0.880)!
    sh_l = _bone_world_head(arm, "upperarm_l")
    elbow_y = sh_l.y - 0.195
    elbow_z = sh_l.z - 0.190

    # Pole points directly into/below the pad so elbows stay firmly anchored onto the top surface!
    ik["Pole_Elbow_L"].location = Vector((0.22, elbow_y + 0.35, elbow_z - 0.55))
    ik["Pole_Elbow_R"].location = Vector((-0.22, elbow_y + 0.35, elbow_z - 0.55))

    return arm, obj, joints, mat, ik, (0.0, elbow_y, elbow_z)


def build_machine_preacher_curl(res=640, samples=16, frame_end=48):
    """7. Seated Preacher Curl Machine (animated cam lever arm pivoting on exact elbow axis)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik, pivot_world = _setup_preacher_seated_mannequin(sec_glow=0.45)

    arm_radius = 0.262
    _, pivot_ctrl, handle_l, handle_r = build_preacher_curl_machine(
        location=(0.0, 0.0, 0.0),
        pivot_world=pivot_world,
        arm_radius=arm_radius,
    )

    # Parent hands directly to the rotating machine handles!
    ik["IK_Hand_L"].parent = handle_l
    ik["IK_Hand_L"].location = Vector((0.0, 0.015, 0.0))
    ik["IK_Hand_R"].parent = handle_r
    ik["IK_Hand_R"].location = Vector((0.0, 0.015, 0.0))

    # Rotate pivot_ctrl smoothly around X:
    # +34 deg -> handle swings down-forward along pad (~160 deg soft extension)
    # -60 deg -> crisp ~50 deg peak curl up toward shoulders (cleanly below face!)
    for f, ang_x in (
        (1,  34.0),
        (13, -14.0),
        (25, -60.0),
        (37, -14.0),
        (49, 34.0),
    ):
        b["keyframe_obj_rot"](pivot_ctrl, f, (ang_x, 0.0, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.68, -1.60, 1.38), (0.06, -0.14, 0.78), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["machine-preacher-curl"]}


def build_ez_bar_preacher_curl(res=640, samples=16, frame_end=48):
    """8. EZ-Bar Preacher Curl (standalone preacher bench + loaded cambered EZ-curl barbell)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    build_preacher_bench(location=(0.0, 0.0, 0.0))
    arm, obj, joints, mat, ik, pivot_world = _setup_preacher_seated_mannequin(sec_glow=0.45)

    # Use a pivot empty at the exact elbow axis so the EZ-bar traces a pure circular arc!
    arc_radius = 0.262
    arc_pivot = b["create_empty"]("EZPreacherArcPivot", pivot_world)
    bar_ctrl = b["create_empty"]("EZBarCtrl", (0.0, -arc_radius, 0.0), parent=arc_pivot)
    build_ez_curl_bar(bar_ctrl, with_plates=True)

    # Lock hands cleanly onto the inner angled cambered bends of the EZ-bar
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.175, 0.015, -0.005))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.175, 0.015, -0.005))

    # Stop peak at -56 deg (~55 deg flexion, active tension & cleanly below chin!)
    for f, ang_x in (
        (1,  32.0),
        (13, -12.0),
        (25, -56.0),
        (37, -12.0),
        (49, 32.0),
    ):
        b["keyframe_obj_rot"](arc_pivot, f, (ang_x, 0.0, 0.0))

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.68, -1.62, 1.38), (0.0, -0.15, 0.78), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["ez-bar-preacher-curl"]}


def build_standing_ez_bar_curl(res=640, samples=16, frame_end=48):
    """9. Standing EZ-Bar Bicep Curl (loaded cambered EZ-bar, bilateral strict standing curl)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(sec_glow=0.48)

    bar_ctrl = b["create_empty"]("StandingEZBarCtrl", (0.0, -0.10, 0.91))
    build_ez_curl_bar(bar_ctrl, with_plates=True)

    # Lock hands onto inner angled EZ-bar grips (semi-supinated)
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.185, 0.015, -0.012))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.185, 0.015, -0.012))

    _set_hand_twist(arm, "l", -72)
    _set_hand_twist(arm, "r", 72)

    for f, pos, rot in (
        (1,  (0.0, -0.09, 0.915), (12, 0, 0)),
        (13, (0.0, -0.27, 1.155), (0, 0, 0)),
        (25, (0.0, -0.22, 1.345), (-14, 0, 0)),
        (37, (0.0, -0.27, 1.155), (0, 0, 0)),
        (49, (0.0, -0.09, 0.915), (12, 0, 0)),
    ):
        b["keyframe_obj_loc"](bar_ctrl, f, pos)
        b["keyframe_obj_rot"](bar_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.72, -2.18, 1.32), (0.0, -0.05, 0.94), lens=48.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["standing-ez-bar-curl"]}


def build_single_arm_cable_curl(res=640, samples=16, frame_end=48):
    """10. Single-Arm Cable Bicep Curl (facing away from low pulley, right arm behind-body stretch)."""
    b = _init_blender_imports()
    Vector = b["Vector"]

    scene = b["setup_obsidian_studio"](res=res, samples=samples, frame_end=frame_end)
    # Low cable tower BEHIND and slightly outward on working right side (-X) so cable clears forearm cleanly!
    _, pulley_anchor = build_low_cable_tower(location=(-0.44, 0.90, 0.0), rot_z=math.pi - 0.22)
    arm, obj, joints, mat, ik = _setup_standing_mannequin(
        sec_glow=0.45, loc=(0.0, -0.14, -0.025), staggered=True
    )

    # Non-working Left hand resting cleanly on left hip
    ik["IK_Hand_L"].location = Vector((0.21, -0.16, 0.97))
    ik["Pole_Elbow_L"].location = Vector((0.58, 0.05, 1.10))
    b["set_finger_grip"](arm, "l", 0.30)

    # Working Right elbow anchored slightly BEHIND torso plane (~15 deg shoulder extension!)
    # Athlete is at Y = -0.14 -> right shoulder is at (-0.208, -0.162, 1.417)
    ik["Pole_Elbow_R"].location = Vector((-0.34, 0.55, 0.92))

    # D-handle attached to right hand, eyelet pointing back-outward toward low pulley
    handle_ctrl = b["create_empty"]("DHandleCtrl", (-0.27, -0.06, 0.925))
    build_d_handle(handle_ctrl, pulley_anchor, eye_local=(-0.03, 0.095, -0.025))

    ik["IK_Hand_R"].parent = handle_ctrl
    ik["IK_Hand_R"].location = Vector((0.0, -0.015, 0.0))
    _set_hand_twist(arm, "r", 82)

    # Behind-body stretched start (F1: 15-deg behind shoulder) -> mid curl (F13) -> peak squeeze (F25: 0.18m ahead of shoulder!)
    for f, pos, rot in (
        (1,  (-0.26, -0.05, 0.925), (22, 0, -10)),
        (13, (-0.25, -0.34, 1.135), (8, 0, -10)),
        (25, (-0.23, -0.34, 1.325), (-12, 0, -10)),
        (37, (-0.25, -0.34, 1.135), (8, 0, -10)),
        (49, (-0.26, -0.05, 0.925), (22, 0, -10)),
    ):
        b["keyframe_obj_loc"](handle_ctrl, f, pos)
        b["keyframe_obj_rot"](handle_ctrl, f, rot)

    b["keyframe_muscle_pulse"](mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
    b["smooth_all_actions"]()

    b["setup_camera"]((-1.98, -1.80, 1.32), (-0.12, 0.14, 0.94), lens=46.0)
    return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["single-arm-cable-curl"]}


BUILDERS = {
    "standing-dumbbell-bicep-curl": build_standing_dumbbell_bicep_curl,
    "dumbbell-hammer-curl": build_dumbbell_hammer_curl,
    "incline-dumbbell-curl": build_incline_dumbbell_curl,
    "dumbbell-concentration-curl": build_dumbbell_concentration_curl,
    "cable-straight-bar-bicep-curl": build_cable_straight_bar_bicep_curl,
    "cable-rope-hammer-curl": build_cable_rope_hammer_curl,
    "machine-preacher-curl": build_machine_preacher_curl,
    "ez-bar-preacher-curl": build_ez_bar_preacher_curl,
    "standing-ez-bar-curl": build_standing_ez_bar_curl,
    "single-arm-cable-curl": build_single_arm_cable_curl,
}


def _blender_run_one(ex_id, mode, res, samples, frames, work_dir):
    import bpy
    os.makedirs(work_dir, exist_ok=True)
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)

    start_f = meta["start_frame"]
    hero_f = meta["hero_frame"]

    if mode == "preflight-one":
        for tag, fnum in (("start", start_f), ("hero", hero_f)):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(work_dir, f"{ex_id}_{tag}.png")
            bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        print(f"PREFLIGHT_DONE {ex_id}: {dt:.2f}s (start=F{start_f}, hero=F{hero_f})", flush=True)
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

        # Save start + hero PNGs for final QA sheet & WebP conversion
        shutil.copy2(os.path.join(seq_dir, f"frame_{start_f:04d}.png"),
                     os.path.join(work_dir, f"{ex_id}_start.png"))
        shutil.copy2(os.path.join(seq_dir, f"frame_{hero_f:04d}.png"),
                     os.path.join(work_dir, f"{ex_id}_hero.png"))

        # Clean up 48 raw PNGs to keep /tmp tidy
        shutil.rmtree(seq_dir, ignore_errors=True)

        print(
            f"FULL_DONE {ex_id}: render={dt_render:.2f}s, mp4={os.path.getsize(mp4_path)} bytes "
            f"(start=F{start_f}, hero=F{hero_f})",
            flush=True,
        )


# ==============================================================================
# HOST PYTHON ORCHESTRATOR (parallel Blender runner + Pillow QA sheet + manifest)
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


def build_qa_grid(ex_ids, img_dir, output_path, title, subtitle, panel_size=300):
    """Build a crisp 2-column-of-exercises x 5-row (each exercise has Start + Peak side-by-side) QA grid."""
    from PIL import Image, ImageDraw

    cols_ex = 2
    rows_ex = math.ceil(len(ex_ids) / cols_ex)
    inner_gap = 6
    card_pad = 12
    card_header = 28
    card_w = panel_size * 2 + inner_gap + card_pad * 2
    card_h = panel_size + card_header + card_pad * 2

    outer_pad = 20
    header_h = 68
    total_w = outer_pad + cols_ex * (card_w + outer_pad)
    total_h = header_h + rows_ex * (card_h + outer_pad) + outer_pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(13, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([outer_pad, 16, outer_pad + 5, 50], fill=(0, 229, 255))
    draw.text((outer_pad + 16, 15), title, fill=(242, 246, 255), font=f_title)
    draw.text((outer_pad + 16, 42), subtitle, fill=(130, 148, 175), font=f_sub)

    for idx, ex_id in enumerate(ex_ids):
        c = idx % cols_ex
        r = idx // cols_ex
        cx = outer_pad + c * (card_w + outer_pad)
        cy = header_h + r * (card_h + outer_pad)

        draw.rounded_rectangle(
            [cx, cy, cx + card_w, cy + card_h],
            radius=10,
            fill=(14, 18, 26),
            outline=(38, 48, 66),
            width=1,
        )
        label = f"{idx + 1:02d}. {EXERCISE_LABELS.get(ex_id, ex_id)}  ({ex_id})"
        draw.text((cx + card_pad, cy + 8), label, fill=(240, 245, 255), font=f_card)

        for j, (tag, badge) in enumerate((("start", "START / STRETCH"), ("hero", "PEAK CONTRACTION"))):
            px = cx + card_pad + j * (panel_size + inner_gap)
            py = cy + card_header + card_pad // 2
            img_path = os.path.join(img_dir, f"{ex_id}_{tag}.png")
            if os.path.exists(img_path):
                im = Image.open(img_path).convert("RGB").resize(
                    (panel_size, panel_size), Image.Resampling.LANCZOS
                )
                canvas.paste(im, (px, py))
            draw.rectangle([px, py, px + panel_size - 1, py + panel_size - 1], outline=(35, 44, 61), width=1)
            # Corner badge
            badge_col = (0, 229, 255) if tag == "hero" else (160, 176, 200)
            draw.rectangle([px + 4, py + panel_size - 20, px + 132, py + panel_size - 4], fill=(8, 11, 16))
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


def _ffprobe_mp4(path):
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name,pix_fmt:format=duration",
            "-of", "json", path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_s = float(info["format"]["duration"])
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "durationMs": int(round(dur_s * 1000)),
        "codec": stream.get("codec_name"),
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
    entries = []
    for ex_id in ex_ids:
        mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
        thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        probe = _ffprobe_mp4(mp4_path)
        assert probe["width"] == 640 and probe["height"] == 640, f"{ex_id} bad dims: {probe}"
        assert probe["durationMs"] == 2000, f"{ex_id} bad durationMs: {probe}"
        assert probe["pix_fmt"] == "yuv420p", f"{ex_id} bad pix_fmt: {probe}"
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
    for line in res_proc.stdout.splitlines():
        if line.startswith(("PREFLIGHT_DONE", "FULL_DONE")):
            return line
    return f"DONE {ex_id}"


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
    p.add_argument("--work-dir", default="/tmp/biceps_work")
    args = p.parse_args(argv)

    if in_blender:
        _blender_run_one(args.exercise, args.mode, args.res, args.samples, args.frames, args.work_dir)
        return

    ex_ids = args.only if args.only else EXERCISE_IDS
    t0 = time.time()

    if args.mode == "preflight":
        work_dir = "/tmp/biceps_preflight"
        os.makedirs(work_dir, exist_ok=True)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(_spawn_blender, ex_id, "preflight-one", 320, 8, 48, work_dir, args.threads): ex_id
                for ex_id in ex_ids
            }
            for fut in as_completed(futs):
                print(fut.result(), flush=True)
        build_qa_grid(
            EXERCISE_IDS,
            work_dir,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS SLICE PRE-FLIGHT QA (10 EXERCISES)",
            "320x320 @ 8 samples  |  Left: Start / Stretch  •  Right: Peak Contraction",
            panel_size=260,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/biceps_full_qa"
        os.makedirs(work_dir, exist_ok=True)
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = {
                pool.submit(_spawn_blender, ex_id, "render-one", args.res, args.samples, args.frames, work_dir, args.threads): ex_id
                for ex_id in ex_ids
            }
            for fut in as_completed(futs):
                print(fut.result(), flush=True)
        _export_webp_thumbs(ex_ids, work_dir)
        build_qa_grid(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS SLICE FINAL QA SHEET (10 EXERCISES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=300,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/biceps_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  BICEPS SLICE FINAL QA SHEET (10 EXERCISES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=300,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
