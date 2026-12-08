# Security

The Founder skill is eleven Claude skills: Markdown instructions plus four small
Python tools. This page says exactly what the tools can touch, how the repo was
scanned, and how to report a problem.

## What the tools do

All four tools use the Python standard library only. None of them open a network
connection, start a subprocess or call `eval`/`exec`. They read and write local
files, and only the paths you pass them (defaults live under `founder/` in your
project).

| Tool | Reads | Writes | Deletes |
| --- | --- | --- | --- |
| `skills/founder-cfo/unit_economics.py` | the numbers JSON you pass | `--out` (a Markdown report), if given | nothing |
| `skills/founder-consumer/panel.py` | `--customer`, `--pitch`, and its own state in `founder/panel/` | `founder/panel/` (panel.json, personas.json, briefs/, answers/, results.md, results.json) | an answer file it has just written, only if that answer fails validation |
| `skills/founder-pricing/van_westendorp.py` | the answers folder or CSV you pass | `--out`, if given | nothing |
| `skills/founder-plan/compile.py` | the files in `founder/`, and `../founder-cfo/unit_economics.py` (loaded by fixed path) | `founder/business-plan.md` or `--out` | nothing |

`panel.py save` only files an answer for a buyer ID that already exists on the
panel, so a reply cannot choose where it is written.

The skills declare no `allowed-tools`. That is deliberate: in Claude Code,
`allowed-tools` pre-approves tools rather than limiting them, so every file write
and every `python3` call these skills make still goes through your normal
permission prompt.

## Scanning

The repo is scanned with [NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector)
(static analysis). Every finding was checked by hand. None is a vulnerability, and
each one is recorded with its reason in a `.skillspector-baseline.yaml` so that a
re-scan reports only new findings.

| Rule | Where | Why it is accepted |
| --- | --- | --- |
| AST3 (dynamic import) | `skills/founder-plan/compile.py`, `tests/_load.py` | `importlib` loads a sibling file at a fixed path inside this repo so the plan and the CFO share one set of maths (and so tests can import from folders with hyphens). No user or model input reaches the path. |
| LP3 (no declared tool scope) | `founder-cfo`, `founder-consumer`, `founder-pricing`, `founder-plan` | These skills write local files. Declaring `allowed-tools` would pre-approve tools and widen what runs without a prompt, which is the opposite of least privilege. |
| EA3 (scope creep) | `README.md` | README prose about how the skills hand work to each other. Documentation, not an instruction. |

To reproduce:

```bash
skillspector scan . --no-llm --use-shipped-baseline
skillspector scan skills/founder-plan --no-llm --use-shipped-baseline
```

Leave out `--use-shipped-baseline` to see every raw finding, or add
`--show-suppressed` to list the accepted ones next to their reasons. Review a
baseline before you trust it: it is the author's own triage.

## Reporting a vulnerability

Please do not put the details of a security problem in a public issue. If the
Security tab offers "Report a vulnerability", use it, with the file, the input
that triggers it and what happens. Otherwise open an issue that only asks for a
private contact, and share the details there.
