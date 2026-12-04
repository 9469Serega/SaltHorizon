extends Node3D
## Purely cosmetic seagulls that circle around the local player (client-side only).
## Each bird alternates a few wing beats with long glides (wings held in a slight dihedral)
## and banks into its turn like a real bird; climbing birds flap sooner.

const BEAT_HZ := 2.6       # gull wing-beat frequency
const GLIDE_WING := 0.12   # wing angle held while gliding (slight dihedral)

var birds := []
var _cry_t := 4.0          # seconds to the next cry (one random bird, 3D, rate-limited in Game.sfx)

func _ready() -> void:
	if Game.dedicated:
		set_process(false)
		return
	for i in 5:
		var b: Node3D = Game.model_instance("seagull")
		add_child(b)
		birds.append({"n": b, "a": randf() * TAU, "r": randf_range(14, 30), "h": randf_range(12, 22), "s": randf_range(0.25, 0.45),
			"wl": b.find_child("wing_l", true, false), "wr": b.find_child("wing_r", true, false),
			"ph": 0.0, "hz": randf_range(0.9, 1.1), "flap": randf() < 0.4, "beats": randi_range(2, 5),
			"glide": randf_range(0.5, 4.0), "wing": GLIDE_WING, "yaw": 0.0, "yr": 0.0, "bank": 0.0,
			"t": randf() * 20.0, "init": false})

func _process(dt: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null or dt <= 0.0: return
	var c := cam.global_position
	var kk := 1.0 - exp(-dt * 4.0)
	for b in birds:
		var n: Node3D = b["n"]
		var s: float = b["s"]
		var a: float = b["a"] + dt * s
		b["a"] = a
		var t: float = b["t"] + dt
		b["t"] = t
		var r: float = b["r"]
		var h: float = b["h"]
		var vy := cos(a * 2.0) * 3.0 * s     # climb rate of the altitude wave
		var p := Vector3(c.x + cos(a) * r, h + sin(a * 2.0) * 1.5, c.z + sin(a) * r)
		var prev := n.global_position
		var d := p - prev
		var v := Vector2(d.x, d.z).length() / dt
		# heading follows the actual motion (the circle centre travels with the camera)
		var yaw: float = b["yaw"]
		if not b["init"]:
			b["init"] = true
			yaw = atan2(sin(a), -cos(a)); v = 0.0
		elif v > 0.05 and v < 60.0:
			yaw = lerp_angle(yaw, atan2(-d.x, -d.z), 1.0 - exp(-dt * 5.0))
		var yr: float = lerpf(b["yr"], clampf(wrapf(yaw - float(b["yaw"]), -PI, PI) / dt, -2.0, 2.0), kk)
		b["yaw"] = yaw
		b["yr"] = yr
		# coordinated turn: tan(bank) = v * omega / g (+ = left wing down, into a left turn)
		var bank_to := atan(clampf(v, 0.0, 20.0) * yr / 9.8)
		# wing beats, then a glide
		var ph: float = b["ph"]
		var wing: float = b["wing"]
		var bob := 0.0
		if b["flap"]:
			ph += dt * TAU * BEAT_HZ * float(b["hz"])
			if ph >= TAU * float(b["beats"]):
				ph = 0.0
				b["flap"] = false
				b["glide"] = randf_range(2.0, 6.0)
				wing = GLIDE_WING
			else:
				# quick powerful downstroke, slower recovery
				var w := ph - 0.35 * sin(ph)
				wing = GLIDE_WING + 0.6 * sin(w)
				bob = -sin(w) * 0.05          # body lifts as the wings beat down
		else:
			b["glide"] = float(b["glide"]) - dt * (1.0 + maxf(vy, 0.0) * 1.5)
			if b["glide"] <= 0.0:
				b["flap"] = true
				b["beats"] = randi_range(2, 5)
				ph = 0.0
			else:
				# wings held, small trimming in the air currents
				wing = lerpf(wing, GLIDE_WING + sin(t * 1.3) * 0.04, 1.0 - exp(-dt * 6.0))
				bank_to += sin(t * 0.6) * 0.06
		b["ph"] = ph
		b["wing"] = wing
		var bank: float = lerpf(b["bank"], clampf(bank_to, -0.7, 0.7), kk)
		b["bank"] = bank
		n.global_position = p + Vector3(0.0, bob, 0.0)
		n.rotation = Vector3(clampf(vy * 0.08, -0.2, 0.2), yaw, bank)
		if b["wl"]: b["wl"].rotation.z = wing
		if b["wr"]: b["wr"].rotation.z = -wing
	_cries(dt, c)

## Now and then one of the birds cries: distant 3D calls, rarer at sea and in storms, none at night
## or while the camera is under water.
func _cries(dt: float, cp: Vector3) -> void:
	_cry_t -= dt
	if _cry_t > 0.0 or birds.is_empty(): return
	var w = get_parent()
	var stormy: float = w.storm if w and "storm" in w else 0.0
	_cry_t = randf_range(7.0, 18.0) * (1.0 + stormy * 2.0)
	if w and w.has_method("is_night") and w.is_night(): return
	if cp.y < Waves.height(cp.x, cp.z, Game.now()): return
	var near_land: bool = w != null and w.has_method("island_near") and w.island_near(cp, 120.0) != null
	if not near_land and randf() < 0.6: return
	var b: Dictionary = birds[randi() % birds.size()]
	Game.sfx("gull_cry", (b["n"] as Node3D).global_position, -4.0, 0.05, 90.0)
