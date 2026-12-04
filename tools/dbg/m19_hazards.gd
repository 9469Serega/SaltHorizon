extends SceneTree
## M19 hazards renders: first person under water at noon by a jellyfish bloom, a single jellyfish close up, urchins on
## the rocks (knife in hand), a lionfish turning its spines to the swimmer, an open giant clam and one snapped shut,
## the jellyfish glowing at night, and the HUD with a fresh jellyfish burn. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . --resolution 1600x900 -s tools/dbg/m19_hazards.gd -- --single --seed=1337 --out=DIR [--only=a,b]
var main: Node
var out := "/tmp/m19_hazards"
var only := []
var t := 0.0
var started := false
var hold := -1.0         # world time held while a shot settles
var game: Node
var p = null
var want_cam := Vector3.INF
var want_look := Vector3.ZERO

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	_pose()
	if started: return false
	if w == null or w.local_player == null or main.get("hud") == null or t < 6.0: return false
	started = true
	_run(w, main.get("hud"))
	return false

func _physics_process(_dt: float) -> bool:
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	_pose()
	return false

## Keep the first-person camera at want_cam looking at want_look (the player itself is frozen).
func _pose() -> void:
	if p == null or want_cam == Vector3.INF: return
	p.global_position = want_cam - Vector3(0.0, p.cam.position.y, 0.0)
	p.velocity = Vector3.ZERO
	var d: Vector3 = (want_look - want_cam).normalized()
	p.rotation.y = atan2(-d.x, -d.z)
	p.cam.rotation.x = asin(clampf(d.y, -1.0, 1.0))
	p.cam.rotation.z = 0.0

func _want(n: String) -> bool:
	return only.is_empty() or n in only

func _shot(n: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, n])
	print("M19HZ shot ", n)

func _frames(n: int) -> void:
	for i in n: await process_frame

func _look(cam_at: Vector3, at: Vector3, n := 20) -> void:
	var w = main.get("world")
	cam_at.y = maxf(cam_at.y, float(w.terrain_height(cam_at.x, cam_at.z)) + 0.7)
	want_cam = cam_at
	want_look = at
	await _frames(n)

static func _wt(day: int, phase: float) -> float:
	return (float(day) + phase - 0.3) * 1200.0

## A time close to `base` at which clam ci is at cycle phase ph0..ph1.
func _clam_time(w, ci: int, base: float, ph0: float, ph1: float) -> float:
	for k in 2000:
		var tt := base + k * 0.25
		var ph: float = w.m19_clam_phase(ci, tt)
		if ph >= ph0 and ph <= ph1: return tt
	return base

