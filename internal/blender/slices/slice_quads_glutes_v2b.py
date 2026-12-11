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
    from mannequin_builder import (
        build_mannequin,
        keyframe_muscle_pulse,
        _smoothstep,
        _ellipsoid,
        _laplacian_smooth_weights,
    )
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
MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_quads_glutes_v2b.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_quads_glutes_v2b.png"
MANIFEST_PATH = os.path.join(SLICE_DIR, "quads_glutes_v2b_manifest.json")

CONTACT_FRAMES = [1, 13, 25, 37]

EXERCISE_IDS = [
    "dumbbell-reverse-lunge",
    "dumbbell-static-split-squat",
    "smith-machine-split-squat",
    "hip-adduction-machine",
    "glute-drive-machine",
    "smith-machine-hip-thrust",
    "dumbbell-glute-bridge",
    "cable-hip-abduction",
]

LABELS = {
    "dumbbell-reverse-lunge": "DUMBBELL REVERSE LUNGE",
    "dumbbell-static-split-squat": "DUMBBELL SPLIT SQUAT",
    "smith-machine-split-squat": "SMITH MACHINE SPLIT SQUAT",
    "hip-adduction-machine": "HIP ADDUCTION MACHINE",
    "glute-drive-machine": "GLUTE DRIVE MACHINE",
    "smith-machine-hip-thrust": "SMITH MACHINE HIP THRUST",
    "dumbbell-glute-bridge": "DUMBBELL GLUTE BRIDGE",
    "cable-hip-abduction": "CABLE HIP ABDUCTION",
}


# ---------------------------------------------------------------------------
# Rig, Anatomy & Animation Helpers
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


def _paint_extra_muscle_zones(obj, primary_extra=(), secondary_extra=()):
    """Add feathered anatomical masks for hip_adductors and gluteus_medius directly on muscle_glow."""
    if not primary_extra and not secondary_extra:
        return
    mesh = obj.data
    n_verts = len(mesh.vertices)

    vg_map = {vg.index: vg.name for vg in obj.vertex_groups}
    v_bw = [{} for _ in range(n_verts)]
    for i, v in enumerate(mesh.vertices):
        for g in v.groups:
            bname = vg_map.get(g.group)
            if bname and g.weight > 0.0:
                v_bw[i][bname] = g.weight

    def bw(i, names):
        d = v_bw[i]
        return sum(d.get(n, 0.0) for n in names)

    extra_masks = {}
    needed = set(primary_extra) | set(secondary_extra)

    if "hip_adductors" in needed:
        vals = [0.0] * n_verts
        for i, v in enumerate(mesh.vertices):
            w_thigh = bw(i, ("thigh_l", "thigh_r"))
            w_calf = bw(i, ("calf_l", "calf_r"))
            if w_thigh > 0.38 and w_calf < 0.25:
                co = v.co
                no = v.normal
                sx = 1.0 if co.x >= 0.0 else -1.0
                ax = abs(co.x)
                medial_n = -sx * no.x
                p = Vector((ax, co.y, co.z))
                m = _ellipsoid(p, (0.074, -0.022, 0.755), (0.066, 0.110, 0.185), feather=0.42)
                inner_face = _smoothstep(-0.22, 0.30, medial_n)
                ant_medial = _smoothstep(0.15, -0.35, no.y) * _smoothstep(0.132, 0.072, ax)
                vals[i] = m * max(inner_face, ant_medial) * _smoothstep(0.38, 0.75, w_thigh)
        extra_masks["hip_adductors"] = _laplacian_smooth_weights(mesh, vals, iterations=3, strength=0.55)

    if "gluteus_medius" in needed:
        vals = [0.0] * n_verts
        for i, v in enumerate(mesh.vertices):
            w_pel = bw(i, ("pelvis",))
            w_thigh = bw(i, ("thigh_l", "thigh_r"))
            if (w_pel + w_thigh) > 0.35:
                co = v.co
                no = v.normal
                ax = abs(co.x)
                anx = abs(no.x)
                p = Vector((ax, co.y, co.z))
                m = _ellipsoid(p, (0.148, 0.032, 0.968), (0.072, 0.102, 0.088), feather=0.42)
                lat_vis = _smoothstep(0.24, 0.68, anx)
                vals[i] = m * lat_vis * _smoothstep(0.095, 0.135, ax)
        extra_masks["gluteus_medius"] = _laplacian_smooth_weights(mesh, vals, iterations=3, strength=0.55)

    color_attr = mesh.color_attributes["muscle_glow"]
    for i, v in enumerate(mesh.vertices):
        old_pri, old_sec, old_sh, _ = color_attr.data[i].color
        add_pri = max((extra_masks[k][i] for k in primary_extra if k in extra_masks), default=0.0)
        add_sec = max((extra_masks[k][i] for k in secondary_extra if k in extra_masks), default=0.0)
        pri = min(1.0, max(old_pri, add_pri * 1.18))
        sec = min(1.0, max(old_sec, add_sec * 1.05)) * (1.0 - pri)
        shorts = _smoothstep(0.73, 0.75, v.co.z) * (1.0 - _smoothstep(1.00, 1.02, v.co.z)) * (1.0 - max(pri, sec))
        color_attr.data[i].color = (pri, sec, shorts, 1.0)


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


# ---------------------------------------------------------------------------
# Custom Equipment Props for Quads & Glutes v2b
# ---------------------------------------------------------------------------

