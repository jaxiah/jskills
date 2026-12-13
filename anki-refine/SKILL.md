---
name: anki-refine
description: Review, diagnose, simplify, rewrite or split an existing Markdown Anki note identified by ^anki-... or an H4 heading. Use for single-note discussion, a local batch review of related cards, resuming a batch or 下一轮, and explicitly approved, scoped write-back.
---

# Anki Refine

For a single card or a correctness discussion, stay in chat. No batch or service is needed. For group revision, local review, or a pending batch round, follow [batch review](references/batch.md). Start a batch by showing the originals in the Web UI, then stop. Selecting a set of cards only defines what the learner can browse. Generate proposals only for a learner-prepared round after their chat request. Web approval selects a version. Only a separate, explicit user instruction in chat authorizes source changes.

## Understand the existing note

Treat each new anchor as a fresh read-only request. Locate the exact standalone ID or full H4 heading with literal search. Start with the named or most likely file, then the likely folder, then the vault. Verify the match is note metadata or a real heading, not a quoted reference or code sample. If ambiguous, show the candidates and resolve the choice before writing.

Read the full H4 and its immediate context. It ends **before the next H1, H2, H3 or H4**, or at EOF. Treat headings and separators inside code as literal. Keep H5 and deeper subsections inside the note. Preserve the source version for comparison at write-back.

- Recover why the learner saved this card. Look for a prediction they once made, the limit of a useful analogy, or the step that changed their mind. Use the original wording, comments and hand edits as evidence. Consult the linked discussion or nearby cards when needed. Leave uncertain personal history unstated. Check what makes review difficult now, such as an unclear question, a missing premise, a skipped inference, excess detail or a mistaken premise.
- Distinguish a wording request from a correction to your understanding of the target. If the learner says the common principle got lost, reorganize the explanation around it. A sentence added at the end may leave the original emphasis intact. See [revision examples](references/revisions.md) for an analogy and a shared quote.
- Honor the requested scope. If the question expresses their original confusion, preserve it. A back-only change leaves the entire front intact. If they ask about a concept or their own edit, answer that question first. When the target itself is misleading, explain why and discuss reframing or retiring the card. Never suspend or delete it on that basis alone.
- Use `ankify` for design and format. Keep the intended idea visible in the question and retain the example that makes it concrete. A description of an old coding mistake may need the actual faulty lines. Preserve useful quotes, analogies, notation, wiki embeds and sizes. Respect the chosen side for each figure. Put needed givens on the front and answer-revealing material on the back unless the learner chose otherwise.

## Reread the proposal

Before showing or submitting a revision, read the complete assembled card yourself as if you had forgotten the conversation. For Basic, does the opening of the back answer the H4? For Cloze, does each hidden part make sense with only the visible cues? Can you follow the reasoning from the front through each example, quote or figure to the intended conclusion? Repair missing links, abrupt shifts and repetition within the requested scope. Preserve verbatim material when requested. Keep this pass private and lightweight, with no extra review role or approval step.

## Iterate in chat

Give the **complete revised note** on the first proposal and after each requested revision, unless the user asks for a fragment or discussion only. Include the H4, original ID if present, context, separator where appropriate, answer, code and embeds. Say what the target is when requested or when it changes. Keep earlier agreed details and incorporate the latest correction in the same proposal.

A request to inspect, a suggested replacement or agreement with an idea is not write permission. A clear instruction such as `落盘` or `apply` authorizes only the identified note(s) and reviewed version, including any explicit final changes. Treat approval to replace one card and draft another separately. For a split, preserve the original ID on the continuing note and leave new notes without IDs. Never invent an ID.

## Write back

For ordinary anchored notes use the bundled [note.py](scripts/note.py) with Python 3.9+ (standard library only). Resolve the script relative to this skill. Supply the full standalone anchor in quotes. Run `read` during proposal preparation and keep its `sha256`. Example commands use PowerShell variables:

```powershell
python $script read $file $anchor
python $script replace $file $anchor --expect $proposalHash --input $approvedUtf8File
```

The second command requires approval. Supply exactly the accepted Markdown H4, without chat wrappers, via a UTF-8 file or raw UTF-8 stdin. The helper returns JSON with the file, heading line, note hash and Markdown. It preserves surrounding bytes and checks the ID and version. If the source note changed, compare the user's edits and reconcile the proposal before applying. Never bypass a conflict by refreshing the hash blindly.

The helper supports ordinary top-level ATX headings, fenced code and one existing ID directly below the H4, allowing blank lines. For unanchored notes, splits, unusual Markdown (e.g. Setext headings or nested containers), or unavailable Python, inspect the actual boundaries and use a scoped edit with the same version and ID checks. Resolve a rejected or ambiguous match before attempting another edit.

Identify the file and H4 before editing. Follow local formatting rules, including English half-width punctuation in Chinese. Check the actual change against the approved version, verify anchor uniqueness, affected links and embeds, and confirm adjacent content is intact. Report the file and heading briefly. Only proceed to `anki-sync` when publishing was requested.
