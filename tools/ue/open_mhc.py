import unreal
st = {"n": 0}
def tick(dt):
    st["n"] += 1
    if st["n"] == 60:
        c = unreal.load_asset("/Game/SaltHorizon/Characters/MetaHuman/MHC_Survivor")
        unreal.get_editor_subsystem(unreal.AssetEditorSubsystem).open_editor_for_assets([c])
        unreal.unregister_slate_post_tick_callback(st["cb"])
st["cb"] = unreal.register_slate_post_tick_callback(tick)
