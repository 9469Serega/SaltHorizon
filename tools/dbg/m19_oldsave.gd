extends SceneTree
## M19 verification: an old (v18) save loaded by the M19 code.
##  1. with the v18 game: write the save and a dump of the generated world
##     godot --headless --path /tmp/claude-0/v18pkg -s <abs path>/tools/dbg/m19_oldsave.gd -- --single --new --slot=m19old --seed=4242 --make --dump=FILE
##  2. with this game: load it, compare the world with the dump, check the M19 state got its defaults
##     godot --headless --path . -s tools/dbg/m19_oldsave.gd -- --single --continue --slot=m19old --dump=FILE
## Prints OLDSAVE PASS / OLDSAVE FAIL lines and quits.
var main: Node
var t := 0.0
var done := false
var pass_n := 0
var fail_n := 0
var make := false
var dump := "/tmp/m19old_dump.json"
var slot := "m19old"

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a == "--make": make = true
		if a.begins_with("--dump="): dump = a.trim_prefix("--dump=")
		if a.begins_with("--slot="): slot = a.trim_prefix("--slot=")
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _chk(name: String, ok: bool) -> void:
	if ok: pass_n += 1
	else: fail_n += 1
	print("OLDSAVE %s %s" % ["PASS" if ok else "FAIL", name])

func _v(p: Vector3) -> Array:
	return [snappedf(p.x, 0.001), snappedf(p.y, 0.001), snappedf(p.z, 0.001)]

func _world_dump(w) -> Dictionary:
	var isl := []
	for i in w.islands:
		var res := {}
		for rid in i.resources:
			res[rid] = [str(i.resources[rid]["kind"]), _v(i.resources[rid]["pos"])]
		isl.append({"idx": i.idx, "pos": _v(i.position), "biome": str(i.biome), "radius": snappedf(float(i.radius), 0.001), "seed": int(i.seed_), "res": res})
	var wr := []
	for x in w.wrecks: wr.append(_v((x["node"] as Node3D).position))
	var cv := []
	for x in w.caves: cv.append(_v((x["node"] as Node3D).position))
	var lairs := []
	for x in w.apex_lairs: lairs.append(_v(x["pos"]))
	return {"islands": isl, "wrecks": wr, "caves": cv, "lairs": lairs, "lighthouse_island": int(w.lighthouse_island)}

