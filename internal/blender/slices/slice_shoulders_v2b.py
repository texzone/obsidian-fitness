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
MANIFEST_PATH = os.path.join(SLICES_DIR, "shoulders_v2b_manifest.json")
QA_SHEET_PATH = os.path.join(MEDIA_QA_DIR, "sheet_shoulders_v2b.png")
PREFLIGHT_SHEET_PATH = "/tmp/preflight_shoulders_v2b.png"
BLENDER_BIN = "/tmp/blender-4.2.23-linux-x64/blender"

EXERCISE_IDS = [
    "cable-upright-row",
    "ez-bar-upright-row",
    "chest-supported-incline-rear-delt-fly",
    "single-arm-cable-rear-delt-fly",
    "high-cable-rear-delt-fly",
    "cable-y-raise",
    "dumbbell-upright-row",
    "cable-shrug",
]

EXERCISE_LABELS = {
    "cable-upright-row": "WIDE-GRIP CABLE UPRIGHT ROW",
    "ez-bar-upright-row": "WIDE-GRIP EZ-BAR UPRIGHT ROW",
    "chest-supported-incline-rear-delt-fly": "CHEST-SUPPORTED INCLINE REAR DELT FLY",
    "single-arm-cable-rear-delt-fly": "SINGLE-ARM CABLE REAR DELT FLY",
    "high-cable-rear-delt-fly": "HIGH-PULLEY CABLE REVERSE FLY",
    "cable-y-raise": "STANDING CABLE Y-RAISE",
    "dumbbell-upright-row": "DUMBBELL UPRIGHT ROW",
    "cable-shrug": "STANDING CABLE SHRUG",
}


def _in_blender():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


