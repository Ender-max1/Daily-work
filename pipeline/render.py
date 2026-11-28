"""Headless Blender (bpy module) renderer for ITT studio.

Usage: /opt/itt/bin/python pipeline/render.py <timeline.json> <frames_dir> [shot_idx ...]

For every shot: builds the set (procedural blocky town), the block-avatar rigs
(hierarchical pivots: root > hip > torso/head/arms/legs), bakes per-frame keyframes for
the actions, animates props/lights, keys the camera move, then renders the shot's frame
range with Cycles CPU to <frames_dir>/f_#####.png (global frame numbers). Shots whose
frames already exist are skipped, so an interrupted render resumes.
"""
import bpy, sys, os, json, math, random, time, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from faces import face_set

D2R = math.pi / 180.0
CFG = {}


def hseed(s):
    return int(hashlib.md5(str(s).encode()).hexdigest()[:8], 16)


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


# ----------------------------------------------------------------------------- materials
_MATS = {}


def mat(col, rough=0.65, emit=0.0, name=None, unique=False, metal=0.0):
    col = tuple(col[:3])
    key = (col, rough, emit, metal)
    if not unique and key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.new(name or "m")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit > 0:
        b.inputs["Emission Color"].default_value = (*col, 1)
        b.inputs["Emission Strength"].default_value = emit
    try:
        m.cycles.emission_sampling = "NONE"  # emissive props are decoration; real lights do the lighting
    except Exception:
        pass
    m.diffuse_color = (*col, 1)
    if not unique:
        _MATS[key] = m
    return m


def img_mat(path, glow=False):
    m = bpy.data.materials.new("face")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.interpolation = "Linear"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.5
    if glow:
        nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 6.0
    try:
        m.cycles.emission_sampling = "NONE"
    except Exception:
        pass
    m.blend_method = "HASHED" if hasattr(m, "blend_method") else None
    return m


