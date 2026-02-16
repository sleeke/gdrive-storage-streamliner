# GDrive Storage Streamliner

A collection of Python utilities to help save Google Drive storage by backing up old files for manual removal/reorganization while preserving all data and metadata.

## Project Goals

- **No data loss** — preserve file contents, metadata, timestamps, permissions
- **Safe operations** — require explicit confirmation before deletions
- **Organized backups** — structured output for easy multi-volume backups
- **Volume safety** — only operate on SWAP volumes, never RAID volumes

## Recent Changes (summary)

- Added `process_gmail_takeout.py`: processes Gmail Takeout `.tgz/.tar.gz/.tar` archives, extracts `.mbox` files, extracts attachments, and copies outputs to a mounted `SWAP*` volume. Key safety behaviors:
  - Verifies a mounted volume with a name starting `SWAP` exists and refuses to run otherwise.
  - Avoids any write to volumes named `RAID*`.
  - Original `.mbox` files are copied to `/Volumes/SWAP*/Mail/<DATE RANGE>.mbox` (format: `YYYY-MM-DD - YYYY-MM-DD.mbox`). Duplicate names get `-copyN` suffixes.
  - Attachments are copied to `/Volumes/SWAP*/SORT ME/Google Takeout/Mail attachments/<DATE_RANGE>` (format: `YYYY-MM-DD_to_YYYY-MM-DD`). Duplicate folders get `-copyN` suffixes.
  - Per-mailbox subfolders are named by mailbox stem when needed.

- Added `audit_log.py` and lightweight audit integration:
  - `audit_log.py` provides `--scan`, `--watch` (poll), and `--report` modes and a JSONL log format (`audit_log.jsonl`). It can compute SHA256 checksums to detect MOVE events.
  - `process_gmail_takeout.py` and `extract_mbox_attachments.py` now append CREATE audit entries to `audit_log.jsonl` for files they write (timestamp, path, size, sha256 when available).

- Updated agent guidance: see `.github/copilot-instructions.md` for AI agent rules (critical safety rules: NO data loss, confirm deletions, SWAP-only edits, do not sanitize existing filenames).

These changes assume operations are performed by the repository utilities only; the audit log intentionally tracks changes made by these scripts rather than arbitrary system activity.

## Available Tools

### 1. MBOX Attachment Extractor (`extract_mbox_attachments.py`)

Extracts all attachments from MBOX email files and organizes them by type.

**Usage:**
```bash
# Process all .mbox files in current directory
python3 extract_mbox_attachments.py
```

**Output structure:**
```
extracted/
  └── [mbox_filename]/
      ├── Images/
      │   ├── Small (< 1KB)/
      │   └── photo.jpg
      ├── Documents/
      ├── Spreadsheets/
      ├── Videos/
      ├── Audio/
      ├── Archives/
      └── Other/
```

**Features:**
- Categorizes attachments by file type (Images, Documents, Spreadsheets, etc.)
- Creates size-based subfolders for images (< 1KB)
- Decodes email headers and sanitizes filenames
- Handles duplicate filenames automatically
- Progress indicators for large mailboxes

---

### 2. Gmail Takeout Processor (`process_gmail_takeout.py`)

Processes Gmail Takeout tar files by extracting MBOX files and organizing attachments on a SWAP volume.

**Usage:**
```bash
python3 process_gmail_takeout.py takeout-20240215-123456.tgz
```

**Requirements:**
- A volume with name starting `SWAP` must be mounted at `/Volumes/SWAP*/`
- Script will fail with clear error if no SWAP volume found

**Output structure:**
```
/Volumes/SWAP*/Mail/
  └── [takeout_name]_[timestamp]/
      ├── [mailbox1.mbox]/
      │   ├── Images/
      │   ├── Documents/
      │   └── ...
      └── [mailbox2.mbox]/
          └── ...
```

**Processing steps:**
1. Checks for SWAP volume existence (fails if missing)
2. Extracts tar/tgz contents to temporary directory
3. Recursively locates all `.mbox` files
4. Extracts attachments using categorized structure
5. Copies results to SWAP volume's Mail folder with unique naming
6. Cleans up temporary files

