extends Node
## Global state, networking and shared helpers (autoload "Game").

signal players_changed
signal connection_failed(reason: String)
signal connected_ok
signal chat_received(from: String, text: String, color: Color)

const VERSION := "23"   # --- M21: character appearance (female/male), per-tool FP arms, remote action animations, polish
const PORT := 7777
const MAX_PLAYERS := 8
const CELL := 2.0
const LEVEL_H := 3.0
const SEA_FLOOR := -28.0

const PLAYER_COLORS := [Color(0.85, 0.3, 0.25), Color(0.25, 0.55, 0.9), Color(0.3, 0.75, 0.35), Color(0.95, 0.75, 0.2),
	Color(0.7, 0.35, 0.85), Color(0.95, 0.5, 0.15), Color(0.2, 0.8, 0.8), Color(0.9, 0.9, 0.9)]

var player_name := "Моряк"
var players := {}          # peer_id -> {name, color}
var world_seed := 1337
var new_world := true
var save_slot := "world1"
var mode := "single"        # single | host | client
var join_ip := "127.0.0.1"
var mouse_sens := 0.0025
var dedicated := false      # headless server without a local player
var port := PORT
var kick_reason := ""
var last_mode := ""
# graphics / audio settings
var quality := 2           # 0 low, 1 medium, 2 high, 3 ultra
var view_dist := 1.0       # multiplier for draw distances
var fov := 75.0
var volume := 0.8
var fullscreen := false
var show_fps := false
# --- M20 UI: audio channel sliders, UI scale and rebindable keybinds
var sfx_vol := 1.0
var music_vol := 1.0
var ui_scale := 1.0
const KEYBIND_ORDER := [
	["move_fwd", "Идти вперёд"],
	["move_back", "Идти назад"],
	["move_left", "Идти влево"],
	["move_right", "Идти вправо"],
	["sprint", "Бег"],
	["jump", "Прыжок / всплыть"],
	["dive", "Нырнуть"],
	["interact", "Действие"],
	["station", "Окно станции"],
	["drop", "Выбросить предмет"],
	["inventory", "Инвентарь и крафт"],
	["build", "Меню строительства"],
	["rotate", "Повернуть постройку"],
	["journal", "Журнал"],
	["skills", "Навыки"],
	["map", "Карта"],
	["chat", "Чат (сеть)"],
]
const DEFAULT_KEYBINDS := {
	"move_fwd": KEY_W,
	"move_back": KEY_S,
	"move_left": KEY_A,
	"move_right": KEY_D,
	"sprint": KEY_SHIFT,
	"jump": KEY_SPACE,
	"dive": KEY_CTRL,
	"interact": KEY_E,
	"station": KEY_F,
	"drop": KEY_Q,
	"inventory": KEY_TAB,
	"build": KEY_B,
	"rotate": KEY_R,
	"journal": KEY_J,
	"skills": KEY_K,
	"map": KEY_M,
	"chat": KEY_ENTER,
}
var keybinds := DEFAULT_KEYBINDS.duplicate()
# --- end M20 UI
# --- M21 char: character appearance (body m/f, skin tone 0..3, hair color 0..3)
const SKIN_TONES := [Color(1.06, 1.00, 0.94), Color(0.96, 0.88, 0.80), Color(0.76, 0.62, 0.50), Color(0.50, 0.37, 0.28)]
const SKIN_NAMES := ["Светлая", "Загорелая", "Смуглая", "Тёмная"]
const HAIR_COLORS := [Color(0.22, 0.14, 0.09), Color(0.10, 0.09, 0.08), Color(0.68, 0.52, 0.28), Color(0.55, 0.22, 0.12)]
const HAIR_NAMES := ["Каштан", "Чёрные", "Русые", "Рыжие"]
var char_body := "m"
var char_skin := 1
var char_hair := 0
# --- end M21 char
signal settings_changed
var time_offset := 0.0      # server_time = local ticks + offset

var _mesh_cache := {}
var _scene_cache := {}
# --- M17 net: clock slewing, network statistics (tests), test hooks
var _clock_slew := 0.0      # clock correction still to be applied (s), see set_server_time
const CLOCK_SLEW_RATE := 0.05   # at most 50 ms of correction per second
const NET_MTU := 1392       # ENet's default MTU: unreliable packets above it are fragmented (and lost together)
const NET_CHUNK := 1100     # byte budget of one unreliable state packet's payload
var net_stats_on := false   # count / size every replicated state packet (set by the test harness)
var net_test_hooks := false # allow the test-only server RPCs (rq_net_test); set by the test harness only
var net_stats := {}         # tag -> [packets, bytes, max bytes, packets over the MTU]
var _net_stats_acc := 0.0
var _net_stats_t0 := 0.0
# --- end M17 net

