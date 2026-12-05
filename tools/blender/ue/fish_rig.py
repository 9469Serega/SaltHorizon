"""Salt Horizon — skeletal rig and swim animations for the reef fish (T66).

    python tools/blender/ue/fish_rig.py [--src SourceArt/Models] [names...] [--preview]

Takes the exported static fish (SM_<name>.fbx of T24/T48, nose along +X, origin at the
centre), so the skeletal mesh is the very same geometry and UV atlas and reuses the same
textures. Adds:

- a skeleton: root -> head (pivot behind the gill, pointing to the nose) and root -> spine_01 ..
  spine_05 -> caudal (pivot at the tail stalk), pectoral fins pec_l / pec_r on spine_01, a jaw
  bone for species with a jaw (barracuda);
- skin weights: body, dorsal, anal and tail fin by distance along the body (smooth blend
  between neighbouring bones), pectoral fins rigid to their bone, faces split into the two
  material slots again (0 Body, 1 Fins; the static export had all faces in slot 0);
- in-place looping animations at 30 fps, per species swimming mode:
    Swim   one tail-beat cycle (1 s), travelling body wave, amplitude growing to the tail,
           head recoil, pectorals trimmed; play rate = tail-beat frequency in Hz
    Idle   hovering: slow small body wave, pectorals sculling (2.4 s)
    TurnL / TurnR  Swim with the body bent into the turn (1 s)
  Modes: snapper carangiform, mackerel thunniform (stiff body, big tail), barracuda
  subcarangiform (more of the body), parrotfish labriform (rows with the pectorals, the
  tail mostly steers).

Writes SK_<name>.fbx, A_<name>_<Anim>.fbx and rig.json next to the static mesh.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402

FPS = 30
TMP = os.environ.get("FISH_TMP", "/tmp/fish_rig")
os.makedirs(TMP, exist_ok=True)
FIN_V = 0.411            # UV v below this = fin atlas (fish_real.R_BODY starts at 0.42; teeth strip 0.4115..)
R_PECT = (0.63, 0.215, 0.995, 0.41)
R_CAUDAL = (0.005, 0.005, 0.235, 0.41)
R_TEETH = (0.30, 0.4115, 0.60, 0.4185)

# amplitude (deg, relative to the parent bone) for spine_01..05, caudal; head recoil; pectoral
MODES = {
    "carangiform": dict(amp=[2.0, 3.0, 5.0, 8.0, 11.0, 17.0], head=2.0, pect=6.0, pect_off=-3.0, lag=0.85, idle_pect=22.0),
    "thunniform": dict(amp=[0.8, 1.2, 2.0, 4.5, 10.0, 24.0], head=1.0, pect=3.0, pect_off=2.0, lag=0.70, idle_pect=16.0),
    "subcarangiform": dict(amp=[3.0, 4.5, 6.0, 8.0, 10.0, 14.0], head=2.5, pect=6.0, pect_off=0.0, lag=0.95, idle_pect=18.0),
    "labriform": dict(amp=[0.8, 1.2, 2.0, 3.5, 5.5, 9.0], head=0.8, pect=28.0, pect_off=25.0, lag=0.85, idle_pect=26.0),
}
# pect: flap amplitude (deg) about the fin base; pect_off: + holds the fin out from the body, - presses it in (0 = as modelled)


SPECIES = {
    "Fish_Snapper_A": dict(mode="carangiform", head_frac=0.30, adult=(1.25, 1.6)),
    "Fish_Parrot_A": dict(mode="labriform", head_frac=0.30, adult=(1.25, 1.6)),
    "Fish_Mackerel_A": dict(mode="thunniform", head_frac=0.26, adult=(1.1, 1.35)),
    "Fish_Barracuda_A": dict(mode="subcarangiform", head_frac=0.24, adult=(1.0, 1.25), jaw=True),
    "Fish_Grouper_A": dict(mode="carangiform", head_frac=0.31, adult=(0.9, 1.4)),
    # lionfish: the huge fans only ripple a little (a full labriform stroke would fold them edge-on)
    "Fish_Lionfish_A": dict(mode="labriform", head_frac=0.30, adult=(0.9, 1.25), tweak=dict(pect=7.0, pect_off=0.0, idle_pect=9.0)),
}
SPINE = ["spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "caudal"]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def load_static(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=path)
    for o in list(bpy.data.objects):
        if o.name.startswith("UCX_") or o.type != "MESH":
            bpy.data.objects.remove(o)
    o = [o for o in bpy.data.objects if o.type == "MESH"][0]
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def loop_uv_per_vertex(me):
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers["UVMap"].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    vi = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vi)
    out = np.zeros((len(me.vertices), 2))
    out[vi] = uv
    return out, uv, vi


def in_rect(uv, r):
    return (uv[:, 0] >= r[0]) & (uv[:, 0] <= r[2]) & (uv[:, 1] >= r[1]) & (uv[:, 1] <= r[3])


def split_slots(o):
    """Faces whose UVs sit in the fin part of the atlas -> slot 1 (Fins)."""
    me = o.data
    _, luv, _ = loop_uv_per_vertex(me)
    ls = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", lt)
    cv = np.array([luv[s:s + t, 1].mean() for s, t in zip(ls, lt)])
    cu = np.array([luv[s:s + t, 0].mean() for s, t in zip(ls, lt)])
    teeth = (cv >= R_TEETH[1]) & (cv <= R_TEETH[3]) & (cu >= R_TEETH[0]) & (cu <= R_TEETH[2])
    fins = (cv < FIN_V) & ~teeth
    while len(me.materials) < 2:
        me.materials.append(me.materials[0].copy() if me.materials else bpy.data.materials.new("Fins"))
    me.materials[0].name = "Body"
    me.materials[1].name = "Fins"
    me.polygons.foreach_set("material_index", fins.astype(np.int32))
    return fins


def build_rig(o, sp):
    me = o.data
    V = np.array([v.co[:] for v in me.vertices])
    vuv, _, _ = loop_uv_per_vertex(me)
    body = vuv[:, 1] >= FIN_V
    caud = in_rect(vuv, R_CAUDAL)
    pect = in_rect(vuv, R_PECT) & ~body
    xb = V[body, 0]
    x_nose, x_stalk = float(xb.max()), float(xb.min())
    if V[caud, 0].mean() > 0:
        raise RuntimeError("tail fin is at +X: nose is expected along +X")
    Lb = x_nose - x_stalk
    x_a = x_nose - sp["head_frac"] * Lb                   # neck pivot
    knots = np.linspace(x_a, x_stalk, 6)                  # spine_01..05 pivots + caudal pivot
    x_tip = float(V[:, 0].min())
    # centre line height along the body (bones follow the body axis, not z=0)
    def zc(x):
        m = body & (np.abs(V[:, 0] - x) < Lb * 0.03)
        return float((V[m, 2].max() + V[m, 2].min()) / 2) if m.any() else 0.0

    arm_d = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_d.edit_bones
    root = eb.new("root")
    root.head, root.tail = (0, 0, 0), (0, 0, Lb * 0.1)
    head = eb.new("head")
    head.head, head.tail = (x_a, 0, zc(x_a)), (x_nose, 0, zc(x_nose - 0.05 * Lb))
    head.parent = root
    prev = root
    J = {}
    for i, nm in enumerate(SPINE):
        b = eb.new(nm)
        x0 = knots[i]
        x1 = knots[i + 1] if i + 1 < len(knots) else x_tip
        b.head = (x0, 0, zc(max(x0, x_stalk + 0.01 * Lb)))
        b.tail = (x1, 0, zc(max(x1, x_stalk + 0.01 * Lb)))
        b.roll = 0.0
        b.parent = prev
        b.use_connect = i > 0
        prev = b
        J[nm] = x0
    pec_info = {}
    for side, sgn in (("l", 1), ("r", -1)):
        m = pect & (np.sign(V[:, 1]) == sgn)
        if not m.any():
            continue
        P = V[m]
        rootp = P[np.argmax(P[:, 0])]                    # fin root is its front-most point
        tipp = P[np.argmin(P[:, 0])]
        b = eb.new(f"pec_{side}")
        b.head, b.tail = tuple(rootp), tuple(tipp)
        b.parent = eb["spine_01"]
        pec_info[side] = (m, rootp, tipp)
    if sp.get("jaw"):
        b = eb.new("jaw")
        hx = x_nose - 0.10 * Lb
        b.head, b.tail = (hx, 0, zc(hx) - 0.01 * Lb), (x_nose, 0, zc(hx) - 0.02 * Lb)
        b.parent = eb["head"]
    bpy.ops.object.mode_set(mode="OBJECT")

    # ---- weights
    W = {}
    x = V[:, 0]
    w_head = smooth(x_a - 0.04 * Lb, x_a + 0.04 * Lb, x)
    # hat functions centred on the segment middles of spine_01..05 and caudal
    mids = [(knots[i] + knots[i + 1]) / 2 for i in range(5)] + [x_stalk - 0.02 * Lb]
    rest = 1 - w_head
    xs = np.clip(x, mids[-1], mids[0])
    for i, nm in enumerate(SPINE):
        w = np.zeros(len(V))
        if i > 0:
            a, b = mids[i - 1], mids[i]
            w = np.where((xs <= a) & (xs >= b), (a - xs) / (a - b), w)
        if i < len(SPINE) - 1:
            a, b = mids[i], mids[i + 1]
            w = np.where((xs <= a) & (xs >= b), np.maximum(w, (xs - b) / (a - b)), w)
        W[nm] = w * rest
    W["head"] = w_head
    for side, (m, rootp, tipp) in pec_info.items():
        d = np.linalg.norm(V - rootp, axis=1)
        L = np.linalg.norm(tipp - rootp)
        wp = smooth(0.0, 0.25 * L, d) * m
        for k in W:
            W[k] = W[k] * (1 - wp)
        W[f"pec_{side}"] = wp
    if sp.get("jaw"):
        # lower jaw: under the mouth line in the front 10 %
        hx = x_nose - 0.10 * Lb
        zj = np.array([zc(xx) for xx in np.linspace(hx, x_nose, 8)]).mean()
        wj = smooth(hx, hx + 0.03 * Lb, x) * (V[:, 2] < zj - 0.004 * Lb) * body
        W["head"] = W["head"] * (1 - wj)
        W["jaw"] = wj
    tot = sum(W.values())
    for k in W:
        W[k] = W[k] / np.maximum(tot, 1e-6)
        g = o.vertex_groups.new(name=k)
        idx = np.nonzero(W[k] > 1e-4)[0]
        for i in idx:
            g.add([int(i)], float(W[k][i]), "REPLACE")
    o.parent = arm
    md = o.modifiers.new("Armature", "ARMATURE")
    md.object = arm
    return arm, dict(length_cm=round((x_nose - x_tip) * 100, 1), body_cm=round(Lb * 100, 1),
                     pivots_cm={k: round(v * 100, 1) for k, v in J.items()}, neck_cm=round(x_a * 100, 1))


def axis_in_bone(arm, bname, world_axis):
    b = arm.data.bones[bname]
    return (b.matrix_local.to_3x3().inverted() @ Vector(world_axis)).normalized()


def make_action(arm, sp, name, seconds, kind, pec_sign):
    md = dict(MODES[sp["mode"]], **sp.get("tweak", {}))
    n = int(round(seconds * FPS))
    act = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.action = act
    pbs = arm.pose.bones
    for pb in pbs:
        pb.rotation_mode = "QUATERNION"
    zax = {b.name: axis_in_bone(arm, b.name, (0, 0, 1)) for b in arm.data.bones}
    for f in range(n + 1):
        t = f / n                                       # one loop over the clip
        for pb in pbs:
            pb.rotation_quaternion = (1, 0, 0, 0)
        if kind == "idle":
            cyc, amp, bend = 1, 0.30, 0.0
        else:
            cyc, amp, bend = 1, 1.0, {"swim": 0.0, "turnl": 1.0, "turnr": -1.0}[kind]
        ph = 2 * math.pi * cyc * t
        for i, nm in enumerate(SPINE):
            a = md["amp"][i] * amp * math.sin(ph - md["lag"] * i)
            a += bend * (4.0 + 1.2 * i)                  # body curved into the turn, more toward the tail
            pbs[nm].rotation_quaternion = Quaternion(zax[nm], math.radians(a))
        pbs["head"].rotation_quaternion = Quaternion(zax["head"], math.radians(md["head"] * amp * math.sin(ph + math.pi)
                                                                                + bend * 3.0))
        for side, sgn in (("l", 1), ("r", -1)):
            nm = f"pec_{side}"
            if nm not in pbs:
                continue
            if kind == "idle":
                a = 10.0 + 0.6 * md["idle_pect"] * math.sin(2 * math.pi * 3 * t + (0 if side == "l" else 0.5))
            else:
                a = md["pect_off"] + md["pect"] * math.sin(ph + 0.6)
            a = -a                                       # rotation about +Z (left) / -Z (right): + swings the fin out
            pbs[nm].rotation_quaternion = Quaternion(axis_in_bone(arm, nm, (0, 0, sgn)), math.radians(a))
        if "jaw" in pbs:
            pbs["jaw"].rotation_quaternion = Quaternion(axis_in_bone(arm, "jaw", (0, 1, 0)),
                                                         math.radians(-3.0 * (0.5 + 0.5 * math.sin(2 * math.pi * t * (1 if kind != "idle" else 2)))))
        for pb in pbs:
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    act["frames"] = n
    return act


def export_sk(arm, o, path):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", use_armature_deform_only=False, bake_anim=False,
                             mesh_smooth_type="FACE", use_tspace=True, path_mode="STRIP", embed_textures=False)


def export_anim(arm, act, path):
    arm.animation_data.action = act
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, act["frames"] + 1
    sc.render.fps = FPS
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Z", axis_up="Y", add_leaf_bones=False, primary_bone_axis="Y",
                             secondary_bone_axis="X", bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0)


def preview(arm, o, act, d, name):
    """Top and side strips of 6 frames of Swim with the real textures."""
    from ue_export import final_material
    imgs = {k: bpy.data.images.load(os.path.join(d, f"T_{name}_{s}.png")) for k, s in (("bc", "BC"), ("n", "N"), ("orm", "ORM"))}
    for k in ("n", "orm"):
        imgs[k].colorspace_settings.name = "Non-Color"
    mats_idx = np.empty(len(o.data.polygons), np.int32)
    o.data.polygons.foreach_get("material_index", mats_idx)
    final_material(o, name, imgs, alpha=True, two_sided=True, slots=["Body", "Fins"])
    o.data.polygons.foreach_set("material_index", mats_idx)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 24
    sc.render.resolution_x, sc.render.resolution_y = 1500, 640
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.30, 0.45, 0.55, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = 3.0
    lo = bpy.data.objects.new("sun", ld)
    sc.collection.objects.link(lo)
    lo.rotation_euler = (0.5, 0.2, 0.3)
    L = max(o.dimensions)
    arm.animation_data.action = act
    n = act["frames"]
    # six copies side by side by moving the armature per render is slow; render frames to files and tile
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = L * 1.25
    tiles = []
    for view in ("top", "side"):
        for k in range(6):
            f = 1 + int(round(k * n / 6))
            sc.frame_set(f)
            if view == "top":
                cam.location = (0, 0, L * 3)
                cam.rotation_euler = (0, 0, 0)
            else:
                cam.location = (0, -L * 3, 0)
                cam.rotation_euler = (math.pi / 2, 0, 0)
            sc.render.resolution_x, sc.render.resolution_y = 500, 320 if view == "top" else 400
            p = os.path.join(TMP, f"{name}_{view}_{k}.png")
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            tiles.append(p)
    return tiles


def run(name, src, do_preview):
    sp = SPECIES[name]
    d = os.path.join(src, "Fauna", name)
    o = load_static(os.path.join(d, f"SM_{name}.fbx"))
    o.name = f"SK_{name}"
    fins = split_slots(o)
    arm, info = build_rig(o, sp)
    acts = {}
    acts["Swim"] = make_action(arm, sp, f"A_{name}_Swim", 1.0, "swim", 1)
    acts["Idle"] = make_action(arm, sp, f"A_{name}_Idle", 2.4, "idle", 1)
    acts["TurnL"] = make_action(arm, sp, f"A_{name}_TurnL", 1.0, "turnl", 1)
    acts["TurnR"] = make_action(arm, sp, f"A_{name}_TurnR", 1.0, "turnr", 1)
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
    export_sk(arm, o, os.path.join(d, f"SK_{name}.fbx"))
    for k, a in acts.items():
        export_anim(arm, a, os.path.join(d, f"A_{name}_{k}.fbx"))
    rig = dict(name=name, skeletal_mesh=f"SK_{name}", skeleton=f"SK_{name}_Skeleton", mode=sp["mode"],
               bones=["root", "head"] + SPINE + [b for b in ("pec_l", "pec_r", "jaw") if b in arm.data.bones],
               material_slots=["Body", "Fins"], fin_faces=int(fins.sum()), **info,
               adult_scale_range=list(sp["adult"]),
               anims={"Swim": dict(file=f"A_{name}_Swim.fbx", seconds=1.0, loop=True,
                                   play_rate="= частота ударов хвоста, Гц: скорость / (0,7 × длина тела)"),
                      "Idle": dict(file=f"A_{name}_Idle.fbx", seconds=2.4, loop=True, play_rate="1 при скорости < 15 см/с"),
                      "TurnL": dict(file=f"A_{name}_TurnL.fbx", seconds=1.0, loop=True, play_rate="как Swim"),
                      "TurnR": dict(file=f"A_{name}_TurnR.fbx", seconds=1.0, loop=True, play_rate="как Swim")},
               fps=FPS)
    with open(os.path.join(d, "rig.json"), "w", encoding="utf-8") as fh:
        json.dump(rig, fh, ensure_ascii=False, indent=1)
    print("RIG", name, json.dumps(info))
    tiles = preview(arm, o, acts["Swim"], d, name) if do_preview else []
    return tiles


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--src", default="SourceArt/Models")
    p.add_argument("--preview", action="store_true")
    a = p.parse_args(argv)
    out = {}
    for n in a.names or list(SPECIES):
        out[n] = run(n, a.src, a.preview)
    if a.preview:
        with open(os.path.join(TMP, "tiles.json"), "w") as fh:
            json.dump(out, fh)
        print("TILES", os.path.join(TMP, "tiles.json"))


if __name__ == "__main__":
    main(sys.argv[1:])
