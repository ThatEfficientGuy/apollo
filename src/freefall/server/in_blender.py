"""Runs inside Blender, not in Apollo (blender.py puts it in Blender's startup
folder, after a yes). Apollo writes one request in memory they share, and this
does it: only the actions listed in DO below, never code or a program. A whole
request is one step for Ctrl+Z. Nothing goes over the network."""

import ctypes
import hashlib
import json
import math
import mmap
import os
import types

import bmesh
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector, noise

try:
    with open(__file__, "rb") as _me:
        MADE = hashlib.sha256(_me.read()).hexdigest()[:16]
except (OSError, NameError):
    MADE = ""
SIZE = 1 << 20
CHANNEL = rf"Local\Apollo.Blender.{os.getpid()}"
MOST = 200  # objects told about, and made at most by one request
_shared = None


# ------------------------------------------------------------------- finding


def scene():
    return bpy.context.scene


def layer():
    return bpy.context.view_layer


def view():
    """The biggest 3D view: what the user looks at."""
    best = None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D" and (best is None or area.width * area.height > best["area"].width * best["area"].height):
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    best = {"window": window, "area": area, "region": region}
    return best


def there(**more):
    """Blender's own operators want to know in which view they are."""
    return bpy.context.temp_override(**{**(view() or {}), **more})


def named(name):
    ob = bpy.data.objects.get(str(name))
    if ob is None or ob.name not in layer().objects:
        raise ValueError(f"there is no “{name}”")
    return ob


def several(who):
    """Objects by name; a name can also be that of a group (a collection)."""
    out = []
    for name in who if isinstance(who, list) else [who]:
        group = None if name in bpy.data.objects else bpy.data.collections.get(str(name))
        out += [ob for ob in group.all_objects if ob.name in layer().objects] if group else [named(name)]
    if not out:
        raise ValueError(f"there is no “{who}”")
    return out


def tops(objects):
    """Those that are not moved along with another one of them."""
    return [ob for ob in objects if ob.parent not in objects]


def chosen(op):
    """The objects an action is about: by name, else the selected ones."""
    who = op.get("who")
    if who:
        return several(who)
    found = [ob for ob in layer().objects if ob.select_get()]
    if not found and layer().objects.active is not None:
        found = [layer().objects.active]
    if not found:
        raise ValueError("nothing is selected")
    return found


def box(objects):
    """The lowest and the highest corner of these objects together."""
    layer().update()
    deps = bpy.context.evaluated_depsgraph_get()
    points = []
    for ob in objects:
        seen = ob.evaluated_get(deps)
        shape = ob.type in {"MESH", "CURVE", "FONT", "SURFACE", "META"}
        points += [seen.matrix_world @ Vector(c) for c in seen.bound_box] if shape else [seen.matrix_world.translation]
    if not points:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    return Vector([min(p[i] for p in points) for i in range(3)]), Vector([max(p[i] for p in points) for i in range(3)])


def object_mode():
    """Objects are changed outside edit mode. The mode to go back to, or None."""
    active = layer().objects.active
    if active is None or active.mode == "OBJECT":
        return None
    was = active.mode
    with there(active_object=active, object=active):
        bpy.ops.object.mode_set(mode="OBJECT")
    return was


def only(objects):
    for ob in layer().objects:
        ob.select_set(False)
    for ob in objects:
        ob.hide_set(False)
        ob.select_set(True)
    if objects:
        layer().objects.active = objects[-1]


def three(value, plain=0.0):
    if value is None:
        return Vector((plain, plain, plain))
    if isinstance(value, (int, float)):
        return Vector((value, value, value))
    got = [float(v) for v in value][:3]
    return Vector(got + [got[-1]] * (3 - len(got)))


# -------------------------------------------------------------------- shapes


def _outline(kind):
    """The edge of a flat shape, 1 by 1, that is pulled up into a solid."""
    if kind == "star":
        return [(math.sin(i * math.pi / 5) * (0.5 if i % 2 == 0 else 0.2), math.cos(i * math.pi / 5) * (0.5 if i % 2 == 0 else 0.2)) for i in range(10)]
    if kind == "gear":
        return [(r * math.sin(a), r * math.cos(a)) for i in range(12) for r, a in [(r, 2 * math.pi * (i + d) / 12) for r, d in ((0.4, 0.0), (0.4, 0.42), (0.5, 0.52), (0.5, 0.9))]]
    if kind == "heart":
        turns = [i * 2 * math.pi / 48 for i in range(48)]
        return [(16 * math.sin(t) ** 3 / 32, (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 30) for t in turns]
    if kind == "arrow":
        return [(0, 0.5), (0.35, 0.05), (0.14, 0.05), (0.14, -0.5), (-0.14, -0.5), (-0.14, 0.05), (-0.35, 0.05)]
    return [(math.sin(i * math.pi / 3) * 0.5, math.cos(i * math.pi / 3) * 0.5) for i in range(6)]  # hexagon


def shape(kind, size, fine=32, tip=0.0, thin=0.15):
    """A mesh of this kind, exactly `size` wide, deep and high, around its
    middle. `tip`: how wide a cone is at its top, 0 to 1; `thin`: of a ring."""
    bm = bmesh.new()
    if kind == "cube":
        bmesh.ops.create_cube(bm, size=1)
    elif kind in ("sphere", "dome"):
        bmesh.ops.create_uvsphere(bm, u_segments=fine, v_segments=max(8, fine // 2), radius=0.5)
        if kind == "dome":
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(0, 0, -1), clear_outer=True, dist=1e-5)
            bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary])
    elif kind == "icosphere":
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    elif kind in ("cylinder", "cone", "pyramid"):
        sides = 4 if kind == "pyramid" else fine
        turned = Matrix.Rotation(math.pi / 4, 4, "Z") if kind == "pyramid" else Matrix()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides, radius1=0.5, radius2=0.5 if kind == "cylinder" else tip / 2, depth=1, matrix=turned)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    elif kind == "plane":
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    elif kind == "grid":
        bmesh.ops.create_grid(bm, x_segments=20, y_segments=20, size=0.5)
    elif kind == "circle":
        bmesh.ops.create_circle(bm, cap_ends=True, segments=fine, radius=0.5)
    elif kind == "monkey":
        bmesh.ops.create_monkey(bm)
    elif kind == "roof":
        at = [bm.verts.new(v) for v in ((-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5), (-0.5, 0, 0.5), (0.5, 0, 0.5))]
        for face in ((3, 2, 1, 0), (0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)):
            bm.faces.new([at[i] for i in face])
    elif kind in ("torus", "tube"):
        around, small = max(fine, 48), 24 if kind == "torus" else 4
        rows = []
        for i in range(around):
            a = 2 * math.pi * i / around
            if kind == "torus":
                ring = [(0.5 - thin + thin * math.cos(2 * math.pi * j / small), thin * math.sin(2 * math.pi * j / small)) for j in range(small)]
            else:
                ring = [(0.5, -0.5), (0.5, 0.5), (0.5 - thin * 0.67, 0.5), (0.5 - thin * 0.67, -0.5)]
            rows.append([bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for r, z in ring])
        for i in range(around):
            for j in range(small):
                bm.faces.new((rows[i][j], rows[(i + 1) % around][j], rows[(i + 1) % around][(j + 1) % small], rows[i][(j + 1) % small]))
    elif kind in ("star", "heart", "arrow", "hexagon", "gear"):
        low = [bm.verts.new((x, y, -0.5)) for x, y in _outline(kind)]
        high = [bm.verts.new((v.co.x, v.co.y, 0.5)) for v in low]
        bm.faces.new(low)
        bm.faces.new(high)
        for i in range(len(low)):
            j = (i + 1) % len(low)
            bm.faces.new((low[i], low[j], high[j], high[i]))
    else:
        bm.free()
        raise ValueError(f"I have no shape called {kind}")
    if kind not in ("plane", "grid", "circle"):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    low, high = (Vector([f(v.co[i] for v in bm.verts) for i in range(3)]) for f in (min, max))
    for v in bm.verts:
        v.co = Vector([(v.co[i] - (low[i] + high[i]) / 2) * (size[i] / (high[i] - low[i]) if high[i] - low[i] > 1e-6 else 1) for i in range(3)])
    mesh = bpy.data.meshes.new(kind.capitalize())
    bm.to_mesh(mesh)
    bm.free()
    if kind in ("sphere", "icosphere", "torus", "tube", "cylinder", "cone", "dome", "monkey"):
        round_off(mesh)
    return mesh


