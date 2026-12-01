# Innodata AI Hackathon — Automated Coding Task Factory (`Harbor v0.25.x`)

**Challenge 01: Coding Task Factory** · **Team DeepThink** (`Deepak Kumar`, `Shivansh Gautam`)

An automated, AST-grounded task factory pipeline that ingests **`pallets/click`** (pinned at release tag `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), synthesizes substantively distinct feature-development coding tasks, packages them strictly in **Harbor `v0.25.x`** format, and verifies every task through `harbor lint`, repeatable `nop`/`oracle` validation matrices, and AST mutation testing.

---

## Architecture Overview

```
Local Repo (pallets/click @ cf19179e8e2f)
   │
   ▼
[1. AST Profiler] (src/task_factory/profiler.py)
   ├─ Extracts modules, classes, methods, docstrings, test-import mappings
   └─ Captures 40-char base_commit & baseline test count
   │
   ▼
[2. Variation Planner] (src/task_factory/planner.py)
   ├─ Plans 5+ distinct subsystems & feature categories (non-bug-fix)
   └─ Computes pairwise Jaccard overlap metrics to verify non-duplication
   │
   ▼
[3. Task Synthesizer + Repair Loop] (src/task_factory/synthesizer.py & blueprint_driver.py)
   ├─ LLM Mode (--mode llm): LiteLLM / httpx REST + iterative validation repair loop
   ├─ Offline Blueprint Mode (--mode blueprint): AST-grounded deterministic synthesis
   └─ Applies edits in isolated git clone -> emits clean unified git diff + feature tests
   │
   ▼
[4. Harbor v0.25.x Packager] (src/task_factory/packager.py)
   └─ Emits instruction.md, task.toml, environment/Dockerfile, solution/solve.sh + patch,
      tests/test_feature.py + fail_to_pass.json + pass_to_pass.json + grade.py + test.sh
   │
   ▼
[5. Validation & AST Mutation Engine] (src/task_factory/validator.py & mutator.py)
   ├─ Harbor static lint (`harbor lint`)
   ├─ Repeatable nop pass (expect reward = 0.0; f2p=0%, p2p=100%)
   ├─ Repeatable oracle pass (expect reward = 1.0; f2p=100%, p2p=100%)
   └─ AST Mutation Testing (negate branches, flip ops, drop raises, flip literals)
```

---

## Generated Verified Task Suite (`pallets/click` @ `8.5.1`)

| Task ID | Subsystem | Category | `fail_to_pass` | `pass_to_pass` | `nop` Reward (2x) | `oracle` Reward (2x) | Docker (`nop`/`oracle`) | AST Mutation Score | Harbor Lint |
|---|---|---|---:|---:|---:|---:|---|---:|---|
| `click-option-conflicts-with` | `parameter_parsing_and_constraints` | `cross_parameter_validation` | 4 | 817 | `0.0 / 0.0` | `1.0 / 1.0` | `0.0 / 1.0` | `8/8 (100%)` | PASS |
| `click-ip-network-param-type` | `type_conversion_and_validation` | `domain_param_type_normalization` | 3 | 71 | `0.0 / 0.0` | `1.0 / 1.0` | `0.0 / 1.0` | `8/8 (100%)` | PASS |
| `click-help-examples-section` | `help_and_terminal_formatting` | `help_output_formatting` | 3 | 179 | `0.0 / 0.0` | `1.0 / 1.0` | `0.0 / 1.0` | `2/2 (100%)` | PASS |
| `click-group-command-aliases` | `decorators_and_command_composition` | `command_routing_and_dispatch` | 3 | 129 | `0.0 / 0.0` | `1.0 / 1.0` | `0.0 / 1.0` | `8/8 (100%)` | PASS |
| `click-choice-completion-descriptions` | `shell_completion_and_testing` | `shell_completion_metadata_and_filtering` | 3 | 734 | `0.0 / 0.0` | `1.0 / 1.0` | `0.0 / 1.0` | `8/8 (100%)` | PASS |

- **Variation Metrics (`generated_tasks/variation_report.json`):** `5/5` unique subsystems, `5/5` unique feature categories, `22` distinct modified symbols, `avg_instruction_jaccard = 0.1581`, `max_instruction_jaccard = 0.2129`, `max_symbol_jaccard = 0.0`.
- **Total Regression Guard Checks:** `1,930` (`pass_to_pass` across 5 tasks) · **Total AST Mutants Killed:** `34/34 (100%)`.

---

## Setup & Reproduction

### Prerequisites
- Python `>= 3.12`
- Git
- Docker Desktop (required for containerized `harbor run ...` validation passes)

### 1. Clone Target Baseline Repository & Install Factory
```bash
git clone https://github.com/pallets/click.git repos/click
git -C repos/click checkout 8.5.1

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install "harbor==0.25.*" pytest typer rich pydantic litellm httpx setuptools
pip install --no-deps --no-build-isolation -e .
```

### 2. Run Factory Unit Tests
```bash
pytest tests/test_factory.py -v
```

### 3. Run End-to-End Task Factory Pipeline
**Offline deterministic baseline (no API key needed):**
```bash
task-factory pipeline --repo repos/click --out generated_tasks --count 5 --mode blueprint --repeat 2
```

**Live LLM-driven continuous task synthesis (with API key set in env):**
```bash
# Export ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, or OPENROUTER_API_KEY
task-factory pipeline --repo repos/click --out generated_tasks_llm --count 5 --mode llm --repeat 2
```

### 4. Validate with Harbor CLI (`0.25.x`)
```bash
harbor lint generated_tasks/click-*

# With Docker running, execute Harbor's official 2-pass validation matrix:
for dir in generated_tasks/click-*; do
  harbor run -p "$dir" -a nop -k 1 -o .harbor_runs --no-delete -y
  harbor run -p "$dir" -a oracle -k 1 -o .harbor_runs --no-delete -y
done
```
Or run everything together via:
```bash
task-factory validate --repo repos/click --tasks-dir generated_tasks --docker
```

---

## Project Structure
- `src/task_factory/profiler.py` — Git + Python AST symbol/test-mapping profiler
- `src/task_factory/planner.py` — Subsystem variation planner & Jaccard overlap verifier
- `src/task_factory/synthesizer.py` — LiteLLM / `httpx` task synthesizer with automated repair loop
- `src/task_factory/blueprint_driver.py` — AST-grounded deterministic synthesis driver for offline verification
- `src/task_factory/packager.py` — Harbor `v0.25.x` package builder (`task.toml`, `Dockerfile`, `solve.sh`, `test.sh`, `grade.py`)
- `src/task_factory/mutator.py` — Unified-diff-scoped Python AST mutation testing engine
- `src/task_factory/validator.py` — Repeatable `nop`/`oracle`, Harbor lint, mutation, and Docker runner
- `src/task_factory/benchmark.py` — Multi-agent benchmark harness (`nop` vs live LLM solver vs `oracle`)
- `src/task_factory/dashboard.py` — Self-contained interactive HTML validation & benchmark dashboard
- `generated_tasks/` — 5 inspectable, validated Harbor task packages + `validation_summary.json` + `variation_report.json` + `benchmark_report.json` + `validation_dashboard.html`
- `TECHNICAL_REPORT.md` — Detailed design decisions, failure cases, fixes, and declared models/tools
