---
name: math-for-ai
description: >-
  Explain mathematical methods, algorithms, and model components across AI (neural network
  operators, optimization/backprop, generative/probabilistic methods, RL/alignment, and
  foundational ML math) with deep Simplified Chinese study guides, clear visuals, and
  verified pure-NumPy implementations. Use when the user wants to deeply understand the
  math behind an AI model or algorithm, derive formulas step-by-step, implement an
  algorithm from scratch in NumPy, or dissect a model component-by-component.
---

# Math for AI

Turn any AI mathematical method, algorithm, or model component into a **standalone, publishable-quality study guide** paired with a **transparent pure-NumPy implementation**, **executable verification**, and **purpose-built visuals**.

## Operating Modes & Scope Guardrail

- **Mode A — Single Topic Deep-Dive (Default)**: One method, algorithm, or operator. Output to `<name>/` containing `<name>.md`, `<name>_impl.py`, and any `<name>_<role>.py` helpers / visual assets.
- **Mode B — Multi-Unit Model / System Series**: Dissecting an entire model or multi-component pipeline. Agree on the ordered component list inline (no heavyweight PRD/issue trackers), create `00_overview/overview.md`, then complete **one unit per pass**. See [Model & System Decomposition Guide](references/model-decomposition.md) for series layout, E2E runners, and (opt-in only) real-checkpoint alignment.
- **One-Unit-at-a-Time (CRITICAL)**: Process **exactly one** topic/component per pass. Batching multiple components degrades depth into shallow summaries. If asked to cover a whole model or multiple methods, outline the breakdown first, confirm the starting unit, finish that single unit thoroughly, and pause.

## File Naming Convention

- **Prefix all per-topic files with the topic name**: `<name>.md` for the study guide and `<name>_<role>.py` for every Python file (e.g., `<name>_impl.py`, `<name>_plot.py`, `<name>_bench.py`) — **never generic `README.md`, `impl.py`, `plot.py`, `test.py`, etc.**, so global search tools (`fzf`, Everything, ripgrep) stay immediately distinguishable.
- For numbered Mode B folders (`06_rotary_pos_embed/`), omit the numeric prefix on `.py` filenames (`rotary_pos_embed_<role>.py`) so they stay valid importable Python module names.

## Workflow (Per Unit)

1. **Quick Scope Alignment** (skip if already clear): Confirm exact variant/model context, target directory, and verification tier. Default to `<name>.md` + `<name>_impl.py` + visuals (omit `<name>_impl.py` only if the user asks for math-only).
2. **Implement & Verify First (`<name>_impl.py`)**: Write the pure-NumPy core and run all verification tests. Never write the code walkthrough before the code passes.
3. **Author `<name>.md`**: Cover all 10 pillars below, inserting visual placeholders (`![Alt](./name.png)` / diagrams) inline where they clarify the math.
4. **Produce & Inspect Visuals**: Generate plot PNGs (synthetic data only) or SVGs, **visually inspect every rendered image**, and fix any clipping, overlap, or layout defect before finishing.
5. **Final Check**: Confirm `<name>_impl.py` exits 0, MathJax delimiters are balanced, zero hand-waving words appear, and every referenced visual exists and looks clean.

---

## Pure-NumPy Implementation & Verification (`<name>_impl.py`)

The code is **executable mathematics**, not a production kernel:

- **Pure NumPy only** in core functions — no `torch`, `scipy`, `sklearn`, or black-box primitives hiding the math (frameworks may only appear inside test functions as reference oracles).
- **Bridge naive → practical explicitly**: Start from the literal mathematical definition; whenever stability or speed requires a reformulation (e.g., max-subtraction in Softmax, log-space cumulative decay, `rotate_half`, chunkwise WY), explain _why_ the naive form breaks and prove/verify exact equivalence.
- **Mirror the doc**: Variable names match the math notation (`W_Q`, `alpha`, `beta`); prefer explicit `reshape`/`transpose`/`expand_dims` with `# (before) -> (after)` shape comments over opaque broadcasting tricks.
- **Directly runnable**: `python <name>_impl.py` runs all checks, prints max errors, and exits non-zero on failure.

### Verification Tiers (Use the Strongest Applicable Combination)

1. **Analytical & Mathematical Properties** _(always include when meaningful)_:
   - Reproduce the exact numbers of the doc's hand-worked example.
   - Check mathematical invariants: norm preservation, orthogonality, probability sum-to-1, shift/scale invariance, limiting/degenerate cases (e.g., $\alpha=1 \to$ DeltaNet; $\mu \approx 0 \to$ RMSNorm $\approx$ LayerNorm).
   - **Finite-difference gradient check** (`float64`, $h \approx 10^{-6}$, `atol=1e-5`–`1e-4`) for differentiable objectives/layers, or toy convergence check for iterative algorithms.
