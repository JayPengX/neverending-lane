"""Seed town: Lantern Bay (燈灣鎮), a fictional coastal town mixing Taiwanese and
American small-town life. 12 founding characters with interlocking secrets,
agendas and families. Hand-authored so the first season starts strong; later
newcomers come from the lifecycle engine.
"""

from __future__ import annotations

from ..archive.store import Store
from .world import advance

LOCATIONS = [
    # id, en, zh, kind, capacity, (x, y) on a 32x20 tile map
    ("harbor", "The Harbor", "海港", "harbor", 20, (26, 14)),
    ("lighthouse", "Old Lighthouse", "老燈塔", "landmark", 4, (30, 3)),
    ("bakery", "Lin's Bakery", "林家麵包坊", "shop", 8, (12, 9)),
    ("cafe", "Lantern Café", "燈籠咖啡館", "cafe", 14, (16, 12)),
    ("bar", "The Rusty Anchor", "鏽錨酒吧", "bar", 18, (22, 11)),
    ("clinic", "Bayside Clinic", "海灣診所", "clinic", 10, (8, 4)),
    ("town_hall", "Town Hall", "鎮公所", "civic", 20, (14, 3)),
    ("temple", "Fu-An Temple", "福安宮", "temple", 30, (4, 12)),
    ("school", "Lantern Bay Elementary", "燈灣國小", "school", 40, (3, 5)),
    ("police", "Police Station", "派出所", "civic", 8, (19, 5)),
    ("night_market", "Night Market", "夜市", "market", 60, (10, 16)),
    ("beach", "Moonlight Beach", "月光沙灘", "beach", 40, (24, 18)),
    ("park", "Banyan Park", "榕樹公園", "park", 30, (18, 8)),
    ("hotel", "Seaview Hotel", "海景旅館", "hotel", 30, (28, 8)),
    ("lin_home", "Lin Family House", "林家老宅", "home", 6, (10, 9)),
    ("hayes_manor", "Hayes Manor", "海斯宅邸", "home", 8, (22, 3)),
    ("mei_tom_home", "Mei & Tom's House", "美與湯姆的家", "home", 5, (12, 6)),
    ("ray_house", "Ray's Shack", "雷的小屋", "home", 3, (27, 16)),
    ("ana_flat", "Flat above the Café", "咖啡館樓上", "home", 3, (17, 13)),
    ("ong_cottage", "Ong's Cottage", "翁家小屋", "home", 3, (5, 14)),
    ("grace_flat", "Grace's Apartment", "恩典的公寓", "home", 2, (20, 6)),
    ("guesthouse", "Seaside Guesthouse", "海邊民宿", "home", 6, (25, 15)),
]


def _voice(en: str, zh: str, speed: float = 1.0) -> dict:
    return {"en": en, "zh": zh, "speed": speed}


def _look(skin, hair, style, accent, glasses=False, extra=None) -> dict:
    d = {"skin": skin, "hair": hair, "hair_style": style, "accent": accent,
         "glasses": "yes" if glasses else "no"}
    d.update(extra or {})
    return d


