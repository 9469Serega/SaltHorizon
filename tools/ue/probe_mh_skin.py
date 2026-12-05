import sys; sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C, unreal
MH = "/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor"
mi = unreal.load_asset(MH + "/Body/Materials/MI_Body_Baked_VT")
C.log("SKIN", "parent", mi.get_editor_property("parent"))
for p in mi.get_editor_property("texture_parameter_values"):
    C.log("SKIN", "tex", p.parameter_info.name, p.parameter_value)
for p in mi.get_editor_property("scalar_parameter_values"):
    C.log("SKIN", "scalar", p.parameter_info.name, p.parameter_value)
for path in ["/Game/SaltHorizon/Characters/MetaHuman/FP/SK_MH_FPArms"]:
    m = unreal.load_asset(path)
    C.log("SKIN", path, "uv sets", unreal.SkeletalMeshEditorSubsystem if False else "", m.get_editor_property("lod_info")[0] if m else None)
C.quit_soon()
