extends SceneTree
## M22 in-game screenshot helper:
## 1) m22_ocean_fauna.png: dolphin pod leaping + humpback whale spouting near raft
## 2) m22_island_farm.png: coconut crab + tropical bird + inventory with M22 items & freshness bars
var main: Node
var phase := 0
var wait_frames := 0

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute("logs/m22_shots")
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _save_shot(name: String) -> void:
	var img := get_root().get_viewport().get_texture().get_image()
	img.save_png("logs/m22_shots/%s.png" % name)
	print("M22SHOT %s" % name)

func _process(_dt: float) -> bool:
	if wait_frames > 0:
		wait_frames -= 1
		return false
	var w = main.get("world")
	var h = main.get("hud")
	if phase == 0:
		if w != null and h != null and h.player != null and w.ready_for_play:
			var p = h.player
			# Clear midday sky & smooth water
			w.storm = 0.0
			var fwd := Vector3(0, 0, -1)
			var base: Vector3 = p.global_position
			# Position a leaping dolphin pod & spouting whale right in view
			var d_idx := 0
			var whale_done := false
			for c in w.creatures.values():
				if c.kind == "dolphin" and d_idx < 3:
					var ox := (-3.2 + d_idx * 3.2)
					c.global_position = base + fwd * (11.0 + d_idx * 2.5) + Vector3(ox, 1.4 if d_idx == 1 else 0.1, 0)
					c.rotation.y = PI * 0.65
					c._set_mode("leap" if d_idx == 1 else "circle")
					d_idx += 1
				elif c.kind == "whale" and not whale_done:
					c.global_position = base + fwd * 36.0 + Vector3(8.0, -0.35, 0)
					c.rotation.y = -PI * 0.45
					c._set_mode("spout")
					whale_done = true
			p.rotation.y = 0.0
			p.cam.rotation.x = -0.05
			p.add_item("milk", 2); p.add_item("salt", 4); p.add_item("tropical_stew", 1)
			p.add_item("coco_milk", 1); p.add_item("salted_fish", 3); p.add_item("raw_fish", 2)
			# Mark one raw_fish half-spoiled so freshness bar is clearly visible
			for s in p.inv:
				if s != null and s["id"] == "raw_fish": s["spoil"] = 0.62
			p._on_inv_changed()
			phase = 1; wait_frames = 18
		return false
	if phase == 1:
		_save_shot("m22_ocean_fauna")
		# Stage coconut crab + tropical bird + open inventory to verify M22 icons & freshness bar
		var p = h.player
		var fwd := Vector3(0, 0, -1)
		var base: Vector3 = p.global_position
		var crab_done := false
		var bird_done := false
		for c in w.creatures.values():
			if c.kind == "coconut_crab" and not crab_done:
				c.global_position = base + fwd * 2.8 + Vector3(-0.9, 0.05, 0)
				c.rotation.y = 0.4
				crab_done = true
			elif c.kind == "tropibird" and not bird_done:
				c.global_position = base + fwd * 2.6 + Vector3(0.85, 0.35, 0)
				c.rotation.y = -0.5
				c._set_mode("fly")
				bird_done = true
		h.inv_panel.visible = true
		h.refresh_inventory()
		phase = 2; wait_frames = 14
		return false
	if phase == 2:
		_save_shot("m22_inv_fauna")
		return true
	return false