**Safety features:**
- Volume validation prevents writes to RAID volumes
- Timestamp-based folder naming avoids overwriting
- Per-item error handling (doesn't fail entire batch)

---

## File Categories

All tools use consistent categorization:

| Category       | Extensions |
|----------------|------------|
| Images         | `.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`, `.svg`, `.webp`, `.heic`, etc. |
| Documents      | `.pdf`, `.doc`, `.docx`, `.txt`, `.rtf`, `.odt`, `.md` |
| Spreadsheets   | `.xls`, `.xlsx`, `.csv`, `.ods`, `.numbers` |
| Presentations  | `.ppt`, `.pptx`, `.key`, `.odp` |
| Videos         | `.mp4`, `.avi`, `.mov`, `.mkv`, `.webm` |
| Audio          | `.mp3`, `.wav`, `.flac`, `.m4a`, `.aac`, `.ogg` |
| Archives       | `.zip`, `.rar`, `.tar`, `.gz`, `.7z`, `.dmg` |
| Code           | `.py`, `.js`, `.java`, `.cpp`, `.html`, `.css`, `.json` |
| Executables    | `.exe`, `.app`, `.apk`, `.deb`, `.rpm`, `.jar` |
| Other          | Uncategorized files |

## Development Patterns

**Adding new utilities:**
1. Create standalone Python 3 script with `#!/usr/bin/env python3` shebang
2. Include docstring explaining purpose and output structure
3. Reuse `FILE_CATEGORIES` dict for consistency
4. Use `sanitize_filename()` only for script-generated files
5. Add progress indicators (`if idx % 100 == 0: print(...)`)
6. Implement per-item error handling with try/except
7. Add dry-run mode for destructive operations
8. Require explicit confirmation before deletions

**Volume safety:**
- Always check volume names before writes
- Block any operations on `RAID*` volumes
- Only allow writes to `SWAP*` volumes
- Warn users clearly if forbidden operations are attempted

## Requirements

- Python 3.x (standard library only, no external dependencies)
- macOS (uses `/Volumes/` for external volumes)

## Usage & Recommended Workflow

Follow these steps to safely process a Gmail Takeout and verify results with the audit log:

1. **Mount a SWAP volume**: Ensure at least one volume with a name beginning `SWAP` is mounted under `/Volumes`.
   - Quick check: `ls /Volumes` — look for entries starting with `SWAP`

2. **Optional: snapshot audit state before changes** (recommended)
   - Create an initial scan of the target Mail/SORT ME area to capture baseline state:
     ```bash
     python3 audit_log.py --scan /Volumes/SWAP-1/Mail --log-file audit_log.jsonl
     ```
   - Replace `/Volumes/SWAP-1/Mail` with the Mail path for your SWAP volume.

3. **Process the Gmail Takeout**
   - Process a single archive:
     ```bash
     python3 process_gmail_takeout.py takeout-20240215-123456.tgz
     ```
   - Or run the script in a folder containing `.tgz/.tar.gz/.tar` files to auto-discover and process them:
     ```bash
     python3 process_gmail_takeout.py
     ```
   - Notes:
     - The script will refuse to run if no `SWAP*` volume is found.
     - Originals `.mbox` files are copied to `/Volumes/SWAP*/Mail/<DATE RANGE>.mbox`.
     - Attachments are copied to `/Volumes/SWAP*/SORT ME/Google Takeout/Mail attachments/<DATE_RANGE>`.

4. **Inspect the audit log for CREATE events**
   - View newly appended events (JSONL) using `jq` or Python's JSON tool. Example with `jq` to show CREATE actions:
     ```bash
     jq -c 'select(.action=="CREATE")' audit_log.jsonl | less -R
     ```
   - Or use the built-in report helper to filter by date, action, or glob pattern:
     ```bash
     python3 audit_log.py --report --log-file audit_log.jsonl --since 2024-01-01 --action CREATE
     ```

5. **Verify files on the SWAP volume**
   - Inspect the `Mail` and `SORT ME` folders on the SWAP volume before taking any deletion actions on Google Drive.
   - Example:
     ```bash
     ls -la /Volumes/SWAP-1/Mail
     ls -la "/Volumes/SWAP-1/SORT ME/Google Takeout/Mail attachments"
     ```

6. **Manual removal from Google Drive**
   - This project intentionally does not automatically delete Drive items. After you have verified backups on the SWAP volume and confirmed the audit entries, perform manual deletions from Google Drive.

7. **Post-run audit**
   - After processing, run another audit scan if you want to capture the final state and detect moves:
     ```bash
     python3 audit_log.py --scan /Volumes/SWAP-1/Mail --log-file audit_log.jsonl --checksums
     python3 audit_log.py --report --log-file audit_log.jsonl --since 2026-01-01
     ```

Quick tips:
- If `process_gmail_takeout.py` prints a safety error about RAID or missing SWAP, stop and confirm mounted volumes before proceeding.
- Use `python3 audit_log.py --report --pattern "*/Mail attachments/*"` to focus on attachment copy events.
- Backups are preserved; scripts use `shutil.copy2()` to preserve timestamps and basic metadata.

## License

[Add license information]

## See Also

- [PLANNED_IMPROVEMENTS.md](PLANNED_IMPROVEMENTS.md) — Upcoming features and enhancements
- [.github/copilot-instructions.md](.github/copilot-instructions.md) — AI agent development guide
