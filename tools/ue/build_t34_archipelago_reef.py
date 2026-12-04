"""T34: Import distant archipelago islands & lighthouse, build M_DistantVolcano/M_Lighthouse, place 5 horizon landmarks & 4 dense T24 coral gardens on L_IslandSlice."""
import math
import os
import random
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
atools = unreal.AssetToolsHelpers.get_asset_tools()
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
unreal_ed = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)

SRC_DIR = r"C:\SaltHorizon\Intermediate\T34_Archipelago"
MESH_DEST = "/Game/SaltHorizon/Environment/Archipelago"
MAT_DEST = "/Game/SaltHorizon/Environment/Archipelago"


def get_or_create_mat(name):
    path = f"{MAT_DEST}/{name}"
    if eal.does_asset_exist(path):
        m = eal.load_asset(path)
        mel.delete_all_material_expressions(m)
    else:
        m = atools.create_asset(name, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
    return m, path


def expr(m, cls, x, y):
    return mel.create_material_expression(m, cls, x, y)


def build_materials():
    # 1. M_DistantIsland: height & slope layered tropical island (white sand -> lush jungle -> dark basalt rock cliffs)
    m, path = get_or_create_mat("M_DistantIsland")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    wpos = expr(m, unreal.MaterialExpressionWorldPosition, -960, -200)
    mz = expr(m, unreal.MaterialExpressionComponentMask, -760, -200)
    mz.set_editor_property("r", False)
    mz.set_editor_property("g", False)
    mz.set_editor_property("b", True)
    mel.connect_material_expressions(wpos, "", mz, "")

    # Sand -> Jungle mask: Clamp((Z - 140) / 360, 0, 1)
    s1 = expr(m, unreal.MaterialExpressionSubtract, -580, -280)
    s1.set_editor_property("const_b", 140.0)
    mel.connect_material_expressions(mz, "", s1, "A")
    d1 = expr(m, unreal.MaterialExpressionDivide, -420, -280)
    d1.set_editor_property("const_b", 360.0)
    mel.connect_material_expressions(s1, "", d1, "A")
    m_jungle = expr(m, unreal.MaterialExpressionClamp, -260, -280)
    mel.connect_material_expressions(d1, "", m_jungle, "")

    # High peak volcanic rock mask: Clamp((Z - 4200) / 3600, 0, 1)
    s2 = expr(m, unreal.MaterialExpressionSubtract, -580, -60)
    s2.set_editor_property("const_b", 4200.0)
    mel.connect_material_expressions(mz, "", s2, "A")
    d2 = expr(m, unreal.MaterialExpressionDivide, -420, -60)
    d2.set_editor_property("const_b", 3600.0)
    mel.connect_material_expressions(s2, "", d2, "A")
    m_peak = expr(m, unreal.MaterialExpressionClamp, -260, -60)
    mel.connect_material_expressions(d2, "", m_peak, "")

    # Steep cliff rock mask from VertexNormalWS.Z
    vn = expr(m, unreal.MaterialExpressionVertexNormalWS, -960, 160)
    nz = expr(m, unreal.MaterialExpressionComponentMask, -760, 160)
    nz.set_editor_property("r", False)
    nz.set_editor_property("g", False)
    nz.set_editor_property("b", True)
    mel.connect_material_expressions(vn, "", nz, "")
    s3 = expr(m, unreal.MaterialExpressionSubtract, -580, 160)
    s3.set_editor_property("const_a", 0.86)
    mel.connect_material_expressions(nz, "", s3, "B")
    d3 = expr(m, unreal.MaterialExpressionDivide, -420, 160)
    d3.set_editor_property("const_b", 0.22)
    mel.connect_material_expressions(s3, "", d3, "A")
    m_cliff = expr(m, unreal.MaterialExpressionClamp, -260, 160)
    mel.connect_material_expressions(d3, "", m_cliff, "")

    m_rock = expr(m, unreal.MaterialExpressionMax, -80, 60)
    mel.connect_material_expressions(m_peak, "", m_rock, "A")
    mel.connect_material_expressions(m_cliff, "", m_rock, "B")

    c_sand = expr(m, unreal.MaterialExpressionConstant3Vector, -260, -520)
    c_sand.set_editor_property("constant", unreal.LinearColor(0.74, 0.65, 0.48, 1.0))
    c_veg = expr(m, unreal.MaterialExpressionConstant3Vector, -260, -390)
    c_veg.set_editor_property("constant", unreal.LinearColor(0.08, 0.22, 0.06, 1.0))
    c_rock = expr(m, unreal.MaterialExpressionConstant3Vector, -80, -240)
    c_rock.set_editor_property("constant", unreal.LinearColor(0.11, 0.10, 0.095, 1.0))

    l1 = expr(m, unreal.MaterialExpressionLinearInterpolate, 60, -380)
    mel.connect_material_expressions(c_sand, "", l1, "A")
    mel.connect_material_expressions(c_veg, "", l1, "B")
    mel.connect_material_expressions(m_jungle, "", l1, "Alpha")

    l2 = expr(m, unreal.MaterialExpressionLinearInterpolate, 240, -220)
    mel.connect_material_expressions(l1, "", l2, "A")
    mel.connect_material_expressions(c_rock, "", l2, "B")
    mel.connect_material_expressions(m_rock, "", l2, "Alpha")
    mel.connect_material_property(l2, "", unreal.MaterialProperty.MP_BASE_COLOR)

    rgh = expr(m, unreal.MaterialExpressionConstant, 240, 20)
    rgh.set_editor_property("r", 0.90)
    mel.connect_material_property(rgh, "", unreal.MaterialProperty.MP_ROUGHNESS)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_DistantIsland OK")

    # 2. M_LighthouseTower: classic maritime weathered whitewashed stone with crimson middle stripe & glowing lantern
    m, path = get_or_create_mat("M_LighthouseTower")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -760, 0)
    mv = expr(m, unreal.MaterialExpressionComponentMask, -580, 0)
    mv.set_editor_property("r", False)
    mv.set_editor_property("g", True)
    mel.connect_material_expressions(uv, "", mv, "")

    # Crimson maritime stripe around V in [0.34, 0.56] using Sine wave band
    m_mul = expr(m, unreal.MaterialExpressionMultiply, -400, -120)
    m_mul.set_editor_property("const_b", 2.2)
    mel.connect_material_expressions(mv, "", m_mul, "A")
    sn = expr(m, unreal.MaterialExpressionSine, -240, -120)
    mel.connect_material_expressions(m_mul, "", sn, "")
    # Step-ish contrast
    st = expr(m, unreal.MaterialExpressionMultiply, -100, -120)
    st.set_editor_property("const_b", 6.0)
    mel.connect_material_expressions(sn, "", st, "A")
    stripe = expr(m, unreal.MaterialExpressionClamp, 40, -120)
    mel.connect_material_expressions(st, "", stripe, "")

    c_white = expr(m, unreal.MaterialExpressionConstant3Vector, -100, -340)
    c_white.set_editor_property("constant", unreal.LinearColor(0.84, 0.81, 0.75, 1.0))
    c_red = expr(m, unreal.MaterialExpressionConstant3Vector, -100, -230)
    c_red.set_editor_property("constant", unreal.LinearColor(0.62, 0.11, 0.08, 1.0))

    l_lh = expr(m, unreal.MaterialExpressionLinearInterpolate, 220, -220)
    mel.connect_material_expressions(c_white, "", l_lh, "A")
    mel.connect_material_expressions(c_red, "", l_lh, "B")
    mel.connect_material_expressions(stripe, "", l_lh, "Alpha")
    mel.connect_material_property(l_lh, "", unreal.MaterialProperty.MP_BASE_COLOR)

    rgh2 = expr(m, unreal.MaterialExpressionConstant, 220, -40)
    rgh2.set_editor_property("r", 0.78)
    mel.connect_material_property(rgh2, "", unreal.MaterialProperty.MP_ROUGHNESS)

    # Warm glowing beacon lantern window at top (V > 0.79)
    sub_b = expr(m, unreal.MaterialExpressionSubtract, -320, 180)
    sub_b.set_editor_property("const_b", 0.79)
    mel.connect_material_expressions(mv, "", sub_b, "A")
    mul_b = expr(m, unreal.MaterialExpressionMultiply, -160, 180)
    mul_b.set_editor_property("const_b", 25.0)
    mel.connect_material_expressions(sub_b, "", mul_b, "A")
    cl_b = expr(m, unreal.MaterialExpressionClamp, 0, 180)
    mel.connect_material_expressions(mul_b, "", cl_b, "")
    c_beac = expr(m, unreal.MaterialExpressionConstant3Vector, 0, 320)
    c_beac.set_editor_property("constant", unreal.LinearColor(1.0, 0.72, 0.24, 1.0))
    em_b = expr(m, unreal.MaterialExpressionMultiply, 180, 220)
    mel.connect_material_expressions(cl_b, "", em_b, "A")
    mel.connect_material_expressions(c_beac, "", em_b, "B")
    em_b2 = expr(m, unreal.MaterialExpressionMultiply, 320, 220)
    em_b2.set_editor_property("const_b", 12.0)
    mel.connect_material_expressions(em_b, "", em_b2, "A")
    mel.connect_material_property(em_b2, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    mel.recompile_material(m)
    eal.save_asset(path, only_if_is_dirty=False)
    print("BUILT M_LighthouseTower OK")


def import_meshes():
    m_isl = eal.load_asset(f"{MAT_DEST}/M_DistantIsland")
    m_lh = eal.load_asset(f"{MAT_DEST}/M_LighthouseTower")

    for name, mat in [
        ("SM_Distant_Volcano", m_isl),
        ("SM_Distant_Atoll", m_isl),
        ("SM_Distant_Crags", m_isl),
        ("SM_Lighthouse_Silhouette", m_lh),
    ]:
        fpath = os.path.join(SRC_DIR, f"{name}.obj")
        opts = unreal.FbxImportUI()
        opts.import_mesh = True
        opts.import_materials = False
        opts.import_textures = False
        opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
        opts.static_mesh_import_data.auto_generate_collision = False
        opts.static_mesh_import_data.build_nanite = True

        t = unreal.AssetImportTask()
        t.filename = fpath
        t.destination_path = MESH_DEST
        t.destination_name = name
        t.replace_existing = True
        t.automated = True
        t.save = False
        t.options = opts
        atools.import_asset_tasks([t])

        sm = eal.load_asset(f"{MESH_DEST}/{name}")
        if sm:
            ns = sm.get_editor_property("nanite_settings")
            ns.set_editor_property("enabled", True)
            sm.set_editor_property("nanite_settings", ns)
            sm.set_material(0, mat)
            eal.save_asset(f"{MESH_DEST}/{name}", only_if_is_dirty=False)
            b = sm.get_bounds()
            print(f"IMPORTED {name}: extent=({b.box_extent.x*2:.0f}, {b.box_extent.y*2:.0f}, {b.box_extent.z*2:.0f}) cm")


def populate_island_slice():
    lvl_sub.load_level("/Game/SaltHorizon/Maps/L_IslandSlice")
    world = unreal_ed.get_editor_world()

    # Idempotent cleanup of any previous T34 actors
    for a in list(actor_sub.get_all_level_actors()):
        lbl = a.get_actor_label()
        if lbl.startswith("Archipelago_") or lbl.startswith("T34_ReefGarden_") or lbl.startswith("T34_GardenFish_"):
            actor_sub.destroy_actor(a)

    sm_volc = eal.load_asset(f"{MESH_DEST}/SM_Distant_Volcano")
    sm_atoll = eal.load_asset(f"{MESH_DEST}/SM_Distant_Atoll")
    sm_crags = eal.load_asset(f"{MESH_DEST}/SM_Distant_Crags")
    sm_lh = eal.load_asset(f"{MESH_DEST}/SM_Lighthouse_Silhouette")
    sm_plane = eal.load_asset("/Engine/BasicShapes/Plane")
    m_smoke = eal.load_asset("/Game/SaltHorizon/Materials/FX/M_CampfireSmoke")

    palms = [
        eal.load_asset("/Game/SaltHorizon/Nature/PalmCoconut_A/SM_PalmCoconut_A"),
        eal.load_asset("/Game/SaltHorizon/Nature/PalmCoconut_B/SM_PalmCoconut_B"),
        eal.load_asset("/Game/SaltHorizon/Nature/PalmCoconut_C/SM_PalmCoconut_C"),
    ]

    def spawn_backdrop(sm, loc, rot, scale, label):
        a = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
        a.set_actor_label(label)
        a.set_folder_path("Archipelago/HorizonIslands")
        smc = a.static_mesh_component
        smc.set_static_mesh(sm)
        smc.set_collision_profile_name("NoCollision")
        smc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        smc.set_editor_property("generate_overlap_events", False)
        a.set_actor_enable_collision(False)
        a.set_actor_scale3d(scale)
        return a

    # 1) Five iconic distant archipelago islands ringing L_IslandSlice (950 m .. 1850 m out in ocean!)
    # Note: Main beach PlayerStart is at (7807, 612, 290) looking West/NW across lagoon (around yaw 135..220 deg)
    # Place Volcano Island directly across the scenic NW ocean view + Atoll & Lighthouse framing the horizon!
    spawn_backdrop(
        sm_volc,
        unreal.Vector(-125000.0, 95000.0, 0.0),
        unreal.Rotator(pitch=0.0, yaw=35.0, roll=0.0),
        unreal.Vector(1.25, 1.25, 1.15),
        "Archipelago_Volcano_NW",
    )
    # Subtle towering volcanic mist plume drifting from caldera rim
    r_pos90 = unreal.MathLibrary.get_right_vector(unreal.Rotator(0.0, 0.0, 90.0))
    upright_roll = 90.0 if r_pos90.z < -0.5 else -90.0
    for pidx, pyaw in enumerate([20.0, 110.0]):
        pl = spawn_backdrop(
            sm_plane,
            unreal.Vector(-125000.0, 95000.0, 21500.0),
            unreal.Rotator(pitch=0.0, yaw=pyaw, roll=upright_roll),
            unreal.Vector(180.0, 240.0, 1.0),
            f"Archipelago_VolcanoSmoke_{pidx}",
        )
        pl.static_mesh_component.set_material(0, m_smoke)
        pl.static_mesh_component.set_cast_shadow(False)

    # Palm Atoll NNW (~980 m across turquoise water)
    atoll_loc = unreal.Vector(-38000.0, 96000.0, 0.0)
    spawn_backdrop(
        sm_atoll,
        atoll_loc,
        unreal.Rotator(pitch=0.0, yaw=-25.0, roll=0.0),
        unreal.Vector(1.0, 1.0, 0.9),
        "Archipelago_Atoll_NNW",
    )
    rng = random.Random(3401)
    for k in range(26):
        ang = k * (2.0 * math.pi / 26.0) + rng.uniform(-0.15, 0.15)
        dist = rng.uniform(1200.0, 9500.0)
        # Approximate atoll dome height so distant palms sit grounded on the sandy hill crest
        r_n = dist / 22000.0
        pz = max(120.0, 2850.0 * math.exp(-((r_n / 0.56) ** 2.1)) - 650.0) * 0.9 - 35.0
        p_loc = unreal.Vector(atoll_loc.x + math.cos(ang) * dist, atoll_loc.y + math.sin(ang) * dist, pz)
        spawn_backdrop(
            palms[k % len(palms)],
            p_loc,
            unreal.Rotator(pitch=0.0, yaw=rng.uniform(0.0, 360.0), roll=0.0),
            unreal.Vector(1.5, 1.5, 1.45),
            f"Archipelago_AtollPalm_{k}",
        )

    # Lighthouse Headland Isle (ENE, ~1380 m — visible from eastern cove & sunset shore!)
    lh_isle_loc = unreal.Vector(122000.0, 74000.0, 0.0)
    spawn_backdrop(
        sm_crags,
        lh_isle_loc,
        unreal.Rotator(pitch=0.0, yaw=115.0, roll=0.0),
        unreal.Vector(0.95, 0.95, 0.85),
        "Archipelago_LighthouseIsle_ENE",
    )
    spawn_backdrop(
        sm_lh,
        unreal.Vector(lh_isle_loc.x - 1200.0, lh_isle_loc.y + 800.0, 6200.0),
        unreal.Rotator(pitch=0.0, yaw=40.0, roll=0.0),
        unreal.Vector(1.35, 1.35, 1.35),
        "Archipelago_AlbatrossLighthouse",
    )

    # Storm Crags SE (~1250 m)
    spawn_backdrop(
        sm_crags,
        unreal.Vector(92000.0, -96000.0, 0.0),
        unreal.Rotator(pitch=0.0, yaw=-55.0, roll=0.0),
        unreal.Vector(1.15, 1.05, 1.0),
        "Archipelago_Crags_SE",
    )

    # Southern Sandbar Atoll SW (~1150 m)
    spawn_backdrop(
        sm_atoll,
        unreal.Vector(-88000.0, -76000.0, 0.0),
        unreal.Rotator(pitch=0.0, yaw=70.0, roll=0.0),
        unreal.Vector(1.1, 1.1, 0.95),
        "Archipelago_Atoll_SW",
    )
    print("PLACED 5 DISTANT ARCHIPELAGO HORIZON LANDMARKS + LIGHTHOUSE OK")

    # 2) Populate 4 Lush Clustered T24 Coral Garden "Bommies" in the shallow sunlit lagoon!
    reef_meshes = {
        "rock": eal.load_asset("/Game/SaltHorizon/Nature/RockCoastal_D/SM_RockCoastal_D"),
        "table": eal.load_asset("/Game/SaltHorizon/Reef/Coral_Table_A/SM_Coral_Table_A"),
        "branch": eal.load_asset("/Game/SaltHorizon/Reef/Coral_Branch_A/SM_Coral_Branch_A"),
        "brain": eal.load_asset("/Game/SaltHorizon/Reef/Coral_Brain_A/SM_Coral_Brain_A"),
        "finger": eal.load_asset("/Game/SaltHorizon/Reef/Coral_Finger_A/SM_Coral_Finger_A"),
        "fan": eal.load_asset("/Game/SaltHorizon/Reef/Coral_Fan_A/SM_Coral_Fan_A"),
        "sponge": eal.load_asset("/Game/SaltHorizon/Reef/Sponge_Barrel_A/SM_Sponge_Barrel_A"),
        "urchin": eal.load_asset("/Game/SaltHorizon/Reef/Urchin_A/SM_Urchin_A"),
        "kelp": eal.load_asset("/Game/SaltHorizon/Reef/Seaweed_Kelp_A/SM_Seaweed_Kelp_A"),
    }
    fish_bps = [
        eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Fish_Snapper"),
        eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Fish_Parrot"),
        eal.load_asset("/Game/SaltHorizon/Blueprints/BP_Fish_Mackerel"),
    ]

    # Gather existing grounded underwater reef anchors from L_IslandSlice (works 100% in -nullrhi!)
    reef_anchors = []
    for a in actor_sub.get_all_level_actors():
        lbl = a.get_actor_label()
        if any(k in lbl for k in ("Coral_", "Sponge_", "Urchin_", "Kelp_")) and not lbl.startswith("T34_"):
            loc = a.get_actor_location()
            if -550.0 < loc.z < -110.0:
                reef_anchors.append((loc.x, loc.y, loc.z, lbl))
    print(f"Found {len(reef_anchors)} existing underwater reef anchors for seabed interpolation")

    def sample_seabed_z(x, y):
        # Distance-weighted inverse-square Z interpolation from nearest existing grounded reef actors
        scored = []
        for ax, ay, az, _ in reef_anchors:
            d2 = (ax - x) ** 2 + (ay - y) ** 2
            scored.append((d2, az))
        scored.sort(key=lambda t: t[0])
        top = scored[:4]
        if not top or top[0][0] > 1800.0 ** 2:
            return None
        wsum = 0.0
        zsum = 0.0
        for d2, az in top:
            w = 1.0 / (d2 + 2500.0)
            wsum += w
            zsum += az * w
        return zsum / wsum

    # Pick 4 well-spaced hero coral garden centers from existing shallow reef anchors (-150..-360 cm)
    garden_centers = []
    for ax, ay, az, lbl in reef_anchors:
        if not (-360.0 <= az <= -145.0):
            continue
        if all(((ax - gx) ** 2 + (ay - gy) ** 2) > 950.0 ** 2 for gx, gy, _ in garden_centers):
            garden_centers.append((ax, ay, az))
            if len(garden_centers) >= 4:
                break

    placed_corals = 0
    placed_fish = 0
    for gidx, (gx, gy, gz) in enumerate(garden_centers):
        print(f"Building T34 Coral Garden #{gidx} at ({gx:.0f}, {gy:.0f}, {gz:.0f})")

        # 3 base reef rocks forming natural bommie outcrop
        for r_i in range(3):
            ang = r_i * 2.1 + gidx
            dist = rng.uniform(55.0, 155.0)
            rx, ry = gx + math.cos(ang) * dist, gy + math.sin(ang) * dist
            rz = sample_seabed_z(rx, ry)
            if rz is None or rz > -90.0:
                continue
            ra = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(rx, ry, rz - 22.0), unreal.Rotator(pitch=0.0, yaw=rng.uniform(0, 360), roll=0.0))
            ra.set_actor_label(f"T34_ReefGarden_{gidx}_Rock_{r_i}")
            ra.set_folder_path("Reef/T34_CoralGardens")
            ra.static_mesh_component.set_static_mesh(reef_meshes["rock"])
            sc = rng.uniform(0.55, 0.90)
            ra.set_actor_scale3d(unreal.Vector(sc, sc * 0.9, sc * 0.48))

        # 26 tightly clustered T24 corals/sponges/urchins/kelp per garden!
        palette = ["table", "branch", "branch", "brain", "finger", "finger", "sponge", "fan", "urchin", "kelp"]
        for c_i in range(26):
            kind = palette[c_i % len(palette)]
            ang = rng.uniform(0.0, 2.0 * math.pi)
            dist = rng.uniform(35.0, 380.0)
            cx, cy = gx + math.cos(ang) * dist, gy + math.sin(ang) * dist
            cz = sample_seabed_z(cx, cy)
            if cz is None or cz > -85.0:
                continue
            z_off = -10.0 if kind in ("brain", "table", "sponge") else -4.0
            ca = actor_sub.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(cx, cy, cz + z_off),
                unreal.Rotator(pitch=rng.uniform(-5, 5), yaw=rng.uniform(0, 360), roll=rng.uniform(-5, 5)),
            )
            ca.set_actor_label(f"T34_ReefGarden_{gidx}_{kind}_{c_i}")
            ca.set_folder_path("Reef/T34_CoralGardens")
            ca.static_mesh_component.set_static_mesh(reef_meshes[kind])
            if kind in ("fan", "kelp", "urchin"):
                ca.static_mesh_component.set_collision_profile_name("NoCollision")
            sc = rng.uniform(0.85, 1.40) if kind != "urchin" else rng.uniform(0.95, 1.35)
            ca.set_actor_scale3d(unreal.Vector(sc, sc, sc))
            placed_corals += 1

        # 4 vibrant T24 realistic reef fish circling right above each coral bommie!
        for f_i in range(4):
            fbp = fish_bps[(gidx + f_i) % len(fish_bps)]
            if fbp:
                fang = f_i * 1.57 + gidx
                floc = unreal.Vector(gx + math.cos(fang) * 140.0, gy + math.sin(fang) * 140.0, min(-55.0, gz + rng.uniform(55.0, 115.0)))
                fa = actor_sub.spawn_actor_from_class(fbp.generated_class(), floc, unreal.Rotator(pitch=0.0, yaw=rng.uniform(0, 360), roll=0.0))
                if fa:
                    fa.set_actor_label(f"T34_GardenFish_{gidx}_{f_i}")
                    fa.set_folder_path("Reef/T34_CoralGardens")
                    placed_fish += 1

    saved = lvl_sub.save_current_level()
    print(f"T34 POPULATED {placed_corals} DENSE T24 CORALS + {placed_fish} GARDEN FISH; SAVED L_IslandSlice={saved}")


build_materials()
import_meshes()
populate_island_slice()
print("ALL T34 ARCHIPELAGO & CORAL GARDENS BUILT SUCCESSFULLY")