CHARACTERS = [
    dict(id="ahma", name_en="Grandma Lin", name_zh="林阿嬤", birth_date="1960-02-11", gender="female",
         archetype="matriarch", big5={"O": 35, "C": 85, "E": 55, "A": 45, "N": 40},
         speech_style="blunt, proverbs, mixes in Taiwanese sayings, calls everyone 'child'",
         catchphrases=["Dough doesn't lie, child.", "In my day..."],
         appearance=_look("#d9a98a", "#d9d9d9", "bun", "#7a2e2e", glasses=True),
         voice=_voice("bf_emma", "zf_xiaoyi", 0.92), home="lin_home", job="bakery owner",
         workplace="bakery", mood=10, health=62, money=40000, reputation=60,
         agendas=[{"id": "a1", "text": "choose a worthy heir for the bakery before her health fails"}]),
    dict(id="mei", name_en="Mei Lin", name_zh="林美", birth_date="1997-06-03", gender="female",
         archetype="golden child", big5={"O": 55, "C": 80, "E": 60, "A": 55, "N": 65},
         speech_style="warm in public, sharp and controlled in private",
         catchphrases=["Everything is fine. Really."],
         appearance=_look("#e8c0a0", "#1d1410", "long", "#c0392b"),
         voice=_voice("af_heart", "zf_xiaoxiao"), home="mei_tom_home", job="head baker",
         workplace="bakery", mood=15, health=85, money=6000, reputation=55,
         agendas=[{"id": "a1", "text": "take over the family bakery from Grandma Lin"},
                  {"id": "a2", "text": "keep the truth about Leo's father hidden"}]),
    dict(id="kevin", name_en="Kevin Lin", name_zh="林凱文", birth_date="2002-09-21", gender="male",
         archetype="black sheep", big5={"O": 75, "C": 30, "E": 75, "A": 50, "N": 60},
         speech_style="charming, jokey, deflects with humor, startup jargon",
         catchphrases=["Trust me, this time it's different."],
         appearance=_look("#e3b896", "#20160f", "short", "#2e86c1"),
         voice=_voice("am_puck", "zm_yunxi", 1.05), home="lin_home", job="delivery driver",
         workplace="bakery", mood=-10, health=85, money=-180000, reputation=10,
         agendas=[{"id": "a1", "text": "repay his debts before anyone finds out"},
                  {"id": "a2", "text": "prove to his family he is not a failure"}]),
    dict(id="tom", name_en="Tom Hayes", name_zh="海斯湯姆", birth_date="1995-01-14", gender="male",
         archetype="saint", big5={"O": 60, "C": 85, "E": 50, "A": 90, "N": 30},
         speech_style="gentle, earnest, doctor's calm, avoids conflict",
         catchphrases=["Let's take a breath."],
         appearance=_look("#f0c8a8", "#8a5a2b", "short", "#1f618d", glasses=True),
         voice=_voice("am_michael", "zm_yunjian"), home="mei_tom_home", job="doctor",
         workplace="clinic", mood=20, health=90, money=15000, reputation=75,
         agendas=[{"id": "a1", "text": "get funding for a real hospital wing for the town"}]),
    dict(id="ray", name_en="Ray Hayes", name_zh="海斯雷", birth_date="1993-04-30", gender="male",
         archetype="hothead", big5={"O": 40, "C": 35, "E": 65, "A": 30, "N": 75},
         speech_style="gruff, short sentences, fisherman's slang, quick temper",
         catchphrases=["The sea doesn't care who you are."],
         appearance=_look("#c99a74", "#3b2414", "messy", "#5d6d7e", extra={"beard": "yes"}),
         voice=_voice("am_onyx", "zm_yunyang", 0.95), home="ray_house", job="fishing boat captain",
         workplace="harbor", mood=-15, health=80, money=2000, reputation=-5,
         agendas=[{"id": "a1", "text": "find out whether Leo is really his son"},
                  {"id": "a2", "text": "save his failing fishing business"}]),
    dict(id="eleanor", name_en="Eleanor Hayes", name_zh="海斯愛蓮", birth_date="1967-11-02",
         gender="female", archetype="matriarch",
         big5={"O": 45, "C": 90, "E": 70, "A": 35, "N": 45},
         speech_style="polished, political, icy politeness, never raises her voice",
         catchphrases=["This town remembers everything, dear."],
         appearance=_look("#f2d0b5", "#b5a58a", "bob", "#6c3483"),
         voice=_voice("bf_isabella", "zf_xiaobei", 0.95), home="hayes_manor", job="mayor",
         workplace="town_hall", mood=5, health=75, money=250000, reputation=50,
         agendas=[{"id": "a1", "text": "win re-election as mayor this autumn"},
                  {"id": "a2", "text": "keep the truth about the harbor fire buried"}]),
    dict(id="ana", name_en="Ana Chen", name_zh="陳安娜", birth_date="1998-03-08", gender="female",
         archetype="gossip", big5={"O": 70, "C": 50, "E": 90, "A": 60, "N": 55},
         speech_style="bubbly, fast, loves rumors, says 'honestly' a lot",
         catchphrases=["Honestly? You didn't hear it from me."],
         appearance=_look("#ecc4a4", "#4a2c1a", "ponytail", "#e67e22"),
         voice=_voice("af_bella", "zf_xiaoni", 1.08), home="ana_flat", job="café owner",
         workplace="cafe", mood=25, health=85, money=8000, reputation=35,
         agendas=[{"id": "a1", "text": "get the Lantern Café into a big travel magazine"},
                  {"id": "a2", "text": "win Tom's heart without losing Mei's friendship"}]),
    dict(id="victor", name_en="Victor Song", name_zh="宋維克", birth_date="1981-07-19", gender="male",
         archetype="schemer", big5={"O": 65, "C": 80, "E": 60, "A": 20, "N": 35},
         speech_style="smooth, persuasive, business metaphors, smiles while threatening",
         catchphrases=["Everyone has a price. Even nostalgia."],
         appearance=_look("#e6bc98", "#111111", "slick", "#17202a"),
         voice=_voice("bm_lewis", "zm_yunxia", 0.98), home="hotel", job="real-estate developer",
         workplace="hotel", mood=10, health=85, money=900000, reputation=0,
         agendas=[{"id": "a1", "text": "buy the harbor and the bakery land for his resort"},
                  {"id": "a2", "text": "bring the Hayes family down"}]),
    dict(id="daisy", name_en="Daisy Wu", name_zh="吳黛西", birth_date="2005-12-24", gender="female",
         archetype="mysterious stranger", big5={"O": 80, "C": 55, "E": 40, "A": 50, "N": 50},
         speech_style="guarded, dry wit, answers questions with questions",
         catchphrases=["Depends who's asking."],
         appearance=_look("#f1cfb3", "#2c3e50", "short_dyed", "#16a085", extra={"hair_tip": "#48c9b0"}),
         voice=_voice("af_nicole", "zf_xiaobei", 1.0), home="guesthouse", job="bartender",
         workplace="bar", mood=0, health=85, money=1200, reputation=0,
         agendas=[{"id": "a1", "text": "secretly stop her father's resort plan"}]),
    dict(id="ong", name_en="Uncle Ong", name_zh="翁伯", birth_date="1957-08-15", gender="male",
         archetype="wise fool", big5={"O": 60, "C": 50, "E": 70, "A": 85, "N": 25},
         speech_style="rambling stories, temple wisdom, terrible puns, always offering tea",
         catchphrases=["Sit, sit, have some tea first."],
         appearance=_look("#c8956d", "#efefef", "bald", "#b9770e", glasses=True),
         voice=_voice("bm_george", "zm_yunjian", 0.9), home="ong_cottage", job="temple caretaker",
         workplace="temple", mood=40, health=65, money=3000, reputation=70,
         agendas=[{"id": "a1", "text": "keep the old Lantern Festival alive"}]),
    dict(id="grace", name_en="Grace Huang", name_zh="黃恩典", birth_date="1995-10-05", gender="female",
         archetype="by-the-book officer", big5={"O": 40, "C": 90, "E": 45, "A": 55, "N": 50},
         speech_style="precise, formal, procedural, softens only with friends",
         catchphrases=["Facts first."],
         appearance=_look("#e9c2a0", "#0f0f0f", "bun", "#2c3e50"),
         voice=_voice("af_sarah", "zf_xiaoyi", 1.0), home="grace_flat", job="police officer",
         workplace="police", mood=5, health=90, money=9000, reputation=45,
         agendas=[{"id": "a1", "text": "become chief of police"}]),
    dict(id="leo", name_en="Leo Hayes", name_zh="海斯立歐", birth_date="2023-05-20", gender="male",
         archetype="innocent kid", big5={"O": 85, "C": 40, "E": 80, "A": 75, "N": 30},
         speech_style="curious kid, asks too many questions, says what adults won't",
         catchphrases=["But why?"],
         appearance=_look("#ecc6a6", "#3b2414", "messy", "#f4d03f"),
         voice=_voice("am_echo", "zm_yunxi", 1.15), home="mei_tom_home", job="student",
         workplace="school", mood=50, health=95, money=0, reputation=40, parents=["mei", "tom"],
         agendas=[{"id": "a1", "text": "convince his parents to get a dog"}]),
]

