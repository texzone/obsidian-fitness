import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time

SLICE_DIR = os.path.dirname(os.path.abspath(__file__))
BLENDER_DIR = os.path.dirname(SLICE_DIR)
STORE_ROOT = os.path.dirname(os.path.dirname(BLENDER_DIR))
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

EXERCISES_OUT_DIR = os.path.join(STORE_ROOT, "media", "exercises")
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_shoulders_v2a.png")
MANIFEST_PATH = os.path.join(SLICE_DIR, "shoulders_v2a_manifest.json")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_shoulders_v2a.png"
WORK_ROOT = "/tmp/shoulders_v2a_render_work"

EXERCISE_IDS = [
    "standing-barbell-overhead-press",
    "seated-barbell-overhead-press",
    "standing-dumbbell-overhead-press",
    "half-kneeling-landmine-press",
    "cable-front-raise",
    "seated-dumbbell-lateral-raise",
    "leaning-dumbbell-lateral-raise",
    "dual-cable-lateral-raise",
]

EXERCISE_LABELS = {
    "standing-barbell-overhead-press": "STANDING BARBELL OVERHEAD PRESS",
    "seated-barbell-overhead-press": "SEATED BARBELL OVERHEAD PRESS",
    "standing-dumbbell-overhead-press": "STANDING DUMBBELL OVERHEAD PRESS",
    "half-kneeling-landmine-press": "HALF-KNEELING LANDMINE PRESS",
    "cable-front-raise": "STANDING CABLE FRONT RAISE",
    "seated-dumbbell-lateral-raise": "SEATED DUMBBELL LATERAL RAISE",
    "leaning-dumbbell-lateral-raise": "LEANING DUMBBELL LATERAL RAISE",
    "dual-cable-lateral-raise": "DUAL CABLE CROSS-BODY LATERAL RAISE",
}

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

    def _tune_secondary_glow(mat, value=0.45):
        sec_node = mat.node_tree.nodes.get("SecondaryGlowStrength")
        if sec_node:
            sec_node.outputs[0].default_value = value

    def _attach_prop(prop, target_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
        prop.parent = target_obj
        prop.location = Vector(local_offset)
        prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")

    def _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02, knee_y=-0.65, knee_z=0.52):
        ik["IK_Foot_L"].location = Vector((foot_x, foot_y_l, 0.074))
        ik["IK_Foot_R"].location = Vector((-foot_x, foot_y_r, 0.074))
        ik["Pole_Knee_L"].location = Vector((foot_x + 0.04, knee_y, knee_z))
        ik["Pole_Knee_R"].location = Vector((-(foot_x + 0.04), knee_y, knee_z))
        set_pole_angle(arm, "calf_l", -145.0)
        set_pole_angle(arm, "calf_r", -35.0)

    def _setup_seated_legs(arm, ik, foot_x=0.22, foot_y=-0.46, knee_y=-0.95, knee_z=0.80, foot_pitch=-6.0):
        ik["IK_Foot_L"].location = Vector((foot_x, foot_y, 0.074))
        ik["IK_Foot_R"].location = Vector((-foot_x, foot_y, 0.074))
        ik["Pole_Knee_L"].location = Vector((foot_x + 0.32, knee_y, knee_z))
        ik["Pole_Knee_R"].location = Vector((-(foot_x + 0.32), knee_y, knee_z))
        set_pole_angle(arm, "calf_l", -115.0)
        set_pole_angle(arm, "calf_r", -65.0)
        set_pose_bone_rot(arm, "foot_l", (foot_pitch, 0, 0))
        set_pose_bone_rot(arm, "foot_r", (foot_pitch, 0, 0))

    # =========================================================================
    # PROPS
    # =========================================================================

    def build_olympic_barbell(bar_ctrl, plate_scale=1.0, plate_pairs=2):
        """Standard 20 kg commercial Olympic barbell with knurling, chrome sleeves, rubber bumper plates & collars."""
        mats = get_gym_materials()

        # Brushed-chrome 28mm inner shaft
        _add_cyl(
            "OB_Shaft",
            (0.0, 0.0, 0.0),
            0.0145,
            1.28,
            mats["chrome"],
            verts=24,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.002,
            parent=bar_ctrl,
        )

        for sx in (-1, 1):
            # Subtle knurling grip zones around shoulder-width press stance
            _add_cyl(
                f"OB_Knurl_{sx}",
                (sx * 0.30, 0.0, 0.0),
                0.0155,
                0.32,
                mats["steel"],
                verts=24,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.001,
                parent=bar_ctrl,
            )
            # Inner sleeve flange
            _add_cyl(
                f"OB_Flange_{sx}",
                (sx * 0.63, 0.0, 0.0),
                0.038,
                0.024,
                mats["chrome"],
                verts=28,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.003,
                parent=bar_ctrl,
            )
            # 50mm Olympic loading sleeve
            _add_cyl(
                f"OB_Sleeve_{sx}",
                (sx * 0.80, 0.0, 0.0),
                0.025,
                0.34,
                mats["chrome"],
                verts=24,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.003,
                parent=bar_ctrl,
            )
            # Commercial matte rubber bumper plates + steel hubs + cyan trim ring
            plate_specs = [(0.68, 0.195 * plate_scale, 0.042)]
            if plate_pairs >= 2:
                plate_specs.append((0.732, 0.160 * plate_scale, 0.036))
            for idx_p, (px, rad, thick) in enumerate(plate_specs):
                _add_cyl(
                    f"OB_Plate_{sx}_{idx_p}",
                    (sx * px, 0.0, 0.0),
                    rad,
                    thick,
                    mats["rubber"],
                    verts=36,
                    rot=(0, math.pi / 2, 0),
                    bevel_width=0.008,
                    parent=bar_ctrl,
                )
                _add_cyl(
                    f"OB_PlateHub_{sx}_{idx_p}",
                    (sx * px, 0.0, 0.0),
                    0.052,
                    thick + 0.004,
                    mats["steel"],
                    verts=24,
                    rot=(0, math.pi / 2, 0),
                    bevel_width=0.002,
                    parent=bar_ctrl,
                )
            collar_x = plate_specs[-1][0] + 0.045
            _add_cyl(
                f"OB_Collar_{sx}",
                (sx * collar_x, 0.0, 0.0),
                0.036,
                0.032,
                mats["chrome"],
                verts=24,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.003,
                parent=bar_ctrl,
            )
        return bar_ctrl

    def build_power_rack_uprights(upright_y=0.52, half_w=0.60, upright_h=2.16, jhook_z=1.34):
        """Commercial power rack uprights behind standing athlete with J-cups and pull-up crossbar."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("PowerRackRoot", None)
        bpy.context.scene.collection.objects.link(root)

        _add_beveled_box(
            "PR_RearCrossBase",
            (0.0, upright_y + 0.42, 0.034),
            (half_w * 2.0 + 0.09, 0.080, 0.068),
            mats["steel"],
            bevel_width=0.007,
            parent=root,
        )
        _add_beveled_box(
            "PR_TopFrontBar",
            (0.0, upright_y, upright_h),
            (half_w * 2.0 + 0.09, 0.078, 0.078),
            mats["steel"],
            bevel_width=0.007,
            parent=root,
        )
        _add_beveled_box(
            "PR_TopRearBar",
            (0.0, upright_y + 0.42, upright_h),
            (half_w * 2.0 + 0.09, 0.076, 0.076),
            mats["steel"],
            bevel_width=0.007,
            parent=root,
        )

        for sx in (-1, 1):
            _add_beveled_box(
                f"PR_BaseRunner_{sx}",
                (sx * half_w, upright_y + 0.08, 0.034),
                (0.080, 0.94, 0.068),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            _add_beveled_box(
                f"PR_FrontUpright_{sx}",
                (sx * half_w, upright_y, upright_h * 0.5 + 0.02),
                (0.076, 0.076, upright_h),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            _add_beveled_box(
                f"PR_RearUpright_{sx}",
                (sx * half_w, upright_y + 0.42, upright_h * 0.5 + 0.02),
                (0.072, 0.072, upright_h),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            _add_beveled_box(
                f"PR_SideTop_{sx}",
                (sx * half_w, upright_y + 0.21, upright_h),
                (0.072, 0.48, 0.072),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            # J-cup catch hook facing athlete (-Y)
            _add_beveled_box(
                f"PR_JHookBack_{sx}",
                (sx * half_w, upright_y - 0.055, jhook_z),
                (0.082, 0.045, 0.14),
                mats["steel"],
                bevel_width=0.005,
                parent=root,
            )
            _add_beveled_box(
                f"PR_JHookLip_{sx}",
                (sx * half_w, upright_y - 0.105, jhook_z - 0.042),
                (0.076, 0.105, 0.036),
                mats["chrome"],
                bevel_width=0.004,
                parent=root,
            )
            _add_beveled_box(
                f"PR_JHookTip_{sx}",
                (sx * half_w, upright_y - 0.145, jhook_z - 0.015),
                (0.076, 0.026, 0.068),
                mats["chrome"],
                bevel_width=0.004,
                parent=root,
            )
            _add_cyl(
                f"PR_JPin_{sx}",
                (sx * (half_w + 0.042), upright_y, jhook_z),
                0.010,
                0.034,
                mats["accent"],
                verts=16,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.002,
                parent=root,
            )
        return root

    def build_seated_barbell_press_station(location=(0.0, 0.0, 0.0)):
        """Commercial seated barbell shoulder press station with 85-deg backrest and dual J-cup catch racks."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("SeatedBarbellStationRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        half_w = 0.56
        rack_y = 0.36

        # Heavy H-base frame uniting bench & rear barbell uprights
        _add_beveled_box("SBPS_CenterSpine", (0.0, 0.02, 0.034), (0.080, 0.94, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("SBPS_FrontFoot", (0.0, -0.40, 0.030), (0.58, 0.072, 0.056), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("SBPS_RearCross", (0.0, rack_y, 0.034), (half_w * 2.0 + 0.10, 0.080, 0.068), mats["steel"], bevel_width=0.007, parent=root)

        # Seat post + contoured leather seat pad (top at Z=0.48m)
        _add_beveled_box("SBPS_SeatPost", (0.0, -0.05, 0.24), (0.075, 0.075, 0.40), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("SBPS_SeatPad", (0.0, -0.07, 0.450), (0.33, 0.38, 0.064), mats["leather"], bevel_width=0.016, segments=4, parent=root)

        # 85-deg upright backrest pad (5 deg tilt from vertical)
        tilt_rad = math.radians(5.0)
        _add_beveled_box(
            "SBPS_BackPad",
            (0.0, 0.195, 0.87),
            (0.28, 0.064, 0.72),
            mats["leather"],
            bevel_width=0.016,
            segments=4,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )
        _add_beveled_box(
            "SBPS_BackSpine",
            (0.0, 0.245, 0.78),
            (0.068, 0.055, 0.78),
            mats["steel"],
            bevel_width=0.006,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )
        _add_beveled_box("SBPS_BackTie", (0.0, 0.30, 0.46), (0.068, 0.16, 0.055), mats["steel"], bevel_width=0.005, parent=root)

        # Dual rack uprights behind bench with two tiered J-cup catch hooks per side
        for sx in (-1, 1):
            _add_beveled_box(
                f"SBPS_SideRunner_{sx}",
                (sx * half_w, 0.24, 0.034),
                (0.076, 0.62, 0.068),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            _add_beveled_box(
                f"SBPS_Upright_{sx}",
                (sx * half_w, rack_y, 0.80),
                (0.074, 0.074, 1.54),
                mats["steel"],
                bevel_width=0.007,
                parent=root,
            )
            # Upper and lower J-cup catch saddles
            for idx_j, jz in enumerate((1.16, 1.44)):
                _add_beveled_box(
                    f"SBPS_JHook_{sx}_{idx_j}",
                    (sx * half_w, rack_y - 0.08, jz),
                    (0.056, 0.12, 0.034),
                    mats["chrome"],
                    bevel_width=0.004,
                    parent=root,
                )
                _add_beveled_box(
                    f"SBPS_JLip_{sx}_{idx_j}",
                    (sx * half_w, rack_y - 0.135, jz + 0.025),
                    (0.056, 0.022, 0.062),
                    mats["chrome"],
                    bevel_width=0.003,
                    parent=root,
                )
            _add_cyl(
                f"SBPS_Accent_{sx}",
                (sx * (half_w + 0.039), rack_y, 1.16),
                0.010,
                0.030,
                mats["accent"],
                verts=16,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.002,
                parent=root,
            )
        _add_beveled_box("SBPS_MidTie", (0.0, rack_y, 0.56), (half_w * 2.0, 0.064, 0.064), mats["steel"], bevel_width=0.006, parent=root)
        return root

    def build_landmine_barbell(pivot_loc, bar_ctrl, bar_len=1.40):
        """Commercial floor landmine pivot anchor + rigid Olympic barbell with bumper plate tracking bar_ctrl."""
        mats = get_gym_materials()

        base_root = bpy.data.objects.new("LandmineBaseRoot", None)
        base_root.location = Vector(pivot_loc)
        bpy.context.scene.collection.objects.link(base_root)

        _add_beveled_box("LM_BasePlate", (0.0, 0.0, 0.022), (0.44, 0.44, 0.044), mats["steel"], bevel_width=0.007, parent=base_root)
        _add_beveled_box("LM_Clevis", (0.0, 0.0, 0.068), (0.10, 0.12, 0.070), mats["steel"], bevel_width=0.006, parent=base_root)
        _add_cyl("LM_PivotPin", (0.0, 0.0, 0.080), 0.014, 0.12, mats["chrome"], verts=18, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=base_root)
        _add_cyl("LM_BaseAccent", (0.0, 0.21, 0.024), 0.008, 0.24, mats["accent"], verts=16, rot=(0.0, math.pi / 2, 0.0), bevel_width=0.002, parent=base_root)

        bar_pivot = bpy.data.objects.new("LandmineBarPivot", None)
        bar_pivot.location = Vector((pivot_loc[0], pivot_loc[1], pivot_loc[2] + 0.080))
        bpy.context.scene.collection.objects.link(bar_pivot)

        c_trk = bar_pivot.constraints.new(type="TRACK_TO")
        c_trk.target = bar_ctrl
        c_trk.track_axis = "TRACK_Y"
        c_trk.up_axis = "UP_Z"

        # Receiver sleeve -> 28mm chrome shaft -> 50mm loading sleeve -> 10kg bumper plate -> grip end at bar_len
        sleeve_start = bar_len - 0.38
        shaft_len = sleeve_start - 0.26
        _add_cyl("LM_Receiver", (0.0, 0.13, 0.0), 0.032, 0.26, mats["steel"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
        _add_cyl("LM_Shaft", (0.0, 0.26 + shaft_len * 0.5, 0.0), 0.0145, shaft_len + 0.02, mats["chrome"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.001, parent=bar_pivot)
        _add_cyl("LM_SleeveCollar", (0.0, sleeve_start, 0.0), 0.034, 0.028, mats["chrome"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
        _add_cyl("LM_Sleeve", (0.0, sleeve_start + 0.22, 0.0), 0.025, 0.44, mats["chrome"], verts=28, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)

        plate_y = sleeve_start + 0.09
        _add_cyl("LM_BumperPlate", (0.0, plate_y, 0.0), 0.185, 0.042, mats["rubber"], verts=36, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.008, parent=bar_pivot)
        _add_cyl("LM_BumperHub", (0.0, plate_y, 0.0), 0.054, 0.046, mats["steel"], verts=28, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.003, parent=bar_pivot)
        _add_cyl("LM_LockCollar", (0.0, plate_y + 0.050, 0.0), 0.036, 0.030, mats["steel"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.004, parent=bar_pivot)

        # Grip cap centered right at Y = bar_len so hand cupping sleeve end locks cleanly
        _add_cyl("LM_GripTip", (0.0, bar_len, 0.0), 0.0265, 0.13, mats["rubber"], verts=24, rot=(math.pi / 2, 0.0, 0.0), bevel_width=0.004, parent=bar_pivot)
        return base_root, bar_pivot

    def build_kneeling_mat(location=(0.0, 0.14, 0.0), dims=(0.76, 1.18, 0.024)):
        mats = get_gym_materials()
        return _add_beveled_box(
            "KneelingMat",
            (location[0], location[1], dims[2] * 0.5),
            dims,
            mats["rubber"],
            bevel_width=0.007,
            segments=3,
        )

    def build_adjustable_cable_tower(location=(0.0, 0.76, 0.0), rot_z=0.0, pulley_z=0.22, prefix="ACT"):
        """Commercial adjustable cable column with sliding pulley carriage at pulley_z. Local +Y is pulley face."""
        mats = get_gym_materials()
        root = bpy.data.objects.new(f"{prefix}_Root", None)
        root.location = Vector(location)
        root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
        bpy.context.scene.collection.objects.link(root)

        _add_beveled_box(f"{prefix}_Base", (0.0, -0.06, 0.030), (0.62, 0.54, 0.060), mats["steel"], bevel_width=0.008, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"{prefix}_Post_{sx}", (sx * 0.24, -0.10, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
            _add_cyl(f"{prefix}_Rod_{sx}", (sx * 0.11, -0.12, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

        _add_beveled_box(f"{prefix}_TopBar", (0.0, -0.10, 2.20), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"{prefix}_FrontRail", (0.0, 0.10, 1.10), (0.060, 0.060, 2.12), mats["chrome"], bevel_width=0.005, parent=root)
        _add_beveled_box(f"{prefix}_TopTie", (0.0, 0.00, 2.16), (0.074, 0.26, 0.068), mats["steel"], bevel_width=0.006, parent=root)

        # Sliding pulley carriage
        _add_beveled_box(f"{prefix}_Carriage", (0.0, 0.12, pulley_z), (0.092, 0.12, 0.135), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box(f"{prefix}_PulleyFork", (0.0, 0.21, pulley_z), (0.048, 0.12, 0.070), mats["steel"], bevel_width=0.005, parent=root)
        _add_cyl(
            f"{prefix}_PulleyWheel",
            (0.0, 0.24, pulley_z),
            0.046,
            0.020,
            mats["chrome"],
            verts=28,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.003,
            parent=root,
        )
        _add_cyl(
            f"{prefix}_PopPin",
            (0.056, 0.12, pulley_z),
            0.011,
            0.040,
            mats["accent"],
            verts=16,
            rot=(0, math.pi / 2, 0),
            bevel_width=0.002,
            parent=root,
        )

        # Weight stack plates + cyan selector pin
        for i in range(12):
            pz = 0.16 + i * 0.055
            _add_beveled_box(f"{prefix}_Plate_{i}", (0.0, -0.12, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
        _add_cyl(
            f"{prefix}_Pin",
            (0.0, -0.055, 0.16 + 5 * 0.055),
            0.011,
            0.045,
            mats["accent"],
            verts=16,
            rot=(math.pi / 2, 0, 0),
            bevel_width=0.002,
            parent=root,
        )
        _add_cyl(f"{prefix}_GuideCable", (0.0, 0.16, 1.15), 0.004, 1.98, mats["cable"], verts=12, bevel_width=0.0, parent=root)

        bpy.context.view_layer.update()
        world_exit = root.matrix_world @ Vector((0.0, 0.27, pulley_z))
        pulley_anchor = create_empty(f"{prefix}_PulleyAnchor", world_exit)
        return root, pulley_anchor

    def build_low_cable_rope_rig(pulley_anchor, knot_ctrl, hand_l_grip, hand_r_grip):
        """Braided rope attachment with taut steel cable from low pulley, chrome hub, twin tails, and rubber stoppers."""
        mats = get_gym_materials()
        create_dynamic_segment("LowRope_Cable", pulley_anchor, knot_ctrl, 0.0045, mats["cable"])
        _add_cyl("LowRope_Hub", (0.0, 0.0, 0.0), 0.018, 0.052, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=knot_ctrl)
        create_dynamic_segment("LowRope_TailL", knot_ctrl, hand_l_grip, 0.015, mats["rope"])
        create_dynamic_segment("LowRope_TailR", knot_ctrl, hand_r_grip, 0.015, mats["rope"])
        for side, grip in (("L", hand_l_grip), ("R", hand_r_grip)):
            _add_cyl(f"LowRope_Stopper_{side}", (0.0, -0.032, 0.0), 0.025, 0.038, mats["rubber"], verts=24, rot=(math.pi / 2, 0, 0), bevel_width=0.006, parent=grip)

    def build_rack_upright_post(location=(0.54, -0.02, 0.0)):
        """Vertical steel power rack upright post with base runner and grab column for leaning lateral raises."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("RackUprightPostRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Heavy floor base plate + side runner extending outward (+X), completely clear of athlete's planted feet
        _add_beveled_box("RUP_FootCross", (0.26, 0.04, 0.032), (0.52, 0.72, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("RUP_BaseGusset", (0.10, 0.0, 0.14), (0.18, 0.060, 0.20), mats["steel"], bevel_width=0.006, parent=root)
        # Main vertical 75x75mm steel rack post (athlete grips this at Z ≈ 1.30m)
        _add_beveled_box("RUP_MainPost", (0.0, 0.0, 1.12), (0.072, 0.072, 2.20), mats["steel"], bevel_width=0.007, parent=root)
        # Secondary rear rack upright + top tie so silhouette reads unmistakably as commercial power rack!
        _add_beveled_box("RUP_RearPost", (0.38, 0.24, 1.12), (0.068, 0.068, 2.20), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("RUP_TopTie", (0.19, 0.12, 2.18), (0.46, 0.072, 0.072), mats["steel"], bevel_width=0.007, rot=(0.0, 0.0, math.atan2(0.24, 0.38)), parent=root)
        _add_beveled_box("RUP_LowTie", (0.19, 0.12, 0.036), (0.46, 0.072, 0.064), mats["steel"], bevel_width=0.007, rot=(0.0, 0.0, math.atan2(0.24, 0.38)), parent=root)

        # Chrome numbered rack peg pins + vertical rubberized grip band on inner (-X) face
        for k in range(10):
            hz = 0.42 + k * 0.16
            _add_cyl(f"RUP_Hole_{k}", (0.0, -0.037, hz), 0.009, 0.006, mats["chrome"], verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.001, parent=root)
        _add_cyl("RUP_GripBar", (-0.056, 0.0, 1.32), 0.018, 0.28, mats["rubber"], verts=20, bevel_width=0.004, parent=root)
        _add_beveled_box("RUP_GripBrackT", (-0.032, 0.0, 1.45), (0.064, 0.030, 0.028), mats["chrome"], bevel_width=0.003, parent=root)
        _add_beveled_box("RUP_GripBrackB", (-0.032, 0.0, 1.19), (0.064, 0.030, 0.028), mats["chrome"], bevel_width=0.003, parent=root)
        _add_cyl("RUP_AccentPin", (-0.038, -0.020, 1.05), 0.010, 0.030, mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

        grip_anchor = create_empty("RUP_GripAnchor", (location[0] - 0.056, location[1], location[2] + 1.32))
        return root, grip_anchor

    def build_dual_cable_crossover(half_span=1.22, tower_y=-0.22, pulley_z=0.84):
        """Commercial dual functional trainer cable crossover with opposing wrist-height pulleys and top arch."""
        mats = get_gym_materials()
        # Left (+X) tower faces -X (rot_z = +pi/2 maps local +Y -> -X)
        # Right (-X) tower faces +X (rot_z = -pi/2 maps local +Y -> +X)
        _, anchor_l = build_adjustable_cable_tower(
            location=(half_span, tower_y + 0.02, 0.0), rot_z=math.pi / 2, pulley_z=pulley_z, prefix="DCL"
        )
        _, anchor_r = build_adjustable_cable_tower(
            location=(-half_span, tower_y - 0.02, 0.0), rot_z=-math.pi / 2, pulley_z=pulley_z, prefix="DCR"
        )

        # Overhead crossover arch connecting both towers
        span = half_span * 2.0 + 0.14
        _add_beveled_box("DCC_ArchBeam", (0.0, tower_y, 2.22), (span, 0.090, 0.086), mats["steel"], bevel_width=0.008)
        for sx in (-1, 1):
            _add_beveled_box(f"DCC_Gusset_{sx}", (sx * (half_span - 0.18), tower_y, 2.13), (0.28, 0.068, 0.095), mats["steel"], bevel_width=0.006)
            _add_cyl(
                f"DCC_PullupBar_{sx}",
                (sx * 0.34, tower_y - 0.09, 2.16),
                0.015,
                0.26,
                mats["chrome"],
                verts=20,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.002,
            )
        return anchor_l, anchor_r

    def build_cross_d_handle(parent_obj, pulley_anchor, stirrup_dir_x=1.0, prefix="CDH"):
        """Single cable D-handle attached to working hand, with stirrup pointing toward stirrup_dir_x and taut steel cable."""
        mats = get_gym_materials()
        h_root = create_empty(f"{prefix}_Root", (0.0, 0.0, 0.0), parent=parent_obj)
        _add_cyl(f"{prefix}_Grip", (0.0, 0.0, 0.0), 0.016, 0.12, mats["rubber"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=h_root)
        _add_beveled_box(f"{prefix}_SideF", (stirrup_dir_x * 0.042, -0.052, 0.0), (0.082, 0.011, 0.016), mats["chrome"], bevel_width=0.002, parent=h_root)
        _add_beveled_box(f"{prefix}_SideB", (stirrup_dir_x * 0.042, 0.052, 0.0), (0.082, 0.011, 0.016), mats["chrome"], bevel_width=0.002, parent=h_root)
        _add_beveled_box(f"{prefix}_Apex", (stirrup_dir_x * 0.080, 0.0, 0.0), (0.016, 0.114, 0.016), mats["chrome"], bevel_width=0.003, parent=h_root)
        eyelet = create_empty(f"{prefix}_Eyelet", (stirrup_dir_x * 0.095, 0.0, 0.0), parent=h_root)
        _add_cyl(f"{prefix}_Ring", (stirrup_dir_x * 0.095, 0.0, 0.0), 0.014, 0.016, mats["chrome"], verts=16, rot=(0, math.pi / 2, 0), parent=h_root)
        create_dynamic_segment(f"{prefix}_Cable", pulley_anchor, eyelet, 0.0042, mats["cable"])
        return h_root

    # =========================================================================
    # 8 NEW V2 SHOULDERS RECIPES
    # =========================================================================

    def build_standing_barbell_overhead_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest", "abs", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.44)

        build_power_rack_uprights(upright_y=0.58, half_w=0.60, upright_h=2.18, jhook_z=1.36)

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.05)
        set_finger_grip(arm, "r", 1.05)

        bar_ctrl = create_empty("OHP_BarCtrl", (0.0, -0.15, 1.42))
        build_olympic_barbell(bar_ctrl, plate_scale=0.95, plate_pairs=2)

        # Offset wrist targets slightly below bar center so curled palms wrap cleanly around shaft
        ik["IK_Hand_L"].parent = bar_ctrl
        ik["IK_Hand_L"].location = Vector((0.32, 0.0, -0.048))
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((-0.32, 0.0, -0.048))

        # Straight vertical barbell path: clavicles (Z=1.42) -> stacked overhead over mid-foot (Z=1.95) with subtle head-through
        for f, by, bz, sp2_x, neck_x, el_x, el_y, el_z in (
            (1,  -0.15, 1.42, -1.5, -5.0, 0.42, -0.44, 1.06),
            (13, -0.13, 1.69, -1.0, -4.0, 0.42, -0.34, 1.34),
            (23, -0.04, 1.95,  1.5,  2.0, 0.38, -0.22, 1.66),
            (27, -0.04, 1.95,  1.5,  2.0, 0.38, -0.22, 1.66),
            (37, -0.13, 1.69, -1.0, -4.0, 0.42, -0.34, 1.34),
            (49, -0.15, 1.42, -1.5, -5.0, 0.42, -0.44, 1.06),
        ):
            keyframe_obj_loc(bar_ctrl, f, (0.0, by, bz))
            keyframe_pose_bone_rot(arm, "spine_02", f, (sp2_x, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (neck_x, 0.0, 0.0))
            keyframe_obj_loc(ik["Pole_Elbow_L"], f, (el_x, el_y, el_z))
            keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-el_x, el_y, el_z))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.90), (23, 2.55), (27, 2.55), (37, 1.85), (49, 1.30)])
        smooth_all_actions()

        setup_camera((2.12, -2.56, 1.62), (0.0, 0.06, 1.12), lens=41.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["standing-barbell-overhead-press"]}

    def build_seated_barbell_overhead_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.46)

        build_seated_barbell_press_station(location=(0.0, 0.0, 0.0))

        arm.location = Vector((0.0, 0.04, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Tall seated posture flush against 85-deg backrest pad
        set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (4, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.23, foot_y=-0.46)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.05)
        set_finger_grip(arm, "r", 1.05)

        bar_ctrl = create_empty("SeatedOHP_BarCtrl", (0.0, -0.14, 1.11))
        build_olympic_barbell(bar_ctrl, plate_scale=0.92, plate_pairs=2)

        ik["IK_Hand_L"].parent = bar_ctrl
        ik["IK_Hand_L"].location = Vector((0.32, 0.0, -0.048))
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((-0.32, 0.0, -0.048))

        # Chin/clavicle level (Z=1.11) -> overhead soft lockout aligned over crown of head (Z=1.55)
        for f, by, bz, el_x, el_y, el_z in (
            (1,  -0.14, 1.11, 0.44, -0.42, 0.72),
            (13, -0.10, 1.35, 0.42, -0.34, 0.98),
            (23, -0.02, 1.55, 0.38, -0.22, 1.26),
            (27, -0.02, 1.55, 0.38, -0.22, 1.26),
            (37, -0.10, 1.35, 0.42, -0.34, 0.98),
            (49, -0.14, 1.11, 0.44, -0.42, 0.72),
        ):
            keyframe_obj_loc(bar_ctrl, f, (0.0, by, bz))
            keyframe_obj_loc(ik["Pole_Elbow_L"], f, (el_x, el_y, el_z))
            keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-el_x, el_y, el_z))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.88), (23, 2.55), (27, 2.55), (37, 1.85), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.96, -2.32, 1.54), (0.0, 0.04, 0.92), lens=42.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["seated-barbell-overhead-press"]}

    def build_standing_dumbbell_overhead_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "abs", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.44)

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Braced neutral upright standing stance
        set_pose_bone_rot(arm, "pelvis", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-1, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.02)
        set_finger_grip(arm, "r", 1.02)

        db_l = build_hex_dumbbell("DB_StandOHP_L", scale=0.90)
        db_r = build_hex_dumbbell("DB_StandOHP_R", scale=0.90)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, 0.052), local_rot_deg=(0, 0, -15))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.052), local_rot_deg=(0, 0, 15))

        # Scapular-plane standing dumbbell overhead press arc: ear height -> parallel overhead convergence (no clanking)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            for f, hx, hy, hz, px, py, pz in (
                (1,  0.34, -0.06, 1.46, 0.48, -0.34, 1.08),
                (13, 0.31, -0.04, 1.69, 0.48, -0.28, 1.35),
                (23, 0.22, -0.01, 1.90, 0.40, -0.20, 1.62),
                (27, 0.22, -0.01, 1.90, 0.40, -0.20, 1.62),
                (37, 0.31, -0.04, 1.69, 0.48, -0.28, 1.35),
                (49, 0.34, -0.06, 1.46, 0.48, -0.34, 1.08),
            ):
                keyframe_obj_loc(h, f, (sx * hx, hy, hz))
                keyframe_obj_loc(p, f, (sx * px, py, pz))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.88), (23, 2.55), (27, 2.55), (37, 1.85), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.88, -2.50, 1.62), (0.0, -0.02, 1.15), lens=42.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["standing-dumbbell-overhead-press"]}

    def build_half_kneeling_landmine_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt",),
            secondary_muscles=("upper_chest", "triceps", "obliques"),
        )
        _tune_secondary_glow(mat, 0.46)

        build_kneeling_mat(location=(0.0, 0.14, 0.0), dims=(0.80, 1.28, 0.024))

        # Rigid landmine barbell anchored cleanly outside right shoulder plane (X = -0.30, Y = -1.20, swivel Z = 0.080), R = 1.42m
        pivot_loc = (-0.30, -1.20, 0.0)
        piv_z = 0.080
        bar_r = 1.42

        def _arc_pt(elev_deg):
            el = math.radians(elev_deg)
            return (
                pivot_loc[0],
                pivot_loc[1] + bar_r * math.cos(el),
                piv_z + bar_r * math.sin(el),
            )

        bar_ctrl = create_empty("LandminePressCtrl", _arc_pt(38.0))
        build_landmine_barbell(pivot_loc, bar_ctrl, bar_len=bar_r)

        # Half-kneeling posture: right knee (-X) planted squarely ON kneeling mat, left foot (+X) flat at 90 deg in front
        arm.location = Vector((0.0, 0.10, -0.44))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Left leg (+X): planted flat at 90 deg in front on mat, knee tracking straight over ankle
        ik["IK_Foot_L"].location = Vector((0.17, -0.34, 0.098))
        ik["Pole_Knee_L"].location = Vector((0.44, -0.90, 0.68))
        set_pole_angle(arm, "calf_l", -115.0)
        set_pose_bone_rot(arm, "foot_l", (-4, 0, 0))

        # Right leg (-X): knee dropped squarely onto mat at Z=0.075m, shin trailing back with curled toe
        ik["IK_Foot_R"].location = Vector((-0.11, 0.50, 0.090))
        ik["Pole_Knee_R"].location = Vector((-0.14, -0.04, -0.55))
        set_pole_angle(arm, "calf_r", -35.0)
        set_pose_bone_rot(arm, "foot_r", (58, 0, 0))

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.78)
        set_finger_grip(arm, "r", 0.96)

        # Free left hand braced cleanly at left hip/side
        ik["IK_Hand_L"].location = Vector((0.28, 0.10, 0.64))
        ik["Pole_Elbow_L"].location = Vector((0.46, 0.28, 0.80))

        # Working right hand cups sleeve grip tip directly (wrist offset so curled palm wraps rubber grip cleanly)
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((0.01, 0.075, -0.025))
        set_finger_grip(arm, "r", 1.15)

        # Smooth diagonal landmine press arc (38 deg -> 58 deg) with subtle forward torso lean into top reach
        for f, elev, sp1_x, sp2_x, neck_x, el_x, el_y, el_z in (
            (1,  38.0, 0.0, 0.0,  0.0, -0.44, -0.04, 0.66),
            (13, 49.0, 2.5, 2.0, -3.0, -0.42, -0.22, 0.88),
            (23, 58.0, 5.0, 3.5, -6.0, -0.38, -0.34, 1.06),
            (27, 58.0, 5.0, 3.5, -6.0, -0.38, -0.34, 1.06),
            (37, 49.0, 2.5, 2.0, -3.0, -0.42, -0.22, 0.88),
            (49, 38.0, 0.0, 0.0,  0.0, -0.44, -0.04, 0.66),
        ):
            keyframe_obj_loc(bar_ctrl, f, _arc_pt(elev))
            keyframe_pose_bone_rot(arm, "spine_01", f, (sp1_x, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "spine_02", f, (sp2_x, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, "neck_01", f, (neck_x, 0.0, 0.0))
            keyframe_obj_loc(ik["Pole_Elbow_R"], f, (el_x, el_y, el_z))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.92), (23, 2.60), (27, 2.60), (37, 1.88), (49, 1.30)])
        smooth_all_actions()

        # Clean unobstructed 3/4 side-front from working right side (-X, -Y) framing mat, kneeling knee, landmine anchor & diagonal press
        setup_camera((-2.34, -1.84, 1.38), (-0.14, -0.32, 0.72), lens=41.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["half-kneeling-landmine-press"]}

    def build_cable_front_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt",),
            secondary_muscles=("upper_chest", "side_delt", "abs"),
        )
        _tune_secondary_glow(mat, 0.36)

        # Low pulley cable column positioned right behind athlete (rot_z=pi -> pulley exits toward -Y at Y = +0.46, Z = 0.20)
        _, pulley_anchor = build_adjustable_cable_tower(
            location=(0.0, 0.73, 0.0), rot_z=math.pi, pulley_z=0.20, prefix="CFR"
        )

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Tall braced athletic stance wide enough (foot_x=0.23) for taut steel cable to pass cleanly between thighs
        set_pose_bone_rot(arm, "pelvis", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.23, foot_y_l=-0.02, foot_y_r=0.02, knee_y=-0.65, knee_z=0.52)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.05)
        set_finger_grip(arm, "r", 1.05)

        knot_ctrl = create_empty("CFR_KnotCtrl", (0.0, -0.18, 0.80))
        hand_l_grip = create_empty("CFR_GripL", (0.0, -0.042, 0.0), parent=ik["IK_Hand_L"])
        hand_r_grip = create_empty("CFR_GripR", (0.0, -0.042, 0.0), parent=ik["IK_Hand_R"])
        build_low_cable_rope_rig(pulley_anchor, knot_ctrl, hand_l_grip, hand_r_grip)

        # Smooth bilateral forward raise: thighs (Z=0.94) -> horizontal shoulder height (Z=1.41, 90 deg flexion)
        for f, hx, hy, hz, ky, kz, ex, ey, ez in (
            (1,  0.14, -0.22, 0.94, -0.18, 0.80, 0.34,  0.14, 1.16),
            (13, 0.15, -0.45, 1.18, -0.38, 1.04, 0.34, -0.12, 1.18),
            (23, 0.15, -0.54, 1.41, -0.46, 1.26, 0.32, -0.28, 1.24),
            (27, 0.15, -0.54, 1.41, -0.46, 1.26, 0.32, -0.28, 1.24),
            (37, 0.15, -0.45, 1.18, -0.38, 1.04, 0.34, -0.12, 1.18),
            (49, 0.14, -0.22, 0.94, -0.18, 0.80, 0.34,  0.14, 1.16),
        ):
            keyframe_obj_loc(ik["IK_Hand_L"], f, (hx, hy, hz))
            keyframe_obj_loc(ik["IK_Hand_R"], f, (-hx, hy, hz))
            keyframe_obj_loc(knot_ctrl, f, (0.0, ky, kz))
            keyframe_obj_loc(ik["Pole_Elbow_L"], f, (ex, ey, ez))
            keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-ex, ey, ez))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.92), (23, 2.65), (27, 2.65), (37, 1.88), (49, 1.30)])
        smooth_all_actions()

        # 3/4 front-right (~50 deg azimuth, ~15 deg elevation) showcasing tower behind, cable line & crisp 90-deg raise arc
        setup_camera((2.24, -1.84, 1.46), (0.0, 0.08, 0.98), lens=42.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["cable-front-raise"]}

    def build_seated_dumbbell_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        # Commercial flat utility bench; athlete sits near front edge so arms sweep cleanly beside thighs
        build_flat_bench(location=(0.0, 0.34, 0.0), rot_z=0.0)

        arm.location = Vector((0.0, -0.08, -0.42))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Tall seated chest with subtle 5 deg forward hip lean
        set_pose_bone_rot(arm, "pelvis", (3, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-4, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.22, foot_y=-0.52, knee_y=-0.98, knee_z=0.80)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.02)
        set_finger_grip(arm, "r", 1.02)

        db_l = build_hex_dumbbell("DB_SeatLat_L", scale=0.78)
        db_r = build_hex_dumbbell("DB_SeatLat_R", scale=0.78)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 0, 90))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 0, 90))

        # Seated shoulders at (±0.208, -0.10, 1.01) -> smooth bilateral sweep to shoulder height in scapular plane
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            for f, hx, hy, hz, ry, yaw, px, py, pz in (
                (1,  0.32, -0.14, 0.58,   0.0,   0.0, 0.44, 0.16, 0.78),
                (13, 0.53, -0.24, 0.78, -42.0, -14.0, 0.56, 0.14, 0.92),
                (23, 0.66, -0.29, 1.00, -82.0, -20.0, 0.50, 0.22, 1.09),
                (27, 0.66, -0.29, 1.00, -82.0, -20.0, 0.50, 0.22, 1.09),
                (37, 0.53, -0.24, 0.78, -42.0, -14.0, 0.56, 0.14, 0.92),
                (49, 0.32, -0.14, 0.58,   0.0,   0.0, 0.44, 0.16, 0.78),
            ):
                keyframe_obj_loc(h, f, (sx * hx, hy, hz))
                keyframe_obj_rot(h, f, (0.0, sx * ry, sx * yaw))
                keyframe_obj_loc(p, f, (sx * px, py, pz))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (23, 2.65), (27, 2.65), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.50, -2.44, 1.48), (0.0, -0.02, 0.78), lens=44.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["seated-dumbbell-lateral-raise"]}

    def build_leaning_dumbbell_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "upper_traps", "obliques"),
        )
        _tune_secondary_glow(mat, 0.36)

        # Vertical steel power rack upright post on athlete's left (+X)
        _, grip_anchor = build_rack_upright_post(location=(0.56, -0.02, 0.0))

        # Rigid ~24 deg body lean away from rack post toward -X, feet anchored close together near rack base
        lean_deg = -24.0
        arm.location = Vector((0.36, 0.0, -0.015))
        arm.rotation_euler = Euler((0.0, math.radians(lean_deg), 0.0), "XYZ")
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Keep head subtly counter-leveled so posture looks athletic and natural
        set_pose_bone_rot(arm, "neck_01", (0, 0, -10))

        # Feet close together near rack base, completely clear of rack base plate, sneaker soles flat on studio floor
        ik["IK_Foot_L"].location = Vector((0.39, -0.01, 0.074))
        ik["IK_Foot_R"].location = Vector((0.23, 0.01, 0.074))
        ik["Pole_Knee_L"].location = Vector((0.28, -0.62, 0.50))
        ik["Pole_Knee_R"].location = Vector((0.06, -0.62, 0.46))
        set_pole_angle(arm, "calf_l", -145.0)
        set_pole_angle(arm, "calf_r", -35.0)
        # Counter-roll ankles by +24 deg so both sneakers plant flat on floor despite 24 deg leg lean
        set_pose_bone_rot(arm, "foot_l", (0, 0, 22))
        set_pose_bone_rot(arm, "foot_r", (0, 0, 22))

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 1.02)
        set_finger_grip(arm, "r", 1.02)

        # Inside (left, +X) arm extended straight, offset wrist so curled fingers wrap right around vertical grip bar
        ik["IK_Hand_L"].location = grip_anchor.location + Vector((-0.095, 0.0, 0.0))
        ik["Pole_Elbow_L"].location = Vector((0.24, 0.28, 1.30))
        set_finger_grip(arm, "l", 1.15)

        # Single commercial hex dumbbell centered cleanly inside curled right palm across full sweep
        db_r = build_hex_dumbbell("DB_LeanLat_R", scale=0.82)
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 0, 90))

        # Outside right shoulder sits near (-0.41, -0.02, 1.21) -> hanging vertically at start (~24 deg abducted) to horizontal shoulder height at peak!
        h_r = ik["IK_Hand_R"]
        p_r = ik["Pole_Elbow_R"]
        for f, hx, hy, hz, ry, yaw, px, py, pz in (
            (1,  -0.44, -0.10, 0.72,  0.0,  0.0, -0.58, 0.24, 0.96),
            (13, -0.73, -0.15, 0.90, 42.0, 12.0, -0.74, 0.24, 1.12),
            (23, -0.89, -0.16, 1.20, 84.0, 18.0, -0.70, 0.30, 1.32),
            (27, -0.89, -0.16, 1.20, 84.0, 18.0, -0.70, 0.30, 1.32),
            (37, -0.73, -0.15, 0.90, 42.0, 12.0, -0.74, 0.24, 1.12),
            (49, -0.44, -0.10, 0.72,  0.0,  0.0, -0.58, 0.24, 0.96),
        ):
            keyframe_obj_loc(h_r, f, (hx, hy, hz))
            keyframe_obj_rot(h_r, f, (0.0, ry, yaw))
            keyframe_obj_loc(p_r, f, (px, py, pz))

        keyframe_muscle_pulse(mat, [(1, 1.35), (13, 1.98), (23, 2.68), (27, 2.68), (37, 1.92), (49, 1.35)])
        smooth_all_actions()

        # Front 3/4 (~20 deg azimuth, ~14 deg elevation) highlighting the 24 deg lean, rack upright, and full outward abduction arc
        setup_camera((-0.94, -2.76, 1.40), (-0.08, -0.02, 0.94), lens=42.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["leaning-dumbbell-lateral-raise"]}

    def build_dual_cable_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "rear_delt", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.34)

        # Dual cable crossover columns with opposing pulleys set at hip/wrist height (Z = 0.84m)
        anchor_l, anchor_r = build_dual_cable_crossover(half_span=1.22, tower_y=-0.28, pulley_z=0.84)

        # Athlete stands tall centered slightly behind cable plane so crossed cables clear torso cleanly
        arm.location = Vector((0.0, 0.10, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.18, foot_y_l=0.08, foot_y_r=0.10, knee_y=-0.56, knee_z=0.52)
        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.98)
        set_finger_grip(arm, "r", 0.98)

        # CROSS-BODY wiring:
        # Left hand (+X arm) pulls from RIGHT (-X) pulley -> stirrup points toward -X
        # Right hand (-X arm) pulls from LEFT (+X) pulley -> stirrup points toward +X
        build_cross_d_handle(ik["IK_Hand_L"], anchor_r, stirrup_dir_x=-1.0, prefix="CDH_L")
        build_cross_d_handle(ik["IK_Hand_R"], anchor_l, stirrup_dir_x=1.0, prefix="CDH_R")

        # Symmetrical cross-body start in front of hips (slight 4cm Y offset so wrists & cables never collide) -> wide shoulder-height sweep!
        for f, lx, ly, lz, l_ry, rx, ry, rz, r_ry, elx, ely, elz in (
            (1,  -0.06, -0.23, 0.90,  10.0,  0.06, -0.27, 0.88, -10.0, 0.34, 0.14, 1.14),
            (13,  0.40, -0.20, 1.12, -14.0, -0.40, -0.22, 1.12,  14.0, 0.52, 0.24, 1.28),
            (23,  0.66, -0.18, 1.40, -30.0, -0.66, -0.20, 1.40,  30.0, 0.50, 0.36, 1.50),
            (27,  0.66, -0.18, 1.40, -30.0, -0.66, -0.20, 1.40,  30.0, 0.50, 0.36, 1.50),
            (37,  0.40, -0.20, 1.12, -14.0, -0.40, -0.22, 1.12,  14.0, 0.52, 0.24, 1.28),
            (49, -0.06, -0.23, 0.90,  10.0,  0.06, -0.27, 0.88, -10.0, 0.34, 0.14, 1.14),
        ):
            keyframe_obj_loc(ik["IK_Hand_L"], f, (lx, ly, lz))
            keyframe_obj_rot(ik["IK_Hand_L"], f, (0.0, l_ry, 0.0))
            keyframe_obj_loc(ik["IK_Hand_R"], f, (rx, ry, rz))
            keyframe_obj_rot(ik["IK_Hand_R"], f, (0.0, r_ry, 0.0))
            keyframe_obj_loc(ik["Pole_Elbow_L"], f, (elx, ely, elz))
            keyframe_obj_loc(ik["Pole_Elbow_R"], f, (-elx, ely, elz))

        keyframe_muscle_pulse(mat, [(1, 1.35), (13, 1.98), (23, 2.68), (27, 2.68), (37, 1.92), (49, 1.35)])
        smooth_all_actions()

        # Front 3/4 right (~25 deg azimuth, ~15 deg elevation) framing both towers, arch, crossed cables & full bilateral sweep
        setup_camera((1.52, -3.28, 1.60), (0.0, -0.08, 1.06), lens=37.0)
        return scene, {"contact_frames": CONTACT_FRAMES, "hero_frame": 25, "label": EXERCISE_LABELS["dual-cable-lateral-raise"]}

    EXERCISE_BUILDERS = {
        "standing-barbell-overhead-press": build_standing_barbell_overhead_press,
        "seated-barbell-overhead-press": build_seated_barbell_overhead_press,
        "standing-dumbbell-overhead-press": build_standing_dumbbell_overhead_press,
        "half-kneeling-landmine-press": build_half_kneeling_landmine_press,
        "cable-front-raise": build_cable_front_raise,
        "seated-dumbbell-lateral-raise": build_seated_dumbbell_lateral_raise,
        "leaning-dumbbell-lateral-raise": build_leaning_dumbbell_lateral_raise,
        "dual-cable-lateral-raise": build_dual_cable_lateral_raise,
    }


def _load_font(size, bold=True):
    from PIL import ImageFont

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_qa_grid_4panel(ex_ids, img_dir, output_path, title, subtitle, panel_size=240):
    """Build a crisp 2-col x 4-row card grid with 4 keyframes per exercise (32 panels total)."""
    from PIL import Image, ImageDraw

    cols_ex = 2
    rows_ex = math.ceil(len(ex_ids) / cols_ex)
    inner_gap = 6
    card_pad = 10
    card_header = 28
    card_w = panel_size * 4 + inner_gap * 3 + card_pad * 2
    card_h = panel_size + card_header + card_pad * 2

    outer_pad = 18
    header_h = 68
    total_w = outer_pad + cols_ex * (card_w + outer_pad)
    total_h = header_h + rows_ex * (card_h + outer_pad) + outer_pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_title = _load_font(22, bold=True)
    f_sub = _load_font(12, bold=False)
    f_card = _load_font(13, bold=True)
    f_tag = _load_font(10, bold=True)

    draw.rectangle([outer_pad, 16, outer_pad + 5, 50], fill=(0, 229, 255))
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
            c_frames = CONTACT_FRAMES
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


def _ffprobe_and_decode_verify(mp4_path):
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name,profile,level,pix_fmt,nb_frames,r_frame_rate,duration",
            "-of", "json",
            mp4_path,
        ],
        text=True,
    )
    info = json.loads(out)["streams"][0]
    width = int(info["width"])
    height = int(info["height"])
    nb_frames = int(info["nb_frames"])
    duration_ms = round(float(info["duration"]) * 1000)
    assert width == 640 and height == 640, f"Unexpected dimensions {width}x{height} for {mp4_path}"
    assert nb_frames == 48, f"Unexpected frame count {nb_frames} for {mp4_path}"
    assert abs(duration_ms - 2000) <= 50, f"Unexpected duration {duration_ms}ms for {mp4_path}"
    assert info["codec_name"] == "h264" and info["pix_fmt"] == "yuv420p", f"Unexpected codec/pix_fmt: {info}"

    dec = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", mp4_path, "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    err_lines = [ln for ln in dec.stderr.splitlines() if ln.strip() and "no version information available" not in ln]
    assert not err_lines, f"ffmpeg decode errors on {mp4_path}: {err_lines}"
    return width, height, duration_ms


def run_preflight(selected_ids):
    pre_dir = os.path.join(WORK_ROOT, "preflight")
    os.makedirs(pre_dir, exist_ok=True)

    for ex_id in selected_ids:
        t0 = time.time()
        scene, meta = EXERCISE_BUILDERS[ex_id](res=320, samples=8, frame_end=48)
        for j, fnum in enumerate(meta["contact_frames"]):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(pre_dir, f"{ex_id}_kf{j}.png")
            bpy.ops.render.render(write_still=True)

        with open(os.path.join(pre_dir, f"{ex_id}_meta.json"), "w") as f:
            json.dump(meta, f, indent=2)
        print(f"PREFLIGHT_OK {ex_id}: {time.time() - t0:.2f}s", flush=True)


def run_full_render(selected_ids):
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    qa_dir = os.path.join(WORK_ROOT, "qa_frames")
    os.makedirs(qa_dir, exist_ok=True)

    for ex_id in selected_ids:
        t0 = time.time()
        seq_dir = os.path.join(WORK_ROOT, "full_seq", ex_id)
        if os.path.exists(seq_dir):
            shutil.rmtree(seq_dir)
        os.makedirs(seq_dir, exist_ok=True)

        scene, meta = EXERCISE_BUILDERS[ex_id](res=640, samples=16, frame_end=48)
        scene.frame_start = 1
        scene.frame_end = 48
        scene.render.filepath = os.path.join(seq_dir, "frame_")
        bpy.ops.render.render(animation=True)
        dt_render = time.time() - t0

        mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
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

        # Save persistent copies of all 4 contact keyframes for final QA sheet
        for j, fnum in enumerate(meta["contact_frames"]):
            src = os.path.join(seq_dir, f"frame_{fnum:04d}.png")
            dst = os.path.join(qa_dir, f"{ex_id}_kf{j}.png")
            shutil.copy2(src, dst)
        with open(os.path.join(qa_dir, f"{ex_id}_meta.json"), "w") as f:
            json.dump(meta, f, indent=2)

        # Peak-contraction WebP thumbnail (640x640, quality 82)
        hero_src = os.path.join(seq_dir, f"frame_{meta['hero_frame']:04d}.png")
        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "python3", "-c",
                f"from PIL import Image; Image.open({hero_src!r}).convert('RGB').save({thumb_path!r}, 'WEBP', quality=82)",
            ],
            check=True,
        )

        # Clean up intermediate 48 PNGs
        shutil.rmtree(seq_dir)

        print(
            f"RENDER_DONE {ex_id}: render={dt_render:.1f}s mp4={os.path.getsize(mp4_path)}B thumb={os.path.getsize(thumb_path)}B",
            flush=True,
        )


def finalize_outputs(mode):
    if mode == "preflight-sheet":
        pre_dir = os.path.join(WORK_ROOT, "preflight")
        build_qa_grid_4panel(
            EXERCISE_IDS,
            pre_dir,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  SHOULDERS V2A PRE-FLIGHT QA (8 EXERCISES × 4 KEYFRAMES)",
            "320x320 @ 8 Samples  |  F01 Start  •  F13 Mid  •  F25 Peak  •  F37 Return",
            panel_size=240,
        )
        return

    if mode == "finalize":
        qa_dir = os.path.join(WORK_ROOT, "qa_frames")
        build_qa_grid_4panel(
            EXERCISE_IDS,
            qa_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  SHOULDERS V2A FINAL QA SHEET (8 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 Samples Cycles CPU + OIDN + FOG_GLOW  |  48 Frames @ 24 FPS (2.00s Loop)",
            panel_size=260,
        )

        from PIL import Image

        manifest = []
        for ex_id in EXERCISE_IDS:
            mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
            thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
            w, h, dur_ms = _ffprobe_and_decode_verify(mp4_path)
            with Image.open(thumb_path) as im:
                assert im.size == (640, 640), f"Unexpected WebP size {im.size} for {thumb_path}"
                assert im.format == "WEBP", f"Unexpected format {im.format} for {thumb_path}"
            manifest.append(
                {
                    "id": ex_id,
                    "mp4Path": mp4_path,
                    "mp4Bytes": os.path.getsize(mp4_path),
                    "mp4Sha256": _sha256_file(mp4_path),
                    "thumbPath": thumb_path,
                    "thumbBytes": os.path.getsize(thumb_path),
                    "thumbSha256": _sha256_file(thumb_path),
                    "durationMs": dur_ms,
                    "width": w,
                    "height": h,
                }
            )
        with open(MANIFEST_PATH, "w") as f:
            json.dump(manifest, f, indent=2)
        print(f"MANIFEST_WRITTEN {MANIFEST_PATH} ({len(manifest)} exercises verified)", flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument(
        "--mode",
        required=True,
        choices=["preflight", "preflight-sheet", "render", "finalize"],
    )
    p.add_argument("--only", default="", help="Comma-separated subset of exercise IDs")
    return p.parse_args(argv)


def main():
    args = parse_args()
    selected = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else list(EXERCISE_IDS)
    for ex_id in selected:
        if ex_id not in EXERCISE_IDS:
            raise SystemExit(f"Unknown exercise id: {ex_id}")

    if args.mode == "preflight":
        run_preflight(selected)
    elif args.mode == "render":
        run_full_render(selected)
    else:
        finalize_outputs(args.mode)


if __name__ == "__main__":
    main()
