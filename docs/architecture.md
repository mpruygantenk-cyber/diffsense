# Architecture

`diffsense` reviews a git diff in two passes — a cheap heuristic scan and an
LLM pass — and merges both into a single uniform report. Everything is built
around one type, `Finding`, so a finding from a regex looks identical to a
finding from Claude.

```
            ┌──────────────────────────────────────────────┐
            │                    CLI                       │
            │  review <base> [head] │ staged │ info         │
            └────────────┬─────────────────────────────────┘
                         │
            ┌────────────▼─────────────┐
            │   git diff ──► parser    │   (diff.py)
            └────────────┬─────────────┘
                         │  list[FileDiff]
            ┌────────────▼─────────────┐
            │   filter_reviewable      │   drop binaries, lockfiles
            └────────────┬─────────────┘
                         │
            ┌────────────▼─────────────┐         ┌──────────────────┐
            │  Heuristics (regex)      │         │   LLM reviewer   │
            │  - secrets               │         │  one prompt /    │
            │  - debug artifacts       │         │  file, strict    │
            │  - hunk-count / churn    │         │  JSON contract   │
            └────────────┬─────────────┘         └────────┬─────────┘
                         │ list[Finding]                    │ list[Finding]
                         └────────────┬─────────────────────┘
                                      │
                              ┌───────▼───────┐
                              │   Report      │   terminal | markdown | json
                              └───────────────┘
```

## Why two passes?

The heuristic pass catches things the LLM is statistically bad at — and
costs $0:

- **Secrets** — committed AWS keys, GitHub tokens, private-key blocks.
  A model will sometimes "review" a hardcoded API key and not even mention it.
- **Debug artifacts** — `console.log`, stray `print`, `debugger;`,
  `binding.pry`. Easy to skip, easy to regex.
- **Size warnings** — when a single file has 30 hunks, the most useful
  finding is "split this PR", not anything about the contents.

The LLM pass catches what regex can't:

- Logic bugs in the new code
- Auth/authz regressions across function boundaries
- Race conditions, unhandled errors
- Missing tests for non-trivial branches

Both produce the same `Finding` type:

```python
@dataclass
class Finding:
    severity: str   # error | warn | info
    rule: str       # snake_case label
    file: str
    line: int       # 1-based in NEW file; 0 if file-level
    message: str
```

So the report layer doesn't care about the source.

## Diff parsing

`diff.py` shells out to `git diff --unified=3 --no-color` and parses the
output by walking the well-defined `diff --git` blocks. We track:

- **File metadata** — new / deleted / renamed
- **Hunk headers** — `@@ -old_start,old_lines +new_start,new_lines @@`
- **Body** — raw lines with `+`/`-`/` ` prefixes preserved

The parser tracks a running `new_line` counter so each rule can report
1-based line numbers in the *new* file, which is what reviewers actually
want to navigate to.

## LLM contract

Each reviewable file is sent in one prompt. The system prompt is short and
strict: emit a JSON array of comments, no prose, no markdown fences. The
parser is tolerant though — it regex-extracts the first `[...]` blob if the
model wraps its answer.

Schema enforced post-parse:

| field | validation |
|---|---|
| `severity` | normalized to `error`/`warn`/`info`; unknown → `info` |
| `line` | coerced to int; default 0 |
| `rule` | string, snake_case; default `"review"` |
| `message` | string, non-empty (else dropped) |

Findings with empty messages are silently dropped. We'd rather show fewer
findings than show garbage.

## LLM abstraction

Three providers, one `chat(messages: list[Message]) -> str` interface.
`anthropic` uses the official SDK; `openai` and `mimo` both go through the
OpenAI SDK with only `base_url` differing. Picking a provider is a CLI flag.

## Output formats

| format | when |
|---|---|
| `terminal` | Local use. Colors + glyphs. Default. |
| `markdown` | CI summary comments, `--format markdown >> $GITHUB_STEP_SUMMARY` |
| `json` | Pipe into other tooling. Stable schema. |

## Exit codes

| code | meaning |
|---|---|
| 0 | success (regardless of findings, unless `--fail-on-error`) |
| 1 | `--fail-on-error` was set and at least one error-severity finding |
| 2 | configuration/runtime error (missing API key, bad git ref) |

This is the only escape hatch CI needs.