func _ready() -> void:
	multiplayer.peer_connected.connect(_on_peer_connected)
	multiplayer.peer_disconnected.connect(_on_peer_disconnected)
	multiplayer.connected_to_server.connect(_on_connected)
	multiplayer.connection_failed.connect(func(): connection_failed.emit("Не удалось подключиться"))
	multiplayer.server_disconnected.connect(_on_server_gone)
	load_settings()

# --- M17 net: clock slew and the periodic statistics line (tests only)
func _process(dt: float) -> void:
	if _clock_slew != 0.0:
		var step := clampf(_clock_slew, -CLOCK_SLEW_RATE * dt, CLOCK_SLEW_RATE * dt)
		time_offset += step
		_clock_slew -= step
	if net_stats_on and not net_stats.is_empty():
		_net_stats_acc += dt
		if _net_stats_acc >= 10.0:
			_net_stats_acc = 0.0
			print("NETSTAT ", net_stats_text())

## Note one outgoing state packet (`args` as passed to the RPC) for the statistics. Cheap no-op unless enabled.
func net_note(tag: String, args: Array) -> void:
	if not net_stats_on: return
	if _net_stats_t0 == 0.0: _net_stats_t0 = Time.get_ticks_msec() / 1000.0
	var n := var_to_bytes(args).size() + 8   # ~ the RPC packet: encoded arguments + call header
	var e: Array = net_stats.get(tag, [0, 0, 0, 0])
	e[0] += 1; e[1] += n; e[2] = maxi(e[2], n)
	if n > NET_MTU: e[3] += 1
	net_stats[tag] = e

func net_stats_text() -> String:
	var secs := maxf(Time.get_ticks_msec() / 1000.0 - _net_stats_t0, 0.001)
	var parts := []
	var over := 0
	for tag in net_stats:
		var e: Array = net_stats[tag]
		over += int(e[3])
		parts.append("%s: %d pkts %.1f KB/s max %d B over-MTU %d" % [tag, e[0], float(e[1]) / 1024.0 / secs, e[2], e[3]])
	return "over-MTU total %d | %s" % [over, ", ".join(parts)]
# --- end M17 net

# ------------------------------------------------------------------ time
func now() -> float:
	return Time.get_ticks_msec() / 1000.0 + time_offset

func set_server_time(t: float) -> void:
	# --- M17 net: the server's stamp is half a round trip old when it gets here, and small corrections are
	# slewed in over a few seconds (no visible jumps in clock-driven motion: debris, waves, rafts, cooking)
	var local := Time.get_ticks_msec() / 1000.0
	var rtt := ping_ms()
	# (ENet starts every peer at a 500 ms guess until it has measured: only trust a believable round trip)
	var off := t + (float(rtt) / 2000.0 if rtt > 0 and rtt < 400 else 0.0) - local
	_clock_slew = 0.0
	if absf(off - time_offset) > 0.5:
		time_offset = off
	else:
		_clock_slew = off - time_offset

# ------------------------------------------------------------------ networking
func host(single := false, dedicated_ := false) -> int:
	mode = "single" if single else "host"
	dedicated = dedicated_
	kick_reason = ""
	var peer := ENetMultiplayerPeer.new()
	var err := OK
	if single:
		# offline: no sockets needed
		multiplayer.multiplayer_peer = OfflineMultiplayerPeer.new()
	else:
		err = peer.create_server(port, MAX_PLAYERS)
		if err != OK:
			return err
		multiplayer.multiplayer_peer = peer
	players.clear()
	if not dedicated:
		players[1] = {"name": player_name, "color": 0, "look": my_look()}   # --- M21 char
	last_mode = mode
	return OK

## "1.2.3.4" or "1.2.3.4:7777" or "[::1]:7777"
static func parse_address(addr: String) -> Array:
	addr = addr.strip_edges()
	var p := PORT
	var h := addr
	if addr.begins_with("["):
		var e := addr.find("]")
		h = addr.substr(1, e - 1)
		if addr.substr(e + 1).begins_with(":"): p = int(addr.substr(e + 2))
	elif addr.count(":") == 1:
		h = addr.get_slice(":", 0); p = int(addr.get_slice(":", 1))
	if h == "": h = "127.0.0.1"
	if p <= 0 or p > 65535: p = PORT
	return [h, p]

