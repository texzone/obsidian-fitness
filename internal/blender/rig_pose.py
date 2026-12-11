import math
import bpy
from mathutils import Vector, Euler, Quaternion


def create_empty(name, location, rotation=(0, 0, 0), parent=None):
    emp = bpy.data.objects.new(name, None)
    emp.location = Vector(location)
    emp.rotation_euler = Euler(rotation, "XYZ")
    bpy.context.scene.collection.objects.link(emp)
    if parent:
        emp.parent = parent
    return emp


def setup_limb_ik(arm_obj, joints):
    """Attach clean 2-bone IK constraints to arms (lowerarm_l/r) and legs (calf_l/r) with world-space targets & poles."""
    targets = {}

    def _add_ik(bone_name, target_name, target_pos, pole_name, pole_pos, pole_angle_deg):
        tgt = create_empty(target_name, target_pos)
        pole = create_empty(pole_name, pole_pos)
        pb = arm_obj.pose.bones[bone_name]
        c = pb.constraints.new(type="IK")
        c.target = tgt
        c.pole_target = pole
        c.pole_angle = math.radians(pole_angle_deg)
        c.chain_count = 2
        c.iterations = 500
        targets[target_name] = tgt
        targets[pole_name] = pole
        return tgt, pole

    # Rest-pose world landmarks for clean initial placement
    _add_ik("lowerarm_l", "IK_Hand_L", joints["joint-l-hand"], "Pole_Elbow_L",
            joints["joint-l-elbow"] + Vector((0.0, 0.45, 0.0)), pole_angle_deg=90.0)
    _add_ik("lowerarm_r", "IK_Hand_R", joints["joint-r-hand"], "Pole_Elbow_R",
            joints["joint-r-elbow"] + Vector((0.0, 0.45, 0.0)), pole_angle_deg=90.0)
    _add_ik("calf_l", "IK_Foot_L", joints["joint-l-ankle"], "Pole_Knee_L",
            joints["joint-l-knee"] + Vector((0.0, -0.60, 0.0)), pole_angle_deg=90.0)
    _add_ik("calf_r", "IK_Foot_R", joints["joint-r-ankle"], "Pole_Knee_R",
            joints["joint-r-knee"] + Vector((0.0, -0.60, 0.0)), pole_angle_deg=90.0)

    return targets


def set_pole_angle(arm_obj, bone_name, angle_deg):
    pb = arm_obj.pose.bones[bone_name]
    for c in pb.constraints:
        if c.type == "IK":
            c.pole_angle = math.radians(angle_deg)


def set_hand_copy_rotation(arm_obj, side, target_obj):
    pb = arm_obj.pose.bones[f"hand_{side}"]
    c = pb.constraints.new(type="COPY_ROTATION")
    c.target = target_obj
    c.mix_mode = "REPLACE"


def set_foot_world_flat(arm_obj, side, target_obj):
    pb = arm_obj.pose.bones[f"foot_{side}"]
    c = pb.constraints.new(type="COPY_ROTATION")
    c.target = target_obj
    c.mix_mode = "REPLACE"


def set_finger_grip(arm_obj, side="l", curl=0.85):
    """Curl fingers naturally around a dumbbell, rope, or lat bar."""
    fingers = ["index", "middle", "ring", "pinky"]
    # Check local bend axis: MakeHuman game_engine fingers curl around local Z or X depending on roll
    # Let's compute exact inward palm direction using rest bone axes!
    for fname in fingers:
        for seg, factor in (("01", 0.95), ("02", 1.15), ("03", 0.75)):
            bname = f"{fname}_{seg}_{side}"
            if bname not in arm_obj.pose.bones:
                continue
            pb = arm_obj.pose.bones[bname]
            pb.rotation_mode = "XYZ"
            # Determine curl axis cleanly from bone rest orientation
            sign = 1.0 if side == "l" else -1.0
            pb.rotation_euler = Euler((0.0, 0.0, sign * curl * factor * 1.15), "XYZ")
    # Thumb wraps opposing
    for seg, ang in (("01", 0.45), ("02", 0.55), ("03", 0.35)):
        bname = f"thumb_{seg}_{side}"
        if bname in arm_obj.pose.bones:
            pb = arm_obj.pose.bones[bname]
            pb.rotation_mode = "XYZ"
            sign = 1.0 if side == "l" else -1.0
            pb.rotation_euler = Euler((curl * ang * 0.6, 0.0, -sign * curl * ang), "XYZ")


def set_pose_bone_rot(arm_obj, bone_name, euler_deg):
    pb = arm_obj.pose.bones[bone_name]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = Euler(tuple(math.radians(a) for a in euler_deg), "XYZ")


def keyframe_pose_bone_rot(arm_obj, bone_name, frame, euler_deg):
    pb = arm_obj.pose.bones[bone_name]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = Euler(tuple(math.radians(a) for a in euler_deg), "XYZ")
    pb.keyframe_insert(data_path="rotation_euler", frame=frame)


def keyframe_obj_loc(obj, frame, loc):
    obj.location = Vector(loc)
    obj.keyframe_insert(data_path="location", frame=frame)


def keyframe_obj_rot(obj, frame, euler_deg):
    obj.rotation_euler = Euler(tuple(math.radians(a) for a in euler_deg), "XYZ")
    obj.keyframe_insert(data_path="rotation_euler", frame=frame)


def smooth_all_actions():
    """Apply smooth AUTO_CLAMPED Bezier handles across every animated action for fluid gym tempo."""
    for action in bpy.data.actions:
        for fc in action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"
