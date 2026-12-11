import os
import json
import gzip
import math
import bpy
import bmesh
from mathutils import Vector

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

MUSCLE_ZONES = [
    "upper_chest",
    "mid_chest",
    "front_delt",
    "side_delt",
    "rear_delt",
    "biceps",
    "triceps",
    "forearms",
    "lats",
    "upper_traps",
    "mid_back_rhomboids",
    "lower_back",
    "abs",
    "obliques",
    "glutes",
    "quads",
    "hamstrings",
    "calves",
]


def _smoothstep(edge0, edge1, x):
    if edge1 == edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _ellipsoid(p, center, radii, rot_z=0.0, rot_y=0.0, feather=0.35):
    """Smooth 0..1 mask inside an oriented 3D ellipsoid (natural organic muscle contour)."""
    dx = p.x - center[0]
    dy = p.y - center[1]
    dz = p.z - center[2]
    if rot_y != 0.0:
        c, s = math.cos(rot_y), math.sin(rot_y)
        dx, dz = dx * c + dz * s, -dx * s + dz * c
    if rot_z != 0.0:
        c, s = math.cos(rot_z), math.sin(rot_z)
        dx, dy = dx * c - dy * s, dx * s + dy * c
    d = math.sqrt((dx / radii[0]) ** 2 + (dy / radii[1]) ** 2 + (dz / radii[2]) ** 2)
    return 1.0 - _smoothstep(1.0 - feather, 1.0 + feather * 0.6, d)


def _capsule_t(p, a, b, radius, feather=0.35):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return 0.0
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    closest = a + ab * t
    d = (p - closest).length / radius
    return 1.0 - _smoothstep(1.0 - feather, 1.0 + feather * 0.5, d)


def _load_morphed_makehuman():
    obj_path = os.path.join(ASSETS_DIR, "base.obj")
    verts = []
    body_faces = []
    groups_verts = {}
    cur_g = None

    with open(obj_path, "r") as f:
        for line in f:
            if line.startswith("v "):
                parts = line.split()
                verts.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif line.startswith("g "):
                cur_g = line.strip().split()[1]
                groups_verts.setdefault(cur_g, set())
            elif line.startswith("f ") and cur_g:
                face_idxs = [int(tok.split("/")[0]) - 1 for tok in line.split()[1:]]
                for idx in face_idxs:
                    groups_verts[cur_g].add(idx)
                if cur_g == "body":
                    body_faces.append(face_idxs)

    def apply_target(filename, weight):
        path = os.path.join(ASSETS_DIR, filename)
        if not os.path.exists(path):
            return
        with gzip.open(path, "rt") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                idx = int(parts[0])
                verts[idx][0] += float(parts[1]) * weight
                verts[idx][1] += float(parts[2]) * weight
                verts[idx][2] += float(parts[3]) * weight

    apply_target("male_young.target.gz", 1.0)
    apply_target("male_maxmuscle_minweight.target.gz", 0.80)
    apply_target("male_maxmuscle_avgweight.target.gz", 0.20)
    apply_target("male_maxmuscle_minweight_ideal.target.gz", 0.65)

    body_v = groups_verts["body"]
    y_min = min(verts[i][1] for i in body_v)
    y_max = max(verts[i][1] for i in body_v)
    scale = 1.80 / (y_max - y_min)

    bverts = [
        Vector((v[0] * scale, -v[2] * scale, (v[1] - y_min) * scale))
        for v in verts
    ]
    return bverts, body_faces, groups_verts


def _laplacian_smooth_weights(mesh, values, iterations=3, strength=0.55):
    """Smooth scalar vertex weights along mesh edges for ultra-clean feathered muscle contours."""
    n = len(mesh.vertices)
    adj = [[] for _ in range(n)]
    for e in mesh.edges:
        a, b = e.vertices[0], e.vertices[1]
        adj[a].append(b)
        adj[b].append(a)
    cur = list(values)
    for _ in range(iterations):
        nxt = list(cur)
        for i in range(n):
            nbrs = adj[i]
            if not nbrs:
                continue
            avg = sum(cur[j] for j in nbrs) / len(nbrs)
            nxt[i] = cur[i] * (1.0 - strength) + avg * strength
        cur = nxt
    return cur


