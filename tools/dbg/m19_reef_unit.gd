extends SceneTree
## M19 reef: headless numbers (build time, counts per island vs v18, placement, schools).
##   godot --headless --path . -s tools/dbg/m19_reef_unit.gd -- --single --seed=1337
var main: Node
var t := 0.0
var started := false

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if started: return false
	if w == null or w.local_player == null or t < 3.0: return false
	started = true
	_run(w)
	return false

func _run(w) -> void:
	var rl = w.m19_reef
	print("M19UNIT reef_life ", rl, " bathy ", rl.bathy if rl else null)
	var tot_new := 0
	var tot_old := 0
	var worst := 0.0
	for isl in w.islands:
		var t0 := Time.get_ticks_usec()
		rl.build_island(isl)
		var ms := (Time.get_ticks_usec() - t0) / 1000.0
		worst = maxf(worst, ms)
		tot_new += isl.m19_total(); tot_old += isl.m19_old_count
		print("M19UNIT isl %d %s r=%.0f old=%d new=%d nodes=%d clusters=%d meadows=%d build=%.0fms %s" % [isl.idx, isl.biome, isl.radius, isl.m19_old_count, isl.m19_total(), isl.m19_node_count(), isl.m19_clusters.size(), isl.m19_meadows.size(), ms, str(isl.m19_counts)])
	print("M19UNIT total old %d new %d worst build %.0f ms" % [tot_old, tot_new, worst])
	for isl in w.islands:
		if isl.m19_total() < 15000: continue
		isl.m19_free_reef()
		var g0 := Time.get_ticks_usec()
		var dat: Dictionary = isl.m19_generate()
		var g1 := Time.get_ticks_usec()
		isl.m19_build_reef(dat)
		var g2 := Time.get_ticks_usec()
		print("M19UNIT split isl %d generate %.0f ms (worker) nodes %.0f ms (main)" % [isl.idx, (g1 - g0) / 1000.0, (g2 - g1) / 1000.0])
	# determinism
	var isl0 = w.islands[0]
	var a: Dictionary = isl0.m19_generate()
	var b: Dictionary = isl0.m19_generate()
	var same := true
	for k in a["xf"]:
		if (a["xf"][k] as Array).size() != (b["xf"][k] as Array).size(): same = false
		elif (a["xf"][k] as Array).size() > 0 and a["xf"][k][0] != b["xf"][k][0]: same = false
	print("M19UNIT deterministic ", same)
	# placement vs drawn terrain
	var bad := 0
	var n := 0
	for isl in w.islands:
		var d: Dictionary = isl.m19_generate()
		for model in d["xf"]:
			var ab: AABB = Island.m19_aabb(model)
			var foot := maxf(maxf(-ab.position.x, ab.end.x), maxf(-ab.position.z, ab.end.z))
			for xf in d["xf"][model]:
				n += 1
				var o: Vector3 = xf.origin
				var s: float = xf.basis.get_scale().x
				var top: float = o.y + ab.end.y * s
				var ok: bool = top < -0.3
				for dd in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
					var g: float = isl.m19_ground(o.x + dd.x * foot * s * 0.8, o.z + dd.y * foot * s * 0.8).x
					if o.y > g + 0.05: ok = false
				if not ok:
					bad += 1
					if bad < 8: print("M19UNIT bad ", model, " o ", o, " s ", s, " top ", top, " g ", isl.m19_ground(o.x, o.z))
	print("M19UNIT placement bad %d of %d" % [bad, n])
	# bathy at the square edges
	var deep_edges := true
	for isl in w.islands:
		var e: float = isl.extent()
		for dd in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
			var h: float = rl.bathy_floor(isl.position.x + dd.x * e * 0.99, isl.position.z + dd.y * e * 0.99)
			if h > -27.0: deep_edges = false; print("M19UNIT shallow edge isl ", isl.idx, " h ", h)
	print("M19UNIT bathy edges deep ", deep_edges)
	# schools near the start island's clusters
	var p = w.local_player
	var cl: Vector4 = Vector4.ZERO
	var cisl = null
	for isl in w.islands:
		for c in isl.m19_clusters:
			if c.w > 0.0: cl = c; cisl = isl; break
		if cisl: break
	p.global_position = Vector3(cl.x + 15.0, cl.y + 1.0, cl.z)
	for i in 40: await process_frame
	var info: Array = rl.school_info()
	print("M19UNIT schools ", info.size())
	for s in info: print("   ", s["key"], " ", s["kind"], " n=", (s["fish"] as Array).size(), " home ", s["home"])
	var tgt: Dictionary = {}
	for s in info:
		if Vector3(s["home"]).distance_to(Vector3(cl.x, cl.y, cl.z)) < 3.0: tgt = s; break
	if not tgt.is_empty():
		var home: Vector3 = tgt["home"]
		p.global_position = home + Vector3(0.3, 0.0, 0.2) - Vector3(0, 1.6, 0)
		var t0 := Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 2000: await process_frame
		var cam: Vector3 = get_root().get_camera_3d().global_position
		for s in rl.school_info():
			if s["key"] == tgt["key"]:
				var md := 1e9
				for f in s["fish"]: md = minf(md, (f as Vector3).distance_to(cam))
				print("M19UNIT flee: fleeing ", s["fleeing"], " min dist ", md, " cam ", cam)
		rl.keep_key = tgt["key"]
		p.global_position = home + Vector3(25, 0, 0)
		t0 = Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 9000: await process_frame
		for s in rl.school_info():
			if s["key"] == tgt["key"]:
				var c := Vector3.ZERO
				for f in s["fish"]: c += f
				c /= (s["fish"] as Array).size()
				print("M19UNIT regroup: fleeing ", s["fleeing"], " centroid-home ", c.distance_to(home))
	print("M19UNIT done")
	quit()
