"""MHC_Survivor look: tanned skin with a little sun redness, lean 180 cm body, messy short hair, stubble beard and
mustache, natural brows, default MetaHuman garment (placeholder until our own survivor clothes). Then re-rigs,
fetches textures and builds the game assets (Optimized/High) into /Game/SaltHorizon/Characters/MetaHuman/Survivor."""
import unreal
def log(*a): unreal.log_warning("MHSTYLE: " + " ".join(str(x) for x in a))
PATH = "/Game/SaltHorizon/Characters/MetaHuman/MHC_Survivor"
OUT = "/Game/SaltHorizon/Characters/MetaHuman/Survivor"
GROOMS = {"Hair": "Hair/WI_Hair_S_Messy", "Beard": "Beards/WI_Beard_S_Stubble", "Mustache": "Mustaches/WI_Mustache_S_Stubble",
          "Eyebrows": "Eyebrows/WI_Eyebrows_M_Natural"}
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
ar = unreal.AssetRegistryHelpers.get_asset_registry()
try:
    c = unreal.load_asset(PATH)
    log("add", sub.try_add_object_to_edit(c))
    # skin
    sk = unreal.MetaHumanCharacterSkinProperties()
    sk.u, sk.v, sk.roughness = 0.3, 0.55, 0.8
    acc = unreal.MetaHumanCharacterAccentRegionProperties(); acc.redness, acc.saturation, acc.lightness = 0.6, 0.55, 0.45
    accs = unreal.MetaHumanCharacterAccentRegions(); accs.nose = acc; accs.cheeks = acc; accs.ears = acc; accs.forehead = acc
    fr = unreal.MetaHumanCharacterFrecklesProperties(); fr.density, fr.strength, fr.saturation, fr.tone_shift = 0.15, 0.35, 0.6, 0.3
    ss = unreal.MetaHumanCharacterSkinSettings(); ss.skin = sk; ss.accents = accs; ss.freckles = fr
    sub.commit_skin_settings(c, ss)
    log("skin ok")
    # body
    cons = sub.get_body_constraints(c)
    log("constraints", [(str(x.name), round(x.target_measurement, 1)) for x in cons])
    for x in cons:
        n = str(x.name).lower()
        if n == "height": x.is_active, x.target_measurement = True, 180.0
        if n == "muscularity": x.is_active, x.target_measurement = True, 0.35
    sub.set_body_constraints(c, cons); sub.commit_body_state(c)
    log("body ok")
    # grooms + outfit
    pc = sub.get_preview_collection(c)
    have = {str(s.selection.slot_name) for s in pc.default_instance.get_slot_selection_data()}
    log("slots before", have)
    for slot, rel in GROOMS.items():
        if slot in have: continue
        pkg = "/MetaHumanCharacter/Optional/Grooms/Bindings/" + rel
        ad = ar.get_assets_by_package_name(pkg)
        if not ad:
            log("missing", pkg); continue
        k = pc.try_add_item_from_wardrobe_item(slot_name=slot, wardrobe_item=ad[0].get_asset())
        log("groom", slot, pc.default_instance.try_add_slot_selection(selection=unreal.MetaHumanPipelineSlotSelection(slot_name=slot, selected_item=k)))
    ad = ar.get_assets_by_package_name("/MetaHumanCharacter/Optional/Clothing/WI_DefaultGarment")
    if "Outfits" not in have:
      k = pc.try_add_item_from_wardrobe_item(slot_name="Outfits", wardrobe_item=ad[0].get_asset())
      log("outfit", pc.default_instance.try_add_slot_selection(selection=unreal.MetaHumanPipelineSlotSelection(slot_name="Outfits", selected_item=k)))
    sub.on_edit_preview_collection(c)
    sub.assemble_for_preview(character=c)
    for slot in ("Hair", "Beard", "Mustache", "Eyebrows"):
        for s in pc.default_instance.get_slot_selection_data():
            if str(s.selection.slot_name) == slot:
                for p in pc.default_instance.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=s.selection.selected_item)):
                    if p.name == "Melanin": p.set_float(value=0.55)
                    if p.name == "Redness": p.set_float(value=0.25)
    sub.on_edit_preview_collection(c)
    unreal.EditorAssetLibrary.save_asset(PATH, only_if_is_dirty=False)
    # re-rig, textures, build
    rp = unreal.MetaHumanCharacterAutoRiggingRequestParams(); rp.set_editor_property("blocking", True)
    sub.request_auto_rigging(c, rp)
    tp = unreal.MetaHumanCharacterTextureRequestParams(); tp.set_editor_property("blocking", True)
    sub.request_texture_sources(c, tp)
    log("high res", c.has_high_resolution_textures, "can build", sub.can_build_meta_human(c, True))
    bp = unreal.MetaHumanCharacterEditorBuildParameters()
    bp.absolute_build_path = OUT; bp.name_override = "Survivor"
    bp.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED; bp.pipeline_quality = unreal.MetaHumanQualityLevel.HIGH
    sub.build_meta_human(c, bp)
    unreal.EditorAssetLibrary.save_asset(PATH, only_if_is_dirty=False)
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log("built", len(ar.get_assets_by_path(OUT, recursive=True)))
except Exception as e:
    import traceback; log("FAILED", e, traceback.format_exc())
log("DONE")
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
