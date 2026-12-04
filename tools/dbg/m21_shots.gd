extends SceneTree
## M21 screenshots: main menu appearance selector, female FP arm holding tools, remote female survivor puppet.
var out := "logs/m21_shots"
var main: Node
var phase := 0
var timer := 0.0
var wait_frames := 0
var guest: CharacterBody3D = null

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _save_shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M21SHOT ", name)

func _process(dt: float) -> bool:
	timer += dt
	if wait_frames > 0:
		wait_frames -= 1
		return false
	var game: Node = get_root().get_node("Game")
	if phase == 0:
		if timer < 1.2: return false
		_save_shot("menu_char")
		game.char_body = "f"; game.char_skin = 1; game.char_hair = 0
		main.args["seed"] = "1337"
		main._start("single", false)
		phase = 1; timer = 0.0
		return false
	if phase == 1:
		var w = main.get("world")
		var h = main.get("hud")
		if w == null or h == null or h.player == null or not w.ready_for_play: return false
		if timer < 2.0: return false
		var p = h.player
		p.m21_set_look({"body": "f", "skin": 1, "hair": 0})
		p.inv[0] = {"id": "pickaxe", "n": 1}
		p.inv[1] = {"id": "spear_metal", "n": 1}
		p._on_inv_changed()
		p._select(0)
		phase = 2; wait_frames = 14
		return false
	if phase == 2:
		_save_shot("fp_female_pickaxe")
		# Spawn a remote female survivor on the raft in front of the camera
		var w = main.get("world")
		var p = main.get("hud").player
		guest = CharacterBody3D.new()
		guest.set_script(load("res://scripts/player.gd"))
		guest.peer_id = 77
		game.players[77] = {"name": "Вера", "color": 2, "look": {"body": "f", "skin": 1, "hair": 0}}
		w.players_node.add_child(guest)
		var fwd: Vector3 = -p.global_transform.basis.z; fwd.y = 0.0; fwd = fwd.normalized()
		guest.global_position = p.global_position + fwd * 2.1
		guest.rotation.y = p.rotation.y + PI - 0.35
		guest.held = "cooked_fish"
		guest._make_held_models()
		guest._remote_flags = 64
		guest._m19p_puppet_pose(0.05)
		p._select(1)
		phase = 3; wait_frames = 12
		return false
	if phase == 3:
		_save_shot("remote_female")
		game.char_body = "m"; game.save_settings()
		return true
	return false
