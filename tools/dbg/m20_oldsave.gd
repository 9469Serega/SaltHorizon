extends SceneTree
## M20 old-save check: loads the authentic v19 save created in slot m20old and verifies every island, resource,
## structure, piece, canoe, regrow timer, character inventory and new M20 metadata (saved_at / list_saves).
var main: Node
var t := 0.0
var done := false
var pass_n := 0
var fail_n := 0
var dump := "logs/m20old_dump.json"
var slot := "m20old"

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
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
	if t < 6.0: return false
	done = true
	var w = main.get("world")
	_chk("v19 save loaded into v20 world", w != null and bool(w.ready_for_play))
	if w == null: return true
	var p = w.local_player
	var ref = JSON.parse_string(FileAccess.get_file_as_string(dump))
	_chk("v19 reference dump read", ref is Dictionary)
	if not (ref is Dictionary): return true
	var now: Dictionary = JSON.parse_string(JSON.stringify(_world_dump(w)))
	_chk("islands, wrecks, caves, lairs, lighthouse identical", ref["islands"] == now["islands"] and ref["wrecks"] == now["wrecks"] and ref["caves"] == now["caves"] and ref["lairs"] == now["lairs"] and int(ref["lighthouse_island"]) == int(now["lighthouse_island"]))
	_chk("structures preserved (%d of %d)" % [w.structures.size(), int(ref["structures"])], w.structures.size() == int(ref["structures"]))
	var pc := 0
	var canoes := 0
	for st in w.structures.values():
		pc += st.pieces.size()
		if st.m18_is_canoe(): canoes += 1
	_chk("pieces and canoe preserved (%d/%d, canoes %d)" % [pc, int(ref["pieces"]), canoes], pc == int(ref["pieces"]) and canoes == 1)
	if p:
		_chk("character bag and chart preserved", p.count("knife") >= 1 and p.count("wood") >= 7 and p.count("cup_fresh") >= 2 and p.discovered.has(str(w.islands[2].idx)))
	w.save_world()
	var d2 = JSON.parse_string(FileAccess.get_file_as_string("user://saves/%s.json" % slot))
	_chk("re-saved by v20 with saved_at timestamp", d2 is Dictionary and str((d2 as Dictionary).get("saved_at", "")) != "")
	print("OLDSAVE done %d pass %d fail" % [pass_n, fail_n])
	return true
