# Skill: Who's the Imposter

## Overview

A social deduction icebreaker for a group sharing one screen. Everyone gets a secret word except one player, the imposter. The imposter gets only the category and a vague hint. Players take turns giving clues, then vote on who they think the imposter is.

## Round setup

1. Pick a category (for example: Animals, Foods, Places, Jobs, Movies, Sports).
2. Pick one specific secret word from that category.
3. Write a vague hint for the imposter. The hint should fit the category but not reveal the word.
4. Assign one player at random as the imposter. Everyone else gets the secret word.
5. Show each player their role privately (on their own device or by turning away from the shared screen). The shared screen shows only the category and the number of players.

## Turn order

1. Each player says one clue about the secret word, going around the room in order.
2. Clues should be short (one word or one sentence).
3. Non-imposters try to hint at the word without making it too obvious.
4. The imposter tries to blend in without knowing the word.
5. After one full round of clues, players vote on who they think the imposter is.

## Winning

- **Crew wins** if the imposter is voted out.
- **Imposter wins** if the imposter is not voted out, or if the imposter correctly guesses the secret word after being caught.

## What makes a GREAT round

Word choice decides the fun. Avoid bland, obvious words.

- **Specific, not generic.** Prefer "axolotl" over "dog", "lighthouse" over "building", "karaoke" over "music".
- **Vivid and concrete.** Words people can picture or describe in a few clues.
- **Clues are possible but not trivial.** A good word lets non-imposters give subtle hints, and lets the imposter bluff with a plausible guess.
- **Mixed difficulty.** Include some easy words and some tricky ones across a session.
- **Avoid overlap.** Don't reuse a word within the same session.
- **Hint quality.** The imposter hint should be vague enough to be a bluff (for example: category "Animals", secret word "axolotl", imposter hint "It lives in water" is good; "It's a salamander" is too revealing).
- **Fit the room.** Adjust themes to the group (school, office, family, mixed crowd).

## Classroom-friendly rules

- Keep all words and hints appropriate for all ages.
- No words or categories involving violence, drugs, alcohol, politics, religion, or real people.
- No personal questions or prompts that embarrass players.
- Nobody is forced to speak. A player may pass once, and the teacher or host decides how that counts.
- Accusations stay playful. No bullying, and the host can end a round early if it gets heated.
- Keep rounds short (about 5 to 10 minutes) so every player gets a turn.
- Use a clear, read-aloud format so players who are shy or new to the game can follow along.

## Output format for the game engine

Each round should produce:

```json
{
  "category": "Animals",
  "secret_word": "axolotl",
  "imposter_hint": "It lives in water and is a little unusual looking.",
  "discussion_question": "What is the weirdest place you have ever seen one of these?",
  "imposter_index": 2
}
```

- `category`: string shown to everyone.
- `secret_word`: string shown only to non-imposters.
- `imposter_hint`: string shown only to the imposter. It must not contain the secret word.
- `discussion_question`: open-ended question the group discusses during the round.
- `imposter_index`: zero-based index of the imposter in the player list.
