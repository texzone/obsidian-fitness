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
    "seated-leg-curl",
    "lying-leg-curl",
    "dumbbell-romanian-deadlift",
    "barbell-romanian-deadlift",
    "smith-machine-romanian-deadlift",
    "cable-pull-through",
    "stability-ball-hamstring-curl",
    "standing-calf-raise-machine",
    "seated-calf-raise-machine",
    "leg-press-calf-raise",
    "dumbbell-standing-calf-raise",
]

MEDIA_EXERCISES_DIR = os.path.join(STORE_ROOT, "media", "exercises")
MEDIA_QA_DIR = os.path.join(STORE_ROOT, "media", "qa")
MANIFEST_PATH = os.path.join(SLICE_DIR, "hamstrings_calves_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_hamstrings_calves.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_hamstrings_calves.png"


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
        _make_mat,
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

    def _build_weight_stack(prefix, root, loc, plates=12, pin_idx=6):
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
        _add_cyl(f"{prefix}_Pin", (x0, y0 - 0.06, z0 + 0.14 + pin_idx * 0.052), 0.010, 0.042, mats["accent"],
                 16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    def _build_olympic_barbell(bar_ctrl, plate_pairs=((0.225, 0.050), (0.175, 0.036)), shaft_len=1.34):
        mats = get_gym_materials()
        _add_cyl("Bar_Shaft", (0, 0, 0), 0.0145, shaft_len, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
        for sx in (-1, 1):
            sleeve_start = shaft_len * 0.5
            _add_cyl(f"Bar_Shoulder_{sx}", (sx * (sleeve_start + 0.015), 0, 0), 0.034, 0.030, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            _add_cyl(f"Bar_Sleeve_{sx}", (sx * (sleeve_start + 0.19), 0, 0), 0.0245, 0.34, mats["chrome"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
            x_cur = sleeve_start + 0.034
            for idx, (rad, thick) in enumerate(plate_pairs):
                cx = sx * (x_cur + thick * 0.5)
                _add_cyl(f"Bar_Plate_{sx}_{idx}", (cx, 0, 0), rad, thick, mats["rubber"], 36, rot=(0, math.pi / 2, 0), bevel_width=0.009, parent=bar_ctrl)
                _add_cyl(f"Bar_PlateHub_{sx}_{idx}", (cx, 0, 0), 0.052, thick + 0.003, mats["steel"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
                if idx == 0:
                    _add_cyl(f"Bar_Ring_{sx}", (sx * (x_cur + thick + 0.001), 0, 0), rad * 0.42, 0.004, mats["chrome"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=bar_ctrl)
                x_cur += thick + 0.006
            _add_cyl(f"Bar_Collar_{sx}", (sx * (x_cur + 0.022), 0, 0), 0.036, 0.038, mats["steel"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

    def _build_platform_mat(name="LiftingPlatform", dims=(1.55, 1.05, 0.018), loc=(0.0, 0.0, 0.009)):
        mats = get_gym_materials()
        _add_beveled_box(name, loc, dims, mats["rubber"], bevel_width=0.006, segments=2)

    # =========================================================================
    # 1. SEATED LEG CURL MACHINE
    # =========================================================================
    def build_seated_leg_curl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("calves",),
        )
        _set_secondary_glow(mat, 0.52)

        mats = get_gym_materials()
        root = create_empty("SeatedLegCurlRoot", (0, 0, 0))

        # Seat top Z = 0.58m so deep under-seat curl has generous floor clearance
        _add_beveled_box("SLC_BaseSpine", (0.0, -0.18, 0.032), (0.12, 1.24, 0.064), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SLC_RearFoot", (0.0, 0.36, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SLC_FrontFoot", (0.0, -0.74, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)

        # Seat post & pad
        _add_beveled_box("SLC_SeatPost", (0.0, 0.06, 0.28), (0.08, 0.08, 0.50), mats["steel"], 0.006, parent=root)
        _add_beveled_box("SLC_SeatPad", (0.0, -0.08, 0.545), (0.40, 0.44, 0.070), mats["leather"], 0.018, segments=4, parent=root)

        # Slightly reclined backrest (-8 deg)
        _add_beveled_box("SLC_BackPost", (0.0, 0.22, 0.72), (0.07, 0.07, 0.74), mats["steel"], 0.006, rot=(math.radians(-8), 0, 0), parent=root)
        _add_beveled_box("SLC_BackPad", (0.0, 0.16, 0.90), (0.36, 0.075, 0.54), mats["leather"], 0.020, segments=4, rot=(math.radians(-8), 0, 0), parent=root)

        # Side weight stack offset cleanly on athlete's left (+X? No, camera is on +X right-front/rear so put stack on -X!)
        _build_weight_stack("SLC_Stack", root, (-0.72, -0.22, 0.0), plates=11, pin_idx=6)
        _add_beveled_box("SLC_StackBridge", (-0.36, -0.22, 0.032), (0.72, 0.08, 0.060), mats["steel"], 0.006, parent=root)

        # Exact knee pivot axle: athlete seated with pelvis at (0, 0.0, 0.65), hip at (0.11, 0.0, 0.64),
        # knee forward at Y = -0.44, Z = 0.62
        ky, kz = -0.44, 0.62

        # Cam pivot tower on -X side (far side from +X camera so hamstrings are completely unobstructed!)
        _add_beveled_box("SLC_CamPost", (-0.30, ky, kz * 0.5), (0.068, 0.08, kz), mats["steel"], 0.006, parent=root)
        _add_cyl("SLC_CamWheel", (-0.30, ky, kz), 0.125, 0.036, mats["steel"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        _add_cyl("SLC_CamAccent", (-0.322, ky, kz), 0.042, 0.012, mats["accent"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl("SLC_PivotAxle", (-0.27, ky, kz), 0.022, 0.10, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Hinged thigh lap restraint pad locking over mid-to-lower thighs + twin side handles
        _add_beveled_box("SLC_LapArm", (-0.28, -0.37, 0.725), (0.045, 0.22, 0.045), mats["steel"], 0.005, parent=root)
        _add_cyl("SLC_LapBar", (0.0, -0.32, 0.725), 0.016, 0.62, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        _add_cyl("SLC_LapPad", (0.0, -0.32, 0.725), 0.064, 0.44, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.018, parent=root)
        for sx in (-1, 1):
            _add_cyl(f"SLC_Grip_{sx}", (sx * 0.28, -0.32, 0.725), 0.019, 0.11, mats["rubber"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

        # Pivoting ankle roller lever arm centered at exact knee pivot (0, ky, kz)
        lever_pivot = create_empty("SLC_LeverPivot", (0.0, ky, kz))
        # At rot_x = 0, lever points along -Y (length 0.42m) with cushioned roller snugly behind Achilles/lower calf
        _add_beveled_box("SLC_LeverArm", (-0.26, -0.20, -0.025), (0.042, 0.42, 0.048), mats["steel"], 0.005, parent=lever_pivot)
        _add_cyl("SLC_RollerShaft", (0.0, -0.395, -0.056), 0.016, 0.56, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
        _add_cyl("SLC_AnkleRoller", (0.02, -0.395, -0.056), 0.054, 0.46, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.016, parent=lever_pivot)

        # Seat mannequin squarely on pad (rest pelvis Z = 0.983 -> offset -0.31 puts hip at Z=0.659, buttocks flush on Z=0.58)
        arm.location = Vector((0.0, 0.02, -0.32))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Upright seated posture against 8 deg reclined backrest
        set_pose_bone_rot(arm, "pelvis", (-6, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (8, 0, 0))

        # Hands gripping the thigh lap restraint side handles
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.28, -0.32, 0.735))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.44, 0.12, 0.72))

        # Knees stay locked at horizontal height under lap roller
        ik["Pole_Knee_L"].location = Vector((0.16, -0.44, 1.35))
        ik["Pole_Knee_R"].location = Vector((-0.16, -0.44, 1.35))

        # Circular curl arc around knee pivot (ky, kz), L_calf = 0.450
        # theta_deg = angle below -Y horizontal: 14 deg (extended ~166 deg) -> 112 deg (deep under-seat curl)
        L_calf = 0.448
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            # Smooth cosine ease: 0 at F1/F49, 1 at F25
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            theta_deg = 14.0 + phase * 98.0
            th = math.radians(theta_deg)
            ay = ky - L_calf * math.cos(th)
            az = kz - L_calf * math.sin(th)
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.145, ay, az))
            # Softly dorsiflexed toes throughout curl
            for side in ("l", "r"):
                keyframe_pose_bone_rot(arm, f"foot_{side}", f, (-14.0 - phase * 6.0, 0, 0))
            # Rotate lever pivot around +X: rotating (-Y) by +theta around +X moves -Y toward -Z!
            # Wait: check right-hand rule around +X: (0, -1, 0) rotated by +th -> (0, -cos(th), -sin(th))! YES!
            keyframe_obj_rot(lever_pivot, f, (theta_deg, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.55), (25, 2.20), (37, 1.55), (49, 1.10)])
        smooth_all_actions()

        # Side-3/4 right camera showcasing locked thigh pad, cam pivot, glowing cyan hamstrings & deep under-seat arc
        setup_camera((2.38, -0.42, 1.18), (0.0, -0.26, 0.72), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "SEATED LEG CURL MACHINE"}

    # =========================================================================
    # 2. LYING LEG CURL MACHINE
    # =========================================================================
    def build_lying_leg_curl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("calves", "glutes"),
        )
        _set_secondary_glow(mat, 0.62)

        mats = get_gym_materials()
        root = create_empty("LyingLegCurlRoot", (0, 0, 0))

        # Prone V-angled bench pad: head toward -Y, knees past +Y pad edge at Y = +0.46, Z = 0.56
        _add_beveled_box("LLC_BaseSpine", (0.0, 0.05, 0.032), (0.12, 1.56, 0.064), mats["steel"], 0.007, parent=root)
        _add_beveled_box("LLC_FrontFoot", (0.0, -0.68, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("LLC_RearFoot", (0.0, 0.78, 0.030), (0.64, 0.08, 0.060), mats["steel"], 0.007, parent=root)

        # Support posts
        _add_beveled_box("LLC_PostF", (0.0, -0.42, 0.25), (0.075, 0.075, 0.44), mats["steel"], 0.006, parent=root)
        _add_beveled_box("LLC_PostM", (0.0, 0.04, 0.28), (0.075, 0.075, 0.50), mats["steel"], 0.006, parent=root)
        _add_beveled_box("LLC_PostR", (0.0, 0.36, 0.25), (0.075, 0.075, 0.44), mats["steel"], 0.006, parent=root)

        # Slightly V-angled prone leather cushions (chest pad slopes gently down toward -Y, thigh pad slopes gently down toward +Y)
        _add_beveled_box("LLC_ChestPad", (0.0, -0.32, 0.51), (0.38, 0.72, 0.070), mats["leather"], 0.018, segments=4, rot=(math.radians(5), 0, 0), parent=root)
        _add_beveled_box("LLC_ThighPad", (0.0, 0.22, 0.515), (0.38, 0.44, 0.070), mats["leather"], 0.018, segments=4, rot=(math.radians(-6), 0, 0), parent=root)

        # Front handles under chest pad
        _add_cyl("LLC_HandleBar", (0.0, -0.64, 0.39), 0.015, 0.54, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"LLC_HandleArm_{sx}", (sx * 0.20, -0.58, 0.44), (0.035, 0.16, 0.035), mats["steel"], 0.004, parent=root)
            _add_cyl(f"LLC_Grip_{sx}", (sx * 0.24, -0.64, 0.39), 0.019, 0.11, mats["rubber"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)

        # Weight stack on far (-X) side so camera on +X has clean view of athlete & lever
        _build_weight_stack("LLC_Stack", root, (-0.72, -0.18, 0.0), plates=11, pin_idx=6)
        _add_beveled_box("LLC_StackBridge", (-0.36, -0.18, 0.032), (0.72, 0.08, 0.060), mats["steel"], 0.006, parent=root)

        # Exact knee pivot aligned just past thigh pad edge
        ky, kz = 0.44, 0.565
        _add_beveled_box("LLC_CamPost", (-0.30, ky, kz * 0.5), (0.068, 0.08, kz), mats["steel"], 0.006, parent=root)
        _add_cyl("LLC_CamWheel", (-0.30, ky, kz), 0.125, 0.036, mats["steel"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.004, parent=root)
        _add_cyl("LLC_CamAccent", (-0.322, ky, kz), 0.042, 0.012, mats["accent"], 24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Pivoting ankle roller lever centered at (0, ky, kz)
        # At rot_x = 0, lever extends along +Y; roller sits cleanly behind (+Z) the Achilles/lower calves!
        lever_pivot = create_empty("LLC_LeverPivot", (0.0, ky, kz))
        _add_beveled_box("LLC_LeverArm", (-0.26, 0.185, 0.025), (0.042, 0.39, 0.048), mats["steel"], 0.005, parent=lever_pivot)
        _add_cyl("LLC_RollerShaft", (0.0, 0.365, 0.066), 0.016, 0.56, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever_pivot)
        _add_cyl("LLC_AnkleRoller", (0.02, 0.365, 0.066), 0.054, 0.46, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.016, parent=lever_pivot)

        # Prone athlete: +90 deg X maps +Z (head) -> -Y, +Y (back/hamstrings/glutes) -> +Z (UP!), -Y (chest) -> -Z (on pad)
        # Rest hip is at (0.11, 0.001, 0.969); after +90 X rot -> (0.11, -0.969, +0.001).
        # Placing arm at (0, +0.98, 0.625) puts hip at Y=+0.01, Z=0.626, head at Y=-0.82, knees at Y=+0.45!
        arm.rotation_euler = Euler((math.pi / 2, 0.0, 0.0), "XYZ")
        arm.location = Vector((0.0, 0.98, 0.625))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Subtle natural prone arch matching V-pad, head slightly lifted looking forward
        set_pose_bone_rot(arm, "pelvis", (-4, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-16, 0, 0))

        # Hands holding front grips
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.24, -0.64, 0.40))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.60, -0.45, 0.62))

        # Pole knees DOWNWARD (-Z) so knees bend UPWARD (+Z) toward glutes!
        ik["Pole_Knee_L"].location = Vector((0.15, ky, -0.40))
        ik["Pole_Knee_R"].location = Vector((-0.15, ky, -0.40))

        # Circular heel-to-glute arc around (ky, kz):
        # theta_deg above +Y horizontal: 10 deg (extended ~170 deg) -> 110 deg (curled tightly toward glutes)
        L_calf = 0.448
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            theta_deg = 10.0 + phase * 100.0
            th = math.radians(theta_deg)
            ay = ky + L_calf * math.cos(th)
            az = kz + L_calf * math.sin(th)
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.145, ay, az))
            for side in ("l", "r"):
                keyframe_pose_bone_rot(arm, f"foot_{side}", f, (-14.0, 0, 0))
            keyframe_obj_rot(lever_pivot, f, (theta_deg, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.60), (25, 2.25), (37, 1.60), (49, 1.15)])
        smooth_all_actions()

        # Elevated 3/4 side-rear right showing glowing cyan hamstrings & glutes facing up, pelvis flat, clean curl arc
        setup_camera((2.28, 1.25, 1.56), (0.0, 0.00, 0.68), lens=42.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "LYING LEG CURL MACHINE"}

    # =========================================================================
    # SHARED RDL HIP-HINGE HELPER
    # =========================================================================
    def _animate_rdl_hinge(arm, ik, stance_x=0.165, max_pelvis_deg=72.0, max_hip_back=0.22, max_hip_drop=0.035):
        """Animate a crisp textbook flat-back hip hinge with locked ~162 deg soft knees."""
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * stance_x, 0.0, 0.074))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * (stance_x + 0.02), -0.65, 0.52))
            set_pose_bone_rot(arm, f"foot_{side.lower()}", (0.0, 0.0, 0.0))

        # Keep spine strictly flat/neutral (slight bracing, zero rounding!)
        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * (max_pelvis_deg - 4.0)
            hip_y = phase * max_hip_back
            hip_z = -0.022 - phase * max_hip_drop
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            # Keep neck aligned with neutral spine (slight counter-extension so gaze stays natural)
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 12.0, 0.0, 0.0))
            # Slightly adjust foot X rotation so sneaker stays flat as shin tilts minimally (~5 deg)
            foot_comp = -phase * 4.0
            keyframe_pose_bone_rot(arm, "foot_l", f, (foot_comp, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (foot_comp, 0.0, 0.0))

    # =========================================================================
    # 3. DUMBBELL ROMANIAN DEADLIFT
    # =========================================================================
    def build_dumbbell_romanian_deadlift(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("glutes", "lower_back", "forearms"),
        )
        _set_secondary_glow(mat, 0.38)

        arm.location = Vector((0.0, 0.0, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)
        _animate_rdl_hinge(arm, ik, stance_x=0.165, max_pelvis_deg=72.0, max_hip_back=0.22, max_hip_drop=0.035)

        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("RDL_DB_L", scale=1.04)
        db_r = build_hex_dumbbell("RDL_DB_R", scale=1.04)
        _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, -14))
        _attach_prop(db_r, ik["IK_Hand_R"], offset=(0.0, 0.0, -0.032), rot_deg=(0, 0, 14))

        # Dumbbells glide straight down grazing front of thighs -> upper/mid shins
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            hy = -0.145 - phase * 0.005
            hz = 0.875 - phase * 0.345
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * 0.195, hy, hz))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.30, 0.25 - phase * 0.20, 1.08 - phase * 0.18))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        # Side-rear 3/4 right showcasing pure backward hip hinge, flat spine, leg-grazing DB path & glowing hamstrings
        setup_camera((2.42, 0.88, 1.32), (0.0, 0.04, 0.94), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "DUMBBELL ROMANIAN DEADLIFT"}

    # =========================================================================
    # 4. BARBELL ROMANIAN DEADLIFT
    # =========================================================================
    def build_barbell_romanian_deadlift(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("glutes", "lower_back", "lats", "forearms"),
        )
        _set_secondary_glow(mat, 0.38)

        _build_platform_mat("BB_RDL_Platform", dims=(1.70, 1.10, 0.018), loc=(0.0, 0.05, 0.009))

        arm.location = Vector((0.0, 0.0, -0.005))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Slightly elevated foot target Z = 0.090 to stand flush atop 18mm rubber lifting platform
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.165, 0.0, 0.092))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.185, -0.65, 0.54))

        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))

        bar_ctrl = create_empty("BB_RDL_BarCtrl", (0.0, -0.145, 0.89))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.220, 0.050), (0.175, 0.036)), shaft_len=1.32)

        set_finger_grip(arm, "l", 0.94)
        set_finger_grip(arm, "r", 0.94)

        # Lock hands snugly onto barbell shaft just outside thighs
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.275, 0.0, 0.025))

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 71.0
            hip_y = phase * 0.225
            hip_z = -0.004 - phase * 0.038
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 12.0, 0.0, 0.0))
            foot_comp = -phase * 4.0
            keyframe_pose_bone_rot(arm, "foot_l", f, (foot_comp, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (foot_comp, 0.0, 0.0))

            # Strictly vertical bar path shaving thighs -> mid-shins
            bar_z = 0.875 - phase * 0.350
            keyframe_obj_loc(bar_ctrl, f, (0.0, -0.145, bar_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.36, 0.25 - phase * 0.22, 1.08 - phase * 0.20))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.56, 0.96, 1.34), (0.0, 0.04, 0.94), lens=42.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "BARBELL ROMANIAN DEADLIFT"}

    # =========================================================================
    # 5. SMITH MACHINE ROMANIAN DEADLIFT
    # =========================================================================
    def build_smith_machine_romanian_deadlift(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("glutes", "lower_back"),
        )
        _set_secondary_glow(mat, 0.56)

        mats = get_gym_materials()
        root = create_empty("SmithMachineRoot", (0, 0, 0))

        rail_x = 0.64
        rail_y = -0.145

        # Heavy anodized steel H-base frame
        for sx in (-1, 1):
            _add_beveled_box(f"SM_BaseSide_{sx}", (sx * 0.72, -0.05, 0.035), (0.085, 1.18, 0.070), mats["steel"], 0.007, parent=root)
            # Main front vertical frame posts & rear stabilizer posts
            _add_beveled_box(f"SM_PostF_{sx}", (sx * 0.72, -0.30, 1.10), (0.078, 0.078, 2.14), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"SM_PostR_{sx}", (sx * 0.72, 0.42, 1.10), (0.072, 0.072, 2.14), mats["steel"], 0.007, parent=root)
            _add_beveled_box(f"SM_TopSide_{sx}", (sx * 0.72, 0.06, 2.14), (0.076, 0.80, 0.076), mats["steel"], 0.007, parent=root)
            # Precision vertical brushed-chrome linear guide rails at rail_y
            _add_cyl(f"SM_Rail_{sx}", (sx * rail_x, rail_y, 1.09), 0.017, 2.04, mats["chrome"], 20, bevel_width=0.001, parent=root)
            # Safety catch stops set below knee level (Z = 0.36m)
            _add_beveled_box(f"SM_Safety_{sx}", (sx * rail_x, rail_y, 0.36), (0.075, 0.090, 0.065), mats["steel"], 0.006, parent=root)
            _add_cyl(f"SM_SafetyPin_{sx}", (sx * (rail_x - 0.04), rail_y, 0.36), 0.014, 0.032, mats["accent"], 16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
            # Hook latch rack strip
            for hz in (0.58, 0.78, 0.98, 1.18, 1.38, 1.58):
                _add_beveled_box(f"SM_Hook_{sx}_{int(hz*100)}", (sx * 0.69, -0.22, hz), (0.03, 0.06, 0.025), mats["chrome"], 0.003, parent=root)

        # Rear bottom & top crossbars
        _add_beveled_box("SM_RearCrossBot", (0.0, 0.42, 0.035), (1.48, 0.08, 0.070), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SM_TopCrossF", (0.0, -0.30, 2.14), (1.52, 0.08, 0.080), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SM_TopCrossR", (0.0, 0.42, 2.14), (1.52, 0.08, 0.076), mats["steel"], 0.007, parent=root)

        # Guided Smith barbell + linear bearing sleeves
        bar_ctrl = create_empty("SM_BarCtrl", (0.0, rail_y, 0.875))
        _build_olympic_barbell(bar_ctrl, plate_pairs=((0.205, 0.048),), shaft_len=1.34)
        for sx in (-1, 1):
            _add_beveled_box(f"SM_Carriage_{sx}", (sx * rail_x, 0.0, 0.0), (0.070, 0.078, 0.135), mats["steel"], 0.006, parent=bar_ctrl)

        arm.location = Vector((0.0, 0.0, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)
        _animate_rdl_hinge(arm, ik, stance_x=0.165, max_pelvis_deg=74.0, max_hip_back=0.225, max_hip_drop=0.036)

        set_finger_grip(arm, "l", 0.94)
        set_finger_grip(arm, "r", 0.94)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = bar_ctrl
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.275, 0.0, 0.025))

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            bar_z = 0.860 - phase * 0.340
            keyframe_obj_loc(bar_ctrl, f, (0.0, rail_y, bar_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.36, 0.25 - phase * 0.22, 1.08 - phase * 0.20))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        setup_camera((2.72, 1.08, 1.38), (0.0, 0.02, 1.00), lens=40.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "SMITH MACHINE RDL"}

    # =========================================================================
    # 6. CABLE ROPE PULL-THROUGH
    # =========================================================================
    def build_cable_pull_through(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings", "glutes"),
            secondary_muscles=("lower_back",),
        )
        _set_secondary_glow(mat, 0.58)

        mats = get_gym_materials()
        # Low-pulley cable tower positioned BEHIND athlete at Y = +0.94m, facing -Y toward athlete
        tower = create_empty("LowCableTowerRoot", (0.0, 0.94, 0.0))
        _add_beveled_box("LCT_Base", (0.0, 0.08, 0.030), (0.64, 0.50, 0.060), mats["steel"], 0.008, parent=tower)
        for sx in (-1, 1):
            _add_beveled_box(f"LCT_Post_{sx}", (sx * 0.24, 0.12, 1.04), (0.070, 0.070, 2.02), mats["steel"], 0.007, parent=tower)
            _add_cyl(f"LCT_Rod_{sx}", (sx * 0.11, 0.12, 0.98), 0.011, 1.86, mats["chrome"], 16, bevel_width=0.001, parent=tower)
        _add_beveled_box("LCT_TopBar", (0.0, 0.12, 2.05), (0.58, 0.09, 0.08), mats["steel"], 0.008, parent=tower)
        for i in range(12):
            pz = 0.16 + i * 0.055
            _add_beveled_box(f"LCT_Plate_{i}", (0.0, 0.12, pz), (0.34, 0.11, 0.044), mats["rubber"], 0.005, segments=2, parent=tower)
        _add_cyl("LCT_Pin", (0.0, 0.055, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"], 16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=tower)

        # Low pulley carriage & wheel protruding toward -Y (athlete side) at Z = 0.20m
        _add_beveled_box("LCT_LowHousing", (0.0, -0.14, 0.20), (0.085, 0.24, 0.14), mats["steel"], 0.006, parent=tower)
        _add_cyl("LCT_LowPulley", (0.0, -0.22, 0.20), 0.058, 0.022, mats["chrome"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=tower)
        pulley_anchor = create_empty("LCT_PulleyAnchor", (0.0, 0.69, 0.20))

        arm.location = Vector((0.0, -0.04, -0.022))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Wide athletic stance straddling low cable cleanly
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.26, -0.04, 0.074))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.30, -0.68, 0.52))

        set_pose_bone_rot(arm, "spine_01", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (1.0, 0.0, 0.0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Dynamic low cable + dual-end braided rope between legs
        knot_ctrl = create_empty("PT_RopeKnot", (0.0, 0.02, 0.72))
        grip_l = create_empty("PT_Grip_L", (0.0, 0.0, -0.01), parent=ik["IK_Hand_L"])
        grip_r = create_empty("PT_Grip_R", (0.0, 0.0, -0.01), parent=ik["IK_Hand_R"])
        create_dynamic_segment("PT_Cable", pulley_anchor, knot_ctrl, 0.0048, mats["cable"])
        _add_cyl("PT_Hub", (0, 0, 0), 0.017, 0.050, mats["chrome"], 20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=knot_ctrl)
        create_dynamic_segment("PT_Tail_L", knot_ctrl, grip_l, 0.015, mats["rope"])
        create_dynamic_segment("PT_Tail_R", knot_ctrl, grip_r, 0.015, mats["rope"])
        for side, g in (("L", grip_l), ("R", grip_r)):
            _add_cyl(f"PT_Stop_{side}", (0.0, -0.035, 0.0), 0.024, 0.038, mats["rubber"], 24, rot=(math.pi / 2, 0, 0), bevel_width=0.005, parent=g)

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            pelvis_deg = 4.0 + phase * 68.0
            hip_y = -0.04 + phase * 0.21
            hip_z = -0.022 - phase * 0.038
            keyframe_obj_loc(arm, f, (0.0, hip_y, hip_z))
            keyframe_pose_bone_rot(arm, "pelvis", f, (pelvis_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (-2.0 - phase * 11.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_l", f, (-phase * 4.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (-phase * 4.0, 0.0, 0.0))

            # Straight relaxed arms guided smoothly back between thighs by taut cable
            # F1 (top squeeze): hands at (±0.10, -0.14, 0.85), knot at (0, -0.01, 0.72)
            # F25 (deep hinge): hands at (±0.11, +0.06, 0.62), knot at (0, +0.20, 0.52)
            hy = -0.14 + phase * 0.20
            hz = 0.85 - phase * 0.23
            ky_k = -0.01 + phase * 0.21
            kz_k = 0.72 - phase * 0.20
            keyframe_obj_loc(knot_ctrl, f, (0.0, ky_k, kz_k))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * (0.10 + phase * 0.015), hy, hz))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.32, 0.18 - phase * 0.18, 1.06 - phase * 0.18))

        # Peak glute + hamstring glow on deep hinge & crisp top squeeze
        keyframe_muscle_pulse(mat, [(1, 1.35), (13, 1.65), (25, 2.25), (37, 1.75), (49, 1.35)])
        smooth_all_actions()

        setup_camera((2.86, 0.68, 1.34), (0.0, 0.42, 0.96), lens=40.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "CABLE ROPE PULL-THROUGH"}

    # =========================================================================
    # 7. STABILITY BALL HAMSTRING CURL
    # =========================================================================
    def build_stability_ball_hamstring_curl(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("hamstrings",),
            secondary_muscles=("glutes", "abs", "lower_back"),
        )
        _set_secondary_glow(mat, 0.50)

        mats = get_gym_materials()
        # Sleek flat exercise mat on studio floor
        _add_beveled_box("SB_Mat", (0.0, 0.16, 0.007), (0.82, 1.68, 0.014), mats["rubber"], 0.005, segments=2)

        # 65cm (R=0.315m) commercial matte stability/Swiss ball with subtle ribbed grip bands & cyan equatorial ring
        ball_r = 0.315
        ball_mat = _make_mat("SwissBallMat", (0.042, 0.052, 0.072), metallic=0.05, roughness=0.42, coat=0.25)
        ball_ctrl = create_empty("SwissBallCtrl", (0.0, -0.84, ball_r))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=ball_r, location=(0, 0, 0))
        ball = bpy.context.active_object
        ball.name = "SwissBall"
        ball.data.polygons.foreach_set("use_smooth", [True] * len(ball.data.polygons))
        ball.data.materials.append(ball_mat)
        ball.parent = ball_ctrl

        # Equatorial cyan trim band + twin dark grip rings so rolling rotation is clearly visible!
        for off_x, rad_scale, bmat in ((0.0, 1.003, mats["accent"]), (-0.09, 1.002, mats["rubber"]), (0.09, 1.002, mats["rubber"])):
            rr = math.sqrt(max(0.01, ball_r * ball_r - off_x * off_x)) * rad_scale
            bpy.ops.mesh.primitive_torus_add(
                major_segments=64, minor_segments=10,
                major_radius=rr, minor_radius=0.0055,
                location=(off_x, 0, 0), rotation=(0, math.pi / 2, 0),
            )
            ring = bpy.context.active_object
            ring.data.polygons.foreach_set("use_smooth", [True] * len(ring.data.polygons))
            ring.data.materials.append(bmat)
            ring.parent = ball_ctrl

        # Supine bridge on mat: head at +Y, legs extending toward -Y onto Swiss ball!
        # Let's anchor upper back / shoulder blades at Y ≈ +0.44, Z ≈ 0.13 and lift hips cleanly!
        # At rot_x = -105 deg: local +Z (head) points (0, +0.966, -0.259) [down toward mat!],
        # local -Y (chest) points (0, +0.259, +0.966) [up!], local +Y (back/hamstrings) points DOWN/REAR!
        # Wait: rest shoulder is at Z=1.442, pelvis at Z=0.983 (diff = +0.459).
        # At rot_x = -105 deg, if we place arm.location so shoulder sits at (0, +0.44, 0.14):
        # world_pt = arm_loc + R_x(rot) @ local_pt.
        def _arm_loc_for_shoulder(rot_deg, sh_y=0.44, sh_z=0.145):
            rad = math.radians(rot_deg)
            c, s = math.cos(rad), math.sin(rad)
            # Rest spine upper-back point (0, +0.04, 1.38)
            ly, lz = 0.04, 1.38
            wy = ly * c - lz * s
            wz = ly * s + lz * c
            return Vector((0.0, sh_y - wy, sh_z - wz))

        arm.rotation_euler = Euler((math.radians(-105.0), 0.0, 0.0), "XYZ")
        arm.location = _arm_loc_for_shoulder(-105.0)
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Hands resting flat on floor/mat angled ~30 deg out for balance
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.44, 0.02, 0.045))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.62, 0.22, 0.08))
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.16, -0.45, 1.40))

        # Keep head resting comfortably on mat (counter-flex neck forward toward +Z)
        set_pose_bone_rot(arm, "spine_01", (0.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_02", (2.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "spine_03", (6.0, 0.0, 0.0))
        set_pose_bone_rot(arm, "neck_01", (14.0, 0.0, 0.0))

        # Animate seamless 48-frame ball curl bridge:
        # F1: Straight-leg bridge (rot_x=-105, ball at Y=-0.84, ankles resting atop ball at Y=-0.82, Z=0.65)
        # F25: Deep curl bridge (rot_x=-114 so hips lift slightly higher into straight shoulder-to-knee plank,
        #      ball rolls inward to Y=-0.50, ankles at Y=-0.46, Z=0.66, soles planted on ball!)
        ball_y0 = -0.84
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            rot_deg = -105.0 - phase * 9.0
            aloc = _arm_loc_for_shoulder(rot_deg, sh_y=0.44, sh_z=0.140)
            keyframe_obj_loc(arm, f, aloc)
            keyframe_obj_rot(arm, f, (rot_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (14.0 + phase * 8.0, 0.0, 0.0))

            by = ball_y0 + phase * 0.34
            # Rolling angle around +X: moving ball toward +Y rolls counter-clockwise around +X (-Δy / R)
            roll_deg = -math.degrees((by - ball_y0) / ball_r)
            keyframe_obj_loc(ball_ctrl, f, (0.0, by, ball_r))
            keyframe_obj_rot(ball_ctrl, f, (roll_deg, 0.0, 0.0))

            # Ankles track top of rolling ball cleanly so sneaker soles hug ball surface
            ay = by + 0.03 - phase * 0.01
            az = 2.0 * ball_r + 0.018 + phase * 0.016
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.135, ay, az))
            # At straight bridge, foot slightly dorsiflexed (heels on ball); at peak curl, plantarflexed so soles plant on ball!
            f_rot = -10.0 + phase * 42.0
            keyframe_pose_bone_rot(arm, "foot_l", f, (f_rot, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (f_rot, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.65), (25, 2.25), (37, 1.65), (49, 1.15)])
        smooth_all_actions()

        # Low side-3/4 camera clearly revealing glowing cyan hamstrings under the elevated bridge + full rolling Swiss ball & head
        setup_camera((2.72, -0.56, 0.88), (0.0, -0.14, 0.42), lens=40.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "STABILITY BALL HAMSTRING CURL"}

    # =========================================================================
    # SHARED BALL-OF-FOOT CALF RAISE PIVOT HELPER
    # =========================================================================
    def _ankle_from_ball(ball_y, ball_z, phi_deg):
        """Exact ankle (y, z) when pivoting foot around fixed ball-of-foot by phi_deg (+ = tiptoe, - = heel drop)."""
        r_foot = 0.147
        alpha0 = math.atan2(0.065, 0.132)  # 26.2 deg rest angle from ball to ankle
        ang = alpha0 + math.radians(phi_deg)
        return ball_y + r_foot * math.cos(ang), ball_z + r_foot * math.sin(ang)

    # =========================================================================
    # 8. STANDING CALF RAISE MACHINE
    # =========================================================================
    def build_standing_calf_raise_machine(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        root = create_empty("StandingCalfRoot", (0, 0, 0))

        # Base frame + elevated non-slip calf foot block (top at Z = 0.18m, rear edge at Y = -0.09m so heels hang free!)
        _add_beveled_box("SCR_Base", (0.0, -0.34, 0.030), (0.72, 0.96, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SCR_BlockBase", (0.0, -0.18, 0.105), (0.56, 0.18, 0.150), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SCR_BlockTop", (0.0, -0.18, 0.182), (0.58, 0.20, 0.018), mats["rubber"], 0.004, parent=root)
        _add_beveled_box("SCR_BlockAccent", (0.0, -0.088, 0.165), (0.54, 0.008, 0.012), mats["accent"], 0.001, parent=root)

        # Front selectorized weight stack tower (at Y = -0.68m)
        _build_weight_stack("SCR_Stack", root, (0.0, -0.68, 0.0), plates=12, pin_idx=7)
        # Tall vertical guide track connecting tower to sliding shoulder yoke
        for sx in (-1, 1):
            _add_beveled_box(f"SCR_Track_{sx}", (sx * 0.22, -0.46, 0.96), (0.064, 0.064, 1.86), mats["steel"], 0.006, parent=root)

        # Sliding padded shoulder yoke assembly (moves vertically in exact lockstep with athlete!)
        yoke = create_empty("SCR_ShoulderYoke", (0.0, 0.0, 0.0))
        _add_beveled_box("SCR_YokeCross", (0.0, -0.42, 1.56), (0.52, 0.075, 0.070), mats["steel"], 0.006, parent=yoke)
        for sx in (-1, 1):
            _add_beveled_box(f"SCR_YokeArm_{sx}", (sx * 0.175, -0.22, 1.56), (0.055, 0.44, 0.055), mats["steel"], 0.006, parent=yoke)
            # Contoured matte leather shoulder pads resting right atop shoulders
            _add_beveled_box(f"SCR_ShPad_{sx}", (sx * 0.175, -0.02, 1.505), (0.125, 0.24, 0.068), mats["leather"], 0.018, segments=4, parent=yoke)
            # Front grip handles for athlete's hands
            _add_cyl(f"SCR_HandleStem_{sx}", (sx * 0.26, -0.28, 1.44), 0.014, 0.22, mats["chrome"], 18, bevel_width=0.002, parent=yoke)
            _add_cyl(f"SCR_HandleGrip_{sx}", (sx * 0.26, -0.28, 1.38), 0.020, 0.13, mats["rubber"], 20, bevel_width=0.004, parent=yoke)

        ball_y, ball_z = -0.145, 0.195
        ay0, az0 = _ankle_from_ball(ball_y, ball_z, -28.0)

        arm.location = Vector((0.0, ay0 + 0.019, az0 - 0.088))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Tall upright posture
        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)

        # Hands parented to yoke handles!
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = yoke
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.26, -0.28, 1.39))
            ik[f"Pole_Elbow_{side}"].parent = yoke
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.34, 0.18, 1.08))

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 62.0  # -28 deg deep stretch -> +34 deg high tiptoe
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            # Keep knees straight (~174 deg) as body lifts smoothly with ankles
            body_y = ay + 0.019
            body_z = az - 0.090
            keyframe_obj_loc(arm, f, (0.0, body_y, body_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, ay - 0.65, az + 0.48))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))
            # Shoulder yoke tracks exact shoulder height with zero gap
            keyframe_obj_loc(yoke, f, (0.0, 0.0, body_z - 0.005))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        # Side-rear 3/4 right showcasing glowing cyan calves, deep heel drop below block edge, tall tiptoe peak & full headroom
        setup_camera((2.48, 1.14, 1.18), (0.0, -0.20, 1.04), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "STANDING CALF RAISE MACHINE"}

    # =========================================================================
    # 9. SEATED CALF RAISE MACHINE
    # =========================================================================
    def build_seated_calf_raise_machine(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        root = create_empty("SeatedCalfRoot", (0, 0, 0))

        # Sturdy low base frame
        _add_beveled_box("SCRM_BaseSpine", (0.0, -0.24, 0.030), (0.11, 1.24, 0.060), mats["steel"], 0.007, parent=root)
        _add_beveled_box("SCRM_RearFoot", (0.0, 0.34, 0.028), (0.56, 0.075, 0.056), mats["steel"], 0.006, parent=root)
        _add_beveled_box("SCRM_FrontFoot", (0.0, -0.82, 0.028), (0.60, 0.075, 0.056), mats["steel"], 0.006, parent=root)

        # Seat post & matte leather seat pad (top at Z = 0.54m)
        _add_beveled_box("SCRM_SeatPost", (0.0, 0.04, 0.27), (0.075, 0.075, 0.46), mats["steel"], 0.006, parent=root)
        _add_beveled_box("SCRM_SeatPad", (0.0, 0.00, 0.505), (0.36, 0.38, 0.070), mats["leather"], 0.018, segments=4, parent=root)

        # Front angled footrest bar (top edge at Y = -0.52m, Z = 0.175m)
        _add_beveled_box("SCRM_FootPost", (0.0, -0.56, 0.095), (0.075, 0.075, 0.14), mats["steel"], 0.005, parent=root)
        _add_beveled_box("SCRM_FootBar", (0.0, -0.54, 0.165), (0.54, 0.13, 0.028), mats["rubber"], 0.005, rot=(math.radians(10), 0, 0), parent=root)
        _add_beveled_box("SCRM_FootAccent", (0.0, -0.475, 0.155), (0.50, 0.008, 0.010), mats["accent"], 0.001, parent=root)

        # Rear pivot tower for hinged knee-pad lever
        piv_y, piv_z = 0.28, 0.52
        _add_beveled_box("SCRM_PivotPost", (0.0, piv_y, piv_z * 0.5), (0.075, 0.075, piv_z), mats["steel"], 0.006, parent=root)
        _add_cyl("SCRM_PivotPin", (0.0, piv_y, piv_z), 0.020, 0.16, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Hinged knee-pad lever + front handles + plate-loading horn with 2 weight plates!
        lever = create_empty("SCRM_Lever", (0.0, piv_y, piv_z))
        # Lever extends from pivot (local Y=0) forward along -Y to Y=-1.04 (world Y=-0.76)
        _add_beveled_box("SCRM_LeverBeam", (0.0, -0.52, 0.16), (0.064, 1.06, 0.056), mats["steel"], 0.006, parent=lever)
        _add_beveled_box("SCRM_LeverRearDrop", (0.0, -0.02, 0.08), (0.064, 0.064, 0.18), mats["steel"], 0.005, parent=lever)
        # Knee pad crossbar & twin cylindrical thigh pads at local Y = -0.64 (world Y = -0.36, just above kneecaps!)
        _add_cyl("SCRM_KneeBar", (0.0, -0.64, 0.15), 0.016, 0.54, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever)
        for sx in (-1, 1):
            _add_cyl(f"SCRM_KneePad_{sx}", (sx * 0.165, -0.64, 0.15), 0.054, 0.19, mats["leather"], 28, rot=(0, math.pi / 2, 0), bevel_width=0.015, parent=lever)
            # Upright handles on top of knee pad bar
            _add_cyl(f"SCRM_Handle_{sx}", (sx * 0.25, -0.64, 0.24), 0.017, 0.14, mats["rubber"], 20, bevel_width=0.004, parent=lever)
        # Safety catch handle (flipped aside)
        _add_cyl("SCRM_SafetyHandle", (0.0, -0.82, 0.22), 0.012, 0.16, mats["accent"], 16, rot=(math.radians(35), 0, 0), bevel_width=0.002, parent=lever)
        # Front weight horn + twin 15kg rubber plates at local Y = -0.98 (world Y = -0.70)
        _add_cyl("SCRM_PlateHorn", (0.0, -0.98, 0.16), 0.024, 0.44, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever)
        for sx in (-1, 1):
            _add_cyl(f"SCRM_Plate_{sx}", (sx * 0.12, -0.98, 0.16), 0.185, 0.044, mats["rubber"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=lever)
            _add_cyl(f"SCRM_PlateHub_{sx}", (sx * 0.12, -0.98, 0.16), 0.045, 0.048, mats["steel"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=lever)

        # Seat mannequin upright on pad (seat top Z=0.54 -> arm.z = -0.36 puts hip at Z=0.61)
        arm.location = Vector((0.0, 0.03, -0.36))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Upright static torso
        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (4, 0, 0))
        set_finger_grip(arm, "l", 0.85)
        set_finger_grip(arm, "r", 0.85)

        # Hands rest lightly on lever handles (parented to lever so they move with knees!)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].parent = lever
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.25, -0.64, 0.25))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.42, -0.02, 0.72))

        ball_y, ball_z = -0.525, 0.182
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -28.0 + phase * 62.0  # -28 deg heel drop -> +34 deg peak raise
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                # Pole knees forward so knees rise cleanly straight upward as ankle lifts!
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, -1.05, 0.62 + phase * 0.25))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))

            # Lever rotates around +X: negative X rotation lifts local -Y (knee pad & front plates) UPWARD (+Z)!
            # Check: (0, -0.64, 0.15) rotated by -ang: z' = -0.64*sin(-ang) + 0.15*cos(-ang) = +0.64*sin(ang) + 0.15*cos(ang)
            # At F1 (stretch): knee top ~ 0.65m -> lever pad center at 0.675m -> ang ≈ 0 deg
            # At F25 (peak): knee rises ~0.125m -> pad center at 0.80m -> 0.64*sin(ang) ≈ 0.125 -> ang ≈ 11.2 deg -> rot_x = -11.2 deg!
            lever_rot_x = 3.0 - phase * 12.5
            keyframe_obj_rot(lever, f, (lever_rot_x, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.32, 0.86, 1.08), (0.0, -0.22, 0.72), lens=42.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "SEATED CALF RAISE MACHINE"}

    # =========================================================================
    # 10. LEG PRESS CALF RAISE
    # =========================================================================
    def build_leg_press_calf_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=(),
        )

        mats = get_gym_materials()
        root = create_empty("LegPressRoot", (0, 0, 0))

        # Heavy anodized steel base runners
        for sx in (-1, 1):
            _add_beveled_box(f"LP_BaseSide_{sx}", (sx * 0.42, -0.22, 0.035), (0.08, 1.72, 0.070), mats["steel"], 0.007, parent=root)
        _add_beveled_box("LP_BaseCrossF", (0.0, -1.04, 0.035), (0.92, 0.08, 0.070), mats["steel"], 0.007, parent=root)
        _add_beveled_box("LP_BaseCrossR", (0.0, 0.60, 0.035), (0.92, 0.08, 0.070), mats["steel"], 0.007, parent=root)

        # Tall front support stanchions holding the top of the 45-deg rails
        for sx in (-1, 1):
            _add_beveled_box(f"LP_FrontPost_{sx}", (sx * 0.42, -0.96, 0.78), (0.078, 0.078, 1.48), mats["steel"], 0.007, parent=root)
            # 45-degree inclined structural beams + twin chrome guide rails
            # Rail vector: rising from (Y=+0.15, Z=0.35) to (Y=-1.05, Z=1.55) -> midpoint (Y=-0.45, Z=0.95), len=1.70, rot_x = +45 deg!
            # Check: cylinder axis is local Z; rotating +45 deg around +X maps +Z -> (0, -sin45, +cos45) = (-Y, +Z)! YES!
            _add_beveled_box(f"LP_Beam_{sx}", (sx * 0.42, -0.45, 0.88), (0.070, 0.075, 1.65), mats["steel"], 0.006, rot=(math.radians(45), 0, 0), parent=root)
            _add_cyl(f"LP_Rail_{sx}", (sx * 0.34, -0.45, 0.96), 0.018, 1.62, mats["chrome"], 20, rot=(math.radians(45), 0, 0), bevel_width=0.001, parent=root)
            # Safety catch stops engaged (subtle steel block + tiny cyan pin)
            _add_beveled_box(f"LP_Safety_{sx}", (sx * 0.42, -0.18, 0.64), (0.085, 0.11, 0.055), mats["steel"], 0.005, parent=root)
            _add_cyl(f"LP_SafetyPin_{sx}", (sx * 0.465, -0.18, 0.64), 0.012, 0.025, mats["accent"], 16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        # Reclined 45-deg backrest + seat bottom + side hand grips
        _add_beveled_box("LP_SeatSupport", (0.0, 0.34, 0.25), (0.08, 0.52, 0.40), mats["steel"], 0.006, parent=root)
        _add_beveled_box("LP_SeatPad", (0.0, 0.16, 0.38), (0.40, 0.36, 0.070), mats["leather"], 0.018, segments=4, rot=(math.radians(14), 0, 0), parent=root)
        _add_beveled_box("LP_BackPad", (0.0, 0.56, 0.66), (0.42, 0.075, 0.78), mats["leather"], 0.020, segments=4, rot=(math.radians(-45), 0, 0), parent=root)
        for sx in (-1, 1):
            _add_cyl(f"LP_SideGrip_{sx}", (sx * 0.28, 0.24, 0.48), 0.019, 0.20, mats["rubber"], 20, rot=(math.radians(45), 0, 0), bevel_width=0.004, parent=root)

        # Sliding 45-degree sled carriage + wide textured footplate + loaded plates!
        sled = create_empty("LP_Sled", (0.0, -0.60, 1.15), rotation=(math.radians(45), 0, 0))
        # In sled's local frame (rotated +45 deg X): +Z points up along rail (-Y,+Z), -Y points perpendicular-down-forward, +Y points toward athlete (+Y,-Z)!
        # Wait: let's check local axes of rot_x(+45):
        # local X = (1, 0, 0)
        # local Y = (0, +0.707, +0.707) -> perpendicular UP-REAR!
        # local Z = (0, -0.707, +0.707) -> UP along the 45-deg rail!
        # So footplate perpendicular to the rail is flat in the local X-Y plane (thin in local Z)!
        _add_beveled_box("LP_Footplate", (0.0, 0.20, 0.0), (0.68, 0.54, 0.032), mats["steel"], 0.006, parent=sled)
        _add_beveled_box("LP_FootplateGrip", (0.0, 0.20, -0.018), (0.62, 0.48, 0.008), mats["rubber"], 0.003, parent=sled)
        # Lower edge accent strip where balls of feet press!
        _add_beveled_box("LP_FootplateEdge", (0.0, -0.055, -0.016), (0.62, 0.014, 0.014), mats["accent"], 0.002, parent=sled)
        # Carriage frame & plate-loading horns behind footplate (+Z in local sled frame)
        _add_beveled_box("LP_SledFrame", (0.0, 0.02, 0.14), (0.72, 0.12, 0.24), mats["steel"], 0.006, parent=sled)
        for sx in (-1, 1):
            _add_cyl(f"LP_PlateHorn_{sx}", (sx * 0.46, 0.04, 0.18), 0.024, 0.34, mats["chrome"], 20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=sled)
            _add_cyl(f"LP_PlateA_{sx}", (sx * 0.42, 0.04, 0.18), 0.205, 0.046, mats["rubber"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=sled)
            _add_cyl(f"LP_PlateB_{sx}", (sx * 0.48, 0.04, 0.18), 0.205, 0.046, mats["rubber"], 32, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=sled)

        # Reclined athlete on 45-deg backrest:
        # rot_x(-45): local +Z (head) -> (0, +0.707, +0.707) [back & up along backrest!],
        # local +Y (back) -> (0, +0.707, -0.707) [pressed flat onto backrest!].
        # Rest pelvis (0, -0.01, 0.983) rotated -45 -> (0, +0.688, +0.702).
        # To place pelvis squarely on seat at (0, +0.16, 0.49): arm.location = (0, 0.16 - 0.688, 0.49 - 0.702) = (0, -0.528, -0.212)!
        arm.rotation_euler = Euler((math.radians(-45.0), 0.0, 0.0), "XYZ")
        arm.location = Vector((0.0, -0.528, -0.212))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Back anchored flat on backrest, neutral head, hands gripping side handles
        set_pose_bone_rot(arm, "pelvis", (-3, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (16, 0, 0))
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.90)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Hand_{side}"].location = Vector((sx * 0.28, 0.24, 0.48))
            ik[f"Pole_Elbow_{side}"].location = Vector((sx * 0.52, 0.48, 0.56))
            # Knees stay slightly unlocked (~168 deg) pointing upward-front
            ik[f"Pole_Knee_{side}"].location = Vector((sx * 0.17, -0.35, 1.45))

        # Exact geometry along the 45-deg leg line:
        # Hip is at (0.11, 0.16, 0.48).
        # Direction along 45-deg rail is u = (0, -0.707, +0.707).
        # Distance from hip to ankle for a constant ~166 deg soft knee = 0.892m!
        # Let ankle stay STRICTLY FIXED at distance 0.890m along 45 deg:
        #   ankle = (sx * 0.16, 0.16 - 0.890 * 0.707, 0.48 + 0.890 * 0.707) = (sx * 0.16, -0.469, 1.109)!
        # WAIT: if the ankle stays strictly fixed while the foot plantarflexes/dorsiflexes, then:
        #   - Knee angle stays 100% STATIC (zero knee bending!)
        #   - The ball of the foot pushes the sled UP along the 45-deg rail by Δs = r_foot * (sin(β_peak) - sin(β_start)) ≈ +0.13m!
        # Let's verify foot orientation!
        # Since calf points from knee (0.15, -0.15, 0.80) toward ankle (0.16, -0.47, 1.11) [direction (-Y, +Z), 135 deg from -Z!],
        # in rest pose calf points along -Z and foot points along -Y (90 deg to calf).
        # So when calf points at +45 deg up-forward, foot at local rot_x = 0 ALREADY points perpendicular to the calf,
        # i.e. straight along the footplate face (+Y, +Z)!!
        # Check: calf rest Y = (0, 0, -1), foot rest Y = (0, -0.89, -0.45).
        # Rotate calf +135 deg around +X so calf points (0, -0.707, +0.707):
        # foot rest Y rotated +135 deg -> (0, +0.89*0.707 + 0.45*0.707, -0.89*0.707 + 0.45*0.707) = (0, +0.948, -0.311) — wait, check sign!
        # Rotate by -135 deg around +X: (0,0,-1) -> (0, +sin(-135), -cos(-135)) = (0, -0.707, +0.707)! YES, calf rotated -135 deg!
        # Now apply -135 deg around +X to foot rest Y (0, -0.89, -0.45):
        #   y' = -0.89*(-0.707) - (-0.45)*(-0.707) = +0.629 - 0.318 = +0.311
        #   z' = -0.89*(-0.707) + (-0.45)*(-0.707) = +0.629 + 0.318 = +0.947 -> UP & slightly back along footplate!
        # That means:
        #   - Negative foot rot_x = DORSIFLEXION (toes pull back toward shin, sled comes DOWN toward athlete!)
        #   - Positive foot rot_x = PLANTARFLEXION (toes press UP along 45-deg rail, pushing sled AWAY!)
        # Exact ball-of-foot shift along 45-deg rail when foot rotates by phi_deg:
        #   At phi = 0: ball is at ankle + (0, +0.046, +0.139) -> projection along rail u=(0,-0.707,+0.707) is +0.066m!
        #   At phi = -26 deg (stretch): ball moves along rail by -0.058m -> sled moves DOWN rail!
        #   At phi = +34 deg (peak press): ball moves along rail by +0.072m -> sled moves UP rail (+13 cm travel)!
        ank_y, ank_z = -0.468, 1.108
        for side, sx in (("L", 1.0), ("R", -1.0)):
            ik[f"IK_Foot_{side}"].location = Vector((sx * 0.16, ank_y, ank_z))

        # Sled base position so lower edge of footplate contacts the balls of the feet cleanly at phi = -26 deg!
        # Ball at phi=0 is roughly (Y = -0.42, Z = 1.25); footplate lower edge in local sled is (0, -0.02, -0.022).
        # Let's place sled origin at (0, -0.525, 1.155) + s * (0, -0.707, +0.707).
        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -26.0 + phase * 60.0  # -26 deg deep stretch -> +34 deg peak calf press
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))

            # Sled slides smoothly along the 45-deg guide rails flush against balls of feet
            s = phase * 0.132
            sled_y = -0.505 - s * 0.7071
            sled_z = 1.135 + s * 0.7071
            keyframe_obj_loc(sled, f, (0.0, sled_y, sled_z))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        # Side-3/4 right camera isolating pure ankle flexion/extension on lower edge of 45-deg footplate + glowing calves!
        setup_camera((2.68, 0.52, 1.38), (0.0, -0.12, 0.88), lens=40.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "LEG PRESS CALF RAISE"}

    # =========================================================================
    # 11. STANDING DUMBBELL CALF RAISE
    # =========================================================================
    def build_dumbbell_standing_calf_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("calves",),
            secondary_muscles=("forearms",),
        )
        _set_secondary_glow(mat, 0.28)

        mats = get_gym_materials()
        # Sturdy low commercial gym calf step / stacked bumper platform (top Z = 0.14m, rear edge Y = -0.09m)
        step = create_empty("CalfStepRoot", (0.0, -0.22, 0.0))
        _add_beveled_box("Step_Base", (0.0, 0.0, 0.062), (0.64, 0.30, 0.124), mats["steel"], 0.008, parent=step)
        _add_beveled_box("Step_Top", (0.0, 0.0, 0.132), (0.66, 0.32, 0.018), mats["rubber"], 0.005, parent=step)
        _add_beveled_box("Step_Accent", (0.0, 0.152, 0.112), (0.60, 0.008, 0.012), mats["accent"], 0.001, parent=step)
        for sx in (-1, 1):
            _add_beveled_box(f"Step_Foot_{sx}", (sx * 0.28, 0.0, 0.012), (0.10, 0.34, 0.024), mats["rubber"], 0.005, parent=step)

        ball_y, ball_z = -0.135, 0.152
        ay0, az0 = _ankle_from_ball(ball_y, ball_z, -30.0)
        arm.location = Vector((0.0, ay0 + 0.019, az0 - 0.090))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)
        _set_all_poles_standard(arm)

        # Tall upright posture
        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Hex dumbbells hanging naturally at sides (handles along Y axis!)
        db_l = build_hex_dumbbell("Calf_DB_L", scale=1.02)
        db_r = build_hex_dumbbell("Calf_DB_R", scale=1.02)
        _attach_prop(db_l, ik["IK_Hand_L"], offset=(0.015, 0.0, -0.032), rot_deg=(0, 0, 90))
        _attach_prop(db_r, ik["IK_Hand_R"], offset=(-0.015, 0.0, -0.032), rot_deg=(0, 0, 90))

        sample_frames = [1, 7, 13, 19, 25, 31, 37, 43, 49]
        for f in sample_frames:
            phase = 0.5 * (1.0 - math.cos(2.0 * math.pi * (f - 1) / 48.0))
            phi_deg = -30.0 + phase * 65.0  # -30 deg deep heel drop -> +35 deg tall tiptoe
            ay, az = _ankle_from_ball(ball_y, ball_z, phi_deg)
            body_y = ay + 0.019
            body_z = az - 0.090
            keyframe_obj_loc(arm, f, (0.0, body_y, body_z))
            for side, sx in (("L", 1.0), ("R", -1.0)):
                keyframe_obj_loc(ik[f"IK_Foot_{side}"], f, (sx * 0.16, ay, az))
                keyframe_obj_loc(ik[f"Pole_Knee_{side}"], f, (sx * 0.17, ay - 0.65, az + 0.48))
                # Dumbbells hang straight down at sides moving smoothly with torso
                keyframe_obj_loc(ik[f"IK_Hand_{side}"], f, (sx * 0.285, body_y - 0.02, body_z + 0.91))
                keyframe_obj_loc(ik[f"Pole_Elbow_{side}"], f, (sx * 0.34, body_y + 0.32, body_z + 1.15))
            keyframe_pose_bone_rot(arm, "foot_l", f, (phi_deg, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "foot_r", f, (phi_deg, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.10), (13, 1.60), (25, 2.30), (37, 1.60), (49, 1.10)])
        smooth_all_actions()

        setup_camera((2.40, 1.08, 1.16), (0.0, -0.06, 1.02), lens=41.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": "STANDING DUMBBELL CALF RAISE"}

    BUILDERS = {
        "seated-leg-curl": build_seated_leg_curl,
        "lying-leg-curl": build_lying_leg_curl,
        "dumbbell-romanian-deadlift": build_dumbbell_romanian_deadlift,
        "barbell-romanian-deadlift": build_barbell_romanian_deadlift,
        "smith-machine-romanian-deadlift": build_smith_machine_romanian_deadlift,
        "cable-pull-through": build_cable_pull_through,
        "stability-ball-hamstring-curl": build_stability_ball_hamstring_curl,
        "standing-calf-raise-machine": build_standing_calf_raise_machine,
        "seated-calf-raise-machine": build_seated_calf_raise_machine,
        "leg-press-calf-raise": build_leg_press_calf_raise,
        "dumbbell-standing-calf-raise": build_dumbbell_standing_calf_raise,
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


def build_qa_grid(pairs, output_path, header_title, panel_size=300):
    """Build a crisp labeled 2-frame-per-exercise QA sheet (pairs = [(id, label, start_png, peak_png), ...])."""
    from PIL import Image, ImageDraw
    cols = 2  # 2 exercises per row -> 4 panels wide!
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
    draw.text((total_w - pad, 22), f"{len(pairs)} EXERCISES  •  START / PEAK CONTRACTION", fill=(130, 148, 175), font=f_sub, anchor="ra")

    for idx, (ex_id, label, p_start, p_peak) in enumerate(pairs):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (pair_w + col_gap)
        y0 = header_h + r * row_h
        draw.text((x0 + 2, y0 + 5), f"{idx + 1:02d}. {label}  ({ex_id})", fill=(232, 240, 252), font=f_lbl)

        for j, (fpath, tag) in enumerate(((p_start, "START (F01)"), (p_peak, "PEAK (F25)"))):
            px = x0 + j * (panel_size + pair_gap)
            py = y0 + label_h
            img = Image.open(fpath).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            draw.rectangle([px - 1, py - 1, px + panel_size, py + panel_size], outline=(35, 44, 61), width=1)
            canvas.paste(img, (px, py))
            draw.rectangle([px + 4, py + 4, px + 88, py + 22], fill=(8, 12, 18))
            draw.text((px + 9, py + 7), tag, fill=(0, 229, 255), font=f_tag)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"QA_SHEET_SAVED {output_path} ({total_w}x{total_h})")


def _run_blender_single(args):
    import bpy
    ex_id = args.exercise
    t0 = time.time()
    scene, meta = BUILDERS[ex_id](res=args.res, samples=args.samples, frame_end=args.frames)
    start_f = meta["start_frame"]
    hero_f = meta["hero_frame"]

    if args.mode == "preflight":
        out_dir = f"/tmp/preflight_hc/{ex_id}"
        os.makedirs(out_dir, exist_ok=True)
        for tag, fnum in (("start", start_f), ("peak", hero_f)):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(out_dir, f"{tag}.png")
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id}: {time.time() - t0:.2f}s", flush=True)
    elif args.mode == "full":
        seq_dir = f"/tmp/render_hc_{ex_id}"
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

        # Save QA frames & peak contraction 640x640 WebP q=82 thumbnail
        qa_dir = f"/tmp/qa_hc/{ex_id}"
        os.makedirs(qa_dir, exist_ok=True)
        start_png = os.path.join(seq_dir, f"frame_{start_f:04d}.png")
        peak_png = os.path.join(seq_dir, f"frame_{hero_f:04d}.png")
        shutil.copy2(start_png, os.path.join(qa_dir, "start.png"))
        shutil.copy2(peak_png, os.path.join(qa_dir, "peak.png"))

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
        # Clean full 48-frame PNG sequence to save /tmp space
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
            "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name:format=duration",
            "-of", "json",
            mp4_path,
        ],
        text=True,
    )
    info = json.loads(out)
    stream = info["streams"][0]
    dur_s = float(info["format"]["duration"])
    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "nb_frames": int(stream.get("nb_frames", 0)),
        "codec": stream["codec_name"],
        "durationMs": int(round(dur_s * 1000)),
    }