def rough(mesh, by):
    """Uneven, like a rock: the same every time."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if len(bm.verts) < 200:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    bm.normal_update()
    size = max(max(v.co) for v in bm.verts) or 1
    for v in bm.verts:
        v.co += v.normal * by * (noise.noise(v.co * (2.2 / size)) + 0.5 * noise.noise(v.co * (5 / size)))
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))


def round_off(mesh, smooth=True):
    """Smooth, but an edge of more than 40 degrees stays an edge."""
    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    if smooth and hasattr(mesh, "set_sharp_from_angle"):
        mesh.set_sharp_from_angle(angle=math.radians(40))
    mesh.update()


# --------------------------------------------------------------------- looks


def linear(colour):
    """"#FF8800" as Blender counts light."""
    raw = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in raw], 1.0)


def _principled(material):
    if not material.node_tree:
        material.use_nodes = True
    return next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


_LOOKS = {  # metal, rough, see-through, glow
    "metal": (1.0, 0.25, 0.0, 0.0), "shiny": (0.0, 0.08, 0.0, 0.0), "matte": (0.0, 1.0, 0.0, 0.0), "glass": (0.0, 0.0, 1.0, 0.0), "plastic": (0.0, 0.35, 0.0, 0.0), "glow": (0.0, 0.5, 0.0, 5.0),
}  # fmt: skip


def paint(ob, colour=None, look=None):
    if ob.type == "LIGHT":
        if colour:
            ob.data.color = linear(colour)[:3]
        return
    if not hasattr(ob.data, "materials"):
        raise ValueError(f"{ob.name} has no colour")
    material = ob.active_material
    if material is None or material.users > 1 or not material.is_editable:
        # Its own: another object with the same material keeps its colour.
        material = material.copy() if material is not None else bpy.data.materials.new(ob.name)
        if ob.data.materials:
            ob.active_material = material
        else:
            ob.data.materials.append(material)
    node = _principled(material)
    if node is None:
        raise ValueError(f"the material of {ob.name} is made in its own way")

    def put(value, *names):
        for name in names:
            if name in node.inputs:
                socket = node.inputs[name]
                for link in list(socket.links):
                    material.node_tree.links.remove(link)
                socket.default_value = value
                return

    if colour:
        put(linear(colour), "Base Color")
        material.diffuse_color = linear(colour)
    if look:
        metal, rough, through, glow = _LOOKS[look]
        put(metal, "Metallic")
        put(rough, "Roughness")
        put(through, "Transmission Weight", "Transmission")
        put(glow, "Emission Strength")
        material.metallic, material.roughness = metal, rough
    if look == "glow" or colour and node.inputs["Emission Strength"].default_value > 0:
        base = node.inputs["Base Color"].default_value
        put(tuple(base), "Emission Color", "Emission")


# ------------------------------------------------------------------- actions


def place(objects, op):
    """Where something goes, in one piece: "at" its middle, "on" top of
    something, "beside" something."""
    layer().update()
    low, high = box(objects)
    middle, want = (low + high) / 2, None
    if op.get("at") is not None:
        at = [None if v is None else float(v) for v in op["at"]] + [None, None, None]
        if op.get("on"):
            at[2] = None
        want = Vector([middle[i] if at[i] is None else at[i] for i in range(3)])
    if on := op.get("on"):
        floor = on == "floor"
        under = None if floor else box(several(on))
        want = want or (middle.copy() if floor else (under[0] + under[1]) / 2)
        want.z = (0.0 if floor else under[1].z) + (high.z - low.z) / 2
        want += Vector((float(op.get("across") or 0), float(op.get("deep_by") or 0), 0))
    if inner := op.get("inside"):
        a, b = box(several(inner))
        want = (a + b) / 2 + Vector((float(op.get("across") or 0), float(op.get("deep_by") or 0), float(op.get("up") or 0)))
    if beside := op.get("beside"):
        a, b = box(several(beside))
        side = op.get("side", "right")
        want = (a + b) / 2
        along = float(op.get("across") or 0)
        want += Vector((along, 0, 0)) if side in ("front", "back", "top", "bottom") else Vector((0, along, 0))
        axis, way = {"right": (0, 1), "left": (0, -1), "back": (1, 1), "front": (1, -1), "top": (2, 1), "bottom": (2, -1)}[side]
        half = (high[axis] - low[axis]) / 2
        gap = float(op.get("gap", 0.2 if axis < 2 else 0))
        want[axis] = b[axis] + gap + half if way > 0 else a[axis] - gap - half
        if axis < 2 and abs(a.z) < 1e-3:
            want.z = (high.z - low.z) / 2  # both stand on the floor
    if want is not None:
        shift(objects, want - middle)


def shift(objects, by):
    for ob in tops(objects):
        ob.matrix_world = Matrix.Translation(by) @ ob.matrix_world


_OUT = {"front": Vector((0, -1, 0)), "back": Vector((0, 1, 0)), "left": Vector((-1, 0, 0)), "right": Vector((1, 0, 0)), "top": Vector((0, 0, 1)), "bottom": Vector((0, 0, -1))}
_POINTS = {"cone", "cylinder", "pyramid", "tube", "dome"}  # their top looks away from what they are stuck on
_FLAT = {"star", "heart", "hexagon", "circle", "plane", "grid", "arrow", "text", "torus", "gear"}


def stick(ob, op):
    """Fastened to one side of another object, on its real surface: an eye on
    a round head, a door in a wall. "across" and "up" go from the middle."""
    targets, side, kind = several(op["stick"]), op.get("side", "front"), op.get("kind", "")
    out, across, up = _OUT[side], float(op.get("across") or 0), float(op.get("up") or 0)
    if kind in _POINTS or kind in _FLAT:
        turned = {"front": (90, 0, 0), "back": (90, 0, 180), "left": (90, 0, -90), "right": (90, 0, 90), "top": (0, 0, 0), "bottom": (180, 0, 0)}[side]
        ob.matrix_world = ob.matrix_world @ Euler([math.radians(d) for d in turned]).to_matrix().to_4x4()
    low, high = box(targets)
    middle = (low + high) / 2
    if side in ("top", "bottom"):
        spot = middle + Vector((across, up, 0))
    else:
        spot = middle + (Vector((across, 0, 0)) if side in ("front", "back") else Vector((0, across, 0))) + Vector((0, 0, up))
    reach = (high - low).length + 1
    start = spot + out * reach
    hit = None
    for target in targets:
        if target.type in {"MESH", "CURVE", "FONT"} and target != ob:
            seen = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
            back = seen.matrix_world.inverted_safe()
            ok, at, _normal, _face = seen.ray_cast(back @ start, (back.to_3x3() @ -out).normalized())
            at = seen.matrix_world @ at
            if ok and (hit is None or (at - start).length < (hit - start).length):
                hit = at
    if hit is None:
        hit = Vector([max(low[i], min(high[i], (spot + out * reach)[i])) for i in range(3)])
    layer().update()
    a, b = box([ob])
    thick = max(abs((b - a)[i] * out[i]) for i in range(3))
    sink = thick * (0.3 if kind in ("sphere", "icosphere") else 0.06) if thick > 1e-6 else -0.002
    if sideways := op.get("tilt"):  # raised or lowered around where it is fastened
        axis = Vector((0, 0, 1)).cross(out)
        turned = Matrix.Rotation(math.radians(-float(sideways)), 4, axis) if axis.length > 1e-6 else Matrix()
        ob.matrix_world = Matrix.Translation(hit) @ turned @ Matrix.Translation(out * (thick / 2 - sink) - (a + b) / 2) @ ob.matrix_world
        return
    ob.matrix_world = Matrix.Translation(hit + out * (thick / 2 - sink) - (a + b) / 2) @ ob.matrix_world


def twins(ob, op, new):
    """The same on the other side ("both"), or on four corners."""
    ref = op.get("stick") or (op.get("on") if op.get("on") != "floor" else None)
    middle = sum(box(several(ref)), Vector()) / 2 if ref else Vector()
    for ways in ((-1, 1),) if op["pair"] == "both" else ((-1, 1), (1, -1), (-1, -1)):
        flip = Matrix.Diagonal((*ways, 1)).to_4x4()
        more = copy_of(ob)
        here = Matrix.Translation(-middle) @ ob.matrix_world
        plain = here.to_3x3()
        for i in (0, 1):  # turned the other way round, not inside out
            if ways[i] < 0:
                mirror = Matrix.Diagonal([-1 if n == i else 1 for n in range(3)])
                plain = mirror @ plain @ mirror
        more.matrix_world = Matrix.Translation(middle + flip.to_3x3() @ here.translation) @ plain.to_4x4()
        new.append(more)


def turn(ob, degrees):
    centre = Matrix.Translation(ob.matrix_world.translation)
    ob.matrix_world = centre @ Euler([math.radians(d) for d in three(degrees)]).to_matrix().to_4x4() @ centre.inverted() @ ob.matrix_world


def add(op):
    kind, name = op["kind"], op.get("name")
    size = three(op.get("size"), 2.0 if kind not in ("text",) else 1.0)
    if kind == "text":
        data = bpy.data.curves.new(name or "Text", "FONT")
        data.body = str(op.get("text") or "Text")[:300]
        data.align_x = data.align_y = "CENTER"
        data.extrude = 0.05 if op.get("deep", True) else 0
        ob = bpy.data.objects.new(name or "Text", data)
        ob.scale = (size.x, size.x, size.x)
    elif kind == "empty":
        ob = bpy.data.objects.new(name or "Empty", None)
    elif kind == "camera":
        ob = bpy.data.objects.new(name or "Camera", bpy.data.cameras.new(name or "Camera"))
        scene().camera = scene().camera or ob
    elif kind in ("point", "sun", "spot", "area"):
        data = bpy.data.lights.new(name or kind.capitalize(), kind.upper())
        data.energy = float(op.get("power") or (3 if kind == "sun" else 500))
        ob = bpy.data.objects.new(name or kind.capitalize(), data)
        if kind == "area":
            data.size = size.x
    else:
        if kind in ("plane", "grid", "circle"):
            size.z = 0
        ob = bpy.data.objects.new(name or kind.capitalize(), shape(kind, size, int(op.get("sides") or 32), float(op.get("tip") or 0), min(0.24, max(0.01, float(op.get("thin") or 0.15)))))
        if op.get("rough"):
            rough(ob.data, float(op["rough"]))
    (bpy.context.collection or scene().collection).objects.link(ob)
    if op.get("turn"):
        layer().update()  # its size counts only from here on
        turn(ob, op["turn"])
        layer().update()
    if op.get("stick"):
        layer().update()
        stick(ob, op)
        layer().update()
    elif op.get("at") is None and not any(op.get(k) for k in ("on", "beside", "inside")):
        ob.location = scene().cursor.location if kind != "camera" else (7.36, -6.93, 4.96)
        layer().update()
    place([ob], op)
    if kind in ("camera", "sun", "spot", "area") and not op.get("turn"):
        layer().update()
        aim(ob, Vector(scene().cursor.location) if kind != "camera" else sum(box(solid() or [ob]), Vector()) / 2)
    if op.get("color") or op.get("look"):
        paint(ob, op.get("color"), op.get("look"))
    if op.get("bevel") and ob.type == "MESH":
        soften(ob, float(op["bevel"]))
    return ob


def solid():
    return [ob for ob in layer().objects if ob.type in {"MESH", "CURVE", "FONT", "SURFACE", "META"} and ob.visible_get()]


def aim(ob, at):
    way = at - ob.matrix_world.translation
    if way.length > 1e-6:
        spot = ob.matrix_world.translation.copy()
        ob.matrix_world = Matrix.Translation(spot) @ way.to_track_quat("-Z", "Y").to_matrix().to_4x4()


def soften(ob, width):
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments, m.limit_method = width, 3, "ANGLE"
    return m


def do_add(op, new):
    ob = add(op)
    new.append(ob)
    if op.get("pair") in ("both", "corners"):
        layer().update()
        twins(ob, op, new)
        return
    n = max(1, min(int(op.get("count") or 1), MOST))
    step = three(op["step"]) if op.get("step") else Vector((three(op.get("size"), 2.0).x * 1.25, 0, 0))
    for i in range(1, n):
        more = copy_of(ob)
        more.matrix_world = Matrix.Translation(step * i) @ ob.matrix_world
        new.append(more)


def do_thing(op, new):
    """Something made of parts (shapes.md), as one group."""
    names, made = {}, []
    before = {ob.name for ob in solid()}
    for part in op["parts"]:
        part = dict(part)
        for k in ("on", "stick", "inside", "beside", "who", "with"):
            if part.get(k) in names:
                part[k] = names[part[k]]
        ring, here = part.pop("ring", None), []
        DO[part["do"]](part, here if part["do"] == "add" else made)
        if ring:
            do_copy({"who": [ob.name for ob in here], "count": ring[0] - 1, "around": ring[1]}, here)
        if here:
            names[part.get("name")] = here[0].name
            made += here
        layer().update()
    if not op.get("place"):  # the things in a village stay groups of their own
        together(made, op["name"])
    low, high = box(made)
    tall = high.z - low.z
    by = float(op["high"]) / (tall if tall > 1e-4 else max(high - low)) if op.get("high") else float(op["size"]) / max(high - low) if op.get("size") else float(op.get("scale") or 1)
    if by != 1:
        resize(made, (by, by, by), Vector((0, 0, 0)))
    if op.get("turn"):
        spin(made, op["turn"])
    layer().update()
    if op.get("stick"):
        low, high = box(made)
        stood = bpy.data.objects.new("place", None)  # one point stands for all of it
        scene().collection.objects.link(stood)
        stood.location = ((low.x + high.x) / 2, (low.y + high.y) / 2, low.z)
        layer().update()
        stick(stood, op)
        layer().update()
        shift(made, stood.location - Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z)))
        bpy.data.objects.remove(stood, do_unlink=True)
        out = "y" if op.get("side", "front") in ("front", "back") else "x"
        within(made, several(op["stick"]), out)
        clear(made, before, several(op["stick"]), out)
        within(made, several(op["stick"]), out)
    elif op.get("at") is not None and not op.get("on"):
        x, y, z = [*op["at"], None, None][:3]
        shift(made, Vector((x or 0, y or 0, z or 0)))  # where it stands, not its middle
        if op.get("drop"):
            drop(made, before)
            clear(made, before)
    elif any(op.get(k) for k in ("on", "beside", "inside")):
        place(made, op)
        if not op.get("inside"):
            clear(made, before, several(op["on"]) if op.get("on") not in (None, "floor") else None)
    else:
        free(made, before)
    step = None
    if (n := max(1, min(int(op.get("count") or 1), 60))) > 1:
        low, high = box(made)
        step = op.get("step") or [(high.x - low.x) * 1.2, 0, 0]
        for more in groups(made, n - 1, {"step": step, "around": op.get("around"), "scatter": op.get("scatter")}):
            together(more, op["name"])
            made += more
    new += made


def together(objects, name):
    group = bpy.data.collections.new(name)
    scene().collection.children.link(group)
    for ob in objects:
        for home in list(ob.users_collection):
            home.objects.unlink(ob)
        group.objects.link(ob)
    return group


def free(made, before):
    """Not into what stands there already: to the right of it, and to the
    right of what stands there in turn."""
    for _ in range(40):
        if not aside(made, before):
            return


def aside(made, before):
    layer().update()
    low, high = box(made)
    old = []
    for ob in (bpy.data.objects[n] for n in before if n in bpy.data.objects):
        a, b = box([ob])
        if b.z - a.z > 0.1 * max(b.x - a.x, b.y - a.y) and all(a[i] < high[i] - 1e-4 and b[i] > low[i] + 1e-4 for i in range(3)):  # in the way, and no ground
            old.append(ob)
    if not old:
        return False
    old = [ob for ob in solid() if ob.name in before and any(ob == o or set(ob.users_collection) & set(o.users_collection) for o in old) and max(ob.dimensions) < 40]
    a, b, low, high = *box(old), *box(made)
    if all(low[i] < b[i] - 1e-4 and high[i] > a[i] + 1e-4 for i in range(3)):
        shift(made, Vector((b.x - low.x + max(0.2, (high.x - low.x) * 0.15), 0, 0)))
        return True
    return False


def within(made, wall, out):
    """A picture does not stick out over the edge of its wall."""
    layer().update()
    low, high, a, b = *box(made), *box(wall)
    by = [0.0, 0.0, 0.0]
    for i in ((0, 2) if out == "y" else (1, 2)):
        if (high[i] - low[i]) < (b[i] - a[i]) * 0.95:
            by[i] = max(0.0, a[i] - low[i]) - max(0.0, high[i] - b[i])
    shift(made, Vector(by))


def others(made, before):
    """The box of every other thing: all parts of a group together, no ground."""
    layer().update()
    found = {}
    for ob in solid():
        if ob.name in before and ob not in made and max(ob.dimensions) < 40:
            group = next((g.name for g in ob.users_collection if g != scene().collection and g.name != "Collection"), None)
            found.setdefault(group or (ob.name,), []).append(ob)
    return [(some, *box(some)) for some in found.values()]


def flat(a, b):
    return b.z - a.z <= 0.1 * max(b.x - a.x, b.y - a.y)


def drop(made, before):
    """Down, or up, to what is under it: the floor, a table, the ground."""
    low, high = box(made)
    middle = (low + high) / 2
    under = [b.z for _, a, b in others(made, before) if a.x <= middle.x <= b.x and a.y <= middle.y <= b.y and b.z <= low.z + 0.3]
    shift(made, Vector((0, 0, max(under, default=0.0) - low.z)))


def clear(made, before, on=None, still=None):
    """Not inside a neighbour: the nearest free spot, on the same table if it
    stands on one. `still`: it hangs on a wall, and may only go along it."""
    layer().update()
    low, high = box(made)
    near = [(a, b) for some, a, b in others(made, before) if not flat(a, b) and not (on and set(some) & set(on))]
    wide = [high[i] - low[i] for i in range(3)]
    slack = Vector([min(0.02, w * 0.05) for w in wide])

    def hits(by):
        return any(all(low[i] + by[i] < b[i] - slack[i] and high[i] + by[i] > a[i] + slack[i] for i in range(3)) for a, b in near)

    if not near or not hits((0, 0, 0)):
        return
    top = box(on) if on else None
    middle = (low + high) / 2
    step = max(min(wide[0], wide[1]) / 4 if not still else max(wide[0], wide[1]) / 6, 0.01)
    best, cost = None, 1e9
    for i in range(24):
        turn_by = i * math.pi / 12
        dear = 1.4 + 0.5 * math.sin(turn_by) if not still else 1.0  # rather in front than hidden behind
        for ring in range(1, 160):
            if ring * dear >= cost:
                break
            across, along = ring * step * math.cos(turn_by), ring * step * math.sin(turn_by)
            by = (across, 0, along) if still == "y" else (0, across, along) if still else (across, along, 0)
            if top and not all(top[0][k] <= middle[k] + by[k] <= top[1][k] for k in ((0, 2) if still == "y" else (1, 2) if still else (0, 1))):
                break
            if not hits(by):
                best, cost = by, ring * dear
                break
    if best:
        shift(made, Vector(best))


def resize(objects, by, foot=None):
    """Several objects as one, around their middle, or upwards from where they stand."""
    layer().update()
    low, high = box(objects)
    if foot is None:
        foot = (low + high) / 2
        if abs(low.z) < 1e-3 or len(objects) == 1 and stands(objects[0]):
            foot.z = low.z
    for ob in tops(objects):
        at = ob.matrix_world.translation.copy()
        if by[0] == by[1] == by[2]:
            ob.scale = ob.scale * by[0]
        else:
            for i in range(3):
                ob.scale[_own_axis(ob, i)] *= by[i]
        layer().update()
        ob.matrix_world = Matrix.Translation(foot + Vector([(at[i] - foot[i]) * by[i] for i in range(3)]) - ob.matrix_world.translation) @ ob.matrix_world


def spin(objects, degrees):
    """Several objects as one around their middle."""
    layer().update()
    if len(objects) == 1:
        turn(objects[0], degrees)
        return
    middle = Matrix.Translation(sum(box(objects), Vector()) / 2)
    for ob in tops(objects):
        ob.matrix_world = middle @ Euler([math.radians(d) for d in three(degrees)]).to_matrix().to_4x4() @ middle.inverted() @ ob.matrix_world


def groups(objects, n, op):
    """`n` copies of these objects as one: in a row, a circle, or strewn about."""
    layer().update()
    low, high = box(objects)
    middle, wide, out = (low + high) / 2, max(high.x - low.x, high.y - low.y, 0.1), []
    base = Matrix.Translation(Vector((middle.x, middle.y, 0)))
    taken = [Vector((middle.x, middle.y))]
    for i in range(1, n + 1):
        if op.get("scatter"):
            for t in range(200):  # always the same places, never two on one
                a, r = noise.random() * 2 * math.pi, wide * (1.1 + noise.random() * (0.9 * math.sqrt(n) + t * 0.02))
                spot = Vector((middle.x + r * math.cos(a), middle.y + r * math.sin(a)))
                if all((spot - p).length > wide * 1.05 for p in taken):
                    break
            taken.append(spot)
            big = 0.8 + 0.4 * noise.random()
            go = Matrix.Translation((spot.x, spot.y, low.z if abs(low.z) < 1 else 0)) @ Matrix.Rotation(noise.random() * 2 * math.pi, 4, "Z") @ Matrix.Scale(big, 4) @ Matrix.Translation((-middle.x, -middle.y, -(low.z if abs(low.z) < 1 else 0)))
        elif op.get("around"):
            go = base @ Matrix.Rotation(2 * math.pi * i / (n + 1), 4, "Z") @ Matrix.Translation((float(op["around"]), 0, 0)) @ base.inverted()
        else:
            go = Matrix.Translation(three(op["step"]) * i)
        out.append([])
        twin = {ob: copy_of(ob) for ob in objects}
        for ob, more in twin.items():
            if ob.parent in twin:
                more.parent = twin[ob.parent]
        for ob in tops(objects):
            twin[ob].matrix_world = go @ ob.matrix_world
        out[-1] += twin.values()
    if op.get("around"):
        shift(objects, Vector((float(op["around"]), 0, 0)))
    return out


def copy_of(ob):
    more = ob.copy()
    if ob.data is not None:
        more.data = ob.data.copy()
    for home in ob.users_collection:
        home.objects.link(more)
    return more


def do_set(op, new):
    """Everything about objects that are there: only what is given changes."""
    objects = chosen(op)
    if op.get("size") is not None or op.get("scale") is not None:
        low, high = box(objects)
        now = high - low
        if op.get("size") is not None:
            want = op["size"] if isinstance(op["size"], list) else [float(op["size"]) * v / max(now) if max(now) else 0 for v in now]
            by = [float(want[i]) / now[i] if now[i] > 1e-6 and want[i] > 0 else 1.0 for i in range(3)]
        else:
            by = list(three(op["scale"]))
        if max(now) > 1e-6:
            resize(objects, by)
        else:  # a light or a camera has no size
            for ob in objects:
                ob.scale = [ob.scale[i] * by[i] for i in range(3)]
    if op.get("turn"):
        spin(objects, op["turn"])
    for ob in objects:
        if op.get("face") is not None:
            ob.rotation_euler = Euler([math.radians(d) for d in three(op["face"])])
        if op.get("color") or op.get("look"):
            paint(ob, op.get("color"), op.get("look"))
        if op.get("smooth") is not None and ob.type == "MESH":
            round_off(ob.data, bool(op["smooth"]))
        if op.get("power") is not None and ob.type == "LIGHT":
            ob.data.energy = max(0.0, float(op["power"]))
        if op.get("stronger") is not None and ob.type == "LIGHT":
            ob.data.energy *= float(op["stronger"])
        if op.get("deeper") is not None and ob.type == "FONT":
            ob.data.extrude = max(ob.data.extrude, 0.02) * float(op["deeper"])
        if op.get("text") is not None and ob.type == "FONT":
            ob.data.body = str(op["text"])[:300]
        if op.get("hide") is not None:
            ob.hide_set(bool(op["hide"]))
            ob.hide_render = bool(op["hide"])
    if op.get("name"):
        group = whole(objects)
        if group and len(objects) > 1:
            group.name = str(op["name"])[:60]
        else:
            for ob in objects:
                ob.name = str(op["name"])[:60]
    if op.get("move"):
        layer().update()
        shift(objects, three(op["move"]))
    if op.get("stick"):
        layer().update()
        for ob in objects:
            stick(ob, op)
    elif any(op.get(k) for k in ("on", "beside", "inside")) or op.get("at") is not None:
        if op.get("on") == "floor" and not whole(objects):
            for ob in tops(objects):  # each on its own
                place([ob], op)
        else:
            place(objects, op)


def whole(objects):
    """The group that is exactly these objects, or None."""
    groups = {g for ob in objects for g in ob.users_collection}
    return next((g for g in groups if g != scene().collection and g.name != "Collection" and set(g.objects) == set(objects)), None)


def stands(ob):
    """On the floor or on another object: what grows then grows upwards."""
    low, high = box([ob])
    if ob.type not in {"MESH", "CURVE", "FONT"} or high.z - low.z < 1e-6:
        return False
    if abs(low.z) < 1e-3:
        return True
    for other in solid():
        if other != ob:
            a, b = box([other])
            if abs(b.z - low.z) < 1e-3 and all(a[i] < high[i] and b[i] > low[i] for i in (0, 1)):
                return True
    return False


def _own_axis(ob, i):
    """Which side of the object looks along this axis of the world."""
    turned = ob.matrix_world.to_3x3().normalized()
    way = Vector([1.0 if n == i else 0.0 for n in range(3)])
    return max(range(3), key=lambda n: abs(turned.col[n].dot(way)))


def do_delete(op, new):
    if op.get("who") == "everything":
        objects = list(layer().objects)
    else:
        objects = chosen(op)
    homes = {g.name for ob in objects for g in ob.users_collection} - {"Collection", scene().collection.name}
    for ob in objects:
        if ob in new:
            new.remove(ob)
        bpy.data.objects.remove(ob, do_unlink=True)
    for name in homes:
        group = bpy.data.collections.get(name)
        if group is not None and not group.all_objects and not group.children:
            bpy.data.collections.remove(group)


def do_copy(op, new):
    objects = chosen(op)
    n = max(1, min(int(op.get("count") or 1), MOST // max(1, len(objects)) or 1))
    low, high = box(objects)
    group = whole(objects) if len(objects) > 1 else None
    if op.get("around") and not group:  # around the middle of the scene
        for i in range(1, n + 1):
            for ob in objects:
                more = copy_of(ob)
                more.matrix_world = Matrix.Rotation(2 * math.pi * i / (n + 1), 4, "Z") @ Matrix.Translation((float(op["around"]), 0, 0)) @ ob.matrix_world
                new.append(more)
        for ob in tops(objects):
            ob.matrix_world = Matrix.Translation((float(op["around"]), 0, 0)) @ ob.matrix_world
        return
    step = op.get("step") or [(high.x - low.x) * 1.25 or 1, 0, 0]
    for more in groups(objects, n, {**op, "step": step}):
        if group:
            together(more, group.name.split(".")[0])
        new += more


def do_select(op, new):
    who = op.get("who")
    active = layer().objects.active
    if active is not None and active.mode == "EDIT" and who in ("everything", "nothing"):
        with there(active_object=active, object=active):
            bpy.ops.mesh.select_all(action="SELECT" if who == "everything" else "DESELECT")
        return
    if who == "nothing":
        only([])
        layer().objects.active = None
    else:
        only([ob for ob in layer().objects if ob.visible_get()] if who == "everything" else chosen(op))


_MODIFIERS = {
    "subdivide": "SUBSURF", "bevel": "BEVEL", "mirror": "MIRROR", "array": "ARRAY", "solidify": "SOLIDIFY", "wireframe": "WIREFRAME", "decimate": "DECIMATE", "smooth": "SMOOTH", "remesh": "REMESH", "twist": "SIMPLE_DEFORM", "bend": "SIMPLE_DEFORM", "taper": "SIMPLE_DEFORM",
}  # fmt: skip


def do_modify(op, new):
    kind, amount = op["kind"], op.get("amount")
    for ob in chosen(op):
        if ob.type not in {"MESH", "CURVE", "FONT", "SURFACE"}:
            continue
        if kind == "bevel":
            low, high = box([ob])
            soften(ob, float(amount) if amount else max(0.005, min(d for d in high - low if d > 1e-6) * 0.06))
            continue
        old = next((m for m in ob.modifiers if m.type == _MODIFIERS[kind]), None)
        m = old if old and kind == "subdivide" else ob.modifiers.new(kind.capitalize(), _MODIFIERS[kind])
        if kind == "subdivide":
            m.levels = m.render_levels = max(1, min(int(amount or 2), 5))
            if ob.type == "MESH":
                round_off(ob.data)
        elif kind == "mirror":
            axis = "xyz".index(op.get("axis") or "x")
            m.use_axis = [i == axis for i in range(3)]
        elif kind == "array":
            m.count = max(2, min(int(amount or op.get("count") or 3), 500))
            if op.get("axis"):
                m.relative_offset_displace = [1.1 if a == op["axis"] else 0 for a in "xyz"]
            else:
                m.relative_offset_displace = [1.1, 0, 0]
        elif kind == "solidify":
            m.thickness = float(amount or 0.1)
        elif kind == "wireframe":
            m.thickness = float(amount or 0.05)
        elif kind == "decimate":
            m.ratio = max(0.01, min(float(amount or 0.5), 1))
        elif kind == "smooth":
            m.iterations = max(1, min(int(amount or 5), 50))
        elif kind == "remesh":
            m.mode, m.voxel_size = "VOXEL", float(amount or max(ob.dimensions) / 40 or 0.1)
        else:
            m.deform_method = kind.upper()
            m.deform_axis = (op.get("axis") or "z").upper()
            if kind == "taper":
                m.factor = float(amount or 0.5)
            else:
                m.angle = math.radians(float(amount or 45))


def do_apply(op, new):
    """What the modifiers show becomes the real shape."""
    layer().update()
    deps = bpy.context.evaluated_depsgraph_get()
    for ob in chosen(op):
        if ob.type == "MESH" and ob.modifiers:
            mesh = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
            ob.modifiers.clear()
            ob.data = mesh


def do_unmodify(op, new):
    for ob in chosen(op):
        ob.modifiers.clear()


def do_cut(op, new):
    """One object taken out of another, added to it, or what both share."""
    knife = named(op["with"])
    for ob in chosen(op):
        if ob == knife:
            continue
        m = ob.modifiers.new("Cut", "BOOLEAN")
        m.object, m.operation = knife, {"cut": "DIFFERENCE", "join": "UNION", "common": "INTERSECT"}[op.get("how", "cut")]
        if hasattr(m, "solver"):
            m.solver = "EXACT"
        do_apply({"who": ob.name}, new)
        if not len(ob.data.polygons):
            raise ValueError("nothing would be left")
    if op.get("keep"):
        knife.display_type = "WIRE"
    else:
        if knife in new:
            new.remove(knife)
        bpy.data.objects.remove(knife, do_unlink=True)


def do_join(op, new):
    objects = [ob for ob in chosen(op) if ob.type == "MESH"]
    if len(objects) < 2:
        raise ValueError("two or more objects are needed for that")
    for ob in objects[:-1]:
        if ob in new:
            new.remove(ob)
    with there(active_object=objects[-1], object=objects[-1], selected_editable_objects=objects, selected_objects=objects):
        bpy.ops.object.join()


def do_parent(op, new):
    to = named(op["to"]) if op.get("to") else None
    layer().update()
    for ob in chosen(op):
        if ob != to:
            where = ob.matrix_world.copy()
            ob.parent = to
            ob.matrix_world = where


def do_mode(op, new):
    want = op["mode"].upper()
    active = layer().objects.active
    if active is None or not active.select_get():
        active = next((ob for ob in layer().objects if ob.select_get()), active)
        layer().objects.active = active
    if active is None:
        raise ValueError("nothing is selected")
    want = {"VERTEX PAINT": "VERTEX_PAINT", "WEIGHT PAINT": "WEIGHT_PAINT", "TEXTURE PAINT": "TEXTURE_PAINT"}.get(want, want)
    if op.get("pick"):
        scene().tool_settings.mesh_select_mode = [op["pick"] == k for k in ("vertex", "edge", "face")]
    if active.mode != want:
        with there(active_object=active, object=active):
            bpy.ops.object.mode_set(mode=want)


_SIDES = {"top": (0, 0, 1), "bottom": (0, 0, -1), "right": (1, 0, 0), "left": (-1, 0, 0), "back": (0, 1, 0), "front": (0, -1, 0)}


def do_mesh(op, new):
    """Work on the faces: those selected in edit mode, or one side of the
    object ("the top"), or all of them."""
    how, by = op["how"], op.get("by")
    active = layer().objects.active
    editing = active is not None and active.mode == "EDIT" and active.type == "MESH" and not op.get("who")
    ob = active if editing else next((o for o in chosen(op) if o.type == "MESH"), None)
    if ob is None:
        raise ValueError("that needs an object with faces")
    if not editing:
        object_mode()
    bm = bmesh.from_edit_mesh(ob.data) if editing else bmesh.new()
    if not editing:
        bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    if op.get("side"):
        way = (ob.matrix_world.to_3x3().inverted_safe() @ Vector(_SIDES[op["side"]])).normalized()
        far = max((f.normal.dot(way) for f in bm.faces), default=0)
        faces = [f for f in bm.faces if f.normal.dot(way) > max(0.7, far - 0.01)]
        if op["side"] and faces:
            reach = max(f.calc_center_median().dot(way) for f in faces)
            size = max(ob.data.vertices, key=lambda v: abs(v.co.dot(way)), default=None)
            faces = [f for f in faces if f.calc_center_median().dot(way) > reach - 0.02 * (abs(size.co.dot(way)) if size else 1) - 1e-5]
    else:
        faces = [f for f in bm.faces if f.select] if editing else bm.faces[:]
    if not faces and how not in ("bevel", "subdivide", "delete"):
        if not editing:
            bm.free()
        raise ValueError("no face is selected")
    scale = sum(abs(s) for s in ob.matrix_world.to_scale()) / 3 or 1
    middle = min((d for d in ob.dimensions if d > 1e-6), default=1)
    if how == "extrude":
        away = float(by if by is not None else middle * 0.5) / scale
        up = sum((f.normal for f in faces), Vector())  # before: extruding turns the old faces round
        up = up.normalized() if up.length > 1e-6 else Vector((0, 0, 1))
        made = bmesh.ops.extrude_face_region(bm, geom=faces)
        verts = [g for g in made["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=verts, vec=up * away)
        bmesh.ops.delete(bm, geom=[f for f in faces if f.is_valid], context="FACES")
        for f in bm.faces:
            f.select = False
        for f in (g for g in made["geom"] if isinstance(g, bmesh.types.BMFace)):
            f.select = True
    elif how == "inset":
        bmesh.ops.inset_region(bm, faces=faces, thickness=float(by if by is not None else middle * 0.1) / scale, use_even_offset=True)
    elif how == "subdivide":
        edges = list({e for f in faces for e in f.edges}) or [e for e in bm.edges if e.select]
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=max(1, min(int(by or 1), 10)), use_grid_fill=True)
    elif how == "bevel":
        edges = [e for e in bm.edges if e.select] if editing else list({e for f in faces for e in f.edges}) if op.get("side") else bm.edges[:]
        if not edges:
            raise ValueError("no edge is selected")
        bmesh.ops.bevel(bm, geom=edges, offset=float(by if by is not None else middle * 0.05) / scale, segments=3, profile=0.5, affect="EDGES", clamp_overlap=True)
    elif how == "delete":
        bmesh.ops.delete(bm, geom=faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]) if how == "extrude" else None
    if editing:
        bmesh.update_edit_mesh(ob.data)
    else:
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()


# --------------------------------------------------------- view, light, picture


_LOOKING = {"front": (90, 0, 0), "back": (90, 0, 180), "right": (90, 0, 90), "left": (90, 0, -90), "top": (0, 0, 0), "bottom": (180, 0, 0), "corner": (63, 0, 46)}


def do_view(op, new):
    seen = view()
    if seen is None:
        raise ValueError("there is no 3D view on the screen")
    space = seen["area"].spaces.active
    eye = space.region_3d
    if side := op.get("from"):
        if side == "camera":
            if scene().camera is None:
                raise ValueError("there is no camera")
            eye.view_perspective = "CAMERA"
        else:
            eye.view_rotation = Euler([math.radians(d) for d in _LOOKING[side]]).to_quaternion()
            eye.view_perspective = "PERSP" if side == "corner" else "ORTHO"
    if op.get("lens"):
        eye.view_perspective = "ORTHO" if op["lens"] == "flat" else "PERSP"
    if op.get("closer"):
        if eye.view_perspective == "CAMERA":
            eye.view_perspective = "PERSP"
        eye.view_distance /= max(0.05, float(op["closer"]))
    if op.get("orbit"):
        if eye.view_perspective == "CAMERA":
            eye.view_perspective = "PERSP"
        across, up = (math.radians(float(v)) for v in op["orbit"])
        eye.view_rotation = Quaternion((0, 0, 1), across) @ eye.view_rotation @ Quaternion((1, 0, 0), up)
    if frame := op.get("frame"):
        objects = solid() or list(layer().objects) if frame == "all" else chosen({"who": None if frame == "selected" else frame})
        low, high = box(objects)
        if eye.view_perspective == "CAMERA":
            eye.view_perspective = "PERSP"
        eye.view_location = (low + high) / 2
        eye.view_distance = max(0.05, (high - low).length * 1.35 or 5)
    if op.get("shading"):
        space.shading.type = {"solid": "SOLID", "material": "MATERIAL", "rendered": "RENDERED", "wireframe": "WIREFRAME"}[op["shading"]]
    seen["area"].tag_redraw()


def do_camera(op, new):
    """A camera that sees it all, or what the user sees now."""
    cam = scene().camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        scene().collection.objects.link(cam)
        scene().camera = cam
    if op.get("to") == "view":
        seen = view()
        if seen is None:
            raise ValueError("there is no 3D view on the screen")
        eye = seen["area"].spaces.active.region_3d
        cam.matrix_world = eye.view_matrix.inverted()
        eye.view_perspective = "CAMERA"
        return
    objects = [named(op["to"])] if op.get("to") not in (None, "all", "selected") else chosen({}) if op.get("to") == "selected" else [o for o in solid() if max(o.dimensions) < 40] or solid()
    if not objects:
        raise ValueError("there is nothing to look at")
    low, high = box(objects)
    middle, radius = (low + high) / 2, max((high - low).length / 2, 0.05)
    if op.get("stay"):
        aim(cam, middle)
        return
    way = {"front": Vector((0, -1, 0.15)), "top": Vector((0, -0.001, 1)), "right": Vector((1, 0, 0.15)), "left": Vector((-1, 0, 0.15)), "back": Vector((0, 1, 0.15))}.get(op.get("from"), Vector((0.9, -1.3, 0.75))).normalized()
    # As near as it can be with every corner still in the picture.
    turned, far = way.to_track_quat("Z", "Y").to_matrix(), 0.05
    made = scene().render
    wide = math.tan(cam.data.angle / 2)
    across, up = (wide, wide * made.resolution_y / made.resolution_x) if made.resolution_x >= made.resolution_y else (wide * made.resolution_x / made.resolution_y, wide)
    for ob in objects:
        seen = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for corner in seen.bound_box:
            x, y, z = turned.transposed() @ (seen.matrix_world @ Vector(corner) - middle)
            far = max(far, z + abs(x) / across, z + abs(y) / up)
    cam.matrix_world = Matrix.Translation(middle + way * far * 1.08) @ turned.to_4x4()
    cam.data.clip_end = max(cam.data.clip_end, radius * 30)


def do_studio(op, new):
    """Three soft lights around what is there."""
    low, high = box([o for o in solid() if max(o.dimensions) < 40] or list(layer().objects))
    middle, radius = (low + high) / 2, max((high - low).length / 2, 0.5)
    for ob in [o for o in layer().objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(ob, do_unlink=True)
    for name, way, power in (("Main light", (1.6, -1.6, 1.6), 1.0), ("Soft light", (-2.0, -1.2, 0.8), 0.4), ("Back light", (-0.6, 2.0, 1.8), 0.7)):
        data = bpy.data.lights.new(name, "AREA")
        data.size, data.energy = radius * 1.6, 75 * radius**2 * power
        ob = bpy.data.objects.new(name, data)
        scene().collection.objects.link(ob)
        ob.matrix_world = Matrix.Translation(middle + Vector(way) * radius * 1.3)
        aim(ob, middle)
        new.append(ob)


def do_world(op, new):
    world = scene().world or bpy.data.worlds.new("World")
    scene().world = world
    if not world.node_tree:
        world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    light = next((n for n in nodes if n.type == "BACKGROUND" and n.name != "Apollo sky"), None)
    if light is None:
        raise ValueError("the background is made in its own way")
    if op.get("color"):
        # Only what the camera sees gets the colour. As light it would tint
        # everything: gold under a blue sky came out green.
        sky = nodes.get("Apollo sky")
        if sky is None:
            out = next((n for n in nodes if n.type == "OUTPUT_WORLD"), None) or nodes.new("ShaderNodeOutputWorld")
            sky, mix, path = nodes.new("ShaderNodeBackground"), nodes.new("ShaderNodeMixShader"), nodes.new("ShaderNodeLightPath")
            sky.name = "Apollo sky"
            sky.location, mix.location, path.location = (light.location.x, light.location.y - 160), (light.location.x + 220, light.location.y), (light.location.x, light.location.y + 340)
            out.location.x = mix.location.x + 220
            links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
            links.new(light.outputs[0], mix.inputs[1])
            links.new(sky.outputs[0], mix.inputs[2])
            links.new(mix.outputs[0], out.inputs["Surface"])
            if not light.inputs["Color"].links and max(light.inputs["Color"].default_value[:3]) < 0.06:
                light.inputs["Color"].default_value = (0.45, 0.47, 0.5, 1.0)  # Blender's own grey is nearly black
        sky.inputs["Color"].default_value = linear(op["color"])
        world.color = linear(op["color"])[:3]
    if op.get("strength") is not None:
        light.inputs["Strength"].default_value *= float(op["strength"])


def do_render(op, new):
    if scene().camera is None:
        do_camera({"to": "all"}, new)
    if not any(o.type == "LIGHT" and o.visible_get() for o in layer().objects) and not op.get("dark"):
        do_studio({}, new)
    if path := op.get("path"):
        made = scene().render
        kept = made.filepath, made.image_settings.file_format
        try:
            made.filepath, made.image_settings.file_format = path, "PNG"
            bpy.ops.render.render(write_still=True)
        finally:
            made.filepath, made.image_settings.file_format = kept
        return
    with there():
        bpy.ops.render.render("INVOKE_DEFAULT")


def do_picture(op, new):
    image = bpy.data.images.get("Render Result")
    if image is None or not image.has_data and not image.size[0]:
        raise ValueError("there is no rendered picture yet")
    image.save_render(filepath=op["path"], scene=scene())


def do_scene(op, new):
    made = scene().render
    if op.get("width"):
        made.resolution_x, made.resolution_y, made.resolution_percentage = int(op["width"]), int(op["height"]), 100
    if op.get("engine"):
        for name in ("CYCLES",) if op["engine"] == "cycles" else ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                made.engine = name
                break
            except TypeError:
                continue
        else:
            raise ValueError("this Blender does not have that engine")
    if op.get("samples"):
        scene().cycles.samples = int(op["samples"])
        if hasattr(scene(), "eevee") and hasattr(scene().eevee, "taa_render_samples"):
            scene().eevee.taa_render_samples = int(op["samples"])
    if op.get("see_through") is not None:
        made.film_transparent = bool(op["see_through"])


# ------------------------------------------------------------------ movement


def do_animate(op, new):
    how, long = op["how"], max(0.2, min(float(op.get("seconds") or 4), 600))
    sc = scene()
    rate = sc.render.fps / sc.render.fps_base
    start, end = 1, 1 + round(long * rate)
    keep = bpy.context.preferences.edit
    was = keep.keyframe_new_interpolation_type
    try:
        for ob in chosen(op):
            if how == "still":
                ob.animation_data_clear()
                continue
            layer().update()
            keep.keyframe_new_interpolation_type = "LINEAR" if how == "spin" else "BEZIER"
            if how == "spin":
                axis = "xyz".index(op.get("axis") or "z")
                ob.rotation_mode = "XYZ"
                from_ = ob.rotation_euler[axis]
                ob.keyframe_insert("rotation_euler", index=axis, frame=start)
                ob.rotation_euler[axis] = from_ + 2 * math.pi * float(op.get("turns") or 1)
                ob.keyframe_insert("rotation_euler", index=axis, frame=end)
                ob.rotation_euler[axis] = from_
            elif how in ("bounce", "move"):
                here = ob.location.copy()
                away = Vector((0, 0, float(op.get("by") or 2))) if how == "bounce" else three(op["by"])
                ob.keyframe_insert("location", frame=start)
                ob.location = here + away
                ob.keyframe_insert("location", frame=(start + end) // 2 if how == "bounce" else end)
                if how == "bounce":
                    ob.location = here
                    ob.keyframe_insert("location", frame=end)
                ob.location = here
            elif how == "grow":
                full = ob.scale.copy()
                ob.scale = (0.001, 0.001, 0.001)
                ob.keyframe_insert("scale", frame=start)
                ob.scale = full
                ob.keyframe_insert("scale", frame=end)
    finally:
        keep.keyframe_new_interpolation_type = was
    if how != "still":
        sc.frame_start, sc.frame_end = 1, max(2, end - 1 if how == "spin" else end)
        sc.frame_set(1)


def _curves(action):
    if hasattr(action, "fcurves"):
        yield from action.fcurves
        return
    for a_layer in action.layers:
        for strip in a_layer.strips:
            for bag in getattr(strip, "channelbags", ()):
                yield from bag.fcurves


def do_pace(op, new):
    """The whole animation longer or shorter: every key moves with it."""
    sc = scene()
    actions = {ob.animation_data.action for ob in sc.objects if ob.animation_data and ob.animation_data.action}
    if not actions:
        raise ValueError("nothing is animated yet")
    first, now = sc.frame_start, max(1, sc.frame_end - sc.frame_start)
    by = float(op["times"]) if op.get("times") else max(0.2, min(float(op["seconds"]), 600)) * sc.render.fps / sc.render.fps_base / now
    for action in actions:
        for curve in _curves(action):
            for key in curve.keyframe_points:
                for at in (key.co, key.handle_left, key.handle_right):
                    at.x = first + (at.x - first) * by
            curve.update()
    sc.frame_end = first + max(1, round(now * by))
    sc.frame_set(first)


def do_play(op, new):
    if op.get("to_frame"):
        sc = scene()
        at = {"first": sc.frame_start, "last": sc.frame_end, "next": sc.frame_current + 1, "previous": sc.frame_current - 1}[op["to_frame"]]
        sc.frame_set(at)
        return
    playing = any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows)
    if op.get("frame") is not None:
        scene().frame_set(int(op["frame"]))
        return
    if playing != bool(op.get("on", True)):
        with there():
            bpy.ops.screen.animation_play()


# --------------------------------------------------------------------- files


def _new(path):
    if os.path.exists(path):
        raise ValueError("there is a file with that name already")
    return path


def do_save(op, new):
    with there():
        if op.get("path"):
            bpy.ops.wm.save_as_mainfile(filepath=_new(op["path"]), check_existing=False)
        elif bpy.data.filepath:
            bpy.ops.wm.save_mainfile()
        else:
            raise ValueError("this scene has no name yet")


def do_export(op, new):
    path, kind = _new(op["path"]), op["kind"]
    objects = chosen({}) if op.get("selected") else [o for o in solid()]
    if not objects:
        raise ValueError("there is nothing to export")
    kept, active = [o for o in layer().objects if o.select_get()], layer().objects.active
    only(objects)
    try:
        with there():
            if kind == "stl":
                bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, global_scale=float(op.get("scale") or 1))
            elif kind == "obj":
                bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True)
            elif kind == "glb":
                bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB")
            elif kind == "fbx":
                bpy.ops.export_scene.fbx(filepath=path, use_selection=True)
    finally:
        only(kept)
        layer().objects.active = active


DO = {
    "add": do_add, "thing": do_thing, "set": do_set, "delete": do_delete, "copy": do_copy, "select": do_select, "modify": do_modify, "unmodify": do_unmodify, "apply": do_apply, "cut": do_cut, "join": do_join, "parent": do_parent, "mode": do_mode, "mesh": do_mesh,
    "view": do_view, "camera": do_camera, "studio": do_studio, "world": do_world, "render": do_render, "picture": do_picture, "scene": do_scene, "animate": do_animate, "play": do_play, "pace": do_pace, "save": do_save, "export": do_export,
}  # fmt: skip
_ONLY_LOOKS = {"view", "play", "render", "picture", "save", "export", "select"}
_ANY_MODE = {"mode", "view", "select", "mesh", "play", "world", "scene"}


def look():
    layer().update()
    rows = []
    for ob in list(layer().objects)[:MOST]:
        low, high = box([ob])
        material = ob.active_material if hasattr(ob.data, "materials") else None
        rows.append({
            "name": ob.name, "type": ob.type.lower(), "shape": (ob.data.name if ob.data else "").split(".")[0].lower(), "at": [round(v, 3) for v in (low + high) / 2], "low": round(low.z, 3), "size": [round(v, 3) for v in high - low],
            "turn": [round(math.degrees(v), 1) for v in ob.matrix_world.to_euler()], "color": [round(c, 3) for c in material.diffuse_color[:3]] if material else None, "material": material.name if material else "",
            "group": next((g.name for g in ob.users_collection if g != scene().collection and g.name != "Collection"), ""), "selected": ob.select_get(), "hidden": not ob.visible_get(), "parent": ob.parent.name if ob.parent else "", "modifiers": [m.name for m in ob.modifiers], "light": ob.data.type.lower() if ob.type == "LIGHT" else "",
        })  # fmt: skip
    active, units, seen = layer().objects.active, scene().unit_settings, view()
    turned = seen["area"].spaces.active.region_3d.view_rotation if seen else None
    return {
        "right": [round(v, 3) for v in turned @ Vector((1, 0, 0))] if turned else [1, 0, 0],
        "made": MADE, "blender": list(bpy.app.version), "objects": rows, "count": len(layer().objects), "active": active.name if active else "", "mode": active.mode.lower() if active else "object",
        "file": bpy.data.filepath, "unsaved": bpy.data.is_dirty, "engine": scene().render.engine, "frame": scene().frame_current, "camera": scene().camera.name if scene().camera else "",
        "unit": units.scale_length if units.system != "NONE" else 1.0, "cursor": [round(v, 3) for v in scene().cursor.location], "rendered": bool(bpy.data.images.get("Render Result")),
    }  # fmt: skip


def do(ops, title="", last=True):
    """The actions one after the other. One that fails is told and left out."""
    new, failed = [], []
    was = None
    noise.seed_set(7)
    if any(op.get("do") not in _ANY_MODE for op in ops):
        was = object_mode()
    for i, op in enumerate(ops):
        try:
            DO[op["do"]](op, new)
            layer().update()
        except Exception as exc:  # told to Apollo, who says it
            failed.append([i, str(exc).strip()[:200] or type(exc).__name__])
    alive = [ob.name for ob in new]
    if alive:
        only([bpy.data.objects[n] for n in alive])
    if was in {"EDIT", "SCULPT"} and layer().objects.active is not None and not any(op.get("do") in ("mode", "delete", "add") for op in ops):
        with there(active_object=layer().objects.active, object=layer().objects.active):
            bpy.ops.object.mode_set(mode=was)
    if last and any(op.get("do") not in _ONLY_LOOKS for op in ops) and len(failed) < len(ops):
        commit(title)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()
    return {"new": alive, "failed": failed}


def commit(title):
    """All that was done since the last time is one step for Ctrl+Z."""
    with there():
        bpy.ops.ed.undo_push(message=f"Apollo: {title}"[:60])
    return {}


def undo(redo=False):
    with there():
        (bpy.ops.ed.redo if redo else bpy.ops.ed.undo)()
    return {}


def answer(asked):
    what = asked.get("what")
    if what == "look":
        return look()
    if what == "do":
        return do(asked["ops"][:MOST], str(asked.get("title") or ""), asked.get("last", True))
    if what == "commit":
        return commit(str(asked.get("title") or ""))
    if what == "undo":
        return undo(bool(asked.get("redo")))
    if what == "renew":
        bpy.app.timers.register(renew, first_interval=0.05)
        return None
    raise ValueError("unknown request")


# ----------------------------------------------------------- the shared memory


def apollo_runs():
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenEventW.restype = ctypes.c_void_p
    event = kernel.OpenEventW(0x100000, False, r"Local\Freefall.App.Quit")
    if event:
        kernel.CloseHandle(ctypes.c_void_p(event))
    return bool(event)


def poll():
    """[state, length, JSON]. State: 0 nothing, 1 asked, 2 answered."""
    if _shared[0] != 1:
        return 0.03 if apollo_runs() else 1.0
    asked = {}
    try:
        asked = json.loads(_shared[5 : 5 + int.from_bytes(_shared[1:5], "little")])
        said = {"id": asked.get("id"), "ok": answer(asked)}
    except Exception as exc:
        said = {"id": asked.get("id"), "error": str(exc)[:300] or type(exc).__name__}
    data = json.dumps(said).encode()
    if len(data) > SIZE - 5:
        data = json.dumps({"id": said["id"], "error": "too much to tell"}).encode()
    if _shared[0] == 1:  # still wanted
        _shared[1:5] = len(data).to_bytes(4, "little")
        _shared[5 : 5 + len(data)] = data
        _shared[0] = 2
    return 0.03


def register():
    global _shared
    if bpy.app.background or os.name != "nt" or _shared is not None:
        return
    _shared = mmap.mmap(-1, SIZE, tagname=CHANNEL)
    bpy.app.timers.register(poll, first_interval=0.5, persistent=True)


def renew():
    """This same file again, as it is on the disk now: Apollo was updated."""
    with open(__file__, encoding="utf-8") as me:
        code = compile(me.read(), __file__, "exec")
    new = types.ModuleType("apollo_blender")
    new.__file__ = __file__
    exec(code, new.__dict__)
    unregister()
    new.register()


def unregister():
    global _shared
    if bpy.app.timers.is_registered(poll):
        bpy.app.timers.unregister(poll)
    if _shared is not None:
        _shared.close()
        _shared = None


if __name__ == "__main__":  # blender --python in_blender.py
    register()
