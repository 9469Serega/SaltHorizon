import unreal
L = lambda *a: unreal.log_warning("DN " + " ".join(str(x) for x in a))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/SaltHorizon/Maps/L_IslandSlice")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if isinstance(a, unreal.LevelSequenceActor):
        seq = a.get_sequence()
        ps = a.get_editor_property("playback_settings")
        L(a.get_actor_label(), seq.get_path_name() if seq else None, "autoplay", ps.get_editor_property("auto_play"), "loop", ps.get_editor_property("loop_count"))
        if seq:
            L("range", seq.get_playback_start(), seq.get_playback_end(), "fps", seq.get_display_rate())
            for b in seq.get_bindings():
                for t in b.get_tracks():
                    L("  bind", b.get_display_name(), t.get_class().get_name(), t.get_display_name())
unreal.SystemLibrary.quit_editor()
