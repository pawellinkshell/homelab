# Web sources (fetched 2026-11-28)

## agentskills.io — overview + specification (no date on page; open standard originally by Anthropic)
- Skill = folder with required SKILL.md; optional scripts/, references/, assets/.
- Progressive disclosure: discovery (name+description ~100 tokens at startup) → activation (full SKILL.md, <5000 tokens recommended) → execution (scripts/references on demand).
- Frontmatter: `name` required, 1-64 chars, lowercase a-z0-9 and hyphens, no leading/trailing/double hyphen, must match directory. `description` required, 1-1024 chars, says WHAT it does AND WHEN to use it, with keywords. Optional: license, compatibility (1-500), metadata (string map), allowed-tools (experimental).
- Good description: "Extracts text and tables from PDF files... Use when working with PDF documents or when the user mentions PDFs". Bad: "Helps with PDFs."
- SKILL.md under 500 lines; references one level deep, relative paths, focused files.
- Scripts: self-contained or documented deps, helpful errors, handle edge cases.
- Validation: `skills-ref validate ./my-skill`.
- Not covered: evals, security, versioning.

## skills.addy.ie + github.com/addyosmani/agent-skills (© 2026; MIT; ~121k stars)
- Layout skills/<name>/SKILL.md; optional scripts/, references/; no empty scripts/.
- Description ≤1024 chars, third person, what it does + one or more "Use when" triggers; no process steps in description.
- Top-level keys only name, description, license, compatibility, metadata, allowed-tools; validator rejects others.
- Recommended body: Overview, When to Use, Process, Rationalizations (anti-rationalization table), Red Flags, Verification (evidence-based exit criteria). "Process, not prose."
- SKILL.md <500 lines; split out material >100 lines, inline if <50; refs one level deep; prefer scripts over inline code.
- Scripts: bash shebang, set -e, status to stderr, JSON to stdout, cleanup trap.
- Shared references in root references/, synced by script; CI --check.
- Evals required per skill: ≥3 positive triggers, ≥2 negative triggers, ≥1 behavioral eval; fixtures for execution evals; CI enforces. Three tiers: structure, routing (no trigger collisions between skills), execution traces.
- Rejected changes logged in evals/skill-impact.md. Minimal focused changes.
- Anti-patterns: vague advice, duplicated content across skills, model-specific workarounds, over-specified mechanics, fragmented diagnostics.

## Medium (13 articles) — HTTP 403, not read yet.