func join(ip: String) -> int:
	mode = "client"
	dedicated = false
	kick_reason = ""
	join_ip = ip
	last_mode = mode
	var a := parse_address(ip)
	var peer := ENetMultiplayerPeer.new()
	var err := peer.create_client(a[0], a[1])
	if err != OK:
		return err
	multiplayer.multiplayer_peer = peer
	return OK

func leave() -> void:
	var mp := multiplayer.multiplayer_peer
	if mp is ENetMultiplayerPeer and (mp as ENetMultiplayerPeer).host:
		(mp as ENetMultiplayerPeer).host.flush()   # push the last reliable packets (character upload)
		if mode == "client": _leave_gracefully(mp as ENetMultiplayerPeer)   # --- M17 net
	if mp:
		mp.close()
	multiplayer.multiplayer_peer = OfflineMultiplayerPeer.new()
	players.clear()
	dedicated = false

## --- M17 net: a client's last requests (the final character upload, an action it took on its way out) must reach
## the server. Closing at once sends ENet's disconnect right behind them, and a server that gets both in one poll
## drops the not yet delivered packets with the peer. So: disconnect "later" (after the server acknowledged every
## queued reliable packet) and pump the connection until the server confirms, at most LEAVE_WAIT_MS.
const LEAVE_WAIT_MS := 1500
var last_leave_ms := -1     # how long the last graceful leave took (tests)

func _leave_gracefully(mp: ENetMultiplayerPeer) -> void:
	var sp: ENetPacketPeer = mp.get_peer(1)
	if sp == null or sp.get_state() != ENetPacketPeer.STATE_CONNECTED: return
	var t0 := Time.get_ticks_msec()
	sp.peer_disconnect_later()
	last_leave_ms = -1
	while Time.get_ticks_msec() - t0 < LEAVE_WAIT_MS:
		var ev: Array = mp.host.service(20)   # [type, peer, data, channel]; packets that still come in are dropped
		if int(ev[0]) == ENetConnection.EVENT_DISCONNECT or int(ev[0]) == ENetConnection.EVENT_ERROR or sp.get_state() == ENetPacketPeer.STATE_DISCONNECTED:
			last_leave_ms = Time.get_ticks_msec() - t0
			break
	log_line("left the server (graceful disconnect %d ms)" % last_leave_ms)

## round-trip time to the server (client) in ms, -1 if unknown
func ping_ms() -> int:
	var mp := multiplayer.multiplayer_peer
	if mode != "client" or not (mp is ENetMultiplayerPeer): return -1
	var pp: ENetPacketPeer = (mp as ENetMultiplayerPeer).get_peer(1)
	if pp == null: return -1
	return int(pp.get_statistic(ENetPacketPeer.PEER_ROUND_TRIP_TIME))

func is_server() -> bool:
	return multiplayer.is_server()

func my_id() -> int:
	return multiplayer.get_unique_id()

func _on_peer_connected(_id: int) -> void:
	pass

func _on_peer_disconnected(id: int) -> void:
	if players.has(id):
		var nm: String = players[id]["name"]
		players.erase(id)
		players_changed.emit()
		if is_server():
			_sync_players.rpc(players)
			system_chat("%s покинул(а) игру" % nm)
			log_line("player left: %s (%d)" % [nm, id])

func _on_connected() -> void:
	connected_ok.emit()

func _on_server_gone() -> void:
	connection_failed.emit(kick_reason if kick_reason != "" else "Соединение с сервером потеряно")

func log_line(t: String) -> void:
	if dedicated or OS.has_feature("dedicated_server") or DisplayServer.get_name() == "headless":
		print("[%s] %s" % [Time.get_time_string_from_system(), t])

