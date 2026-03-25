"""Extract recurring patterns from parsed sessions using heuristics + LLM classification."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime

from ruleforge.models import (
    Pattern,
    PatternCategory,
    PatternEvidence,
    Session,
)

# ── Heuristic Extractors ───────────────────────────────────────

# Signals that a user message is a correction
CORRECTION_SIGNALS = [
    r"\bno[,.]?\s",
    r"\bdon'?t\b",
    r"\bnot\b.*\binstead\b",
    r"\bwrong\b",
    r"\bactually\b",
    r"\bshould\s+(be|use|have)\b",
    r"\bplease\s+use\b",
    r"\bnever\b",
    r"\balways\b",
    r"\bstop\b",
    r"\binstead\s+of\b",
    r"\bprefer\b",
    r"\bi\s+(said|told|asked|want)\b",
    r"\bremember\b",
]

# Tool preference signals
TOOL_PATTERNS = {
    "pnpm": r"\bpnpm\b",
    "yarn": r"\byarn\b",
    "npm": r"\bnpm\b",
    "bun": r"\bbun\b",
    "rg": r"\brg\b|\bripgrep\b",
    "fd": r"\bfd\b",
    "ast-grep": r"\bast-grep\b|\bsg\b",
    "fzf": r"\bfzf\b",
    "jq": r"\bjq\b",
    "yq": r"\byq\b",
}


def is_correction(user_msg: str) -> bool:
    """Check if a user message looks like a correction."""
    msg_lower = user_msg.lower().strip()
    # Short messages with correction signals are high-confidence
    if len(msg_lower) < 200:
        return any(re.search(p, msg_lower) for p in CORRECTION_SIGNALS)
    return False


def extract_correction_pairs(sessions: list[Session]) -> list[dict[str, str]]:
    """Extract user corrections with their context across all sessions."""
    pairs: list[dict[str, str]] = []
    for session in sessions:
        for assistant_msg, user_correction in session.corrections:
            if is_correction(user_correction.content):
                pairs.append({
                    "session_id": session.session_id,
                    "assistant_said": assistant_msg.content[:500],
                    "user_corrected": user_correction.content[:500],
                    "timestamp": str(user_correction.timestamp or session.started_at or ""),
                })
    return pairs


def extract_tool_preferences(sessions: list[Session]) -> Counter[str]:
    """Count tool mentions across user messages to detect preferences."""
    counts: Counter[str] = Counter()
    for session in sessions:
        for msg in session.user_messages:
            text = msg.content.lower()
            for tool, pattern in TOOL_PATTERNS.items():
                if re.search(pattern, text):
                    counts[tool] += 1
    return counts


def extract_negative_rules(sessions: list[Session]) -> list[dict[str, str]]:
    """Find explicit 'never/don't' instructions from user."""
    negatives: list[dict[str, str]] = []
    never_pattern = re.compile(
        r"(never|don'?t|do not|stop|avoid|quit)\s+(.{10,80})",
        re.IGNORECASE,
    )
    for session in sessions:
        for msg in session.user_messages:
            for match in never_pattern.finditer(msg.content):
                negatives.append({
                    "session_id": session.session_id,
                    "full_match": match.group(0).strip(),
                    "action": match.group(2).strip(),
                })
    return negatives


# ── LLM-Powered Classifier ────────────────────────────────────


CLASSIFICATION_PROMPT = """\
You are a rules extraction engine. Given a batch of user corrections from coding agent sessions, \
identify recurring patterns and output structured rules.

INPUT: A JSON array of correction pairs (what the assistant did wrong, what the user said to correct it).

OUTPUT: A JSON array of pattern objects, each with:
- "category": one of "correction", "preference", "antipattern", "tool_preference", "workflow", "architecture", "style"
- "description": what the pattern is about (1 sentence)
- "imperative": the rule in imperative voice, ready for a CLAUDE.md file (e.g., "Use pnpm, not npm")
- "is_negative": true if this is a prohibition rule
- "glob_scope": file glob if path-specific, else null
- "evidence_ids": list of session_ids where this appeared

RULES FOR OUTPUT:
- Merge similar corrections into a single pattern
- Only output patterns that appear in 2+ sessions (from different session_ids)
- Use imperative voice: "Use X" not "The project uses X"
- Keep each imperative under 80 characters
- Respond ONLY with the JSON array, no markdown fences, no preamble
"""


async def classify_with_llm(
    corrections: list[dict[str, str]],
    provider: str = "anthropic",
    model: str = "claude-haiku-4-5-20251001",
) -> list[dict[str, object]]:
    """Use LLM to classify and merge correction pairs into patterns."""
    if not corrections:
        return []

    # Batch corrections (max ~50 per call to stay within context)
    batch_size = 50
    all_results: list[dict[str, object]] = []

    for i in range(0, len(corrections), batch_size):
        batch = corrections[i : i + batch_size]
        batch_json = json.dumps(batch, ensure_ascii=False, indent=2)

        if provider == "anthropic":
            result = await _call_anthropic(model, CLASSIFICATION_PROMPT, batch_json)
        elif provider == "openai":
            result = await _call_openai(model, CLASSIFICATION_PROMPT, batch_json)
        else:
            # Local/offline fallback — use heuristics only
            continue

        if result:
            all_results.extend(result)

    return all_results


