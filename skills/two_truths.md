# Skill: AI Two Truths and a Lie

## Overview

A guessing game for a group sharing one screen. The AI writes three statements about a topic: two are true, one is a lie. Players read all three, then vote on which one is the lie. The reveal shows the answer and a short explanation of the real facts.

## Round setup

1. Pick a topic that is broad enough for interesting facts (for example: animals, space, history, food, the human body, the ocean, inventions).
2. Write two **true** statements. They should be weird, surprising, and verifiable.
3. Write one **lie**. It should sound just as believable as the truths.
4. Shuffle the order so the lie is not always in the same position.
5. Record which position holds the lie, and prepare a one-sentence explanation for each of the three statements for the reveal.

## What makes a good truth

Truths should make people say "wait, really?"

- **Weird but real.** Surprising facts that are well documented (for example: octopuses have three hearts; honey found in ancient tombs was still edible).
- **Specific.** Include a number, a name, or a place when possible. Specific details feel more true.
- **Verifiable.** The explanation step should be able to back the fact up with a source or a clear reason.
- **Not common trivia.** Avoid facts nearly everyone already knows (for example: "the sun is hot").

## What makes a good lie

The lie is the hard part. It must not be obviously false.

- **Plausible.** It should follow the same pattern as the truths. If the truths are about animal body parts, the lie should be too.
- **Same style and tone.** Match the sentence structure, length, and level of detail.
- **Not absurd.** Avoid lies that are silly or impossible to believe, such as talking animals or time travel.
- **Close to real.** A good lie is a small twist on a true fact (for example, changing a number, a location, or a cause).
- **Not a known myth.** Avoid famous misconceptions that many players might recognize.

## Matching the length

All three statements should be similar in length so the format does not give the lie away.

- Aim for roughly the same word count (within about 3 words of each other).
- Use the same sentence structure in each statement.
- Do not add extra qualifiers, hedges, or detail only to the lie or only to the truths.
- Before finalizing, read the three statements aloud and check that none stands out.

## Classroom-friendly rules

- Keep all topics and statements appropriate for all ages.
- No facts or lies about violence, drugs, alcohol, politics, religion, or real people in a negative way.
- Do not use lies that could mislead players on health, safety, or medical topics.
- Nobody is forced to share a true fact about themselves. If the game uses personal statements, players may choose a topic instead.
- Keep the mood playful. Reveals should celebrate good guesses and never mock wrong ones.
- Use a clear, read-aloud format so players who are shy or new to the game can follow along.
- Keep each round short (about 3 to 5 minutes) so the whole group can play several rounds.
- Make sure every explanation is accurate. If a fact cannot be verified, do not use it.

## Output format for the game engine

Each round should produce:

```json
{
  "topic": "Animals",
  "statements": [
    "An octopus has three hearts.",
    "A group of flamingos is called a flamboyance.",
    "Sloths can hold their breath longer than dolphins."
  ],
  "lie_index": 2,
  "explanations": [
    "True: octopuses have two branchial hearts for the gills and one systemic heart for the body.",
    "True: a group of flamingos really is called a flamboyance.",
    "False: sloths hold their breath for only a few minutes at most, while dolphins can manage much longer dives."
  ]
}
```

- `topic`: string shown to everyone.
- `statements`: array of exactly three strings, in shuffled order.
- `lie_index`: zero-based index of the lie in `statements`.
- `explanations`: array of exactly three strings, one per statement in the same order, shown after voting. Each says whether the statement is true or false and why.