# ----------------------------------------------------------------------------- geometry
def box_mesh(size, offset=(0, 0, 0), name="box"):
    sx, sy, sz = [s / 2 for s in size]
    ox, oy, oz = offset
    v = [(ox + x * sx, oy + y * sy, oz + z * sz) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.update()
    return me


def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


def box(size, loc=(0, 0, 0), col=(0.8, 0.8, 0.8), parent=None, offset=(0, 0, 0), bevel=0.0,
        material=None, rot=(0, 0, 0), name="box"):
    me = box_mesh(size, offset, name)
    me.materials.append(material or mat(col))
    o = link(bpy.data.objects.new(name, me))
    o.location = loc
    o.rotation_euler = rot
    if parent:
        o.parent = parent
    if bevel > 0:
        md = o.modifiers.new("bv", "BEVEL")
        md.width = bevel
        md.segments = 2
        md.limit_method = "NONE"
    return o


def cyl(r, h, loc, col, parent=None, verts=16, material=None, name="cyl", rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    v = []
    for z in (0, h):
        for i in range(verts):
            a = 2 * math.pi * i / verts
            v.append((r * math.cos(a), r * math.sin(a), z))
    f = [tuple(range(verts))[::-1], tuple(range(verts, 2 * verts))]
    for i in range(verts):
        j = (i + 1) % verts
        f.append((i, j, verts + j, verts + i))
    me.from_pydata(v, [], f)
    me.update()
    me.materials.append(material or mat(col))
    o = link(bpy.data.objects.new(name, me))
    o.location = loc
    o.rotation_euler = rot
    if parent:
        o.parent = parent
    return o


def sphere(r, loc, col, parent=None, material=None, name="sph"):
    me = bpy.data.meshes.new(name)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(material or mat(col))
    o = link(bpy.data.objects.new(name, me))
    o.location = loc
    if parent:
        o.parent = parent
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    o = link(bpy.data.objects.new(name, None))
    o.location = loc
    if parent:
        o.parent = parent
    return o


def plane(w, h, loc, material, parent=None, rot=(0, 0, 0), name="plane"):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    me.uv_layers.new()
    uv = me.uv_layers[0].data
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv[i].uv = c
    me.update()
    me.materials.append(material)
    o = link(bpy.data.objects.new(name, me))
    o.location = loc
    o.rotation_euler = rot
    if parent:
        o.parent = parent
    return o


def text_obj(txt, loc, size, col, parent=None, rot=(90 * D2R, 0, 0), emit=0.0, name="txt"):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = txt
    cu.size = size
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.extrude = 0.01
    font = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "InterDisplay-Black.otf")
    try:
        cu.font = bpy.data.fonts.load(font, check_existing=True)
    except Exception:
        pass
    o = link(bpy.data.objects.new(name, cu))
    o.data.materials.append(mat(col, emit=emit))
    o.location = loc
    o.rotation_euler = rot
    if parent:
        o.parent = parent
    return o


def key(o, path, f):
    o.keyframe_insert(data_path=path, frame=f)


# ----------------------------------------------------------------------------- characters
class Char:
    def __init__(self, cid, spec, facedir):
        self.id = cid
        self.spec = spec
        s = spec.get("scale", 1.0)
        self.scale = s
        skin = spec.get("skin", (0.95, 0.78, 0.6))
        shirt = spec.get("shirt", (0.2, 0.5, 0.9))
        pants = spec.get("pants", (0.2, 0.2, 0.3))
        shoes = spec.get("shoes", (0.12, 0.12, 0.14))
        sleeves = spec.get("sleeves", "short")
        self.root = empty(cid)
        self.root.scale = (s, s, s)
        self.hip = empty(cid + "_hip", (0, 0, 1.0), self.root)
        bev = 0.03
        box((1.0, 0.5, 1.0), (0, 0, 0.5), shirt, self.hip, bevel=bev, name=cid + "_torso")
        if spec.get("belt"):
            box((1.02, 0.52, 0.1), (0, 0, 0.05), spec["belt"], self.hip, name="belt")
        if spec.get("logo"):  # simple chest shape decal
            box((0.36, 0.02, 0.36), (0, -0.26, 0.6), spec["logo"], self.hip, name="logo")
        self.legs, self.arms = [], []
        for sgn in (-1, 1):
            p = empty(cid + "_leg", (sgn * 0.25, 0, 0.0), self.hip)
            box((0.48, 0.5, 0.85), (0, 0, 0), pants, p, offset=(0, 0, -0.425), bevel=bev, name="leg")
            box((0.5, 0.56, 0.16), (0, -0.02, 0), shoes, p, offset=(0, 0, -0.92), name="shoe")
            self.legs.append(p)
            a = empty(cid + "_arm", (sgn * 0.75, 0, 0.92), self.hip)
            if sleeves == "long":
                box((0.46, 0.46, 0.8), (0, 0, 0), shirt, a, offset=(0, 0, -0.38), bevel=bev, name="arm")
                box((0.44, 0.44, 0.18), (0, 0, 0), skin, a, offset=(0, 0, -0.86), bevel=bev, name="hand")
            else:
                box((0.47, 0.47, 0.36), (0, 0, 0), shirt, a, offset=(0, 0, -0.14), bevel=bev, name="sleeve")
                box((0.44, 0.44, 0.62), (0, 0, 0), skin, a, offset=(0, 0, -0.62), bevel=bev, name="arm")
            self.arms.append(a)
        self.head = empty(cid + "_head", (0, 0, 1.02), self.hip)
        hs = spec.get("head", 0.84)
        box((hs, hs, hs), (0, 0, 0), skin, self.head, offset=(0, 0, hs / 2), bevel=0.06, name=cid + "_headmesh")
        self.hs = hs
        self._hair(spec.get("hair", {}), hs)
        # faces
        style = dict(spec.get("face", {}))
        if spec.get("glow_face"):
            style["glow"] = True
        paths = face_set(cid, style, facedir)
        self.faces = {}
        for e, p in paths.items():
            pl = plane(hs * 0.98, hs * 0.98, (0, -hs / 2 - 0.012, hs / 2), img_mat(p, spec.get("glow_face", False)),
                       self.head, name=f"{cid}_face_{e}")
            self.faces[e] = pl
        self.cur_face = None

    def _hair(self, h, hs):
        style = h.get("style", "flat")
        col = h.get("color", (0.25, 0.15, 0.08))
        P = self.head
        t = hs
        if style == "none":
            return
        if style in ("flat", "long", "bun", "pigtails", "spiky", "curly", "bowl"):
            box((t + 0.08, t + 0.08, 0.2), (0, 0, t + 0.04), col, P, bevel=0.03, name="hair")
            box((t + 0.08, 0.22, t * 0.7), (0, t / 2 + 0.02, t * 0.62), col, P, bevel=0.03, name="hairback")
            box((0.12, t * 0.9, t * 0.45), (-t / 2 - 0.02, 0.05, t * 0.75), col, P, name="hairside")
            box((0.12, t * 0.9, t * 0.45), (t / 2 + 0.02, 0.05, t * 0.75), col, P, name="hairside")
            if style != "bowl":
                box((t * 0.5, 0.1, 0.16), (-t * 0.18, -t / 2 - 0.02, t * 0.92), col, P, name="fringe")
            else:
                box((t + 0.1, 0.12, 0.18), (0, -t / 2 - 0.03, t * 0.92), col, P, name="fringe")
        if style == "long":
            box((t + 0.1, 0.24, t * 1.3), (0, t / 2 + 0.06, t * 0.3), col, P, bevel=0.03, name="hairlong")
        if style == "bun":
            box((0.36, 0.36, 0.3), (0, 0.15, t + 0.25), col, P, bevel=0.06, name="bun")
        if style == "pigtails":
            for s in (-1, 1):
                box((0.24, 0.24, 0.5), (s * (t / 2 + 0.16), 0.15, t * 0.55), col, P, bevel=0.05, name="pig")
        if style == "spiky":
            r = random.Random(7)
            for i in range(7):
                x = -t / 2 + 0.1 + i * (t - 0.2) / 6
                box((0.18, 0.5, 0.3), (x, 0.05, t + 0.18 + r.uniform(0, 0.1)), col, P,
                    rot=(r.uniform(-0.3, 0.3), r.uniform(-0.4, 0.4), 0), name="spike")
        if style == "curly":
            for x in (-0.3, 0, 0.3):
                for y in (-0.25, 0.05, 0.3):
                    box((0.3, 0.3, 0.26), (x, y, t + 0.14), col, P, bevel=0.08, name="curl")
        if style == "cap":
            box((t + 0.08, t + 0.08, 0.3), (0, 0, t + 0.1), col, P, bevel=0.04, name="cap")
            box((t * 0.8, 0.4, 0.06), (0, -t / 2 - 0.15, t - 0.02), col, P, name="brim")
        if style == "tophat":
            box((t + 0.3, t + 0.3, 0.06), (0, 0, t + 0.04), col, P, name="hatbrim")
            box((t * 0.75, t * 0.75, 0.7), (0, 0, t + 0.4), col, P, bevel=0.02, name="hattop")
            box((t * 0.77, t * 0.77, 0.1), (0, 0, t + 0.15), h.get("band", (0.6, 0.1, 0.1)), P, name="band")
        if style == "beanie":
            box((t + 0.1, t + 0.1, 0.4), (0, 0, t + 0.08), col, P, bevel=0.06, name="beanie")
        if style == "bald_ring":
            box((t + 0.06, 0.2, t * 0.4), (0, t / 2 + 0.01, t * 0.55), col, P, name="ring")
            for s in (-1, 1):
                box((0.1, t * 0.6, t * 0.35), (s * (t / 2 + 0.02), 0.1, t * 0.55), col, P, name="ringside")
        if h.get("hood"):
            hc = h["hood"]
            box((t + 0.14, 0.3, t * 0.8), (0, t / 2 + 0.1, t * 0.4), hc, P, bevel=0.05, name="hood")

    def set_face(self, e, f):
        if e not in self.faces:
            e = "neutral"
        for k, pl in self.faces.items():
            pl.hide_render = (k != e)
            pl.hide_viewport = (k != e)
            if f is not None:
                pl.keyframe_insert("hide_render", frame=f)
        self.cur_face = e


def yaw_to(dx, dy):
    return math.atan2(dx, -dy)


def pose_char(ch, a, T, u, fps, ctx):
    """a: actor dict for this shot; T: seconds since shot start; u: 0..1 through shot.
    Returns dict with world pos, yaw, and part rotations."""
    act = a.get("action", "idle")
    for seg in a.get("segments", []):  # [{"at":0.5,"action":"run","expr":"scared"}]
        if u >= seg["at"]:
            act = seg.get("action", act)
    p0 = a.get("pos", [0, 0])
    p1 = a.get("to")
    sp = a.get("move_span", [0.0, 1.0])
    mv = 0.0
    if p1:
        mv = (u - sp[0]) / max(1e-4, sp[1] - sp[0])
        mv = max(0.0, min(1.0, mv))
        if a.get("ease", True):
            mv = ease(mv) if act not in ("walk", "run", "sneak", "panic") else mv
        x = lerp(p0[0], p1[0], mv)
        y = lerp(p0[1], p1[1], mv)
    else:
        x, y = p0
    moving = p1 is not None and sp[0] <= u <= sp[1]
    z = a.get("z", 0.0)
    if "yaw" in a:
        yaw = a["yaw"] * D2R
    else:
        yaw = 0.0
    if p1 and "yaw" not in a and (moving or u > sp[1]):
        yaw = yaw_to(p1[0] - p0[0], p1[1] - p0[1])
    look = a.get("look_at")
    if look and not moving:
        if look == "camera":
            c = ctx.get("cam_pos", (x, y - 5, 2))
            yaw = yaw_to(c[0] - x, c[1] - y)
        elif look in ctx["actor_pos"]:
            tx, ty = ctx["actor_pos"][look]
            yaw = yaw_to(tx - x, ty - y)
    if "turn_to" in a:  # rotate from yaw to turn_to over turn_span
        ts = a.get("turn_span", [0.3, 0.6])
        k = ease((u - ts[0]) / max(1e-4, ts[1] - ts[0]))
        tgt = a["turn_to"]
        if isinstance(tgt, str):
            if tgt == "camera":
                c = ctx.get("cam_pos", (x, y - 5, 2))
                ty_ = yaw_to(c[0] - x, c[1] - y)
            else:
                tx, ty = ctx["actor_pos"].get(tgt, (x, y - 1))
                ty_ = yaw_to(tx - x, ty - y)
        else:
            ty_ = tgt * D2R
        dd = (ty_ - yaw + math.pi) % (2 * math.pi) - math.pi
        yaw = yaw + dd * k
    if "z_to" in a:
        zs = a.get("z_span", [0.2, 0.5])
        z = lerp(z, a["z_to"], ease((u - zs[0]) / max(1e-4, zs[1] - zs[0])))
    P = dict(x=x, y=y, z=z, yaw=yaw, rx=0.0, ry=0.0, hipz=0.0, hiprx=0.0, hipry=0.0,
             leg=[0.0, 0.0], arm=[[0, 0, 0], [0, 0, 0]], head=[0.0, 0.0, 0.0])
    ph = a.get("phase", 0.0)
    t = T + ph
    br = math.sin(2 * math.pi * 0.45 * t)
    # base idle
    P["hipz"] = 0.015 * br
    P["head"][2] = 4 * D2R * math.sin(2 * math.pi * 0.17 * t + 1.0)
    P["arm"][0][1] = -3 * D2R + 2 * D2R * br
    P["arm"][1][1] = 3 * D2R - 2 * D2R * br
    if act in ("walk", "sneak", "dance_walk") and (moving or not p1):
        fr = 1.7 if act != "sneak" else 1.1
        amp = 32 if act != "sneak" else 18
        ph2 = 2 * math.pi * fr * t
        P["leg"] = [amp * D2R * math.sin(ph2), -amp * D2R * math.sin(ph2)]
        P["arm"][0][0] = -amp * 0.8 * D2R * math.sin(ph2)
        P["arm"][1][0] = amp * 0.8 * D2R * math.sin(ph2)
        P["hipz"] = 0.06 * abs(math.sin(ph2)) - 0.03
        if act == "sneak":
            P["hipz"] -= 0.12
            P["hiprx"] = -8 * D2R
            P["arm"][0][0] -= 30 * D2R
            P["arm"][1][0] -= 30 * D2R
        P["hipry"] = 3 * D2R * math.sin(ph2)
    elif act in ("run", "panic") and (moving or not p1):
        ph2 = 2 * math.pi * 2.6 * t
        P["leg"] = [58 * D2R * math.sin(ph2), -58 * D2R * math.sin(ph2)]
        if act == "panic":
            P["arm"][0] = [-160 * D2R + 25 * D2R * math.sin(ph2 * 1.3), 0, 0]
            P["arm"][1] = [-160 * D2R - 25 * D2R * math.sin(ph2 * 1.3), 0, 0]
        else:
            P["arm"][0][0] = -65 * D2R * math.sin(ph2)
            P["arm"][1][0] = 65 * D2R * math.sin(ph2)
        P["hipz"] = 0.12 * abs(math.sin(ph2)) - 0.04
        P["hiprx"] = -14 * D2R
        P["head"][0] = 8 * D2R
    elif act == "talk":
        P["head"][0] = 6 * D2R * math.sin(2 * math.pi * 2.2 * t)
        g = 0.5 + 0.5 * math.sin(2 * math.pi * 0.7 * t)
        P["arm"][1][0] = -(25 + 35 * g) * D2R
        P["arm"][1][1] = 15 * D2R * g
    elif act == "look_around":
        P["head"][2] = 55 * D2R * math.sin(2 * math.pi * 0.33 * t)
        P["head"][0] = -5 * D2R
    elif act == "look_back":
        k = ease(min(1, T / 0.6))
        P["head"][2] = 70 * D2R * k
        P["hipry"] = 0
        P["yaw_add"] = 50 * D2R * k
    elif act == "scared":
        j = math.sin(2 * math.pi * 11 * t)
        P["x"] += 0.02 * j
        P["arm"][0] = [-110 * D2R, 0, 25 * D2R]
        P["arm"][1] = [-110 * D2R, 0, -25 * D2R]
        P["hiprx"] = 6 * D2R
        P["head"][0] = -6 * D2R + 2 * D2R * j
    elif act in ("jump", "cheer"):
        per = 0.75
        k = (t % per) / per
        P["z"] += 1.0 * 4 * k * (1 - k)
        up = -165 * D2R
        P["arm"][0] = [up, 0, 15 * D2R + 15 * D2R * math.sin(2 * math.pi * 3 * t)]
        P["arm"][1] = [up, 0, -15 * D2R - 15 * D2R * math.sin(2 * math.pi * 3 * t)]
        P["leg"] = [-20 * D2R * math.sin(math.pi * k), -20 * D2R * math.sin(math.pi * k)]
    elif act == "flip":
        k = ease(min(1.0, u * 1.25))
        P["z"] += 2.2 * 4 * k * (1 - k)
        P["rx"] = -2 * math.pi * k
        P["arm"][0][0] = P["arm"][1][0] = -170 * D2R * math.sin(math.pi * k)
    elif act == "fall":
        k = ease(min(1, T / 0.5))
        P["rx"] = 85 * D2R * k
        P["z"] += 0.25 * k
        P["arm"][0][2] = 60 * D2R * k
        P["arm"][1][2] = -60 * D2R * k
    elif act == "lie":
        P["rx"] = -88 * D2R
        P["z"] += 0.3
    elif act == "wave":
        P["arm"][1] = [-10 * D2R, 0, 0]
        P["arm"][1][1] = 150 * D2R + 25 * D2R * math.sin(2 * math.pi * 1.8 * t)
        P["arm"][1][0] = 0
    elif act == "point":
        k = ease(min(1, T / 0.35))
        P["arm"][1] = [-92 * D2R * k, 0, 0]
    elif act == "shrug":
        k = 0.5 + 0.5 * math.sin(2 * math.pi * 0.8 * t)
        P["arm"][0] = [-40 * D2R, 0, -40 * D2R * k]
        P["arm"][1] = [-40 * D2R, 0, 40 * D2R * k]
        P["head"][1] = 10 * D2R * k
        P["hipz"] += 0.03 * k
    elif act == "dance":
        b = math.sin(2 * math.pi * 1.8 * t)
        P["hipry"] = 10 * D2R * b
        P["arm"][0] = [-150 * D2R * (0.5 + 0.5 * b), 0, 0]
        P["arm"][1] = [-150 * D2R * (0.5 - 0.5 * b), 0, 0]
        P["z"] += 0.15 * abs(b)
        P["head"][1] = 12 * D2R * b
        P["leg"] = [20 * D2R * b, -20 * D2R * b]
    elif act == "drum":
        b = math.sin(2 * math.pi * 3.0 * t)
        P["arm"][0] = [(-60 + 25 * b) * D2R, 0, 0]
        P["arm"][1] = [(-60 - 25 * b) * D2R, 0, 0]
        P["leg"] = [15 * D2R * math.sin(2 * math.pi * 1.5 * t), -15 * D2R * math.sin(2 * math.pi * 1.5 * t)]
        P["hipz"] = 0.04 * abs(math.sin(2 * math.pi * 1.5 * t))
    elif act == "juggle":
        b = math.sin(2 * math.pi * 2.4 * t)
        P["arm"][0] = [(-70 + 25 * b) * D2R, 0, 0]
        P["arm"][1] = [(-70 - 25 * b) * D2R, 0, 0]
        P["head"][0] = -18 * D2R
    elif act == "trumpet":
        P["arm"][0] = [-85 * D2R, 0, -35 * D2R]
        P["arm"][1] = [-85 * D2R, 0, 35 * D2R]
        P["head"][0] = -12 * D2R + 4 * D2R * math.sin(2 * math.pi * 2 * t)
        P["hiprx"] = 4 * D2R * math.sin(2 * math.pi * 1 * t)
    elif act == "read":
        P["arm"][0] = [-70 * D2R, 0, -20 * D2R]
        P["arm"][1] = [-70 * D2R, 0, 20 * D2R]
        P["head"][0] = 22 * D2R + 4 * D2R * math.sin(2 * math.pi * 0.4 * t)
    elif act == "write":
        P["arm"][1] = [(-75 + 6 * math.sin(2 * math.pi * 4 * t)) * D2R, 0, 10 * D2R * math.sin(2 * math.pi * 1.3 * t)]
        P["arm"][0] = [-60 * D2R, 0, -10 * D2R]
        P["head"][0] = 25 * D2R
    elif act == "sit":
        P["z"] -= 0.45
        P["leg"] = [-88 * D2R, -88 * D2R]
        P["arm"][0][0] = P["arm"][1][0] = -30 * D2R
    elif act == "slump":
        P["z"] -= 0.45
        P["leg"] = [-88 * D2R, -88 * D2R]
        P["hiprx"] = 12 * D2R
        P["head"][0] = 18 * D2R
        P["arm"][0][2] = -8 * D2R
        P["arm"][1][2] = 8 * D2R
    elif act == "knock":
        k = abs(math.sin(2 * math.pi * 2.2 * t))
        P["arm"][1] = [(-80 - 25 * k) * D2R, 0, 0]
    elif act == "reach":
        k = ease(min(1, T / 0.6))
        P["arm"][1] = [-80 * D2R * k, 0, 0]
        P["hiprx"] = 10 * D2R * k
    elif act == "nod":
        P["head"][0] = 12 * D2R * max(0, math.sin(2 * math.pi * 1.2 * t))
    elif act == "stare":
        P["hipz"] = 0.0
        P["head"] = [0, 0, 0]
        P["arm"][0][1] = -2 * D2R
        P["arm"][1][1] = 2 * D2R
    elif act == "pat":
        k = abs(math.sin(2 * math.pi * 1.4 * t))
        P["arm"][1] = [(-75 + 15 * k) * D2R, 0, 0]
        P["head"][0] = 10 * D2R
    elif act == "tired":
        P["hiprx"] = 14 * D2R
        P["head"][0] = 20 * D2R
        P["arm"][0][1] = -2 * D2R
        P["arm"][1][1] = 2 * D2R
        P["hipz"] = -0.04 + 0.03 * br
    elif act == "hug":
        P["arm"][0] = [-80 * D2R, 0, 30 * D2R]
        P["arm"][1] = [-80 * D2R, 0, -30 * D2R]
    elif act == "yawn":
        k = 0.5 + 0.5 * math.sin(2 * math.pi * 0.5 * t - 1.5)
        P["arm"][0] = [-150 * D2R * k, 0, 20 * D2R]
        P["arm"][1] = [-150 * D2R * k, 0, -20 * D2R]
        P["head"][0] = -14 * D2R * k
    if "yaw_add" in P:
        P["yaw"] += P.pop("yaw_add")
    return P, act


def apply_pose(ch, P, f):
    r = ch.root
    r.location = (P["x"], P["y"], P["z"])
    r.rotation_euler = (P["rx"], P["ry"], P["yaw"])
    key(r, "location", f)
    key(r, "rotation_euler", f)
    ch.hip.location = (0, 0, 1.0 + P["hipz"])
    ch.hip.rotation_euler = (P["hiprx"], 0, P["hipry"])
    key(ch.hip, "location", f)
    key(ch.hip, "rotation_euler", f)
    for i in range(2):
        ch.legs[i].rotation_euler = (P["leg"][i], 0, 0)
        key(ch.legs[i], "rotation_euler", f)
        # arm[0]=[x,y,z]; arm index 0 = left side (-x)
        ax, ay, az = P["arm"][i]
        ch.arms[i].rotation_euler = (ax, -ay if i == 0 else ay, az)
        key(ch.arms[i], "rotation_euler", f)
    ch.head.rotation_euler = tuple(P["head"])
    key(ch.head, "rotation_euler", f)


# ----------------------------------------------------------------------------- sets
MOODS = {
    "day": dict(sky=(0.42, 0.66, 1.0), sky_str=0.55, sun=(1.0, 0.95, 0.85), sun_e=2.3, sun_rot=(50, 10, 35), lamps=False),
    "dusk": dict(sky=(0.95, 0.5, 0.38), sky_str=0.55, sun=(1.0, 0.55, 0.3), sun_e=2.2, sun_rot=(76, 0, -60), lamps=True),
    "night": dict(sky=(0.04, 0.055, 0.15), sky_str=0.18, sun=(0.55, 0.65, 1.0), sun_e=0.18, sun_rot=(40, 0, 120), lamps=True),
    "eerie": dict(sky=(0.12, 0.03, 0.06), sky_str=0.2, sun=(0.7, 0.3, 0.4), sun_e=0.15, sun_rot=(40, 0, 120), lamps=True),
    "morning": dict(sky=(0.7, 0.8, 1.0), sky_str=0.5, sun=(1.0, 0.85, 0.65), sun_e=2.1, sun_rot=(68, 0, -20), lamps=False),
}


def world(mood):
    M = MOODS[mood]
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*M["sky"], 1)
    bg.inputs[1].default_value = M["sky_str"]
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = M["sun_e"]
    ld.color = M["sun"]
    ld.angle = 0.08
    so = link(bpy.data.objects.new("sun", ld))
    so.rotation_euler = [v * D2R for v in M["sun_rot"]]
    if mood in ("night", "eerie"):  # stars
        r = random.Random(3)
        sm = mat((1, 1, 1), emit=3)
        for i in range(70):
            a = r.uniform(-1.2, 1.2) + (math.pi if r.random() < 0.5 else 0)
            R = 70
            box((0.25, 0.25, 0.25), (R * math.sin(a), R * math.cos(a), r.uniform(12, 45)), material=sm, name="star")
        box((3, 3, 3), (-30, 60, 32), material=mat((1, 0.97, 0.85), emit=4), name="moon")
    return M


