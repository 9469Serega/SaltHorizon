extends SceneTree
## M17 verification: the apex animals where the game puts them. Boots the real main scene (single player,
## the user args go on to main.gd), moves the clock to midday, parks the (frozen, unattended) local player and
## hides the HUD, then frames the first lair of each kind with a free camera (crocodile on its mud bank from the
## water, grouper in its sea cave, octopus on the reef floor) plus a wide view. The world keeps running.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/m17_lairs.gd -- --single --seed=1337 --out=DIR
var main: Node
var out := "/tmp/m17_lairs"
var t := 0.0
var started := false

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	if started: return false
	var w = main.get("world")
	if w == null or w.local_player == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _run(w) -> void:
	var game := get_root().get_node("Game")
	var pl: Node = w.local_player
	pl.process_mode = Node.PROCESS_MODE_DISABLED   # an unattended player on a raft hit by a time jump ends up as shark food
	var hud = main.get("hud")
	if hud: hud.visible = false
	game.time_offset += w.DAY_LENGTH * 0.12
	w.storm_override = 0.0
	var cam := Camera3D.new(); cam.fov = 65.0; cam.far = 1500.0
	w.add_child(cam); cam.current = true
	var done := {}
	for li in w.apex_lairs.size():
		var lair: Dictionary = w.apex_lairs[li]
		var kind: String = lair["kind"]
		if done.has(kind): continue
		var c: Node3D = null
		for cr in w.creatures.values():
			if cr.kind == kind and cr.island_idx == li: c = cr
		if c == null:
			print("LAIR %s %d: no creature" % [kind, li]); continue
		done[kind] = true
		var p: Vector3 = c.global_position
		var eye: Vector3
		match kind:
			"crocodile":   # from the water, a swimmer's / rafter's eye looking at the bank
				var isl = w.islands[int(lair["isl"])]
				var inl: Vector3 = (isl.position - p); inl.y = 0.0; inl = inl.normalized()
				eye = p - inl * 5.0 + inl.cross(Vector3.UP) * 1.5
				eye.y = maxf(w.terrain_height(eye.x, eye.z), 0.0) + 1.3
			"grouper":     # from the cave mouth, looking in
				var hide: Vector3 = lair.get("hide", p + Vector3(0, 0, 3))
				var outd: Vector3 = (p - hide); outd.y = 0.0; outd = outd.normalized()
				eye = p + outd * 3.2 + Vector3(0, 0.3, 0)
			_:             # octopus: beside it on the reef floor
				eye = p + Vector3(3.2, 1.6, 2.4)
		for f in 40:
			p = c.global_position
			cam.global_position = eye
			cam.look_at(p + Vector3(0, 0.3, 0))
			await process_frame
		var g: float = w.terrain_height(p.x, p.z)
		print("LAIR %s %d at %s mode %s ground %.2f water %.2f cam %s" % [kind, li, p, c.mode, g, load("res://scripts/waves.gd").height(p.x, p.z, game.now()), eye])
		get_root().get_texture().get_image().save_png("%s/lair_%s.png" % [out, kind])
		# a wide look from higher up
		cam.global_position = p + (eye - p).normalized() * 14.0 + Vector3(0, 6.0, 0)
		cam.look_at(p)
		for f in 20: await process_frame
		get_root().get_texture().get_image().save_png("%s/lair_%s_wide.png" % [out, kind])
	print("LAIRS done ", done.keys())
	quit()
