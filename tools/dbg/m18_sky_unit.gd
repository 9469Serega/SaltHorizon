extends SceneTree
## M18 sky: the sky / mist / bolt shaders alone (crash and compile checks, quick looks).
##   xvfb-run -a -s "-screen 0 640x360x24" godot --path . --resolution 640x360 -s tools/dbg/m18_sky_unit.gd -- OUT [sky|mist|bolt]
var out := "/tmp/m18_sky_unit"
var what := "sky"
var f := 0
var cam: Camera3D
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: out = a[0]
	if a.size() > 1: what = a[1]
	DirAccess.make_dir_recursive_absolute(out)
	var w := Node3D.new(); get_root().add_child(w)
	var we := WorldEnvironment.new(); var e := Environment.new()
	e.background_mode = Environment.BG_SKY
	var sky := Sky.new()
	var sm := ShaderMaterial.new(); sm.shader = load("res://shaders/sky.gdshader")
	sm.set_shader_parameter("night", 1.0 if what == "sky" else 0.0)
	sm.set_shader_parameter("moon_dir", Vector3(0.2, 0.3, -1).normalized())
	sm.set_shader_parameter("moon_bright", 0.8)
	sm.set_shader_parameter("moon_show", 1.0)
	sm.set_shader_parameter("sun_dir", Vector3(0.0, -0.5, 1).normalized())
	sm.set_shader_parameter("day", 0.0)
	print("UNIT sky material")
	sky.sky_material = sm; sky.radiance_size = Sky.RADIANCE_SIZE_128; sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL
	e.sky = sky; e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	we.environment = e; w.add_child(we)
	cam = Camera3D.new(); cam.fov = 75; w.add_child(cam); cam.current = true
	cam.look_at_from_position(Vector3(0, 2, 0), Vector3(0.2, 2.3, -1))
	var fl := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(200, 200); fl.mesh = pm; w.add_child(fl)
	if what == "mist":
		var mm := ShaderMaterial.new(); mm.shader = load("res://shaders/mist.gdshader")
		mm.set_shader_parameter("amount", 1.0)
		var q := QuadMesh.new(); q.size = Vector2(2, 2)
		var mi := MeshInstance3D.new(); mi.mesh = q; mi.material_override = mm
		mi.custom_aabb = AABB(Vector3(-1e5, -1e5, -1e5), Vector3(2e5, 2e5, 2e5)); w.add_child(mi)
		print("UNIT mist")
	if what == "bolt":
		var fx = load("res://scripts/sky_fx.gd")
		var bm := ShaderMaterial.new(); bm.shader = load("res://shaders/bolt.gdshader")
		bm.set_shader_parameter("intensity", 1.0)
		var mi2 := MeshInstance3D.new(); mi2.mesh = fx._bolt_mesh(5); mi2.material_override = bm
		mi2.position = Vector3(0, 0, -900); w.add_child(mi2)
		cam.look_at_from_position(Vector3(0, 2, 0), Vector3(0, 150, -900))
		print("UNIT bolt")

func _process(_dt: float) -> bool:
	f += 1
	print("UNIT frame ", f)
	if f == 8:
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, what])
		return true
	return false
