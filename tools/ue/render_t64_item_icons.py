"""T64: render an icon for every item (DA_ItemVisuals mesh, or fallback) with a SceneCapture2D.
Each item is captured twice, on a black and on a white unlit backdrop; the pair gives a transparent PNG
(alpha = 1 - (white - black) in linear light). Output: SourceArt/UI/Icons/T_Icon_<item>.png, imported as
/Game/SaltHorizon/UI/Icons/T_Icon_<item> (UI texture, no mips).
Run with rendering (run_map.sh L_IslandSlice render_t64_item_icons.py <log>)."""
import json, math, os, struct, sys, zlib
sys.path.insert(0, r"C:\\SaltHorizon\\tools\\ue")
import sh_common as C
import unreal
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
OUT = "C:/SaltHorizon/SourceArt/UI/Icons"; os.makedirs(OUT, exist_ok=True)
DEST = "/Game/SaltHorizon/UI/Icons"
SIZE = 256
ORIGIN = unreal.Vector(0, 0, 60000)   # high above the island, away from everything

items = [r["Name"] for r in json.load(open(r"C:\SaltHorizon\Data\Items.json", encoding="utf-8"))]
only = os.environ.get("SH_ICON_ONLY")
if only:
    items = [i for i in items if i in only.split(",")]
da = unreal.load_asset("/Game/SaltHorizon/Data/DA_ItemVisuals")
vis = da.get_editor_property("items")
fallback = da.get_editor_property("fallback_mesh")

# items with no model of their own yet: borrow a world mesh that reads the same as an icon
BORROW = {
    "stick": "/Game/SaltHorizon/Nature/Driftwood_A/SM_Driftwood_A",
    "wood": "/Game/SaltHorizon/Debris/Debris_plank/SM_Debris_plank",
    "leaves": "/Game/SaltHorizon/Debris/Debris_leaves/SM_Debris_leaves",
    "stone": "/Game/SaltHorizon/Beach/Pebbles_A/SM_Pebbles_A",
    "scrap": "/Game/SaltHorizon/Debris/Debris_scrap/SM_Debris_scrap",
    "plastic": "/Game/SaltHorizon/Debris/Debris_bottle/SM_Debris_bottle",
    "bottle_note": "/Game/SaltHorizon/Debris/Debris_bottle/SM_Debris_bottle",
    "kelp_leaf": "/Game/SaltHorizon/Reef/Seaweed_Kelp_A/SM_Seaweed_Kelp_A",
    "urchin_roe": "/Game/SaltHorizon/Reef/Urchin_A/SM_Urchin_A",
    "turtle_shell": "/Game/SaltHorizon/Beach/Shell_Cockle_A/SM_Shell_Cockle_A",
    "oyster": "/Game/SaltHorizon/Beach/Shell_Cockle_A/SM_Shell_Cockle_A",
    "pearl": "/Game/SaltHorizon/Beach/Shell_Spiral_A/SM_Shell_Spiral_A",
    "salted_fish": "/Game/SaltHorizon/Fauna/Fish_Mackerel_A/SM_Fish_Mackerel_A",
    "dried_fish": "/Game/SaltHorizon/Fauna/Fish_Mackerel_A/SM_Fish_Mackerel_A",
    "lionfish": "/Game/SaltHorizon/Fauna/Fish_Parrot_A/SM_Fish_Parrot_A",
}
OWN = {str(k) for k in da.get_editor_property("items").keys()}
def mesh_for(item):
    if item in OWN:
        return da.load_mesh(item)
    if item in BORROW:
        return unreal.load_asset(BORROW[item])
    return None   # no model yet: the HUD draws a lettered tile instead

# unlit backdrop material
BG = "/Game/SaltHorizon/UI/Icons/M_IconBackdrop"
if not eal.does_directory_exist("/Game/SaltHorizon/UI/Icons"):
    eal.make_directory("/Game/SaltHorizon/UI/Icons")
if eal.does_asset_exist(BG):
    bgm = unreal.load_asset(BG)
