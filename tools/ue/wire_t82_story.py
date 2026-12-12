"""T82: import the R5 story models (SourceArt/Models/Story/*, Poly Haven CC0) to /Game/SaltHorizon/Story/
and give the generator item its mesh in DA_ItemVisuals.
Run (editor closed): UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/wire_t82_story.py"
"""
import sys
import unreal

ROOT = "C:/SaltHorizon"
sys.path.insert(0, f"{ROOT}/tools/ue")
import import_source_art  # noqa: E402

sys.argv = ["import_source_art.py", "Story"]
import_source_art.main()

da_path = "/Game/SaltHorizon/Data/DA_ItemVisuals"
da = unreal.load_asset(da_path)
vis = dict(da.get_editor_property("items"))
sm = unreal.load_asset("/Game/SaltHorizon/Story/Story_generator/SM_Story_generator")
if sm:
    v = vis[unreal.Name("generator")] if unreal.Name("generator") in vis else unreal.SHItemVisual()
    v.set_editor_property("mesh", sm)
    v.set_editor_property("hand_offset", unreal.Transform())
    v.set_editor_property("hide_in_hand", True)
    vis[unreal.Name("generator")] = v
    da.set_editor_property("items", vis)
    unreal.EditorAssetLibrary.save_asset(da_path, only_if_is_dirty=False)
unreal.log_warning(f"T82WIRE generator mesh {'ok' if sm else 'MISSING'}")
