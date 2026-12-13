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
