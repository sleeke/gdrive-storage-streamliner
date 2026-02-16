# GDrive Storage Streamliner — Copilot Instructions

**Project Goal:** Save Google Drive storage by backing up old files for manual removal/reorganization while preserving all data and metadata.

## Critical Principles (NEVER violate)

1. **No data loss** — preserve file contents, metadata, timestamps, permissions
2. **Confirm deletions** — ALWAYS require explicit user approval before removing any files
3. **Structured backups** — organize output for easy multi-volume backups (categorized folders, consistent naming)
4. **Volume safety** — NEVER make changes to volumes with names beginning `RAID`. Only edits on volumes with names starting `SWAP` are allowed. ALWAYS warn the user if forbidden edits are planned/taking place
5. **Filename preservation** — only sanitize filenames on files created by scripts. NEVER sanitize existing files (violates "No data loss")

## Architecture

**Language:** Python 3 (standard library where possible)  
**Structure:** Single-file utilities per task (no shared library yet)  
**Output pattern:** `extracted/[source_name]/[category]/[files]`

### Existing Tools

- **`extract_mbox_attachments.py`** — Extracts attachments from `.mbox` files into categorized folders (Images/Documents/Archives/etc.)
  - Supports size-based subfolders (e.g., `Images/Small (< 1KB)`)
  - Decodes email headers, sanitizes filenames, handles duplicates
  - Run: `python3 extract_mbox_attachments.py` (processes all `.mbox` in current dir)

### Roadmap (planned utilities)

- **File organizer** — categorize/deduplicate files by type/size/date
- **Volume comparer** — detect duplicate files across backup volumes
- **Audit log** — track recent file changes with timestamps
- **README** — store common commands and workflows

## Development Patterns

**File categorization:**  
Reuse `FILE_CATEGORIES` dict structure from `extract_mbox_attachments.py` — maps extensions to category folders with optional size thresholds.

**Filename safety:**  
Always sanitize with `sanitize_filename()` pattern (replace `<>:"/\|?*`, strip dots/spaces).

**Progress feedback:**  
Print status every 100 items for long operations (`if idx % 100 == 0: print(...)`).

**Error handling:**  
Use try/except per item (don't fail entire batch), log errors with `print(f"Error: {e}")`.

## Running Tools

```bash
# MBOX attachment extraction (current dir)
python3 extract_mbox_attachments.py

# Future tools will follow same pattern:
# python3 <tool_name>.py [options]
```

## Adding New Utilities

1. Create standalone Python 3 script with shebang `#!/usr/bin/env python3`
2. Include docstring explaining purpose and output structure
3. Use `pathlib.Path` and `os.makedirs(exist_ok=True)` for path handling
4. Categorize output by type (Images/Documents/etc.) — see `FILE_CATEGORIES`
5. Preserve all metadata (use `os.utime()` for timestamps if copying files)
6. Add dry-run mode for destructive operations (`--dry-run` flag)
7. Require `--confirm` flag before any deletions

## When Editing Code

- Preserve existing import order (stdlib → third-party → local)
- Keep 80-char docstrings and comments for readability
- Use `f-string` formatting for output messages
- Maintain consistent indentation (4 spaces)
- Keep this Readme up to date with any new tools or changes to existing ones
