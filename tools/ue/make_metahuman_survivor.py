"""Realistic arms, step 1: create the MetaHuman character MHC_Survivor (MetaHuman Creator, in-engine plugin),
give it a sun-tanned skin, fetch the texture sources and a joints-only rig from the MetaHuman cloud service
(needs the Epic account login of the PC's owner, stored by the editor), then assemble it.

Output: /Game/SaltHorizon/Characters/MetaHuman/MHC_Survivor and the assembled MetaHuman under /Game/MetaHumans/.
Run: SH_EXTRA_ARGS=-NoMetaHumanAccountPortalLoginFallback sh tools/ue/run_map.sh /Game/SaltHorizon/Maps/L_IslandSlice make_metahuman_survivor.py mh_make
(the flag stops the editor from opening a browser login window if no login is stored).
"""
import unreal
eal = unreal.EditorAssetLibrary
DIR = "/Game/SaltHorizon/Characters/MetaHuman"
NAME = "MHC_Survivor"
path = f"{DIR}/{NAME}"

def log(*a):
    unreal.log_warning("MHMAKE: " + " ".join(str(x) for x in a))

try:
    if eal.does_asset_exist(path):
        c = eal.load_asset(path)
    else:
        c = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, DIR, unreal.MetaHumanCharacter, unreal.MetaHumanCharacterFactoryNew())
    log("character", c)
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    log("add for edit", sub.try_add_object_to_edit(c))
    try:
        skin = c.get_editor_property("skin_settings")
        props = skin.get_editor_property("skin")
        log("skin before", props.get_editor_property("u"), props.get_editor_property("v"))
        props.set_editor_property("u", 0.62)   # a little darker than the default
        props.set_editor_property("v", 0.55)   # warm, sun-tanned
        skin.set_editor_property("skin", props)
        sub.commit_skin_settings(c, skin)
        log("skin committed")
    except Exception as e:
        log("skin settings skipped:", e)
    rp = unreal.MetaHumanCharacterAutoRiggingRequestParams()
    rp.set_editor_property("blocking", True)
    sub.request_auto_rigging(c, rp)
    rs = getattr(sub, "get_rigging_state", None)
    log("rig state", rs(c) if callable(rs) else rs)
    eal.save_asset(path, only_if_is_dirty=False)
    tp = unreal.MetaHumanCharacterTextureRequestParams()
    tp.set_editor_property("blocking", True)
    sub.request_texture_sources(c, tp)
    hr = getattr(c, "has_high_resolution_textures", None)
    log("textures: high res =", hr() if callable(hr) else hr)
    unreal.log_warning("MHMAKE: subsystem api " + str([n for n in dir(sub) if "build" in n.lower() or "rig" in n.lower()]))
    fn = getattr(sub, "can_build_metahuman", None) or getattr(sub, "can_build_meta_human", None)
    can = fn(c, True) if fn else False
    log("can build", can)
    eal.save_asset(path, only_if_is_dirty=False)
    if can:
        bp = unreal.MetaHumanCharacterEditorBuildParameters()
        (getattr(sub, "build_metahuman", None) or getattr(sub, "build_meta_human"))(c, bp)
        log("built")
        eal.save_directory("/Game/MetaHumans", only_if_is_dirty=False, recursive=True)
        eal.save_asset(path, only_if_is_dirty=False)
        log("saved", [str(p) for p in eal.list_assets("/Game/MetaHumans", recursive=True)][:40])
except Exception as e:
    import traceback
    log("FAILED", e, traceback.format_exc())
log("DONE")
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