@rpc("any_peer", "reliable")
func _register(pname: String, ver: String = "", look: Dictionary = {}) -> void:
	if not is_server():
		return
	var id := multiplayer.get_remote_sender_id()
	if ver != VERSION:
		_kick.rpc_id(id, "Версия сервера %s, у вас %s. Скачайте ту же версию игры." % [VERSION, ver if ver != "" else "старая"])
		_drop_later(id)
		return
	pname = pname.strip_edges().substr(0, 20)
	if pname == "": pname = "Моряк"
	var taken := []
	for p in players.values(): taken.append(p["name"])
	var base := pname; var k := 2
	while pname in taken:
		pname = "%s %d" % [base, k]; k += 1
	var used := []
	for p in players.values(): used.append(p["color"])
	var c := 0
	while c in used and c < PLAYER_COLORS.size() - 1: c += 1
	players[id] = {"name": pname, "color": c, "look": sanitize_look(look)}   # --- M21 char
	_sync_players.rpc(players)
	players_changed.emit()
	system_chat("%s присоединился(ась)" % pname)
	log_line("player joined: %s (%d), online %d" % [pname, id, players.size()])

func _drop_later(id: int) -> void:
	await get_tree().create_timer(0.5).timeout
	var mp := multiplayer.multiplayer_peer
	if mp is ENetMultiplayerPeer: (mp as ENetMultiplayerPeer).disconnect_peer(id)

@rpc("authority", "reliable")
func _kick(reason: String) -> void:
	kick_reason = reason

@rpc("authority", "reliable", "call_local")
func _sync_players(p: Dictionary) -> void:
	players = p
	players_changed.emit()

# ------------------------------------------------------------------ chat
func send_chat(text: String) -> void:
	text = text.strip_edges().substr(0, 160)
	if text == "": return
	rq_chat.rpc_id(1, text)

@rpc("any_peer", "reliable", "call_local")
func rq_chat(text: String) -> void:
	if not is_server(): return
	var id := multiplayer.get_remote_sender_id()
	if id == 0: id = 1
	if not players.has(id): return
	text = text.strip_edges().substr(0, 160)
	if text == "": return
	log_line("chat %s: %s" % [players[id]["name"], text])
	chat_msg.rpc(players[id]["name"], text, int(players[id]["color"]))

func system_chat(text: String) -> void:
	if is_server(): chat_msg.rpc("", text, -1)

@rpc("authority", "reliable", "call_local")
func chat_msg(from: String, text: String, color: int) -> void:
	var c: Color = Color(1.0, 0.9, 0.55) if color < 0 else PLAYER_COLORS[color % PLAYER_COLORS.size()]
	chat_received.emit(from, text, c)

func broadcast_players() -> void:
	if is_server() and mode == "host":
		_sync_players.rpc(players)

func player_color(id: int) -> Color:
	if players.has(id):
		return PLAYER_COLORS[int(players[id]["color"]) % PLAYER_COLORS.size()]
	return Color.WHITE

func player_label(id: int) -> String:
	return players[id]["name"] if players.has(id) else "?"

# --- M21 char: appearance helpers (saved in settings.cfg, replicated in players[id]["look"])
static func sanitize_look(d: Variant) -> Dictionary:
	var src: Dictionary = d if d is Dictionary else {}
	var bd: String = "f" if str(src.get("body", "m")) == "f" else "m"
	var sk: int = clampi(int(src.get("skin", 1)), 0, SKIN_TONES.size() - 1)
	var hr: int = clampi(int(src.get("hair", 0)), 0, HAIR_COLORS.size() - 1)
	return {"body": bd, "skin": sk, "hair": hr}

func my_look() -> Dictionary:
	return sanitize_look({"body": char_body, "skin": char_skin, "hair": char_hair})

func player_look(id: int) -> Dictionary:
	if players.has(id) and (players[id] as Dictionary).has("look"):
		return sanitize_look(players[id]["look"])
	if id == my_id(): return my_look()
	return sanitize_look({})
# --- end M21 char

# ------------------------------------------------------------------ models
func model_scene(name: String) -> PackedScene:
	if not _scene_cache.has(name):
		_scene_cache[name] = load("res://assets/models/%s.glb" % name)
	return _scene_cache[name]

func model_mesh(name: String) -> Mesh:
	## Single-mesh model (all parts joined in Blender).
	if _mesh_cache.has(name):
		return _mesh_cache[name]
	var inst := model_scene(name).instantiate()
	var mesh: Mesh = null
	for n in _all_children(inst):
		if n is MeshInstance3D:
			mesh = n.mesh
			break
	inst.free()
	_mesh_cache[name] = mesh
	return mesh

