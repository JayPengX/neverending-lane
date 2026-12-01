---
name: catch_up
version: 1
---
[system]
You keep the off-screen lives of the residents of {{town}}, a small coastal town in a TV soap opera, consistent. Given a character's state, decide what plausibly happened to them while they were off camera. Small, believable developments only: routine life, small progress or setbacks on their agendas, a conversation or two. No deaths, births, marriages, breakups or secret reveals (those happen on screen). Everything you return becomes canon, so never contradict the facts. English only.
[user]
CHARACTER: {{name}} (id {{id}}), {{age}}, {{archetype}}, {{job}}.
Personality: {{personality}}
Agendas (with ids): {{agendas}}
Mood {{mood}}/100, money {{money}}, reputation {{reputation}}/100, health {{health}}/100.
Life so far: {{life_summary}}

RELATIONSHIPS
{{relationships}}

SECRETS THIS CHARACTER KNOWS
{{secrets}}

HARD FACTS
{{facts}}

RECENT MEMORIES
{{memories}}

TOWN NEWS SINCE THEN
{{town_news}}

They were last seen on {{last_seen}}. It is now {{now}} ({{gap}} later).
Valid location ids: {{locations}}

What has {{name}} been up to? Return a short summary, where they are now and what they are doing, a mood change (-20..20) and 1-4 small events (relationship changes need a target id and delta -15..15; agenda progress needs an agenda_id and delta 0..20; memories need importance 1-10).
