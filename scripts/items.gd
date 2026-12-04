extends Node
## Item, recipe and buildable-piece database (autoload "Items").

# kind: res, food, tool, drink
const ITEMS := {
	"wood": {"name": "Доска", "stack": 50, "kind": "res", "icon": Color(0.62, 0.43, 0.25)},
	"leaves": {"name": "Пальмовый лист", "stack": 50, "kind": "res", "icon": Color(0.3, 0.6, 0.2)},
	"plastic": {"name": "Пластик", "stack": 50, "kind": "res", "icon": Color(0.85, 0.88, 0.95)},
	"scrap": {"name": "Металлолом", "stack": 30, "kind": "res", "icon": Color(0.55, 0.4, 0.3)},
	"stone": {"name": "Камень", "stack": 40, "kind": "res", "icon": Color(0.55, 0.55, 0.55)},
	"rope": {"name": "Верёвка", "stack": 30, "kind": "res", "icon": Color(0.8, 0.68, 0.45)},
	"nails": {"name": "Гвозди", "stack": 50, "kind": "res", "icon": Color(0.7, 0.72, 0.75)},
	"cloth": {"name": "Ткань", "stack": 30, "kind": "res", "icon": Color(0.93, 0.89, 0.78)},
	"hide": {"name": "Шкура", "stack": 20, "kind": "res", "icon": Color(0.45, 0.32, 0.22)},
	"coconut": {"name": "Кокос", "stack": 10, "kind": "res", "icon": Color(0.4, 0.28, 0.15)},
	"coconut_open": {"name": "Вскрытый кокос", "stack": 10, "kind": "drink", "food": 6, "water": 22, "icon": Color(0.9, 0.9, 0.85)},
	"stick": {"name": "Палка", "stack": 40, "kind": "res", "icon": Color(0.5, 0.38, 0.25)},
	"vine": {"name": "Лиана", "stack": 40, "kind": "res", "icon": Color(0.35, 0.45, 0.18)},
	"knife": {"name": "Каменный нож", "stack": 1, "kind": "tool", "model": "knife", "dmg": 12, "reach": 2.2, "icon": Color(0.3, 0.3, 0.3)},
	"crab_meat": {"name": "Сырой краб", "stack": 10, "kind": "food", "food": 5, "water": 0, "hp": -3, "icon": Color(0.9, 0.4, 0.3)},
	"cooked_crab": {"name": "Печёный краб", "stack": 10, "kind": "food", "food": 22, "water": 2, "hp": 4, "icon": Color(0.85, 0.35, 0.15)},
	"berries": {"name": "Ягоды", "stack": 20, "kind": "food", "food": 7, "water": 2, "icon": Color(0.8, 0.1, 0.25)},
	"raw_fish": {"name": "Сырая рыба", "stack": 10, "kind": "food", "food": 6, "water": 0, "hp": -4, "icon": Color(0.5, 0.65, 0.75)},
	"cooked_fish": {"name": "Жареная рыба", "stack": 10, "kind": "food", "food": 28, "water": 0, "icon": Color(0.8, 0.55, 0.3)},
	"raw_meat": {"name": "Сырое мясо", "stack": 10, "kind": "food", "food": 6, "water": 0, "hp": -6, "icon": Color(0.8, 0.3, 0.3)},
	"cooked_meat": {"name": "Жареное мясо", "stack": 10, "kind": "food", "food": 38, "water": 0, "hp": 5, "icon": Color(0.6, 0.32, 0.2)},
	"raw_shark": {"name": "Мясо акулы", "stack": 10, "kind": "food", "food": 6, "water": 0, "hp": -6, "icon": Color(0.75, 0.6, 0.6)},
	"cooked_shark": {"name": "Стейк из акулы", "stack": 10, "kind": "food", "food": 45, "water": 0, "hp": 10, "icon": Color(0.55, 0.35, 0.25)},
	"cup": {"name": "Пустая кружка", "stack": 1, "kind": "cup", "icon": Color(0.9, 0.9, 0.95)},
	"cup_salt": {"name": "Солёная вода", "stack": 1, "kind": "drink", "food": 0, "water": -12, "hp": -3, "returns": "cup", "icon": Color(0.3, 0.55, 0.6)},
	"cup_fresh": {"name": "Пресная вода", "stack": 1, "kind": "drink", "food": 0, "water": 40, "returns": "cup", "icon": Color(0.4, 0.7, 1.0)},
	"bandage": {"name": "Бинт", "stack": 10, "kind": "heal", "hp": 35, "icon": Color(0.95, 0.95, 0.9)},
	"seeds": {"name": "Семена", "stack": 20, "kind": "res", "icon": Color(0.7, 0.6, 0.3)},
	"ingot": {"name": "Металлический слиток", "stack": 30, "kind": "res", "icon": Color(0.75, 0.75, 0.8)},
	"axe_metal": {"name": "Стальной топор", "stack": 1, "kind": "tool", "model": "axe_metal", "dmg": 32, "chop": 2, "icon": Color(0.8, 0.8, 0.85)},
	"spear_metal": {"name": "Стальное копьё", "stack": 1, "kind": "tool", "model": "spear_metal", "dmg": 55, "reach": 3.4, "icon": Color(0.8, 0.8, 0.85)},
	"pickaxe": {"name": "Кирка", "stack": 1, "kind": "tool", "model": "pickaxe", "dmg": 14, "icon": Color(0.5, 0.5, 0.5)},
	"iron_ore": {"name": "Железная руда", "stack": 30, "kind": "res", "icon": Color(0.55, 0.3, 0.18)},
	"map": {"name": "Карта", "stack": 1, "kind": "map", "icon": Color(0.93, 0.89, 0.76)},
	"hook": {"name": "Крюк", "stack": 1, "kind": "tool", "model": "hook", "icon": Color(0.2, 0.45, 0.8)},
	"hammer": {"name": "Молоток", "stack": 1, "kind": "tool", "model": "hammer", "icon": Color(0.6, 0.5, 0.35)},
	"axe": {"name": "Топор", "stack": 1, "kind": "tool", "model": "axe", "dmg": 20, "chop": 1, "icon": Color(0.5, 0.5, 0.5)},
	"spear": {"name": "Копьё", "stack": 1, "kind": "tool", "model": "spear", "dmg": 35, "reach": 3.2, "icon": Color(0.7, 0.6, 0.4)},
	"rod": {"name": "Удочка", "stack": 1, "kind": "tool", "model": "rod", "icon": Color(0.8, 0.25, 0.2)},
	"bow": {"name": "Лук", "stack": 1, "kind": "tool", "model": "bow", "icon": Color(0.6, 0.42, 0.25)},
	"arrow": {"name": "Стрела", "stack": 40, "kind": "res", "icon": Color(0.7, 0.6, 0.4)},
	"dried_meat": {"name": "Вяленое мясо", "stack": 20, "kind": "food", "food": 32, "water": -3, "hp": 3, "icon": Color(0.45, 0.2, 0.12)},
	"dried_fish": {"name": "Вяленая рыба", "stack": 20, "kind": "food", "food": 26, "water": -3, "icon": Color(0.6, 0.45, 0.25)},
	"fish_soup": {"name": "Уха", "stack": 5, "kind": "food", "food": 34, "water": 30, "hp": 6, "icon": Color(0.8, 0.6, 0.3)},
	"meat_stew": {"name": "Тушёное мясо с ягодами", "stack": 5, "kind": "food", "food": 55, "water": 20, "hp": 12, "icon": Color(0.5, 0.28, 0.12)},
	"herbal_tea": {"name": "Травяной отвар (лечит яд)", "stack": 5, "kind": "drink", "food": 0, "water": 30, "hp": 5, "cure": true, "returns": "cup", "icon": Color(0.4, 0.6, 0.25)},
	"clay": {"name": "Глина", "stack": 40, "kind": "res", "icon": Color(0.62, 0.38, 0.26)},
	"obsidian": {"name": "Обсидиан", "stack": 30, "kind": "res", "icon": Color(0.1, 0.08, 0.12)},
	"spear_obsidian": {"name": "Обсидиановое копьё", "stack": 1, "kind": "tool", "model": "spear_obsidian", "dmg": 48, "reach": 3.3, "icon": Color(0.1, 0.08, 0.12)},
	"axe_obsidian": {"name": "Обсидиановый топор", "stack": 1, "kind": "tool", "model": "axe_obsidian", "dmg": 28, "chop": 2, "icon": Color(0.1, 0.08, 0.12)},
	"turtle_shell": {"name": "Черепаший панцирь", "stack": 5, "kind": "res", "icon": Color(0.38, 0.33, 0.18)},
	"pearl": {"name": "Жемчужина", "stack": 30, "kind": "res", "icon": Color(0.95, 0.93, 0.9)},
	"oyster": {"name": "Устрица", "stack": 10, "kind": "food", "food": 9, "water": 3, "icon": Color(0.6, 0.6, 0.55)},
	"sea_cucumber": {"name": "Морской огурец", "stack": 10, "kind": "food", "food": 7, "water": 1, "hp": -1, "icon": Color(0.45, 0.3, 0.25)},
	"cooked_cucumber": {"name": "Жареный трепанг", "stack": 10, "kind": "food", "food": 20, "water": 0, "hp": 6, "icon": Color(0.55, 0.35, 0.2)},
	"air_tank": {"name": "Воздушный баллон", "stack": 1, "kind": "gear", "icon": Color(0.9, 0.75, 0.2)},
	"flippers": {"name": "Ласты", "stack": 1, "kind": "gear", "icon": Color(0.2, 0.5, 0.9)},
	"dive_lamp": {"name": "Подводный фонарь", "stack": 1, "kind": "tool", "model": "dive_lamp", "icon": Color(0.95, 0.85, 0.3)},
	# --- M17 status effects: a splint sets a broken leg ("treats" is read by player.use_heal)
	"splint": {"name": "Шина", "stack": 5, "kind": "heal", "hp": 0, "treats": "fracture", "model": "splint", "icon": Color(0.78, 0.66, 0.45)},
	# --- end M17 status effects
	# --- M17 cooking: what is left of food forgotten over the fire (edible but worthless; works as trap bait)
	"burnt_food": {"name": "Подгоревшая еда", "stack": 20, "kind": "food", "food": 2, "water": -2, "model": "jerky", "icon": Color(0.12, 0.09, 0.07)},
	# --- end M17 cooking
	# --- M17 apex: trophies of the three apex predators (hang them on a trophy board)
	"croc_tooth": {"name": "Зуб солёного крокодила", "stack": 10, "kind": "trophy", "model": "croc_tooth", "icon": Color(0.9, 0.85, 0.68)},
	"grouper_scale": {"name": "Чешуя каменного групера", "stack": 10, "kind": "trophy", "model": "grouper_scale", "icon": Color(0.62, 0.6, 0.46)},
	"octopus_ink": {"name": "Чернила гигантского осьминога", "stack": 10, "kind": "trophy", "model": "octopus_ink", "icon": Color(0.12, 0.1, 0.16)},
	# --- end M17 apex
	# --- M18 boats: a paddle (hand item: strokes at the raft edge, held automatically in a canoe) and the dugout canoe
	# (kind "boat": LMB on water puts it in the sea, hold E next to it to take it back)
	"paddle": {"name": "Весло", "stack": 1, "kind": "tool", "model": "paddle", "icon": Color(0.66, 0.5, 0.32),
		"desc": "ЛКМ у края плота — гребок: плот плывёт туда, куда вы смотрите. В каноэ весло берётся само."},
	"canoe": {"name": "Каноэ-долблёнка", "stack": 1, "kind": "boat", "icon": Color(0.48, 0.34, 0.2),
		"desc": "Лёгкая лодка на двоих. ЛКМ на воду — спустить, E — сесть, удерживайте E — вытащить из воды."},
	# --- end M18 boats
	# --- M19 hazards: urchin roe (safe raw) and the lionfish (only its spines are venomous; raw it may poison)
	"urchin_roe": {"name": "Икра морского ежа", "stack": 20, "kind": "food", "food": 6, "water": 1, "hp": 1, "model": "urchin", "icon": Color(0.93, 0.58, 0.18),
		"desc": "Съедобна сырой. Ежа срезают ножом или копьём: голыми руками не трогать."},
	"lionfish": {"name": "Крылатка", "stack": 10, "kind": "food", "food": 6, "water": 0, "hp": -3, "poison_chance": 0.4, "model": "lionfish", "icon": Color(0.86, 0.42, 0.3),
		"desc": "Ядовиты только шипы, мясо съедобно. Сырой может отравить: пожарьте на костре."},
	# --- end M19 hazards
	# --- M19 spyglass: a brass-and-leather spyglass (hold RMB to look through it; resting the view on a far island, a wreck or
	# the lighthouse puts it on the chart)
	"spyglass": {"name": "Подзорная труба", "stack": 1, "kind": "tool", "model": "spyglass", "icon": Color(0.72, 0.56, 0.28),
		"desc": "Удерживайте ПКМ — приблизить. Задержите взгляд на далёком острове, обломках корабля или маяке — они появятся на карте."},
	# --- end M19 spyglass
	# --- M22 fauna & farm: goat milk, sea salt, salted preserves, pot dishes, spoiled food
	"milk": {"name": "Козье молоко", "stack": 10, "kind": "drink", "food": 22, "water": 28, "hp": 4, "energy": 12, "model": "milk", "icon": Color(0.95, 0.93, 0.86),
		"desc": "Свежее молоко приручённой козы. Утоляет жажду и голод, восстанавливает бодрость."},
	"salt": {"name": "Морская соль", "stack": 40, "kind": "res", "model": "salt", "icon": Color(0.92, 0.94, 0.97),
		"desc": "Выпаривается из солёной воды на костре или остаётся в опреснителе. Нужна для засолки еды и похлёбки."},
	"salted_fish": {"name": "Солёная рыба", "stack": 20, "kind": "food", "food": 28, "water": -4, "hp": 2, "model": "salted_food", "icon": Color(0.72, 0.68, 0.62),
		"desc": "Засолённая рыба — не портится в долгих плаваниях."},
	"salted_meat": {"name": "Солёное мясо", "stack": 20, "kind": "food", "food": 36, "water": -5, "hp": 4, "model": "salted_food", "icon": Color(0.66, 0.44, 0.36),
		"desc": "Засолённое мясо — не портится и подходит для дальних походов."},
	"tropical_stew": {"name": "Тропическая похлёбка", "stack": 5, "kind": "food", "food": 52, "water": 34, "hp": 16, "energy": 18, "model": "tropical_stew", "icon": Color(0.84, 0.54, 0.20),
		"desc": "Наваристая похлёбка из рыбы, ягод и морской соли. Отлично восстанавливает силы и бодрость."},
	"coco_milk": {"name": "Кокосово-молочный напиток", "stack": 5, "kind": "drink", "food": 18, "water": 48, "hp": 6, "energy": 25, "model": "coco_milk", "icon": Color(0.96, 0.95, 0.88),
		"desc": "Освежающий напиток из кокоса и козьего молока. Снимает усталость и утоляет жажду."},
	"spoiled_food": {"name": "Испорченная еда", "stack": 20, "kind": "food", "food": 4, "water": -2, "hp": -6, "poison_chance": 0.65, "model": "spoiled_food", "icon": Color(0.38, 0.44, 0.22),
		"desc": "Пропавшая еда — может вызвать отравление. Годится разве что на приманку."},
	# --- end M22 fauna & farm
	# --- M23 biomes & weather: giant kelp harvest and kelp salad
	"kelp_leaf": {"name": "Морская ламинария", "stack": 30, "kind": "food", "food": 10, "water": 8, "hp": 2, "model": "kelp_leaf", "icon": Color(0.22, 0.50, 0.22),
		"desc": "Сочные листья из подводного леса ламинарий. Съедобна сырой, годится для салата и верёвок."},
	"kelp_salad": {"name": "Салат из ламинарии", "stack": 10, "kind": "food", "food": 32, "water": 20, "hp": 12, "energy": 15, "model": "kelp_salad", "icon": Color(0.26, 0.58, 0.26),
		"desc": "Свежий салат из морской ламинарии, устрицы и морской соли. Освежает и восстанавливает силы."},
	# --- end M23 biomes & weather
	# --- M24 base comfort: tropical building paint brush
	"paint_brush": {"name": "Кисть с краской", "stack": 1, "kind": "tool", "model": "paint_brush", "icon": Color(0.18, 0.72, 0.72),
		"desc": "ЛКМ по любой постройке на плоту или базе — перекрашивает её в тропические цвета (6 оттенков)."},
	# --- end M24 base comfort
}