FAMILY = [
    ("ahma", "mei", "grandmother"), ("mei", "ahma", "granddaughter"),
    ("ahma", "kevin", "grandmother"), ("kevin", "ahma", "grandson"),
    ("mei", "kevin", "sister"), ("kevin", "mei", "brother"),
    ("mei", "tom", "spouse"), ("tom", "mei", "spouse"),
    ("tom", "ray", "brother"), ("ray", "tom", "brother"),
    ("eleanor", "tom", "mother"), ("tom", "eleanor", "son"),
    ("eleanor", "ray", "mother"), ("ray", "eleanor", "son"),
    ("mei", "leo", "mother"), ("leo", "mei", "son"),
    ("tom", "leo", "father"), ("leo", "tom", "son"),
    ("ray", "leo", "uncle"), ("leo", "ray", "nephew"),
    ("eleanor", "leo", "grandmother"), ("leo", "eleanor", "grandson"),
    ("victor", "daisy", "father"), ("daisy", "victor", "daughter"),
]

# (from, to, affection, trust, attraction, rivalry, respect, note)
RELATIONS = [
    ("mei", "tom", 55, 60, 45, 0, 70, "married nine years; comfortable, a little distant lately"),
    ("tom", "mei", 75, 85, 60, 0, 75, "adores her and trusts her completely"),
    ("mei", "ray", 20, 15, 35, 30, 20, "one night years ago she has never talked about"),
    ("ray", "mei", 45, 20, 55, 10, 30, "never stopped wondering about that night"),
    ("ray", "tom", 30, 25, 0, 60, 35, "the golden son vs the family disappointment"),
    ("tom", "ray", 55, 40, 0, 15, 40, "keeps trying to help his brother"),
    ("ana", "mei", 70, 75, 0, 15, 60, "best friends since primary school"),
    ("mei", "ana", 75, 85, 0, 5, 60, "the only one who knows her secret"),
    ("ana", "tom", 60, 60, 75, 0, 70, "secretly in love with him for years"),
    ("tom", "ana", 50, 55, 10, 0, 50, "a good friend, his wife's best friend"),
    ("ahma", "mei", 60, 55, 0, 0, 70, "proud of her but thinks she's too ambitious"),
    ("ahma", "kevin", 70, 25, 0, 0, 20, "her soft spot and her biggest worry"),
    ("mei", "kevin", 40, 10, 0, 45, 15, "resents covering for him all their lives"),
    ("kevin", "mei", 45, 30, 0, 50, 40, "tired of being compared to her"),
    ("eleanor", "tom", 75, 70, 0, 0, 80, "her pride and joy"),
    ("eleanor", "ray", 30, 15, 0, 20, 10, "her disappointment"),
    ("ray", "eleanor", 25, 10, 0, 40, 15, "she never forgave him for not being Tom"),
    ("eleanor", "ahma", 10, 5, 0, 55, 40, "old rivals since the harbor fire"),
    ("ahma", "eleanor", 5, 0, 0, 60, 35, "knows what the Hayes owe her family"),
    ("victor", "eleanor", -10, -20, 0, 80, 40, "the woman whose family ruined his"),
    ("eleanor", "victor", -5, -15, 0, 40, 45, "a useful investor she doesn't trust"),
    ("victor", "daisy", 20, 10, 0, 0, 10, "the daughter who left; doesn't know she's here"),
    ("daisy", "victor", -30, -50, 0, 50, 20, "hasn't spoken to him in five years"),
    ("daisy", "kevin", 30, 20, 40, 0, 20, "the funny delivery guy who flirts at the bar"),
    ("kevin", "daisy", 45, 25, 65, 0, 30, "can't figure her out, can't stop trying"),
    ("grace", "ray", 20, 25, 30, 0, 15, "shares his secret about last year's accident"),
    ("ray", "grace", 35, 40, 20, 0, 40, "owes her more than he can say"),
    ("grace", "kevin", 25, 15, 20, 0, 10, "suspects he is in trouble"),
    ("ong", "ahma", 65, 70, 10, 0, 70, "old friends; plays chess every Sunday"),
    ("ahma", "ong", 60, 70, 15, 0, 55, "the only man who can make her laugh"),
    ("ong", "eleanor", 30, 20, 0, 10, 40, "keeps her secret out of duty to the dead"),
    ("leo", "ray", 70, 70, 0, 0, 60, "fun Uncle Ray who takes him on the boat"),
    ("leo", "tom", 85, 85, 0, 0, 80, "his dad, his hero"),
    ("ana", "victor", 20, 10, 10, 0, 30, "a rich customer and a story"),
    ("victor", "kevin", 10, 5, 0, 0, -10, "a desperate man is a useful man"),
]

