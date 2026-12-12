"""T82: write Content/SaltHorizon/Data/Story.json from the real L_IslandSlice: find dry land on the atolls
(the station on the South atoll, camps on West, East and SE), the wreck of the schooner for the generator,
and a spot on the outer ring between home and the station for the old shark «Капитан».
Run: tools/ue/run_editor.sh gen_t82_story.py t82_story
The texts are original (the «Альбатрос» expedition, Salt Horizon's own story)."""
import json
import math
import sys

sys.path.insert(0, r"C:\SaltHorizon\tools\ue")
import sh_common as C
import unreal

OUT = r"C:\SaltHorizon\Content\SaltHorizon\Data\Story.json"
MESH = "/Game/SaltHorizon/Story/Story_{0}/SM_Story_{0}"

actors = {a.get_actor_label(): a for a in C.actor_sub.get_all_level_actors()}
water = [a for a in actors.values() if a.get_class().get_name() in ("WaterBodyOcean", "WaterZone", "WaterBodyCustom")]


def ground(x, y):
    h = unreal.SystemLibrary.line_trace_single(C.world(), unreal.Vector(x, y, 3000.0), unreal.Vector(x, y, -4000.0),
                                               unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, water,
                                               unreal.DrawDebugTrace.NONE, True)
    if h:
        t = h.to_tuple()
        if t[0]:
            return float(t[4].z)
    return None


def land_spot(label):
    """Centre of the dry land of an atoll: the mean of sample points at least 60 cm above the sea, and the
    sample point nearest to it (so the spot is on land even for a ring)."""
    a = actors[label]
    o, e = a.get_actor_bounds(False)
    pts = []
    n = 24
    for i in range(n):
        for j in range(n):
            x = o.x + (i / (n - 1) - 0.5) * 2 * e.x * 0.9
            y = o.y + (j / (n - 1) - 0.5) * 2 * e.y * 0.9
            z = ground(x, y)
            if z is not None and z > 60.0:
                pts.append((x, y, z))
    if not pts:
        C.log("T82", f"{label}: no dry land")
        return None, []
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    best = min(pts, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
    C.log("T82", f"{label}: {len(pts)} dry samples, spot {best}")
    return best, pts


def toward(a, b, d):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    return (a[0] + dx / L * d, a[1] + dy / L * d)


story_actors = []


def put(id_, kind, model, x, y, yaw=0.0, scale=1.0, zoff=0.0, ground_=True, z=0.0, **extra):
    d = {"Id": id_, "Kind": kind, "Mesh": MESH.format(model), "Location": [round(x, 1), round(y, 1), round(z, 1)],
         "Yaw": yaw, "Scale": scale, "Ground": ground_, "ZOffset": zoff}
    d.update(extra)
    story_actors.append(d)


# --- weather station on the South atoll
station, south_pts = land_spot("T55_Atoll_South")
sx, sy, sz = station
home = (0.0, 0.0)
face = math.degrees(math.atan2(home[1] - sy, home[0] - sx))  # the radio faces home
put("station_mast", "Prop", "mast", sx - 250.0, sy + 120.0, yaw=face, scale=2.0)
put("station_crate", "Prop", "expedition_crate", sx, sy, yaw=face)
put("station_radio", "Radio", "radio", sx, sy, yaw=face + 180.0, zoff=30.0)
put("station_lantern", "Prop", "lantern", sx + 120.0, sy - 90.0, yaw=face)
# pier on the shore toward home: the dry sample nearest to home
shore = min(south_pts, key=lambda p: (p[0] - home[0]) ** 2 + (p[1] - home[1]) ** 2)
put("station_pier", "Prop", "pier", shore[0], shore[1], yaw=face + 90.0, zoff=-40.0)
put("station_lifebuoy", "Prop", "lifebuoy", shore[0] + 60.0, shore[1] + 60.0, yaw=face, zoff=20.0)

# --- buoys marking the outer ring on the way to the station
for k, frac in enumerate((0.35, 0.6, 0.85)):
    bx, by = toward(home, (sx, sy), math.hypot(sx, sy) * frac)
    put(f"ring_buoy_{k}", "Prop", "buoy", bx, by, ground_=False, z=-60.0)

# --- three abandoned camps
CAMPS = [
    ("T55_Atoll_West", "camp_west", "Лагерь на западном атолле",
     "12 марта. «Альбатрос» лёг на риф у большого острова. Капитан приказал снять генераторы, но корма ушла под воду "
     "раньше, чем мы успели. Нас семеро. Вода — дождевая, еда — крабы. Метеостанция К. должна быть южнее: если "
     "оживить её радио, нас услышат на большой земле.",
     {"rope": 3, "cloth": 2, "bandage": 2}),
    ("T55_Atoll_East", "camp_east", "Лагерь на восточном атолле",
     "Третья неделя. Шторма приходят по расписанию: десять дней тихо, потом два дня ад. Мачту метеостанции видно "
     "с высоких пальм в ясный день. Между нами и ней — внешнее кольцо рифа. Там ходит старая акула, вся в шрамах. "
     "Мы зовём её Капитаном: она всегда возвращается.",
     {"scrap": 3, "nails": 6, "salt": 2}),
    ("T55_Atoll_SE", "camp_se", "Последняя запись",
     "Генератор лежит в корме «Альбатроса», привязан к палубе. Нам не хватило ни лодки, ни храбрости. Если ты это "
     "нашёл: подними генератор, переживи сезон штормов, чтобы понять, как крепить мачту, и иди на юг. Радио "
     "оживёт от генератора и горсти железа. — К., последний на этом атолле.",
     {"scrap": 2, "herbal_kit": 1, "jerrycan": 1}),
]
for label, cid, title, text, loot in CAMPS:
    spot, _ = land_spot(label)
    if not spot:
        continue
    x, y, z = spot
    put(cid, "Camp", "expedition_crate", x, y, yaw=37.0, PageTitle=title, Page=text, Loot=loot)
    put(cid + "_crate", "Prop", "crate", x + 160.0, y - 80.0, yaw=12.0)
    put(cid + "_lantern", "Prop", "lantern", x - 110.0, y + 70.0)

# --- the generator on the wreck's stern
stern = actors["T41_Wreck_HullStern"].get_actor_location()
put("wreck_generator", "Generator", "generator", stern.x, stern.y, yaw=20.0, zoff=5.0)

# --- the old shark on the outer ring, two thirds of the way to the station
cx, cy = toward(home, (sx, sy), math.hypot(sx, sy) * 0.66)

story = {
    "Station": [round(sx, 1), round(sy, 1), round(sz, 1)],
    "Captain": [round(cx, 1), round(cy, 1), -500.0],
    "EndingRescue": "Через двое суток на горизонте показался дымок. Катер береговой охраны встал у рифа, и к атоллу "
                    "пошла шлюпка. Вы оглянулись на мачту метеостанции, на костёр на берегу, на плот у причала — и "
                    "впервые за долгое время подумали, что будете скучать по этой воде.",
    "EndingStay": "Вы выключили передатчик. Генератор затих, огонь на мачте погас. Острова никуда не денутся: приливы, "
                  "шторма, акулы и тишина. Солёный горизонт теперь ваш.",
    "Actors": story_actors,
}
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(story, f, ensure_ascii=False, indent=1)
    f.write("\n")
C.log("T82", f"wrote {OUT}: {len(story_actors)} actors, station {station}, captain {(cx, cy)}")
unreal.SystemLibrary.quit_editor()
