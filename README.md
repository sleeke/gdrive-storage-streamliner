# GDrive Storage Streamliner

A collection of Python utilities to help save Google Drive storage by backing up old files for manual removal/reorganization while preserving all data and metadata.

## Project Goals

- **No data loss** — preserve file contents, metadata, timestamps, permissions
- **Safe operations** — require explicit confirmation before deletions
- **Organized backups** — structured output for easy multi-volume backups
- **Volume safety** — only operate on SWAP volumes, never RAID volumes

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

## License

[Add license information]

## See Also

- [PLANNED_IMPROVEMENTS.md](PLANNED_IMPROVEMENTS.md) — Upcoming features and enhancements
- [.github/copilot-instructions.md](.github/copilot-instructions.md) — AI agent development guide
