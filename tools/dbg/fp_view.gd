extends SceneTree
# Renders the first-person arm (+ optional held item) as the player camera sees it.
func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var out: String = args[0]
	var hp := Vector3(float(args[1]), float(args[2]), float(args[3]))
	var root3 := Node3D.new(); get_root().add_child(root3)
	var env := WorldEnvironment.new(); var e := Environment.new()
	e.background_mode = Environment.BG_COLOR; e.background_color = Color(0.55, 0.7, 0.85)
	e.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; e.ambient_light_color = Color(0.6, 0.65, 0.7)
	env.environment = e; root3.add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-0.8, 0.6, 0); root3.add_child(sun)
	var cam := Camera3D.new(); cam.fov = 75; cam.near = 0.02; root3.add_child(cam); cam.current = true
	var holder := Node3D.new(); holder.position = hp; holder.rotation_degrees = Vector3(-25, 15, -10); cam.add_child(holder)
	var arm: Node3D = load("res://assets/models/fp_arm.glb").instantiate(); holder.add_child(arm)
	if args.size() > 4:
		var it: Node3D = load("res://assets/models/%s.glb" % args[4]).instantiate()
		it.position = Vector3(float(args[5]), float(args[6]), float(args[7]))
		it.rotation_degrees = Vector3(float(args[8]), float(args[9]), float(args[10]))
		holder.add_child(it)
	_out = out

var _out := ""
var _f := 0
func _process(_d: float) -> bool:
	_f += 1
	if _f == 6:
		get_root().get_texture().get_image().save_png(_out)
		return true
	return false
