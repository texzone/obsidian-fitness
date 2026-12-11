import math
import bpy
from mathutils import Vector, Euler

from studio_setup import setup_obsidian_studio, setup_camera
from mannequin_builder import build_mannequin, keyframe_muscle_pulse
from equipment_props import (
    build_flat_bench,
    build_hex_dumbbell,
    build_cable_tower,
    build_tricep_rope_rig,
    build_lat_pulldown_station,
    build_lat_bar,
)
from rig_pose import (
    create_empty,
    setup_limb_ik,
    set_pole_angle,
    set_foot_world_flat,
    set_finger_grip,
    set_pose_bone_rot,
    keyframe_pose_bone_rot,
    keyframe_obj_loc,
    smooth_all_actions,
)


def _attach_prop_to_hand_target(prop, target_obj, local_offset=(0, 0, 0), local_rot_deg=(0, 0, 0)):
    prop.parent = target_obj
    prop.location = Vector(local_offset)
    prop.rotation_euler = Euler(tuple(math.radians(a) for a in local_rot_deg), "XYZ")


def build_dumbbell_bench_press(res=640, samples=18, frame_end=48):
    """Flat Dumbbell Bench Press: primary mid_chest + upper_chest, secondary triceps + front_delt."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("mid_chest", "upper_chest"),
        secondary_muscles=("triceps", "front_delt"),
    )

    # Commercial flat bench aligned along Y, pad top at Z=0.45m
    build_flat_bench(location=(0.0, 0.0, 0.0))

    # Supine on flat bench: -90 deg X maps +Z (head) -> +Y, -Y (chest) -> +Z (up), +Y (back) -> -Z (down on pad)
    arm.rotation_euler = Euler((-math.pi / 2, 0.0, 0.0), "XYZ")
    arm.location = Vector((0.0, -1.16, 0.545))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Natural athletic bench arch & neutral head on pad
    set_pose_bone_rot(arm, "spine_01", (-4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (-5, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (6, 0, 0))

    # Feet planted flat on gym floor past front of bench
    ik["IK_Foot_L"].location = Vector((0.23, -0.78, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.23, -0.78, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.26, -0.75, 0.85))
    ik["Pole_Knee_R"].location = Vector((-0.26, -0.75, 0.85))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Natural flat ankle angle so sneakers rest flush on the studio floor
    set_pose_bone_rot(arm, "foot_l", (-12, 0, 0))
    set_pose_bone_rot(arm, "foot_r", (-12, 0, 0))

    # CRITICAL: -90 deg aligns elbow point directly toward Pole_Elbow!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)

    # Curl fingers tightly around dumbbell handles
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Attach hex dumbbells centered cleanly in palms with natural ~16 deg inward neutral angle
    db_l = build_hex_dumbbell("Dumbbell_L", scale=1.02)
    db_r = build_hex_dumbbell("Dumbbell_R", scale=1.02)
    _attach_prop_to_hand_target(db_l, ik["IK_Hand_L"], local_offset=(0.0, 0.0, 0.035), local_rot_deg=(0, 0, -16))
    _attach_prop_to_hand_target(db_r, ik["IK_Hand_R"], local_offset=(0.0, 0.0, 0.035), local_rot_deg=(0, 0, 16))

    # Seamless 48-frame press loop (F1=Top press peak, F13=Mid descent, F25=Bottom stretch, F37=Mid press, F49=Top)
    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.21, 0.20, 1.11))
        keyframe_obj_loc(h, 13, (sx * 0.31, 0.16, 0.89))
        keyframe_obj_loc(h, 25, (sx * 0.37, 0.12, 0.72))
        keyframe_obj_loc(h, 37, (sx * 0.30, 0.17, 0.90))
        keyframe_obj_loc(h, 49, (sx * 0.21, 0.20, 1.11))

        # Elbows tucked ~45 deg below shoulder line (Y toward hips, Z downward toward floor!)
        keyframe_obj_loc(p, 1,  (sx * 0.65, -0.10, 0.68))
        keyframe_obj_loc(p, 13, (sx * 0.80, -0.18, 0.42))
        keyframe_obj_loc(p, 25, (sx * 0.90, -0.22, 0.26))
        keyframe_obj_loc(p, 37, (sx * 0.78, -0.17, 0.44))
        keyframe_obj_loc(p, 49, (sx * 0.65, -0.10, 0.68))

    # Chest cyan glow peaks at top lockout squeeze (F1/F49)
    keyframe_muscle_pulse(mat, [(1, 2.05), (13, 1.45), (25, 1.10), (37, 1.65), (49, 2.05)])
    smooth_all_actions()

    # Hero elevated side-3/4 showcasing glowing sculpted pecs, dumbbells, 45-deg elbow tuck & planted shoes
    setup_camera((1.92, -1.25, 1.92), (0.0, 0.00, 0.62), lens=48.0)
    return scene, {"hero_frame": 1, "contact_frames": [1, 13, 25, 37], "label": "DUMBBELL BENCH PRESS"}


def build_cable_tricep_pushdown(res=640, samples=18, frame_end=48):
    """Cable Rope Tricep Pushdown: primary triceps, secondary forearms."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("triceps",),
        secondary_muscles=("forearms",),
    )

    # Tone down secondary forearms slightly so glowing cyan triceps horseshoe is the hero
    sec_node = mat.node_tree.nodes.get("SecondaryGlowStrength")
    if sec_node:
        sec_node.outputs[0].default_value = 0.42

    # Cable tower in front of athlete (pulley overhang at Y ≈ -0.55, Z ≈ 2.08)
    _, pulley_anchor = build_cable_tower(location=(0.0, -0.82, 0.0))

    # Athletic standing stance facing cable tower (-Y)
    arm.location = Vector((0.0, 0.16, -0.025))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Controlled athletic hinge + soft knees
    set_pose_bone_rot(arm, "pelvis", (6, 0, 0))
    set_pose_bone_rot(arm, "spine_01", (4, 0, 0))
    set_pose_bone_rot(arm, "spine_02", (5, 0, 0))
    set_pose_bone_rot(arm, "spine_03", (4, 0, 0))
    set_pose_bone_rot(arm, "neck_01", (-9, 0, 0))

    # Staggered athletic gym stance
    ik["IK_Foot_L"].location = Vector((0.18, 0.10, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.18, 0.24, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.55, 0.50))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.45, 0.50))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # CRITICAL: -90 deg points elbows DOWN & BACK, pinning upper arms vertically at ribs!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    ik["Pole_Elbow_L"].location = Vector((0.24, 0.65, 0.72))
    ik["Pole_Elbow_R"].location = Vector((-0.24, 0.65, 0.72))

    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Live braided rope + dynamic cable line
    knot_ctrl = create_empty("TricepRopeKnot", (0.0, -0.34, 1.38))
    grip_l = create_empty("RopeGrip_L", (0.0, 0.0, 0.0), parent=ik["IK_Hand_L"])
    grip_r = create_empty("RopeGrip_R", (0.0, 0.0, 0.0), parent=ik["IK_Hand_R"])
    grip_l.location = Vector((0.0, -0.02, -0.01))
    grip_r.location = Vector((0.0, -0.02, -0.01))
    build_tricep_rope_rig(pulley_anchor, knot_ctrl, grip_l, grip_r)

    # Seamless 48-frame pushdown arc with classic rope outward flare at bottom lockout (F25):
    # Shoulders at Y ≈ 0.06, Z ≈ 1.41; pinned elbows sit around X ≈ ±0.22, Y ≈ 0.06, Z ≈ 1.12
    keyframe_obj_loc(knot_ctrl, 1,  (0.0, -0.30, 1.38))
    keyframe_obj_loc(knot_ctrl, 13, (0.0, -0.32, 1.18))
    keyframe_obj_loc(knot_ctrl, 25, (0.0, -0.22, 0.98))
    keyframe_obj_loc(knot_ctrl, 37, (0.0, -0.32, 1.18))
    keyframe_obj_loc(knot_ctrl, 49, (0.0, -0.30, 1.38))

    for side, sx in (("L", 1.0), ("R", -1.0)):
        h = ik[f"IK_Hand_{side}"]
        keyframe_obj_loc(h, 1,  (sx * 0.11, -0.22, 1.24))
        keyframe_obj_loc(h, 13, (sx * 0.15, -0.24, 1.03))
        keyframe_obj_loc(h, 25, (sx * 0.25, -0.04, 0.80))
        keyframe_obj_loc(h, 37, (sx * 0.15, -0.24, 1.03))
        keyframe_obj_loc(h, 49, (sx * 0.11, -0.22, 1.24))

    # Triceps glow intensifies dramatically at full bottom lockout & rope flare (F25)
    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.15), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Side-rear 3/4 hero angle showcasing sculpted glowing triceps horseshoe + cable tower & flaring rope!
    setup_camera((1.95, 1.02, 1.38), (0.0, -0.22, 1.04), lens=48.0)
    return scene, {"hero_frame": 25, "contact_frames": [1, 13, 25, 37], "label": "CABLE TRICEP PUSHDOWN"}


