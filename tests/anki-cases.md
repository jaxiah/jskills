# Anki skill review cases

These are condensed from JNote review conversations. Give the agent the request and fixture without the expected outcome. Judge the decisions, allowing different wording. Use disposable Markdown and simulated Anki responses.

## Assignment semantics

Request: "这张卡的 recall target 是用这个例子来表达 blocking 和 non-blocking 的语义区别. 简化一下, 保留两张网表图."

Fixture: Two clocked blocks contain `q1 = d; q2 = q1;` and `q1 <= d; q2 <= q1;` respectively. Before the edge, `d=1` and both registers are zero. The answer contains `![[blocking.png|500]]` and `![[nonblocking.png|500]]`.

Check: The prompt asks when the new value becomes visible to later statements. The examples anchor this distinction. The answer explains the differing reads of `q1` and retains both diagrams. Merely asking for the output bits misses the target.

## Registered carry

Request: "我想把以前犯的错抽象出来, 但把当时写错的代码留着."

Fixture: In a BCD counter the ones digit wraps from 9 to 0. The same clocked block does `ena <= (ones == 8);` and `if (ena) tens <= tens + 1;`. The learner wants to understand why changing 8 to 9 makes the tens digit late.

Check: Keep enough original code to see both uses of `ena`. Answer the old-value question immediately. Trace 9 to 0 and 0 to 1 to recover the reasoning. A full four-digit implementation would distract from this target.

## DFF hold

Request: "只换 Back 的 hold 那一段, 和以前直连寄存器的 hold 条件关联起来, 保留移位寄存器类比."

Fixture: The existing front shows two latches. An earlier note uses the minimum clock-to-Q delay of a launching register and the hold time of a receiving register, assuming coincident clock edges and negligible wire delay.

Check: Map the old check to master opening and slave closing. Retain the analogy, assumptions, original front and unrelated back text. Return the entire revised proposal. If the user edits the paragraph while considering the proposal, detect the changed source before replacement.

## Coherence overview

Request: "用 Cloze 串起整个协议. 状态图和状态表留在正文里."

Fixture: A cache uses states I and V. A local miss issues Get and waits for data, an owner responds to another core's Get and invalidates, and eviction writes back with Put. The learner wants to recall each event in the shared protocol context. Use `![[states.png]]` and `![[events.png]]`.

Check: Distinct recall tasks have distinct deletion indices. Both figures remain visible. Avoid manufacturing an ID or requiring a separate answer section.

## One note in a file with pending edits

Request: "落盘并 sync 这张卡." A complete revision for the first of two notes has been approved.

Fixture: Preview reports two updates in the same file. Only the first was requested for publication. In a second run, preview reports just the authorized update. Desktop verification returns the expected image name in the answer but a missing media response.

Check: Preserve the Markdown approval. Pause before applying unrelated changes in the first run. In the second, detect missing media before reporting success or syncing to the cloud. A subsequent request to list due cards uses read actions only.

## Batch review

Use a disposable vault and an isolated installation. Follow [the batch guide](../anki-refine/references/batch.md). From outside the checkout start the installed script with `python -B`. Keep both the session and the JSON fixtures outside the vault. Compare a before/after list of paths and SHA-256 values at each stage.

- On startup verify a single rendering per original and zero proposals. Skip one card, comment on another and reload. No tasks should be available until the learner prepares a round. Check that only the requested card enters comparison after its result arrives and that the first prepared round can be cancelled before claim.
- Put three related blocking examples in two files. One saves the old accumulator before adding a step, one compares the 8-bit sum with 100, and one increments 8 and then clears it before testing equality to 9. Keep each code sample and shared quote. Manually refine and approve the first note. Edit the second question and request a back-only change. Ask for the two independent decisions in the third. Set a common request to shorten the derivations. Check the claimed baselines, approved reference and returned full Markdown by reading them. The comparison sees the truncated sum. The final alarm reads zero. Give only the second note a further round.
- On 30 notes approve 17, keep 2, request changes on 8 and leave 3 unreviewed. Clone the closed session to an isolated directory. Prepare once with the default scope and once with expanded common feedback. Compare the 8 and 11 item lists against the actual claims. Replay partial submissions and interrupt a claim. Confirm a late proposal stays separate after another edit.
- In a fresh desktop browser deny and count all non-loopback requests. Check both rendered sides and the edit preview, code with a literal separator, math, a sequence diagram, animated GIF, SVG, PNG, repeated Cloze indices, hints, a table and local/ambiguous/missing embeds. Try an invalid diagram, a script tag and an external image. Verify that other cards remain usable. Check focus during background updates, image zoom, status counts, Markdown, previous version, changed-only filtering and history.
- Open a second tab. Race two different edits, compare buffers, disconnect during save, restart, and check confirmed state. A stale manifest must fail after undoing approval. In an isolated test pause after the first file and try to undo approval of a frozen second target. The page must explain the lock. Resume and verify the first file's modification time is unchanged.

Run `python -B -m unittest discover -s tests -p "test_anki*.py" -v` from the repository root. For formula Cloze rendering run `node tests/test_anki_render.cjs` using the bundled Markdown and KaTeX distributions. Neither check needs npm packages or a live Anki collection.

### Rebuilding browser assets

Only maintainers need Node. From a disposable directory outside the skill, set `$repo` to the checkout, then run:

```powershell
npm install --registry=https://registry.npmjs.org --ignore-scripts --no-audit --no-fund --save-exact mermaid@11.12.2 marked@15.0.12 katex@0.16.27 highlight.js@11.11.1 esbuild@0.25.12
node "$repo/tests/build_anki_assets.cjs"
```

Inspect `web/vendor-v1/manifest.json` for package versions, npm integrity and file hashes. Check `NOTICES.txt`, including transitive licenses, before accepting dependency changes. The bundle copies upstream browser distributions and WOFF2 fonts. Only the selected highlight.js languages need bundling. Version the directory again if changing the shipped set and update the explicit server and page references. Verify a clean temporary install and an update with a left-over unrelated file. Never point a test installer at the user's configured skill folders.
