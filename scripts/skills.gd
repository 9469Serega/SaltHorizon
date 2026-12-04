extends RefCounted
## --- M18 skills: player skills ("Навыки"): static data and helpers (preloaded as Skills where needed).
## Seven skills grow from doing the thing. A skill's level (1..10) follows from its experience alone: reaching
## level L takes LEVEL_XP[L - 1] in total, about 100 * (L - 1)^1.5 (100 for level 2, 2700 for level 10), so the
## first levels come within minutes and the tenth after hours of the same activity. Every bonus is 0 at level 1.
## The experience belongs to the character (player.skill_xp: id -> float), saved with it as "skills".

const ORDER := ["fitness", "swimming", "hunting", "fishing", "foraging", "crafting", "cooking"]
const INFO := {
	"fitness": {"name": "Выносливость", "src": "Опыт: ходьба, бег и дальние заплывы", "col": Color(0.95, 0.62, 0.3)},
	"swimming": {"name": "Плавание", "src": "Опыт: плавание; под водой — втрое быстрее", "col": Color(0.4, 0.78, 0.95)},
	"hunting": {"name": "Охота", "src": "Опыт: удары оружием по животным и рыбам, добыча", "col": Color(0.88, 0.36, 0.3)},
	"fishing": {"name": "Рыбалка", "src": "Опыт: улов на удочку и гарпуном, верши, ловушки", "col": Color(0.35, 0.6, 0.95)},
	"foraging": {"name": "Собирательство", "src": "Опыт: рубка, камень и руда, ягоды, устрицы, ящики, урожай", "col": Color(0.5, 0.82, 0.35)},
	"crafting": {"name": "Ремесло", "src": "Опыт: создание предметов, постройка и ремонт", "col": Color(0.85, 0.68, 0.42)},
	"cooking": {"name": "Кулинария", "src": "Опыт: костёр, вертел, коптильня, сушилка, блюда в котелке", "col": Color(0.95, 0.45, 0.22)},
}
const MAX_LEVEL := 10
const LEVEL_XP := [0.0, 100.0, 280.0, 520.0, 800.0, 1120.0, 1470.0, 1850.0, 2260.0, 2700.0]   # total to reach level i + 1
const XP_CAP := 2700.0
const XP_MAX_EVENT := 200.0   # the most one server message may give (a sanity bound for skill_gain)

# ------------------------------------------------------------------ experience
const XP_WALK_M := 0.015      # fitness, per metre walked
const XP_SPRINT_M := 0.035    # fitness, per metre sprinted
const XP_SWIM_M := 0.015      # fitness, per metre swum
const XP_SWIM_S := 0.12       # swimming, per second swimming at the surface (moving)
const XP_DIVE_S := 0.36       # swimming, per second under water
const XP_HIT := 2.0           # hunting, a weapon hit on a living animal / fish
const XP_ROD := 3.0           # fishing, a fish on the rod (a bite comes every 4-12 s: ~20 per minute of fishing)
const XP_TRAP := 3.0          # fishing, each catch taken out of a trap
const XP_SPEAR_FISH := 8.0    # fishing, a fish (ray, barracuda, eel, grouper) killed with a weapon
const XP_REPAIR := 1.0        # crafting, a repair with the hammer
const XP_COOK := 5.0          # cooking, each item taken off the spit / cooked at the campfire
const XP_SMOKE := 4.0         # cooking, each item from the smoker / drying rack
const XP_MEAL := 8.0          # cooking, a dish from the clay pot
const KILL_XP := {"crab": 5, "snake": 10, "goat": 12, "boar": 15, "ray": 10, "barracuda": 12, "eel": 12, "turtle": 15,
	"shark": 30, "hammerhead": 40, "crocodile": 60, "grouper": 60, "octopus": 60}
const FISH_KINDS := ["ray", "barracuda", "eel", "grouper"]
const MEAT_OF := {"shark": "raw_shark", "hammerhead": "raw_shark", "crab": "crab_meat", "ray": "raw_fish", "barracuda": "raw_fish",
	"eel": "raw_fish", "grouper": "raw_fish"}   # the extra piece of a kill (anything else: raw_meat)
const FORAGE_XP := {"palm": 5, "mangrove": 5, "rock": 4, "ore": 6, "obsidian": 6, "bush": 2, "sapling": 2, "berry": 3,
	"oyster": 3, "seacuke": 2, "clay": 3, "crate": 5, "crop": 4}   # a finished harvest
const COOKED := ["cooked_meat", "cooked_fish", "cooked_crab", "cooked_shark", "cooked_cucumber", "dried_meat", "dried_fish",
	"fish_soup", "meat_stew"]

# ------------------------------------------------------------------ tests
## Test runs (--autotest) keep every skill at its level so the other gameplay checks stay exact; the skill
## tests switch the gain on (test_live) and may fix the random roll (test_roll 0..1, -1 = random).
static var test_live := false
static var test_roll := -1.0
static var _autotest := -1

static func gain_enabled() -> bool:
	if test_live: return true
	if _autotest < 0: _autotest = 1 if OS.get_cmdline_user_args().has("--autotest") else 0
	return _autotest == 0

static func roll() -> float:
	return test_roll if test_roll >= 0.0 else randf()

## True with probability p (no random number is drawn when p is 0).
static func chance(p: float) -> bool:
	return p > 0.0 and roll() < p

# ------------------------------------------------------------------ levels
static func title(id: String) -> String:
	var d: Dictionary = INFO.get(id, {})
	return str(d.get("name", id))

static func level_for(xp: float) -> int:
	var l := 1
	for i in range(1, MAX_LEVEL):
		if xp >= float(LEVEL_XP[i]): l = i + 1
	return l

