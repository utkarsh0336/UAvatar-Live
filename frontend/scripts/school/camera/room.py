# The practice pictures of the classroom camera (module 10): invented grown-ups in a room, built here out of balls and rods. No photo, no foreign model, no real person, no child.
#   "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -P frontend/scripts/school/camera/room.py -- page <folder>       the pictures of the page /camera
#   ... -- tune <folder>       other people, seats and lenses, to find the borders of the counting
#   ... -- measure <folder>    others again, to measure it
#   ... -- heads-tune <folder>, heads <folder>    one person before the own device, with the head turned so and so far, some with a phone: for the direction of a head
#   ... -- waves-tune <folder>, waves <folder>                         the same with a hand beside the head
#   ... -- rows-tune <folder>, rows <folder>      a class of five to seven, each head turned another way: how many look to the front
# Each picture is written with what is really in it: <folder>/truth.json, {"file": {"people": n, "hands": n}}. A picture that is there already is not made again.
# "heads" has for each person [degrees to the side, degrees down] as the camera sees the head, "phone" says whether one is in a hand.
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

kind, folder = sys.argv[sys.argv.index("--") + 1:][:2]
out = Path(folder)
out.mkdir(parents=True, exist_ok=True)

SKIN = [(.62, .36, .24), (.75, .50, .36), (.42, .23, .14), (.23, .12, .07), (.68, .42, .29)]
HAIR = [(.03, .02, .015), (.10, .05, .025), (.28, .16, .07), (.35, .34, .33), (.015, .012, .012)]
SHIRT = [(.05, .14, .36), (.42, .07, .10), (.06, .27, .18), (.62, .58, .50), (.23, .12, .33), (.60, .32, .06), (.09, .10, .12)]


