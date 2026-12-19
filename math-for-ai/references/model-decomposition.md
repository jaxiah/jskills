# Model & System Decomposition Guide (Mode B)

Use this reference when applying `math-for-ai` to dissect an **entire AI model or multi-component system** across multiple units.

---

## 1. Directory Layout Convention

Name every chapter's core markdown and per-topic Python scripts after the component (`<name>.md` and `<name>_<role>.py`, e.g., `<name>_impl.py`, `<name>_plot.py`) so global search (`fzf`, Everything, ripgrep) stays unambiguous and `.py` files remain valid Python module names:

```text
project-root/
  00_overview/
    overview.md              # Architecture diagram, execution order, config table, progress index
  01_linear/
    linear.md                # Long-form math explainer
    linear_impl.py           # Pure NumPy implementation + verification
    concept_plot.png         # Synthetic concept visualization(s)
  02_softmax/
    softmax.md
    softmax_impl.py
    ...
  e2e/                       # Shared utilities (only create what this project actually needs)
    validate.py              # Shared numerical comparison & activation loader
    plot_utils.py            # Shared matplotlib styling & save helper
    generate_concept_plots.py# Central registry of concept plot functions
    dump_activations.py      # (Opt-in only) PyTorch hook dumper — only if user explicitly asks for checkpoint alignment
    run_numpy_e2e.py         # End-to-end runner executing all component verifications in order
  activations/               # Dumped .npy ground-truth tensors (always gitignored, regenerable)
  .gitignore
```

- **Numbering**: Order in execution or dependency order (`01_`, `02_`, ...).
- **Naming**: `lowercase_snake_case` describing the mathematical operation, not the framework class name.

---

## 2. Lightweight Scoping: `00_overview/overview.md`

Align inline with the user and create `00_overview/overview.md` with:

1. Project goal and model/system scope
2. Architecture / data-flow diagram (Unicode box-drawing, Mermaid, or SVG — whichever is clearest)
3. Execution order walkthrough with tensor shapes
4. Component index table with status (`[ ]` / `[x]`)
5. Exact hyperparameters pulled from `config.json` or the paper
6. Quick-start verification commands

Work through **one component per pass**, checking it off in the index as each unit finishes.

---

## 3. Hook-Based Activation Dumping (Tier 3 — Strictly Opt-In)

**Do NOT download checkpoints, run PyTorch forward passes, or dump activations by default.** Only use Sections 3–4 when the user **explicitly asks** to align implementations against a specific real pretrained checkpoint; otherwise verify each chapter using analytical properties, finite-difference gradient checks, or lightweight synthetic framework checks.

When explicitly requested:

1. Run one representative forward pass through the reference model.
2. Register `forward_hook` on target submodules and save inputs/outputs as **`float32` `.npy`**.
3. For repeated layers (e.g., 28 decoder layers), dump **layer 0** (plus final norm / head) to keep disk size manageable.
4. Naming convention: `module__path__with__double_underscores_{input|output}.npy`.

```python
import os
import numpy as np


def make_hook(name: str, output_dir: str):
    def hook_fn(module, inputs, outputs):
        inp = inputs[0] if isinstance(inputs, tuple) else inputs
        if hasattr(inp, "detach"):
            np.save(os.path.join(output_dir, f"{name}_input.npy"), inp.detach().float().cpu().numpy())
        out = outputs[0] if isinstance(outputs, tuple) else outputs
        if hasattr(out, "detach"):
            np.save(os.path.join(output_dir, f"{name}_output.npy"), out.detach().float().cpu().numpy())
    return hook_fn
```

---

## 4. Loading Pretrained Weights (`safetensors`)

Load only the tensors needed for the active unit, always casting to `float32`:

```python
import numpy as np
from huggingface_hub import HfApi, hf_hub_download
from safetensors import safe_open


def load_safetensors_weights(model_id: str, keys: list[str]) -> dict[str, np.ndarray]:
    siblings = HfApi().model_info(model_id).siblings
    files = [s.rfilename for s in siblings if s.rfilename.endswith(".safetensors")]
    result, remaining = {}, set(keys)
    for fname in files:
        if not remaining:
            break
        path = hf_hub_download(repo_id=model_id, filename=fname)
        with safe_open(path, framework="pt", device="cpu") as f:
            for key in list(remaining):
                if key in f.keys():
                    result[key] = f.get_tensor(key).float().numpy()
                    remaining.discard(key)
    if remaining:
        raise KeyError(f"Weights not found: {remaining}")
    return result
```

Check `tie_word_embeddings` in `config.json` and document any shared weights (e.g., `lm_head.weight == embed_tokens.weight`).

---

## 5. Shared Validation, Plots & E2E Runner

- **`e2e/validate.py`**: Reusable `validate(name, actual, expected, atol, rtol) -> bool` checking shape first, running `np.allclose`, printing max/mean error and worst-case index on failure. For operators appearing in multiple paths (e.g., vision + text), test at least two cases.
- **`e2e/plot_utils.py` & `e2e/generate_concept_plots.py`**: Keep matplotlib styling uniform across chapters; append one `plot_NN_topic()` per unit using synthetic data only.
- **`e2e/run_numpy_e2e.py`**: Import and run all `<name>_impl.py` validators in execution order, printing a final `passed/total` summary.