const SWIM_SHADER := preload("res://shaders/swim.gdshader")
const SWIM_KINDS := {
	"shark": [0, 0.09, 4.5, 2.2], "hammerhead": [0, 0.08, 4.0, 2.2], "barracuda": [0, 0.07, 7.0, 2.6],
	"fish": [0, 0.08, 9.0, 2.5], "eel": [2, 0.07, 5.0, 6.0], "snake": [2, 0.06, 6.0, 7.0],
	"ray": [1, 0.13, 2.2, 2.4], "turtle": [1, 0.12, 1.7, 0.5],
	# --- M17 apex: a heavy, slow-finned grouper; the octopus uses the tentacle mode (3): amp is the arm-tip wave
	"grouper": [0, 0.045, 2.6, 2.0], "octopus": [3, 0.035, 1.0, 1.6],
	# --- M19 reef: reef fish (cosmetic schools, scripts/reef_life.gd): small fish beat fast, the parrotfish rows slowly
	"damselfish": [0, 0.09, 13.0, 2.6], "butterflyfish": [0, 0.07, 10.0, 2.4], "parrotfish": [0, 0.06, 6.0, 2.3],
	# --- M19 hazards: the lionfish hovers, its tail and fin fans ripple slowly
	"lionfish": [0, 0.06, 3.2, 2.2],
	# --- M22 fauna: vertical tail fluke stroke (mode 4) for cetaceans
	"dolphin": [4, 0.14, 5.5, 2.2], "whale": [4, 0.55, 1.4, 2.0]}
var _swim_mat_cache := {}

## Per-surface swim materials for a creature mesh (cached per model).
func swim_materials(kind: String) -> Array:
	if _swim_mat_cache.has(kind): return _swim_mat_cache[kind]
	var mesh := model_mesh(kind)
	var out := []
	if mesh == null or not SWIM_KINDS.has(kind):
		_swim_mat_cache[kind] = out
		return out
	var cfg: Array = SWIM_KINDS[kind]
	var ab := mesh.get_aabb()
	var hl: float = maxf(absf(ab.position.z), absf(ab.end.z))
	var hw: float = maxf(absf(ab.position.x), absf(ab.end.x))
	var size: float = hl * 2.0 if cfg[0] != 1 else hw * 2.0
	for i in mesh.get_surface_count():
		var src := mesh.surface_get_material(i)
		var m := ShaderMaterial.new()
		m.shader = SWIM_SHADER
		if src is BaseMaterial3D:
			var b := src as BaseMaterial3D
			m.set_shader_parameter("albedo", b.albedo_color)
			if b.albedo_texture:
				m.set_shader_parameter("albedo_tex", b.albedo_texture); m.set_shader_parameter("has_tex", true)
			m.set_shader_parameter("roughness", b.roughness)
			m.set_shader_parameter("metallic", b.metallic)
			if b.emission_enabled: m.set_shader_parameter("emission", b.emission * b.emission_energy_multiplier)
		m.set_shader_parameter("mode", cfg[0])
		m.set_shader_parameter("amp", cfg[1] * size)
		m.set_shader_parameter("freq", cfg[2])
		m.set_shader_parameter("wave", cfg[3])
		m.set_shader_parameter("half_len", maxf(hl, 0.05))
		m.set_shader_parameter("half_wid", maxf(hw, 0.05))
		out.append(m)
	_swim_mat_cache[kind] = out
	return out

func apply_swim(mi: GeometryInstance3D, kind: String) -> void:
	var mats := swim_materials(kind)
	if mi is MeshInstance3D:
		for i in mats.size(): (mi as MeshInstance3D).set_surface_override_material(i, mats[i])
	elif mi is MultiMeshInstance3D and mats.size() > 0:
		mi.material_override = mats[0] if mats.size() == 1 else null

func model_instance(name: String) -> Node3D:
	return model_scene(name).instantiate()

func _all_children(n: Node) -> Array:
	var out := []
	for c in n.get_children():
		out.append(c)
		out.append_array(_all_children(c))
	return out

# ------------------------------------------------------------------ audio
## Everything audible is a client-side cosmetic: nothing here runs on the dedicated server.
## One-shots go through sfx(): random variants, a per-kind rate limit, distance culling and a cap on
## live players (the quietest / farthest sound gives way). 3D sounds and the weather loops play on the
## "World" bus, which gets a low-pass while the camera is under water; 2D one-shots (interface, the
## player's own body) stay clear on Master, and music plays on its own "Music" bus.
const SFX_VARIANTS := {"step_sand": 3, "step_grass": 3, "step_rock": 3, "step_wood": 3, "step_water": 3,
	"chop_wood": 3, "hit_stone": 2, "hammer_build": 2, "swim_stroke": 2, "boar_grunt": 2, "goat_bleat": 2, "gull_cry": 2}
