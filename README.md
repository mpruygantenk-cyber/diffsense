# diffsense

> AI-assisted code review for git diffs. Heuristics catch the obvious; the LLM catches the rest.

`diffsense` reads a git diff, runs it through a cheap regex pass (committed
secrets, debug artifacts, oversized hunks), then sends the survivors to an
LLM for a real review. Both passes emit the same `Finding` shape, so the
final report is one ranked list — terminal, markdown, or JSON.

Built with [Claude Code](https://claude.com/claude-code). The LLM layer is
swappable between Anthropic, OpenAI, and Xiaomi's
[MiMo](https://100t.xiaomimimo.com/) endpoint.

## Features

- **Two-pass review** — free heuristics first, LLM second, merged output
- **Strict JSON contract** with the model; tolerant parser handles fenced
  or prose-wrapped responses
- **Real line numbers** in the new file (not "around line 30")
- **Multi-format output** — terminal (rich), markdown (CI summaries), JSON
  (downstream tooling)
- **Heuristics-only mode** — fast, free, zero deps on an API key
- **Provider-swappable LLM** — Claude / GPT / MiMo behind one CLI flag

## Install

```bash
git clone https://github.com/mpruygantenk-cyber/diffsense
cd diffsense
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

## Quickstart

```bash
export ANTHROPIC_API_KEY=sk-ant-...

# Review what's about to be committed
diffsense staged

# Review a branch against origin/main
diffsense review origin/main

# Markdown for a CI summary
diffsense review origin/main --format markdown >> $GITHUB_STEP_SUMMARY

# Heuristics only — no API key needed
diffsense --heuristics-only staged

# Use MiMo
export MIMO_API_KEY=...
diffsense --llm-provider mimo --llm-model mimo-7b-rl review origin/main
```

## Example output

```
$ diffsense staged
Reviewing 3 file(s) (5 in diff)
  heuristics:  2 finding(s)
  llm review:  4 finding(s)

1 error  3 warn  2 info

src/auth.py
  ✖    L42  secret             Possible secret committed: GitHub personal access token
  ⚠    L67  missing_test       New `verify_2fa()` path has no test coverage.
  ⚠    L82  null_handling      `user.email` may be None; `.lower()` will raise.

src/api/login.go
  ⚠     —   debug_artifact     console.log left in code
  ·    L18  todo_comment       TODO/FIXME comment introduced

src/utils/parse.py
  ·    L23  micro_opt          Repeated split call; consider caching.
```

## Commands

| Command | What it does |
|---|---|
| `diffsense review <base> [head]` | Review diff between two refs (default head = HEAD) |
| `diffsense staged` | Review currently staged changes |
| `diffsense info` | Print loaded config |

Global flags:

| Flag | Default | Notes |
|---|---|---|
| `--llm-provider` | `anthropic` | `anthropic` / `openai` / `mimo` |
| `--llm-model` | `claude-sonnet-4-5` | Provider-specific id |
| `--format` | `terminal` | `terminal` / `markdown` / `json` |
| `--heuristics-only` | off | Skip LLM pass (no API key needed) |
| `--fail-on-error` | off | Exit 1 if any error-severity finding |
| `--max-files` | `50` | Cap on files sent to LLM |

## What the heuristic pass catches

| category | examples |
|---|---|
| Secrets | AWS keys, OpenAI/Anthropic/GitHub/Slack tokens, private-key blocks |
| Debug artifacts | `console.log`, `print(`, `debugger;`, `binding.pry` |
| Comments | new `TODO`/`FIXME`/`XXX`/`HACK` markers |
| Size | files with >20 hunks, >400 added lines |

What the LLM catches (and the heuristics don't): logic bugs, missing tests,
null/error handling, race conditions, contract changes. See
[`docs/architecture.md`](docs/architecture.md) for why we split it this way.

## CI usage

```yaml
# .github/workflows/review.yml
- name: AI code review
  env:
    ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
  run: |
    pip install diffsense
    diffsense review origin/${{ github.base_ref }} \
      --format markdown --fail-on-error >> $GITHUB_STEP_SUMMARY
```

`--fail-on-error` lets the workflow gate on error-severity findings only,
without being noisy about warnings.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The test suite covers diff parsing edge cases (new/deleted/renamed files,
lockfile filtering), heuristic detection across major secret formats, and
the LLM contract layer using a stub LLM. The actual LLM round-trip is not
unit-tested for obvious reasons.

## Roadmap

- [ ] Inline GitHub PR comments (via `gh api`)
- [ ] Cache LLM responses by diff hash for re-runs
- [ ] Per-language rule packs (Go nil checks, JS promise unhandled rejections)
- [ ] Cost reporting per review

## License

MIT
