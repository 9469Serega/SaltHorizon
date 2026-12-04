"""Salt Horizon — realistic beach finds for UE5 (T24, replaces the T11 shells, starfish, pebbles, coconut).

    python tools/blender/ue/beach_real.py [--out SourceArt/Models] [--tex 2048] [names...]

Every asset is real geometry (Nanite) shaped by its biology, not a primitive with a texture:
- knobbed sea star: five tapering arms with a domed cross-section, rows of conical tubercles
  joined by a raised reticulate network, ambulacral grooves underneath;
- cockle: ribbed convex valve with a curled umbo, crenulated margin, growth checks,
  a solid wall and a glossy interior;
- spiral shell: logarithmic coil (Raup model) with spiral cords, axial ribs, shoulder knobs,
  a flared lip and a glossy aperture;
- coconut: trigonal husked drupe with a calyx of woody sepals, longitudinal fibre and worn
  patches;
- pebbles: a scatter of water-worn stones of several rock types.
Colour lives in vertex attributes ("Col", "Rough") and is baked with AO by ue_export.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from hero_lib import reset_scene  # noqa: E402
from reef_real import (apply_mod, laplacian_smooth, mix, normals_of, poisson_on_surface, set_colors,  # noqa: E402
                       set_scalar, set_verts, smart_uv, smooth, value_noise3, vcol_material, verts_of)
from ue_export import export_asset  # noqa: E402


def grid_mesh(P, name, wrap_u=False, close_v0=False):
    """Quad mesh from a (rows, cols, 3) grid. wrap_u joins the last column to the first."""
    R, C = P.shape[:2]
    idx = np.arange(R * C).reshape(R, C)
    if wrap_u:
        a, b = idx[:-1], np.roll(idx, -1, axis=1)[:-1]
        c, d = np.roll(idx, -1, axis=1)[1:], idx[1:]
    else:
        a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]
    faces = np.stack([a, b, c, d], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(name)
    me.from_pydata(P.reshape(-1, 3).tolist(), [], faces.tolist())
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    for pg in me.polygons:
        pg.use_smooth = True
    return o


def ico(subdiv, name="ico"):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0)
    o = bpy.context.active_object
    o.name = name
    for pg in o.data.polygons:
        pg.use_smooth = True
    return o


def finish(o, name, col, rough, micro=0.0002, micro_scale=2500):
    set_colors(o, col)
    set_scalar(o, rough, "Rough")
    o.data.materials.clear()
    o.data.materials.append(vcol_material(name, micro=micro, micro_scale=micro_scale))


# ---------------------------------------------------------------- sea star


def build_starfish(out, tex):
    reset_scene()
    rng = np.random.default_rng(11)
    o = ico(8, "star")
    u = verts_of(o)
    th = np.arctan2(u[:, 1], u[:, 0])
    rho = np.clip(np.linalg.norm(u[:, :2], axis=1), 0, 1)
    up = u[:, 2] >= 0
    # arms: individual length, bend and slight angular irregularity
    arm_ang = np.arange(5) * 2 * math.pi / 5 + rng.normal(0, 0.06, 5) + 0.3
    arm_len = 0.105 * rng.uniform(0.9, 1.05, 5)
    arm_len[2] *= 0.86                                   # one arm regrowing
    Rc = 0.026
    # nearest arm for every direction
    d = np.angle(np.exp(1j * (th[:, None] - arm_ang[None, :])))
    k = np.argmin(np.abs(d), axis=1)
    dk = d[np.arange(len(d)), k]
    w = np.cos(np.clip(dk * 2.5, -math.pi / 2, math.pi / 2)) ** 6        # 1 on the arm axis
    R = Rc + (arm_len[k] - Rc) * w
    r = rho ** 0.9 * R
    # arm thickness tapers to the tip; domed top, flatter oral side
    t = np.clip(r / arm_len[k], 0, 1)
    H = 0.030 * (1 - 0.6 * t ** 1.2) + 0.004
    cz = np.sqrt(np.clip(1 - rho ** 2, 0, 1))
    z = np.where(up, H * cz ** 1.1, -0.3 * H * cz ** 0.9)
    # tips curl up a little and arms bend sideways
    z += 0.010 * t ** 2.5
    bend = rng.normal(0, 0.18, 5)[k] * t ** 2
    ang = arm_ang[k] + dk * (r > 0.003) + bend
    ang = np.where(r < Rc, th, ang)
    p = np.stack([r * np.cos(ang), r * np.sin(ang), z], 1)
    set_verts(o, p)
    laplacian_smooth(o, 2, 0.4)
    smart_uv(o, 60, 0.002)

    v = verts_of(o)
    nrm = normals_of(o)
    top = nrm[:, 2] > 0.15
    # tubercles: one big row on the arm crest, two lateral rows, a ring on the disc
    knobs = []
    for a in range(5):
        L = arm_len[a]
        for s in np.arange(0.024, L * 0.92, 0.0105):
            for lat, size in ((0.0, 1.0), (-1, 0.55), (1, 0.55)):
                tt = s / L
                half = (0.016 * (1 - 0.75 * tt) + 0.003)
                off = lat * half * 0.62
                aa = arm_ang[a] + rng.normal(0, 0.08, 5)[a] * 0 + rng.normal(0, 0.012)
                bb = rng.normal(0, 0.18, 5)[a] * 0
                pos = np.array([s * math.cos(aa), s * math.sin(aa)]) + off * np.array([-math.sin(aa), math.cos(aa)])
                knobs.append((pos, size * (1 - 0.5 * tt) * rng.uniform(0.8, 1.15)))
    for i in range(5):
        aa = arm_ang[i] + math.pi / 5
        knobs.append((0.016 * np.array([math.cos(aa), math.sin(aa)]), 1.05))
    knobs.append((np.zeros(2), 0.7))
    kp = np.array([kk[0] for kk in knobs])
    ks = np.array([kk[1] for kk in knobs])
    # snap knob centres onto the actual (bent) surface: nearest top vertex in xy
    tree_top = cKDTree(v[top][:, :2])
    _, j = tree_top.query(kp)
    kp = v[top][j][:, :2]
    tree = cKDTree(kp)
    dist, ki = tree.query(v[:, :2], k=3)
    knob = np.zeros(len(v))
    for c in range(3):
        rad = 0.0058 * ks[ki[:, c]] ** 0.7
        x = dist[:, c] / rad
        knob = np.maximum(knob, np.clip(1 - x * x, 0, 1) ** 1.3 * ks[ki[:, c]])
    # reticulate ridges joining neighbouring knobs (distance to segments)
    ridge = np.zeros(len(v))
    pairs = tree.query_pairs(0.0125)
    segs = np.array([(kp[a_], kp[b_]) for a_, b_ in pairs])
    if len(segs):
        st = cKDTree((segs[:, 0] + segs[:, 1]) / 2)
        nb = st.query_ball_point(v[:, :2], 0.008)
        for vi in np.where(top)[0]:
            best = 1.0
            for si in nb[vi]:
                a_, b_ = segs[si]
                ab = b_ - a_
                tq = np.clip(np.dot(v[vi, :2] - a_, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
                dd = np.linalg.norm(v[vi, :2] - (a_ + tq * ab))
                best = min(best, dd)
            ridge[vi] = np.clip(1 - best / 0.0016, 0, 1) ** 1.5
    grain = value_noise3(v, 1400, 13, 2)
    pores = value_noise3(v, 700, 14, 2)
    dz = (knob * 0.0036 + ridge * 0.0006 + grain * 0.00012 - smooth(0.35, 0.7, pores) * 0.0002) * top
    # ambulacral grooves underneath, with rows of tube-foot bumps
    bot = nrm[:, 2] < -0.3
    rr = np.linalg.norm(v[:, :2], axis=1)
    thv = np.arctan2(v[:, 1], v[:, 0])
    dlat = np.min(np.abs(np.angle(np.exp(1j * (thv[:, None] - arm_ang[None, :])))), axis=1) * rr
    groove = np.exp(-(dlat / 0.0028) ** 2) * smooth(0.004, 0.012, rr) * bot
    feet = (0.5 + 0.5 * np.sin(rr * 1400)) * np.exp(-(dlat / 0.0018) ** 2) * bot
    dz += groove * 0.0026 + feet * 0.0004 * smooth(0.01, 0.02, rr)
    v[:, 2] += dz
    set_verts(o, v)

    n1 = value_noise3(v, 90, 15)
    n2 = value_noise3(v, 400, 16)
    body = mix((0.80, 0.58, 0.36), (0.74, 0.44, 0.24), 0.5 + 0.5 * n1)
    body = mix(body, (0.92, 0.64, 0.36), smooth(0.2, 0.7, n2) * 0.35)
    col = mix(body, (0.62, 0.26, 0.13), ridge * 0.7)                 # rusty reticulation
    col = mix(col, (0.30, 0.15, 0.08), smooth(0.25, 0.7, knob) * top)  # dark tubercle tips
    col = mix(col, (0.13, 0.07, 0.04), smooth(0.6, 0.95, knob) * top)
    col = mix(col, (0.93, 0.82, 0.64), bot * 0.85)                    # pale oral side
    col = mix(col, (0.72, 0.44, 0.25), groove * 0.7)
    rough = 0.62 - knob * 0.18 * top
    finish(o, "starfish", col, rough, micro=0.00015, micro_scale=4000)
    return export_asset("Starfish_A", "Beach", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.02, uv="keep",
                        notes="Бугорчатая морская звезда ~19 см: пять сужающихся лучей, ряды тёмных бугорков, "
                              "сетка рыжих гребней, бледная нижняя сторона с амбулакральными бороздками.")


# ---------------------------------------------------------------- cockle


def build_cockle(out, tex):
    reset_scene()
    rng = np.random.default_rng(21)
    NU, NV = 520, 300
    uu = np.linspace(-1, 1, NU)
    vv = np.linspace(0, 1, NV) ** 0.8
    U, V = np.meshgrid(uu, vv)
    # plan view: rays from the umbo (set inside the rounded outline, near the hinge) to the margin
    phi = U * math.pi
    Rr = 0.046 * (1 + 0.07 * np.sin(phi) - 0.05 * np.cos(2 * phi))
    bx, by = Rr * np.sin(phi) * 1.04, -Rr * np.cos(phi)
    ux, uy = 0.0, 0.034
    x = ux + V * (bx - ux)
    y = uy + V * (by - uy)
    # inflated valve: height falls from the umbo to the margin
    z = 0.030 * np.clip(1 - V ** 2.0, 0, 1) ** 0.62 + 0.004 * (1 - V) ** 6
    P = np.stack([x, y, z], -1)
    o = grid_mesh(P, "cockle")
    o["_u"] = 0
    a_u = o.data.attributes.new("pu", "FLOAT", "POINT")
    a_u.data.foreach_set("value", U.ravel().astype(np.float32))
    a_v = o.data.attributes.new("pv", "FLOAT", "POINT")
    a_v.data.foreach_set("value", V.ravel().astype(np.float32))
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-5)
    bpy.ops.object.mode_set(mode="OBJECT")
    vg = o.vertex_groups.new(name="inner")
    apply_mod(o, "SOLIDIFY", thickness=0.0016, offset=-1.0, use_even_offset=True, shell_vertex_group="inner",
              use_rim=True)
    smart_uv(o, 66, 0.002)
    n = len(o.data.vertices)
    pu = np.empty(n, np.float32)
    pv = np.empty(n, np.float32)
    o.data.attributes["pu"].data.foreach_get("value", pu)
    o.data.attributes["pv"].data.foreach_get("value", pv)
    inner = np.zeros(n)
    gi = o.vertex_groups["inner"].index
    for vt in o.data.vertices:
        for g in vt.groups:
            if g.group == gi:
                inner[vt.index] = g.weight
    inner = 1 - inner          # solidify's shell group marks the original (outer) sheet here
    v = verts_of(o)
    # radial ribs with rounded crests, scaly near the margin; growth checks
    nr = 30
    rib = (0.5 + 0.5 * np.cos((pu + 1) * nr * math.pi)) ** 2.2 * smooth(0.86, 0.7, np.abs(pu))
    growth = np.sin(pv * 95 + value_noise3(v, 60, 22) * 2.5)
    checks = smooth(0.92, 1.0, 0.5 + 0.5 * np.sin(pv * 23 + value_noise3(v, 40, 23) * 1.5))
    scales = smooth(0.5, 1.0, np.sin(pv * 180)) * rib * smooth(0.4, 0.9, pv)
    h = (rib * 0.0026 * smooth(0.0, 0.35, pv) + growth * 0.00008 - checks * 0.0003 + scales * 0.00035)
    # inside shows the ribs only as grooves near the margin
    h_in = rib * 0.0012 * smooth(0.7, 1.0, pv)
    nrm = normals_of(o)
    v += nrm * np.where(inner > 0.5, -h_in, h)[:, None] * np.where(inner > 0.5, -1, 1)[:, None] * 0 + \
        np.array([0, 0, 1.0]) * np.where(inner > 0.5, h_in, h)[:, None]
    set_verts(o, v)
    n1 = value_noise3(v, 70, 24)
    n2 = value_noise3(v, 300, 25)
    bands = smooth(0.2, 0.8, 0.5 + 0.5 * np.sin(pv * 26 + n1 * 3))
    col = mix((0.93, 0.88, 0.78), (0.86, 0.66, 0.48), bands * 0.55)
    col = mix(col, (0.62, 0.36, 0.24), smooth(0.4, 0.9, n2) * bands * 0.45)
    col = mix(col, (0.97, 0.94, 0.88), rib * 0.25)                          # crests bleached
    col = mix(col, (0.70, 0.58, 0.48), smooth(0.25, 0.0, pv) * 0.6)         # worn umbo
    inside = mix((0.95, 0.93, 0.89), (0.80, 0.70, 0.86), smooth(0.45, 0.0, pv) * 0.55)
    inside = mix(inside, (0.96, 0.84, 0.72), smooth(0.8, 1.0, pv) * 0.4)
    col = mix(col, inside, inner)
    rough = np.where(inner > 0.5, 0.18, 0.55 - 0.1 * rib)
    finish(o, "cockle", col, rough, micro=0.00008, micro_scale=6000)
    return export_asset("Shell_Cockle_A", "Beach", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.015, uv="keep",
                        notes="Створка сердцевидки ~9 см: 24 радиальных ребра, чешуйки у края, линии нарастания, "
                              "глянцевая внутренняя сторона с сиреневым пятном у макушки. Подбирается как shell.")


# ---------------------------------------------------------------- spiral shell


def build_spiral(out, tex):
    """Raup coil: an expanding elliptical generating curve sweeps around and down the axis."""
    reset_scene()
    rng = np.random.default_rng(31)
    turns = 6.2
    NT, NP = 1000, 180
    th = np.linspace(0, turns * 2 * math.pi, NT)
    ph = np.linspace(0, 2 * math.pi, NP, endpoint=False)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    Wexp = 2.15                                     # whorl expansion per turn
    k = math.log(Wexp) / (2 * math.pi)
    a = np.exp(k * (TH - th[-1]))                   # 1 at the aperture
    tf = TH / th[-1]
    # flared, thickened outer lip in the last ~quarter turn
    lip = smooth(th[-1] - 0.9, th[-1] - 0.05, TH)
    # generating curve: shouldered ellipse, with spiral cords, axial ribs and shoulder knobs
    sh = 0.5 + 0.5 * np.cos(PH - 1.15)              # shoulder sits up and outward
    cords = 0.012 * np.cos(PH * 16) + 0.006 * np.cos(PH * 41)
    axial = 0.035 * (0.5 + 0.5 * np.cos(TH * 9)) ** 3 * sh ** 3 * (1 - lip)
    knobs = 0.11 * (0.5 + 0.5 * np.cos(TH * 9)) ** 5 * np.exp(-((PH - 1.2) / 0.32) ** 2) * (1 - lip) * smooth(0.25, 0.6, tf)
    rad = 1 + cords + axial + knobs + 0.06 * lip * (0.5 + 0.5 * np.cos(PH - 0.3))
    ra = 0.5 * rad
    rz = 0.62 * rad
    D = 0.55                                        # distance of the curve centre from the axis
    T = 1.18                                        # descent along the axis
    cr = a * (D + ra * np.cos(PH))
    cz = a * (-T + rz * np.sin(PH)) + 0.0
    x = cr * np.cos(TH)
    y = cr * np.sin(TH)
    P = np.stack([x, y, cz], -1)
    P = np.concatenate([P[:, :, :]], 0)
    o = grid_mesh(P, "spiral", wrap_u=False)
    # wrap phi: build faces manually instead (grid rows = theta, cols = phi)
    bpy.data.objects.remove(o)
    R, C = P.shape[:2]
    idx = np.arange(R * C).reshape(R, C)
    a0, b0 = idx[:-1], np.roll(idx, -1, axis=1)[:-1]
    c0, d0 = np.roll(idx, -1, axis=1)[1:], idx[1:]
    faces = np.stack([a0, d0, c0, b0], -1).reshape(-1, 4)
    me = bpy.data.meshes.new("spiral")
    me.from_pydata(P.reshape(-1, 3).tolist(), [], faces.tolist())
    me.update()
    o = bpy.data.objects.new("spiral", me)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    for pg in me.polygons:
        pg.use_smooth = True
    attr = {"pt": TH.ravel(), "pp": PH.ravel(), "lip": lip.ravel(), "knob": knobs.ravel()}
    for nme, val in attr.items():
        at = me.attributes.new(nme, "FLOAT", "POINT")
        at.data.foreach_set("value", val.astype(np.float32))
    # scale to ~11 cm long and lay it on its side, aperture down
    s_ = 0.11 / (np.ptp(P[..., 2]) + 1e-9)
    o.data.transform(__import__("mathutils").Matrix.Scale(s_, 4))
    o.rotation_euler = (math.radians(-82), math.radians(8), math.radians(20))
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    vg = o.vertex_groups.new(name="inner")
    apply_mod(o, "SOLIDIFY", thickness=0.0012, offset=-1.0, use_even_offset=True, shell_vertex_group="inner",
              use_rim=True)
    smart_uv(o, 66, 0.002)
    n = len(o.data.vertices)
    get = {}
    for nme in attr:
        arr = np.empty(n, np.float32)
        o.data.attributes[nme].data.foreach_get("value", arr)
        get[nme] = arr
    inner = np.zeros(n)
    gi = o.vertex_groups["inner"].index
    for vt in o.data.vertices:
        for g in vt.groups:
            if g.group == gi:
                inner[vt.index] = g.weight
    v = verts_of(o)
    pt, pp, lp = get["pt"], get["pp"], get["lip"]
    tf = pt / pt.max()
    n1 = value_noise3(v, 120, 32)
    n2 = value_noise3(v, 500, 33)
    # cream ground, brown spiral bands, zig-zag axial flames, worn apex
    band = smooth(0.55, 0.8, 0.5 + 0.5 * np.cos(pp * 3 + 0.8)) + smooth(0.75, 0.95, 0.5 + 0.5 * np.cos(pp * 7))
    flame = smooth(0.55, 0.9, 0.5 + 0.5 * np.sin(pt * 14 + 1.2 * np.sin(pp * 5) + n1 * 2))
    col = mix((0.92, 0.86, 0.74), (0.84, 0.72, 0.56), 0.5 + 0.5 * n2)
    col = mix(col, (0.55, 0.32, 0.18), np.clip(band, 0, 1) * 0.65)
    col = mix(col, (0.48, 0.26, 0.14), flame * 0.55 * (1 - lp))
    col = mix(col, (0.97, 0.94, 0.88), smooth(0.5, 1.0, get["knob"] / 0.11) * 0.8)   # knobs worn pale
    col = mix(col, (0.72, 0.64, 0.58), smooth(0.25, 0.0, tf) * 0.8)                  # eroded apex
    aperture = mix((0.97, 0.80, 0.62), (0.93, 0.55, 0.42), smooth(0.0, 1.0, lp) * 0.7)
    col = mix(col, aperture, inner * smooth(0.6, 0.95, tf))
    col = mix(col, (0.96, 0.92, 0.86), lp * (1 - inner) * 0.35)
    rough = np.where(inner > 0.5, 0.15, 0.45)
    finish(o, "spiral", col, rough, micro=0.00006, micro_scale=7000)
    return export_asset("Shell_Spiral_A", "Beach", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.02, uv="keep",
                        notes="Спиральная раковина ~11 см: 6 оборотов, спиральные шнуры, осевые рёбра, бугорки на "
                              "плече, отогнутая губа, глянцевое розово-оранжевое устье.")


# ---------------------------------------------------------------- coconut


def build_coconut(out, tex):
    """Husked mature coconut lying on its side: trigonal drupe, calyx of woody sepals, worn husk."""
    reset_scene()
    rng = np.random.default_rng(41)
    o = ico(8, "nut")
    u = verts_of(o)
    zz = u[:, 2]
    th = np.arctan2(u[:, 1], u[:, 0])
    # ovoid: fuller towards the stem end (z<0), a blunt point at the distal end
    prof = np.sqrt(np.clip(1 - zz ** 2, 0, 1)) * (1 + 0.10 * (-zz)) ** 1.0
    prof *= 1 + 0.055 * np.cos(3 * th) * (1 - zz ** 2) ** 0.6          # three faint ridges
    rx = 0.104 * prof
    z = 0.140 * zz + 0.012 * np.exp(-((1 - zz) / 0.05) ** 2)         # small beak
    z = np.where(zz < -0.85, z * (1 - 0.25 * smooth(-0.85, -1.0, zz)), z)   # flattened stem end
    p = np.stack([rx * np.cos(th), rx * np.sin(th), z], 1)
    set_verts(o, p)
    # woody calyx: three outer and three inner sepals plus the stalk stub
    parts = [o]
    for i in range(6):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=1.0)
        sp = bpy.context.active_object
        q = verts_of(sp)
        inner_s = i >= 3
        L = 0.030 if not inner_s else 0.024
        q = q * np.array([L, L * 0.85, 0.0035])
        q[:, 2] += 0.9 * (q[:, 0] ** 2 + q[:, 1] ** 2) / L * 0.6       # cupped
        q[:, 0] += L * 0.75
        set_verts(sp, q)
        ang = i * 2 * math.pi / 3 + (math.pi / 3 if inner_s else 0) + rng.normal(0, 0.08)
        sp.rotation_euler = (0, math.radians(-12 if not inner_s else -22), ang)
        sp.location = (0, 0, -0.1395 + (0.0 if not inner_s else 0.0015))
        parts.append(sp)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.0065, depth=0.008, location=(0, 0, -0.1415))
    parts.append(bpy.context.active_object)
    bpy.ops.object.select_all(action="DESELECT")
    for pt_ in parts:
        pt_.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    for pg in o.data.polygons:
        pg.use_smooth = True
    smart_uv(o, 66, 0.002)
    v = verts_of(o)
    nrm = normals_of(o)
    husk = np.linalg.norm(v[:, :2], axis=1) > 0.0 
    calyx = (v[:, 2] < -0.112) & (np.abs(np.linalg.norm(v[:, :2], axis=1) - 0.0) < 0.06)
    # fibre: noise stretched along the long axis
    sv = v * np.array([1.0, 1.0, 0.06])
    fib = value_noise3(sv, 900, 42, 2)
    fib2 = value_noise3(sv, 2500, 43, 2)
    patch = smooth(0.38, 0.55, value_noise3(v, 18, 44, 3))                # worn husk exposing fibre
    patch *= ~calyx
    d = (fib * 0.0003 + fib2 * 0.00015) * (1 - patch) + (fib * 0.0007 + fib2 * 0.0004 - 0.0012) * patch
    v += nrm * d[:, None]
    set_verts(o, v)
    n1 = value_noise3(v, 30, 45)
    n2 = value_noise3(v, 160, 46)
    skin = mix((0.46, 0.36, 0.26), (0.36, 0.27, 0.19), 0.5 + 0.5 * n1)
    skin = mix(skin, (0.58, 0.54, 0.46), smooth(0.2, 0.8, n2) * 0.45)           # greyish weathering
    skin = mix(skin, (0.22, 0.15, 0.10), smooth(0.0, 0.6, fib) * 0.55)
    skin = mix(skin, (0.66, 0.58, 0.46), smooth(0.3, 0.8, fib2) * 0.3)
    fibre = mix((0.70, 0.55, 0.36), (0.38, 0.26, 0.16), smooth(-0.3, 0.5, fib))
    fibre = mix(fibre, (0.75, 0.60, 0.42), smooth(0.4, 0.9, fib2) * 0.5)
    col = mix(skin, fibre, patch)
    sep = (v[:, 2] < -0.122)
    col = mix(col, mix((0.30, 0.20, 0.12), (0.55, 0.42, 0.28), smooth(0.03, 0.055, np.linalg.norm(v[:, :2], axis=1))), sep * 0.9)
    col = mix(col, (0.32, 0.25, 0.16), smooth(0.92, 1.0, v[:, 2] / 0.152) * 0.6)   # dark beak
    rough = 0.72 + 0.2 * patch
    finish(o, "coconut", col, rough, micro=0.0001, micro_scale=3000)
    # lie on its side, slightly rolled
    o.rotation_euler = (math.radians(84), 0, math.radians(15))
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    return export_asset("Coconut_A", "Items", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.03, uv="keep",
                        notes="Зрелый кокос в волокнистой оболочке ~28 см, лежит на боку: три грани, чашечка из "
                              "шести деревянистых чашелистиков, протёртые места с волокном. Подбирается; годится "
                              "и для кучки под пальмой.")


# ---------------------------------------------------------------- pebbles


def build_pebbles(out, tex):
    """A scatter of water-worn stones: basalt, granite, quartz, banded jasper, coral rubble."""
    reset_scene()
    rng = np.random.default_rng(51)
    kinds = ["basalt", "granite", "quartz", "jasper", "coral", "basalt", "granite", "basalt", "coral", "quartz", "granite", "jasper"]
    placed = []
    parts = []
    cols, roughs = [], []
    for i, kind in enumerate(kinds):
        L = rng.uniform(0.018, 0.042) * (1.3 if i == 0 else 1.0)
        for _ in range(2000):
            c = rng.uniform(-0.15, 0.15, 2) * (0.6 if i < 4 else 1.0)
            if all(np.linalg.norm(c - q) > (L + r_) * 1.18 for q, r_ in placed):
                break
        placed.append((c, L))
        o = ico(6, f"peb{i}")
        u = verts_of(o)
        ax = np.array([L, L * rng.uniform(0.6, 0.9), L * rng.uniform(0.28, 0.5)])
        rr = 1 + 0.16 * value_noise3(u, 0.8, 60 + i, 2) + 0.04 * value_noise3(u, 2.5, 160 + i, 1)
        p = u * rr[:, None]
        p = np.sign(p) * np.abs(p) ** 0.85                      # slightly boxy, then worn round
        p = p / np.linalg.norm(p, axis=1, keepdims=True) * np.linalg.norm(u * rr[:, None], axis=1, keepdims=True)
        p = p * ax
        set_verts(o, p)
        laplacian_smooth(o, 3, 0.5)
        o.rotation_euler = (rng.normal(0, 0.05), rng.normal(0, 0.05), rng.uniform(0, math.pi))
        o.location = (c[0], c[1], ax[2] * 0.82)
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        smart_uv(o, 66, 0.003)
        v = verts_of(o)
        nrm = normals_of(o)
        g1 = value_noise3(v, 3000, 70 + i, 1)
        g2 = value_noise3(v, 1200, 80 + i, 2)
        n1 = value_noise3(v, 90, 90 + i, 3)
        pit = 0.0
        if kind == "basalt":
            col = mix((0.20, 0.20, 0.21), (0.36, 0.35, 0.34), 0.5 + 0.5 * n1)
            col = mix(col, (0.52, 0.50, 0.47), smooth(0.5, 0.9, value_noise3(v, 30, 130 + i)) * 0.35)
            col = mix(col, (0.45, 0.44, 0.42), smooth(0.7, 0.9, g1) * 0.6)
            pit = smooth(0.6, 0.85, g2) * 0.00025
            rough = 0.68
        elif kind == "granite":
            col = mix((0.70, 0.68, 0.64), (0.60, 0.57, 0.54), 0.5 + 0.5 * n1)
            col = mix(col, (0.10, 0.10, 0.10), smooth(0.55, 0.75, g1) * 0.9)
            col = mix(col, (0.78, 0.58, 0.52), smooth(0.55, 0.8, -g2) * 0.6)
            rough = 0.6
        elif kind == "quartz":
            col = mix((0.92, 0.91, 0.88), (0.80, 0.78, 0.74), 0.5 + 0.5 * n1)
            col = mix(col, (0.85, 0.70, 0.55), smooth(0.6, 0.9, value_noise3(v, 40, 99 + i)) * 0.5)
            rough = 0.35
        elif kind == "jasper":
            b = 0.5 + 0.5 * np.sin(v @ rng.normal(0, 1, 3) * 260 + value_noise3(v, 40, 120 + i, 2) * 5)
            col = mix((0.52, 0.33, 0.24), (0.74, 0.62, 0.50), smooth(0.2, 0.9, b) * 0.8)
            col = mix(col, (0.36, 0.20, 0.14), smooth(0.75, 0.95, g2) * 0.5)
            rough = 0.45
        else:
            col = mix((0.88, 0.85, 0.78), (0.75, 0.72, 0.64), 0.5 + 0.5 * n1)
            pores = smooth(0.55, 0.8, g2)
            col = mix(col, (0.55, 0.52, 0.45), pores * 0.6)
            pit = pores * 0.0007
            rough = 0.8
        v -= nrm * (np.asarray(pit) + 0.00004 * g1)[:, None] if np.ndim(pit) else nrm * (0.00004 * g1)[:, None]
        set_verts(o, v)
        cols.append(np.asarray(col))
        roughs.append(np.full(len(v), rough))
        parts.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for pt_ in parts:
        pt_.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    # join keeps the UV maps; re-pack all islands into one atlas
    bpy.ops.object.join()
    o = parts[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")
    finish(o, "pebbles", np.concatenate(cols), np.concatenate(roughs), micro=0.00005, micro_scale=6000)
    return export_asset("Pebbles_A", "Beach", out_root=out, tex=tex, collision="none", material="M_Prop",
                        nanite=True, ao_distance=0.03, uv="keep",
                        notes="Россыпь из 12 окатанных камешков ~30 см: базальт, гранит, кварц, яшма, обломки коралла. "
                              "Без коллизии, для PCG-раскидки.")


# ---------------------------------------------------------------- driftwood


def build_driftwood(out, tex):
    """Sea-bleached log with a worn root plate, twisted grain grooves, checks and shipworm holes."""
    from reef_real import keep_largest, skeleton_mesh
    reset_scene()
    rng = np.random.default_rng(71)
    L = 2.8
    n = 90
    t = np.linspace(0, 1, n)
    P = np.stack([t * L, 0.10 * np.sin(t * 2.6 + 0.4), 0.0 * t], 1)
    R0 = 0.17 * (1 - 0.48 * t) + 0.10 * np.exp(-t * 18)
    P[:, 2] = R0 * 0.82                                  # resting on the sand
    branches = [(P, R0)]
    tips = []
    # root plate at x=0: worn root stubs spreading out and slightly down
    for k in range(9):
        a = k / 9 * math.tau + rng.normal(0, 0.35)
        d = np.array([-rng.uniform(0.1, 0.7), math.cos(a), math.sin(a) * 0.75])
        d /= np.linalg.norm(d)
        Lr = rng.uniform(0.35, 0.95)
        m = 18
        pts = [P[0] + d * 0.05]
        dd = d.copy()
        for j in range(m - 1):
            dd = dd + rng.normal(0, 0.28, 3) + np.array([0, 0, -0.06])
            dd /= np.linalg.norm(dd)
            pts.append(pts[-1] + dd * Lr / m)
        pts = np.array(pts)
        pts[:, 2] = np.maximum(pts[:, 2], 0.04)
        s_ = np.linspace(0, 1, m)
        rad = rng.uniform(0.07, 0.13) * (1 - 0.8 * s_) ** 1.3 + 0.012
        branches.append((pts, rad))
        tips.append((pts[-1], dd))
    # broken branch stubs along the log
    for tt, ang, ln in ((0.38, 1.2, 0.32), (0.6, -1.9, 0.22), (0.78, 2.6, 0.45)):
        i = int(tt * (n - 1))
        d = np.array([0.5, math.cos(ang), math.sin(ang) * 0.7 + 0.25])
        d /= np.linalg.norm(d)
        m = 10
        s_ = np.linspace(0, 1, m)
        pts = P[i] + np.outer(s_ * ln, d)
        rad = R0[i] * (0.45 - 0.2 * s_)
        branches.append((pts, rad))
        tips.append((pts[-1], d))
    tip_r = [0.012 for _ in tips]
    o = skeleton_mesh(branches, tips, tip_r, sides=24)
    apply_mod(o, "REMESH", mode="VOXEL", voxel_size=0.007, adaptivity=0.0)
    keep_largest(o)
    laplacian_smooth(o, 4, 0.5)
    smart_uv(o, 55, 0.002)
    apply_mod(o, "SUBSURF", levels=1, render_levels=1)
    v = verts_of(o)
    nrm = normals_of(o)
    # grain: every branch has its own (length, angle) coordinates from parallel-transport frames;
    # the ridge fields are cross-faded by a soft nearest-branch weight, so junctions have no seams
    from hero_lib import frames
    ridge = np.zeros(len(v))
    fine = np.zeros(len(v))
    g1 = np.zeros(len(v))
    checks = np.zeros(len(v))
    wsum = np.zeros(len(v))
    for b, (pts, rad) in enumerate(branches):
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        sl = np.r_[0, np.cumsum(seg)]
        ss = np.arange(0, sl[-1], 0.008)
        rp = np.stack([np.interp(ss, sl, pts[:, k]) for k in range(3)], 1)
        rr_ = np.interp(ss, sl, rad)
        Tf, Nf, Bf = frames(rp)
        dist, i = cKDTree(rp).query(v)
        o_ = v - rp[i]
        ang = np.arctan2((o_ * Bf[i]).sum(1), (o_ * Nf[i]).sum(1)) + ss[i] * 0.35 + b * 1.7
        q = np.stack([ss[i] * 0.55, np.cos(ang), np.sin(ang)], 1) + b * 3.1
        w = np.exp(-np.maximum(dist - rr_[i], 0) / 0.02) + 1e-12
        rg = (1 - np.abs(value_noise3(q * np.array([1, 11, 11]), 1.0, 73 + b, 3))) ** 4
        fn = value_noise3(q * np.array([6, 70, 70]), 1.0, 74 + b, 2)
        gg = value_noise3(q * np.array([3, 4, 4]), 1.0, 72 + b, 2)
        ck = smooth(0.88, 0.96, 1 - np.abs(value_noise3(q * np.array([1.2, 3, 3]), 1.0, 75 + b, 2)))
        ridge += w * rg
        fine += w * fn
        g1 += w * gg
        checks += w * ck
        wsum += w
    ridge /= wsum
    fine /= wsum
    g1 /= wsum
    checks /= wsum
    checks *= smooth(-0.1, 0.4, value_noise3(v, 1.5, 79))
    holes_pts = poisson_on_surface(v[(v[:, 0] > 0.9) & (v[:, 0] < 2.2)], 0.05, 76)
    holes_pts = holes_pts[rng.random(len(holes_pts)) < 0.35]
    hd, _ = cKDTree(holes_pts).query(v)
    holes = np.clip(1 - (hd / 0.0045) ** 2, 0, 1)
    disp = ridge * 0.004 + fine * 0.0005 + g1 * 0.004 - checks * 0.014 - holes * 0.012
    v += nrm * disp[:, None]
    set_verts(o, v)
    n1 = value_noise3(v, 2.0, 77)
    col = mix((0.66, 0.64, 0.59), (0.52, 0.50, 0.45), 0.5 + 0.5 * n1)        # bleached silver-grey
    col = mix(col, (0.48, 0.46, 0.42), (1 - ridge) * 0.3)                    # darker grain valleys
    col = mix(col, (0.36, 0.26, 0.17), checks * 0.8)                          # warm wood in the checks
    col = mix(col, (0.12, 0.10, 0.08), holes * 0.9)
    sand = smooth(0.06, 0.0, v[:, 2]) + checks * smooth(0.12, 0.03, v[:, 2])
    col = mix(col, (0.80, 0.70, 0.52), np.clip(sand, 0, 1) * 0.7)
    algae = smooth(0.08, 0.02, v[:, 2]) * smooth(0.3, 0.7, value_noise3(v, 8, 78))
    col = mix(col, (0.20, 0.24, 0.14), algae * 0.6)
    rough = 0.85 + 0.1 * checks
    finish(o, "driftwood", col, rough, micro=0.0004, micro_scale=900)
    return export_asset("Driftwood_A", "Nature", out_root=out, tex=tex, collision="hull", material="M_Prop",
                        nanite=True, ao_distance=0.15, uv="keep",
                        notes="Выбеленное морем бревно ~2,8 м с обточенным корневищем: витые борозды волокон, "
                              "продольные трещины, ходы корабельного червя, песок в щелях. Лежит на песке. Nanite.")


BUILDERS = {
    "Starfish_A": build_starfish,
    "Shell_Cockle_A": build_cockle,
    "Shell_Spiral_A": build_spiral,
    "Coconut_A": build_coconut,
    "Pebbles_A": build_pebbles,
    "Driftwood_A": build_driftwood,
}


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="SourceArt/Models")
    p.add_argument("--tex", type=int, default=2048)
    a = p.parse_args(argv)
    for n in a.names or list(BUILDERS):
        BUILDERS[n](a.out, a.tex)


if __name__ == "__main__":
    main(sys.argv[1:])
