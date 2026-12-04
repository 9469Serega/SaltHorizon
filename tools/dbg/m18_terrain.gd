extends SceneTree
## M18 terrain / map / visual-nit renders: rock cliffs on a rocky island and a volcanic peak (far and close), the
## beach sand and the grass behind it, the map (M) with every island and wreck discovered, underwater light shafts
## next to the island wall and inside / outside a sea cave, and the shore foam round mangrove roots, rocks and an
## animal standing in shallow water. Boots the real main scene (single player) with a free camera, so it also runs
## on the v17 copy for "before" shots from the same spots:
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_terrain.gd -- --single --seed=1337 --out=DIR [--only=a,b]
##   ... godot --path /tmp/claude-0/v17pkg --resolution 1280x720 -s /home/user/salt_horizon/tools/dbg/m18_terrain.gd -- --single --seed=1337 --out=DIR
var main: Node
var out := "/tmp/m18_terrain"
var only := []
var t := 0.0
var started := false
var hold := -1.0
var game: Node
var cam: Camera3D
var oceandbg := 0.0

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
		if a.begins_with("--oceandbg="): oceandbg = float(a.substr(11))
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if started: return false
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or t < 6.0: return false
	started = true
	if oceandbg > 0.0: w.ocean_mat.set_shader_parameter("debug_mode", oceandbg)
	_run(w, hud)
	return false

func _want(name: String) -> bool:
	return only.is_empty() or name in only

func _shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M18TERR shot ", name)

func _frames(n: int) -> void:
	for i in n: await process_frame

func _look(eye: Vector3, at: Vector3, n := 30) -> void:
	for i in n:
		cam.global_position = eye
		if eye.distance_to(at) > 0.01: cam.look_at(at)
		await process_frame

func _isl(w, biome: String):
	for isl in w.islands:
		if isl.biome == biome and isl.idx > 0: return isl
	return null

## The steepest high point on an island (rock weight in the terrain mesh), sampled on a 3 m grid.
func _steep(w, isl, hmin: float) -> Vector3:
	var best := Vector3.ZERO; var bs := -1.0
	var r: float = isl.radius
	var x := -r
	while x <= r:
		var z := -r
		while z <= r:
			var h: float = isl.height_local(x, z)
			if h > hmin:
				var gx: float = isl.height_local(x + 1.5, z) - isl.height_local(x - 1.5, z)
				var gz: float = isl.height_local(x, z + 1.5) - isl.height_local(x, z - 1.5)
				var s := Vector2(gx, gz).length() / 3.0
				if s > bs: bs = s; best = isl.position + Vector3(x, h, z)
			z += 3.0
		x += 3.0
	print("M18TERR steep %s slope %.2f at %s" % [isl.biome, bs, best])
	return best

## Eye point dist metres out from p (away from the island centre), standing on the ground or floating at 1.7 m
## above the waves.
func _eye_out(w, isl, p: Vector3, dist: float, up := 1.7) -> Vector3:
	var d: Vector3 = p - isl.position; d.y = 0.0; d = d.normalized()
	var e := p + d * dist
	e.y = maxf(w.terrain_height(e.x, e.z), 0.0) + up
	return e

