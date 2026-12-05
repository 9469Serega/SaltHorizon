"""Inspect the MetaHuman template body that ships with the MetaHumanCharacter plugin (offline): skeleton, bones,
materials, and how its bone names compare with SK_Mannequin (the skeleton of the first-person arm clips)."""
import unreal
def bones(sk_mesh):
    out = []
    i = 0
    while True:
        n = sk_mesh.get_bone_name(i) if hasattr(sk_mesh, "get_bone_name") else None
        if not n or str(n) == "None":
            break
        out.append(str(n)); i += 1
        if i > 2000: break
    return out
sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem) if hasattr(unreal, "SkeletalMeshEditorSubsystem") else None
for p in ["/MetaHumanCharacter/Body/IdentityTemplate/SKM_Body", "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple", "/Game/SaltHorizon/Characters/FPArms/SK_FPArms"]:
    m = unreal.load_asset(p)
    if not m:
        print("MHI missing", p); continue
    skel = m.skeleton if hasattr(m, "skeleton") else None
    try:
        skel = m.get_editor_property("skeleton")
    except Exception as e:
        print("MHI skel err", e)
    print("MHI", p, "skel", skel.get_path_name() if skel else None, "bounds", m.get_bounds().box_extent)
    try:
        names = [str(skel.get_bone_name(i)) for i in range(skel.get_num_bones())] if hasattr(skel, "get_num_bones") else []
    except Exception as e:
        names = []; print("MHI bone err", e)
    if not names:
        try:
            names = [str(n) for n in unreal.SkeletalMeshEditorSubsystem.get_bone_names(m)] if hasattr(unreal.SkeletalMeshEditorSubsystem, "get_bone_names") else []
        except Exception as e:
            print("MHI bone err2", e)
    print("MHI  nbones", len(names), names[:80])
    for s in m.get_editor_property("materials"):
        mi = s.get_editor_property("material_interface")
        print("MHI  slot", s.get_editor_property("material_slot_name"), mi.get_path_name() if mi else None)