def build_olympic_barbell(
    name="OlympicBarbell",
    shaft_len=1.56,
    sleeve_len=0.30,
    plate_count=1,
    plate_radius=0.205,
    with_hip_pad=False,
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


def build_smith_machine(bar_y=0.06, safety_z=0.58, height=2.12, with_hip_pad=False, plate_radius=0.205, rear_offset=0.48):
    mats = get_gym_materials()
    root = bpy.data.objects.new("SmithRoot", None)
    bpy.context.scene.collection.objects.link(root)

    half_h = height * 0.5 + 0.02
    for sx in (-1, 1):
        _add_beveled_box(f"SM_Foot_{sx}", (sx * 0.86, bar_y + rear_offset * 0.35, 0.035), (0.085, 1.32, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"SM_UprightF_{sx}", (sx * 0.86, bar_y + 0.06, half_h), (0.075, 0.075, height), mats["steel"], parent=root)
        _add_beveled_box(f"SM_UprightR_{sx}", (sx * 0.86, bar_y + rear_offset, half_h), (0.068, 0.068, height), mats["steel"], parent=root)
        _add_beveled_box(f"SM_SideTop_{sx}", (sx * 0.86, bar_y + (0.06 + rear_offset) * 0.5, height), (0.072, rear_offset, 0.072), mats["steel"], parent=root)
        _add_cyl(
            f"SM_GuideRod_{sx}", (sx * 0.78, bar_y, half_h), 0.016, height - 0.08,
            mats["chrome"], verts=20, bevel_width=0.002, parent=root,
        )
        _add_beveled_box(f"SM_SafetyStop_{sx}", (sx * 0.78, bar_y, safety_z), (0.075, 0.085, 0.075), mats["steel"], parent=root)
        _add_beveled_box(f"SM_SafetyTab_{sx}", (sx * 0.78, bar_y - 0.045, safety_z), (0.048, 0.018, 0.032), mats["accent"], parent=root)

    _add_beveled_box("SM_TopBar", (0.0, bar_y + 0.06, height), (1.80, 0.080, 0.080), mats["steel"], parent=root)
    _add_beveled_box("SM_RearTopBar", (0.0, bar_y + rear_offset, height), (1.80, 0.075, 0.075), mats["steel"], parent=root)
    _add_beveled_box("SM_RearLowBar", (0.0, bar_y + rear_offset, 0.08), (1.80, 0.075, 0.075), mats["steel"], parent=root)

    bar_ctrl = create_empty("SM_BarCtrl", (0.0, bar_y, 1.38))
    build_olympic_barbell(
        "SM_Barbell", shaft_len=1.56, sleeve_len=0.30, plate_count=1,
        plate_radius=plate_radius, with_hip_pad=with_hip_pad, parent=bar_ctrl,
    )
    for sx in (-1, 1):
        _add_beveled_box(f"SM_Carriage_{sx}", (sx * 0.78, 0.0, 0.0), (0.078, 0.085, 0.14), mats["steel"], parent=bar_ctrl)

    return root, bar_ctrl


def build_hip_adduction_machine(pivot_y=0.04, pivot_z=0.54):
    """Commercial selectorized seated hip adduction machine with twin pivoting INNER thigh pads."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("HipAddRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy obsidian floor base frame + side-offset weight stack base
    _add_beveled_box("HAd_BaseMain", (0.0, -0.06, 0.032), (0.64, 1.08, 0.064), mats["steel"], parent=root)
    _add_beveled_box("HAd_BaseStack", (-0.66, -0.45, 0.032), (0.68, 0.56, 0.064), mats["steel"], parent=root)

    # Seat pad & upright backrest
    _add_beveled_box("HAd_SeatPost", (0.0, 0.06, 0.25), (0.085, 0.085, 0.44), mats["steel"], parent=root)
    _add_beveled_box(
        "HAd_SeatPad", (0.0, 0.00, 0.48), (0.38, 0.40, 0.065),
        mats["leather"], bevel_width=0.018, segments=4, parent=root,
    )
    _add_beveled_box("HAd_BackPost", (0.0, 0.27, 0.74), (0.068, 0.068, 0.66), mats["steel"], rot=(math.radians(-6), 0, 0), parent=root)
    _add_beveled_box(
        "HAd_BackPad", (0.0, 0.22, 0.90), (0.32, 0.068, 0.54),
        mats["leather"], bevel_width=0.018, segments=4, rot=(math.radians(-6), 0, 0), parent=root,
    )

    # Side stabilization grip handles + range-of-motion adjustment lever with cyan tip
    for sx in (-1, 1):
        _add_beveled_box(f"HAd_HandleBar_{sx}", (sx * 0.25, 0.04, 0.44), (0.16, 0.042, 0.042), mats["steel"], parent=root)
        _add_cyl(
            f"HAd_Handle_{sx}", (sx * 0.31, -0.02, 0.50), 0.015, 0.24,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=root,
        )
    _add_cyl("HAd_RomLever", (-0.28, -0.22, 0.42), 0.009, 0.20, mats["chrome"], verts=16, rot=(math.radians(35), 0, 0), parent=root)
    _add_cyl("HAd_RomKnob", (-0.28, -0.28, 0.50), 0.019, 0.032, mats["accent"], verts=20, parent=root)

    # Side-front selectorized weight stack (at X = -0.68m, cleanly framed beside machine!)
    for sy in (-0.62, -0.28):
        _add_beveled_box(f"HAd_StackPost_{sy:.2f}", (-0.68, sy, 0.66), (0.062, 0.062, 1.26), mats["steel"], parent=root)
        _add_cyl(f"HAd_GuideRod_{sy:.2f}", (-0.68, (sy + 0.45) * 0.5 - 0.45, 0.62), 0.010, 1.12, mats["chrome"], verts=16, parent=root)
    _add_beveled_box("HAd_StackTop", (-0.68, -0.45, 1.30), (0.14, 0.44, 0.064), mats["steel"], parent=root)
    for i in range(11):
        _add_beveled_box(
            f"HAd_Plate_{i}", (-0.68, -0.45, 0.16 + i * 0.055), (0.13, 0.28, 0.044),
            mats["rubber"], bevel_width=0.005, segments=2, parent=root,
        )
    _add_cyl(
        "HAd_Pin", (-0.60, -0.45, 0.16 + 5 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root,
    )

    # Central under-seat range-of-motion cam hub
    _add_cyl("HAd_CamHub", (0.0, -0.18, 0.30), 0.11, 0.08, mats["steel"], verts=28, parent=root)
    _add_cyl("HAd_CamCap", (0.0, -0.18, 0.345), 0.045, 0.012, mats["accent"], verts=24, parent=root)

    # Twin pivoting ADDUCTION levers — contoured thigh pads sit on INNER (medial) side of knees!
    levers = {}
    for side, sx in (("L", 1.0), ("R", -1.0)):
        piv = create_empty(f"HAd_Lever_{side}", (sx * 0.11, pivot_y, pivot_z))
        # Steel swing arm stays cleanly under thigh, rising on inner (medial) side to support inner knee pad
        _add_beveled_box(f"HAd_Arm_{side}", (0.0, -0.22, -0.22), (0.038, 0.46, 0.040), mats["steel"], parent=piv)
        _add_beveled_box(f"HAd_PadBracket_{side}", (-sx * 0.045, -0.35, -0.22), (0.095, 0.042, 0.038), mats["steel"], parent=piv)
        _add_beveled_box(f"HAd_Upright_{side}", (-sx * 0.082, -0.35, -0.07), (0.034, 0.042, 0.28), mats["steel"], parent=piv)
        # Inner-thigh cushion pad pressing snugly against medial knee/thigh (leaves front-inner thigh visible!)
        _add_beveled_box(
            f"HAd_InnerPad_{side}", (-sx * 0.082, -0.36, 0.06), (0.046, 0.20, 0.115),
            mats["leather"], bevel_width=0.014, segments=4, parent=piv,
        )
        # Footrest drop post + textured rubber peg directly under sneaker sole
        _add_beveled_box(f"HAd_FootDrop_{side}", (sx * 0.055, -0.42, -0.32), (0.034, 0.038, 0.24), mats["steel"], parent=piv)
        _add_cyl(
            f"HAd_FootPeg_{side}", (sx * 0.005, -0.42, -0.415), 0.022, 0.16,
            mats["rubber"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=piv,
        )
        levers[side] = piv

    return root, levers["L"], levers["R"]


def build_glute_drive_machine():
    """Commercial plate-loaded Glute Drive / Hip Thrust machine.
    Returns (root, belt_arm_ctrl, back_pad_ctrl).
    """
    mats = get_gym_materials()
    root = bpy.data.objects.new("GluteDriveRoot", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy twin steel floor base rails + crossbars
    for sx in (-1, 1):
        _add_beveled_box(f"GD_BaseRail_{sx}", (sx * 0.44, -0.02, 0.035), (0.075, 1.56, 0.070), mats["steel"], parent=root)
        _add_beveled_box(f"GD_CapF_{sx}", (sx * 0.44, -0.80, 0.025), (0.095, 0.09, 0.050), mats["rubber"], parent=root)
        _add_beveled_box(f"GD_CapR_{sx}", (sx * 0.44, 0.76, 0.025), (0.095, 0.09, 0.050), mats["rubber"], parent=root)
    _add_beveled_box("GD_CrossF", (0.0, -0.72, 0.035), (0.96, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("GD_CrossM", (0.0, 0.14, 0.035), (0.96, 0.075, 0.070), mats["steel"], parent=root)
    _add_beveled_box("GD_CrossR", (0.0, 0.68, 0.035), (0.96, 0.075, 0.070), mats["steel"], parent=root)

    # Wide angled non-slip diamond-plate / rubber footplate at front (12 deg tilt facing athlete!)
    _add_beveled_box(
        "GD_Footplate", (0.0, -0.49, 0.105), (0.76, 0.50, 0.042),
        mats["steel"], bevel_width=0.008, rot=(math.radians(-12), 0, 0), parent=root,
    )
    _add_beveled_box(
        "GD_FootplateGrip", (0.0, -0.49, 0.128), (0.70, 0.44, 0.012),
        mats["rubber"], bevel_width=0.004, rot=(math.radians(-12), 0, 0), parent=root,
    )
    _add_beveled_box("GD_FootSupport", (0.0, -0.58, 0.08), (0.64, 0.14, 0.10), mats["steel"], parent=root)

    # Rear support stanchions holding pivoting upper-back pad & main lever arm axle
    for sx in (-1, 1):
        _add_beveled_box(f"GD_BackPost_{sx}", (sx * 0.34, 0.44, 0.28), (0.068, 0.068, 0.50), mats["steel"], parent=root)
        _add_beveled_box(f"GD_PivotPost_{sx}", (sx * 0.44, 0.64, 0.20), (0.072, 0.072, 0.34), mats["steel"], parent=root)
        _add_cyl(f"GD_PivotHub_{sx}", (sx * 0.44, 0.64, 0.32), 0.055, 0.085, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), parent=root)
        _add_cyl(f"GD_PivotDot_{sx}", (sx * 0.485, 0.64, 0.32), 0.020, 0.008, mats["accent"], verts=20, rot=(0, math.pi / 2, 0), parent=root)
        # Side safety catch / rack rest post at front-middle
        _add_beveled_box(f"GD_StopPost_{sx}", (sx * 0.44, -0.02, 0.20), (0.058, 0.058, 0.32), mats["steel"], parent=root)
        _add_beveled_box(f"GD_StopBumper_{sx}", (sx * 0.44, -0.02, 0.365), (0.064, 0.080, 0.028), mats["rubber"], parent=root)

    # Pivoting curved upper-back support pad (hinged at Y = +0.40, Z = 0.48)
    back_pad_ctrl = create_empty("GD_BackPadCtrl", (0.0, 0.40, 0.48))
    _add_cyl("GD_BackAxle", (0.0, 0.0, 0.0), 0.018, 0.72, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), parent=back_pad_ctrl)
    _add_beveled_box(
        "GD_BackPad", (0.0, -0.04, 0.06), (0.48, 0.32, 0.085),
        mats["leather"], bevel_width=0.024, segments=4, rot=(math.radians(18), 0, 0), parent=back_pad_ctrl,
    )
    _add_beveled_box(
        "GD_BackPadPlate", (0.0, -0.02, 0.015), (0.44, 0.24, 0.026),
        mats["steel"], bevel_width=0.005, rot=(math.radians(18), 0, 0), parent=back_pad_ctrl,
    )

    # Pivoting hip-thrust lever arm assembly (hinged at rear axle Y = +0.64, Z = 0.32)
    # Local -Y extends forward toward athlete's hips (distance ~0.68m from pivot to hip crease!)
    belt_arm_ctrl = create_empty("GD_BeltArmCtrl", (0.0, 0.64, 0.32))
    _add_cyl("GD_MainAxle", (0.0, 0.0, 0.0), 0.022, 0.94, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), parent=belt_arm_ctrl)

    for sx in (-1, 1):
        # Twin sweeping steel lever beams flanking athlete outside hips (X = ±0.44m -> leaves glutes cleanly visible!)
        _add_beveled_box(
            f"GD_LeverBeam_{sx}", (sx * 0.44, -0.36, 0.04), (0.056, 0.78, 0.066),
            mats["steel"], bevel_width=0.008, parent=belt_arm_ctrl,
        )
        # Compact chrome grip handle at front tip of lever beam
        _add_cyl(
            f"GD_ArmHandle_{sx}", (sx * 0.40, -0.70, 0.14), 0.015, 0.18,
            mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=belt_arm_ctrl,
        )
        # Side plate-loading horn positioned rearward along lever (Y_local = -0.18) so plates NEVER block glutes!
        _add_cyl(
            f"GD_PlateHorn_{sx}", (sx * 0.58, -0.16, 0.04), 0.022, 0.26,
            mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=belt_arm_ctrl,
        )
        for pi in range(2):
            px = sx * (0.52 + pi * 0.050)
            _add_cyl(
                f"GD_Plate_{sx}_{pi}", (px, -0.16, 0.04), 0.165, 0.042,
                mats["rubber"], verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=belt_arm_ctrl,
            )
            _add_cyl(
                f"GD_PlateHub_{sx}_{pi}", (px, -0.16, 0.04), 0.044, 0.046,
                mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=belt_arm_ctrl,
            )
        # Vertical belt anchor stanchion & chrome buckle clip on each side of hips
        _add_beveled_box(
            f"GD_BeltPost_{sx}", (sx * 0.44, -0.68, 0.11), (0.044, 0.052, 0.14),
            mats["steel"], parent=belt_arm_ctrl,
        )
        _add_beveled_box(
            f"GD_BeltBuckle_{sx}", (sx * 0.30, -0.68, 0.175), (0.055, 0.065, 0.018),
            mats["chrome"], bevel_width=0.004, parent=belt_arm_ctrl,
        )

    # Wide padded contoured lap belt arching snugly across athlete's hip crease!
    _add_beveled_box(
        "GD_LapBeltCenter", (0.0, -0.68, 0.205), (0.44, 0.125, 0.034),
        mats["leather"], bevel_width=0.012, segments=4, parent=belt_arm_ctrl,
    )
    _add_beveled_box(
        "GD_LapBeltTrim", (0.0, -0.68, 0.224), (0.36, 0.018, 0.006),
        mats["accent"], bevel_width=0.002, segments=2, parent=belt_arm_ctrl,
    )
    for sx in (-1, 1):
        _add_beveled_box(
            f"GD_LapBeltStrap_{sx}", (sx * 0.33, -0.68, 0.165), (0.24, 0.088, 0.016),
            mats["rope"], bevel_width=0.004, rot=(0, sx * math.radians(24), 0), parent=belt_arm_ctrl,
        )

    return root, belt_arm_ctrl, back_pad_ctrl


def build_exercise_mat(location=(0.0, 0.18, 0.0), width=0.72, length=1.86, thickness=0.020):
    """Sleek matte dark obsidian gym exercise mat with subtle beveled edges & cyan end trim."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("GymMatRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box(
        "GymMat_Body", (0.0, 0.0, thickness * 0.5), (width, length, thickness),
        mats["rubber"], bevel_width=0.006, segments=3, parent=root,
    )
    for sy in (-1, 1):
        _add_beveled_box(
            f"GymMat_Trim_{sy}", (0.0, sy * (length * 0.47), thickness + 0.001), (width - 0.06, 0.012, 0.003),
            mats["accent"], bevel_width=0.001, segments=2, parent=root,
        )
    return root


def build_side_low_cable_tower(location=(-0.86, 0.0, 0.0)):
    """Commercial cable column positioned to the athlete's RIGHT (-X), facing +X toward athlete."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("SideCableTowerRoot", None)
    root.location = Vector(location)
    # Rotate +90 deg around Z so local +Y (front pulley/grab bar) points along world +X toward athlete!
    # Wait: R_z(-90 deg) maps (0, +1, 0) -> (+1, 0, 0)!
    root.rotation_euler = Euler((0.0, 0.0, -math.pi / 2), "XYZ")
    bpy.context.scene.collection.objects.link(root)

    _add_beveled_box("SCT_Base", (0.0, -0.10, 0.030), (0.64, 0.48, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"SCT_Post_{sx}", (sx * 0.24, -0.12, 0.99), (0.072, 0.072, 1.92), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"SCT_Rod_{sx}", (sx * 0.11, -0.14, 0.93), 0.011, 1.74, mats["chrome"], verts=16, bevel_width=0.001, parent=root)
    _add_beveled_box("SCT_TopBar", (0.0, -0.12, 1.94), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)

    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"SCT_Plate_{i}", (0.0, -0.14, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl(
        "SCT_Pin", (0.0, -0.075, 0.16 + 4 * 0.055), 0.011, 0.045,
        mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root,
    )

    # Vertical chrome side-stabilization handle rail on athlete-facing side (local Y = +0.18 -> world X = location.x + 0.18)
    _add_beveled_box("SCT_GrabBrkTop", (0.0, 0.04, 1.34), (0.048, 0.28, 0.048), mats["steel"], parent=root)
    _add_beveled_box("SCT_GrabBrkBot", (0.0, 0.04, 0.94), (0.048, 0.28, 0.048), mats["steel"], parent=root)
    _add_cyl(
        "SCT_GrabRail", (0.0, 0.18, 1.14), 0.017, 0.46,
        mats["chrome"], verts=20, bevel_width=0.003, parent=root,
    )

    # Low swivel pulley at Z = 0.16m facing +X
    _add_beveled_box("SCT_LowHousing", (0.0, 0.08, 0.16), (0.078, 0.34, 0.090), mats["steel"], parent=root)
    _add_cyl(
        "SCT_LowPulley", (0.0, 0.21, 0.16), 0.050, 0.022,
        mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root,
    )

    pulley_anchor = create_empty(
        "SCT_LowPulleyAnchor",
        (location[0] + 0.24, location[1], location[2] + 0.16),
    )
    return root, pulley_anchor


def build_side_ankle_cuff(parent_obj, local_offset=(0.0, 0.0, 0.040)):
    """Padded Velcro ankle strap cuff with medial (-X) chrome D-ring & cyan trim."""
    mats = get_gym_materials()
    cuff = create_empty("SideAnkleCuffRoot", local_offset, parent=parent_obj)
    _add_cyl("SideAnkleCuffBand", (0.0, 0.0, 0.0), 0.056, 0.072, mats["leather"], verts=24, bevel_width=0.008, parent=cuff)
    _add_cyl("SideAnkleCuffTrim", (0.0, 0.0, 0.0), 0.058, 0.012, mats["accent"], verts=24, bevel_width=0.002, parent=cuff)
    _add_cyl(
        "SideAnkleDRing", (-0.068, 0.0, 0.0), 0.014, 0.010,
        mats["chrome"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=cuff,
    )
    anchor = create_empty("SideAnkleCableAnchor", (-0.075, 0.0, 0.0), parent=cuff)
    return cuff, anchor


# ---------------------------------------------------------------------------
# 8 Quads & Glutes v2b Exercise Builders
# ---------------------------------------------------------------------------

def build_dumbbell_reverse_lunge(res=640, samples=16, frame_end=48):
    """1. Dumbbell Reverse Lunge: primary quads + glutes, secondary gluteus_medius + hamstrings + hip_adductors + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings", "abs"),
    )
    _paint_extra_muscle_zones(obj, secondary_extra=("gluteus_medius", "hip_adductors"))
    _set_secondary_strength(mat, 0.30)

    arm.location = Vector((0.0, 0.0, -0.015))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    db_l = build_hex_dumbbell("RevLungeDB_L", scale=1.00)
    db_r = build_hex_dumbbell("RevLungeDB_R", scale=1.00)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))

    # Front RIGHT foot (-X) stays planted flat; rear LEFT foot (+X) steps cleanly backward!
    ik["IK_Foot_R"].location = Vector((-0.16, -0.10, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))

    _kf_loop_loc(ik["IK_Foot_L"], (0.16, -0.10, 0.074), (0.16, 0.34, 0.106), (0.16, 0.56, 0.126))
    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (0.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (36.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (60.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (36.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (0.0, 0.0, 0.0))

    # Hips shift smoothly back and drop into 90/90 reverse lunge (front shin nearly vertical, rear knee hovering ~3cm!)
    _kf_loop_loc(arm, (0.0, -0.08, -0.015), (0.0, 0.08, -0.195), (0.0, 0.21, -0.445))

    _kf_loop_bone_rot(arm, "pelvis", (1, 0, 0), (4, 0, 0), (6, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (0, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (0, 0, 0), (1, 0, 0), (2, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (0, 0, 0), (-6, 0, 0), (-10, 0, 0))

    ik["Pole_Knee_R"].location = Vector((-0.18, -0.95, 0.55))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.18, -0.65, 0.50), (0.18, -0.35, 0.28), (0.18, -0.10, 0.14))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"IK_Hand_{side}"],
            (sx * 0.29, -0.07, 0.82),
            (sx * 0.29, 0.06, 0.635),
            (sx * 0.29, 0.17, 0.395),
        )
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.35, 0.21, 1.12),
            (sx * 0.35, 0.35, 0.94),
            (sx * 0.35, 0.46, 0.70),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.58), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (55 deg azimuth, 14 deg elevation)
    setup_camera((2.32, -1.56, 1.52), (0.0, 0.10, 0.86), lens=44.0)
    return scene, {"hero_frame": 25, "label": LABELS["dumbbell-reverse-lunge"]}


