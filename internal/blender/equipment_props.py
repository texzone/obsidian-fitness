import math
import bpy
from mathutils import Vector


def _make_mat(name, color, metallic=0.0, roughness=0.45, coat=0.0, emission=None, emission_strength=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    if emission and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def get_gym_materials():
    return {
        "steel": _make_mat("AnodizedSteel", (0.045, 0.052, 0.068), metallic=0.88, roughness=0.32),
        "chrome": _make_mat("BrushedChrome", (0.62, 0.66, 0.72), metallic=0.96, roughness=0.18),
        "leather": _make_mat("MatteGymLeather", (0.020, 0.023, 0.030), metallic=0.04, roughness=0.58, coat=0.12),
        "rubber": _make_mat("DenseGymRubber", (0.014, 0.016, 0.020), metallic=0.02, roughness=0.76),
        "rope": _make_mat("BraidedNylonRope", (0.055, 0.062, 0.075), metallic=0.05, roughness=0.82),
        "cable": _make_mat("SteelCable", (0.35, 0.38, 0.44), metallic=0.92, roughness=0.25),
        "accent": _make_mat("EquipmentCyanAccent", (0.0, 0.85, 1.0), metallic=0.1, roughness=0.2,
                            emission=(0.0, 0.85, 1.0), emission_strength=2.2),
    }


def _add_beveled_box(name, loc, dims, mat, bevel_width=0.008, segments=3, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = dims
    bpy.ops.object.transform_apply(scale=True)
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width = bevel_width
    bev.segments = segments
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def _add_cyl(name, loc, radius, depth, mat, verts=32, rot=(0, 0, 0), bevel_width=0.003, parent=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if bevel_width > 0:
        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = bevel_width
        bev.segments = 2
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj


def build_flat_bench(location=(0.0, 0.0, 0.0), rot_z=0.0):
    """Commercial flat weight bench aligned along Y axis, pad top surface at Z = 0.45m."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("FlatBenchRoot", None)
    root.location = Vector(location)
    root.rotation_euler = (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(root)

    # Cushioned matte black leather pad (top at Z=0.45m, thickness 0.065m, width 0.30m, length 1.26m)
    _add_beveled_box("BenchPad", (0.0, 0.0, 0.4175), (0.30, 1.26, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)
    # Under-pad steel spine beam
    _add_beveled_box("BenchSpine", (0.0, 0.0, 0.355), (0.075, 1.06, 0.060), mats["steel"], bevel_width=0.006, parent=root)

    # Front & rear upright posts
    _add_beveled_box("BenchPostFront", (0.0, -0.44, 0.195), (0.068, 0.068, 0.32), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("BenchPostRear", (0.0, 0.46, 0.195), (0.068, 0.068, 0.32), mats["steel"], bevel_width=0.006, parent=root)

    # Stabilizer T-feet with rubber caps
    _add_beveled_box("BenchFootFront", (0.0, -0.44, 0.032), (0.46, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("BenchFootRear", (0.0, 0.46, 0.032), (0.52, 0.070, 0.048), mats["steel"], bevel_width=0.006, parent=root)
    for sx in (-1, 1):
        _add_beveled_box(f"BenchCapF_{sx}", (sx * 0.23, -0.44, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)
        _add_beveled_box(f"BenchCapR_{sx}", (sx * 0.26, 0.46, 0.025), (0.05, 0.082, 0.050), mats["rubber"], bevel_width=0.008, parent=root)

    # Subtle chrome handle at front foot
    _add_cyl("BenchHandle", (0.0, -0.52, 0.05), 0.012, 0.14, mats["chrome"], rot=(0, math.pi / 2, 0), parent=root)
    return root


def build_hex_dumbbell(name="HexDumbbell", scale=1.0):
    """Commercial beveled hex dumbbell centered at (0,0,0) with handle along local X axis."""
    mats = get_gym_materials()
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)

    # Ergonomic contoured brushed-chrome handle along X
    _add_cyl(f"{name}_Handle", (0.0, 0.0, 0.0), 0.0165 * scale, 0.145 * scale, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    for sx in (-1, 1):
        # Tapered chrome collar
        _add_cyl(f"{name}_Collar_{sx}", (sx * 0.076 * scale, 0.0, 0.0), 0.024 * scale, 0.018 * scale,
                 mats["chrome"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
        # Beveled hexagonal rubber weight head (6-sided cylinder with crisp chamfer)
        _add_cyl(f"{name}_Head_{sx}", (sx * 0.128 * scale, 0.0, 0.0), 0.078 * scale, 0.092 * scale,
                 mats["rubber"], verts=6, rot=(0, math.pi / 2, 0), bevel_width=0.012 * scale, parent=root)
        # Subtle cyan metallic inlay ring on inner face
        _add_cyl(f"{name}_Ring_{sx}", (sx * 0.086 * scale, 0.0, 0.0), 0.036 * scale, 0.004 * scale,
                 mats["steel"], verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.001, parent=root)

    return root


def create_dynamic_segment(name, start_obj, end_obj, radius, mat):
    """Create a cylinder mesh that automatically tracks & stretches between two Empty/Object origins every frame."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=1.0, location=(0, 0, 0))
    seg = bpy.context.active_object
    seg.name = name
    # Shift vertices so cylinder spans local Z = 0..1 (wait: STRETCH_TO uses local Y axis!)
    # Rotate mesh so cylinder spans local +Y from 0 to 1
    for v in seg.data.vertices:
        x, y, z = v.co.x, v.co.y, v.co.z
        v.co = Vector((x, z + 0.5, -y))
    seg.data.update()
    seg.data.polygons.foreach_set("use_smooth", [True] * len(seg.data.polygons))
    seg.data.materials.append(mat)

    c_loc = seg.constraints.new(type="COPY_LOCATION")
    c_loc.target = start_obj

    c_str = seg.constraints.new(type="STRETCH_TO")
    c_str.target = end_obj
    c_str.rest_length = 1.0
    c_str.bulge = 0.0
    c_str.volume = "NO_VOLUME"
    return seg


def build_cable_tower(location=(0.0, -0.78, 0.0)):
    """Commercial high-pulley cable tower positioned in front of athlete (at Y = -0.78, facing +Y toward athlete)."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("CableTowerRoot", None)
    root.location = Vector(location)
    bpy.context.scene.collection.objects.link(root)

    # Heavy base frame
    _add_beveled_box("CT_Base", (0.0, -0.10, 0.030), (0.64, 0.48, 0.060), mats["steel"], bevel_width=0.008, parent=root)
    # Twin main anodized steel upright columns
    for sx in (-1, 1):
        _add_beveled_box(f"CT_Post_{sx}", (sx * 0.24, -0.12, 1.12), (0.072, 0.072, 2.18), mats["steel"], bevel_width=0.007, parent=root)
        # Chrome guide rods inside tower
        _add_cyl(f"CT_Rod_{sx}", (sx * 0.11, -0.14, 1.05), 0.011, 1.98, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    # Top crossbar & forward-cantilevered pulley housing (protruding toward +Y, athlete side)
    _add_beveled_box("CT_TopBar", (0.0, -0.12, 2.20), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("CT_PulleyArm", (0.0, 0.08, 2.18), (0.080, 0.44, 0.075), mats["steel"], bevel_width=0.007, parent=root)

    # Grooved top pulley wheel
    pulley_y = 0.24
    pulley_z = 2.11
    _add_cyl("CT_PulleyWheel", (0.0, pulley_y, pulley_z), 0.058, 0.022, mats["chrome"],
             verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)
    _add_cyl("CT_PulleyHub", (0.0, pulley_y, pulley_z), 0.020, 0.042, mats["steel"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)

    # Weight stack plates (12 crisp chamfered plates + cyan selector pin!)
    for i in range(12):
        pz = 0.16 + i * 0.055
        _add_beveled_box(f"CT_Plate_{i}", (0.0, -0.14, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("CT_Pin", (0.0, -0.075, 0.16 + 6 * 0.055), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Pulley anchor Empty (exact world point where vertical cable exits wheel)
    pulley_anchor = bpy.data.objects.new("CT_PulleyAnchor", None)
    pulley_anchor.location = Vector((location[0], location[1] + pulley_y + 0.03, location[2] + pulley_z - 0.03))
    bpy.context.scene.collection.objects.link(pulley_anchor)

    return root, pulley_anchor


def build_tricep_rope_rig(pulley_anchor, knot_ctrl, hand_l_grip, hand_r_grip):
    """Braided tricep rope with dynamic steel cable, steel carabiner hub, braided tails, and rubber stoppers."""
    mats = get_gym_materials()

    # Dynamic vertical cable from pulley anchor down to rope knot
    create_dynamic_segment("TricepCableLine", pulley_anchor, knot_ctrl, 0.0045, mats["cable"])

    # Metal carabiner / rope hub at knot_ctrl
    _add_cyl("RopeHub", (0.0, 0.0, 0.0), 0.018, 0.055, mats["chrome"], verts=20, bevel_width=0.003, parent=knot_ctrl)

    # Left and right braided rope tails dynamically connecting knot -> each hand grip
    create_dynamic_segment("RopeTail_L", knot_ctrl, hand_l_grip, 0.0155, mats["rope"])
    create_dynamic_segment("RopeTail_R", knot_ctrl, hand_r_grip, 0.0155, mats["rope"])

    # Rubber bell stoppers right below each hand grip
    for side, grip in (("L", hand_l_grip), ("R", hand_r_grip)):
        _add_cyl(f"RopeStopper_{side}", (0.0, 0.0, -0.045), 0.026, 0.042, mats["rubber"], verts=24, bevel_width=0.006, parent=grip)


def build_lat_pulldown_station(seat_loc=(0.0, 0.0, 0.0)):
    """Commercial lat pulldown machine with seat, twin foam thigh rollers, overhead boom, weight stack & pulley."""
    mats = get_gym_materials()
    root = bpy.data.objects.new("LatStationRoot", None)
    root.location = Vector(seat_loc)
    bpy.context.scene.collection.objects.link(root)

    # Base runner frame connecting seat to front tower (tower at Y = -0.86m)
    _add_beveled_box("Lat_BaseSpine", (0.0, -0.44, 0.032), (0.10, 1.38, 0.064), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("Lat_RearFoot", (0.0, 0.22, 0.030), (0.58, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)
    _add_beveled_box("Lat_FrontFoot", (0.0, -1.04, 0.030), (0.72, 0.08, 0.060), mats["steel"], bevel_width=0.007, parent=root)

    # Seat support post & contoured matte leather seat pad (top at Z = 0.48m)
    _add_beveled_box("Lat_SeatPost", (0.0, 0.02, 0.24), (0.075, 0.075, 0.42), mats["steel"], bevel_width=0.006, parent=root)
    _add_beveled_box("Lat_SeatPad", (0.0, -0.02, 0.45), (0.34, 0.36, 0.065), mats["leather"], bevel_width=0.018, segments=4, parent=root)

    # Adjustable thigh-pad support column & twin cylindrical foam thigh rollers (hugging top of seated thighs!)
    _add_beveled_box("Lat_ThighPost", (0.0, -0.44, 0.34), (0.058, 0.058, 0.60), mats["steel"], bevel_width=0.006, parent=root)
    _add_cyl("Lat_ThighChromeBar", (0.0, -0.34, 0.635), 0.016, 0.56, mats["chrome"],
             verts=20, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=root)
    _add_beveled_box("Lat_ThighBracket", (0.0, -0.39, 0.635), (0.055, 0.14, 0.050), mats["steel"], bevel_width=0.005, parent=root)
    for sx in (-1, 1):
        _add_cyl(f"Lat_Roller_{sx}", (sx * 0.165, -0.34, 0.635), 0.052, 0.19, mats["leather"],
                 verts=28, rot=(0, math.pi / 2, 0), bevel_width=0.014, parent=root)

    # Front tower uprights + weight stack (at Y = -0.98m)
    for sx in (-1, 1):
        _add_beveled_box(f"Lat_TowerPost_{sx}", (sx * 0.24, -0.98, 1.15), (0.072, 0.072, 2.24), mats["steel"], bevel_width=0.007, parent=root)
        _add_cyl(f"Lat_GuideRod_{sx}", (sx * 0.11, -0.98, 1.08), 0.011, 2.02, mats["chrome"], verts=16, bevel_width=0.001, parent=root)

    # Weight stack plates
    for i in range(12):
        pz = 0.16 + i * 0.056
        _add_beveled_box(f"Lat_Plate_{i}", (0.0, -0.98, pz), (0.34, 0.11, 0.044), mats["rubber"], bevel_width=0.005, segments=2, parent=root)
    _add_cyl("Lat_Pin", (0.0, -0.915, 0.16 + 7 * 0.056), 0.011, 0.045, mats["accent"],
             verts=16, rot=(math.pi / 2, 0, 0), bevel_width=0.002, parent=root)

    # Overhead cantilevered boom extending directly over athlete's upper chest (Y = -0.24m, Z = 2.28m)
    _add_beveled_box("Lat_TopHeader", (0.0, -0.98, 2.26), (0.58, 0.090, 0.085), mats["steel"], bevel_width=0.008, parent=root)
    _add_beveled_box("Lat_OverheadBoom", (0.0, -0.58, 2.27), (0.082, 0.88, 0.078), mats["steel"], bevel_width=0.008, parent=root)
    _add_cyl("Lat_TopPulley", (0.0, -0.24, 2.20), 0.062, 0.022, mats["chrome"],
             verts=32, rot=(0, math.pi / 2, 0), bevel_width=0.003, parent=root)

    pulley_anchor = bpy.data.objects.new("Lat_PulleyAnchor", None)
    pulley_anchor.location = Vector((seat_loc[0], seat_loc[1] - 0.24, seat_loc[2] + 2.15))
    bpy.context.scene.collection.objects.link(pulley_anchor)

    return root, pulley_anchor


def build_lat_bar(bar_ctrl, pulley_anchor):
    """Wide angled commercial lat pulldown bar parented to bar_ctrl, with dynamic overhead cable."""
    mats = get_gym_materials()

    # Center swivel eyelet
    _add_cyl("LatBar_Swivel", (0.0, 0.0, 0.032), 0.015, 0.055, mats["chrome"], verts=20, bevel_width=0.003, parent=bar_ctrl)

    # Center horizontal chrome bar (-0.32..+0.32m)
    _add_cyl("LatBar_Center", (0.0, 0.0, 0.0), 0.0145, 0.64, mats["chrome"],
             verts=24, rot=(0, math.pi / 2, 0), bevel_width=0.002, parent=bar_ctrl)

    # Angled ergonomic outer handles (sweeping downward 22° from ±0.32m out to ±0.56m)
    angle = math.radians(22)
    seg_len = 0.26
    for sx in (-1, 1):
        cx = sx * (0.315 + math.cos(angle) * seg_len * 0.5)
        cz = -math.sin(angle) * seg_len * 0.5
        rot_y = math.pi / 2 + sx * angle
        _add_cyl(f"LatBar_Arm_{sx}", (cx, 0.0, cz), 0.0145, seg_len, mats["chrome"],
                 verts=24, rot=(0, rot_y, 0), bevel_width=0.002, parent=bar_ctrl)
        # Textured matte rubber grip sleeve on outer section
        gx = sx * (0.36 + math.cos(angle) * 0.14 * 0.5)
        gz = -math.sin(angle) * (0.045 + 0.07)
        _add_cyl(f"LatBar_Grip_{sx}", (gx, 0.0, gz), 0.0195, 0.17, mats["rubber"],
                 verts=24, rot=(0, rot_y, 0), bevel_width=0.004, parent=bar_ctrl)

    # Dynamic vertical cable from pulley anchor to bar swivel
    create_dynamic_segment("LatCableLine", pulley_anchor, bar_ctrl, 0.0045, mats["cable"])
    return bar_ctrl