# station: "" (anywhere) or "campfire"
const RECIPES := [
	{"out": "rope", "n": 1, "cost": {"vine": 2}, "cat": "Материалы"},
	{"out": "rope", "n": 1, "cost": {"leaves": 3}, "cat": "Материалы"},
	{"out": "coconut_open", "n": 1, "cost": {"coconut": 1}, "tool": "knife", "cat": "Кухня"},
	{"out": "knife", "n": 1, "cost": {"stone": 1, "stick": 1, "vine": 1}, "cat": "Инструменты"},
	{"out": "cloth", "n": 1, "cost": {"leaves": 4}, "cat": "Материалы"},
	{"out": "nails", "n": 3, "cost": {"scrap": 1}, "cat": "Материалы"},
	{"out": "hammer", "n": 1, "cost": {"stick": 1, "stone": 1, "vine": 1}, "cat": "Инструменты"},
	{"out": "hook", "n": 1, "cost": {"wood": 2, "plastic": 2, "rope": 2}, "cat": "Инструменты"},
	{"out": "axe", "n": 1, "cost": {"stick": 1, "stone": 2, "vine": 2}, "cat": "Инструменты"},
	{"out": "pickaxe", "n": 1, "cost": {"stick": 1, "stone": 3, "vine": 2}, "cat": "Инструменты"},
	{"out": "spear", "n": 1, "cost": {"stick": 2, "stone": 1, "vine": 1}, "cat": "Инструменты"},
	{"out": "spear_obsidian", "n": 1, "cost": {"stick": 2, "obsidian": 2, "vine": 2}, "cat": "Инструменты"},
	{"out": "axe_obsidian", "n": 1, "cost": {"stick": 2, "obsidian": 3, "vine": 2}, "cat": "Инструменты"},
	{"out": "bow", "n": 1, "cost": {"stick": 3, "vine": 3}, "cat": "Инструменты"},
	{"out": "arrow", "n": 3, "cost": {"stick": 1, "stone": 1, "leaves": 1}, "cat": "Инструменты"},
	{"out": "arrow", "n": 4, "cost": {"stick": 1, "obsidian": 1, "leaves": 1}, "cat": "Инструменты"},
	{"out": "rod", "n": 1, "cost": {"stick": 2, "vine": 4, "scrap": 1}, "cat": "Инструменты"},
	{"out": "cup", "n": 1, "cost": {"plastic": 4}, "cat": "Инструменты"},
	{"out": "axe_metal", "n": 1, "cost": {"ingot": 2, "wood": 2, "rope": 1}, "cat": "Инструменты", "research": "steel"},
	{"out": "spear_metal", "n": 1, "cost": {"ingot": 2, "wood": 3, "rope": 1}, "cat": "Инструменты", "research": "steel"},
	{"out": "air_tank", "n": 1, "cost": {"scrap": 4, "plastic": 4, "rope": 1, "ingot": 1}, "cat": "Ныряние", "research": "diving"},
	{"out": "flippers", "n": 1, "cost": {"plastic": 6, "rope": 2}, "cat": "Ныряние", "research": "diving"},
	{"out": "dive_lamp", "n": 1, "cost": {"scrap": 2, "plastic": 2, "ingot": 1, "pearl": 1}, "cat": "Ныряние", "research": "diving"},
	{"out": "map", "n": 1, "cost": {"cloth": 2, "leaves": 2}, "cat": "Инструменты", "research": "cartography"},
	{"out": "ingot", "n": 1, "cost": {"scrap": 2, "wood": 1}, "station": "smelter", "cat": "Металл"},
	{"out": "ingot", "n": 2, "cost": {"iron_ore": 2, "wood": 1}, "station": "smelter", "cat": "Металл"},
	{"out": "nails", "n": 8, "cost": {"ingot": 1}, "station": "smelter", "cat": "Металл", "research": "steel"},
	{"out": "bandage", "n": 1, "cost": {"cloth": 2}, "cat": "Выживание"},
	{"out": "splint", "n": 1, "cost": {"stick": 2, "cloth": 1}, "cat": "Выживание"},   # --- M17 status effects
	{"out": "cup_fresh", "n": 1, "cost": {"cup_salt": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "cooked_fish", "n": 1, "cost": {"raw_fish": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "cooked_meat", "n": 1, "cost": {"raw_meat": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "cooked_shark", "n": 1, "cost": {"raw_shark": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "cooked_crab", "n": 1, "cost": {"crab_meat": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "fish_soup", "n": 1, "cost": {"raw_fish": 1, "cup_fresh": 1}, "station": "clay_pot", "cat": "Кухня"},
	{"out": "meat_stew", "n": 1, "cost": {"raw_meat": 1, "berries": 2, "cup_fresh": 1}, "station": "clay_pot", "cat": "Кухня"},
	{"out": "herbal_tea", "n": 1, "cost": {"leaves": 2, "berries": 1, "cup_fresh": 1}, "station": "clay_pot", "cat": "Кухня"},
	{"out": "cooked_cucumber", "n": 1, "cost": {"sea_cucumber": 1}, "station": "campfire", "cat": "Кухня"},
	{"out": "paddle", "n": 1, "cost": {"wood": 2, "rope": 1}, "cat": "Инструменты"},   # --- M18 boats
	{"out": "canoe", "n": 1, "cost": {"wood": 10, "rope": 3, "stick": 2}, "tool": "axe", "cat": "Транспорт"},   # --- M18 boats: hollowed out with an axe (any axe, see has_tool)
	{"out": "cooked_fish", "n": 1, "cost": {"lionfish": 1}, "station": "campfire", "cat": "Кухня"},   # --- M19 hazards: a lionfish fries like any fish
	{"out": "spyglass", "n": 1, "cost": {"scrap": 3, "plastic": 2, "hide": 1}, "cat": "Инструменты", "research": "cartography"},   # --- M19 spyglass: tubes of scrap metal, lenses from clear bottles, a leather grip
	# --- M22 fauna & farm: salt evaporation, salting preserves, pot recipes
	{"out": "salt", "n": 2, "cost": {"cup_salt": 1}, "station": "campfire", "cat": "Кухня", "returns": "cup"},
	{"out": "salted_fish", "n": 1, "cost": {"raw_fish": 1, "salt": 1}, "cat": "Кухня"},
	{"out": "salted_meat", "n": 1, "cost": {"raw_meat": 1, "salt": 1}, "cat": "Кухня"},
	{"out": "tropical_stew", "n": 1, "cost": {"raw_fish": 1, "berries": 2, "cup_fresh": 1, "salt": 1}, "station": "clay_pot", "cat": "Кухня", "returns": "cup"},
	{"out": "coco_milk", "n": 1, "cost": {"milk": 1, "coconut": 1}, "station": "clay_pot", "cat": "Кухня"},
	# --- M23 biomes & weather: kelp recipes
	{"out": "kelp_salad", "n": 1, "cost": {"kelp_leaf": 2, "oyster": 1, "salt": 1}, "cat": "Кухня"},
	{"out": "rope", "n": 1, "cost": {"kelp_leaf": 3}, "cat": "Материалы"},
	# --- M24 base comfort: paint brush recipe
	{"out": "paint_brush", "n": 1, "cost": {"stick": 1, "leaves": 2, "berries": 2}, "cat": "Инструменты"},
]

# slot: f = cell floor, w = edge, o = object on a cell
const PIECES := {
	"foundation": {"name": "Основание плота", "slot": "f", "cost": {"wood": 4, "rope": 1}, "hp": 100, "box": Vector3(2, 0.45, 2), "box_y": -0.225, "hull": true},
	"plank_hull": {"name": "Дощатый корпус", "slot": "f", "research": "shipbuilding", "cost": {"wood": 6, "nails": 4, "rope": 1}, "hp": 220, "box": Vector3(2, 0.6, 2), "box_y": -0.3, "hull": true},
	"hull_bow": {"name": "Нос лодки (быстрее)", "slot": "f", "research": "shipbuilding", "cost": {"wood": 6, "nails": 4, "rope": 1}, "hp": 200, "box": Vector3(2, 0.6, 2), "box_y": -0.3, "hull": true, "bow": true},
	"hull_stern": {"name": "Корма с рулём (поворотливее)", "slot": "f", "research": "shipbuilding", "cost": {"wood": 6, "nails": 4, "rope": 1}, "hp": 200, "box": Vector3(2, 0.6, 2), "box_y": -0.3, "hull": true, "stern": true},
	"outrigger": {"name": "Аутригер (устойчивость)", "slot": "w", "research": "shipbuilding", "cost": {"wood": 4, "rope": 3, "stick": 2}, "hp": 80, "box": Vector3(2.4, 0.4, 0.5), "box_y": -0.2, "raft_only": true, "no_collide": true},
	"big_sail": {"name": "Большой парус (как два)", "slot": "o", "research": "shipbuilding", "cost": {"wood": 8, "cloth": 8, "rope": 5}, "hp": 120, "box": Vector3(0.8, 7.5, 0.8), "box_y": 3.75, "raft_only": true},
	"floor": {"name": "Пол / потолок", "slot": "f", "cost": {"wood": 4}, "hp": 80, "box": Vector3(2, 0.2, 2), "box_y": -0.1},
	"roof": {"name": "Крыша из листьев", "slot": "f", "cost": {"leaves": 4, "wood": 2}, "hp": 60, "box": Vector3(2, 0.2, 2), "box_y": 0.0},
	"wall": {"name": "Стена", "slot": "w", "cost": {"wood": 4}, "hp": 80, "box": Vector3(2, 3, 0.16), "box_y": 1.5},
	"wall_window": {"name": "Стена с окном", "slot": "w", "cost": {"wood": 4}, "hp": 80, "box": Vector3(2, 3, 0.16), "box_y": 1.5, "window": true},
	"wall_door": {"name": "Дверной проём", "slot": "w", "cost": {"wood": 5, "nails": 2}, "hp": 80, "box": Vector3(2, 3, 0.16), "box_y": 1.5, "door": true},
	"railing": {"name": "Перила", "slot": "w", "cost": {"wood": 2, "rope": 1}, "hp": 50, "box": Vector3(2, 1.1, 0.12), "box_y": 0.55},
	"stairs": {"name": "Лестница", "slot": "o", "cost": {"wood": 6, "nails": 2}, "hp": 80, "stairs": true},
	"sail": {"name": "Парус", "slot": "o", "cost": {"wood": 6, "cloth": 4, "rope": 3}, "hp": 80, "box": Vector3(0.8, 5.0, 0.8), "box_y": 2.5, "raft_only": true},
	"helm": {"name": "Штурвал", "slot": "o", "cost": {"wood": 6, "scrap": 2, "rope": 1}, "hp": 80, "box": Vector3(0.6, 1.2, 0.5), "box_y": 0.6, "raft_only": true},
	"anchor": {"name": "Якорь", "slot": "o", "cost": {"wood": 4, "rope": 4, "stone": 3}, "hp": 80, "box": Vector3(0.7, 0.7, 0.5), "box_y": 0.35, "raft_only": true},
	"campfire": {"name": "Костёр", "slot": "o", "cost": {"stone": 4, "stick": 3}, "hp": 60, "box": Vector3(1.2, 0.3, 1.2), "box_y": 0.15},
	"chest": {"name": "Сундук", "slot": "o", "cost": {"wood": 6, "nails": 2}, "hp": 60, "box": Vector3(1.0, 0.7, 0.6), "box_y": 0.35},
	"bed": {"name": "Кровать", "slot": "o", "cost": {"wood": 6, "cloth": 3, "hide": 1}, "hp": 60, "box": Vector3(1.0, 0.55, 2.0), "box_y": 0.27},
	"research_table": {"name": "Стол исследований", "slot": "o", "cost": {"wood": 8, "scrap": 1, "cloth": 1}, "hp": 80, "box": Vector3(1.4, 0.9, 0.8), "box_y": 0.45},
	"motor": {"name": "Мотор", "slot": "o", "cost": {"ingot": 6, "scrap": 4, "nails": 6, "rope": 2}, "hp": 120, "box": Vector3(0.9, 0.8, 0.75), "box_y": 0.4, "raft_only": true, "research": "engine"},
	"smelter": {"name": "Плавильня", "slot": "o", "research": "metallurgy", "cost": {"stone": 10, "wood": 4, "scrap": 2}, "hp": 120, "box": Vector3(1.3, 1.4, 1.3), "box_y": 0.7},
	"desalinator": {"name": "Опреснитель", "slot": "o", "research": "desal", "cost": {"scrap": 3, "plastic": 4, "stone": 2}, "hp": 60, "box": Vector3(0.9, 0.8, 0.6), "box_y": 0.4},
	"net": {"name": "Сеть-ловушка", "slot": "w", "research": "nets", "cost": {"rope": 4, "wood": 3}, "hp": 50, "box": Vector3(2, 1.4, 0.1), "box_y": 0.1, "raft_only": true, "no_collide": true},
	"door": {"name": "Дверь", "slot": "w", "cost": {"wood": 5, "nails": 2, "rope": 1}, "hp": 90, "box": Vector3(2, 3, 0.16), "box_y": 1.5, "door": true},
	"stone_floor": {"name": "Каменный пол", "slot": "f", "research": "masonry", "cost": {"stone": 4, "clay": 2}, "hp": 260, "box": Vector3(2, 0.2, 2), "box_y": -0.1},
	"stone_wall": {"name": "Каменная стена", "slot": "w", "research": "masonry", "cost": {"stone": 6, "clay": 2}, "hp": 320, "box": Vector3(2, 3, 0.3), "box_y": 1.5},
	"stone_wall_window": {"name": "Каменная стена с окном", "slot": "w", "research": "masonry", "cost": {"stone": 5, "clay": 2, "wood": 1}, "hp": 300, "box": Vector3(2, 3, 0.3), "box_y": 1.5, "window": true},
	"stone_wall_door": {"name": "Каменный дверной проём", "slot": "w", "research": "masonry", "cost": {"stone": 5, "clay": 2, "wood": 1}, "hp": 300, "box": Vector3(2, 3, 0.3), "box_y": 1.5, "door": true},
	"clay_pot": {"name": "Глиняный котелок", "slot": "o", "cost": {"clay": 4, "stone": 3, "stick": 2}, "hp": 40, "box": Vector3(0.8, 0.75, 0.8), "box_y": 0.37},
	"drying_rack": {"name": "Сушилка для мяса", "slot": "o", "cost": {"stick": 8, "vine": 4, "rope": 1}, "hp": 40, "box": Vector3(1.8, 1.5, 0.6), "box_y": 0.75},
	"torch": {"name": "Факел", "slot": "o", "cost": {"stick": 2, "leaves": 2, "vine": 1}, "hp": 30, "box": Vector3(0.3, 1.4, 0.3), "box_y": 0.7},
	"lantern": {"name": "Фонарь на столбе", "slot": "o", "research": "metallurgy", "cost": {"ingot": 1, "scrap": 2, "plastic": 1}, "hp": 60, "box": Vector3(0.3, 1.6, 0.3), "box_y": 0.8},
	"rain_catcher": {"name": "Дождесборник", "slot": "o", "cost": {"turtle_shell": 1, "stick": 4, "leaves": 4}, "hp": 50, "box": Vector3(0.9, 1.1, 0.9), "box_y": 0.55},
	"crop_plot": {"name": "Грядка", "slot": "o", "research": "farming", "cost": {"wood": 4, "leaves": 2, "stone": 1}, "hp": 60, "box": Vector3(1.2, 0.3, 0.8), "box_y": 0.15},
	# --- M17 cooking: "free" pieces may also stand on their own on the ground / sea floor (Structure.m17_build)
	"spit_roast": {"name": "Вертел над огнём", "slot": "o", "cost": {"stick": 4, "rope": 2, "stone": 3}, "hp": 50, "box": Vector3(1.4, 0.85, 0.9), "box_y": 0.42, "free": true},
	"smoker": {"name": "Коптильня", "slot": "o", "research": "masonry", "cost": {"stone": 8, "clay": 4, "stick": 4}, "hp": 140, "box": Vector3(1.1, 1.7, 1.0), "box_y": 0.85, "free": true},
	"fish_trap": {"name": "Верша (ловушка для рыбы)", "slot": "w", "cost": {"stick": 6, "vine": 4, "rope": 1}, "hp": 40, "box": Vector3(0.6, 0.6, 1.0), "box_y": 0.3, "free": true},
	"crab_trap": {"name": "Крабовая ловушка", "slot": "o", "cost": {"stick": 6, "vine": 3}, "hp": 40, "box": Vector3(0.6, 0.4, 0.6), "box_y": 0.2, "free": true},
	# --- end M17 cooking
	# --- M17 apex: trophy board on a floor cell: hangs on the wall you face while building it, or stands on a post
	"trophy_mount": {"name": "Трофейная доска", "slot": "o", "cost": {"wood": 2, "rope": 1}, "hp": 40, "box": Vector3(0.8, 0.64, 0.14), "box_y": 0.31},
	# --- M18 boats: the canoe is a structure of its own with this single piece (never in BUILD_ORDER, nothing attaches
	# to it; a hammer takes it apart into the canoe item again: refund of half the cost rounds up to 1)
	"canoe": {"name": "Каноэ-долблёнка", "slot": "f", "cost": {"canoe": 1}, "hp": 150, "box": Vector3(0.72, 0.42, 3.9), "box_y": 0.24, "boat": true},
	# --- M24 base comfort: furniture, large shelf storage, canopy, warm lamp, boat dock, shark net
	"wood_table": {"name": "Деревянный стол", "slot": "o", "cost": {"wood": 4, "rope": 1}, "hp": 50, "box": Vector3(1.22, 0.78, 0.76), "box_y": 0.39},
	"wood_chair": {"name": "Стул (отдых)", "slot": "o", "cost": {"wood": 3}, "hp": 40, "box": Vector3(0.54, 0.94, 0.54), "box_y": 0.47},
	"storage_shelf": {"name": "Стеллаж-склад", "slot": "o", "cost": {"wood": 8, "nails": 4, "rope": 2}, "hp": 80, "box": Vector3(1.45, 1.56, 0.56), "box_y": 0.78},
	"canopy": {"name": "Парусиновый навес", "slot": "o", "cost": {"wood": 4, "cloth": 4, "rope": 2}, "hp": 60, "box": Vector3(1.9, 2.4, 1.9), "box_y": 1.2, "no_collide": true},
	"wall_lamp": {"name": "Тёплый светильник", "slot": "o", "cost": {"wood": 2, "scrap": 2, "plastic": 1}, "hp": 45, "box": Vector3(0.45, 1.35, 0.45), "box_y": 0.67},
	"boat_dock": {"name": "Причал для лодок", "slot": "o", "cost": {"wood": 8, "rope": 4, "scrap": 2}, "hp": 100, "box": Vector3(1.65, 1.0, 1.0), "box_y": 0.5},
	"shark_net": {"name": "Сетка от акул", "slot": "w", "cost": {"wood": 4, "rope": 5, "scrap": 2}, "hp": 140, "box": Vector3(2.0, 1.4, 0.16), "box_y": 0.0, "raft_only": true, "no_collide": true},
}
const BUILD_ORDER := ["foundation", "plank_hull", "hull_bow", "hull_stern", "outrigger", "big_sail", "floor", "wall", "wall_window", "wall_door", "railing", "stairs", "roof",
	"sail", "helm", "anchor", "motor", "net", "campfire", "research_table", "smelter", "desalinator", "rain_catcher", "chest", "bed", "crop_plot", "door", "torch", "lantern", "clay_pot", "drying_rack",
	"spit_roast", "smoker", "fish_trap", "crab_trap",   # --- M17 cooking
	"trophy_mount",   # --- M17 apex
	"wood_table", "wood_chair", "storage_shelf", "canopy", "wall_lamp", "boat_dock", "shark_net",   # --- M24 comfort & defense
	"stone_floor", "stone_wall", "stone_wall_window", "stone_wall_door"]

# Research: study the listed items at a research table to unlock things (shared by all players).
const RESEARCH := [
	{"id": "metallurgy", "name": "Металлургия", "needs": ["scrap", "stone"], "desc": "Плавильня: слитки из металлолома и руды"},
	{"id": "nets", "name": "Сети", "needs": ["rope", "plastic"], "desc": "Сеть-ловушка для мусора"},
	{"id": "desal", "name": "Опреснение", "needs": ["cup_salt", "scrap"], "desc": "Опреснитель воды"},
	{"id": "farming", "name": "Земледелие", "needs": ["seeds", "berries"], "desc": "Грядка"},
	{"id": "cartography", "name": "Картография", "needs": ["cloth", "hide"], "desc": "Карта открытых островов (M), подзорная труба"},   # --- M19 spyglass: + the spyglass
	{"id": "steel", "name": "Сталь", "needs": ["ingot", "iron_ore"], "desc": "Стальной топор, стальное копьё, гвозди из слитков"},
	{"id": "shipbuilding", "name": "Кораблестроение", "needs": ["nails", "wood", "cloth"], "desc": "Дощатый корпус, нос и корма лодки, аутригер, большой парус"},
	{"id": "masonry", "name": "Каменная кладка", "needs": ["stone", "clay"], "desc": "Каменные полы и стены (прочнее деревянных), коптильня"},
	{"id": "diving", "name": "Ныряние", "needs": ["pearl", "sea_cucumber", "plastic"], "desc": "Воздушный баллон, ласты и подводный фонарь"},
	{"id": "engine", "name": "Двигатель", "needs": ["ingot", "nails", "rope", "scrap"], "desc": "Мотор: плот плывёт без ветра"},
]

func research_name(id: String) -> String:
	for r in RESEARCH:
		if r["id"] == id: return r["name"]
	return id

const DEBRIS := {
	"plank": {"model": "plank", "loot": {"wood": [1, 2]}},
	"leaves": {"model": "leaves", "loot": {"leaves": [1, 3]}},
	"bottle": {"model": "bottle", "loot": {"plastic": [1, 2]}},
	"scrap": {"model": "scrap", "loot": {"scrap": [1, 1]}},
	"barrel": {"model": "barrel", "loot": {"wood": [1, 3], "plastic": [1, 3], "rope": [0, 2], "scrap": [0, 2], "coconut": [0, 1]}},
	"crate": {"model": "crate", "loot": {"wood": [1, 2], "scrap": [1, 3], "nails": [0, 4], "cloth": [0, 2], "seeds": [0, 2], "berries": [0, 3]}},
	"driftlog": {"model": "driftlog", "loot": {"wood": [3, 5]}},
}
const DEBRIS_WEIGHTS := {"plank": 30, "leaves": 26, "bottle": 22, "scrap": 8, "barrel": 7, "crate": 3, "driftlog": 4}

var _icons := {}
func icon(id: String) -> Texture2D:
	if not _icons.has(id):
		var path := "res://assets/icons/%s.png" % id
		_icons[id] = load(path) if ResourceLoader.exists(path) else null
	return _icons[id]

func station_text(st: String) -> String:
	match st:
		"campfire": return "  [нужен костёр рядом]"
		"smelter": return "  [нужна плавильня рядом]"
		"clay_pot": return "  [нужен глиняный котелок рядом]"
	return ""

func item_name(id: String) -> String:
	return ITEMS[id]["name"] if ITEMS.has(id) else id

func stack_of(id: String) -> int:
	return ITEMS[id]["stack"] if ITEMS.has(id) else 1

func cost_text(cost: Dictionary) -> String:
	var parts := []
	for k in cost:
		parts.append("%s ×%d" % [item_name(k), cost[k]])
	return ", ".join(parts)

func roll_loot(kind: String, rng: RandomNumberGenerator) -> Dictionary:
	var out := {}
	var loot: Dictionary = DEBRIS[kind]["loot"]
	for k in loot:
		var n := rng.randi_range(loot[k][0], loot[k][1])
		if n > 0:
			out[k] = n
	if out.is_empty():
		var first = loot.keys()[0]
		out[first] = 1
	return out

func pick_debris_kind(rng: RandomNumberGenerator) -> String:
	var total := 0
	for k in DEBRIS_WEIGHTS: total += DEBRIS_WEIGHTS[k]
	var r := rng.randi_range(0, total - 1)
	for k in DEBRIS_WEIGHTS:
		r -= DEBRIS_WEIGHTS[k]
		if r < 0: return k
	return "plank"

static func is_hull(kind: String) -> bool:
	return PIECES.get(kind, {}).get("hull", false)

# --- M18 boats: a recipe "tool" is any tool of its family (a canoe is hollowed out with any axe)
const TOOL_FAMILY := {"axe": ["axe", "axe_obsidian", "axe_metal"]}

static func has_tool(p, tool: String) -> bool:
	for t in TOOL_FAMILY.get(tool, [tool]):
		if int(p.count(t)) > 0: return true
	return false
# --- end M18 boats

# --- M22 fauna & farm: food spoilage durations (seconds until spoiled; 0 = never spoils)
const M22_SPOIL_SECS := {
	"raw_fish": 720.0, "raw_meat": 720.0, "raw_shark": 780.0, "crab_meat": 660.0,
	"lionfish": 660.0, "oyster": 600.0, "sea_cucumber": 720.0,
	"cooked_fish": 1320.0, "cooked_meat": 1320.0, "cooked_shark": 1440.0, "cooked_crab": 1200.0,
	"cooked_cucumber": 1320.0, "coconut_open": 960.0, "berries": 1200.0, "milk": 900.0,
	"fish_soup": 1500.0, "meat_stew": 1500.0, "tropical_stew": 1500.0, "coco_milk": 1200.0,
	"kelp_leaf": 1080.0, "kelp_salad": 1440.0,   # --- M23
}

static func spoil_duration(id: String) -> float:
	return float(M22_SPOIL_SECS.get(id, 0.0))

static func spoil_label(frac: float) -> String:
	if frac < 0.45: return "Свежее"
	if frac < 0.78: return "Начинает портиться"
	return "Скоро испортится!"
# --- end M22 fauna & farm
