extends SceneTree
## M24 in-game screenshot helper:
## 1) m24_cozy_raft.png: painted cozy raft deck with canopy, table, chair, shelf, warm lamp, dock, shark_net & paint_brush in hand
## 2) m24_build_menu.png: build menu showing new "Уют и защита" category
var main: Node
var phase := 0
var wait_frames := 0

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute("logs/m24_shots")
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _save_shot(name: String) -> void:
	var img := get_root().get_viewport().get_texture().get_image()
	img.save_png("logs/m24_shots/%s.png" % name)
	print("M24SHOT %s" % name)

func _process(_dt: float) -> bool:
	if wait_frames > 0:
		wait_frames -= 1
		return false
	var w = main.get("world")
	var h = main.get("hud")
	if phase == 0:
		if w != null and h != null and h.player != null and w.ready_for_play:
			var p = h.player
			var raft = w.nearest_raft(p.global_position)
			if raft != null:
				# Expand raft slightly and furnish with M24 cozy pieces + tropical paint
				for gx in [0, 2, 4]:
					for gz in [0, 2, 4]:
						w.piece_set(raft.sid, Structure.key_of(gx, 0, gz, "f"), "foundation", 0, 100.0, {"paint": 1 if gx == 0 else 0})
				w.piece_set(raft.sid, Structure.key_of(2, 0, 0, "o"), "canopy", 0, 60.0, {"paint": 1})
				w.piece_set(raft.sid, Structure.key_of(2, 0, 0, "o"), "canopy", 0, 60.0, {"paint": 1})
				w.piece_set(raft.sid, Structure.key_of(0, 0, 0, "o"), "wood_table", 0, 50.0, {"paint": 2})
				w.piece_set(raft.sid, Structure.key_of(0, 0, 2, "o"), "wood_chair", 1, 40.0, {"paint": 3})
				w.piece_set(raft.sid, Structure.key_of(4, 0, 0, "o"), "storage_shelf", 0, 80.0, {})
				w.piece_set(raft.sid, Structure.key_of(4, 0, 2, "o"), "wall_lamp", 0, 45.0, {"lit": true})
				w.piece_set(raft.sid, Structure.key_of(4, 0, 4, "o"), "boat_dock", 0, 100.0, {})
				w.piece_set(raft.sid, Structure.key_of(0, 0, 0, "n"), "shark_net", 0, 140.0, {})
				w.piece_set(raft.sid, Structure.key_of(2, 0, 0, "n"), "shark_net", 0, 140.0, {})
				p.global_position = raft.global_position + Vector3(1.8, 0.5, 5.2)
				p.rotation.y = 0.0
				p.cam.rotation.x = -0.14
			p.add_item("paint_brush", 1)
			for i in p.inv.size():
				if p.inv[i] != null and p.inv[i]["id"] == "paint_brush":
					p._select(i); break
			phase = 1; wait_frames = 18
		return false
	if phase == 1:
		_save_shot("m24_cozy_raft")
		h._m20_build_cat = "Уют и защита"
		h.build_panel.visible = true
		h._refresh_build_menu()
		phase = 2; wait_frames = 12
		return false
	if phase == 2:
		_save_shot("m24_build_menu")
		return true
	return false
