extends SceneTree
## M18 verification: the starting raft seen from the side at the water line, the sea normal and in debug colours
## (debug_mode 1: any sea drawn over the logs shows green). Runs on v17 too (before / after).
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_waterline.gd -- --single --seed=1337 --out=DIR
var main: Node
var out := "/tmp/m18_waterline"
var t := 0.0
var started := false
var hold := -1.0
var game: Node

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if started: return false
	var w = main.get("world")
	if w == null or w.local_player == null or main.get("hud") == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _run(w) -> void:
	w.storm_override = 0.0
	hold = (2.0 + 0.5 - 0.3) * 1200.0
	var raft: Node3D = w.structures.values()[0]
	var cam := Camera3D.new(); cam.fov = 50.0; cam.far = 3000.0
	w.add_child(cam)
	for dbg in [0.0, 1.0]:
		w.ocean_mat.set_shader_parameter("debug_mode", dbg)
		for f in 15:
			if raft.has_method("_apply_transform"): raft._apply_transform(0.0)
			cam.global_position = raft.to_global(Vector3(-5.0, 0.0, 1.0))
			cam.global_position.y = 0.35
			cam.look_at(raft.to_global(Vector3(0.0, 0.0, 1.0)))
			cam.current = true
			await process_frame
		get_root().get_texture().get_image().save_png("%s/raft_waterline_dbg%d.png" % [out, int(dbg)])
		print("WATERLINE shot ", dbg)
	quit()