SECRETS = [
    dict(id="s1", about=["mei", "ray", "leo", "tom"],
         text="Leo's biological father is Ray, not Tom. It happened one night nine years ago.",
         known_by=["mei", "ana"], damage=10, reveal_pressure=30),
    dict(id="s2", about=["kevin"],
         text="Kevin has been quietly taking money from the bakery's accounts to pay a loan shark.",
         known_by=["kevin"], damage=6, reveal_pressure=25),
    dict(id="s3", about=["eleanor"],
         text="Eleanor's late husband started the harbor fire twenty years ago for the insurance; "
              "Eleanor helped cover it up. The Song family's warehouse burned with it.",
         known_by=["eleanor", "ong"], damage=9, reveal_pressure=15),
    dict(id="s4", about=["victor", "eleanor"],
         text="Victor is the son of the Song family ruined by the harbor fire; his resort plan is "
              "revenge on the Hayes family.",
         known_by=["victor"], damage=7, reveal_pressure=20),
    dict(id="s5", about=["daisy", "victor"],
         text="Daisy is Victor's estranged daughter, in town under her mother's surname to "
              "sabotage his resort.",
         known_by=["daisy"], damage=6, reveal_pressure=20),
    dict(id="s6", about=["ana", "tom"], text="Ana has been in love with Tom for years.",
         known_by=["ana"], damage=5, reveal_pressure=15),
    dict(id="s7", about=["grace", "ray"],
         text="Grace kept Ray's name out of the report on last year's boat accident that injured "
              "a tourist.",
         known_by=["grace", "ray"], damage=7, reveal_pressure=15),
    dict(id="s8", about=["ahma", "eleanor"],
         text="The bakery's land is still legally owned by the Hayes family because of an old "
              "unpaid loan from Grandma Lin's late husband.",
         known_by=["ahma"], damage=7, reveal_pressure=10),
]

