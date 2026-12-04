extends SceneTree
## Fast M23 verification (runs _m23_world_weather_tests headless in ~5s).
## Run: godot --headless --path . -s tools/dbg/m23_verify.gd -- --single --seed=1337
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
	await main._m23_world_weather_tests(main.world.local_player)
	quit()
