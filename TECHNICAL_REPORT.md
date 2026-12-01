# Technical Explanation & Validation Report — Challenge 01: Coding Task Factory

**Team:** `DeepThink` · **Team Leader:** Deepak Kumar (`deepakk51688@gmail.com`) · **Team Member:** Shivansh Gautam  
**Repository:** `https://github.com/deepakkumar-deb/InnoData-Hackathon.git`

## 1. System Design & Key Decisions

### Target Repository & Baseline Commit
- **Repository:** `https://github.com/pallets/click`
- **Selected Release Tag:** `8.5.1`
- **Pinned `base_commit`:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Baseline Suite Check:** Verified inside `repos/click` using `pytest tests -q`: **2,350 passed, 108 platform-skipped, 1 xfailed, 0 failed** in 9.16s.

### Pipeline Architecture Choices
1. **AST-Grounded Profiling (`profiler.py`)**: Rather than prompting blindly over raw file dumps, Python's `ast` module extracts top-level classes, method lists, base classes, line spans, and test-import graphs to anchor task generation in concrete public symbols and map each target module to its regression tests.
2. **Cleanroom 3-Role Synthesis -> Real `git diff` (`synthesizer.py`)**:
   - In `--mode llm`, synthesis is strictly isolated across 3 sequential cleanroom roles: **Role 1 (Spec Architect)** writes `instruction.md` from AST context with zero code; **Role 2 (Blind Test Author)** writes pytest tests strictly from `instruction.md` without ever seeing reference edits; **Role 3 (Reference Implementer)** generates structured `FileEdit` objects (`search`/`replace`), applies them inside an isolated git clone at `base_commit`, produces `solution/reference.patch` via `git diff`, and iterates through an automated gate-repair loop (`max_retries=3`). This prevents implementation leakage into tests and eliminates diff-offset syntax failures.