LORE = [
    ("history", "Lantern Bay was founded by fishing families; the Lantern Festival marks the "
                "night the first boats came home through a storm.", ["ong"], 6),
    ("history", "Twenty years ago a fire destroyed half the harbor warehouses. Officially an "
                "accident. Eleanor's husband died two years later.", ["eleanor", "ahma"], 9),
    ("history", "Mei and Tom married nine years ago; Leo was born the next spring.",
     ["mei", "tom", "leo"], 7),
    ("history", "Kevin left for Taipei to start a company. It failed. He came back last month.",
     ["kevin", "ahma"], 6),
    ("event", "Victor Song arrived three weeks ago and booked the best suite at the Seaview Hotel.",
     ["victor"], 6),
    ("event", "Daisy Wu took a bartending job at the Rusty Anchor two weeks ago. Nobody knows "
              "where she came from.", ["daisy"], 5),
]

THREADS = [
    ("Ray has started asking about Leo's birthday.", ["ray", "mei", "leo"]),
    ("Victor wants to meet Grandma Lin about 'an offer for the land'.", ["victor", "ahma"]),
    ("The bakery's accounts don't add up this month.", ["mei", "kevin", "ahma"]),
    ("Eleanor's re-election campaign launches next month.", ["eleanor"]),
]

MEMORIES = [
    ("mei", "I told Ana everything about the night with Ray. She swore she'd never tell.", ["ana", "ray"], 9),
    ("ray", "Leo has my mother's stubborn chin. I keep noticing it.", ["leo"], 7),
    ("kevin", "The loan shark's man said: two months, or they come to the bakery.", [], 9),
    ("eleanor", "Ong still lights a candle for the Song family every fire anniversary.", ["ong"], 6),
    ("victor", "Eleanor Hayes shook my hand and didn't recognize the name Song.", ["eleanor"], 8),
    ("daisy", "My father walked right past me in the hotel lobby. He didn't look twice.", ["victor"], 8),
    ("ana", "Tom held the door for me and smiled. I need to stop doing this to myself.", ["tom"], 5),
    ("grace", "Ray thanked me again at the harbor. I hate that I did it.", ["ray"], 6),
    ("ahma", "Victor's letter offered three times what the bakery is worth. Why so much?", ["victor"], 7),
    ("tom", "The town council turned down the hospital wing funding again.", ["eleanor"], 6),
    ("ong", "Eleanor asked me again never to speak of the fire.", ["eleanor"], 8),
    ("leo", "Uncle Ray let me steer the boat! Dad would never let me.", ["ray", "tom"], 4),
]


