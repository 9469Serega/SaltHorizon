extends SceneTree
## M18 verification: load a save written by v17 (characters without "skills", no canoes, no canoe seats in the
## world) through the real main scene, then check what came back.
##   godot --headless --path . -s tools/dbg/m18_oldsave.gd -- --single --continue --slot=SLOT
## (the user args go on to main.gd, which loads the slot). Prints OLDSAVE PASS / OLDSAVE FAIL lines and quits.
const Skills := preload("res://scripts/skills.gd")
var main: Node
var t := 0.0
var done := false
var pass_n := 0
var fail_n := 0
var n_struct_file := -1

func _initialize() -> void:
	var slot := "world1"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--slot="): slot = a.trim_prefix("--slot=")
	var d0 = JSON.parse_string(FileAccess.get_file_as_string("user://saves/%s.json" % slot))
	if d0 is Dictionary: n_struct_file = (d0.get("structures", []) as Array).size()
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
	_chk("every structure of the old save came back (%d of %d)" % [w.structures.size(), n_struct_file], n_struct_file > 0 and w.structures.size() == n_struct_file)
	var canoes := 0
	var seated := 0
	for s in w.structures.values():
		if s.m18_is_canoe(): canoes += 1
		if int(s.m18_seats[0]) != 0 or int(s.m18_seats[1]) != 0: seated += 1
	_chk("no canoe in an old world (%d), no canoe seats taken (%d)" % [canoes, seated], canoes == 0 and seated == 0)
	_chk("the sky effects run in single player", w.m18_sky != null)
	var p = w.local_player
	_chk("local player exists", p != null)
	if p:
		var lv := []
		var all1 := true
		for id in Skills.ORDER:
			lv.append("%s %d" % [id, p.skill_level(id)])
			if int(p.skill_level(id)) != 1: all1 = false
		print("OLDSAVE skills: %s, xp %s" % [", ".join(lv), p.skill_xp])
		_chk("old character: every skill at level 1 (%d skills)" % Skills.ORDER.size(), all1 and Skills.ORDER.size() == 7)
		var xp0 := true
		for k in p.skill_xp:
			if float(p.skill_xp[k]) != 0.0: xp0 = false
		_chk("old character: no experience", xp0)
		_chk("old character: not seated in a canoe", int(p.m18_seat_sid) == 0)
		_chk("old character: no canoe / paddle in the bag", int(p.count("canoe")) == 0 and int(p.count("paddle")) == 0)
		var cd = JSON.parse_string(FileAccess.get_file_as_string(p._char_path()))
		var want := []
		var have := []
		if cd is Dictionary:
			for sl in cd.get("inv", []): want.append("%s:%d" % [sl["id"], int(sl["n"])] if sl is Dictionary and sl.has("id") else "-")
		for sl in p.inv: have.append("%s:%d" % [sl["id"], int(sl["n"])] if sl is Dictionary and sl.has("id") else "-")
		_chk("old character restored: inventory slot for slot (%d slots), quests %d, notes %d" % [want.size(), p.quests_done.size(), p.notes_read.size()],
			cd is Dictionary and not (cd as Dictionary).has("skills") and want == have and p.quests_done.size() == (cd.get("quests", []) as Array).size())
		# the skills panel opens on an old character
		var hud = main.get("hud")
		if hud and hud.get("skills_panel") != null:
			hud.m18_open_skills()
			_chk("skills panel opens for an old character", hud.skills_panel.visible)
			hud._set_menu(hud.skills_panel, false)
	# save it again with the new code: the character gains the optional "skills" field, the world is unchanged
	w.save_world()
	var slot := str(get_root().get_node("Game").save_slot)
	var d = JSON.parse_string(FileAccess.get_file_as_string("user://saves/" + slot + ".json"))
	_chk("re-saved world keeps its structures", d is Dictionary and (d.get("structures", []) as Array).size() == n_struct_file)
	if p:
		var cd2 = JSON.parse_string(FileAccess.get_file_as_string(p._char_path()))
		_chk("re-saved character has the optional skills field", cd2 is Dictionary and (cd2 as Dictionary).has("skills"))
	print("OLDSAVE done %d pass %d fail" % [pass_n, fail_n])
	return true