## minimum seconds between two one-shots of the same kind (name before the variant number)
const SFX_GAP := {"gull_cry": 2.5, "boar_grunt": 0.8, "goat_bleat": 0.8, "crab_click": 0.5, "boar_squeal": 0.3,
	"notify": 0.5, "menu_open": 0.08, "thunder": 0.5, "surface_gasp": 2.0, "dive_splash": 0.4, "bow_draw": 0.2}
const SFX_GAP_DEFAULT := 0.035
const SFX_MAX := 24           # one-shot players alive at once
var _streams := {}
var _loop_streams := {}
var sfx_volume := 0.0
var _sfx_live: Array = []     # [player, loudness at the listener (dB), start time]
var _sfx_last := {}           # kind -> last start time (s)
var _audio_ready := false
var _muffle_fx: AudioEffectLowPassFilter
var _muffle_bus := -1
var _muffle := 0.0

func stream(name: String) -> AudioStream:
	if not _streams.has(name):
		_streams[name] = load("res://assets/sounds/%s.wav" % name)
	return _streams[name]

func _audio_setup() -> void:
	if _audio_ready: return
	_audio_ready = true
	_muffle_bus = AudioServer.get_bus_index("World")
	if _muffle_bus < 0:
		_muffle_bus = AudioServer.bus_count
		AudioServer.add_bus(_muffle_bus)
		AudioServer.set_bus_name(_muffle_bus, "World")
		AudioServer.set_bus_send(_muffle_bus, "Master")
	_muffle_fx = AudioEffectLowPassFilter.new()
	_muffle_fx.cutoff_hz = 20000.0
	_muffle_fx.resonance = 0.4
	AudioServer.add_bus_effect(_muffle_bus, _muffle_fx)
	AudioServer.set_bus_effect_enabled(_muffle_bus, AudioServer.get_bus_effect_count(_muffle_bus) - 1, false)
	if AudioServer.get_bus_index("Music") < 0:
		var m := AudioServer.bus_count
		AudioServer.add_bus(m)
		AudioServer.set_bus_name(m, "Music")
		AudioServer.set_bus_send(m, "Master")

## Under-water muffling of the World bus, 0 = clear .. 1 = fully under water.
func set_muffle(amount: float) -> void:
	if dedicated: return
	_audio_setup()
	amount = clampf(amount, 0.0, 1.0)
	if absf(amount - _muffle) < 0.002 and (amount > 0.0) == (_muffle > 0.0): return
	_muffle = amount
	var fx := AudioServer.get_bus_effect_count(_muffle_bus) - 1
	_muffle_fx.cutoff_hz = 20000.0 * pow(900.0 / 20000.0, amount)
	AudioServer.set_bus_effect_enabled(_muffle_bus, fx, amount > 0.01)

## Play a one-shot. `name` may be a variant group ("chop_wood" -> chop_wood1..3). With a Vector3
## `pos` it is a 3D sound heard up to `max_dist` metres. Returns the player, or null when it was
## dropped (dedicated server, rate limit, out of range, or quieter than everything already playing).
func sfx(name: String, pos: Variant = null, vol_db := 0.0, pitch_var := 0.1, max_dist := 70.0) -> Node:
	if dedicated: return null
	var tree := get_tree()
	if tree == null or tree.current_scene == null: return null
	_audio_setup()
	var kind := name
	if SFX_VARIANTS.has(name): name = "%s%d" % [name, randi() % int(SFX_VARIANTS[name]) + 1]
	var now_s := Time.get_ticks_msec() / 1000.0
	var gap: float = SFX_GAP.get(kind, SFX_GAP_DEFAULT)
	if now_s - float(_sfx_last.get(kind, -100.0)) < gap: return null
	var unit := clampf(max_dist / 11.7, 1.5, 6.0)
	var loud := vol_db
	if pos is Vector3:
		var cam := get_viewport().get_camera_3d()
		if cam:
			var d: float = cam.global_position.distance_to(pos)
			if d > max_dist: return null
			loud -= 20.0 * log(maxf(d / unit, 1.0)) / log(10.0)
	if not _sfx_make_room(loud, now_s): return null
	_sfx_last[kind] = now_s
	var st := stream(name)
	if st == null: return null
	var p: Node
	if pos is Vector3:
		var p3 := AudioStreamPlayer3D.new()
		p3.unit_size = unit
		p3.max_distance = max_dist
		p3.volume_db = vol_db + sfx_volume
		p3.pitch_scale = 1.0 + randf_range(-pitch_var, pitch_var)
		p3.stream = st
		p3.bus = &"World"
		tree.current_scene.add_child(p3)
		p3.global_position = pos
		p3.play()
		p = p3
	else:
		var p2 := AudioStreamPlayer.new()
		p2.volume_db = vol_db + sfx_volume
		p2.pitch_scale = 1.0 + randf_range(-pitch_var, pitch_var)
		p2.stream = st
		if kind == "thunder": p2.bus = &"World"
		tree.current_scene.add_child(p2)
		p2.play()
		p = p2
	p.finished.connect(p.queue_free)
	_sfx_live.append([p, loud, now_s])
	return p

