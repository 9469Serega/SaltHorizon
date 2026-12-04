extends SceneTree
## M19 reef renders (before/after): reef under water at noon, a seagrass meadow, a distant island seen from the sea
## surface (turquoise halo), the raft from below and the half-sunk raft logs from a low viewpoint. Works with the
## v18 game too (only generic fields are touched), so the same shots can be taken of both versions.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . --resolution 1600x900 -s tools/dbg/m19_reef.gd -- --single --seed=1337 --out=DIR [--only=a,b] [--pre=before_]
var main: Node
var out := "/tmp/m19_reef"
var pre := ""
var only := []
var t := 0.0
var started := false
var hold := -1.0
var game: Node
var cam: Camera3D

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--pre="): pre = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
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

func _physics_process(_dt: float) -> bool:
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	return false

func _want(n: String) -> bool:
	return only.is_empty() or n in only

func _shot(n: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s%s.png" % [out, pre, n])
	print("M19REEF shot ", pre, n)

func _frames(n: int) -> void:
	for i in n: await process_frame

func _place(pos: Vector3, look: Vector3, n := 25) -> void:
	for i in n:
		cam.global_position = pos
		cam.look_at(look)
		await process_frame

## A point on the island's slope at about depth -d along the ray from its centre at angle a.
func _at_depth(isl, a: float, d: float) -> Vector3:
	var dir := Vector3(cos(a), 0, sin(a))
	var best := Vector3.ZERO
	var r: float = isl.radius * 0.6
	while r < isl.extent():
		var p: Vector3 = isl.position + dir * r
		var h: float = isl.height_world(p.x, p.z)
		if h <= -d:
			best = Vector3(p.x, h, p.z); break
		r += 0.5
	return best

func _run(w) -> void:
	var p = w.local_player
	p.process_mode = Node.PROCESS_MODE_DISABLED
	main.get("hud").visible = false
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile"]: c.set("attack_cd", 999.0)
	hold = (2.0 + 0.5 - 0.3) * w.DAY_LENGTH   # noon, day 2
	cam = Camera3D.new(); cam.fov = 75.0; cam.far = 3000.0; cam.near = 0.05
	w.add_child(cam); cam.current = true
	var isl = w.islands[0]
	for i in w.islands:
		if i.biome in ["beach", "jungle"] and i.idx > 0: isl = i; break
	print("M19REEF island ", isl.idx, " ", isl.biome, " r ", isl.radius)
	if _want("reef_noon"):
		var a := 0.6
		var s := _at_depth(isl, a, 6.0)
		var tang := Vector3(-sin(a), 0, cos(a))
		var e := s + Vector3(0, 3.6, 0) - Vector3(cos(a), 0, sin(a)) * 1.0
		await _place(e, e + tang * 6.0 + Vector3(cos(a), 0, sin(a)) * 1.5 + Vector3(0, -2.2, 0))
		_shot("reef_noon")
	if _want("reef_wide"):
		var a := 2.2
		var s := _at_depth(isl, a, 7.0)
		var e := s + Vector3(cos(a), 0, sin(a)) * 6.0
		e.y = -3.0
		await _place(e, s + Vector3(0, 0.5, 0) - Vector3(cos(a), 0, sin(a)) * 6.0)
		_shot("reef_wide")
	if _want("seagrass"):
		var a := 4.0
		var s := _at_depth(isl, a, 2.2)
		var e := s + Vector3(cos(a), 0, sin(a)) * 3.0
		e.y = -0.7
		await _place(e, s - Vector3(cos(a), 0, sin(a)) * 3.0 + Vector3(0, -1.0, 0))
		_shot("seagrass")
	# M19 only: a coral cluster and a seagrass meadow picked from the built reef (the fixed spots above may be sand)
	var rl = w.get("m19_reef")
	if rl and (_want("garden") or _want("meadow")):
		rl.build_island(isl)
		var ref := _at_depth(isl, 0.6, 6.0)
		var best = null
		for c in isl.m19_clusters:
			if absf(c.w) < 3.5 or c.y < -9.0 or c.y > -2.5: continue
			if best == null or Vector2(c.x - ref.x, c.z - ref.z).length() < Vector2(best.x - ref.x, best.z - ref.z).length(): best = c
		if best and _want("garden"):
			var cc: Vector3 = Vector3(best.x, best.y, best.z)
			var out_dir: Vector3 = (cc - isl.position) * Vector3(1, 0, 1)
			out_dir = out_dir.normalized()
			var side := Vector3(-out_dir.z, 0, out_dir.x)
			var e: Vector3 = cc + side * (absf(best.w) + 4.5) - out_dir * 1.5
			e.y = minf(best.y + 1.6, -1.2)
			await _place(e, cc + Vector3(0, -0.6, 0))
			_shot("garden")
		var bm = null
		for c in isl.m19_meadows:
			if c.w < 4.0: continue
			if bm == null or c.w > bm.w: bm = c
		if bm and _want("meadow"):
			var mc: Vector3 = Vector3(bm.x, bm.y, bm.z)
			var od: Vector3 = ((mc - isl.position) * Vector3(1, 0, 1)).normalized()
			var e: Vector3 = mc + od * (bm.w + 2.0)
			e.y = minf(bm.y + 1.3, -0.6)
			await _place(e, mc + Vector3(0, -0.2, 0) - od * 2.0)
			_shot("meadow")
	if _want("halo"):
		var a := 0.3
		var dir := Vector3(cos(a), 0, sin(a))
		var e: Vector3 = isl.position + dir * (isl.extent() + 120.0)
		e.y = 1.3
		await _place(e, isl.position + Vector3(0, 0, 0) - dir * 0.0 + Vector3(0, -4.0, 0), 30)
		_shot("halo_near")
		e = isl.position + dir * (isl.extent() + 330.0); e.y = 1.3
		await _place(e, isl.position + Vector3(0, -6.0, 0), 30)
		_shot("halo_far")
		if "--dbg" in OS.get_cmdline_user_args():
			w.ocean_mat.set_shader_parameter("debug_mode", 4.0 if w.get("m19_reef") != null else 1.0)
			e = isl.position + dir * (isl.extent() + 120.0); e.y = 1.3
			await _place(e, isl.position + Vector3(0, -4.0, 0), 10)
			_shot("halo_dbg")
			w.ocean_mat.set_shader_parameter("debug_mode", 0.0)
	if _want("shallows"):
		var bp: Vector3 = isl.position + isl.beach_points[0]
		var out_dir: Vector3 = (bp - isl.position); out_dir.y = 0; out_dir = out_dir.normalized()
		var tang := Vector3(-out_dir.z, 0, out_dir.x)
		var e := bp + out_dir * 7.0; e.y = 1.6
		await _place(e, e + tang * 10.0 - out_dir * 3.0 + Vector3(0, -2.2, 0))
		_shot("shallows")
		e = bp + out_dir * 2.0; e.y = 2.0
		await _place(e, e + out_dir * 10.0 + Vector3(0, -2.5, 0))
		_shot("shallows_out")
	var raft = w.structures.values()[0]
	var rp: Vector3 = raft.global_position
	if _want("raft_under"):
		var e := rp + Vector3(3.5, -1.4, 2.0)
		await _place(e, rp + Vector3(0, -0.1, 0))
		_shot("raft_under")
		e = rp + Vector3(5.0, -2.2, 1.0)
		await _place(e, rp + Vector3(0, -0.3, 0))
		_shot("raft_under_up")
	if _want("raft_low"):
		var e := rp + Vector3(8.0, 0.0, 5.0); e.y = Waves.height(e.x, e.z, hold) + 0.45
		await _place(e, rp + Vector3(0, 0.0, 0))
		_shot("raft_low")
		e = rp + Vector3(-6.0, 0.0, 7.0); e.y = Waves.height(e.x, e.z, hold) + 0.6
		await _place(e, rp + Vector3(0, -0.1, 0))
		_shot("raft_low2")
		if "--dbg" in OS.get_cmdline_user_args():
			w.ocean_mat.set_shader_parameter("foam_color", Color(1, 0, 0))
			var fc = w.ocean_mat.get_shader_parameter("foam_color")
			for i in 4:
				w.ocean_mat.set_shader_parameter("foam_color", Color(1, 0, 0))
				await process_frame
			_shot("raft_low2_foamred")
			w.ocean_mat.set_shader_parameter("trans_gain", 0.0)
			for i in 4:
				w.ocean_mat.set_shader_parameter("foam_color", Color(1, 0, 0))
				await process_frame
			_shot("raft_low2_notrans")
			w.ocean_mat.set_shader_parameter("trans_gain", 1.0)
	print("M19REEF done")
	quit()