def _compute_muscle_weights(mesh, v_bone_weights, joints):
    """Compute anatomically contoured, smooth 0..1 masks for all 18 muscle zones."""
    n_verts = len(mesh.vertices)
    l_sh = joints["joint-l-shoulder"]
    l_el = joints["joint-l-elbow"]
    l_ha = joints["joint-l-hand"]
    l_hip = joints["joint-l-upper-leg"]
    l_knee = joints["joint-l-knee"]
    l_ank = joints["joint-l-ankle"]

    def bw(i, names):
        d = v_bone_weights[i]
        return sum(d.get(n, 0.0) for n in names)

    zones = {name: [0.0] * n_verts for name in MUSCLE_ZONES}

    # Precompute limb midpoints for organic capsules
    bicep_a = l_sh.lerp(l_el, 0.28) + Vector((0.0, -0.025, 0.0))
    bicep_b = l_sh.lerp(l_el, 0.80) + Vector((0.0, -0.025, 0.0))
    tricep_a = l_sh.lerp(l_el, 0.22) + Vector((0.0, 0.032, 0.01))
    tricep_b = l_sh.lerp(l_el, 0.78) + Vector((0.0, 0.028, 0.0))
    forearm_a = l_el.lerp(l_ha, 0.14)
    forearm_b = l_el.lerp(l_ha, 0.76)

    for i, v in enumerate(mesh.vertices):
        co = v.co
        no = v.normal
        x, y, z = co.x, co.y, co.z
        ax = abs(x)
        nx, ny, nz = no.x, no.y, no.z
        anx = abs(nx)
        p = Vector((ax, y, z))

        w_torso = bw(i, ("spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "pelvis"))
        w_upperarm = bw(i, ("upperarm_l", "upperarm_r"))
        w_lowerarm = bw(i, ("lowerarm_l", "lowerarm_r"))
        w_clav = bw(i, ("clavicle_l", "clavicle_r"))
        w_neck = bw(i, ("neck_01", "head"))
        w_thigh = bw(i, ("thigh_l", "thigh_r"))
        w_pelvis = bw(i, ("pelvis",))
        w_calf = bw(i, ("calf_l", "calf_r"))
        w_hand = bw(i, ("hand_l", "hand_r"))

        # 1. UPPER CHEST (clavicular pec fan sweeping up toward shoulder)
        if w_torso > 0.35 and w_upperarm < 0.35:
            m = _ellipsoid(p, (0.092, -0.115, 1.425), (0.088, 0.095, 0.048), rot_y=-0.22, feather=0.45)
            sternum_cut = _smoothstep(0.012, 0.028, ax)
            zones["upper_chest"][i] = m * sternum_cut * _smoothstep(-0.12, -0.52, ny)

        # 2. MID CHEST (sculpted rounded athletic pec plate)
        if w_torso > 0.35 and w_upperarm < 0.35:
            m = _ellipsoid(p, (0.098, -0.128, 1.352), (0.092, 0.095, 0.072), rot_y=-0.16, feather=0.42)
            sternum_cut = _smoothstep(0.012, 0.028, ax)
            zones["mid_chest"][i] = m * sternum_cut * _smoothstep(-0.15, -0.55, ny)

        # 3-5. DELTOIDS (sculpted teardrop shoulder caps)
        if (w_upperarm + w_clav) > 0.30:
            delt_cap = _ellipsoid(p, (0.225, -0.018, 1.422), (0.082, 0.085, 0.095), rot_y=0.25, feather=0.42)
            zones["front_delt"][i] = delt_cap * _smoothstep(-0.08, -0.52, ny) * _smoothstep(0.15, 0.19, ax)
            zones["side_delt"][i] = delt_cap * _smoothstep(0.32, 0.72, anx) * (1.0 - _smoothstep(0.45, 0.75, abs(ny)))
            zones["rear_delt"][i] = delt_cap * _smoothstep(0.12, 0.55, ny) * _smoothstep(0.145, 0.185, ax)

        # 6. BICEPS (rounded elliptical belly on anterior upper arm)
        if w_upperarm > 0.35 and w_lowerarm < 0.40:
            cap = _capsule_t(p, bicep_a, bicep_b, 0.056, feather=0.45)
            zones["biceps"][i] = cap * _smoothstep(-0.08, -0.52, ny) * _smoothstep(0.35, 0.75, w_upperarm)

        # 7. TRICEPS (sculpted horseshoe on posterior/outer upper arm)
        if w_upperarm > 0.35 and w_lowerarm < 0.40:
            cap = _capsule_t(p, tricep_a, tricep_b, 0.074, feather=0.45)
            back_lat = _smoothstep(-0.12, 0.38, ny)
            zones["triceps"][i] = cap * back_lat * _smoothstep(0.35, 0.75, w_upperarm)

        # 8. FOREARMS
        if w_lowerarm > 0.35 and w_hand < 0.35:
            cap = _capsule_t(p, forearm_a, forearm_b, 0.058, feather=0.40)
            zones["forearms"][i] = cap * _smoothstep(0.35, 0.75, w_lowerarm)

        # 9. LATS (classic athletic V-taper teardrop wings from mid-spine up/out to armpit)
        if w_torso > 0.45 and w_upperarm < 0.35:
            # Diagonal teardrop wing angled outward toward armpit
            wing = _ellipsoid(p, (0.128, 0.068, 1.245), (0.085, 0.105, 0.145), rot_y=-0.32, feather=0.42)
            # Keep clean spine channel and wrap around side ribs slightly
            spine_cut = _smoothstep(0.032, 0.062, ax)
            back_side = _smoothstep(-0.22, 0.25, ny)
            zones["lats"][i] = wing * spine_cut * back_side

        # 10. UPPER TRAPS (diamond hood from neck base out to acromion)
        if (w_clav + w_torso + w_neck) > 0.35 and w_upperarm < 0.25:
            m = _ellipsoid(p, (0.082, 0.025, 1.500), (0.095, 0.095, 0.068), rot_y=0.35, feather=0.42)
            zones["upper_traps"][i] = m * _smoothstep(0.05, 0.45, max(nz, ny))

        # 11. MID BACK / RHOMBOIDS (sculpted diamond between scapulae)
        if w_torso > 0.45 and w_upperarm < 0.25:
            m = _ellipsoid(p, (0.065, 0.088, 1.345), (0.072, 0.085, 0.105), rot_y=-0.12, feather=0.42)
            zones["mid_back_rhomboids"][i] = m * _smoothstep(0.30, 0.70, ny)

        # 12. LOWER BACK (erector spinae twin columns)
        if w_torso > 0.45:
            m = _ellipsoid(p, (0.048, 0.072, 1.115), (0.052, 0.075, 0.108), feather=0.42)
            zones["lower_back"][i] = m * _smoothstep(0.32, 0.72, ny)

        # 13. ABS (sculpted rectus abdominis taper)
        if w_torso > 0.45:
            m = _ellipsoid(p, (0.038, -0.105, 1.130), (0.056, 0.085, 0.135), feather=0.40)
            zones["abs"][i] = m * _smoothstep(-0.32, -0.72, ny)

        # 14. OBLIQUES
        if w_torso > 0.45:
            m = _ellipsoid(p, (0.125, -0.045, 1.125), (0.055, 0.085, 0.120), rot_y=-0.15, feather=0.42)
            zones["obliques"][i] = m * _smoothstep(0.22, -0.25, ny)

        # 15. GLUTES (sculpted rounded gluteus maximus)
        if (w_pelvis + w_thigh) > 0.40:
            m = _ellipsoid(p, (0.095, 0.095, 0.905), (0.092, 0.095, 0.105), feather=0.42)
            cleft = _smoothstep(0.012, 0.028, ax)
            zones["glutes"][i] = m * cleft * _smoothstep(0.22, 0.65, ny)

        # 16. QUADS (teardrop anterior thigh)
        if w_thigh > 0.45 and w_calf < 0.30:
            m = _ellipsoid(p, (0.128, -0.055, 0.740), (0.082, 0.095, 0.185), rot_y=0.08, feather=0.40)
            zones["quads"][i] = m * _smoothstep(0.18, -0.28, ny) * _smoothstep(0.45, 0.80, w_thigh)

        # 17. HAMSTRINGS (posterior thigh)
        if w_thigh > 0.45 and w_calf < 0.30:
            m = _ellipsoid(p, (0.126, 0.068, 0.705), (0.075, 0.092, 0.155), feather=0.40)
            zones["hamstrings"][i] = m * _smoothstep(0.22, 0.62, ny) * _smoothstep(0.45, 0.80, w_thigh)

        # 18. CALVES (gastrocnemius diamond)
        if w_calf > 0.45:
            m = _ellipsoid(p, (0.175, 0.045, 0.355), (0.062, 0.075, 0.125), feather=0.40)
            zones["calves"][i] = m * _smoothstep(-0.12, 0.32, ny) * _smoothstep(0.45, 0.80, w_calf)

    return zones


def _create_obsidian_material():
    """Matte obsidian athletic shader with sculptural cyan/cobalt muscle glow (AgX-tuned)."""
    mat = bpy.data.materials.new(name="ObsidianMannequinMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1050, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (700, 0)
    bsdf.inputs["Metallic"].default_value = 0.14
    bsdf.inputs["Coat Weight"].default_value = 0.06
    bsdf.inputs["Coat Roughness"].default_value = 0.35

    # Per-vertex Color Attribute 'muscle_glow' (R=primary, G=secondary, B=shorts)
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "muscle_glow"
    attr.location = (-700, 120)

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-460, 120)
    nt.links.new(attr.outputs["Color"], sep.inputs["Color"])

    # Roughness: 0.48 matte ceramic obsidian body, 0.76 matte compression shorts
    mix_rough = nt.nodes.new("ShaderNodeMix")
    mix_rough.data_type = "FLOAT"
    mix_rough.location = (360, -240)
    mix_rough.inputs["A"].default_value = 0.46
    mix_rough.inputs["B"].default_value = 0.78
    nt.links.new(sep.outputs["Blue"], mix_rough.inputs["Factor"])
    nt.links.new(mix_rough.outputs["Result"], bsdf.inputs["Roughness"])

    # Fresnel facing rim so dark obsidian silhouette has crisp sculptural edge separation
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.22
    lw.location = (-460, -180)

    ramp_rim = nt.nodes.new("ShaderNodeValToRGB")
    ramp_rim.location = (-200, -180)
    ramp_rim.color_ramp.elements[0].position = 0.30
    ramp_rim.color_ramp.elements[0].color = (0.022, 0.027, 0.038, 1.0)  # Deep obsidian charcoal
    ramp_rim.color_ramp.elements[1].position = 0.90
    ramp_rim.color_ramp.elements[1].color = (0.080, 0.105, 0.148, 1.0)  # Cool slate athletic rim
    nt.links.new(lw.outputs["Facing"], ramp_rim.inputs["Fac"])

    # Compression shorts dark matte charcoal zone
    mix_shorts = nt.nodes.new("ShaderNodeMix")
    mix_shorts.data_type = "RGBA"
    mix_shorts.location = (80, -120)
    mix_shorts.inputs["B"].default_value = (0.008, 0.010, 0.014, 1.0)
    nt.links.new(sep.outputs["Blue"], mix_shorts.inputs["Factor"])
    nt.links.new(ramp_rim.outputs["Color"], mix_shorts.inputs["A"])

    # Base color tint on highlighted muscles
    mix_sec_col = nt.nodes.new("ShaderNodeMix")
    mix_sec_col.data_type = "RGBA"
    mix_sec_col.location = (260, 40)
    mix_sec_col.inputs["B"].default_value = (0.03, 0.16, 0.72, 1.0)
    nt.links.new(sep.outputs["Green"], mix_sec_col.inputs["Factor"])
    nt.links.new(mix_shorts.outputs["Result"], mix_sec_col.inputs["A"])

    mix_pri_col = nt.nodes.new("ShaderNodeMix")
    mix_pri_col.data_type = "RGBA"
    mix_pri_col.location = (440, 80)
    mix_pri_col.inputs["B"].default_value = (0.00, 0.65, 0.88, 1.0)
    nt.links.new(sep.outputs["Red"], mix_pri_col.inputs["Factor"])
    nt.links.new(mix_sec_col.outputs["Result"], mix_pri_col.inputs["A"])
    nt.links.new(mix_pri_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Sculptural 3D modulation inside glow (keeps real 3D form & shading inside glowing cyan!)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.25
    ao.location = (-200, 440)

    ao_map = nt.nodes.new("ShaderNodeMapRange")
    ao_map.location = (0, 440)
    ao_map.inputs["From Min"].default_value = 0.25
    ao_map.inputs["From Max"].default_value = 1.0
    ao_map.inputs["To Min"].default_value = 0.50
    ao_map.inputs["To Max"].default_value = 1.15
    nt.links.new(ao.outputs["AO"], ao_map.inputs["Value"])

    # AgX-calibrated saturation strengths (deep jewel-like electric cyan #00E5FF)
    pri_strength = nt.nodes.new("ShaderNodeValue")
    pri_strength.name = "PrimaryGlowStrength"
    pri_strength.outputs[0].default_value = 1.65
    pri_strength.location = (-200, 300)

    sec_strength = nt.nodes.new("ShaderNodeValue")
    sec_strength.name = "SecondaryGlowStrength"
    sec_strength.outputs[0].default_value = 0.78
    sec_strength.location = (-200, 190)

    mul_pri = nt.nodes.new("ShaderNodeMath")
    mul_pri.operation = "MULTIPLY"
    mul_pri.location = (40, 300)
    nt.links.new(sep.outputs["Red"], mul_pri.inputs[0])
    nt.links.new(pri_strength.outputs["Value"], mul_pri.inputs[1])

    mul_sec = nt.nodes.new("ShaderNodeMath")
    mul_sec.operation = "MULTIPLY"
    mul_sec.location = (40, 180)
    nt.links.new(sep.outputs["Green"], mul_sec.inputs[0])
    nt.links.new(sec_strength.outputs["Value"], mul_sec.inputs[1])

    add_em = nt.nodes.new("ShaderNodeMath")
    add_em.operation = "ADD"
    add_em.location = (240, 260)
    nt.links.new(mul_pri.outputs["Value"], add_em.inputs[0])
    nt.links.new(mul_sec.outputs["Value"], add_em.inputs[1])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = "MULTIPLY"
    mul_ao.location = (440, 280)
    nt.links.new(add_em.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao_map.outputs["Result"], mul_ao.inputs[1])
    nt.links.new(mul_ao.outputs["Value"], bsdf.inputs["Emission Strength"])

    # Vivid Electric Cyan (#00E5FF) primary vs Royal Cobalt (#3B82F6) secondary
    mix_em_col = nt.nodes.new("ShaderNodeMix")
    mix_em_col.data_type = "RGBA"
    mix_em_col.location = (440, 420)
    mix_em_col.inputs["A"].default_value = (0.03, 0.22, 1.00, 1.0)
    mix_em_col.inputs["B"].default_value = (0.00, 0.62, 0.95, 1.0)
    nt.links.new(sep.outputs["Red"], mix_em_col.inputs["Factor"])
    nt.links.new(mix_em_col.outputs["Result"], bsdf.inputs["Emission Color"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_armature(bverts, groups_verts):
    rig_path = os.path.join(ASSETS_DIR, "rig.game_engine.json")
    rig_data = json.load(open(rig_path, "r"))

    def resolve_point(spec):
        strat = spec["strategy"]
        if strat == "CUBE":
            idxs = groups_verts[spec["cube_name"]]
            v = Vector((0.0, 0.0, 0.0))
            for idx in idxs:
                v += bverts[idx]
            return v / len(idxs)
        elif strat == "MEAN":
            idxs = spec["vertex_indices"]
            v = Vector((0.0, 0.0, 0.0))
            for idx in idxs:
                v += bverts[idx]
            return v / len(idxs)
        else:
            p = spec["default_position"]
            return Vector((p[0], p[1], p[2]))

    arm_data = bpy.data.armatures.new("MannequinArmature")
    arm_obj = bpy.data.objects.new("MannequinArmature", arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = {}
    for bname, bspec in rig_data.items():
        eb = arm_data.edit_bones.new(bname)
        head = resolve_point(bspec["head"])
        tail = resolve_point(bspec["tail"])
        if (tail - head).length < 0.005:
            tail = head + Vector((0.0, 0.0, 0.05))
        eb.head = head
        eb.tail = tail
        eb.roll = bspec.get("roll", 0.0)
        edit_bones[bname] = eb

    for bname, bspec in rig_data.items():
        pname = bspec.get("parent", "")
        if pname and pname in edit_bones:
            edit_bones[bname].parent = edit_bones[pname]
            edit_bones[bname].use_connect = False

    bpy.ops.object.mode_set(mode="OBJECT")

    joints = {}
    for gname, idxs in groups_verts.items():
        if gname.startswith("joint-"):
            v = Vector((0.0, 0.0, 0.0))
            for idx in idxs:
                v += bverts[idx]
            joints[gname] = v / len(idxs)

    return arm_obj, joints


def _attach_athletic_sneakers(arm_obj, joints):
    """Attach sleek low-profile obsidian training sneakers directly to foot_l / foot_r bones."""
    shoe_mat = bpy.data.materials.new("ObsidianSneakerMat")
    shoe_mat.use_nodes = True
    bsdf = shoe_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.015, 0.018, 0.024, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.62
    bsdf.inputs["Metallic"].default_value = 0.08

    sole_mat = bpy.data.materials.new("SneakerSoleMat")
    sole_mat.use_nodes = True
    sbsdf = sole_mat.node_tree.nodes.get("Principled BSDF")
    sbsdf.inputs["Base Color"].default_value = (0.035, 0.042, 0.055, 1.0)
    sbsdf.inputs["Roughness"].default_value = 0.58

    for side, j_ank, j_toe in (("l", "joint-l-ankle", "joint-l-foot-1"), ("r", "joint-r-ankle", "joint-r-foot-1")):
        ank = joints[j_ank]
        toe = joints[j_toe]
        center = Vector(((ank.x + toe.x) * 0.5, (ank.y + toe.y) * 0.5 - 0.008, 0.040))

        # Sculpted sleek training shoe upper
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, radius=1.0, location=center)
        upper = bpy.context.active_object
        upper.name = f"SneakerUpper_{side}"
        upper.scale = (0.050, 0.135, 0.040)
        bpy.ops.object.transform_apply(scale=True)
        for v in upper.data.vertices:
            wz = v.co.z + center.z
            if wz < 0.015:
                v.co.z = 0.015 - center.z
        upper.data.polygons.foreach_set("use_smooth", [True] * len(upper.data.polygons))
        upper.data.materials.append(shoe_mat)

        # Low-profile athletic midsole
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=1.0, depth=0.016, location=(center.x, center.y, 0.008))
        sole = bpy.context.active_object
        sole.name = f"SneakerSole_{side}"
        sole.scale = (0.052, 0.138, 1.0)
        bpy.ops.object.transform_apply(scale=True)
        bev = sole.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.005
        bev.segments = 2
        sole.data.polygons.foreach_set("use_smooth", [True] * len(sole.data.polygons))
        sole.data.materials.append(sole_mat)

        # Parent both to foot bone in rest space
        for part in (upper, sole):
            part.parent = arm_obj
            part.parent_type = "BONE"
            part.parent_bone = f"foot_{side}"
            # Compensate bone parent matrix so world position stays exact
            bone = arm_obj.data.bones[f"foot_{side}"]
            bone_world = arm_obj.matrix_world @ bone.matrix_local
            # In Blender, BONE parenting puts child origin at bone TAIL
            tail_mat = bone_world.copy()
            tail_mat.translation = arm_obj.matrix_world @ bone.tail_local
            part.matrix_parent_inverse = tail_mat.inverted()


def build_mannequin(primary_muscles=(), secondary_muscles=(), with_sneakers=True):
    """Build the rigged athletic obsidian mannequin with 18 feathered muscle highlight zones."""
    bverts, body_faces, groups_verts = _load_morphed_makehuman()

    n_body_verts = 13380
    body_verts = [bverts[i] for i in range(n_body_verts)]

    mesh = bpy.data.meshes.new("ObsidianMannequinMesh")
    mesh.from_pydata([tuple(v) for v in body_verts], [], body_faces)
    mesh.update()

    # Smooth fine face/groin crease geometry into clean sculptural obsidian mannequin planes
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    smooth_verts = []
    for v in bm.verts:
        co = v.co
        if co.z > 1.56 and co.y < -0.055 and abs(co.x) < 0.068:
            smooth_verts.append(v)
        elif 0.84 < co.z < 1.00 and abs(co.x) < 0.080 and co.y < 0.05:
            smooth_verts.append(v)
    if smooth_verts:
        for _ in range(5):
            bmesh.ops.smooth_vert(bm, verts=smooth_verts, factor=0.55, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    obj = bpy.data.objects.new("ObsidianMannequin", mesh)
    bpy.context.scene.collection.objects.link(obj)

    arm_obj, joints = _build_armature(bverts, groups_verts)

    weights_path = os.path.join(ASSETS_DIR, "weights.game_engine.json")
    weights_json = json.load(open(weights_path, "r"))["weights"]
    v_bone_weights = [{} for _ in range(n_body_verts)]

    for bname, pairs in weights_json.items():
        vg = obj.vertex_groups.new(name=bname)
        for vidx, w in pairs:
            if vidx < n_body_verts and w > 0.0:
                vg.add([vidx], w, "REPLACE")
                v_bone_weights[vidx][bname] = w

    obj.parent = arm_obj
    arm_mod = obj.modifiers.new(name="Armature", type="ARMATURE")
    arm_mod.object = arm_obj
    arm_mod.use_deform_preserve_volume = True

    subsurf = obj.modifiers.new(name="Subsurf", type="SUBSURF")
    subsurf.levels = 1
    subsurf.render_levels = 1

    zones = _compute_muscle_weights(mesh, v_bone_weights, joints)

    pri_set = set(primary_muscles)
    sec_set = set(secondary_muscles) - pri_set

    pri_raw = [max((zones[m][i] for m in pri_set if m in zones), default=0.0) for i in range(n_body_verts)]
    sec_raw = [max((zones[m][i] for m in sec_set if m in zones), default=0.0) for i in range(n_body_verts)]

    # Laplacian smooth active masks so edges flow seamlessly with quad topology
    if pri_set:
        pri_raw = _laplacian_smooth_weights(mesh, pri_raw, iterations=3, strength=0.55)
    if sec_set:
        sec_raw = _laplacian_smooth_weights(mesh, sec_raw, iterations=3, strength=0.55)

    color_attr = mesh.color_attributes.new(name="muscle_glow", type="FLOAT_COLOR", domain="POINT")

    for i, v in enumerate(mesh.vertices):
        pri = min(1.0, pri_raw[i] * 1.15)
        sec = min(1.0, sec_raw[i] * 1.10) * (1.0 - pri)
        # Sleek athletic compression shorts from mid-thigh (0.74m) to waist (1.01m), yielding when leg muscles glow
        shorts = _smoothstep(0.73, 0.75, v.co.z) * (1.0 - _smoothstep(1.00, 1.02, v.co.z)) * (1.0 - max(pri, sec))
        color_attr.data[i].color = (pri, sec, shorts, 1.0)

    mat = _create_obsidian_material()
    obj.data.materials.append(mat)

    if with_sneakers:
        _attach_athletic_sneakers(arm_obj, joints)

    return arm_obj, obj, joints, mat


def keyframe_muscle_pulse(mat, keyframes):
    """Keyframe PrimaryGlowStrength on the Obsidian material. keyframes = [(frame, strength), ...]."""
    val_node = mat.node_tree.nodes.get("PrimaryGlowStrength")
    if not val_node:
        return
    for frame, strength in keyframes:
        val_node.outputs[0].default_value = strength
        val_node.outputs[0].keyframe_insert(data_path="default_value", frame=frame)
    if mat.node_tree.animation_data and mat.node_tree.animation_data.action:
        for fc in mat.node_tree.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"