def material(name, colour, rough=.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (*colour, 1), rough
    return m


def ball(at, radii, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=at, rotation=turn)
    o = bpy.context.object
    o.scale = radii
    return o


def rod(a, b, thick, thin=None):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=thick, radius2=thin or thick, depth=(b - a).length, location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode, o.rotation_quaternion = "QUATERNION", (b - a).to_track_quat("Z", "Y")
    return [o, ball(a, (thick,) * 3), ball(b, (thin or thick,) * 3)]


def one(parts, mat, voxel=.011, smooth=10):
    """Many balls and rods become one smooth body."""
    flat = [o for p in parts for o in (p if isinstance(p, list) else [p])]
    bpy.ops.object.select_all(action="DESELECT")
    for o in flat:
        o.select_set(True)
    bpy.context.view_layer.objects.active = flat[0]
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if voxel:
        r = o.modifiers.new("one", "REMESH")
        r.mode, r.voxel_size = "VOXEL", voxel
        s = o.modifiers.new("smooth", "SMOOTH")
        s.iterations, s.factor = smooth, .5
    bpy.ops.object.shade_smooth()
    o.data.materials.clear()
    o.data.materials.append(mat)
    return o


def box(at, size, mat, bevel=.008):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b = o.modifiers.new("edge", "BEVEL")
    b.width, b.segments = bevel, 3
    o.data.materials.append(mat)
    return o


def hand(wrist, way, side, mat):
    """An open hand: the palm and five fingers. `way`: where the fingers point."""
    w, d = Vector(wrist), Vector(way).normalized()
    across = d.cross(Vector((0, 1, 0)))
    across = (across if across.length > .1 else Vector((1, 0, 0))).normalized() * side
    palm = w + d * .055
    parts = [rod(w, w + d * .035, .024, .028), ball(palm, (.043, .02, .045), d.to_track_quat("Z", "Y").to_euler())]
    for i, long in enumerate((.075, .086, .08, .062)):
        root = w + d * .085 + across * (i - 1.5) * .02
        parts.append(rod(root, root + d * long + across * (i - 1.5) * .008, .0095, .008))
    parts.append(rod(w + d * .035 - across * .03, w + d * .085 - across * .068, .012, .009))
    return one(parts, mat, .006, 4)


def person(x, y, look, chance, arms=("table", "table"), scale=1.0, turn=0.0):
    """Somebody who sits at a desk, x and y of the chair. arms (his right, his left): table, up, bent (a hand up beside the head), chin, lap."""
    skin = material("skin", look["skin"], .5)
    shirt, hair = material("shirt", look["shirt"], .85), material("hair", look["hair"], .55)
    c, s = math.cos(turn), math.sin(turn)
    at = lambda px, py, pz: Vector((x + (px * c - py * s) * scale, y + (px * s + py * c) * scale, .46 + (pz - .46) * scale))
    lean = chance.uniform(-.02, .04)
    torso = [ball(at(0, .02, .64), (.165 * scale, .12 * scale, .26 * scale)), ball(at(0, .012, .76), (.158 * scale, .112 * scale, .26 * scale)),
             ball(at(0, .01 - lean, .87), (.178 * scale, .112 * scale, .22 * scale)), rod(at(-.155, -lean, 1.0), at(.155, -lean, 1.0), .068 * scale), rod(at(0, -lean, .98), at(0, -lean, 1.06), .078 * scale, .062 * scale)]
    naked = [rod(at(0, -lean, 1.02), at(0, -.015 - lean, 1.14), .054 * scale, .052 * scale)]
    for side, does in zip((-1, 1), arms):
        shoulder = at(side * .185, -lean, 1.0)
        if does == "up":
            elbow, wrist = at(side * chance.uniform(.21, .27), -.09, 1.27), at(side * chance.uniform(.15, .25), -.13, 1.52)
        elif does == "bent":
            elbow, wrist = at(side * .33, -.13, 1.05), at(side * .29, -.2, 1.31)
        elif does == "chin":
            elbow, wrist = at(side * .19, -.33, .8), at(side * .075, -.17, 1.03)
        elif does == "wave":  # a hand beside the head, as somebody at a laptop holds it
            elbow, wrist = at(side * .33, -.08, .88), at(side * chance.uniform(.26, .34), -.14, chance.uniform(1.1, 1.24))
        elif does == "phone":
            elbow, wrist = at(side * .24, -.12, .8), at(side * .1, -.27, .9)
        elif does == "lap":
            elbow, wrist = at(side * .25, -.02, .74), at(side * .1, -.25, .62)
        else:
            elbow, wrist = at(side * .26, -.13, .77), at(side * chance.uniform(.06, .16), -.36, .795)
        torso += [rod(shoulder, elbow, .058 * scale, .046 * scale), rod(elbow, elbow + (wrist - elbow) * .93, .045 * scale, .034 * scale)]
        way = (wrist - elbow) if does != "table" else Vector((-side * .25, -1, -.05))
        hand(wrist, way if does not in ("chin", "phone") else Vector((-side * .1, -.1, 1)), side, skin)
        if does == "phone":  # its back is black with a lens, as the camera of the own device sees it
            slab, c_ = at(side * .085, -.3, .985), math.radians(-18)
            box(slab, (.074, .009, .152), material("phone", (.015, .016, .02), .22), .004).rotation_euler = (c_, 0, 0)
            ball(slab + Vector((side * .022, -.022, .052)), (.008, .004, .008)).data.materials.append(material("lens", (.2, .22, .26), .1))
    one(torso, shirt, .013, 12)
    # the head, turned a little: every one looks somewhere else
    h = at(0, -.03 - lean, 1.215)
    a, nod = turn + look["head"], look.get("nod", 0)
    ca, sa, cn, sn = math.cos(a), math.sin(a), math.cos(nod), math.sin(nod)
    scale *= 1.12  # the head, a little larger than the drawing of the body asks for
    flat = lambda px, py, pz: h + Vector((px * ca - py * sa, px * sa + py * ca, pz)) * scale
    on = lambda px, py, pz: flat(px, py * cn - (pz + .06) * sn, py * sn + (pz + .06) * cn - .06)  # a nod turns about the top of the neck
    naked += [ball(on(0, .005, .02), (.074 * scale, .09 * scale, .1 * scale), (nod, 0, a)), ball(on(0, -.022, -.05), (.056 * scale, .064 * scale, .064 * scale), (nod, 0, a)),
              rod(on(0, -.082, .02), on(0, -.1, -.014), .009 * scale, .014 * scale), ball(on(-.076, .008, 0), (.012, .02, .03), (nod, 0, a)), ball(on(.076, .008, 0), (.012, .02, .03), (nod, 0, a))]
    one(naked, skin, .007, 5)
    white, dark, lips = material("white", (.8, .8, .78), .25), material("dark", (.02, .013, .01), .3), material("lips", tuple(v * .75 if i else min(1, v * 1.1) for i, v in enumerate(look["skin"])), .45)
    for side in (-1, 1):
        ball(on(side * .029, -.0755, .022), (.0135 * scale, .009 * scale, .0085 * scale), (nod, 0, a)).data.materials.append(white)
        ball(on(side * .029, -.0815, .022), (.006 * scale, .005 * scale, .0062 * scale), (nod, 0, a)).data.materials.append(dark)
        for o in rod(on(side * .015, -.0855, .046), on(side * .046, -.0745, .0415), .0038 * scale, .0028 * scale):
            o.data.materials.append(hair)
    ball(on(0, -.079, -.045), (.024 * scale, .008 * scale, .0068 * scale), (nod, 0, a)).data.materials.append(lips)
    crown = [ball(on(0, .022, .045), (.082 * scale, .092 * scale, .092 * scale), (nod, 0, a)), ball(on(0, -.045, .096), (.056 * scale, .036 * scale, .026 * scale), (nod, 0, a))]
    if look["long"]:
        crown += [ball(on(0, .06, -.05), (.085 * scale, .05 * scale, .13 * scale), (nod, 0, a)), ball(on(-.07, .025, -.04), (.022, .04, .1), (nod, 0, a)), ball(on(.07, .025, -.04), (.022, .04, .1), (nod, 0, a))]
    one(crown, hair, .009, 5)


def looks(chance, n):
    """n people who do not look alike."""
    shirts = chance.sample(SHIRT, min(n, len(SHIRT)))
    return [{"skin": chance.choice(SKIN), "hair": chance.choice(HAIR), "shirt": shirts[i % len(shirts)], "long": chance.random() < .5, "head": chance.uniform(-.35, .35)} for i in range(n)]


def scene(name, people, lens=28, eye=(0, -3.3, 1.75), to=(0, .5, .98), light=1.0, seed=1, size=(1280, 720), rows=1):
    """people: (x, row, arms), or with a fourth: {"side": degrees, "down": degrees} of the head as the camera sees it. Writes the picture and what is in it."""
    file = out / f"{name}.png"
    truth[file.name] = {"people": len(people), "hands": sum(a in ("up", "bent") for p in people for a in p[2])}
    if any(len(p) > 3 for p in people):
        truth[file.name] |= {"heads": [[p[3]["side"], p[3]["down"]] for p in people], "phone": any("phone" in p[2] for p in people)}
    if file.exists():
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    chance = random.Random(seed)
    s = bpy.context.scene
    s.render.engine, s.cycles.samples, s.cycles.use_denoising = "CYCLES", 40, True
    s.render.resolution_x, s.render.resolution_y, s.render.filepath = *size, str(file)
    s.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("day")
    s.world, world.use_nodes = world, True
    world.node_tree.nodes["Background"].inputs[0].default_value, world.node_tree.nodes["Background"].inputs[1].default_value = (.85, .92, 1, 1), .55 * light
    wall, floor, wood, steel = material("wall", (.66, .66, .62), .9), material("floor", (.30, .22, .15), .5), material("wood", (.52, .36, .21), .45), material("steel", (.16, .17, .19), .35)
    box((0, 1.5, -.05), (9, 8, .1), floor)
    box((0, 4.3, 1.5), (9, .1, 3), wall)
    box((-3.6, 1.5, 1.5), (.1, 8, 3), wall)
    box((3.6, 1.5, 1.5), (.1, 8, 3), wall)
    box((-.9, 4.22, 1.65), (1.9, .04, 1.05), material("cork", (.42, .27, .15), .95))
    for i in range(5):
        box((-1.6 + i * .36, 4.19, 1.6 + .16 * (i % 2)), (.22, .01, .3), material("sheet", chance.choice([(.75, .72, .6), (.45, .6, .72), (.75, .55, .5), (.6, .72, .55)]), .8))
    box((1.9, 4.2, 1.7), (1.3, .04, 1.2), material("window", (.62, .78, .92), .2))
    for row in range(rows):
        for x in ((-1.35, 0, 1.35), (-2.03, -.68, .68, 2.03))[row % 2]:  # the second row sits between those of the first
            y = row * 1.35
            box((x, y - .42, .73), (1.15, .55, .035), wood)
            box((x, y - .66, .47), (1.09, .02, .46), wood)
            for dx in (-.5, .5):
                rod((x + dx, y - .42, 0), (x + dx, y - .42, .71), .02)[0].data.materials.append(steel)
            box((x + chance.uniform(-.4, .4), y - .45, .757), (.21, .15, .02), material("book", chance.choice(SHIRT), .7), .003)
            box((x, y + .24, .72), (.4, .03, .3), steel, .012)
            box((x, y + .05, .44), (.42, .4, .035), steel, .012)
    for (x, row, arms, *head), look in zip(people, looks(chance, len(people))):
        body = chance.uniform(-.12, .12)
        if head:  # from the camera: straight ahead is to it, and a camera that is higher or lower sees the head a little from there
            away, high = math.hypot(eye[0] - x, eye[1] - row * 1.35), eye[2] - 1.22
            look |= {"head": math.radians(head[0]["side"]) + math.atan2(eye[0] - x, -(eye[1] - row * 1.35)) - body, "nod": math.radians(head[0]["down"]) - math.atan2(high, away)}
        person(x, row * 1.35 + .02, look, chance, arms, chance.uniform(.95, 1.05), body)
    bpy.ops.object.light_add(type="AREA", location=(-2.6, -1.2, 2.9), rotation=(math.radians(38), 0, math.radians(-50)))
    bpy.context.object.data.energy, bpy.context.object.data.size = 130 * light, 2.4
    bpy.ops.object.light_add(type="AREA", location=(1.8, .3, 2.95))
    bpy.context.object.data.energy, bpy.context.object.data.size = 60 * light, 2.0
    bpy.ops.object.camera_add(location=eye)
    cam = bpy.context.object
    cam.rotation_mode, cam.rotation_quaternion, cam.data.lens, s.camera = "QUATERNION", (Vector(to) - Vector(eye)).to_track_quat("-Z", "Y"), lens, cam
    bpy.ops.render.render(write_still=True)
    print(f"made {file.name}: {truth[file.name]}", flush=True)


truth = {}
T, U, B, C, L, P, W = "table", "up", "bent", "chin", "lap", "phone", "wave"
if kind == "page":
    five = [(-1.38, 0), (.02, 0), (1.36, 0), (-.68, 1), (.7, 1)]
    scene("empty", [], rows=2)
    scene("one", [(0, 0, (U, T))], lens=34, seed=3, rows=2)
    scene("two", [(-.72, 0, (T, T)), (.74, 0, (T, U))], lens=32, seed=5, rows=2)
    scene("five", [(*p, a) for p, a in zip(five, [(U, T), (T, T), (T, U), (T, C), (B, T)])], seed=8, rows=2)
    scene("five-quiet", [(*p, a) for p, a in zip(five, [(T, T), (T, C), (T, T), (L, T), (T, T)])], seed=8, rows=2)
elif kind.startswith("heads"):
    chance = random.Random({"heads-tune": 11, "heads": 411}[kind])
    for side in (0, 0, 12, -14, 25, -27, 40, -42, 58, -60, 80, -85):
        for down in (0, 24) if abs(side) < 30 else (0,):
            phone = down and chance.random() < .6
            tilt = lambda n: n + chance.uniform(-4, 4)
            scene(f"s{side}d{down}{'p' if phone else ''}-{len(truth)}", [(0, 0, (T, P) if phone else chance.choice([(T, T), (L, T), (T, C)]), {"side": round(tilt(side)), "down": round(tilt(down))})], size=(640, 360),
                  lens=chance.choice([24, 28, 31]), eye=(chance.uniform(-.08, .08), chance.uniform(-.85, -.6), chance.uniform(1.08, 1.34)), to=(0, 0, 1.13), light=chance.choice([.5, 1, 1.3]), seed=chance.randrange(10**6))
    for down in (-22, 38, 48):  # up to the ceiling; deep down, as when somebody writes
        for again in (0, 1):
            scene(f"s0d{down}-{len(truth)}", [(0, 0, (T, T), {"side": round(chance.uniform(-8, 8)), "down": down})], size=(640, 360), lens=chance.choice([24, 28]), eye=(0, chance.uniform(-.85, -.65), chance.uniform(1.1, 1.3)), to=(0, 0, 1.13), seed=chance.randrange(10**6))
elif kind.startswith("waves"):
    chance = random.Random({"waves-tune": 77, "waves": 477}[kind])
    for n in range(8):
        scene(f"w{n}", [(0, 0, (T, W) if n % 2 else (W, T), {"side": round(chance.uniform(-12, 12)), "down": round(chance.uniform(-4, 8))})], size=(640, 360), lens=chance.choice([20, 24]),
              eye=(chance.uniform(-.08, .08), chance.uniform(-.95, -.75), chance.uniform(1.1, 1.3)), to=(0, 0, 1.15), light=chance.choice([.6, 1, 1.3]), seed=chance.randrange(10**6))
elif kind.startswith("rows"):
    chance = random.Random({"rows-tune": 23, "rows": 523}[kind])
    seats = [(-1.38, 0), (0, 0), (1.36, 0), (-.68, 1), (.68, 1), (-2.03, 1), (2.03, 1)]
    for again in range(10):
        places = sorted(chance.sample(seats, chance.choice([5, 6, 7])), key=lambda p: p[1])
        heads = [{"side": round(chance.choice([0, 0, 0, 1, -1, 1, -1]) * chance.uniform(48, 85) + chance.uniform(-12, 12)), "down": round(chance.choice([0, 0, 0, 32]) + chance.uniform(-5, 5))} for _ in places]
        scene(f"c{again}", [(x + chance.uniform(-.1, .1), r, chance.choice([(T, T), (T, T), (T, U), (L, T)]), h) for (x, r), h in zip(places, heads)], lens=chance.choice([24, 28]), eye=(chance.uniform(-.5, .5), chance.uniform(-3.6, -3.1), chance.uniform(1.5, 1.9)),
              light=chance.choice([.6, 1, 1.3]), seed=chance.randrange(10**6), size=(1280, 720), rows=2)
else:  # tune: to find the borders of counter.ts with; measure: never looked at before the borders were fixed
    chance = random.Random({"tune": 7, "measure": 2026}[kind])
    seats = [(-1.38, 0), (0, 0), (1.36, 0), (-.68, 1), (.68, 1), (-2.03, 1), (2.03, 1)]
    for n in (0, 1, 2, 5):
        for hands in range(0, min(n, 3) + 1):
            for again in range(1 if n == 0 or kind == "tune" else 3):
                places = sorted(chance.sample(seats[:5] if n < 5 else seats, n), key=lambda p: p[1])
                up = set(chance.sample(range(n), hands))
                arms = [chance.choice([(U, T), (T, U), (U, T), (T, B)]) if i in up else chance.choice([(T, T), (T, C), (L, T), (T, T)]) for i in range(n)]
                scene(f"p{n}h{hands}-{again + 1}", [(x + chance.uniform(-.12, .12), r, a) for (x, r), a in zip(places, arms)], lens=chance.choice([24, 28, 32]),
                      eye=(chance.uniform(-.9, .9), chance.uniform(-3.7, -3.0), chance.uniform(1.5, 2.1)), light=chance.choice([.55, 1, 1.3]), seed=chance.randrange(10**6), size=(960, 540), rows=2)
(out / "truth.json").write_text(json.dumps(truth, indent=1), "utf-8")