else:
    bgm = at.create_asset("M_IconBackdrop", "/Game/SaltHorizon/UI/Icons", unreal.Material, unreal.MaterialFactoryNew())
    bgm.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    p = mel.create_material_expression(bgm, unreal.MaterialExpressionVectorParameter, -300, 0)
    p.set_editor_property("parameter_name", "Color")
    mel.connect_material_property(p, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(bgm); eal.save_asset(BG)
world = C.world()
unreal.SystemLibrary.execute_console_command(world, "r.TextureStreaming 0")  # full-res textures in the capture (4K item sets came out as pale low mips)

sub = C.actor_sub
item_actor = sub.spawn_actor_from_class(unreal.StaticMeshActor, ORIGIN)
item_actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
bg_actor = sub.spawn_actor_from_class(unreal.StaticMeshActor, ORIGIN)
bg_actor.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
bg_actor.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
bg_actor.static_mesh_component.set_cast_shadow(False)
bg_mid = bg_actor.static_mesh_component.create_dynamic_material_instance(0, bgm)
# soft studio fill so the side away from the sun is not black (front fill + top rim)
FILL = float(os.environ.get("SH_ICON_FILL", "6.0"))
lights = []
for off, k in ((unreal.Vector(-0.5, -0.9, 0.3), 1.0), (unreal.Vector(0.6, 0.4, 0.9), 0.6)):
    lt = sub.spawn_actor_from_class(unreal.PointLight, ORIGIN)
    lc = lt.get_component_by_class(unreal.PointLightComponent)
    lc.set_mobility(unreal.ComponentMobility.MOVABLE)
    lc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
    lc.set_cast_shadows(False)
    lights.append((lt, off, k))
cap_actor = sub.spawn_actor_from_class(unreal.SceneCapture2D, ORIGIN)
cap = cap_actor.capture_component2d
rt = unreal.RenderingLibrary.create_render_target2d(world, SIZE, SIZE, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
cap.set_editor_property("texture_target", rt)
cap.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
cap.set_editor_property("primitive_render_mode", unreal.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST)
cap.show_only_actor_components(item_actor, False)
cap.show_only_actor_components(bg_actor, False)
cap.set_editor_property("capture_every_frame", False)
cap.set_editor_property("capture_on_movement", False)
cap.set_editor_property("fov_angle", 28.0)
flags = []
for name, on in (("Fog", False), ("VolumetricFog", False), ("Atmosphere", False), ("Cloud", False), ("Bloom", False),
                 ("MotionBlur", False), ("EyeAdaptation", False), ("LensFlares", False), ("Vignette", False), ("AmbientOcclusion", True)):
    s = unreal.EngineShowFlagsSetting(); s.set_editor_property("show_flag_name", name); s.set_editor_property("enabled", on); flags.append(s)
cap.set_editor_property("show_flag_settings", flags)
pp = cap.get_editor_property("post_process_settings")
pp.set_editor_property("override_auto_exposure_method", True)
pp.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL)
pp.set_editor_property("override_auto_exposure_bias", True)
pp.set_editor_property("auto_exposure_bias", float(os.environ.get("SH_ICON_EV", "11.0")))
pp.set_editor_property("override_dynamic_global_illumination_method", True)
pp.set_editor_property("dynamic_global_illumination_method", unreal.DynamicGlobalIlluminationMethod.NONE)
pp.set_editor_property("override_reflection_method", True)
pp.set_editor_property("reflection_method", unreal.ReflectionMethod.NONE)
cap.set_editor_property("post_process_settings", pp)

LIN = [((i / 255.0) ** 2.2) for i in range(256)]
def enc(x):
    return max(0, min(255, int(round((max(x, 0.0) ** (1 / 2.2)) * 255))))
def pixels():
    return [(c.r, c.g, c.b) for c in unreal.RenderingLibrary.read_render_target(world, rt)]
def write_png(path, w, h, rgba):
    raw = b"".join(bytes(1) + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(bytes([137, 80, 78, 71, 13, 10, 26, 10]) + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
def combine(item, blk, wht):
    # The level's post process (exposure, contrast) also reaches the capture, so the backdrops do not come out as pure
    # black and white. Measure them in the corners and solve against the real values.
    corners = [0, SIZE - 1, SIZE * (SIZE - 1), SIZE * SIZE - 1]
    B0 = [sum(LIN[blk[c][k]] for c in corners) / 4 for k in range(3)]
    W0 = [sum(LIN[wht[c][k]] for c in corners) / 4 for k in range(3)]
    span = max(sum(W0[k] - B0[k] for k in range(3)) / 3.0, 0.05)
    out = bytearray(SIZE * SIZE * 4)
    for i, (b, w) in enumerate(zip(blk, wht)):
        bl = (LIN[b[0]], LIN[b[1]], LIN[b[2]]); wl = (LIN[w[0]], LIN[w[1]], LIN[w[2]])
        a = 1.0 - ((wl[0] - bl[0]) + (wl[1] - bl[1]) + (wl[2] - bl[2])) / 3.0 / span
        a = 0.0 if a < 0.03 else min(a, 1.0)
        j = i * 4
        if a > 0:
            for k in range(3):
                out[j + k] = enc((bl[k] - (1.0 - a) * B0[k]) / a)
        out[j + 3] = int(round(a * 255))
    path = os.path.join(OUT, f"T_Icon_{item}.png")
    write_png(path, SIZE, SIZE, out)
    return path
done_pngs = []
def import_icons():
    tasks = []
    for path in done_pngs:
        t = unreal.AssetImportTask(); t.filename = path; t.destination_path = DEST
        t.replace_existing = True; t.automated = True; t.save = False
        tasks.append(t)
    at.import_asset_tasks(tasks)
    for path in done_pngs:
        name = os.path.splitext(os.path.basename(path))[0]
        tex = unreal.load_asset(f"{DEST}/{name}")
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        tex.set_editor_property("srgb", True)
        eal.save_asset(tex.get_path_name(), only_if_is_dirty=False)
    C.log("ICONS", "imported", len(done_pngs))
cap.set_editor_property("post_process_blend_weight", 1.0)

VIEW = unreal.Vector(-0.62, -0.52, 0.58)  # from front-left-above
VIEW = VIEW * (1.0 / VIEW.length())
st = {"i": 0, "phase": 0, "wait": 120}  # let shaders, Nanite and textures of the first item get ready

def frame(sm):
    item_actor.static_mesh_component.set_static_mesh(sm)
    # lay long things down and turn their broad side to the camera
    item_actor.set_actor_location_and_rotation(ORIGIN, unreal.Rotator(roll=0, pitch=0, yaw=0), False, True)
    _, e0 = item_actor.get_actor_bounds(False)
    pitch = -90.0 if e0.z > 1.3 * max(e0.x, e0.y) else 0.0
    long_x = (e0.z if pitch else e0.x) >= e0.y
    yaw = -50.0 if long_x else -140.0
    item_actor.set_actor_location_and_rotation(ORIGIN, unreal.Rotator(roll=0, pitch=pitch, yaw=yaw), False, True)
    o, e = item_actor.get_actor_bounds(False)
    r = max(e.length(), 1.0)
    ext = sorted([e0.x, e0.y, e0.z], reverse=True)
    slim = ext[0] > 2.5 * ext[1]   # spears, sticks, rods: show them on the diagonal
    dist = r / math.tan(math.radians(28.0 / 2)) * (1.0 if slim else float(os.environ.get("SH_ICON_FIT", "0.86")))
    cam = o + VIEW * dist
    for lt, off, k in lights:
        lt.set_actor_location(o + off * dist, False, True)
        lc = lt.get_component_by_class(unreal.PointLightComponent)
        lc.set_intensity(k * FILL)
        lc.set_attenuation_radius(dist * 5)
    look = unreal.MathLibrary.find_look_at_rotation(cam, o)
    if slim:
        look = unreal.Rotator(roll=-38.0, pitch=look.pitch, yaw=look.yaw)
    cap_actor.set_actor_location_and_rotation(cam, look, False, True)
    back = o - VIEW * (r * 3 + 50)
    bg_actor.set_actor_location_and_rotation(back, unreal.MathLibrary.find_look_at_rotation(back, cam).combine if False else unreal.MathLibrary.make_rot_from_z(VIEW), False, True)
    s = dist * 0.03 + r * 0.2
    bg_actor.set_actor_scale3d(unreal.Vector(s, s, 1))

def tick(dt):
    if st["wait"] > 0:
        st["wait"] -= 1; return
    i = st["i"]
    if i >= len(items):
        if st.get("finished"):
            return
        st["finished"] = True
        for a in [item_actor, bg_actor, cap_actor] + [l[0] for l in lights]:
            sub.destroy_actor(a)
        import_icons()
        C.log("ICONS", "done", len(items))
        unreal.unregister_slate_post_tick_callback(st["cb"]); C.quit_soon()
        unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR"); return
    item = items[i]
    if st["phase"] == 0:
        sm = mesh_for(item)
        if not sm:
            C.log("ICONS", "no mesh", item); st["i"] += 1; return
        frame(sm)
        bg_mid.set_vector_parameter_value("Color", unreal.LinearColor(0, 0, 0, 1))
        st["phase"] = 1; st["wait"] = 30
    elif st["phase"] == 1:
        cap.capture_scene()
        st["phase"] = 2; st["wait"] = 2
    elif st["phase"] == 2:
        st["blk"] = pixels()
        bg_mid.set_vector_parameter_value("Color", unreal.LinearColor(1, 1, 1, 1))
        st["phase"] = 3; st["wait"] = 3
    elif st["phase"] == 3:
        cap.capture_scene()
        st["phase"] = 4; st["wait"] = 2
    elif st["phase"] == 4:
        wht = pixels()
        done_pngs.append(combine(item, st["blk"], wht))
        st["phase"] = 0; st["i"] += 1

st["cb"] = unreal.register_slate_post_tick_callback(tick)