if _in_blender():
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

    def _tune_secondary_glow(mat, value=0.40):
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
        ik["Pole_Knee_L"].location = Vector((foot_x + 0.02, knee_y, knee_z))
        ik["Pole_Knee_R"].location = Vector((-(foot_x + 0.02), knee_y, knee_z))
        set_pole_angle(arm, "calf_l", -90.0)
        set_pole_angle(arm, "calf_r", -90.0)

    def _add_weight_stack(root, prefix, x, y, z_base=0.14, n_plates=12, pin_idx=5, rot_z=0.0):
        mats = get_gym_materials()
        stack_root = bpy.data.objects.new(f"{prefix}_StackRoot", None)
        stack_root.location = Vector((x, y, 0.0))
        stack_root.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
        bpy.context.scene.collection.objects.link(stack_root)
        stack_root.parent = root

        for sx in (-1, 1):
            _add_beveled_box(
                f"{prefix}_Post_{sx}",
                (sx * 0.23, 0.0, 1.08),
                (0.068, 0.068, 2.10),
                mats["steel"],
                bevel_width=0.007,
                parent=stack_root,
            )
            _add_cyl(
                f"{prefix}_Rod_{sx}",
                (sx * 0.10, 0.0, 1.02),
                0.010,
                1.92,
                mats["chrome"],
                verts=16,
                bevel_width=0.001,
                parent=stack_root,
            )
        _add_beveled_box(
            f"{prefix}_Header",
            (0.0, 0.0, 2.14),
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
            (0.0, 0.065, z_base + pin_idx * 0.054),
            0.011,
            0.045,
            mats["accent"],
            verts=16,
            rot=(math.pi / 2, 0, 0),
            bevel_width=0.002,
            parent=stack_root,
        )
        return stack_root

    def build_low_cable_tower(location=(0.0, -0.96, 0.0)):
        """Commercial single cable tower facing +Y (toward athlete) with low swivel pulley at Z=0.18m."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("LowCableTowerRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        _add_beveled_box("LCT_Base", (0.0, -0.04, 0.030), (0.64, 0.56, 0.060), mats["steel"], bevel_width=0.008, parent=root)
        _add_weight_stack(root, "LCT", 0.0, -0.10, pin_idx=5)

        _add_beveled_box("LCT_SlideCol", (0.0, 0.12, 1.08), (0.062, 0.062, 2.08), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("LCT_SlideRail", (0.0, 0.16, 1.06), 0.014, 1.96, mats["chrome"], verts=20, bevel_width=0.001, parent=root)
        _add_beveled_box("LCT_TopTie", (0.0, 0.02, 2.14), (0.078, 0.30, 0.072), mats["steel"], bevel_width=0.006, parent=root)

        pulley_z = 0.18
        _add_beveled_box("LCT_Carriage", (0.0, 0.16, pulley_z), (0.095, 0.11, 0.13), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("LCT_CarriagePin", (0.058, 0.16, pulley_z), 0.011, 0.040, mats["accent"], verts=16, rot=(0, math.pi / 2, 0), parent=root)
        _add_cyl("LCT_PulleyWheel", (0.0, 0.24, pulley_z), 0.048, 0.020, mats["chrome"], verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

        pulley_anchor = create_empty(
            "LCT_PulleyAnchor",
            (location[0], location[1] + 0.26, location[2] + pulley_z + 0.01),
        )
        return root, pulley_anchor

    def build_straight_revolving_bar(bar_ctrl, pulley_anchor, width=0.72, grip_x=0.25):
        """Commercial revolving straight steel cable bar with knurled rubber grips and taut steel cable."""
        mats = get_gym_materials()
        _add_cyl("SRB_Shaft", (0.0, 0.0, 0.0), 0.0145, width, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
        for sx in (-1, 1):
            _add_cyl(f"SRB_Grip_{sx}", (sx * grip_x, 0.0, 0.0), 0.0185, 0.15, mats["rubber"],
                     verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            _add_cyl(f"SRB_EndCap_{sx}", (sx * (width * 0.5 + 0.008), 0.0, 0.0), 0.022, 0.018, mats["rubber"],
                     verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        _add_cyl("SRB_SwivelCollar", (0.0, 0.0, 0.0), 0.021, 0.040, mats["chrome"],
                 verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)
        _add_cyl("SRB_SwivelEye", (0.0, -0.028, -0.015), 0.013, 0.042, mats["chrome"],
                 verts=20, rot=(math.radians(60), 0, 0), bevel_width=0.002, parent=bar_ctrl)

        eye_anchor = create_empty("SRB_EyeAnchor", (0.0, -0.042, -0.022), parent=bar_ctrl)
        create_dynamic_segment("SRB_Cable", pulley_anchor, eye_anchor, 0.0045, mats["cable"])
        return bar_ctrl

    def build_wide_ez_bar(bar_ctrl):
        """Commercial cambered W-shaped EZ-curl barbell sized so outer angled cambers sit at ±0.24m shoulder width."""
        mats = get_gym_materials()

        def add_seg(name, p0, p1, radius=0.0145, mat=None):
            v0, v1 = Vector(p0), Vector(p1)
            mid = (v0 + v1) * 0.5
            d = v1 - v0
            quat = d.normalized().to_track_quat("Z", "Y")
            _add_cyl(name, tuple(mid), radius, d.length + 0.010, mat or mats["chrome"],
                     verts=24, rot=quat.to_euler(), bevel_width=0.002, parent=bar_ctrl)

        # W-camber in X-Z plane:
        # Center V-dip at (0, 0, -0.026) -> inner peak at (±0.155, 0, +0.024)
        # -> outer angled grip from (±0.155, 0, +0.024) to (±0.325, 0, -0.024) (midpoint = ±0.24, Z = 0.0!)
        # -> outer rise to collar at (±0.385, 0, 0.004) -> sleeve to (±0.62, 0, 0.004)
        for sx in (-1, 1):
            p0 = (0.0, 0.0, -0.026)
            p1 = (sx * 0.155, 0.0, 0.024)
            p2 = (sx * 0.325, 0.0, -0.024)
            p3 = (sx * 0.385, 0.0, 0.004)
            p4 = (sx * 0.620, 0.0, 0.004)

            add_seg(f"EZ_Center_{sx}", p0, p1, 0.0145)
            add_seg(f"EZ_OuterGrip_{sx}", p1, p2, 0.0155)
            g0 = Vector(p1).lerp(Vector(p2), 0.15)
            g1 = Vector(p1).lerp(Vector(p2), 0.85)
            add_seg(f"EZ_Knurl_{sx}", tuple(g0), tuple(g1), 0.0175, mats["steel"])
            add_seg(f"EZ_Rise_{sx}", p2, p3, 0.0145)
            add_seg(f"EZ_Sleeve_{sx}", p3, p4, 0.023, mats["chrome"])

            _add_cyl(f"EZ_Flange_{sx}", (sx * 0.398, 0.0, 0.004), 0.036, 0.020, mats["chrome"],
                     verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            _add_cyl(f"EZ_Plate1_{sx}", (sx * 0.445, 0.0, 0.004), 0.145, 0.036, mats["rubber"],
                     verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.008, parent=bar_ctrl)
            _add_cyl(f"EZ_Plate1Hub_{sx}", (sx * 0.445, 0.0, 0.004), 0.046, 0.040, mats["steel"],
                     verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
            _add_cyl(f"EZ_Plate2_{sx}", (sx * 0.490, 0.0, 0.004), 0.118, 0.030, mats["rubber"],
                     verts=36, rot=(0, math.pi / 2, 0), bevel_width=0.007, parent=bar_ctrl)
            _add_cyl(f"EZ_Collar_{sx}", (sx * 0.530, 0.0, 0.004), 0.033, 0.030, mats["chrome"],
                     verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=bar_ctrl)
        return bar_ctrl

    def build_incline_bench_35(location=(0.0, 0.0, 0.0), angle_deg=35.0):
        """Commercial 35-deg incline weight bench angled toward -Y for prone chest-supported fly."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("InclineBench35Root", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        rad = math.radians(angle_deg)
        _add_beveled_box("IB_Spine", (0.0, -0.02, 0.032), (0.09, 1.32, 0.064), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("IB_FrontFoot", (0.0, -0.62, 0.030), (0.56, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("IB_RearFoot", (0.0, 0.56, 0.030), (0.56, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
        _add_beveled_box("IB_HingePost", (0.0, 0.14, 0.24), (0.076, 0.076, 0.42), mats["steel"], bevel_width=0.006, parent=root)

        _add_beveled_box(
            "IB_SeatPad",
            (0.0, 0.34, 0.46),
            (0.28, 0.34, 0.062),
            mats["leather"],
            bevel_width=0.016,
            segments=4,
            rot=(math.radians(-12), 0.0, 0.0),
            parent=root,
        )

        pad_len = 0.86
        hinge = Vector((0.0, 0.12, 0.46))
        along = Vector((0.0, -math.cos(rad), math.sin(rad)))
        up_n = Vector((0.0, math.sin(rad), math.cos(rad)))
        pad_center = hinge + along * (pad_len * 0.5) - up_n * 0.032

        _add_beveled_box(
            "IB_BackPad",
            tuple(pad_center),
            (0.28, pad_len, 0.064),
            mats["leather"],
            bevel_width=0.018,
            segments=4,
            rot=(-rad, 0.0, 0.0),
            parent=root,
        )
        spine_center = hinge + along * (pad_len * 0.48) - up_n * 0.080
        _add_beveled_box(
            "IB_BackSpine",
            tuple(spine_center),
            (0.072, pad_len * 0.90, 0.048),
            mats["steel"],
            bevel_width=0.006,
            rot=(-rad, 0.0, 0.0),
            parent=root,
        )
        strut_top = hinge + along * 0.62 - up_n * 0.09
        strut_bot = Vector((0.0, -0.52, 0.06))
        s_vec = strut_top - strut_bot
        s_mid = (strut_top + strut_bot) * 0.5
        s_ang = math.atan2(s_vec.y, s_vec.z)
        _add_beveled_box(
            "IB_SupportStrut",
            tuple(s_mid),
            (0.056, 0.056, s_vec.length),
            mats["steel"],
            bevel_width=0.006,
            rot=(-s_ang, 0.0, 0.0),
            parent=root,
        )
        _add_cyl("IB_LadderRail", (0.0, -0.25, 0.085), 0.014, 0.62, mats["chrome"],
                 verts=20, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)
        return root

    def build_single_cable_column(location=(0.74, -0.34, 0.0), pulley_z=1.40, stab_z=1.18):
        """Commercial single adjustable cable column on athlete's left (+X), facing -X."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("SingleCableColRoot", None)
        root.location = Vector(location)
        bpy.context.scene.collection.objects.link(root)

        _add_beveled_box("SCC_Base", (0.0, 0.0, 0.030), (0.56, 0.62, 0.060), mats["steel"], bevel_width=0.008, parent=root)
        _add_weight_stack(root, "SCC", 0.10, 0.0, pin_idx=4, rot_z=-math.pi / 2)

        slide_x = -0.18
        _add_beveled_box("SCC_SlidePost", (slide_x, 0.0, 1.08), (0.062, 0.062, 2.08), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("SCC_ChromeRail", (slide_x - 0.036, 0.0, 1.06), 0.014, 1.96, mats["chrome"], verts=20, bevel_width=0.001, parent=root)
        _add_beveled_box("SCC_TopTie", (-0.04, 0.0, 2.14), (0.34, 0.080, 0.075), mats["steel"], bevel_width=0.007, parent=root)

        _add_beveled_box("SCC_Carriage", (slide_x - 0.045, 0.0, pulley_z), (0.085, 0.095, 0.13), mats["steel"], bevel_width=0.006, parent=root)
        _add_cyl("SCC_CarriagePin", (slide_x - 0.045, 0.06, pulley_z), 0.012, 0.04, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), parent=root)
        _add_cyl("SCC_PulleyWheel", (slide_x - 0.095, 0.0, pulley_z), 0.048, 0.020, mats["chrome"], verts=28, rot=(math.pi / 2, 0, 0), parent=root)

        # Vertical rubberized stability grip mounted on athlete-facing edge of column
        _add_cyl("SCC_StabGrip", (slide_x - 0.09, 0.06, stab_z), 0.018, 0.24, mats["rubber"], verts=20, bevel_width=0.004, parent=root)
        _add_beveled_box("SCC_StabBrackT", (slide_x - 0.045, 0.04, stab_z + 0.11), (0.09, 0.05, 0.028), mats["chrome"], bevel_width=0.003, parent=root)
        _add_beveled_box("SCC_StabBrackB", (slide_x - 0.045, 0.04, stab_z - 0.11), (0.09, 0.05, 0.028), mats["chrome"], bevel_width=0.003, parent=root)

        pulley_anchor = create_empty(
            "SCC_PulleyAnchor",
            (location[0] + slide_x - 0.125, location[1], location[2] + pulley_z),
        )
        stab_anchor = create_empty(
            "SCC_StabAnchor",
            (location[0] + slide_x - 0.09, location[1] + 0.06, location[2] + stab_z),
        )
        return root, pulley_anchor, stab_anchor

    def build_dual_cable_crossover(pulley_z=1.56, tower_x=0.92, tower_y=-0.98, inward_only=False):
        """Commercial dual-stack cable crossover station with adjustable pulley carriages and top bridge."""
        mats = get_gym_materials()
        root = bpy.data.objects.new("DualCableCrossoverRoot", None)
        bpy.context.scene.collection.objects.link(root)

        anchors = {}
        for side, sx in (("L", 1.0), ("R", -1.0)):
            cx = sx * tower_x
            _add_beveled_box(f"DCC_Base_{side}", (cx, tower_y, 0.032), (0.40, 0.50, 0.064), mats["steel"], bevel_width=0.007, parent=root)

            # Weight stack uprights & plates on outer side of tower
            stack_x = cx + sx * 0.06
            _add_beveled_box(f"DCC_OuterCol_{side}", (stack_x + sx * 0.08, tower_y, 1.12), (0.068, 0.068, 2.18), mats["steel"], bevel_width=0.006, parent=root)
            _add_beveled_box(f"DCC_InnerCol_{side}", (cx - sx * 0.08, tower_y, 1.12), (0.070, 0.070, 2.18), mats["steel"], bevel_width=0.006, parent=root)
            for i in range(11):
                pz = 0.16 + i * 0.055
                _add_beveled_box(f"DCC_Plate_{side}_{i}", (stack_x, tower_y, pz), (0.14, 0.26, 0.043),
                                 mats["rubber"], bevel_width=0.004, segments=2, parent=root)
            _add_cyl(f"DCC_Pin_{side}", (stack_x - sx * 0.08, tower_y, 0.16 + 4 * 0.055), 0.010, 0.040,
                     mats["accent"], verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

            # Chrome adjustable slide rail & pulley carriage facing athlete
            if inward_only:
                rail_x = cx - sx * 0.135
                rail_y = tower_y
                wheel_x = cx - sx * 0.190
                wheel_y = tower_y
                wheel_rot = (math.pi / 2, 0, 0)
                anc_pos = (cx - sx * 0.215, tower_y, pulley_z)
            else:
                rail_x = cx - sx * 0.10
                rail_y = tower_y + 0.09
                wheel_x = cx - sx * 0.14
                wheel_y = tower_y + 0.13
                wheel_rot = (math.pi / 2, 0, sx * math.radians(35))
                anc_pos = (cx - sx * 0.16, tower_y + 0.15, pulley_z)

            _add_cyl(f"DCC_SlideRail_{side}", (rail_x, rail_y, 1.10), 0.014, 2.02, mats["chrome"], verts=20, bevel_width=0.002, parent=root)
            _add_beveled_box(f"DCC_Carriage_{side}", (rail_x, rail_y, pulley_z), (0.078, 0.088, 0.13),
                             mats["steel"], bevel_width=0.006, parent=root)
            _add_cyl(f"DCC_CarriagePin_{side}", (rail_x, rail_y + (0.052 if not inward_only else -0.052), pulley_z),
                     0.011, 0.036, mats["accent"], verts=16, rot=(math.pi / 2, 0, 0), parent=root)
            _add_cyl(f"DCC_Pulley_{side}", (wheel_x, wheel_y, pulley_z), 0.048, 0.020, mats["chrome"],
                     verts=28, rot=wheel_rot, bevel_width=0.003, parent=root)

            anchors[side] = create_empty(f"DCC_PulleyAnchor_{side}", anc_pos)

        # Structural top arch connecting both cable towers
        _add_beveled_box("DCC_TopBridge", (0.0, tower_y, 2.22), (tower_x * 2.0 + 0.34, 0.085, 0.078),
                         mats["steel"], bevel_width=0.008, parent=root)
        return root, anchors["L"], anchors["R"]

    def attach_swivel_d_handle(name, hand_target, pulley_anchor, grip_axis="Z"):
        """Commercial single cable D-handle with palm grip + auto-tracking swivel stirrup & dynamic taut cable."""
        mats = get_gym_materials()
        h_root = create_empty(f"{name}_Root", (0.0, 0.0, 0.0), parent=hand_target)
        grip_rot = {"Z": (0, 0, 0), "Y": (math.pi / 2, 0, 0), "X": (0, math.pi / 2, 0)}[grip_axis]
        _add_cyl(f"{name}_Grip", (0.0, 0.0, 0.0), 0.0175, 0.125, mats["rubber"],
                 verts=20, rot=grip_rot, bevel_width=0.003, parent=h_root)

        # Auto-swiveling stirrup pivot tracks pulley_anchor so stirrup & cable stay 100% collinear every frame!
        stirrup = create_empty(f"{name}_Stirrup", (0.0, 0.0, 0.0), parent=h_root)
        tr = stirrup.constraints.new(type="TRACK_TO")
        tr.target = pulley_anchor
        tr.track_axis = "TRACK_Y"
        tr.up_axis = "UP_Z"

        # Two sleek chrome stirrup arms + apex ring extending along +Y toward pulley
        _add_beveled_box(f"{name}_ArmA", (0.0, 0.042, 0.052), (0.012, 0.082, 0.012), mats["chrome"], bevel_width=0.002, parent=stirrup)
        _add_beveled_box(f"{name}_ArmB", (0.0, 0.042, -0.052), (0.012, 0.082, 0.012), mats["chrome"], bevel_width=0.002, parent=stirrup)
        _add_beveled_box(f"{name}_Apex", (0.0, 0.080, 0.0), (0.014, 0.018, 0.115), mats["chrome"], bevel_width=0.003, parent=stirrup)
        _add_cyl(f"{name}_Ring", (0.0, 0.095, 0.0), 0.014, 0.018, mats["chrome"],
                 verts=16, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=stirrup)

        eyelet = create_empty(f"{name}_Eyelet", (0.0, 0.102, 0.0), parent=stirrup)
        create_dynamic_segment(f"{name}_Cable", pulley_anchor, eyelet, 0.0043, mats["cable"])
        return h_root

    # =========================================================================
    # 8 NEW V2 SHOULDERS EXERCISE RECIPES
    # =========================================================================

    def build_cable_upright_row(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt", "upper_traps"),
            secondary_muscles=("front_delt", "biceps", "forearms"),
        )
        _tune_secondary_glow(mat, 0.36)

        _, pulley_anchor = build_low_cable_tower(location=(0.0, -0.96, 0.0))

        arm.location = Vector((0.0, 0.08, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))
        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=0.06, foot_y_r=0.10, knee_y=-0.55)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        bar_ctrl = create_empty("CableUprightBarCtrl", (0.0, -0.18, 0.90))
        build_straight_revolving_bar(bar_ctrl, pulley_anchor, width=0.72, grip_x=0.25)

        ik["IK_Hand_L"].parent = bar_ctrl
        ik["IK_Hand_L"].location = Vector((0.25, 0.0, 0.0))
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((-0.25, 0.0, 0.0))

        # Smooth elbow-led upright row to mid-chest height (safe ~85 deg abduction stop)
        keyframe_obj_loc(bar_ctrl, 1,  (0.0, -0.16, 0.91))
        keyframe_obj_loc(bar_ctrl, 13, (0.0, -0.18, 1.09))
        keyframe_obj_loc(bar_ctrl, 25, (0.0, -0.17, 1.27))
        keyframe_obj_loc(bar_ctrl, 37, (0.0, -0.18, 1.09))
        keyframe_obj_loc(bar_ctrl, 49, (0.0, -0.16, 0.91))

        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.36, 0.16, 1.16))
            keyframe_obj_loc(p, 13, (sx * 0.66, 0.00, 1.44))
            keyframe_obj_loc(p, 25, (sx * 0.80, -0.02, 1.84))
            keyframe_obj_loc(p, 37, (sx * 0.66, 0.00, 1.44))
            keyframe_obj_loc(p, 49, (sx * 0.36, 0.16, 1.16))

            # Subtle scapular elevation at top of upright row
            cb = f"clavicle_{side.lower()}"
            keyframe_pose_bone_rot(arm, cb, 1,  (0.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, cb, 13, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 25, (0.0, 0.0, sx * 8.0))
            keyframe_pose_bone_rot(arm, cb, 37, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 49, (0.0, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.90), (25, 2.60), (37, 1.85), (49, 1.25)])
        smooth_all_actions()

        # 3/4 front-right (~36 deg azimuth, ~15 deg elevation) framing full cable tower + athlete
        setup_camera((2.16, -2.72, 1.74), (-0.04, -0.34, 1.06), lens=39.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["cable-upright-row"],
        }

    def build_ez_bar_upright_row(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt", "upper_traps"),
            secondary_muscles=("front_delt", "biceps", "forearms"),
        )
        _tune_secondary_glow(mat, 0.36)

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

        bar_ctrl = create_empty("EZUprightBarCtrl", (0.0, -0.22, 0.91))
        build_wide_ez_bar(bar_ctrl)

        ik["IK_Hand_L"].parent = bar_ctrl
        ik["IK_Hand_L"].location = Vector((0.24, 0.0, 0.0))
        ik["IK_Hand_R"].parent = bar_ctrl
        ik["IK_Hand_R"].location = Vector((-0.24, 0.0, 0.0))

        keyframe_obj_loc(bar_ctrl, 1,  (0.0, -0.22, 0.91))
        keyframe_obj_loc(bar_ctrl, 13, (0.0, -0.23, 1.09))
        keyframe_obj_loc(bar_ctrl, 25, (0.0, -0.22, 1.27))
        keyframe_obj_loc(bar_ctrl, 37, (0.0, -0.23, 1.09))
        keyframe_obj_loc(bar_ctrl, 49, (0.0, -0.22, 0.91))

        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.36, 0.12, 1.16))
            keyframe_obj_loc(p, 13, (sx * 0.66, -0.02, 1.44))
            keyframe_obj_loc(p, 25, (sx * 0.80, -0.04, 1.84))
            keyframe_obj_loc(p, 37, (sx * 0.66, -0.02, 1.44))
            keyframe_obj_loc(p, 49, (sx * 0.36, 0.12, 1.16))

            cb = f"clavicle_{side.lower()}"
            keyframe_pose_bone_rot(arm, cb, 1,  (0.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, cb, 13, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 25, (0.0, 0.0, sx * 8.0))
            keyframe_pose_bone_rot(arm, cb, 37, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 49, (0.0, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.90), (25, 2.60), (37, 1.85), (49, 1.25)])
        smooth_all_actions()

        setup_camera((1.56, -2.22, 1.50), (0.0, -0.06, 0.96), lens=45.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["ez-bar-upright-row"],
        }

    def build_chest_supported_incline_rear_delt_fly(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt",),
            secondary_muscles=("mid_back_rhomboids", "side_delt", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        build_incline_bench_35(location=(0.0, 0.0, 0.0), angle_deg=35.0)

        # Prone on 35-deg incline pad: rot_x = +55 deg aligns chest flush along 35-deg pad!
        arm.rotation_euler = Euler((math.radians(55.0), 0.0, 0.0), "XYZ")
        arm.location = Vector((0.0, 0.90, 0.25))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "spine_01", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_02", (0, 0, 0))
        set_pose_bone_rot(arm, "spine_03", (0, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-16, 0, 0))

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_pole_angle(arm, "calf_l", -90.0)
        set_pole_angle(arm, "calf_r", -90.0)

        ik["IK_Foot_L"].location = Vector((0.26, 0.68, 0.074))
        ik["IK_Foot_R"].location = Vector((-0.26, 0.68, 0.074))
        ik["Pole_Knee_L"].location = Vector((0.28, 0.05, 0.22))
        ik["Pole_Knee_R"].location = Vector((-0.28, 0.05, 0.22))
        set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
        set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        db_l = build_hex_dumbbell("IncFlyDB_L", scale=0.80)
        db_r = build_hex_dumbbell("IncFlyDB_R", scale=0.80)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, -0.040), local_rot_deg=(0, 0, 90))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, -0.040), local_rot_deg=(0, 0, 90))

        # Shoulders sit at (~±0.21, -0.26, 1.08); soft ~155 deg elbow bend (~0.49m reach)
        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.24, -0.30, 0.60))
            keyframe_obj_loc(h, 13, (sx * 0.54, -0.22, 0.80))
            keyframe_obj_loc(h, 25, (sx * 0.68, -0.10, 1.07))
            keyframe_obj_loc(h, 37, (sx * 0.54, -0.22, 0.80))
            keyframe_obj_loc(h, 49, (sx * 0.24, -0.30, 0.60))

            # Rotate IK_Hand smoothly around Y so dumbbell stays centered inside palm throughout sweep
            keyframe_obj_rot(h, 1,  (0.0, 0.0, 0.0))
            keyframe_obj_rot(h, 13, (0.0, sx * -42.0, 0.0))
            keyframe_obj_rot(h, 25, (0.0, sx * -82.0, 0.0))
            keyframe_obj_rot(h, 37, (0.0, sx * -42.0, 0.0))
            keyframe_obj_rot(h, 49, (0.0, 0.0, 0.0))

            # Natural wide rear-delt sweep (~75 deg from torso axis)
            keyframe_obj_loc(p, 1,  (sx * 0.42, -0.16, 0.86))
            keyframe_obj_loc(p, 13, (sx * 0.58,  0.06, 1.04))
            keyframe_obj_loc(p, 25, (sx * 0.52,  0.28, 1.24))
            keyframe_obj_loc(p, 37, (sx * 0.58,  0.06, 1.04))
            keyframe_obj_loc(p, 49, (sx * 0.42, -0.16, 0.86))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.70), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # 3/4 rear-right elevated (130 deg azimuth, 22 deg elevation)
        setup_camera((-2.06, 1.72, 1.92), (0.0, -0.06, 0.80), lens=42.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["chest-supported-incline-rear-delt-fly"],
        }

    def build_single_arm_cable_rear_delt_fly(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt",),
            secondary_muscles=("mid_back_rhomboids", "side_delt"),
        )
        _tune_secondary_glow(mat, 0.36)

        # Cable column cleanly side-on to athlete's left (+X), pulley at shoulder height (Z=1.40),
        # slightly forward (Y=-0.22) so taut cable clears chest cleanly & column separates cleanly to viewer's left!
        _, pulley_anchor, stab_anchor = build_single_cable_column(
            location=(0.86, -0.22, 0.0), pulley_z=1.40, stab_z=1.18
        )

        arm.location = Vector((0.0, 0.10, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))
        _setup_standing_legs(arm, ik, foot_x=0.18, foot_y_l=0.08, foot_y_r=0.12, knee_y=-0.52)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.90)
        set_finger_grip(arm, "r", 0.92)

        # Non-working left hand braced lightly on column stability grip
        ik["IK_Hand_L"].location = stab_anchor.location.copy()
        ik["Pole_Elbow_L"].location = Vector((0.46, 0.24, 1.24))

        # Working right hand (-X) holds single swivel D-handle at shoulder height
        attach_swivel_d_handle("SingleRearDH", ik["IK_Hand_R"], pulley_anchor, grip_axis="Z")

        # Right shoulder at (-0.208, +0.07, 1.425) -> horizontal sweep from across chest to ~15 deg past torso plane
        h_r = ik["IK_Hand_R"]
        p_r = ik["Pole_Elbow_R"]

        keyframe_obj_loc(h_r, 1,  (0.14, -0.26, 1.39))
        keyframe_obj_loc(h_r, 13, (-0.42, -0.34, 1.39))
        keyframe_obj_loc(h_r, 25, (-0.70,  0.20, 1.38))
        keyframe_obj_loc(h_r, 37, (-0.42, -0.34, 1.39))
        keyframe_obj_loc(h_r, 49, (0.14, -0.26, 1.39))

        keyframe_obj_loc(p_r, 1,  (-0.34, -0.38, 1.34))
        keyframe_obj_loc(p_r, 13, (-0.64, -0.14, 1.36))
        keyframe_obj_loc(p_r, 25, (-0.54,  0.50, 1.36))
        keyframe_obj_loc(p_r, 37, (-0.64, -0.14, 1.36))
        keyframe_obj_loc(p_r, 49, (-0.34, -0.38, 1.34))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.70), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # Rear-right 3/4 view separating cable column cleanly on left, athlete centered, wide right-arm sweep on right!
        setup_camera((-1.18, 2.68, 1.70), (0.08, -0.08, 1.08), lens=39.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["single-arm-cable-rear-delt-fly"],
        }

    def build_high_cable_rear_delt_fly(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt",),
            secondary_muscles=("mid_back_rhomboids", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        _, anc_l, anc_r = build_dual_cable_crossover(pulley_z=1.56, tower_x=1.06, tower_y=-0.88, inward_only=False)

        arm.location = Vector((0.0, 0.14, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))
        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=0.08, foot_y_r=0.22, knee_y=-0.50)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Crossed high cables: LEFT hand (+X) grips RIGHT pulley (-X), RIGHT hand (-X) grips LEFT pulley (+X)!
        attach_swivel_d_handle("HighRevDH_L", ik["IK_Hand_L"], anc_r, grip_axis="Z")
        attach_swivel_d_handle("HighRevDH_R", ik["IK_Hand_R"], anc_l, grip_axis="Z")

        # Shoulders at (±0.208, 0.11, 1.425). Start crossed cleanly in front of upper chest (6cm vertical stagger),
        # sweep wide & ~15 deg downward to torso plane!
        h_l, p_l = ik["IK_Hand_L"], ik["Pole_Elbow_L"]
        h_r, p_r = ik["IK_Hand_R"], ik["Pole_Elbow_R"]

        keyframe_obj_loc(h_l, 1,  (-0.14, -0.25, 1.46))
        keyframe_obj_loc(h_l, 13, (0.36,  -0.32, 1.36))
        keyframe_obj_loc(h_l, 25, (0.68,   0.10, 1.28))
        keyframe_obj_loc(h_l, 37, (0.36,  -0.32, 1.36))
        keyframe_obj_loc(h_l, 49, (-0.14, -0.25, 1.46))

        keyframe_obj_loc(h_r, 1,  (0.14,  -0.25, 1.40))
        keyframe_obj_loc(h_r, 13, (-0.36, -0.32, 1.35))
        keyframe_obj_loc(h_r, 25, (-0.68,  0.10, 1.28))
        keyframe_obj_loc(h_r, 37, (-0.36, -0.32, 1.35))
        keyframe_obj_loc(h_r, 49, (0.14,  -0.25, 1.40))

        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.34, -0.38, 1.38))
            keyframe_obj_loc(p, 13, (sx * 0.62, -0.18, 1.36))
            keyframe_obj_loc(p, 25, (sx * 0.56,  0.40, 1.34))
            keyframe_obj_loc(p, 37, (sx * 0.62, -0.18, 1.36))
            keyframe_obj_loc(p, 49, (sx * 0.34, -0.38, 1.38))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.70), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # Rear-right 3/4 view framing BOTH towers cleanly on left & right of athlete with zero torso occlusion!
        setup_camera((-1.08, 2.92, 1.84), (-0.06, -0.32, 1.12), lens=37.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["high-cable-rear-delt-fly"],
        }

    def build_cable_y_raise(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("rear_delt", "side_delt"),
            secondary_muscles=("mid_back_rhomboids", "upper_traps"),
        )
        _tune_secondary_glow(mat, 0.36)

        _, anc_l, anc_r = build_dual_cable_crossover(pulley_z=0.30, tower_x=1.06, tower_y=-0.88, inward_only=False)

        arm.location = Vector((0.0, 0.14, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (2, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-2, 0, 0))
        _setup_standing_legs(arm, ik, foot_x=0.16, foot_y_l=0.12, foot_y_r=0.16, knee_y=-0.50)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        # Crossed low cables: LEFT hand (+X) grips RIGHT low pulley (-X), RIGHT hand (-X) grips LEFT low pulley (+X)!
        attach_swivel_d_handle("YRaiseDH_L", ik["IK_Hand_L"], anc_r, grip_axis="Z")
        attach_swivel_d_handle("YRaiseDH_R", ik["IK_Hand_R"], anc_l, grip_axis="Z")

        # Shoulders at (±0.208, 0.11, 1.425).
        # F1: hands crossed lightly in front of upper thighs; F25: crisp tall overhead Y at ~45 deg from midline!
        h_l, p_l = ik["IK_Hand_L"], ik["Pole_Elbow_L"]
        h_r, p_r = ik["IK_Hand_R"], ik["Pole_Elbow_R"]

        keyframe_obj_loc(h_l, 1,  (-0.04, -0.10, 1.02))
        keyframe_obj_loc(h_l, 13, (0.44,  -0.31, 1.38))
        keyframe_obj_loc(h_l, 25, (0.56,   0.04, 1.78))
        keyframe_obj_loc(h_l, 37, (0.44,  -0.31, 1.38))
        keyframe_obj_loc(h_l, 49, (-0.04, -0.10, 1.02))

        keyframe_obj_loc(h_r, 1,  (0.04,  -0.13, 1.01))
        keyframe_obj_loc(h_r, 13, (-0.44, -0.31, 1.38))
        keyframe_obj_loc(h_r, 25, (-0.56,  0.04, 1.78))
        keyframe_obj_loc(h_r, 37, (-0.44, -0.31, 1.38))
        keyframe_obj_loc(h_r, 49, (0.04,  -0.13, 1.01))

        for side, sx in (("L", 1.0), ("R", -1.0)):
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(p, 1,  (sx * 0.28,  0.18, 1.22))
            keyframe_obj_loc(p, 13, (sx * 0.56, -0.04, 1.34))
            keyframe_obj_loc(p, 25, (sx * 0.54,  0.30, 1.56))
            keyframe_obj_loc(p, 37, (sx * 0.56, -0.04, 1.34))
            keyframe_obj_loc(p, 49, (sx * 0.28,  0.18, 1.22))

        keyframe_muscle_pulse(mat, [(1, 1.30), (13, 1.95), (25, 2.70), (37, 1.90), (49, 1.30)])
        smooth_all_actions()

        # Rear-right 3/4 view framing BOTH towers cleanly + full tall overhead Y silhouette with headroom!
        setup_camera((-1.08, 2.94, 1.86), (-0.06, -0.30, 1.15), lens=37.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["cable-y-raise"],
        }

    def build_dumbbell_upright_row(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("side_delt", "upper_traps"),
            secondary_muscles=("front_delt", "biceps", "forearms"),
        )
        _tune_secondary_glow(mat, 0.36)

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

        db_l = build_hex_dumbbell("DB_Upright_L", scale=0.86)
        db_r = build_hex_dumbbell("DB_Upright_R", scale=0.86)
        _attach_prop(db_l, ik["IK_Hand_L"], local_offset=(0.0, -0.01, -0.015), local_rot_deg=(0, 0, -10))
        _attach_prop(db_r, ik["IK_Hand_R"], local_offset=(0.0, -0.01, -0.015), local_rot_deg=(0, 0, 10))

        for side, sx in (("L", 1.0), ("R", -1.0)):
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]

            keyframe_obj_loc(h, 1,  (sx * 0.22, -0.20, 0.91))
            keyframe_obj_loc(h, 13, (sx * 0.26, -0.22, 1.09))
            keyframe_obj_loc(h, 25, (sx * 0.28, -0.21, 1.27))
            keyframe_obj_loc(h, 37, (sx * 0.26, -0.22, 1.09))
            keyframe_obj_loc(h, 49, (sx * 0.22, -0.20, 0.91))

            keyframe_obj_loc(p, 1,  (sx * 0.36, 0.12, 1.16))
            keyframe_obj_loc(p, 13, (sx * 0.66, -0.02, 1.44))
            keyframe_obj_loc(p, 25, (sx * 0.80, -0.04, 1.84))
            keyframe_obj_loc(p, 37, (sx * 0.66, -0.02, 1.44))
            keyframe_obj_loc(p, 49, (sx * 0.36, 0.12, 1.16))

            cb = f"clavicle_{side.lower()}"
            keyframe_pose_bone_rot(arm, cb, 1,  (0.0, 0.0, 0.0))
            keyframe_pose_bone_rot(arm, cb, 13, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 25, (0.0, 0.0, sx * 8.0))
            keyframe_pose_bone_rot(arm, cb, 37, (0.0, 0.0, sx * 3.0))
            keyframe_pose_bone_rot(arm, cb, 49, (0.0, 0.0, 0.0))

        keyframe_muscle_pulse(mat, [(1, 1.25), (13, 1.90), (25, 2.60), (37, 1.85), (49, 1.25)])
        smooth_all_actions()

        setup_camera((1.56, -2.20, 1.52), (0.0, -0.05, 0.96), lens=45.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["dumbbell-upright-row"],
        }

    def build_cable_shrug(res=640, samples=16, frame_end=48):
        scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
        arm, obj, joints, mat = build_mannequin(
            primary_muscles=("upper_traps",),
            secondary_muscles=("mid_back_rhomboids", "forearms"),
        )
        _tune_secondary_glow(mat, 0.36)

        # Dual low cable crossover flanking athlete on left & right so cables pull gently down & outward!
        _, anc_l, anc_r = build_dual_cable_crossover(pulley_z=0.20, tower_x=1.02, tower_y=-0.06, inward_only=True)

        arm.location = Vector((0.0, 0.0, -0.015))
        bpy.context.view_layer.update()
        ik = setup_limb_ik(arm, joints)

        set_pose_bone_rot(arm, "pelvis", (1, 0, 0))
        set_pose_bone_rot(arm, "spine_01", (1, 0, 0))
        set_pose_bone_rot(arm, "neck_01", (-1, 0, 0))
        _setup_standing_legs(arm, ik, foot_x=0.17, foot_y_l=-0.02, foot_y_r=0.02)

        set_pole_angle(arm, "lowerarm_l", -90.0)
        set_pole_angle(arm, "lowerarm_r", -90.0)
        set_finger_grip(arm, "l", 0.92)
        set_finger_grip(arm, "r", 0.92)

        attach_swivel_d_handle("ShrugDH_L", ik["IK_Hand_L"], anc_l, grip_axis="Y")
        attach_swivel_d_handle("ShrugDH_R", ik["IK_Hand_R"], anc_r, grip_axis="Y")

        # True scapular elevation along upper-trap diagonal fiber line:
        # F1: shoulders depressed in full stretch (clavicle rot_z = sx * -12 deg)
        # F22..F28: peak high shrug toward ears (clavicle rot_z = sx * +34 deg) with squeeze hold!
        for side, sx in (("L", 1.0), ("R", -1.0)):
            cb = f"clavicle_{side.lower()}"
            keyframe_pose_bone_rot(arm, cb, 1,  (0.0, 0.0, sx * -12.0))
            keyframe_pose_bone_rot(arm, cb, 13, (0.0, 0.0, sx * 14.0))
            keyframe_pose_bone_rot(arm, cb, 22, (0.0, 0.0, sx * 34.0))
            keyframe_pose_bone_rot(arm, cb, 28, (0.0, 0.0, sx * 34.0))
            keyframe_pose_bone_rot(arm, cb, 38, (0.0, 0.0, sx * 12.0))
            keyframe_pose_bone_rot(arm, cb, 49, (0.0, 0.0, sx * -12.0))

            # Arms stay straight, gliding cleanly upward & slightly inward with elevated shoulders
            h = ik[f"IK_Hand_{side}"]
            p = ik[f"Pole_Elbow_{side}"]
            keyframe_obj_loc(h, 1,  (sx * 0.35, -0.05, 0.87))
            keyframe_obj_loc(h, 13, (sx * 0.30, -0.05, 0.96))
            keyframe_obj_loc(h, 22, (sx * 0.25, -0.05, 1.05))
            keyframe_obj_loc(h, 28, (sx * 0.25, -0.05, 1.05))
            keyframe_obj_loc(h, 38, (sx * 0.30, -0.05, 0.96))
            keyframe_obj_loc(h, 49, (sx * 0.35, -0.05, 0.87))

            keyframe_obj_loc(p, 1,  (sx * 0.38, 0.20, 1.14))
            keyframe_obj_loc(p, 13, (sx * 0.36, 0.20, 1.24))
            keyframe_obj_loc(p, 22, (sx * 0.33, 0.20, 1.34))
            keyframe_obj_loc(p, 28, (sx * 0.33, 0.20, 1.34))
            keyframe_obj_loc(p, 38, (sx * 0.36, 0.20, 1.24))
            keyframe_obj_loc(p, 49, (sx * 0.38, 0.20, 1.14))

        keyframe_muscle_pulse(mat, [(1, 1.35), (13, 2.05), (22, 2.90), (28, 2.90), (38, 1.95), (49, 1.35)])
        smooth_all_actions()

        # 3/4 front-right slightly elevated (32 deg azimuth, 18 deg elevation) framing entire dual cable arch & glowing upper traps!
        setup_camera((1.72, -3.02, 1.88), (0.0, -0.05, 1.10), lens=37.0)
        return scene, {
            "contact_frames": [1, 13, 25, 37],
            "hero_frame": 25,
            "label": EXERCISE_LABELS["cable-shrug"],
        }

    EXERCISE_BUILDERS = {
        "cable-upright-row": build_cable_upright_row,
        "ez-bar-upright-row": build_ez_bar_upright_row,
        "chest-supported-incline-rear-delt-fly": build_chest_supported_incline_rear_delt_fly,
        "single-arm-cable-rear-delt-fly": build_single_arm_cable_rear_delt_fly,
        "high-cable-rear-delt-fly": build_high_cable_rear_delt_fly,
        "cable-y-raise": build_cable_y_raise,
        "dumbbell-upright-row": build_dumbbell_upright_row,
        "cable-shrug": build_cable_shrug,
    }


def _blender_run_one(ex_id, mode, res, samples, frames, work_dir):
    import bpy

    t0 = time.time()
    os.makedirs(work_dir, exist_ok=True)
    scene, meta = EXERCISE_BUILDERS[ex_id](res=res, samples=samples, frame_end=frames)
    c_frames = meta["contact_frames"]
    hero_f = meta["hero_frame"]

    with open(os.path.join(work_dir, f"{ex_id}_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    if mode == "preflight-one":
        for j, fnum in enumerate(c_frames):
            scene.frame_set(fnum)
            scene.render.filepath = os.path.join(work_dir, f"{ex_id}_kf{j}.png")
            bpy.ops.render.render(write_still=True)
        print(f"PREFLIGHT_DONE {ex_id} ({len(c_frames)} frames @ {res}x{res} {samples}spp) in {time.time() - t0:.1f}s", flush=True)
        return

    if mode == "render-one":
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

        # Preserve 4 keyframes for final QA sheet + hero frame for WebP thumbnail
        for j, fnum in enumerate(c_frames):
            shutil.copy2(
                os.path.join(seq_dir, f"frame_{fnum:04d}.png"),
                os.path.join(work_dir, f"{ex_id}_kf{j}.png"),
            )
        shutil.copy2(
            os.path.join(seq_dir, f"frame_{hero_f:04d}.png"),
            os.path.join(work_dir, f"{ex_id}_hero.png"),
        )
        shutil.rmtree(seq_dir)
        print(
            f"FULL_DONE {ex_id} ({frames}f @ {res}x{res} {samples}spp): render={dt_render:.1f}s mp4={os.path.getsize(mp4_path)}B",
            flush=True,
        )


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
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--work-dir", default="/tmp/shoulders_v2b_work")
    args = p.parse_args(argv)

    if in_blender:
        _blender_run_one(args.exercise, args.mode, args.res, args.samples, args.frames, args.work_dir)
        return

    ex_ids = args.only if args.only else EXERCISE_IDS
    t0 = time.time()

    if args.mode == "preflight":
        work_dir = "/tmp/shoulders_v2b_preflight"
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
            "OBSIDIAN FIT  •  SHOULDERS V2B PRE-FLIGHT QA (8 EXERCISES × 4 KEYFRAMES)",
            "280x280 @ 6 samples  |  4 Keyframes per Exercise (Start • Concentric • Peak • Eccentric)",
            panel_size=240,
        )
        print(f"PREFLIGHT_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "render":
        work_dir = "/tmp/shoulders_v2b_full_qa"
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
            "OBSIDIAN FIT  •  SHOULDERS V2B FINAL QA SHEET (8 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=240,
        )
        if set(ex_ids) == set(EXERCISE_IDS) or all(
            os.path.exists(os.path.join(MEDIA_EXERCISES_DIR, f"{e}.mp4")) for e in EXERCISE_IDS
        ):
            _write_manifest(EXERCISE_IDS)
        print(f"RENDER_ALL_DONE in {time.time() - t0:.1f}s", flush=True)

    elif args.mode == "sheet":
        work_dir = "/tmp/shoulders_v2b_full_qa"
        _export_webp_thumbs(EXERCISE_IDS, work_dir)
        build_qa_grid_4panel(
            EXERCISE_IDS,
            work_dir,
            QA_SHEET_PATH,
            "OBSIDIAN FIT  •  SHOULDERS V2B FINAL QA SHEET (8 EXERCISES × 4 KEYFRAMES)",
            "640x640 @ 16 samples  |  48 Frames @ 24 FPS (2.00s Loop)  |  Cycles CPU + OIDN + FOG_GLOW",
            panel_size=240,
        )
        _write_manifest(EXERCISE_IDS)


if __name__ == "__main__":
    main()
