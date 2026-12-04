"""Shared helpers for Salt Horizon hero assets (UE5): mesh building from numpy arrays,
parallel-transport frames, and a small node-material builder. Imported by nature_hero.py."""
import math

import bpy  # noqa: F401  (bpy first: bmesh / mathutils need it loaded)
import numpy as np
from mathutils import Vector


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def srgb2lin(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


# ------------------------------------------------------------------ geometry


class MeshBuilder:
    """Accumulates vertices / quads / tris with per-loop UVs and a material index per face."""

    def __init__(self):
        self.v = []
        self.f = []
        self.uv = []      # per face: list of (u, v)
        self.mi = []

    def add_verts(self, pts):
        base = len(self.v)
        self.v.extend(tuple(map(float, p)) for p in pts)
        return base

    def face(self, idx, uvs, mat):
        self.f.append(tuple(idx))
        self.uv.append([tuple(map(float, t)) for t in uvs])
        self.mi.append(mat)

    def grid(self, pts, uvs, mat, flip=False):
        """pts: (rows, cols, 3) with rows along the length; uvs: (rows, cols, 2). Returns base index."""
        R, C = pts.shape[:2]
        base = self.add_verts(pts.reshape(-1, 3))
        for r in range(R - 1):
            for c in range(C - 1):
                a, b = base + r * C + c, base + r * C + c + 1
                d, e = base + (r + 1) * C + c, base + (r + 1) * C + c + 1
                ua, ub, ud, ue = uvs[r, c], uvs[r, c + 1], uvs[r + 1, c], uvs[r + 1, c + 1]
                if flip:
                    self.face((a, d, e, b), (ua, ud, ue, ub), mat)
                else:
                    self.face((a, b, e, d), (ua, ub, ue, ud), mat)
        return base

    def build(self, name, materials, smooth=True):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        uvl = me.uv_layers.new(name="UVMap")
        flat = [t for face in self.uv for t in face]
        uvl.data.foreach_set("uv", np.array(flat, np.float32).ravel())
        for m in materials:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(self.mi, np.int32))
        me.polygons.foreach_set("use_smooth", np.full(len(self.f), smooth, bool))
        me.validate(clean_customdata=False)
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return o


