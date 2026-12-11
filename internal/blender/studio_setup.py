import math
import bpy
from mathutils import Vector


def setup_obsidian_studio(res=640, samples=18, fps=24, frame_end=48):
    """Configure dark obsidian athletic studio lighting, cyclorama floor, Cycles+OIDN, and subtle bloom."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Cycles CPU + Intel OpenImageDenoise (AVX-512)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 0
    scene.cycles.transparent_max_bounces = 2

    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frame_end
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    # AgX / Filmic tone mapping for rich deep obsidian blacks + crisp emissive glow
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.15

    # Deep obsidian studio world void (#06080C)
    world = bpy.data.worlds.new("ObsidianStudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.005, 0.007, 0.011, 1.0)
    bg.inputs["Strength"].default_value = 0.75

    # Matte reflective obsidian studio floor with radial vignette falloff
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=7.0, fill_type="NGON", location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "ObsidianStudioFloor"
    fmat = bpy.data.materials.new("ObsidianFloorMat")
    fmat.use_nodes = True
    fnt = fmat.node_tree
    fbsdf = fnt.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = (0.008, 0.010, 0.015, 1.0)
    fbsdf.inputs["Metallic"].default_value = 0.15
    fbsdf.inputs["Roughness"].default_value = 0.28
    fbsdf.inputs["Coat Weight"].default_value = 0.25
    fbsdf.inputs["Coat Roughness"].default_value = 0.22
    floor.data.materials.append(fmat)

    # Subtle glowing studio pedestal ring under athlete (Apple Fitness+ / Whoop floor accent)
    bpy.ops.mesh.primitive_torus_add(
        major_segments=96,
        minor_segments=12,
        major_radius=1.18,
        minor_radius=0.0035,
        location=(0, 0, 0.003),
    )
    ring = bpy.context.active_object
    ring.name = "StudioAccentRing"
    rmat = bpy.data.materials.new("AccentRingMat")
    rmat.use_nodes = True
    rbsdf = rmat.node_tree.nodes.get("Principled BSDF")
    rbsdf.inputs["Base Color"].default_value = (0.0, 0.85, 1.0, 1.0)
    rbsdf.inputs["Emission Color"].default_value = (0.0, 0.85, 1.0, 1.0)
    rbsdf.inputs["Emission Strength"].default_value = 1.6
    ring.data.materials.append(rmat)

    # Dramatic 3-point + top athletic studio lighting
    def add_area_light(name, loc, target, energy, size_x, size_y, color):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.energy = energy
        ldata.size = size_x
        ldata.size_y = size_y
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = Vector(loc)
        direction = Vector(target) - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lobj)
        return lobj

    # Soft cool-white front-right key light (sculpts anatomical form cleanly)
    add_area_light("KeyLight", (2.6, -2.8, 2.9), (0.0, 0.0, 1.05), energy=260, size_x=1.8, size_y=2.2, color=(0.94, 0.97, 1.0))
    # Subtle soft fill on left so dark obsidian muscles keep crisp form without crushing to black
    add_area_light("FillLight", (-2.9, -2.2, 2.0), (0.0, 0.0, 1.0), energy=85, size_x=2.2, size_y=2.0, color=(0.76, 0.86, 1.0))
    # Sharp electric-cyan left-rear rim kicker (edge-lights obsidian physique)
    add_area_light("CyanRim", (-2.2, 2.3, 2.4), (0.0, 0.0, 1.1), energy=280, size_x=0.8, size_y=2.2, color=(0.12, 0.85, 1.0))
    # Crisp crisp-white right-rear rim kicker (separates silhouette from void)
    add_area_light("WhiteRim", (2.2, 2.4, 2.5), (0.0, 0.0, 1.15), energy=220, size_x=0.8, size_y=2.2, color=(0.92, 0.95, 1.0))
    # Overhead top softbox (defines deltoids, traps, and equipment chrome highlights)
    add_area_light("TopSoftbox", (0.0, -0.3, 3.6), (0.0, 0.0, 1.0), energy=140, size_x=1.6, size_y=1.6, color=(0.95, 0.98, 1.0))

    # Subtle Compositor FOG_GLOW bloom so glowing cyan muscles have cinematic aura
    scene.use_nodes = True
    nt = scene.node_tree
    rl = nt.nodes.get("Render Layers")
    comp = nt.nodes.get("Composite")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 1.15
    glare.mix = -0.35  # Subtle controlled halo, never washed out
    glare.size = 7
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])

    return scene


def setup_camera(location, target, lens=52.0):
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("StudioCamera")
    cam_data.lens = lens
    cam_data.clip_start = 0.05
    cam_data.clip_end = 50.0
    cam = bpy.data.objects.new("StudioCamera", cam_data)
    cam.location = Vector(location)
    direction = Vector(target) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam
