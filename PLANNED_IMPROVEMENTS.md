# Planned Improvements

This document tracks upcoming features and enhancements for the GDrive Storage Streamliner project.

## High Priority

### Preserving metadata
**Purpose:** Try to retain some date information from the original files 

**Features:**
- Set the file created and modified date to the date of the amil it came from
- Set the file created and modified date to the date contained in the filename where possible

### File Organizer
**Purpose:** Categorize, deduplicate, and organize files by type, size, and date.

**Features:**
- Scan directories and categorize files using `FILE_CATEGORIES`
- Detect duplicate files by hash (MD5/SHA256)
- Organize by date ranges (year/month folders)
- Support size-based filtering (e.g., "files > 100MB")
- Generate summary report with storage savings

**Usage:**
```bash
python3 organize_files.py --source /path/to/files --output organized/
python3 organize_files.py --deduplicate --hash sha256
python3 organize_files.py --by-date --format YYYY-MM
```

**Safety:**
- Dry-run mode by default
- Require `--confirm` flag for moves/deletions
- Preserve all metadata (timestamps, permissions)

---

### Volume Comparer
**Purpose:** Detect duplicate files across multiple backup volumes to identify redundant storage.

**Features:**
- Compare file contents across SWAP volumes
- Generate hash index for fast comparisons
- Identify exact duplicates and similar files
- Create deletion recommendations (with confirmation)
- Support incremental comparisons (skip previously scanned files)

**Usage:**
```bash
python3 compare_volumes.py /Volumes/SWAP1 /Volumes/SWAP2
python3 compare_volumes.py --all-swap-volumes
python3 compare_volumes.py --report duplicates_report.txt
```

**Output:**
```
Duplicate Files Report
======================
Total duplicates found: 1,234 files (45.6 GB)

Group 1 (3 copies, 2.1 GB each):
  - /Volumes/SWAP1/Mail/backup1/Videos/movie.mp4
  - /Volumes/SWAP2/Backups/2024/Videos/movie.mp4
  - /Volumes/SWAP3/Archives/movie.mp4
```

---

### Audit Log of Recent Changes
**Purpose:** Track file modifications, additions, and deletions with timestamps for accountability.

**Features:**
- Monitor specified directories for changes
- Log file operations (create, modify, delete, move)
- Record timestamps, file sizes, and checksums
- Generate daily/weekly summary reports
- Query log by date range or file pattern

**Usage:**
```bash
python3 audit_log.py --watch /Volumes/SWAP1/Mail
python3 audit_log.py --report --since 2024-02-01
python3 audit_log.py --search "*.pdf" --last 7-days
```

**Log format:**
```
2024-02-15 14:23:45 | CREATE | /Volumes/SWAP1/Mail/file.pdf | 1.2 MB | sha256:abc123...
2024-02-15 14:24:10 | MODIFY | /Volumes/SWAP1/Mail/doc.txt | 4.5 KB | sha256:def456...
2024-02-15 14:25:33 | DELETE | /Volumes/SWAP1/Mail/old.zip | 45.3 MB | sha256:789ghi...
```

---

## Medium Priority

### Smart Archiver
**Purpose:** Automatically archive old files based on age and access patterns.

**Features:**
- Archive files not accessed in N days
- Compress archives by category (Images → ZIP, Videos → keep uncompressed)
- Maintain archive index for quick searches
- Preserve directory structure in archives

**Usage:**
```bash
python3 smart_archiver.py --older-than 365 --compress
python3 smart_archiver.py --source /Volumes/SWAP1/Mail --output archives/
```

---

### Storage Analytics Dashboard
**Purpose:** Visualize storage usage patterns and identify optimization opportunities.

**Features:**
- Generate HTML/text reports of storage breakdown
- Chart storage by category, date, and volume
- Identify largest files and folders
- Track storage trends over time

**Usage:**
```bash
python3 storage_analytics.py --volume /Volumes/SWAP1 --output report.html
python3 storage_analytics.py --all-swap-volumes --format text
```

---

### Metadata Preserver
**Purpose:** Export and restore extended file attributes, EXIF data, and macOS metadata.

**Features:**
- Backup extended attributes (xattr)
- Preserve macOS tags, comments, and Finder info
- Export EXIF data from images
- Restore metadata after file moves/copies

**Usage:**
```bash
python3 metadata_preserver.py --backup /path/to/files --output metadata.json
python3 metadata_preserver.py --restore metadata.json --target /restored/files/
```

---

## Low Priority / Future Considerations

### Cloud Upload Integration
- Upload organized files to cloud storage (Google Drive, Dropbox, S3)
- Verify uploads with checksums
- Remove local copies after successful upload

### Incremental Backup Sync
- Sync changes between volumes
- Only copy new/modified files
- Use rsync-style algorithm

### Email Parser Enhancements
- Extract email metadata (sender, date, subject)
- Organize by sender or date range
- Generate index of email threads

---

## Contributing Ideas

Have a feature request? Consider these questions:
- Does it preserve data integrity? (Critical principle)
- Does it require user confirmation for destructive actions?
- Does it integrate with existing categorization patterns?
- Is the output organized for multi-volume backups?

Add your ideas to this file via pull request or issue.

---

**Last Updated:** February 15, 2026
