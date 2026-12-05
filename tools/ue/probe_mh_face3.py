import unreal
def L(*a): unreal.log_warning("FACER " + " ".join(str(x) for x in a))
skel = unreal.load_asset("/MetaHumanCharacter/Face/Face_Archetype_Skeleton")
for fn in ["get_curve_meta_data_names", "get_curve_names"]:
    if hasattr(skel, fn):
        try:
            n = [str(x) for x in getattr(skel, fn)()]
            L(fn, len(n), [x for x in n if x.startswith("CTRL_expressions")][:400])
        except Exception as e: L(fn, e)
dna = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/Face/SKM_MHC_Survivor_FaceMesh_DNA")
L("dna", dna, dna.get_class() if dna else None, [x for x in dir(dna) if not x.startswith("_")][:80] if dna else None)
