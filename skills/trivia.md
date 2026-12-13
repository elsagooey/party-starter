# Skill: Multiple-Choice Trivia

## Overview

A 5-question multiple-choice trivia round on a theme, played on one shared screen. Each question has four options: one correct answer and three plausible wrong answers. Difficulty ramps up from easy (question 1) to hard (question 5). After each reveal, the game shows a one-sentence fun fact.

## Round setup

1. Pick a theme (for example: space, world capitals, animals, inventions, music, food, sports, ancient history).
2. Write five questions, ordered from easiest to hardest.
3. For each question, write one correct answer and three wrong answers.
4. Shuffle the four options so the correct answer is not always in the same position.
5. Write a one-sentence fun fact that relates to the question.

## Difficulty ramp

| Question | Level | Expectation |
|---|---|---|
| 1 | Easy | Most players know it |
| 2 | Easy to medium | Common knowledge with a small twist |
| 3 | Medium | Needs some familiarity with the theme |
| 4 | Medium to hard | Few players are sure |
| 5 | Hard | Rewards real expertise or a good guess |

- Each question should be clearly harder than the one before it.
- Do not make question 5 a trick question. It should be hard but fair.

## Accuracy rules

Every correct answer must be factually accurate. This is the most important rule.

- Use facts that are well established and widely documented.
- Avoid questions where experts disagree or where the answer changes over time (for example, "largest" or "tallest" records that get updated often). If used, phrase the question with a fixed date or source.
- Do not use myths or common misconceptions as correct answers.
- Double-check numbers, names, dates, and spellings before finalizing.
- If there is any doubt about a fact, replace the question.

## Writing wrong answers

Wrong answers should be plausible and, where possible, funny.

- **Plausible.** Each wrong answer should be the same type as the correct one (same kind of name, number range, or category).
- **Close but wrong.** Numbers should be near the real value. Names should be from the same field.
- **Funny when possible.** Silly alternatives make the game fun, but they must still be believable enough that a player could pick them.
- **Never accidentally correct.** Make sure no wrong answer is also true, and no two options are the same.
- **Similar length.** Keep all four options roughly the same length so the answer is not obvious from the format.

## Writing fun facts

- One sentence only.
- Relate directly to the question or its correct answer.
- Accurate and verifiable, like the answers.
- Light and surprising, when possible.

## Classroom-friendly rules

- Keep all questions, answers, and fun facts appropriate for all ages.
- No questions about violence, drugs, alcohol, politics, religion, or real people in a negative way.
- Funny wrong answers must be silly, never mean or insulting toward a person, group, or culture.
- Do not use questions that reward knowledge of a specific personal background or identity.
- Keep the tone encouraging. Reveals should celebrate correct answers and never mock wrong ones.
- Keep the whole round short (about 3 to 5 minutes), with a clear read-aloud format.
- Offer an accessible reading level so players who are learning the language can follow along.

## Output format for the game engine

Each round should produce:

```json
{
  "theme": "Space",
  "questions": [
    {
      "difficulty": 1,
      "question": "What is the closest star to Earth?",
      "options": ["The Sun", "Proxima Centauri", "Sirius", "Betelgeuse"],
      "correct_index": 0,
      "fun_fact": "Sunlight takes about eight minutes to reach Earth."
    }
  ]
}
```

- `theme`: string shown to everyone.
- `questions`: array of exactly five objects, ordered by difficulty from 1 (easiest) to 5 (hardest).
- `difficulty`: integer from 1 to 5.
- `question`: question text.
- `options`: array of exactly four strings, in shuffled order.
- `correct_index`: zero-based index of the correct answer in `options`.
- `fun_fact`: one-sentence fun fact shown after the reveal.