2. **Framework Reference Oracle**: `np.allclose` against PyTorch/SciPy on identical inputs/seeds (`atol`: `1e-5` element-wise, `1e-4` matmul/attention, `1e-3`–`1e-2` multi-step compositions).
3. **Real-Model Checkpoint Ground Truth** _(STRICTLY OPT-IN)_: Only run PyTorch forward passes, download pretrained weights, or dump hook activations when the user **explicitly requests** alignment against a specific real model checkpoint. Never do this by default (even in Mode B). See [references/model-decomposition.md](references/model-decomposition.md).

---

## Study Guide Requirements (`<name>.md`)

### Audience & Formatting

- **Audience**: Engineering graduate familiar with basic linear algebra, calculus, and probability, learning this AI method from the ground up.
- **Language**: Simplified Chinese prose; keep English for technical terms, variable/function names, paper titles, and proper nouns.
- **MathJax**: `$...$` inline, `$$...$$` display, `\boxed{...}` for landmark formulas, $\blacksquare$ for completed proofs.
- **Opening Hook**: Place a 1–2 line summary blockquote (`> ...`) right below the `# Title`.

### 10 Required Pedagogical Pillars

Organically split, merge, or reorder sections when it improves narrative flow, **but never omit any pillar**:

| #   | Pillar                                             | Core Requirement                                                                                                                                    |
| --- | -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | **Motivation & Hook**                              | Start with a tangible real-world analogy and concrete failure mode before heavy math; place the method in the bigger picture.                       |
| 2   | **Prerequisites**                                  | Concise refreshers of needed math tools, explicitly linked forward to where each is used.                                                           |
| 3   | **Formal Definition**                              | Clean display math defining every symbol, domain, and shape on first use.                                                                           |
| 4   | **Step-by-Step Derivation**                        | One step at a time with zero skips; explain _why_ each step is taken and answer core design "why" questions from underlying mathematical necessity. |
| 5   | **Worked Numerical Examples**                      | Complete hand-traceable small example matching `<name>_impl.py` step-by-step, plus a second contrast / edge / limiting-case example.                |
| 6   | **Geometric / Physical / Probabilistic Intuition** | What the method does to vectors, distributions, or loss landscapes (projected to 2D/3D where helpful).                                              |
| 7   | **Evolution & Tradeoffs**                          | Brief history, side-by-side comparison table vs. key alternatives, and honest limitations.                                                          |
| 8   | **Real-World / Model Context**                     | Exact dimensions, hyperparameters, and architectural placement in real models/systems.                                                              |
| 9   | **Code Walkthrough**                               | Core `<name>_impl.py` annotated line-by-line back to equations, explicit shape tracking, and verification summary.                                  |
| 10  | **Misconceptions, Pitfalls & Summary**             | 3–5 concrete `❌ 误解` or numerical traps debunked, crisp takeaway reference table, and key papers.                                                 |

### Writing Craft

- **娓娓道来**: Write like explaining to a curious colleague over coffee — smooth transitions, progressive complexity (simplest case first, generalizations layered on), and an analogy or concrete example immediately after every abstraction.
- **Reason from first principles silently (show, don't tell)**: Derive everything from the underlying problem and mathematical necessity, **but do NOT repeatedly mention the phrase "第一性原理" / "first principles"** in the generated prose, headings, or docstrings.
- **Ban hand-waving**: Never write "显然", "易证", "不难看出", "obviously", or "trivially" — derive the step or cite the exact identity.
- **Explicit shape tracking**: State before/after tensor shapes whenever dimensions change.
- **Depth targets**: Unhurried, self-contained depth (~400–700 lines for focused ops/losses; ~600–900 lines for composite modules/optimizers; ~800–1200+ lines for foundational/multi-variant methods). Use `---` between major sections and numbered headings (`## 1.`, `### 1.1`).

---

## Visuals & Diagrams

Plan visuals **inline while writing** rather than tacking them on afterward. Pick the cleanest medium for the information being conveyed:

- **Quantitative, geometric, curve, or heatmap plots → Python (`matplotlib`) → `.png`**
  - Use **synthetic data only** focused on conceptual intuition (curves + derivatives, 2D vector transforms, trajectories, heatmaps), not raw model error histograms.
  - 1–2 targeted plots per topic is usually ideal. Always **read/inspect every generated PNG** to catch clipped ticks, overlapping labels, or illegible text, and regenerate until clean.
- **Compact pipelines & formula dataflows → Unicode box-drawing / ASCII**
  - Ideal for tight linear or two-stage pipelines where a graph engine would sprawl or add visual noise.
- **Lightweight structured flowcharts / state graphs → Mermaid**
  - Good for simple branching flows, timelines, or state transitions that stay clean in Mermaid syntax.
- **Complex multi-branch architectures or custom spatial/tensor diagrams → `.svg`**
  - Best when box-drawing gets cramped and Mermaid lacks layout precision. Embed via `![Alt](./diagram.svg)` and verify clean layout/viewBox with no text clipping.