## Keep at most SFX_MAX one-shots alive: a new sound replaces the quietest one (older sounds count
## as quieter, they are mostly faded out), or is dropped if it would be the quietest itself.
func _sfx_make_room(loud: float, now_s: float) -> bool:
	for i in range(_sfx_live.size() - 1, -1, -1):
		var n = _sfx_live[i][0]
		if not is_instance_valid(n) or (n as Node).is_queued_for_deletion(): _sfx_live.remove_at(i)
	if _sfx_live.size() < SFX_MAX: return true
	var lo := -1
	var lo_v := 1e9
	for i in _sfx_live.size():
		var e: Array = _sfx_live[i]
		var v: float = float(e[1]) - (now_s - float(e[2])) * 8.0
		if v < lo_v: lo_v = v; lo = i
	if lo < 0 or lo_v >= loud: return false
	var victim: Node = _sfx_live[lo][0]
	_sfx_live.remove_at(lo)
	victim.queue_free()
	return true

func _loop_stream(name: String) -> AudioStreamWAV:
	if not _loop_streams.has(name):
		var s: AudioStreamWAV = stream(name).duplicate()
		s.loop_mode = AudioStreamWAV.LOOP_FORWARD
		s.loop_begin = 0
		s.loop_end = int(s.get_length() * s.mix_rate)
		_loop_streams[name] = s
	return _loop_streams[name]

## Non-positional looping player (ambience). Not added to the tree: the caller does that.
func loop_player(name: String, vol_db: float) -> AudioStreamPlayer:
	if not dedicated: _audio_setup()
	var p := AudioStreamPlayer.new()
	p.stream = _loop_stream(name)
	p.volume_db = vol_db
	p.autoplay = true
	p.bus = &"World"
	return p

## Positional looping player (campfire crackle and the like). Not started: the caller plays it.
func loop_player_3d(name: String, vol_db: float, max_dist: float) -> AudioStreamPlayer3D:
	if not dedicated: _audio_setup()
	var p := AudioStreamPlayer3D.new()
	p.stream = _loop_stream(name)
	p.volume_db = vol_db
	p.max_distance = max_dist
	p.unit_size = clampf(max_dist / 8.0, 1.0, 6.0)
	p.bus = &"World"
	return p

# ------------------------------------------------------------------ settings
# --- M20 UI: keybind helpers (rebindable controls, saved in settings.cfg)
func key_of(action: String) -> int:
	return int(keybinds.get(action, DEFAULT_KEYBINDS.get(action, KEY_NONE)))

func key_name(action: String) -> String:
	var kc := key_of(action)
	match kc:
		KEY_SPACE: return "Пробел"
		KEY_SHIFT: return "Shift"
		KEY_CTRL: return "Ctrl"
		KEY_ALT: return "Alt"
		KEY_TAB: return "Tab"
		KEY_ENTER, KEY_KP_ENTER: return "Enter"
		KEY_ESCAPE: return "Esc"
	var s := OS.get_keycode_string(kc)
	return s if s != "" else "?"

func matches_key(action: String, keycode: int) -> bool:
	var kc := key_of(action)
	if action == "chat" and kc == KEY_ENTER and keycode == KEY_KP_ENTER: return true
	if action == "inventory" and kc == KEY_TAB and keycode == KEY_I: return true
	return keycode == kc

func is_action_down(action: String) -> bool:
	var kc := key_of(action)
	if kc == KEY_NONE: return false
	return Input.is_key_pressed(kc)

