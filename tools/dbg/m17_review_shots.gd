extends SceneTree
## M17 review: the build menu on a short (720 px) window, a cave note in the entrance tunnel and the crocodile's
## warning note with its lair behind it. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m17_review_shots.gd -- --single --seed=1337 --out=DIR
var main: Node
var out := "/tmp/m17_review"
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
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or hud.player == null or t < 6.0: return false
	started = true
	_run(w, hud)
	return false

func _shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])

func _run(w, hud) -> void:
	var game := get_root().get_node("Game")
	var pl: Node = w.local_player
	pl.process_mode = Node.PROCESS_MODE_DISABLED
	game.time_offset += w.DAY_LENGTH * 0.12
	w.storm_override = 0.0
	# the build menu
	hud._refresh_build_menu()
	hud._set_menu(hud.build_panel, true)
	for f in 10: await process_frame
	var r: Rect2 = hud.build_panel.get_global_rect()
	print("REVIEW build menu rect %s in viewport %s" % [r, get_root().get_visible_rect().size])
	_shot("build_menu")
	hud._set_menu(hud.build_panel, false)
	hud.visible = false
	var cam := Camera3D.new(); cam.fov = 65.0; cam.far = 1500.0
	w.add_child(cam); cam.current = true
	# a cave note, from the cave mouth side
	for ni in [6, 13, 12]:
		var n: Node3D = w.note_nodes[ni] if ni < w.note_nodes.size() else null
		if n == null: continue
		var p: Vector3 = n.global_position
		var eye: Vector3
		var look: Vector3 = p
		if ni == 12:   # the crocodile note, the lair behind it
			var lair: Dictionary = w._m17_note_lair("crocodile")
			var lp: Vector3 = lair["pos"]
			var d: Vector3 = (lp - p); d.y = 0.0; d = d.normalized()
			eye = p - d * 3.0 + Vector3(0, 1.7, 0)
			look = lp
			print("REVIEW croc note %.1f m from the lair" % p.distance_to(lp))
		else:
			var c: Node3D = null
			for cv in w.caves:
				if (cv["node"] as Node3D).global_position.distance_to(p) < 14.0: c = cv["node"]
			if c == null: continue
			eye = c.to_global(Vector3(0.0, 2.0, -11.5))
			look = p
			print("REVIEW cave note %d local %s" % [ni, c.to_local(p)])
		for f in 30:
			cam.global_position = eye
			cam.look_at(look + Vector3(0, 0.2, 0))
			await process_frame
		_shot("note_%d" % ni)
	print("REVIEW shots done")
	quit()
