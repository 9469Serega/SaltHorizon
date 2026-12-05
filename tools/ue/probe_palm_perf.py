import unreal
def L(*a): unreal.log_warning("PP " + " ".join(str(x) for x in a))
for n in "ABC":
    sm = unreal.load_asset(f"/Game/SaltHorizon/Nature/PalmCoconut_{n}/SM_PalmCoconut_{n}")
    ns = sm.get_editor_property("nanite_settings")
    L(n, "nanite", ns.enabled, "tris", sm.get_num_triangles(0), "lods", sm.get_num_lods(), "verts", sm.get_num_vertices(0))
    for i, m in enumerate(sm.static_materials):
        mi = m.material_interface
        base = mi.get_base_material() if mi else None
        L("  slot", i, m.material_slot_name, mi.get_name() if mi else None, "base", base.get_name() if base else None,
          "twosided", base.get_editor_property("two_sided") if base else None, "blend", base.get_editor_property("blend_mode") if base else None)
for p in ["/Game/SaltHorizon/Reef/Coral_Boulder_A/SM_Coral_Boulder_A", "/Game/SaltHorizon/Reef/Seagrass_A/SM_Seagrass_A", "/Game/SaltHorizon/Reef/Coral_Elkhorn_A/SM_Coral_Elkhorn_A",
          "/Game/SaltHorizon/Nature/Scaevola_A/SM_Scaevola_A", "/Game/SaltHorizon/Nature/Pandanus_A/SM_Pandanus_A", "/Game/SaltHorizon/Reef/Coral_Brain_A/SM_Coral_Brain_A"]:
    sm = unreal.load_asset(p)
    L(p.split("/")[-1], "nanite", sm.get_editor_property("nanite_settings").enabled, "tris", sm.get_num_triangles(0), "lods", sm.get_num_lods())
