# The room behind Sofia, rendered with Blender (free, on the own computer): a bright office with a window, a book shelf and a plant.
# It stands far behind her, so a camera with an open lens blurs it like in a real video call. Everything is modelled here; no photo and no foreign model is used.
# Usage: blender --background --factory-startup --python scripts/sofia/room.py -- <picture.png> [width] [samples]
import math
import random
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
out, width, samples = args[0], int(args[1]) if len(args) > 1 else 960, int(args[2]) if len(args) > 2 else 64  # all of it is out of focus: 960 pixels hold every detail
random.seed(5)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, color, rough=0.7, emit=0.0, noise=0.0, scale=8.0, metal=0.0, through=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if through:
        b.inputs["Subsurface Weight"].default_value = through
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    if noise:  # a slightly uneven colour, as on every real surface
        n, mix = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeMix")
        n.inputs["Scale"].default_value = scale
        mix.data_type = "RGBA"
        mix.inputs["A"].default_value = (*[c * (1 - noise) for c in color], 1)
        mix.inputs["B"].default_value = (*[min(1, c * (1 + noise)) for c in color], 1)
        links.new(n.outputs["Fac"], mix.inputs["Factor"])
        links.new(mix.outputs["Result"], b.inputs["Base Color"])
    return m


def box(name, mat, x, y, z, w, d, h, turn=0.0, round_=0.004):
    """A box with its middle at x, y and its foot at z. w to the right, d into the depth, h upwards."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + h / 2), rotation=(0, 0, turn))
    o = bpy.context.object
    o.name = name
    o.scale = (w, d, h)
    o.data.materials.append(mat)
    if round_:
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        e = o.modifiers.new("edge", "BEVEL")
        e.width, e.segments = round_, 2
    return o


# She stands at y = 0 and looks towards -y, where the camera is. The back wall is at y = 3.1.
wall = material("wall", (0.66, 0.565, 0.46), 0.85, noise=0.05, scale=2)
white = material("white", (0.86, 0.84, 0.8), 0.45)
wood = material("wood", (0.34, 0.2, 0.11), 0.5, noise=0.28, scale=5)
oak = material("oak", (0.5, 0.33, 0.19), 0.45, noise=0.2, scale=6)
floor = material("floor", (0.32, 0.22, 0.15), 0.4, noise=0.2, scale=4)
leaf = [material(f"leaf{i}", c, 0.42, through=0.12) for i, c in enumerate([(0.05, 0.16, 0.05), (0.08, 0.22, 0.07), (0.12, 0.28, 0.1)])]
pot = material("pot", (0.72, 0.66, 0.58), 0.6, noise=0.08)
linen = material("linen", (0.88, 0.85, 0.8), 0.9)
sky = material("sky", (0.86, 0.93, 1.0), 1, emit=3.4)
glow = material("glow", (1.0, 0.72, 0.42), 1, emit=16)
shade = material("shade", (0.95, 0.8, 0.6), 0.9, emit=2.2)
brass = material("brass", (0.6, 0.42, 0.2), 0.3, metal=1)

box("floor", floor, 0, 1.2, -1.42, 9, 9, 0.02, round_=0)
box("ceiling", white, 0, 1.2, 1.55, 9, 9, 0.02, round_=0)
# back wall with an opening for the window on the left
L, R, LOW, TOP = -2.16, -1.0, -0.45, 1.2
box("wall right", wall, (R + 4.5) / 2, 3.2, -1.4, 4.5 - R, 0.2, 2.95, round_=0)
box("wall left", wall, (L - 4.5) / 2, 3.2, -1.4, 4.5 + L, 0.2, 2.95, round_=0)
box("wall below", wall, (L + R) / 2, 3.2, -1.4, R - L, 0.2, LOW + 1.4, round_=0)
box("wall above", wall, (L + R) / 2, 3.2, TOP, R - L, 0.2, 1.55 - TOP, round_=0)
box("side", wall, -3.4, 0, -1.4, 0.1, 7, 2.95, round_=0)
box("side2", wall, 3.6, 0, -1.4, 0.1, 7, 2.95, round_=0)
box("sky", sky, (L + R) / 2, 4.2, -1.0, 4.4, 0.02, 3.4, round_=0)
for i, (w, h, c) in enumerate([(0.9, 0.9, (0.24, 0.36, 0.2)), (0.7, 0.6, (0.3, 0.42, 0.24)), (1.1, 0.45, (0.2, 0.3, 0.17))]):  # trees far outside
    box(f"tree{i}", material(f"tree{i}", c, 1, emit=0.9), -2.3 + i * 0.6, 4.05 - i * 0.03, -1.0, w, 0.02, h, round_=0.0)
for x in (L, (L + R) / 2, R):
    box("frame", white, x, 3.1, LOW, 0.055, 0.07, TOP - LOW)
for z in (LOW, 0.62, TOP - 0.05):
    box("frame", white, (L + R) / 2, 3.1, z, R - L, 0.06, 0.05)
box("sill", white, (L + R) / 2, 3.0, LOW - 0.04, R - L + 0.2, 0.26, 0.04)
for k in range(22):  # the curtain beside the window: soft folds
    box("curtain", linen, R + 0.06 + k * 0.019, 2.98 + 0.03 * math.sin(k * 1.25), -1.38, 0.03, 0.03, 2.75, round_=0.012)
box("skirting", white, 1.2, 3.08, -1.4, 7, 0.03, 0.1)

# the shelf on the right
SX, SW, SY = 1.72, 1.36, 2.86
for x in (SX - SW / 2, SX + SW / 2):
    box("shelf side", wood, x, SY, -1.4, 0.035, 0.32, 2.62)
box("shelf back", wood, SX, SY + 0.15, -1.4, SW, 0.015, 2.62, round_=0)
colors = [(0.16, 0.1, 0.3), (0.34, 0.27, 0.52), (0.36, 0.08, 0.06), (0.66, 0.57, 0.42), (0.05, 0.16, 0.18), (0.42, 0.25, 0.1), (0.78, 0.74, 0.66), (0.08, 0.11, 0.22), (0.24, 0.13, 0.26), (0.12, 0.2, 0.13), (0.7, 0.68, 0.64), (0.5, 0.42, 0.33)]
covers = [material(f"book{i}", c, 0.55, noise=0.1, scale=30) for i, c in enumerate(colors)]
for row in range(7):
    z = -1.36 + row * 0.42
    box("board", wood, SX, SY, z, SW, 0.31, 0.03)
    x, end = SX - SW / 2 + 0.03, SX + SW / 2 - 0.03
    while x < end - 0.05:
        if random.random() < 0.09:  # a gap, sometimes with a small thing in it
            if random.random() < 0.6 and x < end - 0.2:
                bpy.ops.mesh.primitive_uv_sphere_add(radius=0.055, location=(x + 0.08, SY - 0.04, z + 0.085))
                bpy.context.object.data.materials.append(random.choice([pot, brass, white]))
                bpy.ops.object.shade_smooth()
            x += 0.17
            continue
        w, h = random.uniform(0.018, 0.048), random.uniform(0.2, 0.33)
        lean = random.uniform(-0.02, 0.02) if random.random() < 0.85 else 0.16
        b = box("book", random.choice(covers), x + w / 2, SY - random.uniform(0.0, 0.04), z + 0.03, w, 0.2, h, round_=0.003)
        b.rotation_euler = (0, lean, 0)
        x += w + 0.002 + abs(lean) * 0.2

# a sideboard with a lamp and a plant between her and the shelf
box("sideboard", oak, 0.55, 2.75, -1.4, 1.25, 0.42, 0.74)
bpy.ops.mesh.primitive_cylinder_add(radius=0.014, depth=0.3, location=(0.43, 2.75, -0.5))
bpy.context.object.data.materials.append(brass)
bpy.ops.mesh.primitive_cone_add(radius1=0.16, radius2=0.11, depth=0.2, end_fill_type="NOTHING", location=(0.43, 2.75, -0.26))
bpy.context.object.data.materials.append(shade)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.035, location=(0.43, 2.75, -0.28))
bpy.context.object.data.materials.append(glow)


def plant(px, py, pz, size, leaves):
    bpy.ops.mesh.primitive_cone_add(radius1=0.09 * size, radius2=0.125 * size, depth=0.2 * size, location=(px, py, pz + 0.1 * size))
    bpy.context.object.data.materials.append(pot)
    bpy.ops.object.shade_smooth()
    for i in range(leaves):  # long bent leaves that grow out of the pot
        turn, steep, long_ = random.uniform(0, 2 * math.pi), random.uniform(0.25, 1.25), random.uniform(0.34, 0.62) * size
        points, faces, n = [], [], 9
        for k in range(n + 1):
            t = k / n
            r, h = long_ * t * math.sin(steep) * (0.7 + 0.5 * t), long_ * (t * math.cos(steep) * 1.25 - 0.55 * t * t * math.sin(steep)) + 0.17 * size
            half = 0.034 * size * math.sin(math.pi * min(1, 0.08 + t * 0.92)) ** 0.8 + 0.001
            cx, cy = math.cos(turn), math.sin(turn)
            points += [(r * cx - half * cy, r * cy + half * cx, h + half * 0.25), (r * cx, r * cy, h), (r * cx + half * cy, r * cy - half * cx, h + half * 0.25)]
            if k:
                a = 3 * k
                faces += [(a - 3, a - 2, a + 1, a), (a - 2, a - 1, a + 2, a + 1)]
        mesh = bpy.data.meshes.new("leaf")
        mesh.from_pydata(points, [], faces)
        o = bpy.data.objects.new("leaf", mesh)
        o.location = (px, py, pz)
        mesh.materials.append(random.choice(leaf))
        scene.collection.objects.link(o)
        for p in mesh.polygons:
            p.use_smooth = True


plant(0.93, 2.68, -0.66, 1.15, 34)
plant(-2.55, 2.35, -1.38, 1.9, 26)

# a picture on the wall above the sideboard; behind her head the wall stays empty
box("picture", oak, 0.68, 3.08, 0.2, 0.5, 0.03, 0.66)
box("paper", white, 0.68, 3.06, 0.23, 0.44, 0.02, 0.6, round_=0)
for i, c in enumerate([(0.45, 0.36, 0.62), (0.75, 0.6, 0.45), (0.3, 0.42, 0.45)]):
    box("shape", material(f"shape{i}", c, 0.8), 0.61 + i * 0.07, 3.045, 0.32 + i * 0.11, 0.21, 0.01, 0.17, round_=0.05)


def area(name, color, power, size, place, aim):
    light = bpy.data.lights.new(name, "AREA")
    light.color, light.energy, light.size = color, power, size
    o = bpy.data.objects.new(name, light)
    o.location = place
    d = [a - b for a, b in zip(aim, place)]
    o.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[1], d[0]) - math.pi / 2)
    scene.collection.objects.link(o)


area("day", (0.92, 0.96, 1.0), 95, 1.3, (-1.6, 2.75, 0.5), (0.4, 0.4, -0.5))
area("room", (1.0, 0.9, 0.78), 60, 2.4, (0.6, -0.6, 1.45), (0.5, 2.4, -0.4))
area("shelf light", (1.0, 0.84, 0.64), 14, 0.5, (1.7, 1.9, 1.4), (1.7, 2.9, 0.0))
world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.87, 0.82, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.25
scene.world = world

# The camera of a video call: 1.35 m in front of her, a portrait lens, the lens wide open and sharp on her eyes.
cam = bpy.data.cameras.new("camera")
cam.lens, cam.sensor_width = 48, 36
cam.dof.use_dof, cam.dof.focus_distance, cam.dof.aperture_fstop = True, 1.35, 1.1
cam.dof.aperture_blades = 0
o = bpy.data.objects.new("camera", cam)
o.location, o.rotation_euler = (0, -1.35, 0.02), (math.pi / 2, 0, 0)
scene.collection.objects.link(o)
scene.camera = o

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
scene.render.resolution_x, scene.render.resolution_y = width, width * 9 // 16
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = -0.05
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_depth = "16"
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("room written", out)
