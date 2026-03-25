# Architecture

## Overview

RuleForge is a four-stage pipeline: **Parse → Extract → Generate → Track**.

```
Session Logs (JSONL) → Parser → Sessions
                                    ↓
                              Extractor (heuristic + LLM)
                                    ↓
                              Patterns (ranked)
                                    ↓
                              Generator (format + budget)
                                    ↓
                              Rule Files (CLAUDE.md, etc.)
                                    ↓
                              Tracker (SQLite)
```

## Stage 1: Parse

**Input**: JSONL files from `~/.claude/projects/`

Claude Code stores transcripts as newline-delimited JSON. Each line is a message event with a `type` field indicating the role (human, assistant, tool_use, tool_result, system).

The parser:
1. Discovers session files via glob patterns
2. Filters by project path and modification time
3. Parses each line into a `SessionMessage`
4. Groups messages into `Session` objects with metadata

**Key design decision**: We parse lazily and filter early (mtime check before full parse) because session files can be very large (2GB+).

## Stage 2: Extract

**Input**: List of `Session` objects

Extraction happens in two passes:

### Pass 1: Heuristic extraction (fast, no LLM)
- **Correction detection**: Regex-based signals in user messages (e.g., "No,", "Don't", "Actually", "Use X not Y")
- **Tool preferences**: Frequency count of tool name mentions
- **Negative rules**: Explicit "never/don't" instructions

### Pass 2: LLM classification (optional, higher quality)
- Batches correction pairs (assistant mistake + user correction)
- Sends to Haiku for cheap classification
- LLM merges similar corrections and outputs structured patterns
- Falls back to heuristic-only if no API key

**Key design decision**: Heuristics run first to reduce the volume sent to the LLM. Most patterns can be detected without an LLM call.

## Stage 3: Generate

**Input**: List of `Pattern` objects (ranked by impact score)

Generation follows evidence-based constraints:
- **Line budget**: Each file is capped (default 150 lines) because compliance drops above 200 lines
- **Impact ordering**: Highest-frequency patterns placed first (Claude weighs early lines more)
- **Imperative voice**: All rules reformatted to imperative ("Use X" not "The project uses X")
- **Deduplication**: Compares against existing CLAUDE.md content to avoid duplicates
- **Glob scoping**: Path-specific patterns go into `.claude/rules/` files

**Output formats**:
- `CLAUDE.md` — Standard Claude Code rules file
- `.claude/rules/*.md` — Glob-scoped modular rules
- `AGENTS.md` — Cross-tool compatible format

## Stage 4: Track

**Input**: Generated patterns + future session corrections

A lightweight SQLite database records:
- Which rules were generated and when
- Future correction events that match existing rules
- Effectiveness snapshots (before vs after correction rates)

This enables the feedback loop: if a rule isn't reducing corrections, it may be poorly worded or no longer relevant. Stale rules are flagged for removal.

## Data Models

```
Session
├── session_id: str
├── project_path: Path
├── messages: list[SessionMessage]
├── started_at / ended_at: datetime
└── .corrections → list[(assistant_msg, user_correction)]

Pattern
├── id: str (hash of imperative)
├── category: PatternCategory (correction, preference, antipattern, ...)
├── imperative: str (rule text, imperative voice)
├── frequency: int (sessions where pattern appeared)
├── confidence: float (0-1, from classifier)
├── evidence: list[PatternEvidence]
├── glob_scope: str | None
└── .impact_score → frequency × confidence

Rule
├── text: str
├── section: RuleSection (code_style, prohibitions, ...)
├── impact_score: float
├── source_pattern_id: str
└── is_negative: bool

RuleFile
├── path: Path
├── rules: list[Rule]
├── format: str
└── .render() → markdown string
```

## Extension Points

### Adding a new parser
Implement `discover_session_files()` and `parse_session_file()` returning `Session` objects. Wire it into the CLI's project detection logic.

### Adding extraction heuristics
Add a function in `extractors/` that takes `list[Session]` and returns structured data. Wire it into `assemble_patterns()`.

### Adding output formats
Create a new generator function in `generators/` that takes `list[Pattern]` and returns a `RuleFile`.