def lamp_post(x, y, on, mood, ctx, name="lamp", col=None, hide_light=False):
    pole = mat((0.15, 0.16, 0.18), rough=0.4)
    box((0.22, 0.22, 4.2), (x, y, 2.1), material=pole, name=name + "_pole")
    box((1.0, 0.22, 0.18), (x, y + 0.0, 4.15), material=pole, name=name + "_arm")
    lc = col or ((1.0, 0.82, 0.5) if mood != "eerie" else (1.0, 0.35, 0.3))
    hm = mat(lc, emit=(9.0 if on else 0.0), unique=True, name=name + "_bulb")
    head = box((0.5, 0.5, 0.22), (x + 0.4, y, 3.95), material=hm, name=name + "_head")
    ld = bpy.data.lights.new(name + "_l", "POINT")
    ld.energy = 650 if on else 0
    ld.color = lc
    ld.shadow_soft_size = 0.4
    lo = link(bpy.data.objects.new(name + "_light", ld))
    lo.location = (x + 0.4, y, 3.6)
    ctx["lamps"][name] = (hm, ld, (x + 0.4, y))
    # light pool on ground (fake bounce), visible at night
    return head


def house(x, y, w, d, h, wall, roof, mood, rng, face=-1, door_col=None, name="house"):
    """face=-1: front faces -Y (door at y - d/2)"""
    box((w, d, h), (x, y, h / 2), wall, name=name)
    # stepped blocky roof
    steps = 3
    for i in range(steps):
        rw = w + 0.6 - i * (w / (steps + 0.5))
        box((rw, d + 0.6, 0.6), (x, y, h + 0.3 + i * 0.6), roof, name=name + "_roof")
    box((0.7, 0.7, 1.6), (x + w * 0.28, y + d * 0.15, h + 1.4), (0.5, 0.25, 0.2), name="chimney")
    fy = y + face * (d / 2 + 0.03)
    dc = door_col or rng.choice([(0.45, 0.25, 0.12), (0.6, 0.1, 0.1), (0.1, 0.3, 0.5), (0.2, 0.4, 0.2)])
    box((1.1, 0.08, 2.1), (x, fy, 1.05), dc, name=name + "_door")
    box((0.12, 0.12, 0.12), (x + 0.38, fy + face * 0.06, 1.05), (0.9, 0.8, 0.3), name="knob")
    lit = mood in ("night", "eerie", "dusk")
    win_col = (1.0, 0.78, 0.45) if lit else (0.55, 0.75, 0.95)
    wm = mat(win_col, emit=(4.0 if lit and rng.random() < 0.75 else 0.0), rough=0.1)
    for wx in (-w * 0.3, w * 0.3):
        for wz in ([1.6] + ([h - 1.3] if h > 4.5 else [])):
            box((1.0, 0.1, 1.0), (x + wx, fy, wz), material=wm, name="window")
            box((1.2, 0.06, 0.12), (x + wx, fy + face * 0.04, wz - 0.56), (0.95, 0.95, 0.95), name="sill")
    box((1.6, 1.0, 0.2), (x, fy + face * 0.5, 0.1), (0.6, 0.6, 0.6), name="step")


