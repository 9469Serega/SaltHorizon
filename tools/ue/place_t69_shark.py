"""T69: place one hammerhead in deep water off L_IslandSlice (east, past the reef). Run on the open map; saves."""
import unreal
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if isinstance(a, unreal.SHSharkActor):
        eas.destroy_actor(a)
s = eas.spawn_actor_from_class(unreal.SHSharkActor, unreal.Vector(14000, 6000, -500), unreal.Rotator(0, 0, 200))
s.set_actor_label("Shark_Hammerhead_01")
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.log_warning("T69PLACE ok %s" % s.get_actor_location())
unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
