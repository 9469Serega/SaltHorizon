extends SceneTree
## Fast M24 verification (runs _m24_build_comfort_tests headless in ~5s).
var main: Node
var ran := false

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(_dt: float) -> bool:
	if ran: return false
	var w = main.get("world")
	var h = main.get("hud")
	if w != null and h != null and h.player != null and w.ready_for_play:
		ran = true
		_run()
	return false

func _run() -> void:
	await main._m24_build_comfort_tests(main.world.local_player)
	quit()