def tree(x, y, rng, scale=1.0, name="tree"):
    tk = (0.4, 0.25, 0.12)
    s = scale
    box((0.5 * s, 0.5 * s, 2.2 * s), (x, y, 1.1 * s), tk, name="trunk")
    lc = rng.choice([(0.2, 0.55, 0.2), (0.25, 0.6, 0.25), (0.15, 0.45, 0.2)])
    box((2.4 * s, 2.4 * s, 1.6 * s), (x, y, 2.8 * s), lc, bevel=0.08, name="leaves")
    box((1.6 * s, 1.6 * s, 1.0 * s), (x, y, 4.0 * s), lc, bevel=0.08, name="leaves")


def build_set(setdef, ctx):
    typ = setdef.get("type", "street")
    mood = setdef.get("mood", "day")
    M = world(mood)
    rng = random.Random(hseed(setdef.get("seed", typ)))
    night = mood in ("night", "eerie")
    if typ in ("street", "park"):
        grass = (0.32, 0.62, 0.3) if not night else (0.12, 0.25, 0.14)
        box((140, 140, 0.2), (0, 0, -0.1), grass, name="ground")
        if typ == "street":
            box((140, 6, 0.06), (0, -4.5, 0.0), (0.22, 0.22, 0.24), name="road")
            for i in range(-30, 30):
                box((1.6, 0.25, 0.02), (i * 3.0, -4.5, 0.04), (0.95, 0.85, 0.3), name="line")
            box((140, 2.4, 0.2), (0, -0.3, 0.05), (0.72, 0.72, 0.7), name="sidewalk")
            box((140, 2.4, 0.2), (0, -8.7, 0.05), (0.72, 0.72, 0.7), name="sidewalk2")
            wall_cols = [(0.93, 0.85, 0.65), (0.75, 0.85, 0.95), (0.95, 0.75, 0.75), (0.8, 0.92, 0.75),
                         (0.95, 0.95, 0.9), (0.85, 0.75, 0.95)]
            roof_cols = [(0.6, 0.2, 0.15), (0.25, 0.3, 0.45), (0.35, 0.25, 0.2), (0.3, 0.45, 0.3)]
            home = setdef.get("home")  # {"x":0,"wall":..,"roof":..,"door":..}
            for i in range(-5, 6):
                hx = i * 9.0
                if home and abs(hx - home.get("x", 0)) < 1:
                    house(hx, 7.5, 7, 6, 5.0, home.get("wall", (0.95, 0.9, 0.7)), home.get("roof", (0.6, 0.2, 0.15)),
                          mood, rng, door_col=home.get("door"), name="home")
                else:
                    house(hx, 7.5 + rng.uniform(0, 1.5), rng.uniform(6, 7.5), 6, rng.choice([4.5, 5, 6]),
                          rng.choice(wall_cols), rng.choice(roof_cols), mood, rng, name="house")
                # path to door
                box((1.4, 3.6, 0.04), (hx, 2.7, 0.03), (0.65, 0.6, 0.55), name="path")
                if rng.random() < 0.5:
                    tree(hx + 4.4, 3.2, rng, rng.uniform(0.8, 1.1))
                # houses across the road
                house(hx + 4, -21, rng.uniform(6, 7.5), 6, rng.choice([4.5, 5, 6]), rng.choice(wall_cols),
                      rng.choice(roof_cols), mood, rng, face=1, name="house_far")
            # fences
            for i in range(-45, 46, 2):
                if abs(((i + 45) % 9)) < 1.5:
                    continue
            if setdef.get("lamps", True):
                for i, lx in enumerate(setdef.get("lamp_x", [-36, -27, -18, -9, 0, 9, 18, 27, 36])):
                    lamp_post(lx + 4.5, -1.6, M["lamps"], mood, ctx, name=f"lamp{i}")
        else:  # park
            box((140, 3, 0.05), (0, 0, 0.02), (0.75, 0.68, 0.5), name="path")
            for i in range(26):
                tx = rng.uniform(-40, 40)
                ty = rng.choice([rng.uniform(4, 25), rng.uniform(-25, -5)])
                tree(tx, ty, rng, rng.uniform(0.9, 1.4))
            box((10, 6, 0.1), (12, 9, 0.02), (0.25, 0.5, 0.8), name="pond")
            if setdef.get("lamps", True):
                for i, lx in enumerate([-24, -12, 0, 12, 24]):
                    lamp_post(lx + 3, 2.2, M["lamps"], mood, ctx, name=f"lamp{i}")
            for bx in (-6, 8):
                bench(bx, 2.4, 180)
    elif typ == "room":
        var = setdef.get("variant", "bedroom")
        wall = tuple(setdef.get("wall", (0.85, 0.82, 0.72)))
        floor = tuple(setdef.get("floor", (0.55, 0.38, 0.22)))
        box((12, 10, 0.2), (0, 2, -0.1), floor, name="floor")
        for i in range(-6, 7):
            box((0.04, 10, 0.01), (i, 2, 0.005), (floor[0] * 0.7, floor[1] * 0.7, floor[2] * 0.7), name="plank")
        box((12, 0.3, 6), (0, 7, 3), wall, name="backwall")
        box((0.3, 10, 6), (-6, 2, 3), wall, name="lwall")
        box((0.3, 10, 6), (6, 2, 3), wall, name="rwall")
        box((12, 10, 0.2), (0, 2, 6.1), (0.9, 0.9, 0.88), name="ceiling")
        box((12, 0.32, 0.3), (0, 6.98, 0.15), (0.95, 0.95, 0.95), name="trim")
        # window on back wall: sky colour plane behind it
        wx = setdef.get("window_x", -2.5)
        box((2.6, 0.34, 0.16), (wx, 6.95, 1.6), (0.95, 0.95, 0.95), name="wframe")
        box((2.6, 0.34, 0.16), (wx, 6.95, 4.0), (0.95, 0.95, 0.95), name="wframe")
        box((0.16, 0.34, 2.5), (wx - 1.3, 6.95, 2.8), (0.95, 0.95, 0.95), name="wframe")
        box((0.16, 0.34, 2.5), (wx + 1.3, 6.95, 2.8), (0.95, 0.95, 0.95), name="wframe")
        box((0.1, 0.34, 2.5), (wx, 6.95, 2.8), (0.95, 0.95, 0.95), name="wframe")
        skyc = M["sky"]
        box((2.5, 0.05, 2.3), (wx, 7.1, 2.8), material=mat(skyc, emit=1.2 if not night else 0.6), name="wsky")
        # light
        ld = bpy.data.lights.new("ceil", "AREA")
        ld.energy = 420 if not night else 420
        ld.size = 3
        ld.color = (1.0, 0.9, 0.75)
        lo = link(bpy.data.objects.new("ceil", ld))
        lo.location = (0, 1.5, 5.8)
        ctx["lamps"]["ceil"] = (None, ld, (0, 1.5))
        fl = bpy.data.lights.new("fill", "AREA")
        fl.energy = 110
        fl.size = 6
        fo = link(bpy.data.objects.new("fill", fl))
        fo.location = (0, -6, 3)
        fo.rotation_euler = (90 * D2R, 0, 0)
        # door on right wall
        box((0.1, 1.3, 2.4), (5.82, 4.0, 1.2), setdef.get("door", (0.5, 0.3, 0.15)), name="rdoor")
        box((0.1, 0.12, 0.12), (5.75, 3.55, 1.2), (0.9, 0.8, 0.3), name="knob")
        if var == "bedroom":
            box((2.4, 3.6, 0.6), (3.8, 4.6, 0.3), (0.45, 0.3, 0.2), name="bedframe")
            box((2.3, 3.2, 0.3), (3.8, 4.7, 0.75), setdef.get("blanket", (0.3, 0.5, 0.85)), name="blanket")
            box((1.6, 0.8, 0.3), (3.8, 6.1, 0.95), (0.95, 0.95, 0.95), name="pillow")
            box((3.2, 1.4, 0.15), (-3.6, 5.8, 1.5), (0.6, 0.42, 0.25), name="desk")
            for dx in (-1.5, 1.5):
                box((0.15, 1.3, 1.5), (-3.6 + dx, 5.8, 0.75), (0.5, 0.35, 0.2), name="desk_leg")
            box((3.2, 0.1, 1.2), (0.6, 6.82, 3.5), (0.9, 0.4, 0.3), name="poster")
            box((2.6, 2.0, 0.05), (-0.5, 2.5, 0.03), (0.8, 0.3, 0.35), name="rug")
        elif var == "living":
            box((3.6, 1.4, 0.9), (0.5, 5.6, 0.45), setdef.get("couch", (0.35, 0.45, 0.65)), bevel=0.05, name="couch")
            box((3.6, 0.5, 1.0), (0.5, 6.4, 1.3), setdef.get("couch", (0.35, 0.45, 0.65)), bevel=0.05, name="couchback")
            for s in (-1, 1):
                box((0.4, 1.4, 1.2), (0.5 + s * 2.0, 5.6, 0.6), setdef.get("couch", (0.35, 0.45, 0.65)), bevel=0.05, name="couch_arm")
            box((2.2, 1.0, 0.5), (0.5, 3.2, 0.25), (0.5, 0.35, 0.2), name="table")
            box((2.8, 0.2, 1.6), (-4.6, 2.5, 1.9), (0.08, 0.08, 0.1), rot=(0, 0, 90 * D2R), name="tv")
            box((3.4, 2.6, 0.05), (0.5, 3.5, 0.03), (0.75, 0.6, 0.35), name="rug")
            box((0.8, 0.8, 0.6), (4.8, 6.2, 0.3), (0.5, 0.35, 0.2), name="side")
            box((0.5, 0.5, 0.7), (4.8, 6.2, 0.95), (1.0, 0.85, 0.6), name="lampshade")
        elif var == "classroom":
            box((5.0, 0.1, 2.2), (1.5, 6.8, 3.0), (0.15, 0.3, 0.2), name="board")
            box((5.2, 0.14, 0.12), (1.5, 6.78, 1.85), (0.6, 0.45, 0.3), name="boardframe")
            for row in range(3):
                for c in range(3):
                    dx, dy = -3.5 + c * 3.5, -0.5 + row * 2.3
                    box((1.8, 1.1, 0.12), (dx, dy, 1.15), (0.7, 0.55, 0.35), name="desk")
                    box((0.12, 0.9, 1.1), (dx, dy, 0.55), (0.3, 0.3, 0.32), name="deskleg")
    # extra static props for this set
    for p in setdef.get("props", []):
        build_prop(p, ctx)