def _run_batch_driver(args):
    from concurrent.futures import ThreadPoolExecutor, as_completed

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
            msg = lines[-1] if lines else f"{ex_id} ok ({time.time()-t0:.1f}s)"
            print(msg, flush=True)
            return ex_id

        t_all = time.time()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(run_one, ex_id) for ex_id in exercises]
            for fut in as_completed(futs):
                fut.result()
        print(f"BATCH_{args.mode.upper()}_COMPLETE ({len(exercises)} exercises) in {time.time() - t_all:.1f}s", flush=True)

    labels = {
        "seated-leg-curl": "SEATED LEG CURL MACHINE",
        "lying-leg-curl": "LYING LEG CURL MACHINE",
        "dumbbell-romanian-deadlift": "DUMBBELL ROMANIAN DEADLIFT",
        "barbell-romanian-deadlift": "BARBELL ROMANIAN DEADLIFT",
        "smith-machine-romanian-deadlift": "SMITH MACHINE RDL",
        "cable-pull-through": "CABLE ROPE PULL-THROUGH",
        "stability-ball-hamstring-curl": "STABILITY BALL HAMSTRING CURL",
        "standing-calf-raise-machine": "STANDING CALF RAISE MACHINE",
        "seated-calf-raise-machine": "SEATED CALF RAISE MACHINE",
        "leg-press-calf-raise": "LEG PRESS CALF RAISE",
        "dumbbell-standing-calf-raise": "STANDING DUMBBELL CALF RAISE",
    }

    if args.mode == "preflight":
        pairs = []
        for ex_id in EXERCISE_IDS:
            p_s = f"/tmp/preflight_hc/{ex_id}/start.png"
            p_p = f"/tmp/preflight_hc/{ex_id}/peak.png"
            if os.path.exists(p_s) and os.path.exists(p_p):
                pairs.append((ex_id, labels[ex_id], p_s, p_p))
        build_qa_grid(pairs, PREFLIGHT_SHEET_PATH, "PREFLIGHT QA  •  HAMSTRINGS & CALVES (320x320 @ 8spp)", panel_size=260)
    elif args.mode in ("full", "finalize"):
        pairs = []
        for ex_id in EXERCISE_IDS:
            p_s = f"/tmp/qa_hc/{ex_id}/start.png"
            p_p = f"/tmp/qa_hc/{ex_id}/peak.png"
            if os.path.exists(p_s) and os.path.exists(p_p):
                pairs.append((ex_id, labels[ex_id], p_s, p_p))
        if len(pairs) == len(EXERCISE_IDS):
            build_qa_grid(pairs, QA_SHEET_PATH, "FINAL STUDIO QA  •  HAMSTRINGS & CALVES (640x640 @ 16spp)", panel_size=320)

        manifest = []
        for ex_id in EXERCISE_IDS:
            mp4_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}.mp4")
            thumb_path = os.path.join(MEDIA_EXERCISES_DIR, f"{ex_id}_thumb.webp")
            if not (os.path.exists(mp4_path) and os.path.exists(thumb_path)):
                continue
            probe = _ffprobe_verify(mp4_path)
            assert probe["width"] == 640 and probe["height"] == 640, f"Bad dims on {ex_id}: {probe}"
            assert probe["durationMs"] == 2000, f"Bad duration on {ex_id}: {probe}"
            assert probe["nb_frames"] == 48, f"Bad frame count on {ex_id}: {probe}"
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