def build_dumbbell_static_split_squat(res=640, samples=16, frame_end=48):
    """2. Dumbbell Static Split Squat: primary quads + glutes, secondary gluteus_medius + hamstrings + hip_adductors."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings",),
    )
    _paint_extra_muscle_zones(obj, secondary_extra=("gluteus_medius", "hip_adductors"))
    _set_secondary_strength(mat, 0.32)

    a_top = (0.0, 0.02, -0.075)
    a_bot = (0.0, 0.04, -0.445)
    arm.location = Vector(a_top)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    db_l = build_hex_dumbbell("SplitSqDB_L", scale=1.00)
    db_r = build_hex_dumbbell("SplitSqDB_R", scale=1.00)
    _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))
    _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.03), local_rot_deg=(0, 0, 90))

    # Fixed staggered hip-width stance: front RIGHT foot flat, rear LEFT foot fixed on ball of foot!
    ik["IK_Foot_R"].location = Vector((-0.16, -0.32, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))

    ik["IK_Foot_L"].location = Vector((0.16, 0.42, 0.126))
    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(46.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (46.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (54.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (62.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (54.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (46.0, 0.0, 0.0))

    # Straight-down elevator hip path
    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    # Steady ~10 deg natural athletic torso lean
    _kf_loop_bone_rot(arm, "pelvis", (5, 0, 0), (5, 0, 0), (6, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (2, 0, 0), (3, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (2, 0, 0), (2, 0, 0), (2, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-8, 0, 0), (-9, 0, 0), (-10, 0, 0))

    ik["Pole_Knee_R"].location = Vector((-0.18, -1.02, 0.55))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.18, -0.35, 0.45), (0.18, -0.25, 0.28), (0.18, -0.16, 0.13))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"IK_Hand_{side}"],
            (sx * 0.29, -0.02, 0.76),
            (sx * 0.29, -0.01, 0.575),
            (sx * 0.29, 0.00, 0.39),
        )
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.35, 0.26, 1.06),
            (sx * 0.35, 0.27, 0.875),
            (sx * 0.35, 0.28, 0.69),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.58), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (58 deg azimuth, 14 deg elevation)
    setup_camera((2.36, -1.46, 1.48), (0.0, 0.04, 0.84), lens=44.0)
    return scene, {"hero_frame": 25, "label": LABELS["dumbbell-static-split-squat"]}


def build_smith_machine_split_squat(res=640, samples=16, frame_end=48):
    """3. Smith Machine Split Squat: primary quads + glutes, secondary hamstrings + hip_adductors + gluteus_medius."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("quads", "glutes"),
        secondary_muscles=("hamstrings",),
    )
    _paint_extra_muscle_zones(obj, secondary_extra=("hip_adductors", "gluteus_medius"))
    _set_secondary_strength(mat, 0.32)

    bar_y = 0.06
    _, bar_ctrl = build_smith_machine(bar_y=bar_y, safety_z=0.52, height=2.12, with_hip_pad=False, plate_radius=0.200)

    a_top = (0.0, 0.03, -0.065)
    a_bot = (0.0, 0.06, -0.445)
    arm.location = Vector(a_top)
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Fixed staggered split stance inside Smith machine: front RIGHT foot slightly ahead of bar plumb line!
    ik["IK_Foot_R"].location = Vector((-0.17, -0.28, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 4.0))

    ik["IK_Foot_L"].location = Vector((0.17, 0.45, 0.126))
    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(46.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (46.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (54.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (62.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (54.0, 0.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (46.0, 0.0, 0.0))

    ik["Pole_Knee_R"].location = Vector((-0.20, -1.00, 0.56))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.19, -0.35, 0.45), (0.19, -0.24, 0.28), (0.19, -0.14, 0.13))

    # Guided vertical Smith bar path across upper traps
    b_top = (0.0, bar_y, 1.375)
    b_bot = (0.0, bar_y, 0.995)
    _kf_loop_loc(bar_ctrl, b_top, _lerp3(b_top, b_bot, 0.5), b_bot)

    _kf_loop_loc(arm, a_top, _lerp3(a_top, a_bot, 0.5), a_bot)

    _kf_loop_bone_rot(arm, "pelvis", (2, 0, 0), (3, 0, 0), (4, 0, 0))
    _kf_loop_bone_rot(arm, "spine_01", (1, 0, 0), (2, 0, 0), (3, 0, 0))
    _kf_loop_bone_rot(arm, "spine_02", (1, 0, 0), (1, 0, 0), (2, 0, 0))
    _kf_loop_bone_rot(arm, "neck_01", (-3, 0, 0), (-5, 0, 0), (-7, 0, 0))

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

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.58), (25, 2.20), (37, 1.58), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right (55 deg azimuth, 15 deg elevation) — clean headroom above Smith top bar
    setup_camera((2.82, -1.96, 1.72), (0.0, 0.08, 1.04), lens=44.0)
    return scene, {"hero_frame": 25, "label": LABELS["smith-machine-split-squat"]}


def build_hip_adduction_machine_exercise(res=640, samples=16, frame_end=48):
    """4. Seated Hip Adduction Machine: primary hip_adductors, secondary quads + glutes."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=(),
        secondary_muscles=("quads", "glutes"),
    )
    _paint_extra_muscle_zones(obj, primary_extra=("hip_adductors",))
    _set_secondary_strength(mat, 0.18)

    _, lever_l, lever_r = build_hip_adduction_machine(pivot_y=0.04, pivot_z=0.54)

    arm.location = Vector((0.0, 0.05, -0.425))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)
    # Calibrated seated-knee pole angles so knees track strictly above ankles (zero inward valgus or shin crossing!)
    set_pole_angle(arm, "calf_l", -142.0)
    set_pole_angle(arm, "calf_r", -38.0)

    # Upright neutral spine resting flat against backrest
    set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-1, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

    # Hands gripping side stabilization handles firmly
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].location = Vector((0.31, -0.02, 0.52))
    ik["IK_Hand_R"].location = Vector((-0.31, -0.02, 0.52))
    ik["Pole_Elbow_L"].location = Vector((0.40, 0.30, 0.86))
    ik["Pole_Elbow_R"].location = Vector((-0.40, 0.30, 0.86))

    # Parent feet & knee poles directly to the twin pivoting INNER-thigh-pad levers!
    ik["IK_Foot_L"].parent = lever_l
    ik["IK_Foot_L"].location = Vector((0.015, -0.42, -0.345))
    ik["Pole_Knee_L"].parent = lever_l
    ik["Pole_Knee_L"].location = Vector((0.01, -0.85, 0.25))

    ik["IK_Foot_R"].parent = lever_r
    ik["IK_Foot_R"].location = Vector((-0.015, -0.42, -0.345))
    ik["Pole_Knee_R"].parent = lever_r
    ik["Pole_Knee_R"].location = Vector((-0.01, -0.85, 0.25))

    # Symmetrical ADDUCTION arc: start WIDE open (±37 deg = ~74 deg total stretch, F1) -> squeeze INWARD cleanly (±4.5 deg, F25)!
    _kf_loop_rot(lever_l, (0.0, 0.0, 37.0), (0.0, 0.0, 21.0), (0.0, 0.0, 4.5))
    _kf_loop_rot(lever_r, (0.0, 0.0, -37.0), (0.0, 0.0, -21.0), (0.0, 0.0, -4.5))

    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 37.0))
    fr_emp, fr_rest = _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -37.0))
    for emp, rmat, sgn in ((fl_emp, fl_rest, 1.0), (fr_emp, fr_rest, -1.0)):
        _keyframe_foot_rot(emp, rmat, 1, (0.0, 0.0, sgn * 37.0))
        _keyframe_foot_rot(emp, rmat, 13, (0.0, 0.0, sgn * 21.0))
        _keyframe_foot_rot(emp, rmat, 25, (0.0, 0.0, sgn * 4.5))
        _keyframe_foot_rot(emp, rmat, 37, (0.0, 0.0, sgn * 21.0))
        _keyframe_foot_rot(emp, rmat, 49, (0.0, 0.0, sgn * 37.0))

    keyframe_muscle_pulse(mat, [(1, 1.45), (13, 1.95), (25, 2.55), (37, 1.95), (49, 1.45)])
    smooth_all_actions()

    # 3/4 front-right (38 deg azimuth, 18 deg elevation) — frames full weight stack + wide-to-midline adduction clearly!
    setup_camera((1.66, -2.14, 1.54), (-0.16, -0.10, 0.66), lens=45.0)
    return scene, {"hero_frame": 25, "label": LABELS["hip-adduction-machine"]}


def build_glute_drive_machine_exercise(res=640, samples=16, frame_end=48):
    """5. Glute Drive Hip Thrust Machine: primary glutes, secondary hamstrings + quads + gluteus_medius."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("hamstrings", "quads"),
    )
    _paint_extra_muscle_zones(obj, primary_extra=("gluteus_medius",))
    _set_secondary_strength(mat, 0.22)

    _, belt_arm_ctrl, back_pad_ctrl = build_glute_drive_machine()

    # Torso hinges cleanly around upper-back pad pivot (spine_03 at z_local = 1.28 pinned near (0, +0.34, 0.56))
    def _arm_pose_for_deg(deg):
        rad = math.radians(deg)
        py_piv, pz_piv = 0.34, 0.565
        z_local = 1.28
        return (0.0, py_piv - z_local * math.sin(rad), pz_piv - z_local * math.cos(rad))

    a_bot = _arm_pose_for_deg(48.0)
    a_mid = _arm_pose_for_deg(68.0)
    a_top = _arm_pose_for_deg(88.0)

    arm.location = Vector(a_top)
    arm.rotation_euler = Euler((-math.radians(88.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    _kf_loop_loc(arm, a_bot, a_mid, a_top)
    _kf_loop_rot(arm, (-48.0, 0.0, 0.0), (-68.0, 0.0, 0.0), (-88.0, 0.0, 0.0))

    # Chin gently tucked, ribs down throughout
    _kf_loop_bone_rot(arm, "neck_01", (22, 0, 0), (26, 0, 0), (30, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))

    # Pivoting back pad follows upper-back angle smoothly
    _kf_loop_rot(back_pad_ctrl, (26.0, 0.0, 0.0), (14.0, 0.0, 0.0), (2.0, 0.0, 0.0))

    # Feet planted flat on angled 12-deg footplate (vertical shins at tabletop lockout!)
    ik["IK_Foot_L"].location = Vector((0.19, -0.44, 0.178))
    ik["IK_Foot_R"].location = Vector((-0.19, -0.44, 0.178))
    _pin_foot_world_rot(arm, "l", euler_deg=(-12.0, 0.0, 6.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(-12.0, 0.0, -6.0))

    ik["Pole_Knee_L"].location = Vector((0.22, -0.48, 1.32))
    ik["Pole_Knee_R"].location = Vector((-0.22, -0.48, 1.32))

    # Belt lever arm hugs hip crease snugly from bottom hinge (+11 deg) to tabletop lockout (-9.5 deg)!
    _kf_loop_rot(belt_arm_ctrl, (11.0, 0.0, 0.0), (1.0, 0.0, 0.0), (-9.5, 0.0, 0.0))

    # Hands gripping the chrome handles on the lever arm beside hips
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_L"].parent = belt_arm_ctrl
    ik["IK_Hand_L"].location = Vector((0.40, -0.70, 0.14))
    ik["IK_Hand_R"].parent = belt_arm_ctrl
    ik["IK_Hand_R"].location = Vector((-0.40, -0.70, 0.14))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        ik[f"Pole_Elbow_{side}"].parent = belt_arm_ctrl
        ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.52, -0.42, 0.04))

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.78), (25, 2.45), (37, 1.78), (49, 1.25)])
    smooth_all_actions()

    # 3/4 front-right (58-62 deg azimuth, 14 deg elevation) — showcases lap belt, pivoting back pad, & glowing glutes!
    setup_camera((2.40, -1.30, 1.16), (0.0, -0.02, 0.50), lens=45.0)
    return scene, {"hero_frame": 25, "label": LABELS["glute-drive-machine"]}