def seed_town(store: Store, town_name_en: str = "Lantern Bay", town_name_zh: str = "燈灣鎮",
              start_date: str = "2031-03-01") -> None:
    """Create Lantern Bay in an empty store."""
    if store.event_count():
        raise RuntimeError("store already has a world")
    start = f"{start_date}T08:00"
    store.emit("town_founded", {
        "town": {"name_en": town_name_en, "name_zh": town_name_zh, "map": {"w": 32, "h": 20}},
        "start": start,
        "locations": [dict(id=i, name_en=en, name_zh=zh, kind=k, capacity=cap, pos=pos,
                           background=k) for i, en, zh, k, cap, pos in LOCATIONS],
    }, source="rule", sim_time=start)
    for c in CHARACTERS:
        store.emit("character_created", {"character": c}, actors=[c["id"]], source="rule")
    for a, b, rel in FAMILY:
        store.emit("relationship_set", {"from": a, "to": b, "family_relation": rel},
                   actors=[a, b], source="rule")
    for a, b, aff, tr, att, riv, resp, note in RELATIONS:
        store.emit("relationship_set", {"from": a, "to": b, "affection": aff, "trust": tr,
                                        "attraction": att, "rivalry": riv, "respect": resp,
                                        "note": note}, actors=[a, b], source="rule")
    store.emit("married", {"a": "mei", "b": "tom"}, actors=["mei", "tom"], source="rule",
               sim_time="2022-04-10T11:00")
    store.emit("fact_asserted", {"subject": "tom", "predicate": "believed_father_of", "object": "leo"},
               actors=["tom", "leo"], source="rule")
    store.emit("fact_asserted", {"subject": "ray", "predicate": "biological_father_of", "object": "leo"},
               actors=["ray", "leo"], source="rule")
    for s in SECRETS:
        store.emit("secret_created", {"secret": s}, actors=s["about"], source="rule")
    for i, (kind, text, chars, imp) in enumerate(LORE, 1):
        store.emit("lore_added", {"entry": {"id": f"l{i}", "sim_time": start, "kind": kind,
                                            "text": text, "characters": chars, "importance": imp}},
                   actors=chars, source="rule")
    for i, (text, chars) in enumerate(THREADS, 1):
        store.emit("thread_opened", {"thread": {"id": f"t{i}", "text": text, "characters": chars,
                                                "opened_at": start}}, actors=chars, source="rule")
    t = advance(start, minutes=-60)
    for i, (owner, text, parts, imp) in enumerate(MEMORIES, 1):
        store.emit("memory_added", {"memory": {"id": f"m{i}", "owner": owner, "sim_time": t,
                                               "text": text, "importance": imp,
                                               "participants": parts}},
                   actors=[owner], source="rule")
    store.commit()
    store.snapshot("seed")
