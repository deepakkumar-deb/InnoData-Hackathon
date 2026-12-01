# Solution Deck Content (`Innodata _ IDEA SUBMISSION - Google Slides` Customization Guide)

Use this copy to update your Google Slides deck and export it as a **PDF ≤ 5 MB** for the Hack2skill `Upload your solution deck *` field. Make sure to **remove all references to "synthetic images" and "multimodal LLM APIs"** from the starter template.

---

## Slide 1 — Title Slide
- **Team Name :** `DeepThink`
- **Team Leader Name :** `Deepak Kumar`
- **Team Member :** `Shivansh Gautam`
- **Problem Statement :** `Challenge 01: Coding Task Factory`

---

## Slide 2 — Brief about the Idea
Build an automated, AST-grounded **Coding Task Factory** that profiles `pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), plans non-overlapping feature variations across distinct CLI subsystems, synthesizes self-contained requirements, `git diff` reference patches, and `pytest` suites, packages every task strictly to **Harbor `v0.25.x`**, and validates every output with `harbor lint`, repeatable `nop`/`oracle` grading, and AST mutation testing.

---

## Slide 3 — Opportunity & USP
- **Why existing benchmark creation fails:** Manual benchmark authoring is slow and leaks upstream fixes, while naive LLM prompt generation produces broken diffs, flaky tests, and trivial rewording variants.
- **Our USP:**
  1. **AST-Grounded Variation Control:** Enforces distinct target subsystems, feature categories, and measured Jaccard distance (`max_instruction_jaccard = 0.2129`, `max_symbol_jaccard = 0.0`).
  2. **Patch-First Synthesis + Repair Loop:** Synthesizes structured search/replace edits in isolated git clones to produce valid `git diff` patches and self-repairs on test failures.
  3. **Harbor `v0.25.x` Separate-Verifier Isolation:** Passes `harbor lint` cleanly with `artifacts = ["/app/src"]`, `fail_to_pass.json`, `pass_to_pass.json`, and fractional reward math.
  4. **AST Mutation Gate:** Automatically injects branch, operator, literal, and exception mutations into generated patches to prove tests kill real defects (**34/34 = 100% killed**).

---

## Slide 4 — Key Features Offered
*(Add a clean 4-card visual layout or icons for each feature)*
1. **Repository AST & Test-Import Profiler:** Maps modules, classes, methods, and regression tests directly from `pallets/click`.
2. **Dual-Mode Feature Synthesizer:** Supports continuous LLM synthesis (`--mode llm` via LiteLLM/`httpx` + auto-repair loop) and deterministic AST-grounded blueprint synthesis (`--mode blueprint`).
3. **Harbor `v0.25.x` Task Packager:** Generates `instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/solve.sh` + `reference.patch`, and `tests/grade.py` + `fail_to_pass.json` + `pass_to_pass.json`.
4. **Automated Validation & Mutation Matrix:** Runs `harbor lint`, 2x repeatable `nop` (`0.0`) & `oracle` (`1.0`) checks, and AST mutation testing with JSON + CLI reporting.

---

## Slide 5 — Process Flow Diagram
*(Paste the rendered Mermaid diagram below onto Slide 5)*

```mermaid
flowchart LR
    A["pallets/click @ 8.5.1\n(cf19179e8e2f)"] --> B["AST & Test\nProfiler"]
    B --> C["Variation Planner\n(5 Distinct Subsystems)"]
    C --> D["Feature & Test\nSynthesizer"]
    D --> E["Isolated Git Clone\nPre-Check & Repair"]
    E -->|Passes nop & oracle| F["Harbor v0.25.x\nPackager"]
    E -->|Fails gate| D
    F --> G["harbor lint +\n2x nop/oracle + AST Mutator"]
    G --> H["Verified Benchmark\nSuite & Metrics"]
