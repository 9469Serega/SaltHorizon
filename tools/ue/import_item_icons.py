"""Import every SourceArt/UI/Icons/T_Icon_*.png into /Game/SaltHorizon/UI/Icons (UI icon settings).
Use after render_t64_item_icons.py if some icon assets were read-only (LFS) during its run.
Run (editor closed): UnrealEditor-Cmd.exe SaltHorizon.uproject -unattended -nullrhi -run=pythonscript -script="C:/SaltHorizon/tools/ue/import_item_icons.py"
"""
import glob, os
import unreal
SRC = "C:/SaltHorizon/SourceArt/UI/Icons"
DEST = "/Game/SaltHorizon/UI/Icons"
eal = unreal.EditorAssetLibrary
pngs = sorted(glob.glob(os.path.join(SRC, "T_Icon_*.png")))
tasks = []
for p in pngs:
    t = unreal.AssetImportTask(); t.filename = p; t.destination_path = DEST
    t.replace_existing = True; t.automated = True; t.save = False
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
ok = 0
for p in pngs:
    name = os.path.splitext(os.path.basename(p))[0]
    tex = unreal.load_asset(f"{DEST}/{name}")
    if not tex:
        print("ICONS: missing", name); continue
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
    tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property("srgb", True)
    if eal.save_asset(tex.get_path_name(), only_if_is_dirty=False):
        ok += 1
print(f"ICONS: imported {ok}/{len(pngs)}")