def bench(x, y, rotz):
    e = empty("bench", (x, y, 0))
    e.rotation_euler = (0, 0, rotz * D2R)
    box((2.6, 0.7, 0.12), (0, 0, 0.75), (0.55, 0.35, 0.2), e, name="seat")
    box((2.6, 0.12, 0.6), (0, 0.32, 1.2), (0.55, 0.35, 0.2), e, name="back")
    for s in (-1, 1):
        box((0.12, 0.6, 0.75), (s * 1.1, 0, 0.37), (0.2, 0.2, 0.2), e, name="leg")
    return e


# ----------------------------------------------------------------------------- props
def build_prop(p, ctx):
    t = p["type"]
    pos = p.get("pos", [0, 0, 0])
    if len(pos) == 2:
        pos = [pos[0], pos[1], 0]
    col = tuple(p.get("color", (0.8, 0.8, 0.8)))
    root = empty(p.get("name", t), pos)
    root.rotation_euler = (0, 0, p.get("rot", 0) * D2R)
    sz = p.get("size", [1, 1, 1])
    if t == "box":
        box(sz, (0, 0, sz[2] / 2), col, root, bevel=0.02, material=mat(col, emit=p.get("emit", 0)))
    elif t == "sphere":
        sphere(sz[0] / 2, (0, 0, 0), col, root, material=mat(col, emit=p.get("emit", 0), rough=0.35))
    elif t == "lamp":
        r = root
        lamp_post(0, 0, p.get("on", True), ctx["mood"], ctx, name=p.get("name", "plamp"))
        # move created lamp objects under root
        for o in list(bpy.context.scene.objects):
            if o.name.startswith(p.get("name", "plamp")) and o.parent is None and o != r:
                o.parent = r
    elif t == "mailbox":
        box((0.18, 0.18, 1.2), (0, 0, 0.6), (0.3, 0.3, 0.3), root)
        body = box((0.7, 1.0, 0.6), (0, 0, 1.45), col, root, bevel=0.05, name="mb_body")
        box((0.56, 0.02, 0.44), (0, -0.505, 1.45), (0.03, 0.03, 0.05), root, name="mb_mouth")
        lid = empty("mb_lid", (0, -0.5, 1.15), root)
        box((0.72, 0.06, 0.62), (0, -0.02, 0.31), tuple(v * 0.8 for v in col), lid, name="mb_lidm")
        flag = empty("mb_flag", (0.38, 0.2, 1.5), root)
        box((0.05, 0.08, 0.5), (0, 0, 0.2), (0.85, 0.15, 0.1), flag)
        box((0.05, 0.3, 0.18), (0, 0.12, 0.38), (0.85, 0.15, 0.1), flag)
        ctx["pivots"][p.get("name", t) + ".lid"] = lid
        ctx["pivots"][p.get("name", t) + ".flag"] = flag
        if p.get("letter"):
            box((0.4, 0.7, 0.04), (0, 0.05, 1.25), (0.97, 0.95, 0.88), root, name="letter_in")
    elif t == "door":  # freestanding door w/ frame, hinge pivot
        box((0.2, 0.3, 2.6), (-0.7, 0, 1.3), (0.95, 0.95, 0.95), root)
        box((0.2, 0.3, 2.6), (0.7, 0, 1.3), (0.95, 0.95, 0.95), root)
        box((1.6, 0.3, 0.2), (0, 0, 2.6), (0.95, 0.95, 0.95), root)
        hinge = empty("hinge", (-0.6, 0, 0), root)
        box((1.2, 0.1, 2.4), (0.6, 0, 1.2), col, hinge)
        box((0.12, 0.14, 0.12), (1.0, -0.08, 1.2), (0.9, 0.8, 0.3), hinge)
        ctx["pivots"][p.get("name", t) + ".hinge"] = hinge
    elif t == "sign":
        box((0.15, 0.15, 2.2), (0, 0, 1.1), (0.4, 0.4, 0.42), root)
        w = p.get("w", 1.8)
        box((w, 0.08, 0.7), (0, 0, 2.2), col, root, bevel=0.02)
        text_obj(p.get("text", ""), (0, -0.06, 2.2), 0.36 * p.get("text_scale", 1.0), tuple(p.get("text_color", (1, 1, 1))), root)
    elif t == "banner":
        w = p.get("w", 4)
        box((w, 0.08, 1.0), (0, 0, sz[2] if len(sz) > 2 else 3), col, root)
        text_obj(p.get("text", ""), (0, -0.06, sz[2] if len(sz) > 2 else 3), 0.5, tuple(p.get("text_color", (1, 1, 1))), root)
    elif t == "tree":
        tree(0, 0, random.Random(hseed(p.get("name", "t"))), p.get("scale", 1.0))
        for o in list(bpy.context.scene.objects):
            if o.name.startswith(("trunk", "leaves")) and o.parent is None and (o.location - root.location).length < 0.01 + 6:
                pass
    elif t == "fallen_tree":
        box((0.6, 6.0, 0.6), (0, 0, 0.3), (0.4, 0.25, 0.12), root)
        for dy in (-1.5, 0.5, 2.5):
            box((1.8, 1.6, 1.2), (0.2, dy, 0.7), (0.2, 0.5, 0.2), root, bevel=0.06)
        box((2.5, 0.3, 0.9), (0, -3.5, 0.45), (0.95, 0.75, 0.1), root)
    elif t == "car" or t == "truck" or t == "bus":
        L = {"car": 4.0, "truck": 5.0, "bus": 9.0}[t]
        H = {"car": 1.0, "truck": 1.6, "bus": 2.2}[t]
        box((L, 2.0, H), (0, 0, 0.5 + H / 2), col, root, bevel=0.06)
        cab = 0.9 if t == "car" else H * 0.5
        box((L * (0.55 if t == "car" else 0.95), 1.9, cab), (-0.1 if t == "car" else 0, 0, 0.5 + H + cab / 2 - (0 if t == "car" else H * 0.5)),
            (0.6, 0.8, 0.95) if t == "car" else col, root, bevel=0.04)
        win = mat((0.55, 0.75, 0.9), rough=0.1, emit=(1.5 if ctx["mood"] in ("night", "eerie") else 0))
        if t != "car":
            for i in range(int(L // 1.6)):
                box((1.1, 2.04, 0.7), (-L / 2 + 0.9 + i * 1.6, 0, 0.5 + H - 0.5), root, material=win)
        for sx in (-L / 2 + 0.9, L / 2 - 0.9):
            for sy in (-1.0, 1.0):
                cyl(0.45, 0.3, (sx, sy + (0.15 if sy < 0 else -0.15) - (0.15 if sy < 0 else -0.15), 0.45), (0.1, 0.1, 0.1),
                    root, rot=(90 * D2R, 0, 0))
        hl = mat((1, 1, 0.85), emit=8)
        for sy in (-0.6, 0.6):
            box((0.1, 0.4, 0.25), (L / 2 + 0.02, sy, 0.9), root, material=hl)
        if p.get("text"):
            text_obj(p["text"], (0, -1.02, 0.5 + H / 2), 0.45, (1, 1, 1), root)
    elif t == "drum":
        cyl(0.45, 0.55, (0, 0, 0), col, root)
        cyl(0.47, 0.05, (0, 0, 0.55), (0.95, 0.95, 0.9), root)
    elif t == "cake":
        cyl(1.6, 1.0, (0, 0, 0), col, root, verts=24)
        cyl(1.6, 0.12, (0, 0, 1.0), (1, 1, 1), root, verts=24)
        cyl(1.1, 0.9, (0, 0, 1.1), (0.98, 0.7, 0.8), root, verts=24)
        cyl(1.1, 0.1, (0, 0, 2.0), (1, 1, 1), root, verts=24)
        for i in range(6):
            a = i * math.pi / 3
            box((0.1, 0.1, 0.5), (0.7 * math.cos(a), 0.7 * math.sin(a), 2.3), (0.9, 0.9, 0.3), root)
            box((0.12, 0.12, 0.14), (0.7 * math.cos(a), 0.7 * math.sin(a), 2.62), root,
                material=mat((1, 0.7, 0.2), emit=8))
    elif t == "trumpet":
        box((0.7, 0.12, 0.12), (0, 0, 0), (0.95, 0.75, 0.2), root, material=mat((0.95, 0.75, 0.2), rough=0.25, metal=0.8))
        cyl(0.18, 0.25, (0.45, 0, 0), (0.95, 0.75, 0.2), root, rot=(0, 90 * D2R, 0),
            material=mat((0.95, 0.75, 0.2), rough=0.25, metal=0.8))
    elif t == "letter":
        box((sz[0] if p.get("size") else 0.5, 0.03, sz[1] if p.get("size") else 0.35), (0, 0, 0), (0.97, 0.95, 0.88), root)
    elif t == "desk":
        box((2.6, 1.3, 0.12), (0, 0, 1.2), (0.6, 0.42, 0.25), root)
        for dx in (-1.2, 1.2):
            box((0.12, 1.2, 1.2), (dx, 0, 0.6), (0.5, 0.35, 0.2), root)
    elif t == "chair":
        box((0.9, 0.9, 0.1), (0, 0, 0.55), (0.5, 0.35, 0.2), root)
        box((0.9, 0.1, 1.0), (0, 0.42, 1.05), (0.5, 0.35, 0.2), root)
        for dx in (-0.38, 0.38):
            for dy in (-0.38, 0.38):
                box((0.1, 0.1, 0.55), (dx, dy, 0.27), (0.3, 0.2, 0.12), root)
    elif t == "stack":  # pile of letters on desk
        for i in range(p.get("n", 6)):
            box((0.5, 0.35, 0.02), (random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), i * 0.025),
                (0.97, 0.95, 0.88), root, rot=(0, 0, random.uniform(-0.4, 0.4)))
    elif t == "fence":
        n = p.get("n", 6)
        for i in range(n):
            box((0.18, 0.18, 1.2), (i * 0.8, 0, 0.6), col, root)
        box((n * 0.8, 0.1, 0.15), ((n - 1) * 0.4, 0, 0.85), col, root)
        box((n * 0.8, 0.1, 0.15), ((n - 1) * 0.4, 0, 0.45), col, root)
    elif t == "confetti":
        r = random.Random(5)
        for i in range(p.get("n", 60)):
            c = r.choice([(1, 0.3, 0.3), (0.3, 0.6, 1), (1, 0.9, 0.2), (0.4, 0.9, 0.4), (1, 0.5, 0.9)])
            o = box((0.12, 0.12, 0.02), (r.uniform(-4, 4), r.uniform(-3, 3), r.uniform(0.5, 6)), c, root,
                    rot=(r.uniform(0, 3), r.uniform(0, 3), 0), name="conf")
            ctx["confetti"].append(o)
    elif t == "bench":
        b = bench(0, 0, 0)
        b.parent = root
    elif t == "pen":
        box((0.05, 0.05, 0.45), (0, 0, 0), (0.1, 0.2, 0.6), root, rot=(0, 70 * D2R, 0))
    ctx["props"][p.get("name", t)] = root
    return root


def anim_prop(p, ctx, f0, n, fps):
    """Shot-level prop animations."""
    name = p.get("name", p["type"])
    root = ctx["props"].get(name)
    an = p.get("anim")
    if not an or root is None:
        return
    for k in range(n):
        f = f0 + k
        u = k / max(1, n - 1)
        T = k / fps
        a = an["type"]
        if a == "move":
            s0, s1 = an.get("span", [0, 1])
            m = ease((u - s0) / max(1e-4, s1 - s0)) if an.get("ease", True) else max(0, min(1, (u - s0) / max(1e-4, s1 - s0)))
            P0, P1 = p["pos"], an["to"]
            P0 = list(P0) + [0] * (3 - len(P0))
            P1 = list(P1) + [0] * (3 - len(P1))
            root.location = [lerp(P0[i], P1[i], m) for i in range(3)]
            key(root, "location", f)
        elif a == "spin":
            root.rotation_euler[2] = p.get("rot", 0) * D2R + an.get("speed", 90) * D2R * T
            key(root, "rotation_euler", f)
        elif a == "bob":
            P0 = list(p["pos"]) + [0] * (3 - len(p["pos"]))
            root.location = (P0[0], P0[1], P0[2] + an.get("amp", 0.3) * math.sin(2 * math.pi * an.get("freq", 0.6) * T))
            key(root, "location", f)
        elif a == "juggle":
            P0 = list(p["pos"]) + [0] * (3 - len(p["pos"]))
            ph = an.get("phase", 0)
            q = (T * an.get("freq", 0.9) + ph) % 1.0
            side = 1 if (int(T * an.get("freq", 0.9) + ph) % 2) else -1
            xx = side * (0.5 - q) * 1.0
            root.location = (P0[0] + xx * math.cos(an.get("yaw", 0) * D2R), P0[1] + xx * math.sin(an.get("yaw", 0) * D2R), P0[2] + 2.0 * 4 * q * (1 - q))
            key(root, "location", f)
        elif a == "pop":  # appear at time with overshoot scale
            at = an.get("at", 0.5)
            s = 0.0 if u < at else min(1.0, (u - at) * n / fps / 0.25)
            s = s * (1 + 0.25 * math.sin(math.pi * s)) if s > 0 else 0.001
            root.scale = (s, s, s)
            key(root, "scale", f)
        elif a == "vanish":
            at = an.get("at", 0.5)
            s = 1.0 if u < at else max(0.001, 1 - (u - at) * n / fps / 0.2)
            root.scale = (s, s, s)
            key(root, "scale", f)
        elif a == "shake":
            P0 = list(p["pos"]) + [0] * (3 - len(p["pos"]))
            j = math.sin(T * 60) * an.get("amp", 0.05)
            root.location = (P0[0] + j, P0[1], P0[2])
            key(root, "location", f)
    # pivots (mailbox lid / door hinge)
    if an["type"] in ("open", "close"):
        pv = ctx["pivots"].get(name + "." + an.get("part", "hinge"))
        if pv is None:
            return
        axis = an.get("axis", 2)
        ang = an.get("angle", -100) * D2R
        s0, s1 = an.get("span", [0.2, 0.5])
        for k in range(n):
            u = k / max(1, n - 1)
            m = ease((u - s0) / max(1e-4, s1 - s0))
            if an["type"] == "close":
                m = 1 - m
            r = [0, 0, 0]
            r[axis] = ang * m
            pv.rotation_euler = r
            key(pv, "rotation_euler", f0 + k)


def anim_lamps(shot, ctx, f0, n, fps):
    """lights: [{"lamp":"lamp3","off_at":0.4,"flicker":true}] or {"on_at":..}"""
    for L in shot.get("lights", []):
        lam = ctx["lamps"].get(L["lamp"])
        if not lam:
            continue
        hm, ld, _ = lam
        base_e = 650 if L["lamp"] != "ceil" else ld.energy
        for k in range(n):
            u = k / max(1, n - 1)
            on = True
            if "off_at" in L:
                on = u < L["off_at"]
                if L.get("flicker", True) and L["off_at"] - 0.18 < u < L["off_at"]:
                    on = (int(k * 1.7) % 3) != 0
            if "on_at" in L:
                on = u >= L["on_at"]
            ld.energy = base_e if on else 0.0
            ld.keyframe_insert("energy", frame=f0 + k)
            if hm is not None:
                b = hm.node_tree.nodes["Principled BSDF"]
                b.inputs["Emission Strength"].default_value = 9.0 if on else 0.0
                b.inputs["Emission Strength"].keyframe_insert("default_value", frame=f0 + k)


# ----------------------------------------------------------------------------- camera
def cam_track(shot, ctx, actors_track, n, fps):
    """returns list of (pos, target) per frame."""
    C = shot.get("camera", {})
    typ = C.get("type", "medium")
    tgt = C.get("target")
    tgt2 = C.get("target2")
    az = C.get("az", 15) * D2R
    out = []

    def tpos(name, k, hgt=None):
        if isinstance(name, (list, tuple)):
            return list(name) + ([1.8] if len(name) == 2 else [])
        if name in actors_track:
            x, y, z, yaw, sc = actors_track[name][k]
            return [x, y, (hgt if hgt is not None else C.get("aim_h", 2.35)) * sc + z * 0.6]
        return [0, 0, 1.8]

    base_yaw = 0.0
    if isinstance(tgt, str) and tgt in actors_track:
        base_yaw = actors_track[tgt][0][3]
    if "yaw" in C:
        base_yaw = C["yaw"] * D2R
    for k in range(n):
        u = k / max(1, n - 1)
        if tgt2 and typ not in ("ots",):
            a = tpos(tgt, k)
            b = tpos(tgt2, k)
            T = [(a[i] + b[i]) / 2 for i in range(3)]
        else:
            T = tpos(tgt, k)
        A = base_yaw + az
        fx, fy = math.sin(A), -math.cos(A)  # front direction of target
        dist = C.get("dist", 6.0)
        h = C.get("height", T[2] + 0.2)
        if typ == "dolly_in":
            dist = lerp(C.get("dist", 7.5), C.get("dist_end", 3.6), ease(u))
        elif typ == "dolly_out":
            dist = lerp(C.get("dist", 3.5), C.get("dist_end", 8.0), ease(u))
        elif typ == "push_in":
            dist = lerp(C.get("dist", 5.5), C.get("dist_end", 2.4), ease(min(1, u / 0.45)))
        elif typ == "closeup":
            dist = C.get("dist", 2.7)
            T[2] = tpos(tgt, k, 2.4)[2] if not isinstance(tgt, list) else T[2]
        elif typ == "low":
            h = C.get("height", 0.5)
            dist = lerp(C.get("dist", 4.5), C.get("dist_end", C.get("dist", 4.5) - 0.8), u)
        elif typ == "high":
            h = C.get("height", 9.0)
            dist = C.get("dist", 6.5)
        elif typ == "orbit":
            A += lerp(-C.get("sweep", 50) / 2, C.get("sweep", 50) / 2, ease(u)) * D2R
            fx, fy = math.sin(A), -math.cos(A)
        elif typ == "pan":
            off = lerp(-C.get("travel", 3.0), C.get("travel", 3.0), ease(u))
            rx, ry = -fy, fx  # right vector (perp)
            T = [T[0] + off * rx * 0.5, T[1] + off * ry * 0.5, T[2]]
        elif typ == "track":  # side tracking of moving target
            pass
        elif typ == "wide":
            dist = lerp(C.get("dist", 13.0), C.get("dist_end", C.get("dist", 13.0) - 1.5), u)
            h = C.get("height", 3.5)
        if typ == "ots" and tgt2:
            a = tpos(tgt, k)  # over shoulder of tgt, looking at tgt2
            b = tpos(tgt2, k)
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy) or 1
            dx, dy = dx / L, dy / L
            side = C.get("side", 1)
            pos = [a[0] - dx * 1.6 + (-dy) * 0.9 * side, a[1] - dy * 1.6 + dx * 0.9 * side, a[2] + 0.35]
            T = [b[0], b[1], b[2] - 0.1]
            dd = lerp(0, 0.4, ease(u))
            pos = [pos[0] + dx * dd, pos[1] + dy * dd, pos[2]]
            out.append((pos, T))
            continue
        if "pos" in C:  # explicit camera path
            p0 = C["pos"]
            p1 = C.get("pos_end", p0)
            m = ease(u)
            pos = [lerp(p0[i], p1[i], m) for i in range(3)]
            if "look" in C:
                l0 = C["look"]
                l1 = C.get("look_end", l0)
                T = [lerp(l0[i], l1[i], m) for i in range(3)]
            out.append((pos, T))
            continue
        pos = [T[0] + fx * dist, T[1] + fy * dist, h if typ in ("low", "high", "wide") or "height" in C else T[2] + 0.25]
        out.append((pos, T))
    # keep camera out of geometry: street sets -> mirror to road side; rooms -> clamp inside walls
    st = ctx.get("set_type", "street")
    fixed = []
    for pos, T in out:
        pos = list(pos)
        if "pos" not in C:
            if st in ("street", "park"):
                lim = 2.6 if st == "street" else 6
                if pos[1] > T[1] + 0.3 and not C.get("allow_back"):
                    pos[1] = T[1] - (pos[1] - T[1])
                pos[1] = min(pos[1], lim)
                pos[1] = max(pos[1], -15.5)
            elif st == "room":
                pos[0] = max(-5.5, min(5.5, pos[0]))
                pos[1] = max(-12, min(6.4, pos[1]))
                pos[2] = max(0.3, min(5.6, pos[2]))
        fixed.append((pos, T))
    out = fixed
    # smooth tracking (first-order lag) to avoid jitter on walking targets
    sm = C.get("smooth", 0.12)
    if sm > 0 and len(out) > 1:
        sp = [list(out[0][0])]
        st = [list(out[0][1])]
        alpha = 1 - math.exp(-1.0 / (fps * sm))
        for k in range(1, len(out)):
            sp.append([sp[-1][i] + (out[k][0][i] - sp[-1][i]) * alpha for i in range(3)])
            st.append([st[-1][i] + (out[k][1][i] - st[-1][i]) * alpha for i in range(3)])
        out = list(zip(sp, st))
    return out


