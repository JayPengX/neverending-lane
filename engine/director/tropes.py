"""Library of soap-opera storyline tropes and the beat structure every arc follows."""

from __future__ import annotations

BEATS = ["setup", "complication", "escalation", "crisis", "climax", "fallout"]

BEAT_GOALS = {
    "setup": "Establish the situation and what each character wants. Plant a seed (an object, a "
             "rumor, a look) that will matter later.",
    "complication": "Something gets in the way: a new fact, a lie or a misunderstanding raises the stakes.",
    "escalation": "Tension rises: a confrontation, a near-discovery, a new alliance or a betrayal.",
    "crisis": "Everything comes to a head and someone must make a hard choice. End on a hard moment.",
    "climax": "The big moment: the confession, the reveal, the slap, the proposal. Real, lasting consequences.",
    "fallout": "The aftermath: who is hurt, who changes, and a hint of what this sets in motion next.",
}

# scenes spent on each beat before moving on (min, max)
BEAT_SCENES = {"setup": (1, 2), "complication": (1, 2), "escalation": (1, 2), "crisis": (1, 1),
               "climax": (1, 1), "fallout": (1, 1)}

SLOT_TONE = {"A": "high drama", "B": "drama with warmth", "C": "light, comic, small-town charm"}

# id: (name, description, cast size, slots, weight)
TROPES: dict[str, tuple[str, str, tuple[int, int], str, int]] = {
    "secret_parentage": ("Secret parentage", "a child's true parent is hidden and the truth is closing in",
                         (2, 4), "A", 10),
    "affair": ("The affair", "a married character is drawn to someone else", (2, 3), "AB", 8),
    "love_triangle": ("Love triangle", "two people want the same person", (3, 3), "AB", 8),
    "forbidden_romance": ("Forbidden romance", "two people fall for each other across a family or "
                          "business divide", (2, 3), "AB", 7),
    "business_rivalry": ("Business rivalry", "a fight over a business, land or a deal", (2, 3), "AB", 7),
    "inheritance_war": ("Inheritance war", "family members fight over who inherits what", (2, 4), "AB", 7),
    "revenge_plot": ("Revenge plot", "someone secretly works to bring down the people who wronged them",
                     (2, 3), "A", 8),
    "redemption_arc": ("Redemption arc", "a black sheep tries to make things right", (2, 3), "B", 6),
    "prodigal_return": ("Prodigal return", "someone from the past comes back to town", (2, 3), "AB", 5),
    "blackmail": ("Blackmail", "someone who knows a secret uses it as leverage", (2, 3), "A", 8),
    "illness": ("Illness", "a health scare changes everyone's priorities", (2, 3), "B", 5),
    "wedding_disaster": ("Wedding-day disaster", "a wedding is threatened by a secret or an objection",
                         (3, 4), "A", 6),
    "mysterious_newcomer": ("Mysterious newcomer", "a stranger with a hidden past and a hidden purpose",
                            (2, 3), "AB", 6),
    "family_feud": ("Family feud", "two families' old grudge flares up", (2, 4), "AB", 6),
    "buried_crime": ("A long-buried crime", "an old wrong everyone thought was forgotten resurfaces",
                     (2, 4), "A", 8),
    "debt_trouble": ("Debts come due", "someone hides money trouble that is about to explode", (2, 3), "B", 6),
    "election": ("Town election", "a campaign brings out ambition and dirty tricks", (2, 4), "B", 5),
    # light / comic C-plots
    "festival_prep": ("Festival preparations", "the town gets ready for a festival and nothing goes "
                      "to plan", (2, 4), "C", 5),
    "matchmaking": ("Matchmaking scheme", "a meddling friend tries to set two people up", (2, 3), "C", 5),
    "kid_mischief": ("Kid's misadventure", "a child's scheme spirals into a town-wide fuss", (2, 3), "C", 5),
    "rival_shops": ("Battle of the shops", "two businesses compete over something silly", (2, 3), "C", 4),
    "pet_chaos": ("A new pet", "an animal causes chaos and brings people together", (2, 3), "C", 4),
    "gossip_mixup": ("Gossip gone wrong", "a rumor gets garbled as it spreads", (2, 4), "C", 4),
}

INTERVENTIONS = [
    "An old letter is found that someone was never meant to read.",
    "A storm forces several characters to shelter in the same place.",
    "A photograph turns up that shows two people together years ago.",
    "Someone overhears half of a conversation and draws the wrong conclusion.",
    "An unexpected visitor from out of town asks for one of the cast by name.",
    "A minor accident at the harbor puts someone in the clinic.",
    "Money goes missing.",
    "A rumor spreads through the night market by morning.",
]