def build_smith_machine_hip_thrust(res=640, samples=16, frame_end=48):
    """6. Smith Machine Hip Thrust: primary glutes, secondary hamstrings + quads + abs."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("hamstrings", "quads", "abs"),
    )
    _set_secondary_strength(mat, 0.22)

    # Smith machine with foam hip pad & compact plates; perpendicular bench anchored right behind bar!
    bar_y = 0.00
    _, bar_ctrl = build_smith_machine(
        bar_y=bar_y, safety_z=0.30, height=1.72, with_hip_pad=True, plate_radius=0.155, rear_offset=0.68,
    )
    build_flat_bench(location=(0.0, 0.44, 0.0), rot_z=math.pi / 2)

    # Slight scapular roll along bench edge (py_piv 0.25 -> 0.30) keeps hip crease dead-center on vertical Smith rail Y=0!
    def _arm_pose_for_deg(deg, py_piv):
        rad = math.radians(deg)
        pz_piv = 0.505
        z_local = 1.28
        return (0.0, py_piv - z_local * math.sin(rad), pz_piv - z_local * math.cos(rad))

    a_bot = _arm_pose_for_deg(46.0, 0.24)
    a_mid = _arm_pose_for_deg(67.0, 0.275)
    a_top = _arm_pose_for_deg(88.0, 0.30)

    arm.location = Vector(a_top)
    arm.rotation_euler = Euler((-math.radians(88.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    _kf_loop_loc(arm, a_bot, a_mid, a_top)
    _kf_loop_rot(arm, (-46.0, 0.0, 0.0), (-67.0, 0.0, 0.0), (-88.0, 0.0, 0.0))

    _kf_loop_bone_rot(arm, "neck_01", (24, 0, 0), (26, 0, 0), (30, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (2, 0, 0))

    # Feet flat shoulder-width for strictly vertical shins at tabletop lockout
    ik["IK_Foot_L"].location = Vector((0.19, -0.45, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.19, -0.45, 0.074))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 6.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -6.0))

    ik["Pole_Knee_L"].location = Vector((0.22, -0.49, 1.25))
    ik["Pole_Knee_R"].location = Vector((-0.22, -0.49, 1.25))

    # Strictly vertical Smith bar path over hip crease
    _kf_loop_loc(bar_ctrl, (0.0, bar_y, 0.405), (0.0, bar_y, 0.510), (0.0, bar_y, 0.615))

    # Hands locked cleanly on Smith bar outside foam hip pad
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

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.78), (25, 2.45), (37, 1.78), (49, 1.25)])
    smooth_all_actions()

    # 3/4 front-right (58 deg azimuth, 15 deg elevation) — frames full Smith top bar, bench, & glowing glutes!
    setup_camera((2.80, -1.62, 1.48), (0.0, 0.08, 0.78), lens=44.0)
    return scene, {"hero_frame": 25, "label": LABELS["smith-machine-hip-thrust"]}


def build_dumbbell_glute_bridge(res=640, samples=16, frame_end=48):
    """7. Weighted Dumbbell Glute Bridge: primary glutes, secondary hamstrings + abs + gluteus_medius."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("glutes",),
        secondary_muscles=("hamstrings", "abs"),
    )
    _paint_extra_muscle_zones(obj, secondary_extra=("gluteus_medius",))
    _set_secondary_strength(mat, 0.35)

    mat_h = 0.020
    build_exercise_mat(location=(0.0, 0.24, 0.0), width=0.74, length=1.88, thickness=mat_h)

    # Rigid torso pivots around upper-back/shoulder contact on mat (z_local = 1.40 anchored at Y = +0.62, Z = 0.125)
    # R_x(-theta): theta=90 deg is flat supine on mat; theta=118 deg bridges pelvis straight up into shoulder-hip-knee line!
    def _bridge_arm_loc(deg):
        rad = math.radians(deg)
        py_sh, pz_sh = 0.62, 0.125
        z_local = 1.40
        return (0.0, py_sh - z_local * math.sin(rad), pz_sh - z_local * math.cos(rad))

    a_bot = _bridge_arm_loc(90.0)
    a_mid = _bridge_arm_loc(104.0)
    a_top = _bridge_arm_loc(118.0)

    arm.location = Vector(a_top)
    arm.rotation_euler = Euler((-math.radians(118.0), 0.0, 0.0), "XYZ")
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    _kf_loop_loc(arm, a_bot, a_mid, a_top)
    _kf_loop_rot(arm, (-90.0, 0.0, 0.0), (-104.0, 0.0, 0.0), (-118.0, 0.0, 0.0))

    # Keep head & cervical spine resting comfortably on the mat as chest/hips bridge up!
    _kf_loop_bone_rot(arm, "neck_01", (6, 0, 0), (16, 0, 0), (26, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (1, 0, 0))

    # Feet planted flat hip-width on the mat (shins near-vertical at bridge peak!)
    foot_z = mat_h + 0.074
    ik["IK_Foot_L"].location = Vector((0.17, -0.22, foot_z))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.22, foot_z))
    _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 0.0, 4.0))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, -4.0))

    ik["Pole_Knee_L"].location = Vector((0.20, -0.26, 1.25))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.26, 1.25))

    # Single commercial hex dumbbell resting cleanly atop anterior hip crease (tracks pelvis normal!)
    db_ctrl = create_empty("BridgeDBCtrl", (0.0, 0.24, 0.495))
    db = build_hex_dumbbell("BridgeDumbbell", scale=1.16)
    _attach_prop(db, db_ctrl, local_offset=(0.0, 0.0, 0.0), local_rot_deg=(0, 0, 0))

    _kf_loop_loc(db_ctrl, (0.0, 0.18, 0.300), (0.0, 0.21, 0.400), (0.0, 0.24, 0.495))
    _kf_loop_rot(db_ctrl, (0.0, 0.0, 0.0), (-14.0, 0.0, 0.0), (-28.0, 0.0, 0.0))

    # Both hands stabilize the dumbbell heads/collars cleanly on pelvis
    set_finger_grip(arm, "l", 0.72)
    set_finger_grip(arm, "r", 0.72)
    ik["IK_Hand_L"].parent = db_ctrl
    ik["IK_Hand_L"].location = Vector((0.175, 0.0, 0.005))
    ik["IK_Hand_R"].parent = db_ctrl
    ik["IK_Hand_R"].location = Vector((-0.175, 0.0, 0.005))
    for side, sx in (("L", 1.0), ("R", -1.0)):
        _kf_loop_loc(
            ik[f"Pole_Elbow_{side}"],
            (sx * 0.34, 0.48, 0.08),
            (sx * 0.34, 0.48, 0.11),
            (sx * 0.34, 0.48, 0.14),
        )

    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.68), (25, 2.35), (37, 1.68), (49, 1.15)])
    smooth_all_actions()

    # 3/4 front-right low (58 deg azimuth, 16 deg elevation)
    setup_camera((1.92, -1.04, 0.92), (0.0, 0.18, 0.30), lens=46.0)
    return scene, {"hero_frame": 25, "label": LABELS["dumbbell-glute-bridge"]}


