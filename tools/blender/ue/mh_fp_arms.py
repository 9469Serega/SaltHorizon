"""First-person arms from the MetaHuman survivor: keeps only the vertices driven by the arm bones (upper arm and
below) of the body exported from UE (MH_Body.fbx) and of the shirt sleeves (MH_Outfit.fbx). Writes
SourceArt/Characters/MetaHuman/MH_FPArms.fbx and MH_FPSleeves.fbx on the same skeleton (metahuman_base_skel).
Run: blender -b -P tools/blender/ue/mh_fp_arms.py"""
import bpy, bmesh, os
SRC = r"C:\SaltHorizon\SourceArt\Characters\MetaHuman"
MANNY_FBX = r"C:\SaltHorizon\SourceArt\Models\Characters\FPArms\SK_FPArms.fbx"
ARM = ("lowerarm", "hand_", "thumb", "index", "middle", "ring", "pinky", "wrist")  # forearms and hands: upper arms sit right at the FP camera

def is_arm(name):
    n = name.lower()
    return "toe" not in n and any(k in n for k in ARM)  # MetaHuman toes are indextoe_, middletoe_, ringtoe_

def cut(src, dst, keep_threshold, sleeve_only=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=os.path.join(SRC, src), use_anim=False, ignore_leaf_bones=False, automatic_bone_orientation=False)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for ob in meshes:
        arm_idx = {g.index for g in ob.vertex_groups if is_arm(g.name)}
        bm = bmesh.new(); bm.from_mesh(ob.data)
        dl = bm.verts.layers.deform.active
        kill = []
        for v in bm.verts:
            w = sum(val for gi, val in v[dl].items() if gi in arm_idx) if dl else 0.0
            if w < keep_threshold:
                kill.append(v)
        bmesh.ops.delete(bm, geom=kill, context="VERTS")
        bm.to_mesh(ob.data); bm.free()
        print("MHFP", src, ob.name, "verts left", len(ob.data.vertices))
        if len(ob.data.vertices) == 0:
            bpy.data.objects.remove(ob)
    # The arms follow SK_FPArms (mannequin skeleton) by leader pose, which has none of the MetaHuman corrective
    # bones (wrist_inner, *_bulge, *_half ...): their vertices would fly off. Move every such weight to the
    # nearest ancestor that the mannequin has.
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    manny = set(open(os.path.join(os.path.dirname(__file__), "manny_bones.txt")).read().split())
    def target(bn):
        b = arm.data.bones.get(bn)
        while b and b.name not in manny:
            b = b.parent
        return b.name if b else None
    for ob in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        names = {g.index: g.name for g in ob.vertex_groups}
        for t in {target(n) for n in names.values()} - {None}:
            if t not in ob.vertex_groups:
                ob.vertex_groups.new(name=t)
        gidx = {g.name: g.index for g in ob.vertex_groups}
        acc = {}
        for v in ob.data.vertices:
            w = {}
            for g in v.groups:
                t = target(names.get(g.group, ""))
                if t and g.weight > 0:
                    w[t] = w.get(t, 0.0) + g.weight
            acc[v.index] = w
        moved = 0
        for gi, gn in names.items():
            if gn not in manny:
                ob.vertex_groups.remove(ob.vertex_groups[gn]); moved += 1
        gidx = {g.name: g.index for g in ob.vertex_groups}
        for vi, w in acc.items():
            tot = sum(w.values()) or 1.0
            for t, val in w.items():
                ob.vertex_groups[gidx[t]].add([vi], val / tot, "REPLACE")
        mx = max((len(v.groups) for v in ob.data.vertices), default=0)
        # at most 4 influences: posed skinning went wrong with the MetaHuman's 8+ per vertex
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        print("MHFP remapped groups", moved, "left", len(ob.vertex_groups), "max influences before", mx)
    # with no weights left on them, drop the MetaHuman-only bones: the arms' skeleton becomes a subset of the leader's
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for eb in [b for b in arm.data.edit_bones if b.name not in manny]:
        arm.data.edit_bones.remove(eb)
    bpy.ops.object.mode_set(mode="OBJECT")
    print("MHFP bones kept", len(arm.data.bones))
    # Bone frames: the MetaHuman's local bone axes differ from the mannequin's (pelvis is turned 180 deg, the hands
    # and fingers by 10-20 deg). Clips and the leader pose carry mannequin frames, so the posed arms twisted into
    # spikes. Give every bone the frame it has in SK_FPArms (mannequin skeleton) while keeping its MetaHuman position;
    # the rest shape does not change.
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.fbx(filepath=MANNY_FBX, use_anim=False, ignore_leaf_bones=False, automatic_bone_orientation=False)
    new = [o for o in bpy.context.scene.objects if o not in before]
    marm = next(o for o in new if o.type == "ARMATURE")
    mframes = {}
    for b in marm.data.bones:
        m = marm.matrix_world @ b.matrix_local
        mframes[b.name] = m.to_quaternion()
    for o in new:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    inv = arm.matrix_world.to_quaternion().inverted()
    fixed = 0
    for eb in arm.data.edit_bones:
        q = mframes.get(eb.name)
        if q is None:
            continue
        head = eb.head.copy(); ln = eb.length
        rm = (inv @ q).to_matrix().to_4x4()
        rm.translation = head
        eb.matrix = rm
        eb.length = ln
        fixed += 1
    bpy.ops.object.mode_set(mode="OBJECT")
    print("MHFP bone frames set from SK_FPArms", fixed)
    # UE's FBX puts the armature under an object named after the mesh: that object became bone 0 and broke the
    # leader pose. Make the armature the top node, named "root" like the leader's first bone, with an identity
    # transform, and the mesh its child.
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    print("MHFP armature", arm.name, "parent", arm.parent and arm.parent.name, [tuple(r) for r in arm.matrix_world])
    mw = arm.matrix_world.copy(); arm.parent = None; arm.matrix_world = mw
    for ob in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        mwo = ob.matrix_world.copy(); ob.parent = arm; ob.matrix_world = mwo
    for ob in [o for o in bpy.context.scene.objects if o.type not in ("MESH", "ARMATURE")]:
        bpy.data.objects.remove(ob)
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # data is in metres now; make it centimetres in a 0.01 m-unit scene so the FBX carries no 100x node scale
    arm.scale = (100.0, 100.0, 100.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.context.scene.unit_settings.scale_length = 0.01
    arm.name = "root"
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.fbx(filepath=os.path.join(SRC, dst), use_selection=True, add_leaf_bones=False,
                             bake_anim=False, mesh_smooth_type="FACE", use_armature_deform_only=False, global_scale=1.0, apply_unit_scale=True)
    print("MHFP wrote", dst)

cut("MH_Body.fbx", "MH_FPArms.fbx", 0.5)
cut("MH_Outfit.fbx", "MH_FPSleeves.fbx", 0.5)
