extends SceneTree
## M17 review: for many seeds, generates the world (no game started) and prints how close any expedition note
## lies to each apex lair (crocodile: lunge 6 m + 4 m reach; grouper: 6.5 m + 1.3 m hover loop; octopus: underwater
## notes only, 7.5 m + 0.6 m).   godot --headless --path . -s tools/dbg/m17_review_notes.gd -- --seeds=40
var n_seeds := 30
var t := 0.0
var done := false

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--seeds="): n_seeds = int(a.substr(8))

func _process(dt: float) -> bool:
	t += dt
	if done or t < 0.5: return done
	done = true
	var bad := 0
	var worst := {"crocodile": 999.0, "grouper": 999.0, "octopus": 999.0}
	var ncroc := 0
	for i in n_seeds:
		var sd := 1000 + i * 7919
		var w := Node3D.new()
		w.set_script(load("res://scripts/world.gd"))
		get_root().add_child(w)
		w.generate(sd)
		var mins := {"crocodile": 999.0, "grouper": 999.0, "octopus": 999.0}
		var which := {}
		for l in w.apex_lairs:
			var kind: String = l["kind"]
			if kind == "crocodile": ncroc += 1
			for ni in w.note_nodes.size():
				var n = w.note_nodes[ni]
				if n == null: continue
				var np: Vector3 = n.global_position
				if kind == "octopus" and np.y > -1.0: continue
				var d: float = np.distance_to(l["pos"])
				if d < float(mins[kind]): mins[kind] = d; which[kind] = ni
		var ok: bool = float(mins["crocodile"]) >= 10.0 and float(mins["grouper"]) >= 7.8 and float(mins["octopus"]) >= 8.1
		if not ok: bad += 1
		for k in worst: worst[k] = minf(float(worst[k]), float(mins[k]))
		print("REVIEW seed %d crocs %d mins %s notes %s %s" % [sd, w.apex_lairs.filter(func(x): return x["kind"] == "crocodile").size(), str(mins), str(which), "OK" if ok else "BAD"])
		for ci in w.caves.size():
			var c: Node3D = w.caves[ci]["node"]
			var ln := []
			for ni in [6, 7, 13]:
				var n = w.note_nodes[ni] if ni < w.note_nodes.size() else null
				if n == null: continue
				var lp: Vector3 = c.to_local(n.global_position)
				if Vector2(lp.x, lp.z).length() < 12.0: ln.append("%d:(%.2f, %.2f, %.2f)" % [ni, lp.x, lp.y, lp.z])
			if not ln.is_empty(): print("REVIEW   cave %d notes %s" % [ci, " ".join(ln)])
		w.free()
	print("REVIEW SUMMARY seeds %d bad %d worst %s croc lairs %d" % [n_seeds, bad, str(worst), ncroc])
	quit()
	return true
