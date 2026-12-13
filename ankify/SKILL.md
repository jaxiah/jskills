---
name: ankify
description: Draft new Anki notes from learning discussions, source material, examples or screenshots. Use for recall-target selection, question design, and Basic or Cloze Markdown formatting, including when rewriting a card with anki-refine.
---

# Ankify

Follow the learner's selection and the project's rules for what merits review. Draft complete notes in chat first. Write only the version and destination the user authorizes. Leave publishing to an explicit sync request.

Use Wozniak's [20 rules](references/20-rules.md) and [Nielsen's heuristics](references/augmenting-long-term-memory.md) as defaults. Minimize what must be actively recalled while preserving the cues and reasoning needed to recover an understanding the learner has already reached.

## Design the recall task

- Identify what the learner should be able to say, distinguish, predict or implement before turning the card over. Start from their original confusion, the mistaken prediction, or the step that made it click. If they already named the target, use it.
- Decide whether the example is itself the task or helps the learner recall a principle. For a concept, ask about the relationship in the example and explain what carries over if the names or numbers change. For a calculation or implementation, ask for the result or working solution the learner wants to practice.
- Keep one independently assessable target per card. A relationship can be one target, even if explaining it takes several steps. In a series, keep different angles that expose different mistakes. Avoid multiplying cards just by changing variable names or examples.

## Front

Read the prompt in isolation as if months had passed. Preserve a personal question, including a yes/no question, when it brings back the learner's actual doubt. State the assumptions, initial values or model needed to answer. Do not rely on a deck name, an adjacent card or the exercise number.

Keep the smallest example that recreates the decision. A waveform, quote, wrong line of code or diagram may be essential. Give a cue to the disputed choice without resolving it. For example, if the learner must identify the reset type, show the behavior without naming the type. Avoid adding tasks solely to force the learner to reproduce the notation used on the back.

## Back and review cost

Open a Basic back with a complete answer to the main question. Read the H4 and the opening together. If the heading asks whether two things must differ and the front ends by asking whether they can be the same, a bare yes or no is ambiguous. Name the subject and decisive condition. For a mechanism, give the causal link. For an implementation, show the requested working solution.

Keep the shortest explanation that restores understanding. If a step made the idea click, preserve it even when it takes several sentences. They need not reproduce this support verbatim. Prefer familiar terms and use bold sparingly for a genuinely useful distinction.

Write in the order a returning reader can follow. Introduce a symbol, time reference or change of viewpoint where the reader first needs it. When a figure or snippet carries a step of the argument, point to the feature that explains the result. For a comparison, it often helps to establish what stays the same, then show where the two cases diverge and why that matters. See [worked examples](references/explanations.md) for a mismatched answer and a missing step in reading a waveform.

Reread the finished card on its own, without relying on the surrounding discussion.

- Can the learner tell what to answer quickly, and check that answer without reading the entire explanation?
- If they forgot why, does the crucial step still make sense? For example, show which old enable a counter reads on the carry edge, then the next edge if needed to explain the delay.
- Cut repeated explanations, incidental precision, extra exercises and background. Keep long derivations and alternative solutions in the source. Avoid shifting excess prose to the front or compressing it into a dense sentence.
- If the essential material is still costly to review, narrow the question or propose a split only where each part earns its own review. Preserve explicitly requested code, figures and wording. Flag a significant remaining review cost briefly.

For Cloze, judge each generated card separately. An overview can keep a shared diagram and narrative visible while each deletion tests one relationship. Check what the remaining text and images reveal, respecting the learner's choice of cues. Reserve Back Extra for useful elaboration.

## Anki Note IDs

- `^anki-...` markers contain real Anki note IDs, not author-defined Markdown anchors. Anki creates these IDs, and the sync tool writes them back to Markdown.
- Never invent or manually add an ID when drafting or saving a new note, including timestamps, random numbers, or placeholder IDs. Leave new notes without an `^anki-...` marker until the sync tool creates the Anki note and writes back its actual ID.
- Preserve existing IDs when refining notes. Do not replace or remove them unless the user explicitly requests it; never generate replacement IDs yourself.

## Note Format

Each `####` heading begins one note. Use one of the Basic or Cloze structures below for that note; the note ends before the next Markdown heading of level 1-4 or at EOF. Heading-like lines in code blocks are literal.

### Shared Rules

- Never use `---` to separate notes. Separate consecutive notes with blank lines.
- Use at most one `---` separator within a note, outside code blocks. When present, leave exactly one blank line before and after it, and put nonempty content after it. Never end a note or file with `---`.
- Do not add labels or metadata fields merely to restate which content is the front or back.

### Basic

**Simple Q&A:** When the H4 is the complete prompt, put the answer directly below it. Do not use `---`.

```markdown
#### <specific prompt>

<answer>
```

**Front-side context:** When the prompt needs a code snippet, diagram, situational constraint, or knowledge scaffold, put that context after the H4. Use `---` to separate the full front from the answer.

```markdown
#### <specific prompt>

<context needed to interpret the prompt>

---

<answer>
```

### Cloze

Put at least one deletion in the H4 or in the text before any `---`. Use `{{c1::hidden text}}` or `{{c1::hidden text::hint}}`. Different numbers (`c1`, `c2`, ...) generate separate cards; repeating a number hides those deletions together on one card. Check each distinct `cN` against the one-recall-target rule.

Without `---`, the H4 and entire body appear on the recall side. When an answer-side supplement is needed, put it after `---`; it appears after revealing the answer on every card generated from the note. The supplement must be nonempty. A deletion that appears only below `---` does not make a Cloze note.

**One deletion, no supplement:**

```markdown
#### Queue removal order

A queue removes the {{c1::oldest}} item first.
```

**Independent deletions:** `c1` and `c2` generate two cards.

```markdown
#### Queue insertion and removal ends

A queue inserts at the {{c1::tail}} and removes from the {{c2::head}}.
```

**Grouped deletions:** Repeating `c1` generates one card hiding both parts.

```markdown
#### Queue insertion and removal as one pair

A queue {{c1::inserts at the tail}} and {{c1::removes from the head}}.
```

**Hint and answer-side supplement:**

```markdown
#### LRU cache eviction

An LRU cache evicts the {{c1::least recently used::recency criterion}} entry.

---

Recency refers to accesses, not insertion order.
```

**Invalid placement:** The only deletion is below `---`, so this is not a Cloze note.

```markdown
#### LRU cache eviction

Which entry does the cache evict?

---

The {{c1::least recently used}} entry.
```

### Example: Note Boundaries

**Bad:** `---` is used between notes and left at the end.

```markdown
#### What is the time complexity of binary search?

O(log n).

---

#### What is the space complexity of iterative binary search?

O(1).

---
```

**Good:** Each new H4 starts the next note; no separator is needed.

```markdown
#### What is the time complexity of binary search?

O(log n).

#### What is the space complexity of iterative binary search?

O(1).
```
