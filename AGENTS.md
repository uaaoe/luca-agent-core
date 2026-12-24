# Luca Agent Core

## Architecture

- `app/main.py` is the FastAPI entry point. Its lifespan initializes tool discovery, and the API exposes `/health`, `/tools`, and `/stream` for server-sent events.
- `app/agent.py` defines typed LangGraph state, Gemini model binding, asynchronous tool execution, event streaming, and in-memory checkpointing with `MemorySaver`.
- `app/config.py` uses Pydantic Settings for runtime configuration. See `.env.example` for configuration names.
- `app/tools/registry.py` owns tool registration, discovery, lookup, and schema manifests. Tool implementations live in `app/tools/`, including the calculator and its AST-based expression evaluator.
- `src/luca_agent_core/` contains the package entry point. The Dockerfile serves `app.main:app` with Uvicorn.
- `tests/` contains pytest unit tests for the calculator and registry. `smoke_test.py` is a separate live Gemini check that requires network access and credentials.

## Development and validation

- The package declares Python 3.11 or newer. `.python-version` and the Docker image use Python 3.12.
- Manage Python dependencies with uv. Keep dependency declarations in `pyproject.toml` and commit the corresponding `uv.lock` changes when modifying dependencies.
- Run `uv sync --locked`, then `uv run --no-sync ruff check .` and `uv run pytest -q`. GitHub Actions also checks app import and tool discovery with a dummy Google API key, then builds the Docker image.
- Prefer deterministic tests with fake model or tool dependencies for graph and API behavior. Use a dummy key for local import checks that do not call Gemini and keep real credentials out of source, tests, and logs.
- Skip OpenSpec during accelerator sessions until Luca chooses to bring it back. For other behavior changes, follow the repository’s OpenSpec workflow. Current specifications live in `openspec/specs/`, completed changes in `openspec/changes/archive/`, and workflow definitions in `.agents/`.

## Accelerator practice

`luca-agent-core` is the sole accelerator project. Follow the global mentoring workflow and use the [curriculum](https://app.notion.com/p/41e85d013672812ca9e6d99280a74373) and [Learning Journal](https://app.notion.com/p/42285d01367281c39fbfe3ef57629c1e) to select one achievable outcome. Reconcile the Journal with the branch, working tree, relevant code, and test or CI evidence.
Apply this workflow proportionately: routine maintenance and mechanical changes may be delegated freely; substantive domain, security, architectural and implementation decisions require explicit review and a knowledge checkpoint.

1. Before coding, agree on the business objective, domain rules, competing metrics, constraints, thresholds, acceptance evidence, a checkpoint question, and the first action. Have Luca work a representative example to its expected outcome and explicitly approve critical rules, algorithms, alternatives, assumptions, and architectural decisions.
2. Delegate implementation, not understanding. Guide core exercises with questions and incremental hints; let Luca implement them unless he explicitly requests a solution. Where model planning is justified, use bounded evidence-selection and revision authority, typed decision contracts, deterministic invariants, and a simpler comparison baseline.
3. Review the diff and run focused, reproducible checks. Have Luca derive expected outcomes from original evidence independently of the implementation, then inspect representative actual results and explicitly accept or reject them. Check what tests guarantee, including source-data and output mutations where relevant, semantic validity, malformed/conflicting inputs, untrusted retrieved instructions, and controlled tool/inference failure paths. Where paid inference is involved, verify durable per-call cost accounting and conservative pre-call limits.
4. Before giving answers, ask Luca to answer the precise question first and support it with a concrete example. Have him explain the domain contract, thresholds, critical code path, trade-offs, failure behavior, and independent test guarantees unaided; predict an unseen case or make a small change independently.
5. Record verified Accelerator outcomes, evidence links when available, checkpoint results, unresolved knowledge gaps, and next steps in the existing Journal. Keep substantive work open until both acceptance and understanding are demonstrated; green CI alone is insufficient. Keep retrospective material in its own project and use the curriculum for transferable workflow changes.
