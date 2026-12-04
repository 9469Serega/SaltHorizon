extends SceneTree
## M17 verification: load a save written by an older version (no "apex" / "gifts" world fields, characters
## without "fx" / "gift_ack") through the real main scene, then check what came back.
##   godot --headless --path . -s tools/dbg/m17_oldsave.gd -- --single --continue --slot=SLOT
## (the user args go on to main.gd, which loads the slot). Prints OLDSAVE PASS / OLDSAVE FAIL lines and quits.
var main: Node
var t := 0.0
var done := false
var pass_n := 0
var fail_n := 0

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _chk(name: String, ok: bool) -> void:
	if ok: pass_n += 1
	else: fail_n += 1
	print("OLDSAVE %s %s" % ["PASS" if ok else "FAIL", name])

func _process(dt: float) -> bool:
	t += dt
	if done: return true
	if t < 8.0: return false
	done = true
	var w = main.get("world")
	_chk("world node exists", w != null)
	if w == null: return true
	_chk("world ready", bool(w.ready_for_play))
	_chk("structures from the old save (%d)" % w.structures.size(), w.structures.size() > 0)
	var kinds := {}
	for c in w.creatures.values():
		if c.kind in ["crocodile", "grouper", "octopus"]: kinds[c.kind] = int(kinds.get(c.kind, 0)) + 1
	_chk("apex lairs generated (%d) and every apex animal spawned (%s)" % [w.apex_lairs.size(), kinds],
		w.apex_lairs.size() > 0 and int(kinds.get("crocodile", 0)) + int(kinds.get("grouper", 0)) + int(kinds.get("octopus", 0)) == w.apex_lairs.size())
	var p = w.local_player
	_chk("local player exists", p != null)
	if p:
		print("OLDSAVE player hp %.1f food %.1f water %.1f quests %s notes %s inv %d energy %.1f warmth %.1f fx %s gift_ack %d" % [
			p.health, p.food, p.water, p.quests_done.keys(), p.notes_read.keys(), p.inv.size(), p.energy, p.warmth, p.m17_effects(), p.gift_ack])
		# the character file of this slot (single player / host) must come back slot for slot
		var cd = JSON.parse_string(FileAccess.get_file_as_string(p._char_path()))
		var want := []
		var have := []
		if cd is Dictionary:
			for sl in cd.get("inv", []): want.append("%s:%d" % [sl["id"], int(sl["n"])] if sl is Dictionary and sl.has("id") else "-")
		for sl in p.inv: have.append("%s:%d" % [sl["id"], int(sl["n"])] if sl is Dictionary and sl.has("id") else "-")
		_chk("old character restored: inventory slot for slot (%d slots), quests %d, notes %d" % [want.size(), p.quests_done.size(), p.notes_read.size()],
			cd is Dictionary and want == have and p.quests_done.size() == (cd.get("quests", []) as Array).size() and p.notes_read.size() == (cd.get("notes", []) as Array).size())
		_chk("no status effects from an old character", p.m17_effects().is_empty())
		_chk("old character: full energy and warmth", p.energy >= 99.0 and p.warmth >= 99.0)
		_chk("old character: gift_ack defaults to 0", int(p.gift_ack) == 0)
	# save it again with the new code and read the new fields back
	w.save_world()
	var d = JSON.parse_string(FileAccess.get_file_as_string("user://saves/" + str(get_root().get_node("Game").save_slot) + ".json"))
	_chk("re-saved with the new optional fields", d is Dictionary and (d as Dictionary).has("apex"))
	print("OLDSAVE done %d pass %d fail" % [pass_n, fail_n])
	return true
