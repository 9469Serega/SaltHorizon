"""Open MHC_Survivor in MetaHuman Creator in the normal (visible) editor and ask for its texture sources: the
MetaHuman cloud then starts the Epic account sign-in (browser). For the owner of the PC to sign in once.
Creates and saves the character first if it is missing."""
import unreal
DIR, NAME = "/Game/SaltHorizon/Characters/MetaHuman", "MHC_Survivor"
PATH = DIR + "/" + NAME
st = {"n": 0, "c": None}
def tick(dt):
    st["n"] += 1
    if st["n"] == 60:
        c = unreal.load_asset(PATH) if unreal.EditorAssetLibrary.does_asset_exist(PATH) else None
        if c is None:
            c = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, DIR, unreal.MetaHumanCharacter, unreal.MetaHumanCharacterFactoryNew())
            unreal.EditorAssetLibrary.save_asset(PATH, only_if_is_dirty=False)
        unreal.log_warning("MHLOGIN: character %s" % c)
        st["c"] = c
        unreal.get_editor_subsystem(unreal.AssetEditorSubsystem).open_editor_for_assets([c])
    elif st["n"] == 300:
        c = st["c"]
        sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
        if not sub.is_object_added_for_editing(c):
            unreal.log_warning("MHLOGIN: add %s" % sub.try_add_object_to_edit(c))
        sub.request_texture_sources(c, unreal.MetaHumanCharacterTextureRequestParams())
        unreal.log_warning("MHLOGIN: texture request sent (sign-in should open)")
        unreal.unregister_slate_post_tick_callback(st["cb"])
st["cb"] = unreal.register_slate_post_tick_callback(tick)
