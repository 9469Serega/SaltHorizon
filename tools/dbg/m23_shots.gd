extends SceneTree
## M23 in-game screenshot helper:
## 1) m23_waterspout.png: swirling storm waterspout over ocean + tide/weather compass
## 2) m23_spring_cave.png: freshwater waterfall spring pool on tropical island + kelp salad in hotbar
var main: Node
var phase := 0
var wait_frames := 0

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute("logs/m23_shots")
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _save_shot(name: String) -> void:
	var img := get_root().get_viewport().get_texture().get_image()
	img.save_png("logs/m23_shots/%s.png" % name)
	print("M23SHOT %s" % name)

func _process(_dt: float) -> bool:
	if wait_frames > 0:
		wait_frames -= 1
		return false
	var w = main.get("world")
	var h = main.get("hud")
	if phase == 0:
		if w != null and h != null and h.player != null and w.ready_for_play:
			var p = h.player
			p.add_item("kelp_leaf", 4); p.add_item("kelp_salad", 2)
			p._on_inv_changed()
			w.m23_weather_override = "storm"
			var base: Vector3 = p.global_position
			w.m23_spawn_spout(base + Vector3(0.0, 0.0, -48.0), 60.0)
			p.rotation.y = 0.0
			p.cam.rotation.x = 0.14
			phase = 1; wait_frames = 18
		return false
	if phase == 1:
		_save_shot("m23_waterspout")
		# Jump to freshwater spring pool in clear sunlight
		var p = h.player
		w.m23_spout_sync(false, Vector3.ZERO)
		w.m23_weather_override = "clear"
		w.storm = 0.0
		if not w.m23_springs.is_empty():
			var sp: Dictionary = w.m23_springs[0]
			var snode: Node3D = sp["node"]
			var fwd := -snode.global_transform.basis.z
			p.global_position = snode.global_position + fwd * 4.0 + Vector3(0.0, 1.3, 0.0)
			var look: Vector3 = snode.global_position + Vector3(0.0, 0.9, 0.0) - p.global_position
			p.rotation.y = atan2(-look.x, -look.z)
			p.cam.rotation.x = -0.18
		phase = 2; wait_frames = 18
		return false
	if phase == 2:
		_save_shot("m23_spring_pool")
		return true
	return false
