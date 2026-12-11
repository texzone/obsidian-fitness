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

EXERCISE_IDS = [
    "single-leg-dumbbell-rdl",
    "barbell-stiff-leg-deadlift",
    "barbell-good-morning",
    "smith-machine-good-morning",
    "kickstand-dumbbell-rdl",
    "cable-romanian-deadlift",
    "single-leg-seated-leg-curl",
    "standing-single-leg-curl-machine",
    "assisted-nordic-hamstring-curl",
    "smith-machine-standing-calf-raise",
    "donkey-calf-raise-machine",
    "single-leg-dumbbell-calf-raise",
    "smith-machine-seated-calf-raise",
]

LABELS = {
    "single-leg-dumbbell-rdl": "SINGLE-LEG DUMBBELL RDL",
    "barbell-stiff-leg-deadlift": "BARBELL STIFF-LEG DEADLIFT",
    "barbell-good-morning": "BARBELL GOOD MORNING",
    "smith-machine-good-morning": "SMITH MACHINE GOOD MORNING",
    "kickstand-dumbbell-rdl": "B-STANCE (KICKSTAND) DB RDL",
    "cable-romanian-deadlift": "CABLE ROMANIAN DEADLIFT",
    "single-leg-seated-leg-curl": "SINGLE-LEG SEATED LEG CURL",
    "standing-single-leg-curl-machine": "STANDING LEG CURL MACHINE",
    "assisted-nordic-hamstring-curl": "ASSISTED NORDIC HAMSTRING CURL",
    "smith-machine-standing-calf-raise": "SMITH MACHINE STANDING CALF RAISE",
    "donkey-calf-raise-machine": "DONKEY CALF RAISE MACHINE",
    "single-leg-dumbbell-calf-raise": "SINGLE-LEG DUMBBELL CALF RAISE",
    "smith-machine-seated-calf-raise": "SMITH MACHINE SEATED CALF RAISE",
}

MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
MANIFEST_PATH = os.path.join(SLICE_DIR, "hamstrings_calves_v2_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_hamstrings_calves_v2.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_hamstrings_calves_v2.png"
CONTACT_FRAMES = [1, 13, 25, 37]


def _in_blender():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


if _in_blender():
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

    SAMPLE_FRAMES = [1, 7, 13, 19, 25, 31, 37, 43, 49]

    def _set_secondary_glow(mat, val):
        node = mat.node_tree.nodes.get("SecondaryGlowStrength")
        if node:
            node.outputs[0].default_value = val

    def _set_all_poles_standard(arm):
        for b in ("lowerarm_l", "lowerarm_r", "calf_l", "calf_r"):
            set_pole_angle(arm, b, -90.0)

    def _attach_prop(prop, target_obj, offset=(0, 0, 0), rot_deg=(0, 0, 0)):
        prop.parent = target_obj
        prop.location = Vector(offset)
        prop.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")

    def _build_weight_stack(prefix, root, loc, plates=12, pin_idx=6, pin_side_y=-1):
        mats = get_gym_materials()
        x0, y0, z0 = loc
        _add_beveled_box(f"{prefix}_Base", (x0, y0, z0 + 0.03), (0.56, 0.36, 0.06), mats["steel"], 0.007, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"{prefix}_Post_{sx}", (x0 + sx * 0.22, y0, z0 + 0.78), (0.062, 0.062, 1.50), mats["steel"], 0.006, parent=root)
            _add_cyl(f"{prefix}_Rod_{sx}", (x0 + sx * 0.10, y0, z0 + 0.76), 0.010, 1.42, mats["chrome"], 16, bevel_width=0.001, parent=root)
        _add_beveled_box(f"{prefix}_Top", (x0, y0, z0 + 1.53), (0.52, 0.08, 0.07), mats["steel"], 0.007, parent=root)
        for i in range(plates):
            pz = z0 + 0.14 + i * 0.052
            _add_beveled_box(f"{prefix}_Pl_{i}", (x0, y0, pz), (0.31, 0.105, 0.040), mats["rubber"], 0.004, segments=2, parent=root)
        _add_cyl(f"{prefix}_Pin", (x0, y0 + pin_side_y * 0.06, z0 + 0.14 + pin_idx * 0.052), 0.010, 0.042, mats["accent"],
                 16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    def _build_olympic_barbell(bar_ctrl, plate_pairs=((0.225, 0.050), (0.185, 0.038)), shaft_len=1.34, with_pad=False):
        mats = get_gym_materials()
        _add_cyl("Bar_Shaft", (0, 0, 0), 0.0145, shaft_len, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
        if with_pad:
            _add_cyl("Bar_FoamPad", (0, 0, 0), 0.042, 0.44, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.012, parent=bar_ctrl)
        for sx in (-1, 1):
            sleeve_start = shaft_len * 0.5
            _add_cyl(f"Bar_Shoulder_{sx}", (sx * (sleeve_start + 0.015), 0, 0), 0.034, 0.030, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            _add_cyl(f"Bar_Sleeve_{sx}", (sx * (sleeve_start + 0.18), 0, 0), 0.0245, 0.32, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
            x_cur = sleeve_start + 0.034
            for idx, (rad, thick) in enumerate(plate_pairs):
                cx = sx * (x_cur + thick * 0.5)
                _add_cyl(f"Bar_Plate_{sx}_{idx}", (cx, 0, 0), rad, thick, mats["rubber"], 36, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=bar_ctrl)
                _add_cyl(f"Bar_PlateHub_{sx}_{idx}", (cx, 0, 0), 0.052, thick + 0.003, mats["steel"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
                if idx == 0:
                    _add_cyl(f"Bar_Ring_{sx}", (sx * (x_cur + thick + 0.001), 0, 0), rad * 0.40, 0.004, mats["chrome"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=bar_ctrl)
                x_cur += thick + 0.006
            _add_cyl(f"Bar_Collar_{sx}", (sx * (x_cur + 0.020), 0, 0), 0.036, 0.036, mats["steel"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

    def _build_smith_frame(prefix="SM", rail_x=0.64, rail_y=-0.02, safety_z=0.55):
        mats = get_gym_materials()
        root = create_empty(f"{prefix}_SmithRoot", (0, 0, 0))
        for sx in (-1, 1):
            _add_beveled_box(f"{prefix}_BaseSide_{sx}", (sx * 0.72, rail_y + 0.08, 0.035), (0.085, 1.24, 0.070), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_PostF_{sx}", (sx * 0.72, rail_y - 0.16, 1.12), (0.076, 0.076, 2.18), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_PostR_{sx}", (sx * 0.72, rail_y + 0.56, 1.12), (0.072, 0.072, 2.18), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_TopSide_{sx}", (sx * 0.72, rail_y + 0.20, 2.18), (0.074, 0.80, 0.074), mats["steel"], 0.007, parent=root)
            _add_cyl(f"{prefix}_Rail_{sx}", (sx * rail_x, rail_y, 1.11), 0.017, 2.08, mats["chrome"], 20, bevel_width=0.001, parent=root)
            _add_beveled_box(f"{prefix}_Safety_{sx}", (sx * rail_x, rail_y, safety_z), (0.075, 0.090, 0.065), mats["steel"], 0.006, parent=root)
            _add_cyl(f"{prefix}_SafetyPin_{sx}", (sx * (rail_x - 0.04), rail_y, safety_z), 0.013, 0.030, mats["accent"], 16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
            for hz in (0.62, 0.84, 1.06, 1.28, 1.50, 1.72):
                _add_beveled_box(f"{prefix}_Hook_{sx}_{int(hz*100)}", (sx * 0.69, rail_y - 0.08, hz), (0.03, 0.06, 0.025), mats["chrome"], 0.003, parent=root)
        _add_beveled_box(f"{prefix}_RearCrossBot", (0.0, rail_y + 0.56, 0.035), (1.48, 0.08, 0.070), mats["steel"], 0.007, parent=root)
        _add_beveled_box(f"{prefix}_TopCrossF", (0.0, rail_y - 0.16, 2.18), (1.52, 0.08, 0.078), mats["steel"], 0.007, parent=root)
        _add_beveled_box(f"{prefix}_TopCrossR", (0.0, rail_y + 0.56, 2.18), (1.52, 0.08, 0.076), mats["steel"], 0.007, parent=root)
        return root

    def _build_power_rack(prefix="PR", half_w=0.62, front_y=-0.48, rear_y=0.48, safety_z=0.84):
        mats = get_gym_materials()
        root = create_empty(f"{prefix}_PowerRackRoot", (0, 0, 0))
        depth = rear_y - front_y
        mid_y = (front_y + rear_y) * 0.5
        for sx in (-1, 1):
            _add_beveled_box(f"{prefix}_Base_{sx}", (sx * half_w, mid_y, 0.035), (0.078, depth + 0.14, 0.070), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_PostF_{sx}", (sx * half_w, front_y, 1.12), (0.074, 0.074, 2.18), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_PostR_{sx}", (sx * half_w, rear_y, 1.12), (0.074, 0.074, 2.18), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"{prefix}_TopSide_{sx}", (sx * half_w, mid_y, 2.18), (0.072, depth + 0.08, 0.072), mats["steel"], 0.007, parent=root)
            # Horizontal safety spotter bars at hip height
            _add_cyl(f"{prefix}_SafetyBar_{sx}", (sx * half_w, mid_y, safety_z), 0.020, depth, mats["chrome"], 20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)
            _add_beveled_box(f"{prefix}_SafetyBracketF_{sx}", (sx * half_w, front_y, safety_z), (0.095, 0.095, 0.085), mats["steel"], 0.006, parent=root)
            _add_cyl(f"{prefix}_SafetyPin_{sx}", (sx * (half_w + 0.05), front_y, safety_z), 0.012, 0.028, mats["accent"], 16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
            # J-cups on front uprights
            _add_beveled_box(f"{prefix}_JCup_{sx}", (sx * half_w, front_y + 0.06, 1.38), (0.088, 0.10, 0.085), mats["steel"], 0.005, parent=root)
        _add_beveled_box(f"{prefix}_CrossBotR", (0.0, rear_y, 0.035), (half_w * 2.0 + 0.08, 0.076, 0.070), mats["steel"], 0.007, parent=root)
        _add_beveled_box(f"{prefix}_CrossTopF", (0.0, front_y, 2.18), (half_w * 2.0 + 0.08, 0.076, 0.076), mats["steel"], 0.007, parent=root)
        _add_beveled_box(f"{prefix}_CrossTopR", (0.0, rear_y, 2.18), (half_w * 2.0 + 0.08, 0.076, 0.076), mats["steel"], 0.007, parent=root)
        return root

    def _build_calf_block(prefix="Block", loc=(0.0, -0.20, 0.0), width=0.62, depth=0.28, height=0.15):
        mats = get_gym_materials()
        step = create_empty(f"{prefix}_Root", loc)
        _add_beveled_box(f"{prefix}_Base", (0.0, 0.0, (height - 0.018) * 0.5), (width, depth, height - 0.018), mats["steel"], 0.007, parent=step)
        _add_beveled_box(f"{prefix}_Top", (0.0, 0.0, height - 0.009), (width + 0.02, depth + 0.02, 0.018), mats["rubber"], 0.004, parent=step)
        _add_beveled_box(f"{prefix}_Accent", (0.0, depth * 0.5 + 0.005, height - 0.028), (width - 0.04, 0.008, 0.012), mats["accent"], 0.001, parent=step)
        return step

    def _ankle_from_ball(ball_y, ball_z, phi_deg):
        """Exact ankle (y, z) pivoting rigid foot around fixed ball-of-foot by phi_deg (+ = tiptoe, - = heel drop)."""
        r_foot = 0.147
        alpha0 = math.atan2(0.065, 0.132)
        ang = alpha0 + math.radians(phi_deg)
        return ball_y + r_foot * math.cos(ang), ball_z + r_foot * math.sin(ang)

    def _rot_pt_around_pelvis(local_y, local_z, pelvis_deg):
        """Rotate a local rest-pose torso point (y, z) around rest pelvis head (0, -0.010, 0.983) by +pelvis_deg around +X."""
        py, pz = -0.010, 0.983
        dy = local_y - py
        dz = local_z - pz
        rad = math.radians(pelvis_deg)
        c, s = math.cos(rad), math.sin(rad)
        return py + dy * c - dz * s, pz + dy * s + dz * c

    # =========================================================================
    # 01. SINGLE-LEG DUMBBELL ROMANIAN DEADLIFT
    # =========================================================================
    def build_single_leg_dumbbell_rdl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "abs"),
        )
        _set_secondary_glow(mat, 0.38)

        arm.location = Vector((0.0, 0.0, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Left leg (+X, camera side) is planted working leg; Right leg (-X) sweeps back in straight seesaw line!
        ik["IK_Foot_L"].location = Vector((0.12, 0.0, 0.074))
        ik["Pole_Knee_L"].location = Vector((0.14, -0.65, 0.52))

        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("SLRDL_DB_L", scale=1.02)
        db_r = build_hex_dumbbell("SLRDL_DB_R", scale=1.02)
        _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, -14))
        _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, 14))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 66.0  # 4 deg upright -> 70 deg seesaw hinge
            hip_y = phase * 0.175
            hip_z = -0.022 - phase * 0.034
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 11.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))

            # Non-working right leg sweeps straight back in line with torso!
            # Hip world pos ≈ (-0.11, hip_y, 0.969 + hip_z); leg length ~0.875m at angle (90 - pelvis_deg) below horizontal
            rear_ang = math.radians(10.0 + phase * 70.0)  # 10 deg behind vertical -> 80 deg (near horizontal)
            ry = hip_y + 0.865 * math.sin(rear_ang)
            rz = (0.969 + hip_z) - 0.865 * math.cos(rear_ang)
            keyframe_obj_loc(ik["IK_Foot_R"], f, (-0.13, ry, max(0.11, rz)))
            keyframe_obj_loc(ik["Pole_Knee_R"], f, (-0.15, hip_y - 0.45 + phase * 0.70, 0.42 - phase * 0.25))
            keyframe_pose_bone_rot(arm, "foot_r", f, (10.0 + phase * 14.0, 0.0, 0.0))

            # Dumbbells glide vertically down close to working front thigh/shin
            hy = -0.145 - phase * 0.010
            hz = 0.875 - phase * 0.340
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * 0.185, hy, hz))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.30, 0.22 - phase * 0.22, 1.08 - phase * 0.20))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.68, 0.76, 1.32), (0.0, 0.22, 0.94), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["single-leg-dumbbell-rdl"]}

    # =========================================================================
    # 02. BARBELL STIFF-LEG DEADLIFT (FLOOR START -> LOCKOUT)
    # =========================================================================
    def build_barbell_stiff_leg_deadlift(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "lats", "forearms"),
        )
        _set_secondary_glow(mat, 0.36)

        mats = get_gym_materials()
        _add_beveled_box("SLDL_Platform", (0.0, 0.04, 0.009), (1.72, 1.12, 0.018), mats["rubber"], 0.006, segments=2)

        arm.location = Vector((0.0, 0.24, -0.072))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Standing hip-width atop 18mm rubber lifting platform
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.165, 0.0, 0.092))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.185, -0.65, 0.54))

        # Full-diameter 450mm bumper plates (radius 0.225m) resting flush on platform Z=0.018 -> bar center Z = 0.243m!
        bar_ctrl = create_empty("SLDL_BarCtrl", (0.0, -0.175, 0.243))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.225, 0.050), (0.205, 0.040)), shaft_len=1.32)

        set_finger_grip(arm, "l", 0.94)
        set_finger_grip(arm, "r", 0.94)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.275, 0.0, 0.026))

        # F1 = Deep floor hinge setup (hips high, flat spine ~14 deg above parallel, plates touching platform)
        # F25 = Standing tall neutral lockout (bar at upper thighs)
        for f in SAMPLE_FRAMES:
            # p_stand = 0 at F1/F49 (floor start), 1 at F25 (standing lockout)
            p_stand = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            p_hinge = 1.0 - p_stand
            pelvis_deg = 4.0 + p_hinge * 84.0
            hip_y = p_hinge * 0.245
            hip_z = -0.004 - p_hinge * 0.068
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            # Subtle flat bracing through thoracic/lumbar so hands cleanly reach floor bar with straight vertical arms
            for bname, deg in (("spine_01", 3.5), ("spine_02", 3.5), ("spine_03", 3.0)):
                keyframe_pose_bone_rot(arm, bname, f, (1.5 + p_hinge * deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - p_hinge * 14.0, 0.0, 0.0))
            for side, sx in (("l", 1.0), ("r", -1.0)):
                keyframe_pose_bone_rot(arm, f"clavicle_{side}", f, (0.0, 0.0, -sx * p_hinge * 8.0))
                keyframe_pose_bone_rot(arm, f"foot_{side}", f, (-p_hinge * 6.0, 0.0, 0.0))

            bar_y = -0.145 - p_hinge * 0.030
            bar_z = 0.875 - p_hinge * 0.632  # 0.243m at F1 (plates resting on platform) -> 0.875m at F25!
            keyframe_obj_loc(bar_ctrl, f, (0.0, bar_y, bar_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.36, 0.24 - p_hinge * 0.30, 1.08 - p_hinge * 0.45))

        # Peak hamstring/glute glow at floor stretch/pull initiation (F01) + strong lockout squeeze (F25)
        keyframe_muscle_pulse(mat, [(1, 2.25), (13, 1.75), (25, 1.55), (37, 1.85), (49, 2.25)])
        smooth_all_actions()

        setup_camera((2.64, 0.98, 1.34), (0.0, 0.02, 0.92), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 1, "label": LABELS["barbell-stiff-leg-deadlift"]}

    # =========================================================================
    # 03. BARBELL GOOD MORNING (INSIDE POWER RACK)
    # =========================================================================
    def build_barbell_good_morning(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "abs"),
        )
        _set_secondary_glow(mat, 0.44)

        _build_power_rack("BGM_Rack", half_w=0.62, front_y=-0.46, rear_y=0.46, safety_z=0.84)

        arm.location = Vector((0.0, 0.0, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.185, 0.0, 0.074))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.205, -0.65, 0.52))

        set_pose_bone_rot(arm, "spine_01", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (0.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Lightly loaded Olympic barbell locked securely across upper traps
        bar_ctrl = create_empty("BGM_BarCtrl", (0.0, 0.08, 1.43))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.185, 0.044),), shaft_len=1.34)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.39, 0.0, -0.01))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 52.0  # 4 deg upright -> 56 deg braced good morning hinge
            hip_y = phase * 0.245
            hip_z = -0.022 - phase * 0.036
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 10.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (-phase * 4.0, 0.0, 0.0))

            # Exact upper-trap point (0, +0.088, 1.438) rotated rigidly with pelvis
            by_loc, bz_loc = _rot_pt_around_pelvis(0.088, 1.438, pelvis_deg)
            by = hip_y + by_loc
            bz = hip_z + bz_loc
            keyframe_obj_loc(bar_ctrl, f, (0.0, by, bz))
            # Elbows tucked down and back locking bar onto upper traps
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.52, by + 0.32, bz - 0.45))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.92, 1.12, 1.42), (0.0, 0.02, 1.04), lens=38.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["barbell-good-morning"]}

    # =========================================================================
    # 04. SMITH MACHINE GOOD MORNING
    # =========================================================================
    def build_smith_machine_good_morning(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "abs"),
        )
        _set_secondary_glow(mat, 0.44)

        mats = get_gym_materials()
        rail_x = 0.64
        rail_y = -0.02
        _build_smith_frame("SMGM", rail_x=rail_x, rail_y=rail_y, safety_z=0.84)

        bar_ctrl = create_empty("SMGM_BarCtrl", (0.0, rail_y, 1.42))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.185, 0.044),), shaft_len=1.34)
        for sx in (-1, 1):
            _add_beveled_box(f"SMGM_Carriage_{sx}", (sx * rail_x, 0.0, 0.0), (0.070, 0.078, 0.135), mats["steel"], 0.006, parent=bar_ctrl)

        arm.location = Vector((0.0, -0.07, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Feet planted cleanly under guided vertical bar track
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.185, 0.02, 0.074))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.205, -0.62, 0.52))

        set_pose_bone_rot(arm, "spine_01", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (0.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.39, 0.0, -0.01))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 48.0  # 4 deg upright -> 52 deg guided vertical hinge
            by_loc, bz_loc = _rot_pt_around_pelvis(0.088, 1.438, pelvis_deg)
            # Lock upper traps EXACTLY onto rail_y so bar slides strictly vertically along chrome guide rails!
            hip_y = rail_y - by_loc
            hip_z = -0.022 - phase * 0.036
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 9.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (-phase * 4.0, 0.0, 0.0))

            bar_z = hip_z + bz_loc
            keyframe_obj_loc(bar_ctrl, f, (0.0, rail_y, bar_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.52, rail_y + 0.32, bar_z - 0.45))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.94, 1.14, 1.42), (0.0, 0.04, 1.04), lens=38.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["smith-machine-good-morning"]}

    # =========================================================================
    # 05. B-STANCE (KICKSTAND) DUMBBELL RDL
    # =========================================================================
    def build_kickstand_dumbbell_rdl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "forearms"),
        )
        _set_secondary_glow(mat, 0.38)

        arm.location = Vector((0.0, -0.02, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Front working foot (Left, +X, camera-facing) flat; Rear kickstand foot (Right, -X) staggered back on toes!
        ik["IK_Foot_L"].location = Vector((0.155, -0.10, 0.074))
        ik["Pole_Knee_L"].location = Vector((0.175, -0.75, 0.52))
        # Kickstand rear toes resting on floor at Y=+0.15 -> heel elevated with ankle at (Y=+0.24, Z=0.145)
        ik["IK_Foot_R"].location = Vector((-0.155, 0.25, 0.148))
        ik["Pole_Knee_R"].location = Vector((-0.175, -0.45, 0.48))

        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("BStance_DB_L", scale=1.04)
        db_r = build_hex_dumbbell("BStance_DB_R", scale=1.04)
        _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, -14))
        _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, 14))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 64.0  # 4 deg upright -> 68 deg square-hip hinge
            hip_y = -0.02 + phase * 0.205
            hip_z = -0.022 - phase * 0.042
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 11.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))
            # Rear kickstand foot stays poised on toes with raised heel!
            keyframe_pose_bone_rot(arm, "foot_r", f, (38.0 + phase * 6.0, 0.0, 0.0))

            # Dumbbells skim close down front working thigh -> mid-shin
            hy = -0.195 - phase * 0.010
            hz = 0.875 - phase * 0.340
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * 0.195, hy, hz))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.30, 0.20 - phase * 0.20, 1.08 - phase * 0.20))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.48, 0.86, 1.32), (0.0, 0.02, 0.94), lens=43.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["kickstand-dumbbell-rdl"]}

    # =========================================================================
    # 06. CABLE ROMANIAN DEADLIFT (FACING LOW CABLE TOWER)
    # =========================================================================
    def build_cable_romanian_deadlift(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back", "lats", "forearms"),
        )
        _set_secondary_glow(mat, 0.38)

        mats = get_gym_materials()
        # Adjustable low-pulley cable tower positioned IN FRONT of athlete (Y = -1.06m, facing +Y toward athlete)
        tower = create_empty("FrontLowCableRoot", (0.0, -1.06, 0.0))
        _add_beveled_box("FLCT_Base", (0.0, -0.08, 0.030), (0.64, 0.50, 0.060), mats["steel"], 0.008, parent=tower)
        for sx in (-1, 1):
            _add_beveled_box(f"FLCT_Post_{sx}", (sx * 0.24, -0.12, 1.04), (0.070, 0.070, 2.02), mats["steel"], 0.007, parent=tower)
            _add_cyl(f"FLCT_Rod_{sx}", (sx * 0.11, -0.12, 0.98), 0.011, 1.86, mats["chrome"], 16, bevel_width=0.001, parent=tower)
        _add_beveled_box("FLCT_TopBar", (0.0, -0.12, 2.05), (0.58, 0.09, 0.08), mats["steel"], 0.008, parent=tower)
        for i in range(12):
            pz = 0.16 + i * 0.055
            _add_beveled_box(f"FLCT_Plate_{i}", (0.0, -0.12, pz), (0.34, 0.11, 0.044), mats["rubber"], 0.005, segments=2, parent=tower)
        _add_cyl("FLCT_Pin", (0.0, -0.055, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"], 16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=tower)

        # Low pulley carriage & wheel protruding toward +Y (athlete side) at Z = 0.20m
        _add_beveled_box("FLCT_LowHousing", (0.0, 0.14, 0.20), (0.085, 0.24, 0.14), mats["steel"], 0.006, parent=tower)
        _add_cyl("FLCT_LowPulley", (0.0, 0.22, 0.20), 0.058, 0.022, mats["chrome"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=tower)
        pulley_anchor = create_empty("FLCT_PulleyAnchor", (0.0, -0.82, 0.20))

        # Revolving straight cable bar attachment
        bar_ctrl = create_empty("CRDL_BarCtrl", (0.0, -0.08, 0.86))
        _add_cyl("CRDL_Shaft", (0.0, 0.0, 0.0), 0.0145, 0.72, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
        _add_cyl("CRDL_Swivel", (0.0, -0.025, 0.0), 0.016, 0.052, mats["chrome"], 20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=bar_ctrl)
        for sx in (-1, 1):
            _add_cyl(f"CRDL_Grip_{sx}", (sx * 0.24, 0.0, 0.0), 0.0185, 0.19, mats["rubber"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=bar_ctrl)
            _add_cyl(f"CRDL_EndCap_{sx}", (sx * 0.365, 0.0, 0.0), 0.022, 0.018, mats["steel"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        create_dynamic_segment("CRDL_Cable", pulley_anchor, bar_ctrl, 0.0048, mats["cable"])

        arm.location = Vector((0.0, 0.08, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.165, 0.08, 0.074))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.185, -0.58, 0.52))
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.24, 0.0, 0.025))

        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.94)
        set_finger_grip(arm, "r", 0.94)

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 65.0
            hip_y = 0.08 + phase * 0.215
            hip_z = -0.022 - phase * 0.036
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 11.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (-phase * 4.0, 0.0, 0.0))

            # Bar glides close along thighs -> below knees while angled low cable remains taut
            bar_y = -0.075 - phase * 0.035
            bar_z = 0.865 - phase * 0.340
            keyframe_obj_loc(bar_ctrl, f, (0.0, bar_y, bar_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.34, 0.32 - phase * 0.22, 1.08 - phase * 0.20))

        keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.70), (25, 2.25), (37, 1.70), (49, 1.25)])
        smooth_all_actions()

        setup_camera((2.92, 0.72, 1.36), (0.0, -0.34, 0.96), lens=39.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["cable-romanian-deadlift"]}

    # =========================================================================
    # 07. SINGLE-LEG SEATED LEG CURL
    # =========================================================================
    def build_single_leg_seated_leg_curl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("calves",),
        )
        _set_secondary_glow(mat, 0.50)

        mats = get_gym_materials()
        root = create_empty("SLSeatedLegCurlRoot", (0, 0, 0))

        _add_beveled_box("SLSLC_BaseSpine", (0.0, -0.18, 0.032), (0.12, 1.24, 0.064), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SLSLC_RearFoot", (0.0, 0.36, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SLSLC_FrontFoot", (0.0, -0.74, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SLSLC_SeatPost", (0.0, 0.06, 0.28), (0.08, 0.08, 0.50), mats["steel"], 0.006, parent=root)
        _add_beveled_box("SLSLC_SeatPad", (0.0, -0.08, 0.545), (0.40, 0.44, 0.070), mats["leather"], 0.018, segments=4, parent=root)
        _add_beveled_box("SLSLC_BackPost", (0.0, 0.22, 0.72), (0.07, 0.07, 0.74), mats["steel"], 0.006, rot=(math.radians(-8), 0, 0), parent=root)
        _add_beveled_box("SLSLC_BackPad", (0.0, 0.16, 0.90), (0.36, 0.075, 0.54), mats["leather"], 0.020, segments=4, rot=(math.radians(-8), 0, 0), parent=root)

        _build_weight_stack("SLSLC_Stack", root, (-0.72, -0.22, 0.0), plates=11, pin_idx=5)
        _add_beveled_box("SLSLC_StackBridge", (-0.36, -0.22, 0.032), (0.72, 0.08, 0.060), mats["steel"], 0.006, parent=root)

        ky, kz = -0.44, 0.62
        _add_beveled_box("SLSLC_CamPost", (-0.30, ky, kz * 0.5), (0.068, 0.08, kz), mats["steel"], 0.006, parent=root)
        _add_cyl("SLSLC_CamWheel", (-0.30, ky, kz), 0.125, 0.036, mats["steel"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        _add_cyl("SLSLC_CamAccent", (-0.322, ky, kz), 0.042, 0.012, mats["accent"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Stationary footrest peg on -X side for relaxed non-working right leg!
        _add_cyl("SLSLC_RestPeg", (-0.18, -0.56, 0.22), 0.018, 0.22, mats["rubber"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        _add_beveled_box("SLSLC_RestPost", (-0.28, -0.56, 0.12), (0.04, 0.04, 0.20), mats["steel"], 0.004, parent=root)

        # Hinged thigh lap restraint pad locking across thighs + side handles
        _add_beveled_box("SLSLC_LapArm", (-0.28, -0.37, 0.725), (0.045, 0.22, 0.045), mats["steel"], 0.005, parent=root)
        _add_cyl("SLSLC_LapBar", (0.0, -0.32, 0.725), 0.016, 0.62, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl("SLSLC_LapPad", (0.0, -0.32, 0.725), 0.064, 0.44, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.018, parent=root)
        for sx in (-1, 1):
            _add_cyl(f"SLSLC_Grip_{sx}", (sx * 0.28, -0.32, 0.725), 0.019, 0.11, mats["rubber"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

        # Unilateral pivoting ankle roller lever targeting working LEFT leg (+X) cleanly!
        lever_pivot = create_empty("SLSLC_LeverPivot", (0.0, ky, kz))
        _add_beveled_box("SLSLC_LeverArm", (0.31, -0.20, -0.025), (0.042, 0.42, 0.048), mats["steel"], 0.005, parent=lever_pivot)
        _add_cyl("SLSLC_PivotAxleLong", (0.0, 0.0, 0.0), 0.018, 0.66, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
        _add_cyl("SLSLC_RollerShaft", (0.17, -0.395, -0.056), 0.016, 0.28, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
        _add_cyl("SLSLC_AnkleRoller", (0.15, -0.395, -0.056), 0.054, 0.23, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.016, parent=lever_pivot)

        arm.location = Vector((0.0, 0.02, -0.32))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.28, -0.32, 0.735))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.44, 0.12, 0.72))

        ik["Pole_Knee_L"].location = Vector((0.16, -0.44, 1.35))
        ik["Pole_Knee_R"].location = Vector((-0.18, -0.46, 1.35))

        # Non-working right leg rests relaxed & motionless on side peg, totally clear of the unilateral roller!
        ik["IK_Foot_R"].location = Vector((-0.18, -0.50, 0.24))
        set_pose_bone_rot(arm, "foot_r", (-10.0, 0.0, 0.0))

        L_calf = 0.448
        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            theta_deg = 14.0 + phase * 100.0
            th = math.radians(theta_deg)
            ay = ky - L_calf * math.cos(th)
            az = kz - L_calf * math.sin(th)
            keyframe_obj_loc(ik["IK_Foot_L"], f, (0.145, ay, az))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-14.0 - phase * 6.0, 0.0, 0.0))
            keyframe_obj_rot(lever_pivot, f, (theta_deg, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.25), (37, 1.55), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.40, -0.42, 1.20), (0.0, -0.26, 0.72), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["single-leg-seated-leg-curl"]}

    # =========================================================================
    # 08. STANDING SINGLE-LEG CURL MACHINE
    # =========================================================================
    def build_standing_single_leg_curl_machine(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("calves", "glutes"),
        )
        _set_secondary_glow(mat, 0.52)

        mats = get_gym_materials()
        root = create_empty("StandingLegCurlRoot", (0, 0, 0))

        # Base frame + raised non-slip standing footplate on -X side for grounded right leg
        _add_beveled_box("STLC_Base", (0.0, -0.26, 0.030), (0.82, 1.18, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("STLC_FootPlate", (-0.18, 0.04, 0.068), (0.32, 0.44, 0.018), mats["rubber"], 0.004, parent=root)

        # Front-left weight stack (on -X side, far from +X camera!)
        _build_weight_stack("STLC_Stack", root, (-0.54, -0.62, 0.0), plates=11, pin_idx=5, pin_side_y=1)

        # Main angled torso/chest support column + twin forearm pads + handles
        _add_beveled_box("STLC_MainPost", (0.0, -0.34, 0.56), (0.085, 0.085, 1.06), mats["steel"], 0.007, rot=(math.radians(14), 0, 0), parent=root)
        _add_beveled_box("STLC_ChestPad", (0.0, -0.24, 1.14), (0.36, 0.075, 0.40), mats["leather"], 0.018, segments=4, rot=(math.radians(16), 0, 0), parent=root)
        # Twin angled forearm support pads + front hand grips
        for sx in (-1, 1):
            _add_beveled_box(f"STLC_ArmBracket_{sx}", (sx * 0.25, -0.34, 1.18), (0.055, 0.28, 0.045), mats["steel"], 0.005, parent=root)
            _add_beveled_box(f"STLC_ForearmPad_{sx}", (sx * 0.25, -0.34, 1.22), (0.11, 0.30, 0.050), mats["leather"], 0.014, segments=3, rot=(math.radians(12), 0, 0), parent=root)
            _add_cyl(f"STLC_Grip_{sx}", (sx * 0.25, -0.50, 1.28), 0.018, 0.14, mats["rubber"], 20, bevel_width=0.004, parent=root)

        # Cushioned front working-thigh brace pad pressed flush against working left (+X) thigh
        _add_beveled_box("STLC_ThighBrace", (0.14, -0.15, 0.72), (0.24, 0.075, 0.32), mats["leather"], 0.016, segments=4, parent=root)

        # Cam pivot aligned directly with working LEFT knee (ky=-0.02, kz=0.54), angled forward so posterior leg stays 100% open!
        ky, kz = -0.02, 0.54
        _add_beveled_box("STLC_CamPost", (0.31, -0.15, 0.28), (0.052, 0.062, 0.56), mats["steel"], 0.006, rot=(math.radians(-26), 0, 0), parent=root)
        _add_cyl("STLC_CamWheel", (0.31, ky, kz), 0.088, 0.028, mats["steel"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        _add_cyl("STLC_CamAccent", (0.326, ky, kz), 0.030, 0.008, mats["accent"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Pivoting ankle roller lever arm centered at (0, ky, kz); at rot_x=0 points along -Z with roller snugly behind (+Y) Achilles!
        lever_pivot = create_empty("STLC_LeverPivot", (0.0, ky, kz))
        _add_beveled_box("STLC_LeverArm", (0.28, 0.020, -0.185), (0.034, 0.040, 0.39), mats["steel"], 0.005, parent=lever_pivot)
        _add_cyl("STLC_RollerShaft", (0.16, 0.056, -0.365), 0.015, 0.26, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
        _add_cyl("STLC_AnkleRoller", (0.14, 0.056, -0.365), 0.048, 0.22, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=lever_pivot)

        # Standing supported athlete (elevated slightly on 0.077m footplate, leaning gently ~14 deg into chest/forearm pads)
        arm.location = Vector((0.0, 0.02, 0.035))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        set_pose_bone_rot(arm, "pelvis", (10, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-10, 0, 0))

        # Grounded standing RIGHT leg (-X) flat on footplate
        ik["IK_Foot_R"].location = Vector((-0.18, 0.02, 0.145))
        ik["Pole_Knee_R"].location = Vector((-0.19, -0.60, 0.56))
        set_pose_bone_rot(arm, "foot_r", (0.0, 0.0, 0.0))

        # Working LEFT leg knee pole forward against front thigh pad
        ik["Pole_Knee_L"].location = Vector((0.15, -0.65, 0.54))

        # Forearms resting on angled pads, hands holding front grips
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.25, -0.50, 1.29))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.34, -0.22, 1.18))

        # Circular heel-to-glute arc for working LEFT leg around (ky=-0.02, kz=0.54)
        L_calf = 0.448
        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            theta_deg = 12.0 + phase * 100.0  # 12 deg soft extension -> 112 deg high glute curl
            th = math.radians(theta_deg)
            ay = ky + L_calf * math.sin(th)
            az = kz - L_calf * math.cos(th)
            keyframe_obj_loc(ik["IK_Foot_L"], f, (0.145, ay, az))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-14.0, 0.0, 0.0))
            # +theta around +X maps (0,0,-1) -> (0, +sin(th), -cos(th))!
            keyframe_obj_rot(lever_pivot, f, (theta_deg, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.30), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.32, 1.48, 1.26), (0.0, -0.14, 0.96), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["standing-single-leg-curl-machine"]}

    # =========================================================================
    # 09. ASSISTED NORDIC HAMSTRING CURL
    # =========================================================================
    def build_assisted_nordic_hamstring_curl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("glutes", "calves", "abs"),
        )
        _set_secondary_glow(mat, 0.48)

        mats = get_gym_materials()
        root = create_empty("NordicBenchRoot", (0, 0, 0))

        # Padded Nordic hamstring anchor bench/mat + steel rear ankle-restraint roller frame
        _add_beveled_box("NHC_MatBase", (0.0, -0.20, 0.016), (0.76, 1.88, 0.032), mats["steel"], 0.006, parent=root)
        _add_beveled_box("NHC_KneelPad", (0.0, -0.20, 0.044), (0.72, 1.82, 0.036), mats["leather"], 0.012, segments=3, parent=root)
        # Rear ankle anchor stanchions & cushioned restraint roller hooking securely over ankles at Y=+0.58, Z=0.175
        for sx in (-1, 1):
            _add_beveled_box(f"NHC_Post_{sx}", (sx * 0.34, 0.58, 0.14), (0.055, 0.075, 0.24), mats["steel"], 0.006, parent=root)
        _add_cyl("NHC_RollerBar", (0.0, 0.58, 0.195), 0.016, 0.72, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl("NHC_AnkleRoller", (0.0, 0.58, 0.195), 0.056, 0.54, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.016, parent=root)
        _add_beveled_box("NHC_Accent", (0.0, 0.735, 0.032), (0.68, 0.008, 0.012), mats["accent"], 0.001, parent=root)

        # Fixed knee hinge pivot on kneeling pad: (0, ky=0.14, kz=0.105)
        ky, kz = 0.14, 0.105

        def _arm_loc_for_knee(tilt_deg):
            rad = math.radians(tilt_deg)
            c, s = math.cos(rad), math.sin(rad)
            # Rest knee midpoint (0, -0.032, 0.524)
            ly, lz = -0.032, 0.524
            wy = ly * c - lz * s
            wz = ly * s + lz * c
            return Vector((0.0, ky - wy, kz - wz))

        arm.rotation_euler = Euler((math.radians(4.0), 0.0, 0.0), "XYZ")
        arm.location = _arm_loc_for_knee(4.0)
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Ankles hooked firmly beneath low padded roller anchor throughout the entire rep!
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.145, 0.58, 0.112))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.155, -0.45, 0.10))

        # Glutes & abs braced — straight 180 deg knee-to-shoulder body line!
        set_pose_bone_rot(arm, "pelvis", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_01", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (0.0, 0.0, 0.0))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            tilt_deg = 4.0 + phase * 54.0  # 4 deg tall kneeling -> 58 deg controlled eccentric forward lean!
            keyframe_obj_rot(arm, f, (tilt_deg, 0.0, 0.0))
            keyframe_obj_loc(arm, f, _arm_loc_for_knee(tilt_deg))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-phase * 14.0, 0.0, 0.0))
            # Toes plantarflexed/curled comfortably along mat behind roller
            keyframe_pose_bone_rot(arm, "foot_l", f, (-26.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (-26.0, 0.0, 0.0))

            # Hands poised calmly in front of chest at F1 -> reaching forward to catch softly on mat at F25!
            # Compute current shoulder world (y, z) to keep arm reach natural & never hyperextended
            rad = math.radians(tilt_deg)
            c, s = math.cos(rad), math.sin(rad)
            aloc = _arm_loc_for_knee(tilt_deg)
            shy = aloc.y + (-0.022) * c - 1.442 * s
            shz = aloc.z + (-0.022) * s + 1.442 * c

            hy = shy - 0.16 - phase * 0.12
            hz = shz - 0.24 - phase * 0.22
            hz = max(0.095, hz)  # Catch softly on padded mat surface!
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * (0.19 + phase * 0.05), hy, hz))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * (0.42 + phase * 0.12), shy + 0.18, shz - 0.16))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.70), (25, 2.30), (37, 1.70), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.64, 0.64, 1.08), (0.0, -0.06, 0.62), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["assisted-nordic-hamstring-curl"]}

    # =========================================================================
    # 10. SMITH MACHINE STANDING CALF RAISE
    # =========================================================================
    def build_smith_machine_standing_calf_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        rail_x = 0.64
        rail_y = 0.04
        _build_smith_frame("SMSC", rail_x=rail_x, rail_y=rail_y, safety_z=0.65)
        _build_calf_block("SMSC_Block", loc=(0.0, -0.18, 0.0), width=0.62, depth=0.26, height=0.15)

        bar_ctrl = create_empty("SMSC_BarCtrl", (0.0, rail_y, 1.54))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.195, 0.046),), shaft_len=1.34)
        for sx in (-1, 1):
            _add_beveled_box(f"SMSC_Carriage_{sx}", (sx * rail_x, 0.0, 0.0), (0.070, 0.078, 0.135), mats["steel"], 0.006, parent=bar_ctrl)

        ball_y, ball_z = -0.105, 0.162
        ay0, az0 = _ankle_from_ball(ball_y, ball_z, -28.0)

        arm.location = Vector((0.0, rail_y - 0.088, az0 - 0.090))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.39, 0.0, -0.01))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 64.0  # -28 deg deep below-block stretch -> +36 deg high tiptoe
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            # Keep upper traps locked against vertical Smith rail_y!
            body_y = rail_y - 0.078
            body_z = az - 0.090
            keyframe_obj_loc(arm, f, (0.0, body_y, body_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, ay - 0.65, az + 0.48))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.50, rail_y + 0.32, body_z + 1.04))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))
            keyframe_obj_loc(bar_ctrl, f, (0.0, rail_y, body_z + 1.445))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.86, 1.50, 1.26), (0.0, -0.04, 1.08), lens=38.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["smith-machine-standing-calf-raise"]}

    # =========================================================================
    # 11. DONKEY CALF RAISE MACHINE
    # =========================================================================
    def build_donkey_calf_raise_machine(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=("hamstrings",),
        )
        _set_secondary_glow(mat, 0.48)

        mats = get_gym_materials()
        root = create_empty("DonkeyCalfRoot", (0, 0, 0))

        # Base frame + rear elevated calf block (top Z = 0.18m)
        _add_beveled_box("DCR_BaseSpine", (0.0, -0.24, 0.030), (0.12, 1.38, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("DCR_FrontFoot", (0.0, -0.88, 0.028), (0.68, 0.08, 0.056), mats["steel"], 0.007, parent=root)
        _add_beveled_box("DCR_RearFoot", (0.0, 0.40, 0.028), (0.68, 0.08, 0.056), mats["steel"], 0.007, parent=root)

        _add_beveled_box("DCR_BlockBase", (0.0, 0.14, 0.105), (0.56, 0.22, 0.150), mats["steel"], 0.007, parent=root)
        _add_beveled_box("DCR_BlockTop", (0.0, 0.14, 0.182), (0.58, 0.24, 0.018), mats["rubber"], 0.004, parent=root)
        _add_beveled_box("DCR_BlockAccent", (0.0, 0.262, 0.164), (0.54, 0.008, 0.012), mats["accent"], 0.001, parent=root)

        # Side weight stack offset cleanly on far (-X) side
        _build_weight_stack("DCR_Stack", root, (-0.70, -0.62, 0.0), plates=12, pin_idx=7, pin_side_y=1)
        _add_beveled_box("DCR_StackBridge", (-0.35, -0.62, 0.030), (0.70, 0.08, 0.058), mats["steel"], 0.006, parent=root)

        # Front upright stanchion + angled forearm support pads & rubber handles
        _add_beveled_box("DCR_FrontPost", (0.0, -0.62, 0.56), (0.085, 0.085, 1.06), mats["steel"], 0.007, parent=root)
        _add_beveled_box("DCR_ArmCross", (0.0, -0.58, 1.06), (0.54, 0.065, 0.060), mats["steel"], 0.006, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"DCR_ForearmPad_{sx}", (sx * 0.23, -0.56, 1.105), (0.12, 0.34, 0.054), mats["leather"], 0.014, segments=3, parent=root)
            _add_cyl(f"DCR_Grip_{sx}", (sx * 0.23, -0.76, 1.15), 0.018, 0.14, mats["rubber"], 20, bevel_width=0.004, parent=root)

        # Pivoting pelvic/sacrum resistance lever hinged from front post (-0.62, 1.08) back onto top of athlete's pelvis/sacrum!
        piv_y, piv_z = -0.62, 1.08
        _add_cyl("DCR_PivotPin", (0.0, piv_y, piv_z), 0.022, 0.22, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        pelvic_lever = create_empty("DCR_PelvicLever", (0.0, piv_y, piv_z))
        # Lever arm runs along -X side from front pivot (local Y=0) back to local Y=+0.78 (world Y=+0.16) cleanly ON TOP of sacrum!
        _add_beveled_box("DCR_LeverArm", (-0.34, 0.39, 0.145), (0.052, 0.82, 0.056), mats["steel"], 0.006, parent=pelvic_lever)
        _add_beveled_box("DCR_LeverFrontDrop", (-0.34, 0.0, 0.075), (0.052, 0.056, 0.16), mats["steel"], 0.005, parent=pelvic_lever)
        _add_beveled_box("DCR_LeverFront", (-0.17, 0.0, 0.0), (0.38, 0.056, 0.056), mats["steel"], 0.005, parent=pelvic_lever)
        _add_cyl("DCR_PadCross", (-0.12, 0.78, 0.145), 0.018, 0.48, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=pelvic_lever)
        # Contoured matte leather pelvic/sacrum resistance pad resting visibly on top of lower back/sacrum!
        _add_beveled_box("DCR_PelvicPad", (0.0, 0.78, 0.125), (0.38, 0.24, 0.078), mats["leather"], 0.020, segments=4, parent=pelvic_lever)

        ball_y, ball_z = 0.21, 0.194
        ay0, az0 = _ankle_from_ball(ball_y, ball_z, -28.0)

        arm.location = Vector((0.0, ay0 + 0.03, az0 - 0.095))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Hinged forward ~72 deg at hips, flat neutral spine, straight legs!
        set_pose_bone_rot(arm, "pelvis", (72.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "neck_01", (-18.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)

        # Forearms anchored comfortably on front support pads, hands holding front grips
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.23, -0.76, 1.15))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.28, -0.44, 1.04))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 64.0
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            body_y = ay - 0.015
            body_z = az - 0.095
            keyframe_obj_loc(arm, f, (0.0, body_y, body_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, ay - 0.65, az + 0.48))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))

            # Pelvic pad lever pivots upward (+rot_x lifts local +Y pad upward!) in lockstep with rising sacrum!
            lever_ang = -1.0 + phase * 10.2
            keyframe_obj_rot(pelvic_lever, f, (lever_ang, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.46, 1.24, 1.22), (0.0, -0.18, 0.80), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["donkey-calf-raise-machine"]}

    # =========================================================================
    # 12. SINGLE-LEG DUMBBELL CALF RAISE (WITH BALANCE POST)
    # =========================================================================
    def build_single_leg_dumbbell_calf_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        # Low elevated calf step + steel rack balance upright on athlete's right (-X, far side from camera!)
        _build_calf_block("SLCR_Step", loc=(0.0, -0.22, 0.0), width=0.60, depth=0.30, height=0.15)
        rack_post = create_empty("SLCR_BalancePostRoot", (-0.48, -0.12, 0.0))
        _add_beveled_box("SLCR_PostBase", (0.0, 0.0, 0.025), (0.34, 0.46, 0.050), mats["steel"], 0.006, parent=rack_post)
        _add_beveled_box("SLCR_Upright", (0.0, 0.0, 1.06), (0.072, 0.072, 2.06), mats["steel"], 0.007, parent=rack_post)
        for hz in (0.75, 1.05, 1.35, 1.65):
            _add_cyl(f"SLCR_Hole_{int(hz*100)}", (0.038, 0.0, hz), 0.010, 0.006, mats["chrome"], 16, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=rack_post)

        ball_y, ball_z = -0.135, 0.162
        ay0, az0 = _ankle_from_ball(ball_y, ball_z, -28.0)

        arm.location = Vector((0.0, ay0 + 0.019, az0 - 0.090))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.88)

        # Single hex dumbbell in working-side (Left, +X) hand!
        db_l = build_hex_dumbbell("SLCR_DB_L", scale=1.04)
        _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.015, 0.0, -0.032), rot_deg=(0, 0, 90))

        # Free right (-X) hand rests lightly on rack upright post for balance!
        ik["IK_Hand_R"].location = Vector((-0.44, -0.10, 1.24))
        ik["Pole_Elbow_R"].location = Vector((-0.42, 0.25, 1.12))

        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 64.0
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            body_y = ay + 0.019
            body_z = az - 0.090
            keyframe_obj_loc(arm, f, (0.0, body_y, body_z))

            # Working LEFT leg (+X) drives cleanly through full ankle ROM on step edge
            keyframe_obj_loc(ik["IK_Foot_L"], f, (0.14, ay, az))
            keyframe_obj_loc(ik["Pole_Knee_L"], f, (0.15, ay - 0.65, az + 0.48))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))

            # Non-working RIGHT leg (-X) bent cleanly behind ankle
            keyframe_obj_loc(ik["IK_Foot_R"], f, (-0.10, body_y + 0.26, body_z + 0.28))
            keyframe_obj_loc(ik["Pole_Knee_R"], f, (-0.16, body_y - 0.55, body_z + 0.50))
            keyframe_pose_bone_rot(arm, "foot_r", f, (22.0, 0.0, 0.0))

            # Working-side dumbbell hangs straight at left side rising with torso
            keyframe_obj_loc(ik["IK_Hand_L"], f, (0.285, body_y - 0.02, body_z + 0.91))
            keyframe_obj_loc(ik["Pole_Elbow_L"], f, (0.34, body_y + 0.32, body_z + 1.15))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.58, 1.32, 1.22), (-0.08, -0.08, 1.08), lens=39.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["single-leg-dumbbell-calf-raise"]}

    # =========================================================================
    # 13. SMITH MACHINE SEATED CALF RAISE
    # =========================================================================
    def build_smith_machine_seated_calf_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        rail_x = 0.64
        rail_y = -0.34
        _build_smith_frame("SMSeC", rail_x=rail_x, rail_y=rail_y, safety_z=0.50)

        # Commercial flat bench centered inside Smith frame (pad top Z = 0.45m)
        build_flat_bench(location=(0.0, 0.36, 0.0))
        # Low rubber calf block beneath feet
        _build_calf_block("SMSeC_Block", loc=(0.0, -0.58, 0.0), width=0.60, depth=0.26, height=0.145)

        # Padded Smith barbell resting cleanly across lower/distal thighs just above knees!
        bar_ctrl = create_empty("SMSeC_BarCtrl", (0.0, rail_y, 0.635))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.190, 0.046),), shaft_len=1.34, with_pad=True)
        for sx in (-1, 1):
            _add_beveled_box(f"SMSeC_Carriage_{sx}", (sx * rail_x, 0.0, 0.0), (0.070, 0.078, 0.135), mats["steel"], 0.006, parent=bar_ctrl)

        # Seat mannequin squarely on front end of flat bench (bench top Z = 0.45m -> hip Z ≈ 0.54m)
        arm.location = Vector((0.0, 0.06, -0.43))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (4, 0, 0))
        set_finger_grip(arm, "l", 0.88)
        set_finger_grip(arm, "r", 0.88)

        # Hands steady the padded Smith bar cleanly outside thighs
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.34, 0.0, 0.025))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.44, 0.05, 0.72))

        ball_y, ball_z = -0.505, 0.158
        for f in SAMPLE_FRAMES:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 64.0
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, -1.05, 0.56 + phase * 0.25))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))

            # Padded Smith bar rises smoothly with distal thighs along vertical rails!
            bar_z = 0.625 + phase * 0.132
            keyframe_obj_loc(bar_ctrl, f, (0.0, rail_y, bar_z))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.58, 1.12, 1.18), (0.0, -0.14, 0.86), lens=39.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": LABELS["smith-machine-seated-calf-raise"]}

    BUILDERS = {
        "single-leg-dumbbell-rdl": build_single_leg_dumbbell_rdl,
        "barbell-stiff-leg-deadlift": build_barbell_stiff_leg_deadlift,
        "barbell-good-morning": build_barbell_good_morning,
        "smith-machine-good-morning": build_smith_machine_good_morning,
        "kickstand-dumbbell-rdl": build_kickstand_dumbbell_rdl,
        "cable-romanian-deadlift": build_cable_romanian_deadlift,
        "single-leg-seated-leg-curl": build_single_leg_seated_leg_curl,
        "standing-single-leg-curl-machine": build_standing_single_leg_curl_machine,
        "assisted-nordic-hamstring-curl": build_assisted_nordic_hamstring_curl,
        "smith-machine-standing-calf-raise": build_smith_machine_standing_calf_raise,
        "donkey-calf-raise-machine": build_donkey_calf_raise_machine,
        "single-leg-dumbbell-calf-raise": build_single_leg_dumbbell_calf_raise,
        "smith-machine-seated-calf-raise": build_smith_machine_seated_calf_raise,
    }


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


