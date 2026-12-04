class_name CloudSky
extends ShaderMaterial
## Sky material with clouds; exposes the same colour properties the world script used
## on ProceduralSkyMaterial so the day/storm logic stays unchanged.

var sky_top_color := Color(0.22, 0.45, 0.78):
	set(v): sky_top_color = v; set_shader_parameter("top_color", v)
var sky_horizon_color := Color(0.68, 0.8, 0.9):
	set(v): sky_horizon_color = v; set_shader_parameter("horizon_color", v)
var ground_horizon_color := Color(0.68, 0.8, 0.9)
var ground_bottom_color := Color(0.05, 0.15, 0.25):
	set(v): ground_bottom_color = v; set_shader_parameter("ground_color", v)
var sun_angle_max := 20.0

func _init() -> void:
	shader = preload("res://shaders/sky.gdshader")
