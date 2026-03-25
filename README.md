# 🔨 RuleForge

**Automatically generate high-quality CLAUDE.md / AGENTS.md / .claude/rules/ files by analyzing your Claude Code & Codex conversation history.**

> Your coding agent repeats the same mistakes because its rules file was written once and never updated. RuleForge closes the feedback loop: **conversations → patterns → rules**.

<p align="center">
  <img src="docs/assets/ruleforge-flow.svg" alt="RuleForge Flow" width="700">
</p>

## The Problem

Claude Code's memory system (CLAUDE.md + auto-memory) is powerful but fundamentally **write-once, forget-forever**:

- You correct Claude 10 times about the same pattern → nothing updates
- Session logs pile up in `~/.claude/projects/` → nobody reads them
- `/init` generates rules from **code**, completely ignoring **conversation history**
- Auto-memory captures random observations, not the corrections that actually matter
- Studies show CLAUDE.md files over 200 lines drop from 92% to 71% compliance — **quality matters more than quantity**

## The Solution

RuleForge reads your Claude Code / Codex session logs, extracts recurring patterns (corrections, preferences, anti-patterns, workflow decisions), and generates optimized rules files that your coding agent will actually follow.

```
┌─────────────────────┐     ┌──────────────┐     ┌──────────────────────┐
│  Session Logs       │────▶│  RuleForge   │────▶│  Generated Rules     │
│  ~/.claude/projects │     │  Analyze +   │     │  CLAUDE.md           │
│  conversations.jsonl│     │  Extract +   │     │  .claude/rules/*.md  │
│                     │     │  Generate    │     │  AGENTS.md           │
└─────────────────────┘     └──────────────┘     └──────────────────────┘
                                   │
                            ┌──────┴──────┐
                            │  Patterns   │
                            │  - Corrections repeated 3+ times
                            │  - Tool preferences
                            │  - Anti-patterns flagged
                            │  - Style conventions enforced
                            │  - Architecture decisions
                            └─────────────┘
```

## Features

- 🔍 **Session Log Parser** — Reads Claude Code JSONL transcripts from `~/.claude/projects/`
- 🧠 **Pattern Extractor** — Uses LLM-powered analysis to identify recurring corrections, preferences, and anti-patterns
- 📊 **Frequency Ranker** — Surfaces the rules that matter most (repeated corrections > one-off preferences)
- ✍️ **Rule Generator** — Outputs imperative, concise, <200 line rules files optimized for agent compliance
- 🎯 **Multi-Format Output** — Generates `CLAUDE.md`, `.claude/rules/*.md` (glob-scoped), and `AGENTS.md`
- 🔄 **Diff & Merge** — Compares generated rules against existing files, shows what's new
- 🪝 **Hook Integration** — Optional Claude Code hook to auto-analyze after every N sessions
- 📈 **Rule Effectiveness Tracker** — Monitors whether generated rules reduce correction frequency over time

## Quick Start

```bash
# Install
pip install ruleforge
# or
uv tool install ruleforge

# Analyze all projects
ruleforge analyze

# Analyze a specific project
ruleforge analyze --project /path/to/your/project

# Generate rules for current directory
ruleforge generate

# Generate and merge with existing CLAUDE.md
ruleforge generate --merge

# Show what patterns were found (dry-run)
ruleforge patterns --top 20

# Install as Claude Code hook (auto-analyze every 10 sessions)
ruleforge hook install --every 10
```

## How It Works

### 1. Parse — Read Session Logs

RuleForge reads JSONL transcript files from `~/.claude/projects/` (Claude Code) or equivalent Codex locations. It extracts:

- **User corrections**: "No, use pnpm not npm", "I said functional components only"
- **Repeated tool failures**: commands that fail → get corrected → succeed
- **Style enforcement**: formatting/naming corrections
- **Architecture decisions**: "We use the repository pattern here", "Always put types in /types"
- **Anti-patterns**: "Don't modify migrations directly", "Never use any type"

### 2. Extract — Identify Patterns

Not every conversation is a rule. RuleForge uses frequency analysis + LLM classification:

- **Correction clusters**: Same correction appearing across 3+ sessions → high-confidence rule
- **Preference signals**: User consistently chooses option A over B → preference rule
- **Negative patterns**: "Don't do X" corrections → prohibition rule
- **Tool/command preferences**: User always rewrites Claude's `grep` to `rg` → tool rule
- **Workflow patterns**: Consistent sequences (test → lint → commit) → workflow rule

### 3. Generate — Write Optimized Rules

Output follows evidence-based best practices:

- **Imperative voice** ("Use X" not "The project uses X") — 94% vs 73% compliance
- **Under 200 lines** per file — 92% vs 71% compliance above 200 lines
- **Glob-scoped rules** in `.claude/rules/` for path-specific patterns
- **Frequency-ordered** — most impactful rules first (Claude weighs early lines more)
- **No duplicates** — deduplicates against existing CLAUDE.md content
- **Negative rules included** — "NEVER do X" is as powerful as "Always do Y"

