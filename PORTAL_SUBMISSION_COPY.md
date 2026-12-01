# Hack2skill Prototype Submission Copy (Ready to Paste by Dec 6, 11:55 PM IST)

## 1. Challenges *
Select: **`Challenge 01: Coding Task Factory`** (`Coding Task Factory`)

---

## 2. Prototype Brief * (900 / 1024 chars)
Copy and paste verbatim:

> We built an automated Harbor v0.25.x Coding Task Factory targeting pallets/click (v8.5.1, commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1). Our pipeline profiles the codebase via Python AST, plans non-overlapping feature extensions across five subsystems (parameter mutual exclusion, lazy IPNetwork CIDR ParamType, HelpFormatter Examples section, Group command aliases, and Choice shell-completion descriptions), runs cleanroom 3-role synthesis (Spec Architect -> Blind Test Author -> Reference Implementer with auto-repair loop, plus deterministic AST blueprints), and packages each task with instruction.md, task.toml, Dockerfile, solve.sh, fail_to_pass.json, pass_to_pass.json, and grade.py. Across all 5 generated tasks: 5/5 pass harbor lint, 5/5 achieve repeatable nop=0.0 and oracle=1.0 across 1,930 regression checks, max instruction Jaccard is 0.2129, and 34/34 (100%) AST mutants are killed.

---

## 3. Technology Stack being used * (264 / 1024 chars)
Copy and paste verbatim:

> Python 3.12+, Harbor v0.25.0, Docker, Git, pytest, Python AST, Typer, Rich, Pydantic v2, LiteLLM, httpx (Anthropic/OpenAI/Gemini/OpenRouter/Ollama compatible), AST Mutation Engine; Antigravity AI Coding Assistant (Google DeepMind) used during pipeline development.

---

## 4. GitHub Public Repository Link *
Paste: **`https://github.com/deepakkumar-deb/InnoData-Hackathon.git`**

Local Git is already initialized in this workspace (`user.name=Deepak Kumar`, `user.email=deepakk51688@gmail.com`, `origin=https://github.com/deepakkumar-deb/InnoData-Hackathon.git`), with nothing pushed yet. When you are ready to publish:
1. Ensure Docker Desktop is installed/running if you also want to capture live `harbor run -p ... -a nop` and `-a oracle` Docker trial outputs in `.harbor_runs/`.
2. Stage, commit, and push (excluding `.venv/` and `repos/`, which `.gitignore` already ignores):
   ```bash
   git add .
   git commit -m "Innodata AI Hackathon: Harbor v0.25.x Coding Task Factory"
   git push -u origin main
   ```

---

## 5. Demo Video Link * (2–3 Minute Walkthrough Script)
Record your screen (with voiceover or crisp captions) showing:
1. **0:00–0:25 — Problem & Repo Baseline:** Show `README.md` and `git -C repos/click rev-parse HEAD` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
2. **0:25–1:05 — Run the Automated Factory Pipeline & Interactive Dashboard:** Run `python -m task_factory pipeline --repo repos/click --out generated_tasks --count 5 --mode blueprint --repeat 2` (or `--mode llm` with an API key) + `python -m task_factory benchmark --repo repos/click --tasks-dir generated_tasks`, then open `generated_tasks/validation_dashboard.html` to showcase the live Matrix, Diffs, and AST Mutants (`34/34 = 100%`).
3. **1:05–1:45 — Inspect a Generated Harbor Package:** Open `generated_tasks/click-option-conflicts-with/` (`instruction.md`, `task.toml`, `solution/reference.patch`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`, `tests/grade.py`).
4. **1:45–2:30 — Run Native Harbor CLI Checks:** Run `python -m harbor.cli.main lint generated_tasks/click-*` (exit 0) and (with Docker running) `harbor run -p generated_tasks/click-option-conflicts-with -a nop -k 1 -o .harbor_runs --no-delete -y` (`0.0`) followed by `-a oracle` (`1.0`).
5. Upload unlisted/public to YouTube or Google Drive (ensure "Anyone with the link can view") and paste the link.

---

## 6. Upload your solution deck * (PDF ≤ 5 MB)
- Upload **`DeepThink_Submission_Deck.pdf`** (exported via PowerPoint from **`DeepThink_Submission_Deck.pptx`**, `<= 5 MB`, 11 slides preserving the official Innodata template with black Slide 1 text, clean Slide 11 closing artwork, `Team Name: DeepThink`, `Team Leader Name: Deepak Kumar`, `Team Member: Shivansh Gautam`, and `Problem Statement: Challenge 01: Coding Task Factory`).
- Source slide outline is also mirrored in `SOLUTION_DECK_CONTENT.md`.