def build_cable_hip_abduction(res=640, samples=16, frame_end=48):
    """8. Standing Cable Hip Abduction: primary gluteus_medius, secondary gluteus_maximus + obliques."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=(),
        secondary_muscles=("glutes", "obliques"),
    )
    _paint_extra_muscle_zones(obj, primary_extra=("gluteus_medius",))
    _set_secondary_strength(mat, 0.42)

    _, pulley_anchor = build_side_low_cable_tower(location=(-0.86, 0.0, 0.0))

    # Tall upright posture standing side-on to low cable tower on athlete's RIGHT (-X)
    arm.location = Vector((0.0, 0.0, -0.018))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)
    _init_limb_poles(arm)

    # Zero lateral trunk lean, level pelvis, braced neutral spine
    set_pose_bone_rot(arm, "pelvis", (1, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (0, 0, 0))

    # Inside RIGHT hand (-X) grips vertical stabilization rail on cable tower (X = -0.68, Y = 0.0, Z = 1.18)
    set_finger_grip(arm, "r", 0.92)
    ik["IK_Hand_R"].location = Vector((-0.66, 0.00, 1.18))
    ik["Pole_Elbow_R"].location = Vector((-0.44, 0.28, 1.08))

    # Outside LEFT hand (+X) rests naturally on waist/hip for balance & pelvic cue
    set_finger_grip(arm, "l", 0.45)
    ik["IK_Hand_L"].location = Vector((0.20, -0.03, 1.00))
    ik["Pole_Elbow_L"].location = Vector((0.46, 0.10, 1.18))

    # Standing inside RIGHT foot (-X) planted solidly flat with soft knee
    ik["IK_Foot_R"].location = Vector((-0.14, 0.02, 0.074))
    _pin_foot_world_rot(arm, "r", euler_deg=(0.0, 0.0, 0.0))
    ik["Pole_Knee_R"].location = Vector((-0.16, -0.62, 0.52))

    # Outside working LEFT ankle (+X) wears padded ankle cuff clipped to taut low cable!
    _, cuff_anchor = build_side_ankle_cuff(ik["IK_Foot_L"], local_offset=(0.0, 0.0, 0.04))
    mats = get_gym_materials()
    create_dynamic_segment("AbductionCableLine", pulley_anchor, cuff_anchor, 0.0045, mats["cable"])

    # Clean ~40 deg lateral hip abduction sweep along constant-radius pendulum arc (razor-straight knee, toes forward!)
    _kf_loop_loc(ik["IK_Foot_L"], (0.01, -0.10, 0.088), (0.355, -0.065, 0.106), (0.678, -0.04, 0.278))
    _kf_loop_loc(ik["Pole_Knee_L"], (0.06, -0.70, 0.52), (0.28, -0.70, 0.56), (0.54, -0.70, 0.64))

    fl_emp, fl_rest = _pin_foot_world_rot(arm, "l", euler_deg=(0.0, 4.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 1, (0.0, 4.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 13, (0.0, -14.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 25, (0.0, -32.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 37, (0.0, -14.0, 0.0))
    _keyframe_foot_rot(fl_emp, fl_rest, 49, (0.0, 4.0, 0.0))

    keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.78), (25, 2.45), (37, 1.78), (49, 1.25)])
    smooth_all_actions()

    # 3/4 front-right (32 deg azimuth, 14 deg elevation) — clean headroom above tower top bar + full lateral leg sweep!
    setup_camera((1.62, -2.58, 1.60), (-0.10, 0.0, 0.98), lens=44.0)
    return scene, {"hero_frame": 25, "label": LABELS["cable-hip-abduction"]}


BUILDERS = {
    "dumbbell-reverse-lunge": build_dumbbell_reverse_lunge,
    "dumbbell-static-split-squat": build_dumbbell_static_split_squat,
    "smith-machine-split-squat": build_smith_machine_split_squat,
    "hip-adduction-machine": build_hip_adduction_machine_exercise,
    "glute-drive-machine": build_glute_drive_machine_exercise,
    "smith-machine-hip-thrust": build_smith_machine_hip_thrust,
    "dumbbell-glute-bridge": build_dumbbell_glute_bridge,
    "cable-hip-abduction": build_cable_hip_abduction,
}


# ---------------------------------------------------------------------------
# QA Contact Sheet, Encoding & Manifest Verification
# ---------------------------------------------------------------------------

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_font(size, bold=True):
    from PIL import ImageFont
    paths = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        if bold
        else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    )
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_4frame_qa_sheet(rows_data, output_path, header_title, panel_size=260):
    """4-keyframe-per-exercise labeled studio QA contact sheet across all 8 exercises."""
    from PIL import Image, ImageDraw
    pad = 16
    gap = 8
    label_h = 30
    header_h = 62
    row_h = label_h + panel_size + 14
    total_w = pad * 2 + 4 * panel_size + 3 * gap
    total_h = header_h + len(rows_data) * row_h + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_hdr = _load_font(20, bold=True)
    f_sub = _load_font(12, bold=False)
    f_lbl = _load_font(15, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([pad, 16, pad + 5, 44], fill=(0, 229, 255))
    draw.text((pad + 16, 17), header_title, fill=(242, 246, 255), font=f_hdr)
    draw.text((total_w - pad, 22), f"{len(rows_data)} EXERCISES  •  F01 / F13 / F25 / F37", fill=(130, 148, 175), font=f_sub, anchor="ra")

    tags = ("START F01", "MID F13", "PEAK F25", "RET F37")
    for idx, (ex_id, label, frame_paths) in enumerate(rows_data):
        y0 = header_h + idx * row_h
        draw.text((pad + 2, y0 + 6), f"{idx + 1:02d}. {label}  ({ex_id})", fill=(235, 242, 255), font=f_lbl)
        for j, (tag, fpath) in enumerate(zip(tags, frame_paths)):
            px = pad + j * (panel_size + gap)
            py = y0 + label_h
            img = Image.open(fpath).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            draw.rectangle([px - 1, py - 1, px + panel_size, py + panel_size], outline=(35, 44, 61), width=1)
            canvas.paste(img, (px, py))
            draw.rectangle([px + 4, py + 4, px + 78, py + 22], fill=(8, 12, 18))
            draw.text((px + 9, py + 7), tag, fill=(0, 229, 255), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})", flush=True)


def _ffprobe_verify(mp4_path):
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name,profile,level,pix_fmt:format=duration",
            "-of", "json",
            mp4_path,
        ],
        text=True,
    )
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


def _run_blender_single(args):
    ex_id = args.exercise
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=args.res, samples=args.samples, frame_end=args.frames)
    hero_f = meta["hero_frame"]

    if args.mode == "preflight":
        out_dir = f"/tmp/preflight_qg_v2b/{ex_id}"
        os.makedirs(out_dir, exist_ok=True)
        for fnum in CONTACT_FRAMES:
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(out_dir, f"f{fnum:02d}.png")
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s", flush=True)
    elif args.mode == "full":
        seq_dir = f"/tmp/render_qg_v2b_{ex_id}"
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene.frame_start = 1
        scene.frame_end = args.frames
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        os.makedirs(MEDIA_EXERCISES_DIR, exist_ok=True)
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

        qa_dir = f"/tmp/qa_qg_v2b/{ex_id}"
        os.makedirs(qa_dir, exist_ok=True)
        for fnum in CONTACT_FRAMES:
            src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
            shutil.copy2(src, os.path.join(qa_dir, f"f{fnum:02d}.png"))

        peak_png = os.path.join(seq_dir, f"frame_{hero_f:04d}.png")
        thumb_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "python3", "-c",
                f"from PIL import Image; Image.open({peak_png!r}).convert('RGB').save({thumb_dst!r}, 'WEBP', quality=82, method=6)",
            ],
            check=True,
        )
        shutil.rmtree(seq_dir, ignore_errors=True)
        print(
            f"FULL_DONE {ex_id}: render={dt_render:.2f}s mp4={os.path.getsize(mp4_dst)}B thumb={os.path.getsize(thumb_dst)}B",
            flush=True,
        )


def _run_batch_driver(args):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from PIL import Image

    blender_bin = args.blender
    exercises = [x.strip() for x in args.exercises.split(",") if x.strip()] if args.exercises else list(EXERCISE_IDS)
    script_path = os.path.abspath(__file__)

    if args.mode in ("preflight", "full"):
        res = 320 if args.mode == "preflight" else 640
        samples = 8 if args.mode == "preflight" else 16
        threads = max(1, (os.cpu_count() or 8) // args.workers)

        def run_one(ex_id):
            cmd = [
                blender_bin, "--background", "--threads", str(threads),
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
        rows_data = []
        for ex_id in EXERCISE_IDS:
            fpaths = [f"/tmp/preflight_qg_v2b/{ex_id}/f{fnum:02d}.png" for fnum in CONTACT_FRAMES]
            if all(os.path.exists(p) for p in fpaths):
                rows_data.append((ex_id, LABELS[ex_id], fpaths))
        build_4frame_qa_sheet(
            rows_data,
            PREFLIGHT_SHEET_PATH,
            "PREFLIGHT QA v2b  •  QUADS & GLUTES (320x320 @ 8spp)",
            panel_size=260,
        )
    elif args.mode in ("full", "finalize"):
        rows_data = []
        for ex_id in EXERCISE_IDS:
            qa_dir = f"/tmp/qa_qg_v2b/{ex_id}"
            os.makedirs(qa_dir, exist_ok=True)
            mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
            fpaths = []
            for fnum in CONTACT_FRAMES:
                fp = os.path.join(qa_dir, f"f{fnum:02d}.png")
                if not os.path.exists(fp) and os.path.exists(mp4_path):
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-i", mp4_path,
                            "-vf", f"select=eq(n\\,{fnum - 1})",
                            "-vframes", "1", fp,
                        ],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                fpaths.append(fp)
            if all(os.path.exists(p) for p in fpaths):
                rows_data.append((ex_id, LABELS[ex_id], fpaths))
        if len(rows_data) == len(EXERCISE_IDS):
            build_4frame_qa_sheet(
                rows_data,
                QA_SHEET_PATH,
                "FINAL STUDIO QA v2b  •  QUADS & GLUTES (640x640 • 48f @ 24fps)",
                panel_size=260,
            )

        manifest = []
        for ex_id in EXERCISE_IDS:
            mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
            thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
            if not (os.path.exists(mp4_path) and os.path.exists(thumb_path)):
                continue
            probe = _ffprobe_verify(mp4_path)
            assert probe["codec"] == "h264" and probe["profile"] == "High" and probe["level"] == 41, f"Bad codec {ex_id}: {probe}"
            assert probe["pix_fmt"] == "yuv420p" and probe["width"] == 640 and probe["height"] == 640, f"Bad geom {ex_id}: {probe}"
            assert probe["nb_frames"] == 48 and probe["fps"] == "24/1" and probe["durationMs"] == 2000, f"Bad timing {ex_id}: {probe}"
            im = Image.open(thumb_path)
            assert im.size == (640, 640) and im.format == "WEBP", f"Bad thumb {ex_id}: {im.size} {im.format}"
            manifest.append({
                "id": ex_id,
                "mp4Path": mp4_path,
                "mp4Bytes": os.path.getsize(mp4_path),
                "mp4Sha256": _sha256(mp4_path),
                "thumbPath": thumb_path,
                "thumbBytes": os.path.getsize(thumb_path),
                "thumbSha256": _sha256(thumb_path),
                "durationMs": probe["durationMs"],
                "width": probe["width"],
                "height": probe["height"],
            })
        if len(manifest) == len(EXERCISE_IDS):
            with open(MANIFEST_PATH, "w") as f:
                json.dump(manifest, f, indent=2)
            print(f"MANIFEST_SAVED {MANIFEST_PATH} ({len(manifest)} entries verified)", flush=True)


def main():
    if _in_blender():
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        p = argparse.ArgumentParser()
        p.add_argument("--mode", required=True, choices=["preflight", "full"])
        p.add_argument("--exercise", required=True, choices=EXERCISE_IDS)
        p.add_argument("--res", type=int, default=640)
        p.add_argument("--samples", type=int, default=16)
        p.add_argument("--frames", type=int, default=48)
        _run_blender_single(p.parse_args(argv))
    else:
        p = argparse.ArgumentParser()
        p.add_argument("--mode", required=True, choices=["preflight", "full", "finalize"])
        p.add_argument("--blender", default=BLENDER_BIN)
        p.add_argument("--workers", type=int, default=2)
        p.add_argument("--exercises", default="", help="Optional comma-separated subset of exercise IDs")
        _run_batch_driver(p.parse_args())


if __name__ == "__main__":
    main()
