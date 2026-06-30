# Ollama Local Ensemble — AGENTS.md

## Task Protocol

Before ANY task:
1. Read AGENTS.md and SKILL.md for project context
2. Form a plan with timeline for each step
3. After each step → report → wait for approval

## Ollama Settings

Environment variables required:
```
OLLAMA_NUM_GPU_LAYERS=999
OLLAMA_KEEP_IN_MEMORY=1
OLLAMA_THREAD_COUNT=10
```

## Running the Ensemble

```bash
python scripts/run_ensemble.py "task description"
```

## Project Structure

```
F:/OLLAMA-LOCAL-ENSEMBLE/
├── scripts/
│   ├── run_ensemble.py      # Main ensemble runner
│   ├── test_model.py        # Single model test
│   └── run_arbiter.py       # Arbiter evaluation
├── references/
│   ├── super_max_run.py     # Reference from SUPER-MAX-ENSEMBLE
│   └── test_results/        # Metrics from medium task test
├── test_results_hard/       # Metrics from hard task test
├── SKILL.md
├── README.md
├── ARCHITECTURE.md
├── TEST_REPORT.md
├── AGENTS.md
├── LICENSE
└── .gitignore
```
