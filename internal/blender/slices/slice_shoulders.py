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
QA_SHEET_PATH = os.path.join(STORE_ROOT, "media", "qa", "sheet_shoulders.png")
MANIFEST_PATH = os.path.join(SLICE_DIR, "shoulders_manifest.json")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_shoulders.png"
WORK_ROOT = "/tmp/shoulders_render_work"

SHOULDER_EXERCISE_IDS = [
    "seated-machine-shoulder-press",
    "seated-dumbbell-shoulder-press",
    "arnold-dumbbell-press",
    "dumbbell-lateral-raise",
    "cable-single-arm-lateral-raise",
    "machine-lateral-raise",
    "dumbbell-front-raise",
    "reverse-pec-deck-fly",
    "bent-over-dumbbell-rear-delt-fly",
    "smith-machine-overhead-press",
]

EXERCISE_LABELS = {
    "seated-machine-shoulder-press": "SEATED MACHINE SHOULDER PRESS",
    "seated-dumbbell-shoulder-press": "SEATED DUMBBELL SHOULDER PRESS",
    "arnold-dumbbell-press": "SEATED ARNOLD DUMBBELL PRESS",
    "dumbbell-lateral-raise": "STANDING DUMBBELL LATERAL RAISE",
    "cable-single-arm-lateral-raise": "SINGLE-ARM CABLE LATERAL RAISE",
    "machine-lateral-raise": "SEATED MACHINE LATERAL RAISE",
    "dumbbell-front-raise": "ALTERNATING DUMBBELL FRONT RAISE",
    "reverse-pec-deck-fly": "REVERSE PEC DECK REAR DELT FLY",
    "bent-over-dumbbell-rear-delt-fly": "BENT-OVER DB REAR DELT FLY",
    "smith-machine-overhead-press": "SMITH MACHINE SHOULDER PRESS",
}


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

    def _tune_secondary_glow(mat, value=0.52):
        sec_node = mat.node_tree.nodes.get("SecondaryGlowStrength")
        if sec_node:
            sec_node.outputs[0].default_value = value

    def _attach_prop(prop, target_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
        prop.parent = target_obj
        prop.location = Vector(local_offset)
        prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")

    def _setup_seated_legs(arm, ik, foot_x=0.19, foot_y=-0.46, knee_y=-0.95, knee_z=0.54, foot_pitch=-6.0):
        ik["IK_Foot_L"].location = Vector((foot_x, foot_y, 0.074))
        ik["IK_Foot_R"].location = Vector((-foot_x, foot_y, 0.074))
        ik["Pole_Knee_L"].location = Vector((foot_x + 0.04, knee_y, knee_z))
        ik["Pole_Knee_R"].location = Vector((-(foot_x + 0.04), knee_y, knee_z))
        set_pole_angle(arm, "calf_l", -90.0)
        set_pole_angle(arm, "calf_r", -90.0)
        set_pose_bone_rot(arm, "foot_l", (foot_pitch, 0, 0))
        set_pose_bone_rot(arm, "foot_r", (foot_pitch, 0, 0))

    def _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02, knee_y=-0.65, knee_z=0.52):
        ik["IK_Foot_L"].location = Vector((foot_x, foot_y_l, 0.074))
        ik["IK_Foot_R"].location = Vector((-foot_x, foot_y_r, 0.074))
        ik["Pole_Knee_L"].location = Vector((foot_x + 0.02, knee_y, knee_z))
        ik["Pole_Knee_R"].location = Vector((-(foot_x + 0.02), knee_y, knee_z))
        set_pole_angle(arm, "calf_l", -90.0)
        set_pole_angle(arm, "calf_r", -90.0)

    def _add_weight_stack(root, prefix, x, y, z_base=0.14, n_plates=12, pin_idx=6, rot_z=0.0):
        mats = get_gym_materials()
        stack_root = bpy.data.objects.new(f"{prefix}_StackRoot", None)
        stack_root.location = Vector((x, y, 0.0))
        stack_root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
        bpy.context.scene.collection.objects.link(stack_root)
        stack_root.parent = root

        for sx in (-1, 1):
            _add_beveled_box(
                f"{prefix}_Post_{sx}",
                (sx * 0.23, 0.0, 1.04),
                (0.068, 0.068, 2.02),
                mats["steel"],
                bevel_width=0.007,
                parent=stack_root,
            )
            _add_cyl(
                f"{prefix}_Rod_{sx}",
                (sx * 0.10, 0.0, 0.98),
                0.010,
                1.86,
                mats["chrome"],
                verts=16,
                bevel_width=0.001,
                parent=stack_root,
            )
        _add_beveled_box(
            f"{prefix}_Header",
            (0.0, 0.0, 2.06),
            (0.56, 0.085, 0.080),
            mats["steel"],
            bevel_width=0.008,
            parent=stack_root,
        )
        for i in range(n_plates):
            pz = z_base + i * 0.054
            _add_beveled_box(
                f"{prefix}_Plate_{i}",
                (0.0, 0.0, pz),
                (0.32, 0.11, 0.042),
                mats["rubber"],
                bevel_width=0.005,
                segments=2,
                parent=stack_root,
            )
        _add_cyl(
            f"{prefix}_Pin",
            (0.0, -0.065, z_base + pin_idx * 0.054),
            0.011,
            0.045,
            mats["accent"],
            verts=16,
            rot=(math.pi / 2, 0, 0),
            bevel_width=0.002,
            parent=stack_root,
        )
        return stack_root

    def build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=80.0):
        """Commercial adjustable high-incline weight bench (~80 deg upright backrest, seat top Z=0.48m)."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("InclineBenchRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Heavy floor base spine and T-feet
        _add_beveled_box("IB_Spine", (0.0, 0.02, 0.045), (0.075, 1.08, 0.060), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("IB_FrontFoot", (0.0, -0.44, 0.030), (0.48, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("IB_RearFoot", (0.0, 0.50, 0.030), (0.56, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"IB_CapF_{sx}", (sx * 0.24, -0.44, 0.026), (0.05, 0.082, 0.052), mats["rubber"], bevel_width=0.008, parent=root)
            _add_beveled_box(f"IB_CapR_{sx}", (sx * 0.28, 0.50, 0.026), (0.05, 0.082, 0.052), mats["rubber"], bevel_width=0.008, parent=root)

        # Seat support pedestal & slightly contoured leather seat pad (top at Z=0.48m)
        _add_beveled_box("IB_SeatPost", (0.0, -0.06, 0.24), (0.072, 0.072, 0.40), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("IB_SeatFrame", (0.0, -0.06, 0.415), (0.14, 0.34, 0.045), mats["steel"], bevel_width=0.005, parent=root)
        _add_beveled_box("IB_SeatPad", (0.0, -0.08, 0.450), (0.31, 0.38, 0.062), mats["leather"], bevel_width=0.016, segments=4, parent=root)

        # Hinged upright backrest tilted backrest_deg from horizontal (e.g., 80 deg => 10 deg lean back)
        tilt_rad = math.radians(90.0 - backrest_deg)
        back_len = 0.72
        # Anchor hinge just behind seat pad so front face passes cleanly behind lumbar/thoracic back
        hinge_y = 0.165
        hinge_z = 0.50
        mid_y = hinge_y + math.sin(tilt_rad) * (back_len * 0.5)
        mid_z = hinge_z + math.cos(tilt_rad) * (back_len * 0.5)

        _add_beveled_box(
            "IB_BackPad",
            (0.0, mid_y + 0.032, mid_z),
            (0.28, 0.065, back_len),
            mats["leather"],
            bevel_width=0.016,
            segments=4,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )
        _add_beveled_box(
            "IB_BackSpine",
            (0.0, mid_y + 0.082, mid_z - 0.02),
            (0.068, 0.045, back_len - 0.06),
            mats["steel"],
            bevel_width=0.005,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )
        # Diagonal chrome/steel backrest support strut down to rear ladder rail
        _add_beveled_box(
            "IB_BackStrut",
            (0.0, 0.36, 0.46),
            (0.045, 0.045, 0.74),
            mats["steel"],
            bevel_width=0.005,
            rot=(math.radians(24.0), 0.0, 0.0),
            parent=root,
        )
        _add_cyl("IB_HingePin", (0.0, 0.19, 0.46), 0.014, 0.22, mats["chrome"], verts=20, rot=(0, math.pi / 2, 0), parent=root)
        return root

    def build_shoulder_press_machine(location=(0.0, 0.0, 0.0)):
        """Selectorized commercial seated overhead shoulder press machine with animated pivoting yoke."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("ShoulderPressMachineRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Heavy floor base
        _add_beveled_box("SPM_BaseSpine", (0.0, 0.22, 0.032), (0.12, 1.18, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("SPM_FrontFoot", (0.0, -0.30, 0.030), (0.64, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("SPM_RearFoot", (0.0, 0.78, 0.030), (0.76, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

        # Seat + near-vertical backrest (85 deg)
        _add_beveled_box("SPM_SeatPost", (0.0, -0.04, 0.24), (0.078, 0.078, 0.40), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("SPM_SeatPad", (0.0, -0.06, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

        tilt_rad = math.radians(6.0)
        _add_beveled_box(
            "SPM_BackPost",
            (0.0, 0.28, 0.62),
            (0.075, 0.075, 1.16),
            mats["steel"],
            bevel_width=0.007,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )
        _add_beveled_box(
            "SPM_BackPad",
            (0.0, 0.20, 0.88),
            (0.30, 0.068, 0.72),
            mats["leather"],
            bevel_width=0.018,
            segments=4,
            rot=(-tilt_rad, 0.0, 0.0),
            parent=root,
        )

        # Rear weight stack tower behind athlete
        _add_weight_stack(root, "SPM", 0.0, 0.78, pin_idx=7)

        # Upper pivot stanchion frame holding press yoke at Y = 0.44, Z = 1.30
        _add_beveled_box("SPM_PivotCross", (0.0, 0.44, 1.30), (0.78, 0.078, 0.078), mats["steel"], bevel_width=0.007, parent=root)
        for sx in (-1, 1):
            _add_beveled_box(f"SPM_SideStanchion_{sx}", (sx * 0.36, 0.44, 0.66), (0.068, 0.068, 1.28), mats["steel"], bevel_width=0.006, parent=root)
            _add_beveled_box(f"SPM_TieRear_{sx}", (sx * 0.36, 0.61, 0.045), (0.064, 0.38, 0.060), mats["steel"], bevel_width=0.006, parent=root)
            _add_beveled_box(f"SPM_TieTop_{sx}", (sx * 0.30, 0.61, 1.30), (0.060, 0.38, 0.060), mats["steel"], bevel_width=0.006, parent=root)
            _add_cyl(f"SPM_PivotCap_{sx}", (sx * 0.41, 0.44, 1.30), 0.045, 0.042, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), parent=root)
            _add_cyl(f"SPM_PivotRing_{sx}", (sx * 0.432, 0.44, 1.30), 0.028, 0.008, mats["accent"], verts=24, rot=(0, math.pi / 2, 0), parent=root)

        # Animated pivoting overhead press lever yoke centered at (0, 0.44, 1.30)
        yoke_pivot = create_empty("SPM_YokePivot", (location[0], location[1] + 0.44, location[2] + 1.30))

        # Dual forward-sweeping lever arms from Y=0 to Y=-0.46 in local yoke coords
        for sx in (-1, 1):
            _add_beveled_box(
                f"SPM_LeverArm_{sx}",
                (sx * 0.44, -0.23, 0.0),
                (0.054, 0.48, 0.054),
                mats["steel"],
                bevel_width=0.006,
                parent=yoke_pivot,
            )
            # Inward chrome handle stub + textured rubber grip positioned at local (sx * 0.32, -0.45, 0.0)
            _add_cyl(
                f"SPM_HandleBar_{sx}",
                (sx * 0.35, -0.45, 0.0),
                0.015,
                0.20,
                mats["chrome"],
                verts=24,
                rot=(0, math.pi / 2, 0),
                parent=yoke_pivot,
            )
            _add_cyl(
                f"SPM_Grip_{sx}",
                (sx * 0.32, -0.45, 0.0),
                0.021,
                0.13,
                mats["rubber"],
                verts=24,
                rot=(0, math.pi / 2, 0),
                bevel_width=0.004,
                parent=yoke_pivot,
            )
            # Counterweight stub behind pivot
            _add_beveled_box(
                f"SPM_Counter_{sx}",
                (sx * 0.44, 0.10, 0.0),
                (0.054, 0.16, 0.054),
                mats["steel"],
                bevel_width=0.006,
                parent=yoke_pivot,
            )

        # Rear tie crossbar uniting left & right levers behind athlete's head (clears head cleanly!)
        _add_beveled_box("SPM_YokeRearCross", (0.0, 0.14, 0.0), (0.92, 0.054, 0.054), mats["steel"], bevel_width=0.006, parent=yoke_pivot)

        handle_l = create_empty("SPM_HandleAnchor_L", (0.32, -0.45, 0.0), parent=yoke_pivot)
        handle_r = create_empty("SPM_HandleAnchor_R", (-0.32, -0.45, 0.0), parent=yoke_pivot)
        return root, yoke_pivot, handle_l, handle_r

    def build_single_cable_column(location=(0.78, -0.18, 0.0), pulley_z=0.78):
        """Commercial single-column adjustable cable tower on athlete's left (+X), facing -X."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("CableColumnRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Heavy steel base
        _add_beveled_box("CC_Base", (0.0, 0.0, 0.030), (0.56, 0.62, 0.060), mats["steel"], bevel_width=0.008, parent=root)

        # Weight stack oriented facing -X (sideways to athlete)
        _add_weight_stack(root, "CC", 0.10, 0.0, pin_idx=4, rot_z=math.pi / 2)

        # Forward-facing adjustable chrome slide column on athlete side (-X)
        slide_x = -0.18
        _add_beveled_box("CC_SlidePost", (slide_x, 0.0, 1.06), (0.062, 0.062, 2.04), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("CC_ChromeRail", (slide_x - 0.036, 0.0, 1.04), 0.014, 1.94, mats["chrome"], verts=20, bevel_width=0.001, parent=root)
        _add_beveled_box("CC_TopTie", (-0.04, 0.0, 2.06), (0.34, 0.080, 0.075), mats["steel"], bevel_width=0.007, parent=root)

        # Adjustable carriage + grooved pulley wheel at pulley_z
        _add_beveled_box("CC_Carriage", (slide_x - 0.045, 0.0, pulley_z), (0.085, 0.095, 0.13), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("CC_CarriagePin", (slide_x - 0.045, -0.06, pulley_z), 0.012, 0.04, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), parent=root)
        _add_cyl("CC_PulleyWheel", (slide_x - 0.095, 0.0, pulley_z), 0.048, 0.020, mats["chrome"], verts=28, rot=(math.pi / 2, 0, 0), parent=root)

        # Vertical rubberized stability grip mounted higher up on the column for the athlete's left hand
        _add_cyl("CC_StabGrip", (slide_x - 0.09, -0.02, 1.12), 0.018, 0.24, mats["rubber"], verts=20, bevel_width=0.004, parent=root)
        _add_beveled_box("CC_StabBrackT", (slide_x - 0.045, -0.02, 1.23), (0.09, 0.028, 0.028), mats["chrome"], bevel_width=0.003, parent=root)
        _add_beveled_box("CC_StabBrackB", (slide_x - 0.045, -0.02, 1.01), (0.09, 0.028, 0.028), mats["chrome"], bevel_width=0.003, parent=root)

        pulley_anchor = create_empty(
            "CC_PulleyAnchor",
            (location[0] + slide_x - 0.125, location[1], location[2] + pulley_z),
        )
        stab_anchor = create_empty(
            "CC_StabAnchor",
            (location[0] + slide_x - 0.09, location[1] - 0.02, location[2] + 1.12),
        )
        return root, pulley_anchor, stab_anchor

    def build_d_handle(parent_obj, pulley_anchor):
        """Single cable D-handle attached to athlete's working hand with dynamic taut steel cable."""
        mats = get_gym_materials()
        h_root = create_empty("DHandleRoot", (0.0, 0.0, 0.0), parent=parent_obj)
        # Rubber knurled grip bar oriented along Y
        _add_cyl("DH_Grip", (0.0, 0.0, 0.0), 0.017, 0.125, mats["rubber"], verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.003, parent=h_root)
        # Stirrup frame extending toward +X (pulley direction)
        _add_beveled_box("DH_SideF", (0.042, -0.055, 0.0), (0.082, 0.012, 0.018), mats["chrome"], bevel_width=0.002, parent=h_root)
        _add_beveled_box("DH_SideB", (0.042, 0.055, 0.0), (0.082, 0.012, 0.018), mats["chrome"], bevel_width=0.002, parent=h_root)
        _add_beveled_box("DH_Apex", (0.080, 0.0, 0.0), (0.018, 0.120, 0.018), mats["chrome"], bevel_width=0.003, parent=h_root)
        eyelet = create_empty("DH_Eyelet", (0.095, 0.0, 0.0), parent=h_root)
        _add_cyl("DH_Ring", (0.095, 0.0, 0.0), 0.014, 0.016, mats["chrome"], verts=16, rot=(0, math.pi / 2, 0), parent=h_root)
        create_dynamic_segment("LateralCableLine", pulley_anchor, eyelet, 0.0042, mats["cable"])
        return h_root

    def build_lateral_raise_machine_prop(location=(0.0, 0.0, 0.0)):
        """Selectorized commercial seated lateral raise machine with dual shoulder-axis padded lever arms."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("LatRaiseMachineRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Base frame
        _add_beveled_box("LRM_BaseSpine", (0.0, 0.20, 0.032), (0.12, 1.10, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("LRM_FrontFoot", (0.0, -0.30, 0.030), (0.64, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("LRM_RearFoot", (0.0, 0.72, 0.030), (0.74, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

        # Seat + vertical backrest
        _add_beveled_box("LRM_SeatPost", (0.0, -0.02, 0.24), (0.075, 0.075, 0.40), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("LRM_SeatPad", (0.0, -0.04, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
        _add_beveled_box("LRM_BackPost", (0.0, 0.23, 0.62), (0.075, 0.075, 1.12), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("LRM_BackPad", (0.0, 0.16, 0.87), (0.28, 0.065, 0.66), mats["leather"], bevel_width=0.018, segments=4, parent=root)

        # Rear weight stack tower
        _add_weight_stack(root, "LRM", 0.0, 0.72, pin_idx=4)

        # Dual shoulder-axis rotary cam crossbar right behind shoulders (Z = 1.05, Y = 0.23)
        _add_beveled_box("LRM_CamBar", (0.0, 0.23, 1.05), (0.72, 0.070, 0.070), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("LRM_CamTie", (0.0, 0.47, 1.05), (0.070, 0.50, 0.070), mats["steel"], bevel_width=0.006, parent=root)

        pivots = {}
        hand_anchors = {}
        elbow_anchors = {}
        for side, sx in (("L", 1.0), ("R", -1.0)):
            # Rotary pivot aligned coaxially with athlete's shoulder joint (X=±0.21, Y=0.00, Z=1.04)
            _add_cyl(f"LRM_CamHub_{side}", (sx * 0.21, 0.20, 1.04), 0.054, 0.08, mats["chrome"], verts=28, rot=(math.pi / 2, 0, 0), parent=root)
            _add_cyl(f"LRM_CamRing_{side}", (sx * 0.21, 0.158, 1.04), 0.036, 0.008, mats["accent"], verts=24, rot=(math.pi / 2, 0, 0), parent=root)

            piv = create_empty(f"LRM_Pivot_{side}", (location[0] + sx * 0.21, location[1] + 0.00, location[2] + 1.04))
            # Shaft coming forward from rear cam hub to shoulder plane, then outer steel arm down to outer elbow
            _add_cyl(f"LRM_PivotShaft_{side}", (0.0, 0.11, 0.0), 0.022, 0.22, mats["chrome"], verts=20, rot=(math.pi / 2, 0, 0), parent=piv)
            _add_beveled_box(f"LRM_ArmTop_{side}", (sx * 0.07, 0.04, 0.0), (0.14, 0.046, 0.046), mats["steel"], bevel_width=0.005, parent=piv)
            _add_beveled_box(f"LRM_ArmDown_{side}", (sx * 0.135, -0.04, -0.14), (0.044, 0.048, 0.30), mats["steel"], bevel_width=0.005, parent=piv)
            _add_beveled_box(f"LRM_ArmFwd_{side}", (sx * 0.135, -0.16, -0.26), (0.044, 0.28, 0.044), mats["steel"], bevel_width=0.005, parent=piv)
            # Plush cylindrical leather forearm/elbow pad hugging outer elbow & proximal forearm snugly
            _add_cyl(
                f"LRM_Pad_{side}",
                (sx * 0.105, -0.15, -0.26),
                0.040,
                0.20,
                mats["leather"],
                verts=24,
                rot=(math.pi / 2, 0, 0),
                bevel_width=0.012,
                parent=piv,
            )
            # Forward handle bracket & vertical rubber grip right at forearm end (local Y = -0.30, Z = -0.26)
            _add_beveled_box(f"LRM_HandleArm_{side}", (sx * 0.085, -0.30, -0.26), (0.12, 0.032, 0.032), mats["chrome"], bevel_width=0.004, parent=piv)
            _add_cyl(
                f"LRM_Grip_{side}",
                (sx * 0.035, -0.30, -0.26),
                0.018,
                0.12,
                mats["rubber"],
                verts=20,
                bevel_width=0.003,
                parent=piv,
            )

            # Anchor empties moving rigidly with the shoulder-coaxial lever arm!
            hand_anchors[side] = create_empty(f"LRM_HandAnchor_{side}", (sx * 0.035, -0.30, -0.26), parent=piv)
            elbow_anchors[side] = create_empty(f"LRM_ElbowPole_{side}", (sx * 0.06, -0.02, -0.68), parent=piv)
            pivots[side] = piv

        return root, pivots, hand_anchors, elbow_anchors

    def build_reverse_pec_deck(location=(0.0, 0.0, 0.0)):
        """Selectorized commercial reverse pec deck / rear delt fly machine with chest pad & rotating overhead arms."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("ReversePecDeckRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        # Heavy base connecting seat to front weight stack tower (at Y = -0.84)
        _add_beveled_box("RPD_BaseSpine", (0.0, -0.38, 0.032), (0.12, 1.32, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("RPD_RearFoot", (0.0, 0.22, 0.030), (0.58, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("RPD_FrontFoot", (0.0, -0.94, 0.030), (0.74, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

        # Seat pad (top Z = 0.48m)
        _add_beveled_box("RPD_SeatPost", (0.0, 0.02, 0.24), (0.075, 0.075, 0.40), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("RPD_SeatPad", (0.0, 0.00, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

        # Chest support column & vertical contoured sternum pad right in front of athlete (Y_back_face ≈ -0.15)
        _add_beveled_box("RPD_ChestPost", (0.0, -0.25, 0.56), (0.068, 0.068, 1.04), mats["steel"], bevel_width=0.006, parent=root)
        _add_beveled_box("RPD_ChestPad", (0.0, -0.185, 0.96), (0.24, 0.068, 0.44), mats["leather"], bevel_width=0.018, segments=4, parent=root)

        # Front weight stack tower (Y = -0.88)
        _add_weight_stack(root, "RPD", 0.0, -0.88, pin_idx=4)

        # Overhead horizontal boom extending back from tower to rotary cam housing above athlete
        _add_beveled_box("RPD_OverheadBoom", (0.0, -0.46, 1.56), (0.11, 0.92, 0.078), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box("RPD_CamPlate", (0.0, -0.06, 1.52), (0.50, 0.22, 0.048), mats["steel"], bevel_width=0.006, parent=root)

        # Dual vertical-axis counter-rotating fly arms pivoted at (±0.20, -0.02, 1.48)
        pivots = {}
        hand_anchors = {}
        arm_radius = 0.47
        for side, sx in (("L", 1.0), ("R", -1.0)):
            px = location[0] + sx * 0.20
            py = location[1] - 0.02
            pz = location[2] + 1.48
            _add_cyl(f"RPD_CamDrum_{side}", (sx * 0.20, -0.02, 1.50), 0.065, 0.06, mats["chrome"], verts=28, parent=root)
            _add_cyl(f"RPD_CamAccent_{side}", (sx * 0.20, -0.02, 1.535), 0.045, 0.008, mats["accent"], verts=24, parent=root)

            piv = create_empty(f"RPD_Pivot_{side}", (px, py, pz))
            # Horizontal top swing bar pointing along local -Y out to R = arm_radius
            _add_beveled_box(
                f"RPD_TopBar_{side}",
                (0.0, -arm_radius * 0.5, 0.0),
                (0.044, arm_radius + 0.04, 0.044),
                mats["steel"],
                bevel_width=0.005,
                parent=piv,
            )
            # Vertical descending chrome handle shaft down from Z=1.48 to Z=1.04 (dZ = -0.44)
            _add_cyl(
                f"RPD_DropShaft_{side}",
                (0.0, -arm_radius, -0.22),
                0.017,
                0.44,
                mats["chrome"],
                verts=24,
                parent=piv,
            )
            # Vertical + horizontal rear-delt rubber handle at Z = 1.04 (local Z = -0.44)
            _add_cyl(
                f"RPD_Grip_{side}",
                (0.0, -arm_radius, -0.44),
                0.021,
                0.15,
                mats["rubber"],
                verts=24,
                bevel_width=0.004,
                parent=piv,
            )
            hand_anchors[side] = create_empty(f"RPD_HandAnchor_{side}", (0.0, -arm_radius, -0.44), parent=piv)
            pivots[side] = piv

        return root, pivots, hand_anchors

    def build_smith_machine(location=(0.0, 0.0, 0.0), bar_y=-0.12):
        """Commercial Smith machine frame with twin vertical chrome guide rails, safety stops & sliding Olympic barbell."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("SmithMachineRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        half_w = 0.68
        rail_x = 0.62

        # Twin heavy side base runners & rear floor crossbeam
        for sx in (-1, 1):
            _add_beveled_box(f"SM_BaseRunner_{sx}", (sx * half_w, 0.06, 0.035), (0.085, 1.18, 0.070), mats["steel"], bevel_width=0.007, parent=root)
            # Main front/side uprights
            _add_beveled_box(f"SM_FrontPost_{sx}", (sx * half_w, bar_y + 0.06, 1.10), (0.078, 0.078, 2.14), mats["steel"], bevel_width=0.007, parent=root)
            _add_beveled_box(f"SM_RearPost_{sx}", (sx * half_w, 0.56, 1.08), (0.074, 0.074, 2.10), mats["steel"], bevel_width=0.007, parent=root)
            # Side top tie beam
            _add_beveled_box(f"SM_SideTop_{sx}", (sx * half_w, 0.25, 2.14), (0.072, 0.72, 0.072), mats["steel"], bevel_width=0.007, parent=root)
            # Gleaming vertical chrome linear guide rail at bar_y
            _add_cyl(f"SM_GuideRail_{sx}", (sx * rail_x, bar_y, 1.08), 0.015, 2.02, mats["chrome"], verts=20, bevel_width=0.001, parent=root)
            # Safety stop collar set below chin height (Z = 0.88m) with cyan indicator accent
            _add_beveled_box(f"SM_SafetyStop_{sx}", (sx * rail_x, bar_y, 0.88), (0.065, 0.070, 0.055), mats["rubber"], bevel_width=0.006, parent=root)
            _add_beveled_box(f"SM_SafetyPin_{sx}", (sx * rail_x, bar_y - 0.038, 0.88), (0.030, 0.012, 0.018), mats["accent"], bevel_width=0.002, parent=root)
            # J-hook ladder notches along front post
            for k in range(8):
                hz = 0.76 + k * 0.16
                _add_beveled_box(f"SM_Hook_{sx}_{k}", (sx * (half_w - 0.048), bar_y + 0.03, hz), (0.025, 0.036, 0.014), mats["chrome"], bevel_width=0.002, parent=root)

        # Top front & rear structural crossbeams
        _add_beveled_box("SM_TopFrontCross", (0.0, bar_y + 0.06, 2.15), (half_w * 2.0 + 0.08, 0.082, 0.082), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box("SM_TopRearCross", (0.0, 0.56, 2.12), (half_w * 2.0 + 0.08, 0.076, 0.076), mats["steel"], bevel_width=0.008, parent=root)
        _add_beveled_box("SM_BotRearCross", (0.0, 0.56, 0.042), (half_w * 2.0 + 0.08, 0.076, 0.068), mats["steel"], bevel_width=0.007, parent=root)

        # Sliding Smith Olympic barbell controller
        bar_ctrl = create_empty("SM_BarCtrl", (location[0], location[1] + bar_y, location[2] + 1.12))

        # Full brushed-chrome Olympic barbell shaft
        _add_cyl("SM_BarShaft", (0.0, 0.0, 0.0), 0.0155, 1.98, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)

        # Linear bearing carriages riding the vertical chrome rails + commercial Olympic bumper plates
        for sx in (-1, 1):
            _add_cyl(f"SM_Bearing_{sx}", (sx * rail_x, 0.0, 0.0), 0.034, 0.11, mats["steel"], verts=24, bevel_width=0.004, parent=bar_ctrl)
            _add_cyl(f"SM_Sleeve_{sx}", (sx * 0.80, 0.0, 0.0), 0.025, 0.34, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
            # Two crisp Olympic rubber bumper plates per side
            for px, rad in ((0.74, 0.185), (0.80, 0.155)):
                _add_cyl(f"SM_Plate_{sx}_{int(px*100)}", (sx * px, 0.0, 0.0), rad, 0.038, mats["rubber"], verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=bar_ctrl)
                _add_cyl(f"SM_PlateHub_{sx}_{int(px*100)}", (sx * px, 0.0, 0.0), 0.052, 0.041, mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
            # Outer chrome collar
            _add_cyl(f"SM_Collar_{sx}", (sx * 0.85, 0.0, 0.0), 0.036, 0.032, mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)

        return root, bar_ctrl

    # =========================================================================
    # 10 SHOULDER EXERCISE RECIPES
    # =========================================================================

    def build_seated_machine_shoulder_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.48)

        _, yoke_pivot, handle_l, handle_r = build_shoulder_press_machine(location=(0.0, 0.0, 0.0))

        arm.location = Vector((0.0, 0.02, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Upright seated posture flush on backrest
        set_pose_bone_rot(arm, "spine_01", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-2, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (4, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.20, foot_y=-0.46)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Lock hands directly to machine lever rubber grips!
        ik["IK_Hand_L"].parent = handle_l
        ik["IK_Hand_L"].location = Vector((0.0, 0.0, 0.0))
        ik["IK_Hand_R"].parent = handle_r
        ik["IK_Hand_R"].location = Vector((0.0, 0.0, 0.0))

        # Yoke pivot rotates around X: positive X tilts forward (-Y) arm DOWN, negative X lifts forward (-Y) arm UP!
        # Let's verify: local point (0, -0.45, 0) rotated by +theta around X -> y' = -0.45*cos(t), z' = -0.45*sin(t)
        # So +28 deg puts handle at Z = 1.30 - 0.211 = 1.089m (ear/shoulder level); -26 deg puts handle at Z = 1.30 + 0.197 = 1.497m (overhead soft lockout!)
        keyframe_obj_rot(yoke_pivot, 1,  (28.0, 0.0, 0.0))
        keyframe_obj_rot(yoke_pivot, 13, (1.0,  0.0, 0.0))
        keyframe_obj_rot(yoke_pivot, 25, (-26.0, 0.0, 0.0))
        keyframe_obj_rot(yoke_pivot, 37, (1.0,  0.0, 0.0))
        keyframe_obj_rot(yoke_pivot, 49, (28.0, 0.0, 0.0))

        # Elbows angled ~25 deg forward of torso plane, tracking smoothly upward
        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.56, -0.30, 0.72))
            keyframe_obj_loc(p, 13, (sx * 0.54, -0.26, 0.92))
            keyframe_obj_loc(p, 25, (sx * 0.46, -0.20, 1.18))
            keyframe_obj_loc(p, 37, (sx * 0.54, -0.26, 0.92))
            keyframe_obj_loc(p, 49, (sx * 0.56, -0.30, 0.72))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.85), (25, 2.50), (37, 1.80), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.78, -2.20, 1.56), (0.0, 0.06, 0.90), lens=45.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["seated-machine-shoulder-press"]}

    def build_seated_dumbbell_shoulder_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.48)

        build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=80.0)

        arm.location = Vector((0.0, 0.04, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Back firmly anchored against 80-deg high-incline bench
        set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-4, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-3, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.22, foot_y=-0.46)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("DB_Press_L", scale=0.92)
        db_r = build_hex_dumbbell("DB_Press_R", scale=0.92)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, 0.025), local_rot_deg=(0, 0, -14))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.025), local_rot_deg=(0, 0, 14))

        # Scapular-plane overhead press arc: ear level -> smooth inward convergence overhead (no clanking)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.34, -0.02, 1.10))
            keyframe_obj_loc(h, 13, (sx * 0.31, -0.01, 1.32))
            keyframe_obj_loc(h, 25, (sx * 0.22,  0.02, 1.50))
            keyframe_obj_loc(h, 37, (sx * 0.31, -0.01, 1.32))
            keyframe_obj_loc(h, 49, (sx * 0.34, -0.02, 1.10))

            # Elbows ~30 deg forward in scapular plane
            keyframe_obj_loc(p, 1,  (sx * 0.56, -0.30, 0.72))
            keyframe_obj_loc(p, 13, (sx * 0.54, -0.25, 0.95))
            keyframe_obj_loc(p, 25, (sx * 0.44, -0.18, 1.22))
            keyframe_obj_loc(p, 37, (sx * 0.54, -0.25, 0.95))
            keyframe_obj_loc(p, 49, (sx * 0.56, -0.30, 0.72))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.85), (25, 2.50), (37, 1.80), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.68, -2.18, 1.52), (0.0, 0.02, 0.88), lens=45.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["seated-dumbbell-shoulder-press"]}

    def build_arnold_dumbbell_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest"),
        )
        _tune_secondary_glow(mat, 0.50)

        build_incline_bench(location=(0.0, 0.0, 0.0), backrest_deg=80.0)

        arm.location = Vector((0.0, 0.04, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-4, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-3, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.21, foot_y=-0.46)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("DB_Arnold_L", scale=0.88)
        db_r = build_hex_dumbbell("DB_Arnold_R", scale=0.88)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, 0.024), local_rot_deg=(0, 0, 0))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.024), local_rot_deg=(0, 0, 0))

        # Classic Arnold Press:
        # F1: Dumbbells directly in front of upper chest/chin (supinated, palms facing torso), elbows forward/down
        # F13: Opening elbows laterally + rotating palms outward through neutral (90 deg twist)
        # F25: Pressed smoothly overhead with palms facing forward (full 180 deg external rotation)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.17, -0.25, 1.02))
            keyframe_obj_loc(h, 13, (sx * 0.34, -0.10, 1.26))
            keyframe_obj_loc(h, 25, (sx * 0.22,  0.02, 1.50))
            keyframe_obj_loc(h, 37, (sx * 0.34, -0.10, 1.26))
            keyframe_obj_loc(h, 49, (sx * 0.17, -0.25, 1.02))

            # Smooth 180-deg continuous outward twist of dumbbells (left rotates -Z, right rotates +Z)
            keyframe_obj_rot(h, 1,  (0.0, 0.0, sx * 12.0))
            keyframe_obj_rot(h, 13, (0.0, 0.0, sx * -82.0))
            keyframe_obj_rot(h, 25, (0.0, 0.0, sx * -168.0))
            keyframe_obj_rot(h, 37, (0.0, 0.0, sx * -82.0))
            keyframe_obj_rot(h, 49, (0.0, 0.0, sx * 12.0))

            # Subtle wrist pronation/supination on hand bones matching the twist
            hb = f"hand_{side.lower()}"
            keyframe_pose_bone_rot(arm, hb, 1,  (0.0, sx * 55.0, 0.0))
            keyframe_pose_bone_rot(arm, hb, 13, (0.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, hb, 25, (0.0, sx * -45.0, 0.0))
            keyframe_pose_bone_rot(arm, hb, 37, (0.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, hb, 49, (0.0, sx * 55.0, 0.0))

            # Elbows sweep from forward/in front of ribs -> out wide -> overhead scapular plane
            keyframe_obj_loc(p, 1,  (sx * 0.24, -0.44, 0.68))
            keyframe_obj_loc(p, 13, (sx * 0.58, -0.22, 0.90))
            keyframe_obj_loc(p, 25, (sx * 0.44, -0.18, 1.22))
            keyframe_obj_loc(p, 37, (sx * 0.58, -0.22, 0.90))
            keyframe_obj_loc(p, 49, (sx * 0.24, -0.44, 0.68))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.90), (25, 2.50), (37, 1.85), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.56, -2.24, 1.50), (0.0, 0.00, 0.88), lens=45.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["arnold-dumbbell-press"]}

    def build_dumbbell_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        # Tall standing posture with subtle ~5 deg forward torso lean
        set_pose_bone_rot(arm, "pelvis", (3, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-5, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.16, foot_y_l=-0.02, foot_y_r=0.02)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("DB_Lat_L", scale=0.80)
        db_r = build_hex_dumbbell("DB_Lat_R", scale=0.80)
        # Neutral grip: handle oriented along Y axis at sides, staying aligned perpendicular to abducted arm
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.01, 0.0, -0.01), local_rot_deg=(0, 0, 90))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(-0.01, 0.0, -0.01), local_rot_deg=(0, 0, 90))

        # Shoulders sit around (±0.208, -0.06, 1.425). Arm length 0.534m -> soft 155-160 deg bend (reach ~0.49m)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.27, -0.10, 0.94))
            keyframe_obj_loc(h, 13, (sx * 0.53, -0.18, 1.15))
            keyframe_obj_loc(h, 25, (sx * 0.66, -0.24, 1.41))
            keyframe_obj_loc(h, 37, (sx * 0.53, -0.18, 1.15))
            keyframe_obj_loc(h, 49, (sx * 0.27, -0.10, 0.94))

            # Subtle scapular-plane orientation of dumbbell handle as arm sweeps out & 25 deg forward
            keyframe_obj_rot(h, 1,  (0.0, 0.0, 0.0))
            keyframe_obj_rot(h, 13, (0.0, 0.0, sx * -14.0))
            keyframe_obj_rot(h, 25, (0.0, 0.0, sx * -22.0))
            keyframe_obj_rot(h, 37, (0.0, 0.0, sx * -14.0))
            keyframe_obj_rot(h, 49, (0.0, 0.0, 0.0))

            # Lead with elbows: elbows stay slightly behind & level/higher than wrists
            keyframe_obj_loc(p, 1,  (sx * 0.42, 0.22, 1.16))
            keyframe_obj_loc(p, 13, (sx * 0.56, 0.20, 1.32))
            keyframe_obj_loc(p, 25, (sx * 0.50, 0.28, 1.50))
            keyframe_obj_loc(p, 37, (sx * 0.56, 0.20, 1.32))
            keyframe_obj_loc(p, 49, (sx * 0.42, 0.22, 1.16))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.65), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # Wide enough framing to keep full wingspan of both dumbbells inside square frame!
        setup_camera((1.50, -2.52, 1.52), (0.0, -0.06, 0.98), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["dumbbell-lateral-raise"]}

    def build_cable_single_arm_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "upper_traps", "obliques"),
        )
        _tune_secondary_glow(mat, 0.34)

        # Cable column on athlete's left (+X), pulley at wrist/hip height (Z=0.78), slightly forward (Y=-0.20) so cable clears torso cleanly!
        _, pulley_anchor, stab_anchor = build_single_cable_column(location=(0.68, -0.20, 0.0), pulley_z=0.78)

        # Athlete stands tall facing -Y, shifted slightly back (+Y) so cable line runs smoothly across front of upper thighs
        arm.location = Vector((0.0, 0.06, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.18, foot_y_l=0.04, foot_y_r=0.06)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.92)

        # Inside (left) hand lightly grips cable column upright stability handle
        ik["IK_Hand_L"].location = stab_anchor.location.copy()
        ik["Pole_Elbow_L"].location = Vector((0.46, 0.25, 1.16))

        # Outside (right, -X) hand holds single D-handle with dynamic taut steel cable
        build_d_handle(ik["IK_Hand_R"], pulley_anchor)

        # Right shoulder at (-0.208, +0.03, 1.425). Start: arm crosses front of upper thighs; Peak: swept out to right at shoulder height
        h_r = ik["IK_Hand_R"]
        p_r = ik["Pole_Elbow_R"]

        keyframe_obj_loc(h_r, 1,  (0.05,  -0.21, 0.89))
        keyframe_obj_loc(h_r, 13, (-0.36, -0.22, 1.06))
        keyframe_obj_loc(h_r, 25, (-0.66, -0.18, 1.41))
        keyframe_obj_loc(h_r, 37, (-0.36, -0.22, 1.06))
        keyframe_obj_loc(h_r, 49, (0.05,  -0.21, 0.89))

        # Rotate D-handle slightly so stirrup points smoothly toward pulley across the whole arc
        keyframe_obj_rot(h_r, 1,  (0.0, -10.0, 0.0))
        keyframe_obj_rot(h_r, 13, (0.0, 12.0,  0.0))
        keyframe_obj_rot(h_r, 25, (0.0, 32.0,  0.0))
        keyframe_obj_rot(h_r, 37, (0.0, 12.0,  0.0))
        keyframe_obj_rot(h_r, 49, (0.0, -10.0, 0.0))

        keyframe_obj_loc(p_r, 1,  (-0.24, 0.14, 1.12))
        keyframe_obj_loc(p_r, 13, (-0.46, 0.24, 1.24))
        keyframe_obj_loc(p_r, 25, (-0.48, 0.34, 1.50))
        keyframe_obj_loc(p_r, 37, (-0.46, 0.24, 1.24))
        keyframe_obj_loc(p_r, 49, (-0.24, 0.14, 1.12))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.65), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # Front 3/4 from slightly -X so cable column sits on viewer's left, taut cable crosses cleanly, and right arm sweeps out toward foreground!
        setup_camera((-1.10, -2.72, 1.48), (0.00, -0.06, 0.98), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["cable-single-arm-lateral-raise"]}

    def build_machine_lateral_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt",),
            secondary_muscles=("front_delt", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        _, pivots, hand_anchors, elbow_anchors = build_lateral_raise_machine_prop(location=(0.0, 0.0, 0.0))

        arm.location = Vector((0.0, 0.02, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "spine_01", (-1, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (2, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.19, foot_y=-0.46)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.85)
        set_finger_grip(arm, "r", 0.85)

        # Parent both hands & elbow poles directly to the rotating padded lever arms!
        for side in ("L", "R"):
            ik[f"IK_Hand_{side}"].parent = hand_anchors[side]
            ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))
            ik[f"Pole_Elbow_{side}"].parent = elbow_anchors[side]
            ik[f"Pole_Elbow_{side}"].location = Vector((0.0, 0.0, 0.0))

        # Rotate lever arms outward around local Y:
        # For +X (Left), a -Y rotation lifts local -Z arm outward toward +X! Let's check:
        # Rotating vector (0, 0, -1) around +Y by theta gives (-sin(theta), 0, -cos(theta)).
        # So for LEFT (+X): theta = -70 deg => (-sin(-70), 0, -cos(-70)) = (+0.94, 0, -0.34) -> lifts outward to +X!
        # Wait: let's verify! R_y(t) * (0,0,z) = (z*sin(t), 0, z*cos(t)). With z = -0.265:
        # x' = -0.265 * sin(t). For x' > 0 (+X, Left), sin(t) < 0 => t < 0 (e.g., t = -72 deg)!
        # For RIGHT (-X), x' < 0 => sin(t) > 0 => t > 0 (e.g., t = +72 deg)!
        for side, sign in (("L", -1.0), ("R", 1.0)):
            piv = pivots[side]
            keyframe_obj_rot(piv, 1,  (0.0, sign * 8.0,  0.0))
            keyframe_obj_rot(piv, 13, (0.0, sign * 44.0, 0.0))
            keyframe_obj_rot(piv, 25, (0.0, sign * 78.0, 0.0))
            keyframe_obj_rot(piv, 37, (0.0, sign * 44.0, 0.0))
            keyframe_obj_rot(piv, 49, (0.0, sign * 8.0,  0.0))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.65), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        setup_camera((1.42, -2.42, 1.54), (0.0, 0.02, 0.90), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["machine-lateral-raise"]}

    def build_dumbbell_front_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt",),
            secondary_muscles=("side_delt", "upper_chest", "abs"),
        )
        _tune_secondary_glow(mat, 0.28)

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))

        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("DB_Front_L", scale=0.80)
        db_r = build_hex_dumbbell("DB_Front_R", scale=0.80)
        # Overhand grip (palms down/toward thighs -> handle runs along X axis!)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, -0.01, -0.01), local_rot_deg=(0, 0, 0))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, -0.01, -0.01), local_rot_deg=(0, 0, 0))

        # Seamless alternating 48-frame loop:
        # F1: Both at front thighs | F13: Left arm raised to horizontal (front camera hero!) | F25: Both down | F37: Right arm raised | F49: Both down
        h_l, p_l = ik["IK_Hand_L"], ik["Pole_Elbow_L"]
        h_r, p_r = ik["IK_Hand_R"], ik["Pole_Elbow_R"]

        # Left arm (+X) raises on first half (F1 -> F13 peak -> F25 down), rests F25..F49
        keyframe_obj_loc(h_l, 1,  (0.18, -0.20, 0.95))
        keyframe_obj_loc(h_l, 13, (0.19, -0.54, 1.43))
        keyframe_obj_loc(h_l, 25, (0.18, -0.20, 0.95))
        keyframe_obj_loc(h_l, 37, (0.18, -0.20, 0.95))
        keyframe_obj_loc(h_l, 49, (0.18, -0.20, 0.95))

        keyframe_obj_loc(p_l, 1,  (0.32, 0.16, 1.16))
        keyframe_obj_loc(p_l, 13, (0.28, -0.26, 1.24))
        keyframe_obj_loc(p_l, 25, (0.32, 0.16, 1.16))
        keyframe_obj_loc(p_l, 37, (0.32, 0.16, 1.16))
        keyframe_obj_loc(p_l, 49, (0.32, 0.16, 1.16))

        # Right arm (-X) rests F1..F25, raises on second half (F25 -> F37 peak -> F49 down)
        keyframe_obj_loc(h_r, 1,  (-0.18, -0.20, 0.95))
        keyframe_obj_loc(h_r, 13, (-0.18, -0.20, 0.95))
        keyframe_obj_loc(h_r, 25, (-0.18, -0.20, 0.95))
        keyframe_obj_loc(h_r, 37, (-0.19, -0.54, 1.43))
        keyframe_obj_loc(h_r, 49, (-0.18, -0.20, 0.95))

        keyframe_obj_loc(p_r, 1,  (-0.32, 0.16, 1.16))
        keyframe_obj_loc(p_r, 13, (-0.32, 0.16, 1.16))
        keyframe_obj_loc(p_r, 25, (-0.32, 0.16, 1.16))
        keyframe_obj_loc(p_r, 37, (-0.28, -0.26, 1.24))
        keyframe_obj_loc(p_r, 49, (-0.32, 0.16, 1.16))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 2.65), (25, 1.40), (37, 2.65), (49, 1.30)])
        smooth_all_actions()

        # Side-3/4 front-left (+X, -Y) showing crisp horizontal 90-deg forward arm extension without foreshortening!
        setup_camera((2.32, -1.25, 1.42), (0.0, -0.18, 0.98), lens=46.0)
        return scene, {"start_frame": 1, "hero_frame": 13, "label": EXERCISE_LABELS["dumbbell-front-raise"]}

    def build_reverse_pec_deck_fly(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt",),
            secondary_muscles=("mid_back_rhomboids", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        _, pivots, hand_anchors = build_reverse_pec_deck(location=(0.0, 0.0, 0.0))

        # Seated facing chest pad (-Y), sternum pressing flush against pad at Y=-0.15
        arm.location = Vector((0.0, -0.02, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "spine_01", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-3, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.22, foot_y=-0.38, knee_y=-0.85, knee_z=0.52)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Lock hands directly to the rotating machine handles!
        for side in ("L", "R"):
            ik[f"IK_Hand_{side}"].parent = hand_anchors[side]
            ik[f"IK_Hand_{side}"].location = Vector((0.0, 0.0, 0.0))

        # Rotate overhead fly arms around Z:
        # Local arm points along -Y. Rotating (0, -R, 0) around +Z by theta gives (+R*sin(theta), -R*cos(theta), 0).
        # So for LEFT (+X): +6 deg (forward) -> +82 deg (wide horizontal sweep to torso plane!)
        # For RIGHT (-X): -6 deg (forward) -> -82 deg!
        for side, sx in (("L", 1.0), ("R", -1.0)):
            piv = pivots[side]
            keyframe_obj_rot(piv, 1,  (0.0, 0.0, sx * 6.0))
            keyframe_obj_rot(piv, 13, (0.0, 0.0, sx * 46.0))
            keyframe_obj_rot(piv, 25, (0.0, 0.0, sx * 82.0))
            keyframe_obj_rot(piv, 37, (0.0, 0.0, sx * 46.0))
            keyframe_obj_rot(piv, 49, (0.0, 0.0, sx * 6.0))

            # Elbows stay elevated cleanly at shoulder plane, sweeping smoothly out & back!
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.56, -0.26, 0.96))
            keyframe_obj_loc(p, 13, (sx * 0.72, -0.05, 1.00))
            keyframe_obj_loc(p, 25, (sx * 0.65,  0.28, 1.03))
            keyframe_obj_loc(p, 37, (sx * 0.72, -0.05, 1.00))
            keyframe_obj_loc(p, 49, (sx * 0.56, -0.26, 0.96))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.65), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # 3/4 rear elevated hero angle showcasing glowing rear delts + rhomboids + wide horizontal sweep + machine tower!
        setup_camera((-1.80, 1.78, 1.62), (0.0, -0.18, 0.96), lens=42.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["reverse-pec-deck-fly"]}

    def build_bent_over_dumbbell_rear_delt_fly(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt",),
            secondary_muscles=("mid_back_rhomboids", "lower_back"),
        )
        _tune_secondary_glow(mat, 0.34)

        # Solid 58-deg athletic hip hinge, soft knees, flat neutral spine
        arm.location = Vector((0.0, 0.16, -0.06))
        set_pose_bone_rot(arm, "pelvis", (52, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (3, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (3, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (2, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-20, 0, 0))
        bpy.context.view_layer.update()

        ik = setup_limb_ik(arm, joints)

        # Feet hip-width directly under center of mass, knees tracking cleanly over toes
        ik["IK_Foot_L"].location = Vector((0.18, -0.04, 0.074))
        ik["IK_Foot_R"].location = Vector((-0.18, -0.04, 0.074))
        ik["Pole_Knee_L"].location = Vector((0.30, -0.68, 0.46))
        ik["Pole_Knee_R"].location = Vector((-0.30, -0.68, 0.46))
        set_pole_angle(arm, "calf_l", -90.0)
        set_pole_angle(arm, "calf_r", -90.0)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("DB_RearDelt_L", scale=0.80)
        db_r = build_hex_dumbbell("DB_RearDelt_R", scale=0.80)
        # Offset into palm center along local -Z; rotate IK_Hand around Y as arm sweeps so dumbbell stays locked inside palm!
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 0, 90))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.045), local_rot_deg=(0, 0, 90))

        # Hinged shoulders sit at (±0.208, -0.24, 1.15). Arm length 0.534m -> soft 150-155 deg bend (~0.49m reach)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.16, -0.28, 0.67))
            keyframe_obj_loc(h, 13, (sx * 0.50, -0.25, 0.86))
            keyframe_obj_loc(h, 25, (sx * 0.67, -0.19, 1.16))
            keyframe_obj_loc(h, 37, (sx * 0.50, -0.25, 0.86))
            keyframe_obj_loc(h, 49, (sx * 0.16, -0.28, 0.67))

            # Track local -Z along forearm into palm center throughout sweep!
            keyframe_obj_rot(h, 1,  (0.0, 0.0, 0.0))
            keyframe_obj_rot(h, 13, (0.0, sx * -46.0, 0.0))
            keyframe_obj_rot(h, 25, (0.0, sx * -86.0, 0.0))
            keyframe_obj_rot(h, 37, (0.0, sx * -46.0, 0.0))
            keyframe_obj_rot(h, 49, (0.0, 0.0, 0.0))

            # Natural rear-delt wing sweep: elbows bow gently backward toward hips (+Y) without chicken-winging up!
            keyframe_obj_loc(p, 1,  (sx * 0.36, -0.14, 0.90))
            keyframe_obj_loc(p, 13, (sx * 0.54,  0.08, 1.04))
            keyframe_obj_loc(p, 25, (sx * 0.48,  0.34, 1.18))
            keyframe_obj_loc(p, 37, (sx * 0.54,  0.08, 1.04))
            keyframe_obj_loc(p, 49, (sx * 0.36, -0.14, 0.90))

        keyframe_muscle_pulse(mat, [(1, 1.35), (13, 2.00), (25, 2.75), (37, 1.95), (49, 1.35)])
        smooth_all_actions()

        # Elevated 3/4 front-side camera (~38 deg azimuth, ~34 deg elevation): shows wide ±X wing sweep, flat-back hip hinge, AND glowing cyan rear delts!
        setup_camera((1.48, -1.92, 2.12), (0.0, -0.16, 0.88), lens=44.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["bent-over-dumbbell-rear-delt-fly"]}

    def build_smith_machine_overhead_press(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("front_delt", "side_delt"),
            secondary_muscles=("triceps", "upper_chest", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.48)

        # 80-deg high-incline bench centered inside commercial Smith machine
        build_incline_bench(location=(0.0, 0.04, 0.0), backrest_deg=80.0)
        _, bar_ctrl = build_smith_machine(location=(0.0, 0.0, 0.0), bar_y=-0.12)

        arm.location = Vector((0.0, 0.08, -0.40))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "spine_01", (-3, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (-4, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (-3, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

        _setup_seated_legs(arm, ik, foot_x=0.22, foot_y=-0.42)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Lock hands directly onto the Olympic Smith bar (~1.3x shoulder width = ±0.34m)
        ik["IK_Hand_L"].parent = bar_ctrl
        ik["IK_Hand_L"].location = Vector((0.34, 0.0, 0.0))
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((-0.34, 0.0, 0.0))

        # Strictly vertical bar path along fixed guide rails:
        # F1: Chin/clavicle level (Z=1.10) -> F25: Overhead soft lockout (Z=1.50) -> F49: Chin/clavicle level
        keyframe_obj_loc(bar_ctrl, 1,  (0.0, -0.12, 1.10))
        keyframe_obj_loc(bar_ctrl, 13, (0.0, -0.12, 1.31))
        keyframe_obj_loc(bar_ctrl, 25, (0.0, -0.12, 1.50))
        keyframe_obj_loc(bar_ctrl, 37, (0.0, -0.12, 1.31))
        keyframe_obj_loc(bar_ctrl, 49, (0.0, -0.12, 1.10))

        # Elbows stacked cleanly beneath bar keeping forearms vertical
        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.44, -0.34, 0.68))
            keyframe_obj_loc(p, 13, (sx * 0.44, -0.32, 0.92))
            keyframe_obj_loc(p, 25, (sx * 0.42, -0.26, 1.24))
            keyframe_obj_loc(p, 37, (sx * 0.44, -0.32, 0.92))
            keyframe_obj_loc(p, 49, (sx * 0.44, -0.34, 0.68))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.85), (25, 2.50), (37, 1.80), (49, 1.30)])
        smooth_all_actions()

        # Slightly wider 3/4 front-right camera framing full Smith rails, bumper plates, bench, and vertical bar travel
        setup_camera((2.04, -2.46, 1.56), (0.0, 0.04, 0.98), lens=42.0)
        return scene, {"start_frame": 1, "hero_frame": 25, "label": EXERCISE_LABELS["smith-machine-overhead-press"]}

    EXERCISE_BUILDERS = {
        "seated-machine-shoulder-press": build_seated_machine_shoulder_press,
        "seated-dumbbell-shoulder-press": build_seated_dumbbell_shoulder_press,
        "arnold-dumbbell-press": build_arnold_dumbbell_press,
        "dumbbell-lateral-raise": build_dumbbell_lateral_raise,
        "cable-single-arm-lateral-raise": build_cable_single_arm_lateral_raise,
        "machine-lateral-raise": build_machine_lateral_raise,
        "dumbbell-front-raise": build_dumbbell_front_raise,
        "reverse-pec-deck-fly": build_reverse_pec_deck_fly,
        "bent-over-dumbbell-rear-delt-fly": build_bent_over_dumbbell_rear_delt_fly,
        "smith-machine-overhead-press": build_smith_machine_overhead_press,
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


def build_qa_sheet(entries, output_path, title, subtitle, panel_size=320):
    """Build a crisp 2-exercises-per-row (4 panels/row) Obsidian-styled labeled QA sheet."""
    from PIL import Image, ImageDraw

    cols_ex = 2
    rows_ex = math.ceil(len(entries) / cols_ex)
    pad = 18
    gap_pair = 8
    card_pad = 10
    card_title_h = 34
    card_footer_h = 24
    header_h = 74

    card_w = card_pad * 2 + panel_size * 2 + gap_pair
    card_h = card_title_h + panel_size + card_footer_h + card_pad

    total_w = pad + cols_ex * (card_w + pad)
    total_h = header_h + rows_ex * (card_h + pad) + pad

    canvas = Image.new("RGB", (total_w, total_h), (7, 9, 13))
    draw = ImageDraw.Draw(canvas)

    f_header = _load_font(24, bold=True)
    f_sub = _load_font(13, bold=False)
    f_card = _load_font(15, bold=True)
    f_badge = _load_font(12, bold=True)

    draw.rectangle([pad, 18, pad + 5, 54], fill=(0, 229, 255))
    draw.text((pad + 16, 16), title, fill=(242, 246, 255), font=f_header)
    draw.text((pad + 16, 44), subtitle, fill=(130, 148, 175), font=f_sub)

    for idx, entry in enumerate(entries):
        row = idx // cols_ex
        col = idx % cols_ex
        cx = pad + col * (card_w + pad)
        cy = header_h + row * (card_h + pad)

        draw.rounded_rectangle(
            [cx, cy, cx + card_w, cy + card_h],
            radius=10,
            fill=(14, 18, 26),
            outline=(36, 46, 64),
            width=1,
        )
        draw.text((cx + card_pad, cy + 9), f"{idx + 1:02d}. {entry['label']}", fill=(240, 245, 255), font=f_card)
        draw.text((cx + card_w - card_pad, cy + 11), entry["id"], fill=(110, 128, 155), font=f_badge, anchor="ra")

        for p_idx, (img_path, tag) in enumerate(((entry["start_img"], f"START (F{entry['start_frame']:02d})"), (entry["peak_img"], f"PEAK (F{entry['hero_frame']:02d})"))):
            px = cx + card_pad + p_idx * (panel_size + gap_pair)
            py = cy + card_title_h
            img = Image.open(img_path).convert("RGB").resize((panel_size, panel_size), Image.Resampling.LANCZOS)
            canvas.paste(img, (px, py))
            draw.rectangle([px, py, px + panel_size - 1, py + panel_size - 1], outline=(38, 48, 66), width=1)
            tag_color = (0, 229, 255) if p_idx == 1 else (160, 178, 204)
            draw.text((px + 4, py + panel_size + 5), tag, fill=tag_color, font=f_badge)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas.save(output_path, "PNG")
    print(f"SAVED_QA_SHEET {output_path} ({total_w}x{total_h})")


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ffprobe_verify(mp4_path):
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name,pix_fmt,nb_frames,r_frame_rate,duration",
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
    return width, height, duration_ms


def run_preflight(selected_ids):
    os.makedirs(WORK_ROOT, exist_ok=True)
    meta_path = os.path.join(WORK_ROOT, "preflight_meta.json")
    meta_map = json.load(open(meta_path)) if os.path.exists(meta_path) else {}

    for ex_id in selected_ids:
        t0 = time.time()
        scene, meta = EXERCISE_BUILDERS[ex_id](res=320, samples=8, frame_end=48)
        ex_dir = os.path.join(WORK_ROOT, "preflight", ex_id)
        os.makedirs(ex_dir, exist_ok=True)

        start_img = os.path.join(ex_dir, "start.png")
        peak_img = os.path.join(ex_dir, "peak.png")
        for fnum, dst in ((meta["start_frame"], start_img), (meta["hero_frame"], peak_img)):
            scene.frame_set(fnum)
            scene.render.filepath = dst
            bpy.ops.render.render(write_still=True)

        meta_map[ex_id] = {
            "id": ex_id,
            "label": meta["label"],
            "start_frame": meta["start_frame"],
            "hero_frame": meta["hero_frame"],
            "start_img": start_img,
            "peak_img": peak_img,
        }
        print(f"PREFLIGHT_OK {ex_id}: {time.time() - t0:.2f}s", flush=True)

    with open(meta_path, "w") as f:
        json.dump(meta_map, f, indent=2)


def run_full_render(selected_ids):
    os.makedirs(EXERCISES_OUT_DIR, exist_ok=True)
    os.makedirs(WORK_ROOT, exist_ok=True)
    meta_path = os.path.join(WORK_ROOT, "full_meta.json")
    meta_map = json.load(open(meta_path)) if os.path.exists(meta_path) else {}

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

        # Save persistent copies of start & peak frames for final QA sheet + WebP thumbnail via system python3
        qa_dir = os.path.join(WORK_ROOT, "qa_frames", ex_id)
        os.makedirs(qa_dir, exist_ok=True)
        start_src = os.path.join(seq_dir, f"frame_{meta['start_frame']:04d}.png")
        peak_src = os.path.join(seq_dir, f"frame_{meta['hero_frame']:04d}.png")
        start_dst = os.path.join(qa_dir, "start.png")
        peak_dst = os.path.join(qa_dir, "peak.png")
        shutil.copy2(start_src, start_dst)
        shutil.copy2(peak_src, peak_dst)

        thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
        subprocess.run(
            [
                "python3", "-c",
                f"from PIL import Image; Image.open({peak_dst!r}).convert('RGB').save({thumb_path!r}, 'WEBP', quality=82)",
            ],
            check=True,
        )

        # Clean up intermediate 48 PNGs to save /tmp space
        shutil.rmtree(seq_dir)

        meta_map[ex_id] = {
            "id": ex_id,
            "label": meta["label"],
            "start_frame": meta["start_frame"],
            "hero_frame": meta["hero_frame"],
            "start_img": start_dst,
            "peak_img": peak_dst,
        }
        with open(meta_path, "w") as f:
            json.dump(meta_map, f, indent=2)

        print(
            f"RENDER_DONE {ex_id}: render={dt_render:.1f}s mp4={os.path.getsize(mp4_path)}B thumb={os.path.getsize(thumb_path)}B",
            flush=True,
        )


def finalize_outputs(mode):
    if mode == "preflight-sheet":
        meta_map = json.load(open(os.path.join(WORK_ROOT, "preflight_meta.json")))
        entries = [meta_map[eid] for eid in SHOULDER_EXERCISE_IDS if eid in meta_map]
        build_qa_sheet(
            entries,
            PREFLIGHT_SHEET_PATH,
            "OBSIDIAN FIT  •  SHOULDERS SLICE PRE-FLIGHT QA",
            "320x320 @ 8 Samples  |  Start + Peak Contraction Keyframes  |  10 Exercises",
            panel_size=320,
        )
        return

    if mode == "finalize":
        meta_path = os.path.join(WORK_ROOT, "full_meta.json")
        meta_map = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
        entries = []
        for eid in SHOULDER_EXERCISE_IDS:
            qa_dir = os.path.join(WORK_ROOT, "qa_frames", eid)
            if eid in meta_map and os.path.exists(meta_map[eid]["start_img"]) and os.path.exists(meta_map[eid]["peak_img"]):
                entries.append(meta_map[eid])
            else:
                entries.append(
                    {
                        "id": eid,
                        "label": EXERCISE_LABELS[eid],
                        "start_frame": 1,
                        "hero_frame": 13 if eid == "dumbbell-front-raise" else 25,
                        "start_img": os.path.join(qa_dir, "start.png"),
                        "peak_img": os.path.join(qa_dir, "peak.png"),
                    }
                )
        build_qa_sheet(
            entries,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  SHOULDERS SLICE FINAL QA SHEET",
            "640x640 @ 16 Samples Cycles + OIDN  |  48 Frames @ 24 FPS (2.00s Loop)  |  10 Exercises",
            panel_size=360,
        )

        manifest = []
        for ex_id in SHOULDER_EXERCISE_IDS:
            mp4_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}.mp4")
            thumb_path = os.path.join(EXERCISES_OUT_DIR, f"{ex_id}_thumb.webp")
            w, h, dur_ms = _ffprobe_verify(mp4_path)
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
        print(f"MANIFEST_WRITTEN {MANIFEST_PATH} ({len(manifest)} exercises verified via ffprobe)")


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
    selected = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else list(SHOULDER_EXERCISE_IDS)
    for ex_id in selected:
        if ex_id not in SHOULDER_EXERCISE_IDS:
            raise SystemExit(f"Unknown shoulder exercise id: {ex_id}")

    if args.mode == "preflight":
        run_preflight(selected)
    elif args.mode == "render":
        run_full_render(selected)
    else:
        finalize_outputs(args.mode)


if __name__ == "__main__":
    main()