3. **Harbor `v0.25.x` Separate-Verifier Isolation (`packager.py`)**:
   - Inspecting `harbor==0.25.0` revealed that `harbor lint` flags `shared-verifier` by default if `verifier.environment_mode` is not `"separate"`, and flags unpinned dependencies in Dockerfiles/test scripts.
   - To satisfy `harbor lint` cleanly with **0 findings** while still grading agent edits to `/app/src`, each task configures:
     - `[verifier] environment_mode = "separate"`
     - `artifacts = ["/app/src"]` (so Harbor copies only the agent's modified source package into the isolated verifier container)
     - Pinned build/test dependencies in `environment/Dockerfile` (`flit-core==3.12.0`, `pytest==9.2.0`) and zero runtime network installs in `tests/test.sh`.
     - Explicit `newline="\n"` (LF) output for all `.sh`, `.patch`, `.py`, and `.toml` task files generated on Windows hosts.
4. **Exact SWE-bench-style Reward Computation (`tests/grade.py`)**:
   - Reads `tests/fail_to_pass.json` and `tests/pass_to_pass.json`.
   - Stages the feature test file from `/tests` into `/app/tests` only during grading (keeping hidden tests out of the agent container).
   - Evaluates exact pytest node IDs via a `pytest_runtest_logreport` collector plugin:
     - Any `pass_to_pass` failure -> `0.0`
     - All `fail_to_pass` pass (and `pass_to_pass` pass) -> `1.0`
     - Partial `fail_to_pass` pass -> `round(f2p_passed / total_f2p, 4)`

---

## 2. Task Variation Strategy & Metrics

All five generated tasks are strictly **new feature-development tasks** (zero bug fixes) spanning five non-overlapping Click subsystems:
1. `click-option-conflicts-with` — Cross-parameter mutual exclusion constraints (`core.py`: `Parameter`, `Command.parse_args`, `Option.get_help_record`/`get_help_extra`).
2. `click-ip-network-param-type` — Lazy-importing IPv4/IPv6 CIDR `IPNetwork` `ParamType` (`types.py`, `__init__.py`).
3. `click-help-examples-section` — Width-wrapped structured `Examples:` help rendering (`formatting.py`: `HelpFormatter.write_examples`, `core.py`: `Command.examples`).
4. `click-group-command-aliases` — First-class subcommand alias registration, canonical dispatch, collision validation, and inline help formatting (`core.py`: `Group`).
5. `click-choice-completion-descriptions` — Mapping-backed `Choice` descriptions surfaced as `CompletionItem.help` in shell completions (`types.py`: `Choice`).

Measured variation metrics (`generated_tasks/variation_report.json`):
- **Unique subsystems:** `5 / 5`
- **Unique feature categories:** `5 / 5`
- **Distinct modified symbols:** `22` (`max_symbol_jaccard = 0.0`)
- **Instruction token Jaccard similarity:** `avg = 0.1581`, `max = 0.2129` (`substantive_variation_verified = true`)

---

## 3. Validation Evidence, Failure Cases & Fixes

### Documented Failure Cases Caught & Resolved During Development
1. **Click Top-Level Import Guard (`tests/test_imports.py`)**:
   - *Failure Risk:* Click enforces an explicit allowlist (`ALLOWED_IMPORTS`) on modules imported when running `import click`. An eager top-level `import ipaddress` in `src/click/types.py` would fail regression `test_light_imports`.
   - *Fix:* `IPNetwork.convert()` imports `ipaddress` lazily at conversion time (and only under `if t.TYPE_CHECKING:` for type annotations), and our LLM system prompt explicitly encodes this repo constraint.
2. **Exact Dictionary Equality in `tests/test_info_dict.py`**:
   - *Failure Risk:* Click's regression suite checks exact equality of `Option.to_info_dict()`, `Command.to_info_dict()`, `Group.to_info_dict()`, and `Choice.to_info_dict()`. Adding extra keys unconditionally to existing classes breaks regression tests.
   - *Fix:* Preserved existing `to_info_dict()` schemas on existing classes while adding `to_info_dict()` only on the newly introduced `IPNetwork` class.
3. **Partial `nop` Pass Defect (`0.3333` instead of `0.0`) Caught by Validator**:
   - *Failure Observed:* In our initial pipeline run, `click-choice-completion-descriptions` and `click-help-examples-section` scored `0.3333` on `nop` because 1 of 3 tests in each `fail_to_pass` suite verified baseline backward compatibility without asserting any new symbol/attribute, so it passed on unmodified `base_commit`. Meanwhile `quick_gate_check` only checked `nop_proc.returncode != 0`.
   - *Fix:* Upgraded `quick_gate_check` in `src/task_factory/synthesizer.py` to inspect per-nodeid pytest `-v` outcomes and reject any candidate where *any* `fail_to_pass` test passes on `nop`, and tightened the two feature tests to assert the new `Choice.descriptions` and `Command(examples=...)` contracts. Re-running yielded **`0.0` on all 10 `nop` passes** and **`1.0` on all 10 `oracle` passes**.
4. **Platform-Skipped Regression Tests in Cross-OS Environments**:
   - *Failure Risk:* Click includes Windows-only / POSIX-only `@pytest.mark.skipif` tests. Treating `"skipped"` outcomes in `pass_to_pass` as failures would cause false `0.0` rewards when moving between Windows hosts and Linux Docker containers.
   - *Fix:* `tests/grade.py` treats `"passed"` and `"skipped"` outcomes as passing for `pass_to_pass` regression checks, while requiring strict `"passed"` for all `fail_to_pass` feature tests.
5. **Windows Application Control Blocking `_tiktoken.pyd` (`litellm`)**:
   - *Failure Observed:* Importing `litellm` eagerly at module import time failed on Windows due to WDAC/Application Control blocking `_tiktoken.pyd`.
   - *Fix:* Lazy-imported `litellm` inside `_call_llm()` and implemented a pure-Python `httpx` REST fallback (`_call_llm_http_fallback`) supporting Anthropic, OpenAI, Gemini, OpenRouter, and Ollama APIs with zero native DLL dependencies.

### AST Mutation Testing Results (`src/task_factory/mutator.py`)
Our mutator extracts added/modified lines from each task's `reference.patch` and applies single-point AST mutations (`negate_branch`, `flip_comparison`, `flip_bool_op`, `drop_raise`, `flip_bool`, `perturb_int`) inside an isolated clone, verifying whether `fail_to_pass` kills each mutant:
- `click-option-conflicts-with`: **8/8 killed (100%)**
- `click-ip-network-param-type`: **8/8 killed (100%)**
- `click-help-examples-section`: **2/2 killed (100%)**
- `click-group-command-aliases`: **8/8 killed (100%)**
- `click-choice-completion-descriptions`: **8/8 killed (100%)**
- **Aggregate:** **34/34 mutants killed (100%)**

6. **Nonexistent Type Test Mapping in Click `8.5.1` (`planner.py`)**:
   - *Failure Observed:* `click-ip-network-param-type` initially suggested `tests/test_types/test_primitives.py`, which does not exist in Click `8.5.1`, silently reducing `pass_to_pass` coverage to `39` checks.
   - *Fix:* Updated `planner.py` to map the real `tests/test_types/test_ParamType.py` and `tests/test_types/test_convert_type.py` modules, increasing verified `pass_to_pass` regression checks to `71` (`1,930` total across the 5-task suite) across `2.81s–7.86s` per worktree validation pass.

### Verified Live Docker & Local Execution Evidence
- **Docker Engine (`29.10.1`, `linux/x86_64`)**: Executed `python -m task_factory validate --repo repos/click --tasks-dir generated_tasks --repeat 2 --docker` (`harbor run -a nop` and `-a oracle` with `environment_mode = "separate"` and `artifacts = ["/app/src"]`). All **5/5** generated task packages achieved **`docker_nop_reward = 0.0`** and **`docker_oracle_reward = 1.0`** alongside `harbor lint` (`0` findings), repeatable 2x worktree passes (`0.0 / 1.0`), and `34/34 (100%)` AST mutants killed (see [generated_tasks/validation_summary.json](generated_tasks/validation_summary.json) and [generated_tasks/VALIDATION_EVIDENCE.md](generated_tasks/VALIDATION_EVIDENCE.md)).

---

## 4. Declared Models & Tools (Mandatory Disclosure)

Per hackathon Administrative Rules (*"Participants may use any coding agents or models for Track 1 pipelines, provided all tools and models are declared in the technical documentation"*):
- **Core Pipeline & Tooling:** Python 3.14 / 3.12, Harbor `0.25.0` (`harbor==0.25.*`), Git, `pytest 9.2.0`, `pydantic 2.14.4`, `typer 0.29.3`, `rich 15.0.0`, `httpx 0.28.1`, `litellm 1.111.1`, Python stdlib `ast`.
- **LLM / Coding Assistant Tools Used:**
  - **Antigravity AI Coding Assistant (Google DeepMind)** was used during development to engineer the `task_factory` pipeline, design and verify the 5 AST-grounded `pallets/click` feature blueprints (`ast-blueprint-catalog-v1`), and build the validation and mutation testing harness.
  - **Runtime LLM Synthesis (`--mode llm`):** Supports configurable frontier models via LiteLLM / REST (`anthropic/claude-sonnet-4-20250514`, `openai/gpt-4.1`, `gemini/gemini-2.5-pro`, `openrouter/...`, or local `ollama/...`) when provider API keys are configured.