func _run(w, hud) -> void:
	game = get_root().get_node("Game")
	var pl: Node = w.local_player
	pl.process_mode = Node.PROCESS_MODE_DISABLED
	hold = (0.47 - 0.3) * w.DAY_LENGTH + w.DAY_LENGTH * 2.0   # late morning, sun high
	w.storm_override = 0.0
	hud.visible = false
	cam = Camera3D.new(); cam.fov = 70.0; cam.far = 1500.0; cam.near = 0.05
	w.add_child(cam); cam.current = true
	await _frames(20)
	# ---------------- rock
	var rk = _isl(w, "rocky")
	if rk and _want("rock_rocky"):
		var p := _steep(w, rk, 3.0)
		await _look(_eye_out(w, rk, p, 16.0, 1.7), p + Vector3(0, 1.0, 0), 40)
		_shot("rock_rocky")
	if rk and _want("rock_close"):
		var p := _steep(w, rk, 3.0)
		await _look(_eye_out(w, rk, p, 5.0, 1.6), p, 40)
		_shot("rock_close")
	var vo = _isl(w, "volcanic")
	if vo and _want("rock_volc"):
		var top: Vector3 = vo.position + Vector3(0, vo.height_local(0, 0), 0)
		var side: Vector3 = vo.position + Vector3(vo.radius * 0.75, 0, vo.radius * 0.2)
		side.y = maxf(w.terrain_height(side.x, side.z), 0.0) + 1.7
		await _look(side, top + Vector3(0, 2.0, 0), 40)
		_shot("rock_volc")
	if vo and _want("rock_volc_far"):
		var top: Vector3 = vo.position + Vector3(0, vo.height_local(0, 0), 0)
		var e: Vector3 = vo.position + Vector3(vo.radius * 1.9, 2.5, vo.radius * 0.6)
		await _look(e, top * Vector3(1, 0.5, 1), 40)
		_shot("rock_volc_far")
	if vo and _want("rock_crater"):
		# on the crater rim, looking across the crater at the steep rock walls on the far side
		print("M18TERR volcanic island %d r %.0f peak %.1f top %.1f" % [vo.idx, vo.radius, vo.peak, vo.height_local(0, 0)])
		var best := Vector3.ZERO; var bh := -100.0
		for k in 36:
			var a := k * TAU / 36.0
			for f in [0.1, 0.13, 0.16, 0.19, 0.22, 0.26]:
				var q: Vector3 = Vector3(cos(a), 0, sin(a)) * vo.radius * f
				var h: float = vo.height_local(q.x, q.z)
				if h > bh: bh = h; best = q
		var rim: Vector3 = vo.position + best + Vector3(0, bh + 1.7, 0)
		var across: Vector3 = vo.position - best * 0.9
		across.y = vo.height_local(-best.x * 0.9, -best.z * 0.9) - 3.0
		await _look(rim, across, 40)
		_shot("rock_crater")
	if _want("rock_cliff"):
		# the steepest high slope of all islands, from 9 m away
		var bi = null; var bp := Vector3.ZERO; var bs := -1.0
		for isl in w.islands:
			var r: float = isl.radius
			var x := -r
			while x <= r:
				var z := -r
				while z <= r:
					var h: float = isl.height_local(x, z)
					if h > 2.0:
						var gx: float = isl.height_local(x + 1.0, z) - isl.height_local(x - 1.0, z)
						var gz: float = isl.height_local(x, z + 1.0) - isl.height_local(x, z - 1.0)
						var sl := Vector2(gx, gz).length() / 2.0
						if sl > bs: bs = sl; bi = isl; bp = isl.position + Vector3(x, h, z)
					z += 2.5
				x += 2.5
		print("M18TERR steepest slope %.2f on %s at %s" % [bs, bi.biome if bi else "-", bp])
		if bi:
			var gxw: float = bi.height_local(bp.x - bi.position.x + 1.0, bp.z - bi.position.z) - bi.height_local(bp.x - bi.position.x - 1.0, bp.z - bi.position.z)
			var gzw: float = bi.height_local(bp.x - bi.position.x, bp.z - bi.position.z + 1.0) - bi.height_local(bp.x - bi.position.x, bp.z - bi.position.z - 1.0)
			var down := -Vector3(gxw, 0, gzw).normalized()
			var e := bp + down * 9.0
			e.y = maxf(w.terrain_height(e.x, e.z), 0.0) + 1.7
			await _look(e, bp + Vector3(0, 0.5, 0), 40)
			_shot("rock_cliff")
	# ---------------- sand and grass on a beach island
	var be = _isl(w, "beach")
	if be == null: be = w.islands[0]
	if _want("sand"):
		var bp: Vector3 = be.position + be.beach_points[0]
		var d: Vector3 = be.position - bp; d.y = 0; d = d.normalized()
		var e := bp + Vector3(0, 1.7, 0)
		var side := d.cross(Vector3.UP)
		await _look(e, bp + side * 6.0 + Vector3(0, -0.5, 0) + d * 1.0, 40)
		_shot("sand")
	if _want("grass"):
		var mid: Vector3 = be.position + be.beach_points[0] * 0.55
		mid.y = w.terrain_height(mid.x, mid.z) + 1.7
		var dc: Vector3 = be.position - mid; dc.y = 0; dc = dc.normalized()
		await _look(mid, mid + dc * 8.0 + Vector3(0, -1.9, 0), 40)
		_shot("grass")
	# ---------------- map
	if _want("map"):
		for isl in w.islands: pl.discovered[str(isl.idx)] = true
		for wi in w.wrecks.size(): pl.discovered["w%d" % wi] = true
		hud.visible = true
		hud.toggle_map()
		await _frames(10)
		_shot("map")
		hud.toggle_map()
		hud.visible = false
		await _frames(3)
	# ---------------- underwater light shafts (made much brighter than in the game so they show clearly)
	if "m18_shaft_boost" in w: w.m18_shaft_boost = 5.0
	else:
		var bm: StandardMaterial3D = w._shaft_mat.duplicate()
		bm.albedo_color.a = 0.8
		w._shafts.multimesh.mesh.material = bm
	if _want("shafts_cave_bug") or _want("shafts_ground_bug"):
		# replay the v17 shaft placement (hashed per 7 m cell) to find a shaft column through a cave and one that runs
		# into the island slope, and look at them
		var cave_col := Vector3.ZERO; var cave_node: Node3D = null
		var ground_col := Vector3.ZERO; var gpen := 0.0
		var cab: AABB = game.model_mesh("sea_cave").get_aabb()
		for cv in w.caves:
			var cn: Node3D = cv["node"]
			var cc := Vector2i(floori(cn.global_position.x / 7.0), floori(cn.global_position.z / 7.0))
			for dx in range(-3, 4):
				for dz in range(-3, 4):
					var rr := RandomNumberGenerator.new(); rr.seed = hash(Vector2i(cc.x + dx, cc.y + dz))
					var on := rr.randf() < 0.55
					var sw := rr.randf_range(0.8, 2.6); var sh := rr.randf_range(14.0, 24.0)
					var x := (cc.x + dx) * 7.0 + rr.randf() * 7.0; var z := (cc.y + dz) * 7.0 + rr.randf() * 7.0
					if not on: continue
					var lc: Vector3 = cn.to_local(Vector3(x, cn.global_position.y + 2.0, z))
					if cave_node == null and absf(lc.x) < cab.end.x - 1.5 and lc.z > cab.position.z + 2.0 and lc.z < cab.end.z - 1.5 and 0.3 - sh < cn.global_position.y + 1.0:
						cave_node = cn; cave_col = Vector3(x, 0, z)
		for isl in w.islands:
			for k in 72:
				var a := k * TAU / 72.0
				var q: Vector3 = isl.position + Vector3(cos(a), 0, sin(a)) * isl.radius * 1.3
				var c2 := Vector2i(floori(q.x / 7.0), floori(q.z / 7.0))
				var rr := RandomNumberGenerator.new(); rr.seed = hash(c2)
				var on := rr.randf() < 0.55
				var sw := rr.randf_range(0.8, 2.6); var sh := rr.randf_range(14.0, 24.0)
				var x := c2.x * 7.0 + rr.randf() * 7.0; var z := c2.y * 7.0 + rr.randf() * 7.0
				var gh: float = w.terrain_height(x, z)
				if on and gh < -4.0 and gh > -12.0 and (gh - (0.3 - sh)) > gpen: gpen = gh - (0.3 - sh); ground_col = Vector3(x, gh, z)
		print("M18TERR shaft through cave %s at %s, into the ground by %.1f m at %s" % [cave_node, cave_col, gpen, ground_col])
		if cave_node and _want("shafts_cave_bug"):
			var lc: Vector3 = cave_node.to_local(Vector3(cave_col.x, cave_node.global_position.y, cave_col.z))
			var eye: Vector3 = cave_node.to_global(Vector3(-lc.x * 0.3, 2.0, clampf(lc.z - 4.0, cab.position.z + 1.5, cab.end.z - 1.5)))
			await _look(eye, Vector3(cave_col.x, cave_node.global_position.y + 2.5, cave_col.z), 50)
			_shot("shafts_cave_bug")
		if gpen > 0.0 and _want("shafts_ground_bug"):
			var isl_c: Vector3 = Vector3.ZERO
			var bd := 1e9
			for isl in w.islands:
				var dd: float = Vector2(isl.position.x - ground_col.x, isl.position.z - ground_col.z).length()
				if dd < bd: bd = dd; isl_c = isl.position
			var outv: Vector3 = ground_col - isl_c; outv.y = 0; outv = outv.normalized()
			var side := outv.cross(Vector3.UP)
			var eye := ground_col + outv * 4.0 + side * 9.0
			eye.y = maxf(w.terrain_height(eye.x, eye.z) + 2.0, ground_col.y + 1.5)
			await _look(eye, ground_col + Vector3(0, 1.0, 0), 50)
			_shot("shafts_ground_bug")
	if _want("shafts_reef"):
		var isl = be
		var bp: Vector3 = isl.position + isl.beach_points[0]
		var d: Vector3 = isl.position - bp; d.y = 0; d = d.normalized()
		var e: Vector3 = bp - d * 26.0
		e.y = maxf(w.terrain_height(e.x, e.z) + 2.5, -9.0)
		await _look(e, bp - d * 6.0 + Vector3(0, -3.0, 0), 50)
		_shot("shafts_reef")
	if _want("shafts_wall"):
		var isl = rk if rk else w.islands[0]
		var a := 0.6
		var e: Vector3 = isl.position + Vector3(cos(a), 0, sin(a)) * isl.radius * 1.55
		e.y = -4.0
		await _look(e, isl.position + Vector3(0, -6.0, 0), 50)
		_shot("shafts_wall")
	if w.caves.size() > 0:
		var c: Node3D = w.caves[0]["node"]
		if _want("shafts_cave_in"):
			await _look(c.to_global(Vector3(0.0, 2.0, 2.5)), c.to_global(Vector3(0.0, 2.5, -10.0)), 50)
			_shot("shafts_cave_in")
		if _want("shafts_cave_up"):
			await _look(c.to_global(Vector3(0.0, 1.6, 1.0)), c.to_global(Vector3(0.0, 8.0, -2.0)), 50)
			_shot("shafts_cave_up")
		if _want("shafts_cave_out"):
			await _look(c.to_global(Vector3(3.0, 3.0, -16.0)), c.to_global(Vector3(0.0, 2.0, 0.0)), 50)
			_shot("shafts_cave_out")
	# ---------------- shore foam round vertical things in shallow water
	var mg = _isl(w, "mangrove")
	if mg and _want("foam_mangrove"):
		var best: Vector3 = Vector3.ZERO; var bd := 1e9
		for rid in mg.resources:
			var r: Dictionary = mg.resources[rid]
			if r["kind"] != "mangrove": continue
			var p: Vector3 = mg.position + r["pos"]
			if p.y < -0.6 and p.y > -1.2 and absf(p.y + 0.8) < bd: bd = absf(p.y + 0.8); best = p
		if best != Vector3.ZERO:
			await _look(_eye_out(w, mg, best, 7.0, 1.6) + Vector3(0, 0.2, 0), best + Vector3(0, 0.3, 0), 50)
			_shot("foam_mangrove")
	if _want("foam_props"):
		# a rock, a palm trunk and a boar model put in 0.3-0.6 m of water off the beach
		var bp: Vector3 = be.position + be.beach_points[0]
		var d: Vector3 = be.position - bp; d.y = 0; d = d.normalized()
		var p0 := bp
		for k in 40:
			if w.terrain_height(p0.x, p0.z) < -0.45: break
			p0 -= d * 0.5
		var side := d.cross(Vector3.UP)
		var props := []
		for k in 3:
			var q := p0 + side * (k - 1) * 2.6 - d * (0.3 * k)
			q.y = w.terrain_height(q.x, q.z)
			var mi: Node3D
			if k == 1: mi = game.model_scene("boar").instantiate()
			else:
				mi = MeshInstance3D.new()
				(mi as MeshInstance3D).mesh = game.model_mesh(["rock1", "boar", "palm0"][k])
			w.add_child(mi); mi.global_position = q
			mi.rotation.y = k * 1.3
			if k == 2: mi.scale = Vector3.ONE * 0.6
			props.append(mi)
		var e := p0 - d * 6.0 + Vector3(0, 1.6, 0)
		e.y = 1.6
		await _look(e, p0 + Vector3(0, 0.2, 0), 50)
		_shot("foam_props")
		await _look(p0 + d * 3.5 + side * 1.5 + Vector3(0, 1.7, 0), p0 + Vector3(0, 0.0, 0), 40)
		_shot("foam_props_land")
		for mi in props: mi.queue_free()
	if _want("beach_wide"):
		var bp: Vector3 = be.position + be.beach_points[0]
		var d: Vector3 = be.position - bp; d.y = 0; d = d.normalized()
		var side := d.cross(Vector3.UP)
		await _look(bp + d * 2.0 + Vector3(0, 1.7, 0), bp + side * 20.0 - d * 3.0, 40)
		_shot("beach_wide")
	print("M18TERR done")
	quit()