```

---

## Slide 6 — CLI & Output Artifacts Mockup
*(Take a screenshot of running `task-factory pipeline --repo repos/click --out generated_tasks --count 5 --mode blueprint` in your terminal showing the Rich validation table, and place it on Slide 6!)*

Caption:
> Single-command CLI (`task-factory pipeline`) profiling `pallets/click`, verifying variation metrics (`5/5` subsystems), running `harbor lint`, executing repeatable `nop`/`oracle` gates, and reporting 100% AST mutation kill scores.

---

## Slide 7 — Architecture Diagram of the Proposed Solution
*(Paste the rendered Mermaid diagram below onto Slide 7)*

```mermaid
flowchart TD
    subgraph Ingestion["1. Codebase Profiling"]
        R["Target Repo Clone\npallets/click (8.5.1)"] --> P["AST Profiler\nSymbols & Test Map"]
    end

    subgraph Synthesis["2. Synthesis & Self-Repair"]
        P --> VP["Variation Planner\nJaccard Diversity Guard"]
        VP --> SYN["Synthesizer Engine\n(LiteLLM/httpx or Blueprint)"]
        SYN --> WT["Clean Git Worktree\nApply Edits -> git diff"]
        WT --> QG{"nop=0.0 &\noracle=1.0?"}
        QG -- No --> SYN
    end

    subgraph Harbor["3. Harbor v0.25.x Packaging"]
        QG -- Yes --> PKG["Harbor Package Writer\ntask.toml | instruction.md\nDockerfile | solve.sh | tests/"]
    end

    subgraph Verification["4. Validation Matrix"]
        PKG --> HL["harbor lint (0 findings)"]
        PKG --> VAL["2x Repeatable nop/oracle\n& Separate-Verifier Container"]
        PKG --> MUT["AST Mutator\n34/34 Mutants Killed (100%)"]
    end
```

---

## Slide 8 — Technologies Used
- **Core Language & CLI:** Python 3.12+, `typer`, `rich`, `pydantic`, `ast`
- **Container & Evaluation Harness:** Harbor `v0.25.0` (`harbor==0.25.*`), Docker, Git
- **Testing & Grading:** `pytest`, SWE-bench-style `fail_to_pass.json` / `pass_to_pass.json`, custom AST Mutator
- **AI / LLM Integration:** LiteLLM + pure-Python `httpx` REST fallback (compatible with Claude, OpenAI, Gemini, OpenRouter, Ollama); Antigravity AI Coding Assistant (Google DeepMind) used during pipeline development

---

## Slide 9 — Implementation Cost & Efficiency
- Lightweight open-source Python stack with cached shallow git clones (`--shared`) for sub-10s validation loops.
- Deterministic AST profiling and targeted `pass_to_pass` test mapping minimize wasted LLM tokens and sandbox execution time.
- Supports organizer-provided API credits (`ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY`) as well as offline AST-blueprint baseline validation at zero API cost.

---

## Slide 10 — Validation Results & Deliverables
- **5 Validated Harbor `v0.25.x` Tasks** on `pallets/click` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`):
  - `click-option-conflicts-with` (4 f2p, 817 p2p, 8/8 mutants killed)
  - `click-ip-network-param-type` (3 f2p, 71 p2p, 8/8 mutants killed)
  - `click-help-examples-section` (3 f2p, 179 p2p, 2/2 mutants killed)
  - `click-group-command-aliases` (3 f2p, 129 p2p, 8/8 mutants killed)
  - `click-choice-completion-descriptions` (3 f2p, 734 p2p, 8/8 mutants killed)
- **Metrics Summary:** `5/5` Harbor Lint PASS · `10/10` repeatable `nop=0.0` & `oracle=1.0` across `1,930` regression checks · `34/34` (100%) AST mutants killed · `max_instruction_jaccard = 0.2129`
- **Deliverables:** Public GitHub repository with runnable source (`10/10` passing unit tests), 5 inspectable task packages, `validation_summary.json`, `validation_dashboard.html`, `TECHNICAL_REPORT.md`, and end-to-end demo video.

---

## Slide 11 — Thank You
Keep standard template closing slide.
