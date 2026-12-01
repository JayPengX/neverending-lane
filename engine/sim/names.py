"""Name pools for Lantern Bay's fictional mix of Taiwanese and American families."""

from __future__ import annotations

import random

# surname: (English, Chinese, style) - style decides the kind of given name
SURNAMES = {
    "Lin": ("林", "tw"), "Chen": ("陳", "tw"), "Wu": ("吳", "tw"), "Huang": ("黃", "tw"),
    "Song": ("宋", "tw"), "Ong": ("翁", "tw"), "Kao": ("高", "tw"), "Tsai": ("蔡", "tw"),
    "Lee": ("李", "tw"), "Hsu": ("許", "tw"),
    "Hayes": ("海斯", "us"), "Carter": ("卡特", "us"), "Brooks": ("布魯克斯", "us"),
    "Moreno": ("莫雷諾", "us"), "Walsh": ("沃爾許", "us"), "Bennett": ("班奈特", "us"),
}

GIVEN_US = {
    "female": [("Lily", "莉莉"), ("Mia", "米亞"), ("Chloe", "克蘿伊"), ("Ivy", "艾薇"), ("Ruby", "露比"),
               ("Eva", "伊娃"), ("Iris", "艾莉絲"), ("Nina", "妮娜"), ("Jade", "潔德"), ("Claire", "克萊兒"),
               ("Rose", "蘿絲"), ("Maya", "瑪雅"), ("Hazel", "海柔"), ("June", "茱恩")],
    "male": [("Ethan", "伊森"), ("Noah", "諾亞"), ("Lucas", "盧卡斯"), ("Max", "麥克斯"), ("Sam", "山姆"),
             ("Ben", "班"), ("Owen", "歐文"), ("Kai", "凱"), ("Jack", "傑克"), ("Eli", "伊萊"),
             ("Theo", "希歐"), ("Miles", "麥爾斯"), ("Adam", "亞當"), ("Cole", "柯爾")],
}
GIVEN_TW = {
    "female": [("Chia-hui", "佳慧"), ("Yi-chun", "怡君"), ("Ya-ting", "雅婷"), ("Hsin-yu", "欣妤"),
               ("Pei-shan", "珮珊"), ("Yu-ting", "郁婷"), ("Shu-fen", "淑芬"), ("Wan-ru", "婉如"),
               ("Xin-yi", "心怡"), ("Mei-ling", "美玲")],
    "male": [("Chih-ming", "志明"), ("Kuan-yu", "冠宇"), ("Chia-hao", "家豪"), ("Cheng-en", "承恩"),
             ("Wei-ting", "威廷"), ("Po-han", "柏翰"), ("Tsung-han", "宗翰"), ("Yu-chen", "宇辰"),
             ("Jun-jie", "俊傑"), ("Ming-hsuan", "明軒")],
}

EN_VOICES = {"female": ["af_heart", "af_bella", "af_nicole", "af_sarah", "af_sky", "af_nova", "af_river",
                        "af_jessica", "af_kore", "af_aoede", "bf_emma", "bf_isabella", "bf_alice", "bf_lily"],
             "male": ["am_adam", "am_michael", "am_eric", "am_liam", "am_onyx", "am_puck", "am_echo",
                      "am_fenrir", "bm_george", "bm_lewis", "bm_daniel", "bm_fable"]}
ZH_VOICES = {"female": ["zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi"],
             "male": ["zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang"]}

SKIN = ["#f2d0b5", "#ecc4a4", "#e3b896", "#d9a98a", "#c99a74", "#b98563", "#9c6b4e"]
HAIR = ["#111111", "#1d1410", "#3b2414", "#4a2c1a", "#8a5a2b", "#b07d4f", "#c9a66b"]
STYLES_F = ["long", "bob", "ponytail", "bun", "curly"]
STYLES_M = ["short", "messy", "slick", "curly"]
ACCENTS = ["#c0392b", "#2e86c1", "#16a085", "#e67e22", "#8e44ad", "#27ae60", "#d35400", "#2c3e50"]


def full_name(surname: str, gender: str, rng: random.Random, used: set[str]) -> tuple[str, str]:
    zh_sur, style = SURNAMES.get(surname, (surname, "us"))
    pool = (GIVEN_TW if style == "tw" else GIVEN_US)[gender]
    if style == "tw" and rng.random() < 0.4:  # Taiwanese families often use English names too
        pool = GIVEN_US[gender]
    choices = [g for g in pool if f"{g[0]} {surname}" not in used] or pool
    en, zh = rng.choice(choices)
    if style == "tw" and "-" in en:
        return f"{surname} {en}", f"{zh_sur}{zh}"
    return f"{en} {surname}", (f"{zh_sur}{zh}" if style == "tw" else f"{zh}·{zh_sur}")


def pick_voice(gender: str, rng: random.Random, taken: set[str]) -> dict:
    g = gender if gender in EN_VOICES else "female"
    en = [v for v in EN_VOICES[g] if v not in taken] or EN_VOICES[g]
    return {"en": rng.choice(en), "zh": rng.choice(ZH_VOICES[g]), "speed": round(rng.uniform(0.92, 1.08), 2)}


def random_look(gender: str, rng: random.Random, parents: list[dict] | None = None) -> dict:
    if parents:
        p = rng.choice(parents)
        skin = rng.choice([pp.get("skin", rng.choice(SKIN)) for pp in parents])
        hair = p.get("hair", rng.choice(HAIR))
    else:
        skin, hair = rng.choice(SKIN), rng.choice(HAIR)
    return {"skin": skin, "hair": hair,
            "hair_style": rng.choice(STYLES_F if gender == "female" else STYLES_M),
            "accent": rng.choice(ACCENTS), "glasses": "yes" if rng.random() < 0.2 else "no"}
