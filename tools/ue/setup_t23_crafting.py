"""T23: Reimport Data/Recipes.json into DT_Recipes and wire RecipeTable/ResearchTable on BP_FirstPersonCharacter.Crafting."""
import unreal

eal = unreal.EditorAssetLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()

# 1) Reimport DT_Recipes from Data/Recipes.json so new CraftTime fields populate cleanly
dt_recipes = eal.load_asset("/Game/SaltHorizon/Data/DT_Recipes")
ok = unreal.DataTableFunctionLibrary.fill_data_table_from_json_file(
    dt_recipes,
    r"C:\SaltHorizon\Data\Recipes.json",
    unreal.SHRecipeRow.static_struct(),
)
print(f"Reimported DT_Recipes from Data/Recipes.json ok={ok} rows={len(unreal.DataTableFunctionLibrary.get_data_table_row_names(dt_recipes))}")
eal.save_asset("/Game/SaltHorizon/Data/DT_Recipes", only_if_is_dirty=False)

# 2) Add USHCraftingComponent to BP_FirstPersonCharacter if missing, then configure tables
dt_research = eal.load_asset("/Game/SaltHorizon/Data/DT_Research")
bp_char = eal.load_asset("/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter")

sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
handles = sub.k2_gather_subobject_data_for_blueprint(bp_char)
craft = None
for h in handles:
    d = sub.k2_find_subobject_data_from_handle(h)
    obj = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(d)
    if isinstance(obj, unreal.SHCraftingComponent):
        craft = obj
        break

if craft is None:
    p = unreal.AddNewSubobjectParams()
    p.set_editor_property("parent_handle", handles[0])
    p.set_editor_property("new_class", unreal.SHCraftingComponent)
    p.set_editor_property("blueprint_context", bp_char)
    new_h, fail = sub.add_new_subobject(p)
    sub.rename_subobject(new_h, unreal.Name("Crafting"))
    d = sub.k2_find_subobject_data_from_handle(new_h)
    craft = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(d)
    print(f"Added USHCraftingComponent to BP_FirstPersonCharacter: {craft}")

craft.set_editor_property("recipe_table", dt_recipes)
craft.set_editor_property("research_table", dt_research)
craft.set_editor_property("research_station", unreal.Name("research_table"))
print(
    f"BP_FirstPersonCharacter.Crafting: RecipeTable={craft.get_editor_property('recipe_table')} "
    f"ResearchTable={craft.get_editor_property('research_table')} "
    f"ResearchStation={craft.get_editor_property('research_station')}"
)
unreal.BlueprintEditorLibrary.compile_blueprint(bp_char)
eal.save_asset("/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter", only_if_is_dirty=False)
print("SAVED T23 ASSETS OK")