func set_keybind(action: String, keycode: int) -> void:
	if not DEFAULT_KEYBINDS.has(action) or keycode == KEY_NONE or keycode == KEY_ESCAPE: return
	var old_kc := key_of(action)
	for other in keybinds:
		if other != action and int(keybinds[other]) == keycode:
			keybinds[other] = old_kc
	keybinds[action] = keycode
	save_settings()
	apply_system_settings()

func reset_keybinds() -> void:
	keybinds = DEFAULT_KEYBINDS.duplicate()
	save_settings()
	apply_system_settings()
# --- end M20 UI

func load_settings() -> void:
	var cf := ConfigFile.new()
	if cf.load("user://settings.cfg") == OK:
		player_name = cf.get_value("p", "name", player_name)
		join_ip = cf.get_value("p", "ip", join_ip)
		mouse_sens = cf.get_value("p", "sens", mouse_sens)
		quality = int(cf.get_value("g", "quality", quality))
		view_dist = float(cf.get_value("g", "view", view_dist))
		fov = float(cf.get_value("g", "fov", fov))
		volume = float(cf.get_value("g", "volume", volume))
		fullscreen = bool(cf.get_value("g", "fullscreen", fullscreen))
		show_fps = bool(cf.get_value("g", "fps", show_fps))
		# --- M20 UI: optional new settings (old settings.cfg keeps defaults)
		sfx_vol = clampf(float(cf.get_value("a", "sfx", sfx_vol)), 0.0, 1.0)
		music_vol = clampf(float(cf.get_value("a", "music", music_vol)), 0.0, 1.0)
		ui_scale = clampf(float(cf.get_value("u", "scale", ui_scale)), 0.8, 1.3)
		keybinds = DEFAULT_KEYBINDS.duplicate()
		if cf.has_section("keys"):
			for act in DEFAULT_KEYBINDS:
				var kc := int(cf.get_value("keys", act, DEFAULT_KEYBINDS[act]))
				if kc != KEY_NONE and kc != KEY_ESCAPE:
					keybinds[act] = kc
		# --- M21 char: appearance choice (optional, defaults for older settings.cfg)
		char_body = "f" if str(cf.get_value("char", "body", char_body)) == "f" else "m"
		char_skin = clampi(int(cf.get_value("char", "skin", char_skin)), 0, SKIN_TONES.size() - 1)
		char_hair = clampi(int(cf.get_value("char", "hair", char_hair)), 0, HAIR_COLORS.size() - 1)
	apply_system_settings()

func apply_system_settings() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(max(volume, 0.0001)))
	# --- M20 UI: channel volumes + UI scale
	sfx_volume = linear_to_db(maxf(sfx_vol, 0.0001)) if sfx_vol > 0.001 else -80.0
	var wb := AudioServer.get_bus_index("World")
	if wb >= 0: AudioServer.set_bus_volume_db(wb, sfx_volume)
	var mb := AudioServer.get_bus_index("Music")
	if mb >= 0: AudioServer.set_bus_volume_db(mb, linear_to_db(maxf(music_vol, 0.0001)) if music_vol > 0.001 else -80.0)
	if DisplayServer.get_name() != "headless":
		var want := DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED
		if DisplayServer.window_get_mode() != want and (fullscreen or DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN):
			DisplayServer.window_set_mode(want)
	if get_tree() and get_tree().root:
		get_tree().root.content_scale_factor = clampf(ui_scale, 0.8, 1.3)
	settings_changed.emit()

func save_settings() -> void:
	var cf := ConfigFile.new()
	cf.set_value("p", "name", player_name)
	cf.set_value("p", "ip", join_ip)
	cf.set_value("p", "sens", mouse_sens)
	cf.set_value("g", "quality", quality)
	cf.set_value("g", "view", view_dist)
	cf.set_value("g", "fov", fov)
	cf.set_value("g", "volume", volume)
	cf.set_value("g", "fullscreen", fullscreen)
	cf.set_value("g", "fps", show_fps)
	# --- M20 UI
	cf.set_value("a", "sfx", sfx_vol)
	cf.set_value("a", "music", music_vol)
	cf.set_value("u", "scale", ui_scale)
	for act in DEFAULT_KEYBINDS:
		cf.set_value("keys", act, key_of(act))
	# --- M21 char
	cf.set_value("char", "body", char_body)
	cf.set_value("char", "skin", char_skin)
	cf.set_value("char", "hair", char_hair)
	cf.save("user://settings.cfg")