def frames(points):
    """Parallel-transport frames along a polyline: returns tangents, normals, binormals (N,3)."""
    P = np.asarray(points, np.float64)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    up = np.array([0.0, 0.0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    N = np.zeros_like(P)
    n = np.cross(T[0], up)
    n /= np.linalg.norm(n)
    N[0] = n
    for i in range(1, len(P)):
        b = np.cross(T[i - 1], T[i])
        s = np.linalg.norm(b)
        if s > 1e-8:
            b /= s
            ang = math.acos(max(-1.0, min(1.0, float(np.dot(T[i - 1], T[i])))))
            n = _rot(n, b, ang)
        n = n - T[i] * np.dot(n, T[i])
        n /= np.linalg.norm(n)
        N[i] = n
    B = np.cross(T, N)
    return T, N, B


def _rot(v, axis, ang):
    c, s = math.cos(ang), math.sin(ang)
    return v * c + np.cross(axis, v) * s + axis * np.dot(axis, v) * (1 - c)


def tube(mb, points, radii, mat, sides=12, u_scale=1.0, radial_fn=None, cap_end=True, weld=True, cap_start=False):
    """Sweep a circle along points (seam column duplicated for clean UVs; welded afterwards by
    the caller via weld_seams). radii: per point. radial_fn(i, ang) -> radius multiplier.
    UV: u around (0..u_scale), v = distance along the path in metres."""
    P = np.asarray(points, np.float64)
    T, N, B = frames(P)
    dist = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    angs = np.linspace(0, 2 * math.pi, sides + 1)
    pts = np.zeros((len(P), sides + 1, 3))
    uvs = np.zeros((len(P), sides + 1, 2))
    for i in range(len(P)):
        for k, a in enumerate(angs):
            ak = a if k < sides else 0.0
            r = radii[i] * (radial_fn(i, ak) if radial_fn else 1.0)
            pts[i, k] = P[i] + (N[i] * math.cos(ak) + B[i] * math.sin(ak)) * r
            uvs[i, k] = (k / sides * u_scale, dist[i])
    base = mb.grid(pts, uvs, mat, flip=True)
    if cap_end:
        c = mb.add_verts([P[-1] + T[-1] * radii[-1] * 0.25])
        ring0 = base + (len(P) - 1) * (sides + 1)
        for k in range(sides):
            mb.face((ring0 + k, ring0 + k + 1, c), ((0, 0), (0.05, 0), (0.025, 0.05)), mat)
    if cap_start:
        c = mb.add_verts([P[0] - T[0] * radii[0] * 0.25])
        for k in range(sides):
            mb.face((base + k + 1, base + k, c), ((0.05, 0), (0, 0), (0.025, 0.05)), mat)
    return pts


def weld(o, dist=1e-5):
    """Merge duplicated seam vertices (UVs stay split per loop)."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bm.to_mesh(o.data)
    bm.free()


# ------------------------------------------------------------------ materials


class NodeMat:
    """Build a Principled material from procedural nodes. All colours are given in sRGB."""

    def __init__(self, name, two_sided=False):
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.nt = self.m.node_tree
        self.bsdf = next(n for n in self.nt.nodes if n.type == "BSDF_PRINCIPLED")
        self.tc = self.nt.nodes.new("ShaderNodeTexCoord")
        self.m.use_backface_culling = not two_sided

    # sockets -------------------------------------------------------
    @property
    def obj(self):
        return self.tc.outputs["Object"]

    @property
    def uv(self):
        return self.tc.outputs["UV"]

    def _in(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, (tuple, list)):
            sock.default_value = tuple(v) + ((1.0,) if len(v) == 3 and len(sock.default_value) == 4 else ())
        else:
            sock.default_value = v

    def node(self, kind, **kw):
        n = self.nt.nodes.new(kind)
        for k, v in kw.items():
            if k.startswith("_"):
                setattr(n, k[1:], v)
            else:
                self._in(n.inputs[k], v)
        return n

    # building blocks ----------------------------------------------
    def vec(self, co, scale=(1, 1, 1), offset=(0, 0, 0)):
        n = self.node("ShaderNodeMapping", Vector=co)
        n.inputs["Scale"].default_value = scale
        n.inputs["Location"].default_value = offset
        return n.outputs[0]

    def sep(self, co):
        n = self.node("ShaderNodeSeparateXYZ", Vector=co)
        return n.outputs["X"], n.outputs["Y"], n.outputs["Z"]

    def noise(self, co, scale, detail=4.0, rough=0.55, distortion=0.0, out="Fac"):
        n = self.node("ShaderNodeTexNoise", Vector=co, Scale=scale, Detail=detail, Roughness=rough, Distortion=distortion)
        return n.outputs[out]

    def voronoi(self, co, scale, feature="F1", out="Distance", rand=1.0):
        n = self.node("ShaderNodeTexVoronoi", Vector=co, Scale=scale, Randomness=rand, _feature=feature)
        return n.outputs[out]

    def math(self, op, a, b=None, clamp=False):
        n = self.nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.use_clamp = clamp
        self._in(n.inputs[0], a)
        if b is not None:
            self._in(n.inputs[1], b)
        return n.outputs[0]

    def mul(self, a, b):
        return self.math("MULTIPLY", a, b)

    def add(self, a, b):
        return self.math("ADD", a, b)

    def sstep(self, x, a, b):
        n = self.node("ShaderNodeMapRange", Value=x, **{"From Min": a, "From Max": b})
        n.interpolation_type = "SMOOTHSTEP"
        return n.outputs["Result"]

    def remap(self, x, a, b, c=0.0, d=1.0):
        n = self.node("ShaderNodeMapRange", Value=x, **{"From Min": a, "From Max": b, "To Min": c, "To Max": d})
        return n.outputs["Result"]

    def ramp(self, x, stops):
        n = self.node("ShaderNodeValToRGB", Fac=x)
        el = n.color_ramp.elements
        while len(el) > 1:
            el.remove(el[-1])
        el[0].position = stops[0][0]
        el[0].color = (*srgb2lin(stops[0][1]), 1)
        for pos, c in stops[1:]:
            e = el.new(pos)
            e.color = (*srgb2lin(c), 1)
        return n.outputs["Color"]

    def mix(self, a, b, f, mode="MIX"):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "RGBA"
        n.blend_type = mode
        self._in(n.inputs[0], f)
        self._in(n.inputs[6], a if isinstance(a, bpy.types.NodeSocket) else (*srgb2lin(a), 1))
        self._in(n.inputs[7], b if isinstance(b, bpy.types.NodeSocket) else (*srgb2lin(b), 1))
        return n.outputs[2]

    def mixf(self, a, b, f):
        n = self.nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        self._in(n.inputs[0], f)
        self._in(n.inputs[2], a)
        self._in(n.inputs[3], b)
        return n.outputs[0]

    # outputs -----------------------------------------------------
    def out(self, color, rough=0.8, height=None, bump=1.0, bump_dist=0.01, metal=0.0):
        self._in(self.bsdf.inputs["Base Color"], color if isinstance(color, bpy.types.NodeSocket) else (*srgb2lin(color), 1))
        self._in(self.bsdf.inputs["Roughness"], rough)
        self._in(self.bsdf.inputs["Metallic"], metal)
        if height is not None:
            b = self.node("ShaderNodeBump", Height=height, Strength=bump, Distance=bump_dist)
            self.nt.links.new(b.outputs["Normal"], self.bsdf.inputs["Normal"])
        return self.m