## Level of one skill in a character's "skills" data (anything malformed counts as level 1).
static func level_in(d: Variant, id: String) -> int:
	if not (d is Dictionary): return 1
	var v: Variant = (d as Dictionary).get(id, 0.0)
	if not (v is float or v is int): return 1
	return level_for(float(v))

## [experience into this level, experience this level needs] ([0, 0] at the top level).
static func progress(xp: float) -> Array:
	var l := level_for(xp)
	if l >= MAX_LEVEL: return [0.0, 0.0]
	var lo: float = LEVEL_XP[l - 1]
	return [xp - lo, float(LEVEL_XP[l]) - lo]

## Saved / received skills: known ids only, numbers in 0..XP_CAP (old saves have none: all at level 1).
static func sanitize(v: Variant) -> Dictionary:
	var out := {}
	if v is Dictionary:
		for id in ORDER:
			var x: Variant = (v as Dictionary).get(id, 0.0)
			if (x is float or x is int) and float(x) > 0.0: out[id] = clampf(float(x), 0.0, XP_CAP)
	return out

# ------------------------------------------------------------------ bonuses (level 1: none)
static func sprint_mul(l: int) -> float: return 1.0 + 0.015 * (l - 1)            # sprint speed
static func sprint_tire_mul(l: int) -> float: return 1.0 - 0.025 * (l - 1)       # fatigue while sprinting
static func air_mul(l: int) -> float: return 1.0 + 0.06 * (l - 1)               # breath held under water
static func swim_mul(l: int) -> float: return 1.0 + 0.02 * (l - 1)              # swimming speed
static func damage_mul(l: int) -> float: return 1.0 + 0.05 * (l - 1)            # weapon damage to creatures
static func extra_meat(l: int) -> float: return 0.1 * maxi(l - 5, 0)            # one more piece of a kill
static func bite_mul(l: int) -> float: return 1.0 - 0.05 * (l - 1)              # time until a fish bites
static func double_catch(l: int) -> float: return 0.08 * maxi(l - 5, 0)         # rod / trap: one more fish
static func extra_yield(l: int) -> float: return 0.04 * (l - 1)                 # one more item of a harvest
static func refund_chance(l: int) -> float: return 0.03 * (l - 1)               # one material back on a craft
static func free_repair(l: int) -> float: return 0.1 * maxi(l - 5, 0)           # a repair that uses no plank
static func food_mul(l: int) -> float: return 1.0 + 0.03 * (l - 1)              # what cooked food restores
static func poison_mul(l: int) -> float: return 1.0 - 0.05 * (l - 1)            # food poisoning chance
static func burn_mul(l: int) -> float: return 1.0 + 0.05 * (l - 1)              # time on the spit before it chars

static func is_cooked(id: String) -> bool:
	return id in COOKED

## Experience for a crafted item or a built piece: more for bigger things.
static func craft_xp(cost: Dictionary) -> float:
	var n := 0
	for k in cost: n += int(cost[k])
	return clampf(3.0 + 0.5 * n, 3.0, 15.0)

## Kitchen recipes count for cooking: a dish from the clay pot, food or boiled water at the campfire.
static func recipe_cook_xp(r: Dictionary) -> float:
	var st := str(r.get("station", ""))
	if st == "clay_pot": return XP_MEAL
	if st == "campfire": return XP_COOK if is_cooked(str(r.get("out", ""))) else 2.0
	return 1.0

# ------------------------------------------------------------------ text
static func _pct(x: float) -> String:
	var r := snappedf(x * 100.0, 0.1)
	if is_equal_approx(r, roundf(r)): return "%d" % int(roundf(r))
	return ("%.1f" % r).replace(".", ",")

## The bonus of a skill at a level, in plain Russian ("" at level 1).
static func bonus_text(id: String, l: int) -> String:
	if l <= 1: return ""
	var parts: Array = []
	match id:
		"fitness":
			parts.append("бег быстрее на %s%%" % _pct(sprint_mul(l) - 1.0))
			parts.append("усталость от бега −%s%%" % _pct(1.0 - sprint_tire_mul(l)))
		"swimming":
			parts.append("запас воздуха +%s%%" % _pct(air_mul(l) - 1.0))
			parts.append("плавание быстрее на %s%%" % _pct(swim_mul(l) - 1.0))
		"hunting":
			parts.append("урон оружием по животным и рыбам +%s%%" % _pct(damage_mul(l) - 1.0))
			if extra_meat(l) > 0.0: parts.append("шанс лишнего куска мяса %s%%" % _pct(extra_meat(l)))
		"fishing":
			parts.append("клюёт быстрее на %s%%" % _pct(1.0 - bite_mul(l)))
			if double_catch(l) > 0.0: parts.append("шанс двойного улова %s%%" % _pct(double_catch(l)))
		"foraging":
			parts.append("шанс получить лишнюю единицу добычи %s%%" % _pct(extra_yield(l)))
		"crafting":
			parts.append("шанс вернуть материал при создании %s%%" % _pct(refund_chance(l)))
			if free_repair(l) > 0.0: parts.append("ремонт без доски: шанс %s%%" % _pct(free_repair(l)))
		"cooking":
			parts.append("готовая еда сытнее на %s%%" % _pct(food_mul(l) - 1.0))
			parts.append("риск отравления −%s%%" % _pct(1.0 - poison_mul(l)))
			parts.append("на вертеле подгорает позже (+%s%%)" % _pct(burn_mul(l) - 1.0))
	var s := ", ".join(parts)
	return s.substr(0, 1).to_upper() + s.substr(1)