def look_rot(pos, tgt):
    from mathutils import Vector
    d = Vector(tgt) - Vector(pos)
    return d.to_track_quat("-Z", "Y").to_euler()


# ----------------------------------------------------------------------------- shot
def render_shot(shot, TL, chars_spec, frames_dir, facedir):
    global _MATS
    _MATS = {}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    fps = TL["fps"]
    f0 = shot["start_frame"] + 1
    n = shot["n_frames"]
    setdef = dict(TL["sets"][shot["set"]])
    if shot.get("mood"):
        setdef["mood"] = shot["mood"]
    ctx = {"lamps": {}, "props": {}, "pivots": {}, "mood": setdef.get("mood", "day"), "confetti": [], "actor_pos": {},
           "set_type": setdef.get("type", "street")}
    build_set(setdef, ctx)
    for p in shot.get("props", []):
        build_prop(p, ctx)
    # characters
    chars = {}
    for a in shot.get("actors", []):
        cid = a["char"]
        key_id = a.get("as", cid)
        ch = Char(key_id, chars_spec[cid], facedir)
        chars[key_id] = (ch, a)
        ctx["actor_pos"][key_id] = tuple(a.get("pos", [0, 0])[:2])
    # pre-pass: actor tracks for camera
    track = {}
    for k_id, (ch, a) in chars.items():
        tr = []
        for k in range(n):
            u = k / max(1, n - 1)
            P, _ = pose_char(ch, a, k / fps, u, fps, ctx)
            tr.append((P["x"], P["y"], P["z"], P["yaw"], ch.scale))
        track[k_id] = tr
    cams = cam_track(shot, ctx, track, n, fps)
    ctx["cam_pos"] = cams[0][0]
    # light culling: drop point lights far from the camera path (big speed win)
    cx = [c[0][0] for c in cams]
    cy = [c[0][1] for c in cams]
    for nm, (hm, ld, (lx, ly)) in list(ctx["lamps"].items()):
        dmin = min(math.hypot(lx - a, ly - b) for a, b in zip(cx[::6], cy[::6]))
        if dmin > shot.get("light_cull", 26) and nm != "ceil":
            for o in [o for o in bpy.data.objects if o.data == ld]:
                bpy.data.objects.remove(o)
            del ctx["lamps"][nm]
    # camera object
    cd = bpy.data.cameras.new("cam")
    C = shot.get("camera", {})
    cd.lens = C.get("lens", 30)
    cd.sensor_fit = "AUTO"
    cam = link(bpy.data.objects.new("cam", cd))
    sc.camera = cam
    rs = random.Random(hseed(shot["index"]))
    shake = C.get("shake", 0.0)
    if C.get("dof"):
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = C.get("fstop", 2.8)
    for k in range(n):
        f = f0 + k
        pos, tg = cams[k]
        cam.location = pos
        e = look_rot(pos, tg)
        if shake > 0:
            T = k / fps
            e.x += shake * 0.02 * (math.sin(T * 13.1 + 1) + 0.6 * math.sin(T * 29.3))
            e.y += shake * 0.012 * math.sin(T * 17.7 + 2)
            e.z += shake * 0.02 * (math.sin(T * 11.3 + 3) + 0.5 * math.sin(T * 23.9))
        cam.rotation_euler = e
        key(cam, "location", f)
        key(cam, "rotation_euler", f)
        if C.get("dof"):
            from mathutils import Vector
            cd.dof.focus_distance = (Vector(tg) - Vector(pos)).length
            cd.dof.keyframe_insert("focus_distance", frame=f)
    ctx["cam_pos"] = cams[n // 2][0]
    # bake character keys
    for k_id, (ch, a) in chars.items():
        blink_t = rs.uniform(0.5, 2.5)
        for k in range(n):
            f = f0 + k
            u = k / max(1, n - 1)
            T = k / fps
            P, act = pose_char(ch, a, T, u, fps, ctx)
            apply_pose(ch, P, f)
            ex = a.get("expr", "neutral")
            for seg in a.get("segments", []):
                if u >= seg["at"] and "expr" in seg:
                    ex = seg["expr"]
            if a.get("talking") or act == "talk":
                if int(T * 7) % 2 == 0 and ex in ("neutral", "smile", "worried", "angry", "grin", "sus"):
                    ex = "talk"
            if T >= blink_t and T < blink_t + 0.12 and ex not in ("blink", "sleepy"):
                ex = "blink"
            if T >= blink_t + 0.12:
                blink_t = T + rs.uniform(2.2, 4.0)
            if ex != ch.cur_face or k == 0:
                ch.set_face(ex, f)
    for p in shot.get("props", []):
        anim_prop(p, ctx, f0, n, fps)
    for p in TL["sets"][shot["set"]].get("props", []):
        pass
    # confetti fall
    for i, o in enumerate(ctx["confetti"]):
        z0 = o.location.z
        for k in range(0, n, 2):
            T = k / fps
            o.location.z = (z0 - T * 1.2) % 6.5
            o.rotation_euler.x += 0.3
            key(o, "location", f0 + k)
            key(o, "rotation_euler", f0 + k)
    anim_lamps(shot, ctx, f0, n, fps)
    # render settings
    R = TL["render"]
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = int(os.environ.get("ITT_SAMPLES", R.get("samples", 8)))
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = os.environ.get("ITT_NODENOISE") is None
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 1
    sc.cycles.transparent_max_bounces = 4
    sc.cycles.light_sampling_threshold = 0.02
    sc.render.use_persistent_data = True
    sc.render.resolution_x = R["w"]
    sc.render.resolution_y = R["h"]
    sc.render.fps = fps
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = setdef.get("exposure", 0.0)
    sc.render.image_settings.file_format = "PNG"
    sc.frame_start = f0
    sc.frame_end = f0 + n - 1
    sc.render.filepath = os.path.join(frames_dir, "f_#####")
    sc.render.use_overwrite = True
    if shot.get("_preview"):
        for fr in (f0 + n // 2,):
            sc.frame_set(fr)
            sc.render.filepath = os.path.join(frames_dir, "p_%03d.png" % shot["index"])
            bpy.ops.render.render(write_still=True)
        return
    if os.environ.get("ITT_MAXF"):
        sc.frame_end = f0 + int(os.environ["ITT_MAXF"]) - 1
    bpy.ops.render.render(animation=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    tl_path, frames_dir = argv[0], argv[1]
    preview = "--preview" in argv
    argv = [a for a in argv if a != "--preview"]
    only = set(int(x) for x in argv[2:])
    TL = json.load(open(tl_path))
    os.makedirs(frames_dir, exist_ok=True)
    facedir = os.path.join(os.path.dirname(frames_dir.rstrip("/")), "faces")
    log = open(os.path.join(os.path.dirname(frames_dir.rstrip("/")), "render_log.txt"), "a")
    for shot in TL["shots"]:
        if only and shot["index"] not in only:
            continue
        last = os.path.join(frames_dir, "f_%05d.png" % (shot["start_frame"] + shot["n_frames"]))
        first = os.path.join(frames_dir, "f_%05d.png" % (shot["start_frame"] + 1))
        if os.path.exists(last) and os.path.exists(first) and not only and not preview:
            continue
        if preview:
            shot = dict(shot)
            shot["_preview"] = True
        t0 = time.time()
        render_shot(shot, TL, TL["characters"], frames_dir, facedir)
        dt = time.time() - t0
        msg = f"shot {shot['index']} frames {shot['n_frames']} {dt:.1f}s ({dt / shot['n_frames']:.2f}s/frame)"
        print("SHOTDONE", msg, flush=True)
        log.write(msg + "\n")
        log.flush()


if __name__ == "__main__":
    main()