async def _call_anthropic(model: str, system: str, user_content: str) -> list[dict[str, object]]:
    """Call Anthropic API for classification."""
    try:
        from anthropic import AsyncAnthropic

        client = AsyncAnthropic()
        response = await client.messages.create(
            model=model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user_content}],
        )
        text = response.content[0].text  # type: ignore[union-attr]
        return json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
    except Exception:
        return []


async def _call_openai(model: str, system: str, user_content: str) -> list[dict[str, object]]:
    """Call OpenAI API for classification."""
    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI()
        response = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
        )
        text = response.choices[0].message.content or "[]"
        parsed = json.loads(text)
        return parsed if isinstance(parsed, list) else parsed.get("patterns", [])
    except Exception:
        return []


# ── Pattern Assembly ───────────────────────────────────────────


def _make_pattern_id(imperative: str) -> str:
    """Generate a stable ID from the rule text."""
    return hashlib.md5(imperative.lower().encode()).hexdigest()[:12]


def assemble_patterns(
    llm_patterns: list[dict[str, object]],
    tool_prefs: Counter[str],
    negative_rules: list[dict[str, str]],
    min_frequency: int = 3,
) -> list[Pattern]:
    """Combine LLM-classified patterns with heuristic extractions."""
    patterns: list[Pattern] = []

    # LLM-classified patterns
    for p in llm_patterns:
        evidence_ids = p.get("evidence_ids", [])
        if not isinstance(evidence_ids, list):
            evidence_ids = []
        freq = len(set(evidence_ids))
        if freq < min_frequency:
            continue

        imperative = str(p.get("imperative", ""))
        if not imperative:
            continue

        category_str = str(p.get("category", "correction"))
        try:
            category = PatternCategory(category_str)
        except ValueError:
            category = PatternCategory.CORRECTION

        patterns.append(Pattern(
            id=_make_pattern_id(imperative),
            category=category,
            description=str(p.get("description", "")),
            imperative=imperative,
            frequency=freq,
            confidence=0.85,  # LLM classification baseline
            evidence=[
                PatternEvidence(session_id=sid, user_message="(from LLM classification)")
                for sid in evidence_ids[:5]
            ],
            glob_scope=p.get("glob_scope"),  # type: ignore[arg-type]
            is_negative=bool(p.get("is_negative", False)),
        ))

    # Tool preference patterns (from heuristics)
    for tool, count in tool_prefs.most_common():
        if count < min_frequency:
            continue
        imperative = f"Use {tool} for its designated purpose"
        patterns.append(Pattern(
            id=_make_pattern_id(f"tool_{tool}"),
            category=PatternCategory.TOOL_PREFERENCE,
            description=f"User frequently references {tool}",
            imperative=imperative,
            frequency=count,
            confidence=0.7,
            evidence=[],
        ))

    # Negative rule patterns (from heuristics)
    # Group by similar action text
    neg_groups: defaultdict[str, list[str]] = defaultdict(list)
    for neg in negative_rules:
        # Normalize action text for grouping
        key = neg["action"].lower().strip()[:60]
        neg_groups[key].append(neg["session_id"])

    for action, session_ids in neg_groups.items():
        unique_sessions = len(set(session_ids))
        if unique_sessions < min_frequency:
            continue
        imperative = f"NEVER {action}"
        patterns.append(Pattern(
            id=_make_pattern_id(f"neg_{action}"),
            category=PatternCategory.ANTIPATTERN,
            description=f"User explicitly prohibits: {action}",
            imperative=imperative,
            frequency=unique_sessions,
            confidence=0.9,  # Explicit negatives are high confidence
            evidence=[
                PatternEvidence(session_id=sid, user_message=f"(negative rule: {action})")
                for sid in set(session_ids)
            ],
            is_negative=True,
        ))

    # Deduplicate by similar imperative text
    seen: dict[str, Pattern] = {}
    for p in patterns:
        key = p.imperative.lower().strip()
        if key in seen:
            # Keep higher frequency version
            if p.frequency > seen[key].frequency:
                seen[key] = p
        else:
            seen[key] = p

    return sorted(seen.values(), key=lambda p: p.impact_score, reverse=True)


async def extract_patterns(
    sessions: list[Session],
    provider: str = "anthropic",
    model: str = "claude-haiku-4-5-20251001",
    min_frequency: int = 3,
) -> list[Pattern]:
    """Full extraction pipeline: heuristics + LLM classification."""
    # Step 1: Heuristic extraction
    corrections = extract_correction_pairs(sessions)
    tool_prefs = extract_tool_preferences(sessions)
    negative_rules = extract_negative_rules(sessions)

    # Step 2: LLM classification of corrections
    llm_patterns = await classify_with_llm(corrections, provider=provider, model=model)

    # Step 3: Assemble and deduplicate
    return assemble_patterns(
        llm_patterns=llm_patterns,
        tool_prefs=tool_prefs,
        negative_rules=negative_rules,
        min_frequency=min_frequency,
    )