def build_preflight_grid(pairs, output_path, header_title, panel_size=260):
    """2-frame-per-exercise preflight QA grid (2 exercises per row)."""
    from PIL import Image, ImageDraw
    cols = 2
    rows = math.ceil(len(pairs) / cols)
    pad = 14
    pair_gap = 6
    col_gap = 22
    label_h = 28
    header_h = 58
    pair_w = panel_size * 2 + pair_gap
    total_w = pad * 2 + cols * pair_w + (cols - 1) * col_gap
    row_h = label_h + panel_size + 14
    total_h = header_h + rows * row_h + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_hdr = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_lbl = _load_font(14, bold=True)
    f_tag = _load_font(11, bold=True)

    draw.rectangle([pad, 15, pad + 4, 42], fill=(0, 229, 255))
    draw.text((pad + 14, 15), header_title, fill=(242, 246, 255), font=f_hdr)
    draw.text((total_w - pad, 22), f"{len(pairs)} EXERCISES  •  F01 / F25", fill=(130, 148, 175), font=f_sub, anchor="ra")

    for idx, (ex_id, label, p_f01, p_f25) in enumerate(pairs):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (pair_w + col_gap)
        y0 = header_h + r * row_h
        draw.text((x0 + 2, y0 + 5), f"{idx + 1:02d}. {label}  ({ex_id})", fill=(232, 240, 252), font=f_lbl)
        for j, (fpath, tag) in enumerate(((p_f01, "F01"), (p_f25, "F25"))):
            px = x0 + j * (panel_size + pair_gap)
            py = y0 + label_h
            img = Image.open(fpath).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            draw.rectangle([px - 1, py - 1, px + panel_size, py + panel_size], outline=(35, 44, 61), width=1)
            canvas.paste(img, (px, py))
            draw.rectangle([px + 4, py + 4, px + 44, py + 22], fill=(8, 12, 18))
            draw.text((px + 9, py + 7), tag, fill=(0, 229, 255), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"PREFLIGHT_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def build_4frame_qa_sheet(rows_data, output_path, header_title, panel_size=260):
    """4-keyframe-per-exercise labeled studio QA contact sheet across all 13 v2 exercises."""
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

    for idx, (ex_id, label, frame_paths) in enumerate(rows_data):
        y0 = header_h + idx * row_h
        draw.text((pad + 2, y0 + 6), f"{idx + 1:02d}. {label}  ({ex_id})", fill=(235, 242, 255), font=f_lbl)
        for j, (fnum, fpath) in enumerate(zip(CONTACT_FRAMES, frame_paths)):
            px = pad + j * (panel_size + gap)
            py = y0 + label_h
            img = Image.open(fpath).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            draw.rectangle([px - 1, py - 1, px + panel_size, py + panel_size], outline=(35, 44, 61), width=1)
            canvas.paste(img, (px, py))
            tag = f"F{fnum:02d}"
            draw.rectangle([px + 4, py + 4, px + 44, py + 22], fill=(8, 12, 18))
            draw.text((px + 9, py + 7), tag, fill=(0, 229, 255), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def _run_blender_single(args):
    import bpy
    ex_id = args.exercise
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=args.res, samples=args.samples, frame_end=args.frames)
    hero_f = meta["hero_frame"]

    if args.mode == "preflight":
        out_dir = f"/tmp/preflight_hc_v2/{ex_id}"
        os.makedirs(out_dir, exist_ok=True)
        for tag, fnum in (("f01", 1), ("f25", 25)):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(out_dir, f"{tag}.png")
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s", flush=True)
    elif args.mode == "full":
        seq_dir = f"/tmp/render_hc_v2_{ex_id}"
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

        # Save all 4 QA keyframes (F01, F13, F25, F37)
        qa_dir = f"/tmp/qa_hc_v2/{ex_id}"
        os.makedirs(qa_dir, exist_ok=True)
        for fnum in CONTACT_FRAMES:
            src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
            shutil.copy2(src, os.path.join(qa_dir, f"f{fnum:02d}.png"))

        # Encode peak-contraction 640x640 WebP q=82 thumbnail
        peak_png = os.path.join(seq_dir, f"frame_{hero_f:04d}.png")
        thumb_dst = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", peak_png,
                "-c:v", "libwebp", "-quality", "82",
                thumb_dst,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        shutil.rmtree(seq_dir, ignore_errors=True)
        print(
            f"FULL_DONE {ex_id}: render={dt_render:.2f}s mp4={os.path.getsize(mp4_dst)}B thumb={os.path.getsize(thumb_dst)}B",
            flush=True,
        )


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
    # Also run decode integrity test (ignoring benign tmux LD_LIBRARY_PATH libncursesw warnings if any)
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


def _run_batch_driver(args):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from PIL import Image

    blender_bin = args.blender
    exercises = args.exercises.split(",") if args.exercises else list(EXERCISE_IDS)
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
        pairs = []
        for ex_id in EXERCISE_IDS:
            p01 = f"/tmp/preflight_hc_v2/{ex_id}/f01.png"
            p25 = f"/tmp/preflight_hc_v2/{ex_id}/f25.png"
            if os.path.exists(p01) and os.path.exists(p25):
                pairs.append((ex_id, LABELS[ex_id], p01, p25))
        build_preflight_grid(pairs, PREFLIGHT_SHEET_PATH, "PREFLIGHT QA v2  •  HAMSTRINGS & CALVES (320x320 @ 8spp)", panel_size=240)
    elif args.mode in ("full", "finalize"):
        rows_data = []
        for ex_id in EXERCISE_IDS:
            fpaths = [f"/tmp/qa_hc_v2/{ex_id}/f{fnum:02d}.png" for fnum in CONTACT_FRAMES]
            if all(os.path.exists(p) for p in fpaths):
                rows_data.append((ex_id, LABELS[ex_id], fpaths))
        if len(rows_data) == len(EXERCISE_IDS):
            build_4frame_qa_sheet(rows_data, QA_SHEET_PATH, "FINAL STUDIO QA v2  •  HAMSTRINGS & CALVES (640x640 @ 16spp)", panel_size=260)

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
                "durationMs": 2000,
                "width": 640,
                "height": 640,
            })
        if len(manifest) == len(EXERCISE_IDS):
            with open(MANIFEST_PATH, "w") as f:
                json.dump(manifest, f, indent=2)
            print(f"MANIFEST_SAVED {MANIFEST_PATH} ({len(manifest)} entries)", flush=True)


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
        p.add_argument("--blender", default="/tmp/blender-4.2.23-linux-x64/blender")
        p.add_argument("--workers", type=int, default=2)
        p.add_argument("--exercises", default="", help="Optional comma-separated subset of exercise IDs")
        _run_batch_driver(p.parse_args())


if __name__ == "__main__":
    main()
