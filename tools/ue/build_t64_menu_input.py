"""T64: input actions for the menus (IA_Inventory on Tab and I, IA_Pause on Escape) in IMC_Default."""
import unreal
eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
DIR = "/Game/Input/Actions"
def action(name):
    path = f"{DIR}/{name}"
    a = unreal.load_asset(path) if eal.does_asset_exist(path) else at.create_asset(name, DIR, unreal.InputAction, unreal.InputAction_Factory())
    a.set_editor_property("value_type", unreal.InputActionValueType.BOOLEAN)
    eal.save_asset(path, only_if_is_dirty=False)
    return a
inv = action("IA_Inventory"); pause = action("IA_Pause")
IMC = "/Game/Input/IMC_Default"
imc = unreal.load_asset(IMC)
def has(a, key):
    for m in imc.get_editor_property("mappings"):
        if m.get_editor_property("action") == a and m.get_editor_property("key").get_editor_property("key_name") == key:
            return True
    return False
for a, keys in ((inv, ["Tab", "I"]), (pause, ["Escape"])):
    for k in keys:
        if not has(a, k):
            key = unreal.Key(); key.set_editor_property("key_name", k)
            imc.map_key(a, key)
eal.save_asset(IMC, only_if_is_dirty=False)
unreal.log_warning("T64IN mappings=%d" % len(imc.get_editor_property("mappings")))