def build_lat_pulldown(res=640, samples=18, frame_end=48):
    """Wide-Grip Lat Pulldown: primary lats, secondary biceps + mid_back_rhomboids."""
    scene = setup_obsidian_studio(res=res, samples=samples, frame_end=frame_end)
    arm, obj, joints, mat = build_mannequin(
        primary_muscles=("lats",),
        secondary_muscles=("biceps", "mid_back_rhomboids"),
    )

    # Commercial lat pulldown machine (seat top Z=0.48, thigh rollers Z=0.635, overhead pulley Y=-0.24, Z=2.15)
    _, pulley_anchor = build_lat_pulldown_station(seat_loc=(0.0, 0.0, 0.0))

    # Seat mannequin squarely on leather pad
    arm.location = Vector((0.0, 0.02, -0.40))
    bpy.context.view_layer.update()

    ik = setup_limb_ik(arm, joints)

    # Seated thighs tucked snugly under twin thigh rollers, feet flat on floor
    ik["IK_Foot_L"].location = Vector((0.17, -0.46, 0.074))
    ik["IK_Foot_R"].location = Vector((-0.17, -0.46, 0.074))
    ik["Pole_Knee_L"].location = Vector((0.20, -0.95, 0.56))
    ik["Pole_Knee_R"].location = Vector((-0.20, -0.95, 0.56))
    set_pole_angle(arm, "calf_l", -90.0)
    set_pole_angle(arm, "calf_r", -90.0)

    # Athletic torso lean-back synced with pull so wide lat bar clears chin and touches upper chest
    for bname, deg_top, deg_bot in (
        ("spine_01", -1.0, -6.0),
        ("spine_02", -1.0, -7.0),
        ("spine_03", -1.0, -5.0),
        ("neck_01",   3.0,  11.0),
    ):
        keyframe_pose_bone_rot(arm, bname, 1,  (deg_top, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 13, ((deg_top + deg_bot) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 25, (deg_bot, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 37, ((deg_top + deg_bot) * 0.5, 0, 0))
        keyframe_pose_bone_rot(arm, bname, 49, (deg_top, 0, 0))

    # Subtle clavicle elevation at top stretch -> depression/retraction at bottom squeeze
    for side, sx in (("l", 1.0), ("r", -1.0)):
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 1,  (0, 0, sx * 8.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 13, (0, 0, sx * 2.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 25, (0, 0, sx * -4.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 37, (0, 0, sx * 2.0))
        keyframe_pose_bone_rot(arm, f"clavicle_{side}", 49, (0, 0, sx * 8.0))

    # Wide angled lat bar positioned cleanly in front of head/chest (Y = -0.24m)
    bar_ctrl = create_empty("LatBarCtrl", (0.0, -0.24, 1.66))
    build_lat_bar(bar_ctrl, pulley_anchor)

    # CRITICAL: -90 deg points elbows DOWNWARD cleanly toward ribs/hips!
    set_pole_angle(arm, "lowerarm_l", -90.0)
    set_pole_angle(arm, "lowerarm_r", -90.0)
    set_finger_grip(arm, "l", 0.92)
    set_finger_grip(arm, "r", 0.92)

    # Lock hands snugly onto the outer angled rubber grips of the wide lat bar
    ik["IK_Hand_L"].parent = bar_ctrl
    ik["IK_Hand_L"].location = Vector((0.39, 0.0, -0.052))
    ik["IK_Hand_R"].parent = bar_ctrl
    ik["IK_Hand_R"].location = Vector((-0.39, 0.0, -0.052))

    # Seamless 48-frame lat pulldown motion:
    # F1 = Full overhead stretch (hands glued firmly to grips), F25 = Bar pulled down in front of upper chest
    keyframe_obj_loc(bar_ctrl, 1,  (0.0, -0.24, 1.66))
    keyframe_obj_loc(bar_ctrl, 13, (0.0, -0.24, 1.42))
    keyframe_obj_loc(bar_ctrl, 25, (0.0, -0.24, 1.18))
    keyframe_obj_loc(bar_ctrl, 37, (0.0, -0.24, 1.42))
    keyframe_obj_loc(bar_ctrl, 49, (0.0, -0.24, 1.66))

    # Elbows stay in scapular plane and drive STRAIGHT DOWN toward ribs
    for side, sx in (("L", 1.0), ("R", -1.0)):
        p = ik[f"Pole_Elbow_{side}"]
        keyframe_obj_loc(p, 1,  (sx * 0.72, -0.15, 1.10))
        keyframe_obj_loc(p, 13, (sx * 0.72, -0.12, 0.85))
        keyframe_obj_loc(p, 25, (sx * 0.58, -0.05, 0.55))
        keyframe_obj_loc(p, 37, (sx * 0.72, -0.12, 0.85))
        keyframe_obj_loc(p, 49, (sx * 0.72, -0.15, 1.10))

    # Lats glow intensifies dramatically at peak collarbone squeeze (F25)
    keyframe_muscle_pulse(mat, [(1, 1.15), (13, 1.55), (25, 2.10), (37, 1.50), (49, 1.15)])
    smooth_all_actions()

    # Rear-3/4 elevated hero camera showcasing glowing V-taper lats + rhomboids + wide lat bar + machine!
    setup_camera((-1.72, 1.82, 1.60), (0.0, -0.24, 1.08), lens=48.0)
    return scene, {"hero_frame": 25, "contact_frames": [1, 13, 25, 37], "label": "LAT PULLDOWN"}


EXERCISES = {
    "dumbbell_bench_press": build_dumbbell_bench_press,
    "cable_tricep_pushdown": build_cable_tricep_pushdown,
    "lat_pulldown": build_lat_pulldown,
}
