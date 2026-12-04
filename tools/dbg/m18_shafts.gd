extends SceneTree
## M18 shafts debug: boots the main scene, puts a camera under water and prints the state of the light shafts.
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_shafts.gd -- --single --seed=1337 --out=DIR
var main: Node
var out := "/tmp/m18_shafts"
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
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if started: return false
	if w == null or w.local_player == null or main.get("hud") == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _run(w) -> void:
	w.local_player.process_mode = Node.PROCESS_MODE_DISABLED
	main.get("hud").visible = false
	hold = (0.47 - 0.3) * w.DAY_LENGTH + w.DAY_LENGTH * 2.0
	w.storm_override = 0.0
	var cam := Camera3D.new(); cam.fov = 70.0; cam.far = 1500.0
	w.add_child(cam); cam.current = true
	var isl = w.islands[0]
	var e: Vector3 = isl.position + Vector3(isl.radius * 1.6, -5.0, 0)
	for i in 30:
		cam.global_position = e; cam.look_at(e + Vector3(-1, 0.25, 0.3))
		await process_frame
	var mm: MultiMesh = w._shafts.multimesh
	var lit := 0
	for i in mm.instance_count:
		if mm.get_instance_transform(i).basis.x.length() > 0.01: lit += 1
	print("SHAFTS visible=%s lit=%d alpha=%.3f boost=%s pos=%s sun=%.2f" % [w._shafts.visible, lit, w._shaft_mat.albedo_color.a, str(w.get("m18_shaft_boost")), w._shafts.global_position, w.sun.light_energy])
	get_root().get_texture().get_image().save_png(out + "/s0.png")
	if "m18_shaft_boost" in w: w.m18_shaft_boost = 5.0
	for i in 5: await process_frame
	print("SHAFTS boosted alpha=%.3f" % w._shaft_mat.albedo_color.a)
	get_root().get_texture().get_image().save_png(out + "/s1.png")
	w._shaft_mat.proximity_fade_enabled = false
	for i in 5: await process_frame
	get_root().get_texture().get_image().save_png(out + "/s2_noprox.png")
	var red := StandardMaterial3D.new(); red.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; red.albedo_color = Color(1, 0, 0)
	red.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y; red.billboard_keep_scale = true; red.cull_mode = BaseMaterial3D.CULL_DISABLED
	w._shafts.multimesh.mesh.material = red
	for i in 5: await process_frame
	get_root().get_texture().get_image().save_png(out + "/s3_red.png")
	print("SHAFTS done")
	quit()