func _process(dt: float) -> bool:
	t += dt
	if done: return true
	if t < 9.0: return false
	done = true
	var w = main.get("world")
	_chk("world ready", w != null and bool(w.ready_for_play))
	if w == null: return true
	var game: Node = get_root().get_node("Game")
	var p = w.local_player
	if make:
		# v18: a canoe by the raft, two resources harvested, a few things in the bag, then save
		var raft = w.structures.values()[0]
		var sp: Dictionary = main._m18_free_water(raft.pos2, 12.0, 20.0)
		if not sp.is_empty():
			p.global_position = Vector3(sp["p"].x, 0.5, sp["p"].y)
			w.rq_canoe_place(sp["p"], float(sp["yaw"]))
		# the raft grows by two foundations, a land base (two floors) on island 0's beach
		w.piece_set(raft.sid, "1,0,0,f", "foundation", 0, 100.0, {})
		w.piece_set(raft.sid, "-1,0,0,f", "foundation", 0, 100.0, {})
		var bi = w.islands[0]
		var bp: Vector3 = bi.position + bi.beach_points[0]
		var od: Vector3 = (bp - bi.position); od.y = 0.0; od = od.normalized()
		var lp: Vector3 = bp - od * 6.0
		var nid: int = w._alloc_id()
		w.new_structure(nid, true, Vector2(lp.x, lp.z), float(w.terrain_height(lp.x, lp.z)) + 0.3, 0.0)
		w.piece_set(nid, "0,0,0,f", "floor", 0, 80.0, {})
		w.piece_set(nid, "1,0,0,f", "floor", 0, 80.0, {})
		var dead := []
		for i in [0, 1]:
			var isl = w.islands[i]
			for rid in isl.resources:
				if isl.resources[rid]["kind"] in ["palm", "rock"]:
					w.res_regrow[rid] = game.now() + 500.0
					dead.append(rid); break
		p.add_item("knife", 1); p.add_item("wood", 7); p.add_item("cup_fresh", 2)
		p.discovered[str(w.islands[2].idx)] = true
		w.save_world()
		p.save_character()
		var d := _world_dump(w)
		d["dead"] = dead
		d["structures"] = w.structures.size()
		var pc := 0
		for st in w.structures.values(): pc += st.pieces.size()
		d["pieces"] = pc
		var f := FileAccess.open(dump, FileAccess.WRITE)
		f.store_string(JSON.stringify(d))
		f.close()
		print("OLDSAVE made slot %s: %d structures, %d islands, dead %s, version %s" % [slot, w.structures.size(), w.islands.size(), str(dead), str(game.VERSION)])
		print("OLDSAVE done %d pass %d fail" % [pass_n, fail_n])
		return true
	# ---- M19 loads the v18 save
	var ref = JSON.parse_string(FileAccess.get_file_as_string(dump))
	_chk("dump of the v18 world read", ref is Dictionary)
	if not (ref is Dictionary): return true
	var file = JSON.parse_string(FileAccess.get_file_as_string("user://saves/%s.json" % slot))
	_chk("the save is a v18 one (no m19 field)", file is Dictionary and not (file as Dictionary).has("m19"))
	var now: Dictionary = _world_dump(w)
	var fo := FileAccess.open(dump.trim_suffix(".json") + "_v19.json", FileAccess.WRITE)
	fo.store_string(JSON.stringify(now))
	fo.close()
	now = JSON.parse_string(JSON.stringify(now))   # the same JSON round trip as the v18 dump (float text)
	var ri: Array = ref["islands"]
	var ni: Array = now["islands"]
	var same_isl: bool = ri.size() == ni.size()
	var res_same := true
	var res_old := 0
	var new_ids := 0
	for k in mini(ri.size(), ni.size()):
		var a: Dictionary = ri[k]; var b: Dictionary = ni[k]
		if a["pos"] != b["pos"] or a["biome"] != b["biome"] or a["radius"] != b["radius"] or int(a["seed"]) != int(b["seed"]): same_isl = false
		for rid in a["res"]:
			res_old += 1
			if not (b["res"] as Dictionary).has(rid) or b["res"][rid] != a["res"][rid]: res_same = false
		for rid in b["res"]:
			if not (a["res"] as Dictionary).has(rid):
				new_ids += 1
				if str(b["res"][rid][0]) != "urchin": res_same = false
	_chk("islands identical: positions, biomes, radii, seeds (%d islands)" % ni.size(), same_isl)
	_chk("every v18 resource id at the same place (%d), new ones are only urchins (%d)" % [res_old, new_ids], res_same and new_ids > 0)
	_chk("wrecks, caves, apex lairs and the lighthouse island unchanged", ref["wrecks"] == now["wrecks"] and ref["caves"] == now["caves"] and ref["lairs"] == now["lairs"] and int(ref["lighthouse_island"]) == int(now["lighthouse_island"]))
	_chk("every structure of the old save came back (%d of %d)" % [w.structures.size(), int(ref["structures"])], w.structures.size() == int(ref["structures"]))
	var canoes := 0
	var pc := 0
	for s in w.structures.values():
		if s.m18_is_canoe(): canoes += 1
		pc += s.pieces.size()
	_chk("every piece came back (%d of %d)" % [pc, int(ref["pieces"])], pc == int(ref["pieces"]))
	_chk("the v18 canoe came back", canoes == 1)
	var dead_ok := true
	for rid in ref["dead"]:
		if not w.res_regrow.has(rid): dead_ok = false
	_chk("harvested resources still regrowing (%s)" % str(ref["dead"]), dead_ok and (ref["dead"] as Array).size() == 2)
	# the new M19 state with its defaults
	var urch := 0
	var urch_alive := true
	for k in w.m19_urchins:
		for rid in w.m19_urchins[k]:
			urch += 1
			var isl = w.islands[int(k)]
			if not bool(isl.resources[rid]["alive"]) or w.res_regrow.has(rid): urch_alive = false
	_chk("urchins created, all alive (%d)" % urch, urch > 0 and urch_alive)
	_chk("giant clams created, none kept shut (%d clams)" % w.m19_clams.size(), w.m19_clams.size() > 0 and w.m19_clam_shut.is_empty())
	var lions := 0
	for c in w.creatures.values():
		if c.kind == "lionfish": lions += 1
	_chk("lionfish at their patches (%d of %d sites)" % [lions, w.m19_lion_sites.size()], lions == w.m19_lion_sites.size() and lions > 0)
	_chk("the hazards note is placed by a clam", w.m19_note_clam >= 0)
	if p:
		_chk("old character: no burn, spines or venom", p.fx_jelly == 0.0 and p.fx_spines == 0.0 and p.fx_lion == 0.0)
		_chk("old character: bag and chart kept (knife %d, wood %d, cup_fresh %d, charted island 2 %s)" % [p.count("knife"), p.count("wood"), p.count("cup_fresh"), str(p.discovered.has(str(w.islands[2].idx)))],
			p.count("knife") >= 1 and p.count("wood") >= 7 and p.count("cup_fresh") >= 2 and p.discovered.has(str(w.islands[2].idx)))
	# save again with the M19 code: the optional m19 field appears, the rest stays
	w.save_world()
	var d2 = JSON.parse_string(FileAccess.get_file_as_string("user://saves/%s.json" % slot))
	_chk("re-saved world: structures kept, m19 field added", d2 is Dictionary and (d2.get("structures", []) as Array).size() == int(ref["structures"]) and (d2 as Dictionary).has("m19"))
	print("OLDSAVE done %d pass %d fail" % [pass_n, fail_n])
	return true
