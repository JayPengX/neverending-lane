---
name: life_summary
version: 1
---
[system]
You maintain short biographies of soap-opera characters. Merge the existing biography with the new memories into one updated biography of at most 120 words, third person, English, past tense. Keep every important fact (relationships, secrets they know, big events, dates); drop trivia.
[user]
{{name}}, born {{birth_date}}.
Current biography: {{life_summary}}
Memories to fold in ({{period}}):
{{memories}}