func _run(w, hud) -> void:
	p = w.local_player
	p.process_mode = Node.PROCESS_MODE_DISABLED
	w.storm_override = 0.0
	w.m19_live = false
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile", "grouper", "octopus", "barracuda"]: c.set("attack_cd", 999.0)
	hud.visible = false
	var noon := _wt(2, 0.5)
	hold = noon
	# the clam by the note (island 0 first), its island and the urchins there
	var ci: int = w.m19_note_clam if w.m19_note_clam >= 0 else 0
	var clam: Dictionary = w.m19_clams[ci]
	var isl = w.islands[int(clam["isl"])]
	print("M19HZ clam %d on island %d (%s) at %s, %d clams, %d lion sites" % [ci, isl.idx, isl.biome, str(clam["pos"]), w.m19_clams.size(), w.m19_lion_sites.size()])
	var cpos: Vector3 = clam["pos"]
	var cfwd: Vector3 = Basis(Vector3.UP, float(clam["yaw"])) * Vector3(0, 0, -1)
	var cside := Vector3(-cfwd.z, 0, cfwd.x)
	p.inv[0] = null; p.sel = 0; p._on_slot_changed()   # a bare hand reaches into the clam
	if _want("clam_open"):
		hold = _clam_time(w, ci, noon, 0.55, 0.7)
		await _look(cpos + cfwd * 1.5 + cside * 0.5 + Vector3(0, 1.05, 0), cpos + Vector3(0, 0.15, 0), 25)
		_shot("clam_open")
	if _want("clam_shut"):
		hold = _clam_time(w, ci, noon, 0.1, 0.2)
		await _look(cpos + cfwd * 1.6 - cside * 0.6 + Vector3(0, 0.9, 0), cpos + Vector3(0, 0.15, 0), 25)
		_shot("clam_shut")
	hold = noon
	# urchins: the clump nearest the clam's island centre line, knife in hand
	if _want("urchins"):
		var best := ""
		var bd := 1e9
		for rid in w.m19_urchins.get(isl.idx, []):
			var r: Dictionary = isl.resources[rid]
			var y: float = (r["pos"] as Vector3).y
			if y < -3.6 or y > -1.8: continue
			var d: float = (isl.position + (r["pos"] as Vector3)).distance_to(cpos)
			# the middle of a clump: an urchin with others close by
			var nb := 0
			for r2 in w.m19_urchins.get(isl.idx, []):
				if (isl.resources[r2]["pos"] as Vector3).distance_to(r["pos"]) < 2.0: nb += 1
			d -= nb * 40.0
			if d < bd: bd = d; best = rid
		if best == "":
			for rid in w.m19_urchins.get(isl.idx, []): best = rid
		if best != "":
			var up: Vector3 = isl.position + (isl.resources[best]["pos"] as Vector3)
			var out_dir: Vector3 = ((up - isl.position) * Vector3(1, 0, 1)).normalized()
			p.inv[0] = {"id": "knife", "n": 1}; p.sel = 0; p._on_slot_changed()
			var side_u := Vector3(-out_dir.z, 0, out_dir.x)
			await _look(up + out_dir * 1.1 + side_u * 0.4 + Vector3(0, 0.75, 0), up + Vector3(0, 0.05, 0) - out_dir * 0.4, 25)
			_shot("urchins")
			p.inv[0] = null; p._on_slot_changed()
	# a lionfish turning its spines to the swimmer
	if _want("lionfish"):
		var lf = null
		for c in w.creatures.values():
			if c.kind == "lionfish" and c.mode != "dead":
				if lf == null or c.position.distance_to(cpos) < lf.position.distance_to(cpos): lf = c
		if lf != null:
			p.inv[0] = {"id": "spear", "n": 1}; p.sel = 0; p._on_slot_changed()
			var lp: Vector3 = lf.position
			var od: Vector3 = ((lp - isl.position) * Vector3(1, 0, 1)).normalized()
			var eye: Vector3 = lp + od * 1.0 + Vector3(0, 0.25, 0)
			for i in 40:
				await _look(eye, lf.position + Vector3(0, 0.05, 0), 1)
				if lf.mode == "spines" and i > 25: break
			print("M19HZ lionfish mode ", lf.mode)
			_shot("lionfish")
			p.inv[0] = null; p._on_slot_changed()
	# a bloom: under water, looking up and across at the bells against the light
	var sea := Vector3.INF
	var a0: float = atan2(cpos.z - isl.position.z, cpos.x - isl.position.x)
	for k in 40:
		var q: Vector3 = isl.position + Vector3(cos(a0), 0, sin(a0)) * (isl.radius * 1.6 + k * 4.0)
		if w.terrain_height(q.x, q.z) < -9.0: sea = Vector3(q.x, 0, q.z); break
	if sea == Vector3.INF: sea = cpos * Vector3(1, 0, 1) + Vector3(30, 0, 0)
	var t0: float = noon
	for k in 6:
		var home := sea + Vector3(cos(k * 1.9) * (1.2 + k * 0.6), -1.2 - 0.25 * k, sin(k * 1.9) * (1.2 + k * 0.6))
		w.m19_jelly_spawn(w._alloc_id(), home, t0)
	var js := []
	for c in w.creatures.values():
		if c.kind == "jellyfish" and c.m19_t0 == t0: js.append(c)   # (not a natural bloom by the raft)
	await _frames(3)
	if _want("jelly_bloom") and not js.is_empty():
		var mid := Vector3.ZERO
		for c in js: mid += c.position
		mid /= js.size()
		await _look(mid + Vector3(3.6, -1.9, 2.4), mid + Vector3(0, -0.6, 0), 25)
		_shot("jelly_bloom")
	if _want("jelly_close") and not js.is_empty():
		var j = js[0]
		await _look(j.position + Vector3(1.7, -0.6, 1.0), j.position + Vector3(0, -0.55, 0), 25)
		_shot("jelly_close")
	if _want("jelly_night") and not js.is_empty():
		# a bloom released at night time (positions follow from the release time, so it is where it was put)
		var tn := _wt(2, 0.95)
		var night_sea: Vector3 = sea
		for k in 5:
			w.m19_jelly_spawn(w._alloc_id(), night_sea + Vector3(cos(k * 2.3) * (1.0 + k * 0.7), -1.3 - 0.3 * k, sin(k * 2.3) * (1.0 + k * 0.7)), tn)
		hold = tn
		await _frames(4)
		var jn = null
		for c in w.creatures.values():
			if c.kind == "jellyfish" and c.m19_t0 == tn and (jn == null or c.cid < jn.cid): jn = c
		await _look(jn.position + Vector3(2.4, -1.0, 1.8), jn.position + Vector3(-0.8, -0.6, -0.6), 30)
		_shot("jelly_night")
		hold = noon
		await _frames(4)
	if _want("hud_sting") and not js.is_empty():
		hold = noon
		hud.visible = true
		p.fx_jelly = 55.0
		p.fx_spines = 300.0
		p.m19_sting_n += 1
		p.inv[0] = {"id": "cup_fresh", "n": 1}; p.sel = 0; p._on_slot_changed()
		var j = js[1] if js.size() > 1 else js[0]
		await _look(j.position + Vector3(2.2, -0.8, 1.5), j.position + Vector3(0, -0.5, 0), 6)
		p._target = {}
		p._m19_update_target()
		hud.notify("Ожог медузы! Промойте кожу пресной водой: кружка пресной воды в руке, ПКМ")
		await _frames(4)
		p._m19_update_target()
		_shot("hud_sting")
		hud.visible = false
	print("M19HZ done")
	quit()
