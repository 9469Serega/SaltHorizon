extends SceneTree
## M20 UI before/after screenshots: captures the main menu, in-game HUD and every window in one short run.
##   godot --path . --resolution 1600x900 -s tools/dbg/m20_ui_shots.gd -- OUT_DIR
var out := "logs/m20_before"
var main: Node
var phase := 0
var timer := 0.0
var wait_frames := 0
var shot_list: Array = []
var shot_i := 0
var chest_sid := 0
var chest_key := ""
var spit_key := ""

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if not a.begins_with("--"): out = a
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _save_shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M20SHOT ", name)

func _process(dt: float) -> bool:
	timer += dt
	if wait_frames > 0:
		wait_frames -= 1
		return false
	if phase == 0:
		if timer < 1.2: return false
		_save_shot("menu")
		main.args["seed"] = "1337"
		main._start("single", false)
		phase = 1
		timer = 0.0
		return false
	if phase == 1:
		var w = main.get("world")
		var h = main.get("hud")
		if w == null or h == null or h.player == null or not w.ready_for_play:
			return false
		if timer < 2.0: return false
		var p = h.player
		p.add_item("wood", 14); p.add_item("stone", 9); p.add_item("vine", 8); p.add_item("leaves", 12)
		p.add_item("raw_fish", 4); p.add_item("cooked_meat", 3); p.add_item("cup_fresh", 2); p.add_item("bandage", 3)
		p.add_item("knife", 1); p.add_item("axe", 1); p.add_item("spyglass", 1); p.add_item("map", 1); p.add_item("stick", 10); p.add_item("cloth", 5)
		p.health = 78.0; p.food = 65.0; p.water = 54.0; p.energy = 42.0; p.warmth = 58.0
		p.fx_bleed = 20.0; p.poison = 15.0
		p.skill_xp = {"fitness": 320.0, "swimming": 180.0, "hunting": 540.0, "fishing": 240.0, "foraging": 410.0, "crafting": 680.0, "cooking": 120.0}
		var raft = w.structures.values()[0]
		chest_sid = raft.sid
		chest_key = Structure.key_of(2, 0, 0, "o")
		spit_key = Structure.key_of(0, 0, 2, "o")
		w.piece_set(raft.sid, chest_key, "chest", 0, 60.0, {"items": {"wood": 12, "scrap": 5, "pearl": 2, "cooked_fish": 3}})
		var game: Node = get_root().get_node("Game")
		w.piece_set(raft.sid, spit_key, "spit_roast", 0, 50.0, {"fuel_end": game.now() + 180.0, "slots": [{"id": "raw_fish", "c": 16.0}, {"id": "raw_meat", "c": 42.0}, {}]})
		h.notify("+4 Доска")
		h.notify("Открыт новый остров!")
		h.set_hint("E — открыть сундук")
		h.refresh_inventory()
		shot_list = ["hud", "inventory", "build", "chest", "station", "pause", "journal", "skills", "research", "map"]
		phase = 2
		wait_frames = 6
		return false
	if phase == 2:
		if shot_i >= shot_list.size():
			return true
		var h = main.get("hud")
		var sname: String = shot_list[shot_i]
		match sname:
			"hud":
				h._set_menu(h.inv_panel, false)
			"inventory":
				h._set_menu(h.inv_panel, true)
				h._refresh_inv_panel()
			"build":
				h._refresh_build_menu()
				h._set_menu(h.build_panel, true)
			"chest":
				h.open_chest(chest_sid, chest_key)
			"station":
				if h.has_method("m20_open_station"):
					h.m20_open_station(chest_sid, spit_key)
				else:
					shot_i += 1
					return false
			"pause":
				h._set_menu(h.pause_panel, true)
			"journal":
				h.open_journal()
			"skills":
				h.m18_open_skills()
			"research":
				h.open_research()
			"map":
				h.toggle_map()
		phase = 3
		wait_frames = 10
		return false
	if phase == 3:
		_save_shot(shot_list[shot_i])
		shot_i += 1
		phase = 2
		wait_frames = 2
		return false
	return false
