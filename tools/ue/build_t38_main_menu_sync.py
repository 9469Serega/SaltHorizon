"""T38: Rebuild L_MainMenu from upgraded L_IslandSlice (T24 palms/rocks + T34 archipelago + T37 sand ripples) with sunset lighting & beach campfire."""
import unreal

eal = unreal.EditorAssetLibrary
lvl_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

src = "/Game/SaltHorizon/Maps/L_IslandSlice"
dst = "/Game/SaltHorizon/Maps/L_MainMenu"
if not eal.does_asset_exist(dst):
    eal.duplicate_asset(src, dst)
lvl_sub.load_level(dst)

# Scenic golden-hour sunset viewpoint framing rippled sand beach, T24 palms, basalt boulder, Volcano Island & Palm Atoll!
cam_loc = unreal.Vector(4360.0, 5080.0, 285.0)
cam_rot = unreal.MathLibrary.find_look_at_rotation(cam_loc, unreal.Vector(-72000.0, 96000.0, 3200.0))

has_cam = False
for a in list(actor_sub.get_all_level_actors()):
    lbl = a.get_actor_label()
    if lbl in ("DayNightSequencer", "SHDebrisSpawner", "MenuCampfire"):
        actor_sub.destroy_actor(a)
    elif lbl == "MenuCamera":
        has_cam = True
        a.set_actor_location(cam_loc, False, False)
        a.set_actor_rotation(cam_rot, False)
    elif lbl in ("SunLight_Day", "SunLight"):
        a.set_actor_rotation(unreal.Rotator(pitch=-6.8, yaw=-116.0, roll=0.0), False)
        a.light_component.set_editor_property("intensity", 5.6)
        a.light_component.set_editor_property("light_color", unreal.Color(r=255, g=196, b=132, a=255))
    elif lbl == "ExponentialHeightFog":
        a.component.set_editor_property("fog_density", 0.0024)
    elif lbl == "PlayerStart":
        a.set_actor_location(cam_loc, False, False)
        a.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=cam_rot.yaw, roll=0.0), False)

if not has_cam:
    cam = actor_sub.spawn_actor_from_class(unreal.CameraActor, cam_loc, cam_rot)
    cam.set_actor_label("MenuCamera")
    cam.set_folder_path("Menu")

saved = lvl_sub.save_current_level()
print(f"REBUILT & SAVED L_MainMenu (T38 archipelago + T24 palms + T37 sand ripples)={saved}")