### 4. Track — Measure Effectiveness

RuleForge maintains a lightweight SQLite database tracking:

- Which rules were generated and when
- Whether the same correction appears in sessions **after** rule generation
- Rule "decay" — rules that stop being relevant as the project evolves
- Suggested rule removals when patterns disappear

## Configuration

```yaml
# ruleforge.yaml (optional, in project root)
analyzer:
  # Minimum sessions with same correction to generate a rule
  min_frequency: 3
  # How far back to analyze
  lookback_days: 30
  # LLM provider for pattern classification
  provider: anthropic  # or openai, local
  model: claude-haiku-4-5-20251001  # fast + cheap for classification

generator:
  # Output format
  formats:
    - claude_md        # CLAUDE.md
    - claude_rules     # .claude/rules/*.md
    - agents_md        # AGENTS.md (cross-tool compatible)
  # Max lines per generated file
  max_lines: 150
  # Merge strategy: "append", "replace", "interactive"
  merge_strategy: interactive

tracker:
  # Enable effectiveness tracking
  enabled: true
  # Database location
  db_path: .ruleforge/tracking.db

hook:
  # Auto-analyze trigger
  every_n_sessions: 10
  # Run on session end
  event: SessionEnd
```

## Architecture

```
ruleforge/
├── src/ruleforge/
│   ├── __init__.py
│   ├── cli.py                  # Typer CLI entry point
│   ├── config.py               # Pydantic config model
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract parser interface
│   │   ├── claude_code.py      # Claude Code JSONL parser
│   │   └── codex.py            # OpenAI Codex log parser
│   ├── extractors/
│   │   ├── __init__.py
│   │   ├── correction.py       # User correction detection
│   │   ├── preference.py       # Preference signal detection
│   │   ├── antipattern.py      # Anti-pattern detection
│   │   ├── workflow.py         # Workflow pattern detection
│   │   └── classifier.py       # LLM-powered pattern classifier
│   ├── generators/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract generator
│   │   ├── claude_md.py        # CLAUDE.md generator
│   │   ├── claude_rules.py     # .claude/rules/*.md generator
│   │   ├── agents_md.py        # AGENTS.md generator
│   │   └── optimizer.py        # Rule dedup, ordering, line-budget
│   ├── tracker/
│   │   ├── __init__.py
│   │   ├── db.py               # SQLite tracking database
│   │   └── effectiveness.py    # Rule effectiveness analysis
│   ├── hooks/
│   │   ├── __init__.py
│   │   └── claude_code.py      # Claude Code hook installer
│   └── models/
│       ├── __init__.py
│       ├── session.py          # Session data model
│       ├── pattern.py          # Extracted pattern model
│       └── rule.py             # Generated rule model
├── tests/
│   ├── conftest.py
│   ├── fixtures/               # Sample JSONL session data
│   ├── test_parsers/
│   ├── test_extractors/
│   ├── test_generators/
│   └── test_tracker/
├── docs/
│   ├── architecture.md
│   ├── how-it-works.md
│   └── assets/
├── pyproject.toml
├── CLAUDE.md                   # Dogfooding — RuleForge's own rules
├── LICENSE
└── README.md
```

## Supported Agents

| Agent | Log Location | Parser Status |
|-------|-------------|---------------|
| Claude Code | `~/.claude/projects/` | ✅ Primary |
| OpenAI Codex CLI | `~/.codex/` | 🔜 Planned |
| Cursor | `.cursor/` | 🔜 Planned |
| Windsurf | `.windsurf/` | 🔜 Planned |

## Why Not Just Use /init or Auto-Memory?

| Feature | /init | Auto-Memory | RuleForge |
|---------|-------|-------------|-----------|
| Source | Codebase | Single session | All sessions |
| Captures corrections | ❌ | Partial | ✅ |
| Frequency-weighted | ❌ | ❌ | ✅ |
| Cross-session patterns | ❌ | ❌ | ✅ |
| Imperative formatting | Partial | ❌ | ✅ |
| Line budget optimization | ❌ | ❌ | ✅ |
| Effectiveness tracking | ❌ | ❌ | ✅ |
| Glob-scoped rules | ❌ | ❌ | ✅ |

## Contributing

Contributions welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

Priority areas:
- Additional agent log parsers (Cursor, Windsurf, Codex)
- Improved pattern extraction heuristics
- Non-LLM pattern classification (for offline/private use)
- VS Code extension for rule preview

## License

MIT — see [LICENSE](LICENSE) for details.

---

**RuleForge** — *Stop repeating yourself. Let your conversations write your rules.*
