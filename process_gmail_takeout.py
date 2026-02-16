#!/usr/bin/env python3
"""
Gmail Takeout Processor

This script processes Gmail Takeout tar files by:
1. Checking for a SWAP volume (required for safety)
2. Extracting the tar file contents
3. Locating all MBOX files
4. Extracting attachments using categorized folder structure
5. Copying results to SWAP volume's Mail folder with unique naming

Output: /Volumes/SWAP*/Mail/[unique_folder]/[category]/[files]

SAFETY: Only operates on volumes with names starting 'SWAP'. Will fail if no SWAP volume found.
"""

import mailbox
import os
import tarfile
import shutil
import sys
from email.header import decode_header
from email.utils import parsedate_to_datetime
from pathlib import Path
from datetime import datetime

# Optional audit logging (records only changes made by these scripts)
try:
    from audit_log import append_log, compute_sha256, now_iso
    AUDIT_LOG_FILE = Path('audit_log.jsonl')
except Exception:
    append_log = None
    compute_sha256 = None
    now_iso = lambda: datetime.now().isoformat()
    AUDIT_LOG_FILE = None


# File type categories (reused from extract_mbox_attachments.py)
FILE_CATEGORIES = {
    'Images': {
        'extensions': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp', '.ico', '.tif', '.tiff', '.heic', '.heif'],
        'has_size_subfolder': True,
        'size_threshold': 1024  # 1KB
    },
    'Documents': {
        'extensions': ['.pdf', '.doc', '.docx', '.txt', '.rtf', '.odt', '.log', '.md', '.tex'],
        'has_size_subfolder': False
    },
    'Spreadsheets': {
        'extensions': ['.xls', '.xlsx', '.csv', '.ods', '.tsv', '.numbers'],
        'has_size_subfolder': False
    },
    'Presentations': {
        'extensions': ['.ppt', '.pptx', '.key', '.odp'],
        'has_size_subfolder': False
    },
    'Videos': {
        'extensions': ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.webm', '.m4v', '.mpg', '.mpeg'],
        'has_size_subfolder': False
    },
    'Audio': {
        'extensions': ['.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg', '.wma', '.opus'],
        'has_size_subfolder': False
    },
    'Archives': {
        'extensions': ['.zip', '.rar', '.tar', '.gz', '.7z', '.bz2', '.xz', '.tgz', '.dmg', '.iso'],
        'has_size_subfolder': False
    },
    'Code': {
        'extensions': ['.py', '.js', '.java', '.cpp', '.c', '.h', '.cs', '.php', '.rb', '.go', '.rs', '.swift', '.kt', '.html', '.css', '.xml', '.json', '.yaml', '.yml', '.sh', '.sql'],
        'has_size_subfolder': False
    },
    'Executables': {
        'extensions': ['.exe', '.app', '.apk', '.deb', '.rpm', '.msi', '.jar'],
        'has_size_subfolder': False
    }
}


def find_swap_volume():
    """
    Find a volume with name starting 'SWAP'.
    
    Returns:
        Path to SWAP volume or None if not found
    """
    volumes_dir = Path('/Volumes')
    
    if not volumes_dir.exists():
        return None
    
    for volume in volumes_dir.iterdir():
        if volume.is_dir() and volume.name.startswith('SWAP'):
            return volume
    
    return None


def check_volume_safety(path):
    """
    Verify path is on a SWAP volume and NOT on a RAID volume.
    
    Raises:
        ValueError: If path is on a RAID volume or not on a SWAP volume
    """
    path_obj = Path(path).resolve()
    
    # Check if path contains RAID volume
    for part in path_obj.parts:
        if part.startswith('RAID'):
            raise ValueError(f"⚠️  FORBIDDEN: Cannot modify files on RAID volume '{part}'")
    
    # Check if path is on a SWAP volume
    is_on_swap = any(part.startswith('SWAP') for part in path_obj.parts)
    
    if not is_on_swap:
        raise ValueError(f"⚠️  SAFETY: Can only write to SWAP volumes. Path '{path}' is not on a SWAP volume")


def get_file_category(filename, file_size):
    """Determine the category folder for a file based on its extension and size."""
    if not filename:
        return 'Other'
    
    ext = os.path.splitext(filename)[1].lower()
    
    for category, config in FILE_CATEGORIES.items():
        if ext in config['extensions']:
            if config.get('has_size_subfolder') and file_size is not None:
                threshold = config.get('size_threshold', 0)
                if file_size < threshold:
                    return f"{category}/Small (< {threshold // 1024}KB)"
            return category
    
    return 'Other'


def decode_filename(filename):
    """Decode filename from email header."""
    if filename is None:
        return None
    
    decoded_parts = decode_header(filename)
    decoded_filename = ''
    
    for part, encoding in decoded_parts:
        if isinstance(part, bytes):
            decoded_filename += part.decode(encoding or 'utf-8', errors='ignore')
        else:
            decoded_filename += part
    
    return decoded_filename


def sanitize_filename(filename):
    """
    Remove or replace invalid characters in filename.
    NOTE: Only use for script-generated files, NOT existing files.
    """
    if not filename:
        return "unnamed_attachment"
    
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    filename = filename.strip('. ')
    
    return filename or "unnamed_attachment"


def extract_attachments_from_message(message, base_output_dir, message_index):
    """Extract all attachments from a single email message."""
    attachment_count = 0
    
    for part in message.walk():
        if part.get_content_maintype() == 'multipart':
            continue
        
        content_disposition = part.get('Content-Disposition', '')
        
        if 'attachment' in content_disposition or part.get_filename():
            filename = part.get_filename()
            
            if filename:
                filename = decode_filename(filename)
                filename = sanitize_filename(filename)
                
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        file_size = len(payload)
                        
                        category = get_file_category(filename, file_size)
                        category_dir = os.path.join(base_output_dir, category)
                        os.makedirs(category_dir, exist_ok=True)
                        
                        output_path = os.path.join(category_dir, filename)
                        base, ext = os.path.splitext(filename)
                        counter = 1
                        
                        while os.path.exists(output_path):
                            output_path = os.path.join(category_dir, f"{base}_{counter}{ext}")
                            counter += 1
                        
                        with open(output_path, 'wb') as f:
                            f.write(payload)
                        
                        rel_path = os.path.relpath(output_path, base_output_dir)
                        attachment_count += 1
                except Exception as e:
                    print(f"    Error extracting {filename}: {e}")
    
    return attachment_count


def extract_attachments_from_mbox(mbox_path, output_dir):
    """Extract all attachments from an MBOX file.

    Returns tuple: (total_attachments, first_date, last_date)
    """
    print(f"  Processing MBOX: {Path(mbox_path).name}")

    try:
        mbox = mailbox.mbox(mbox_path)
        total_messages = len(mbox)
        total_attachments = 0

        first_date = None
        last_date = None

        print(f"    Found {total_messages} messages")

        for idx, message in enumerate(mbox, 1):
            # Parse date header for the message
            try:
                date_hdr = message.get('Date')
                if date_hdr:
                    dt = parsedate_to_datetime(date_hdr)
                    if dt.tzinfo is not None:
                        dt = dt.astimezone(tz=None).replace(tzinfo=None)
                    if first_date is None or dt < first_date:
                        first_date = dt
                    if last_date is None or dt > last_date:
                        last_date = dt
            except Exception:
                # Ignore date parse errors for individual messages
                pass

            attachments = extract_attachments_from_message(message, output_dir, idx)
            total_attachments += attachments

            if idx % 100 == 0:
                print(f"    Processed {idx}/{total_messages} messages...")

        print(f"    Extracted {total_attachments} attachments")
        return total_attachments, first_date, last_date

    except Exception as e:
        print(f"    Error processing MBOX: {e}")
        return 0, None, None


def extract_tar_file(tar_path, extract_to):
    """
    Extract tar file (supports .tar, .tar.gz, .tgz).
    
    Returns:
        Path to extraction directory
    """
    print(f"\nExtracting: {tar_path}")
    
    extract_dir = Path(extract_to)
    extract_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        with tarfile.open(tar_path, 'r:*') as tar:
            # Get total members for progress
            members = tar.getmembers()
            total = len(members)
            
            print(f"  Extracting {total} files...")
            
            for idx, member in enumerate(members, 1):
                tar.extract(member, path=extract_dir)
                
                if idx % 100 == 0:
                    print(f"  Extracted {idx}/{total} files...")
            
            print(f"  Extraction complete: {extract_dir}")
            return extract_dir
            
    except Exception as e:
        print(f"  Error extracting tar: {e}")
        return None


def find_mbox_files(directory):
    """
    Recursively find all .mbox files in directory.
    
    Returns:
        List of Path objects for .mbox files
    """
    mbox_files = []
    
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.endswith('.mbox'):
                mbox_files.append(Path(root) / file)
    
    return mbox_files


def create_unique_folder_name(base_path, base_name):
    """
    Create a unique folder name by appending timestamp and counter if needed.
    
    Returns:
        Path object for unique folder
    """
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    folder_name = f"{base_name}_{timestamp}"
    folder_path = base_path / folder_name
    
    counter = 1
    while folder_path.exists():
        folder_name = f"{base_name}_{timestamp}_{counter}"
        folder_path = base_path / folder_name
        counter += 1
    
    return folder_path


def copy_to_swap_volume(source_dir, swap_volume, base_name):
    """
    Copy extracted attachments to SWAP volume's Mail folder with unique naming.
    
    Returns:
        Path to destination folder
    """
    mail_dir = swap_volume / 'Mail'
    mail_dir.mkdir(parents=True, exist_ok=True)
    
    # Verify we're writing to SWAP volume
    check_volume_safety(mail_dir)
    
    dest_folder = create_unique_folder_name(mail_dir, base_name)
    
    print(f"\nCopying to SWAP volume...")
    print(f"  Source: {source_dir}")
    print(f"  Destination: {dest_folder}")
    
    try:
        shutil.copytree(source_dir, dest_folder)
        print(f"  ✓ Copy complete")
        return dest_folder
    except Exception as e:
        print(f"  ✗ Error copying: {e}")
        return None


def copy_mbox_files_to_mail(mbox_entries, swap_volume, base_name):
    """
    Copy original .mbox files to SWAP volume's Mail folder under a unique root folder,
    then place each mbox into a subfolder named with its date range.

    `mbox_entries` is a list of tuples: (mbox_path, mbox_output_dir, first_date, last_date, attachments_count)

    Returns Path to root destination folder or None.
    """
    mail_dir = swap_volume / 'Mail'
    mail_dir.mkdir(parents=True, exist_ok=True)

    check_volume_safety(mail_dir)

    print(f"\nCopying original MBOX files to SWAP Mail by date range")
    created_files = []
    try:
        for entry in mbox_entries:
            mbox_path, _, first_date, last_date, _ = entry

            # Format date range as requested: "YYYY-MM-DD - YYYY-MM-DD"
            if first_date and last_date:
                date_range = f"{first_date.strftime('%Y-%m-%d')} - {last_date.strftime('%Y-%m-%d')}"
            else:
                date_range = "unknown_dates"

            # Target filename should be '<DATE RANGE>.mbox'
            filename_base = f"{date_range}"
            target_name = f"{filename_base}.mbox"
            dest_path = mail_dir / target_name

            # Handle duplicates with '-copy1', '-copy2' suffixes
            if dest_path.exists():
                counter = 1
                base, ext = os.path.splitext(target_name)
                while True:
                    candidate = mail_dir / f"{base}-copy{counter}{ext}"
                    if not candidate.exists():
                        dest_path = candidate
                        break
                    counter += 1

            print(f"  Copying {mbox_path} -> {dest_path}")
            shutil.copy2(mbox_path, dest_path)

            # Audit log entry
            try:
                if append_log:
                    size = dest_path.stat().st_size if dest_path.exists() else None
                    sha = compute_sha256(dest_path) if compute_sha256 and dest_path.exists() else None
                    entry = {
                        'timestamp': now_iso(),
                        'action': 'CREATE',
                        'path': str(dest_path),
                        'size': size,
                        'sha256': sha
                    }
                    append_log(str(AUDIT_LOG_FILE), entry)
            except Exception:
                pass

            created_files.append(str(dest_path))

        print("  ✓ MBOX copy complete")
        return created_files
    except Exception as e:
        print(f"  ✗ Error copying MBOX files: {e}")
        return None


def copy_attachments_to_sortme(source_dir, swap_volume, base_name, mbox_entries):
    """
    Copy attachments to SWAP volume under Mail/SORT ME/<base_name>/<mbox_date_range>/

    `mbox_entries` is a list of tuples: (mbox_path, mbox_output_dir, first_date, last_date, attachments_count)

    Returns Path to root SORT ME destination or None.
    """
    sortme_dir = swap_volume / 'SORT ME' / 'Google Takeout'
    sortme_dir.mkdir(parents=True, exist_ok=True)

    check_volume_safety(sortme_dir)

    # do not include base_name or timestamps here — folders will be date ranges

    print(f"\nCopying attachments to SORT ME under Google Takeout")
    created_folders = []
    try:
        for entry in mbox_entries:
            mbox_path, mbox_output_dir, first_date, last_date, _ = entry

            if first_date and last_date:
                # attachments use 'YYYY-MM-DD_to_YYYY-MM-DD' format per request
                date_range = f"{first_date.strftime('%Y-%m-%d')}_to_{last_date.strftime('%Y-%m-%d')}"
            else:
                date_range = "unknown_dates"

            # Target folder: /Volumes/SWAP*/SORT ME/Google Takeout/Mail attachments/<date_range>
            attachments_root = sortme_dir / 'Mail attachments'
            attachments_root.mkdir(parents=True, exist_ok=True)

            dest_folder = attachments_root / date_range

            # If folder exists, append -copyN
            if dest_folder.exists():
                counter = 1
                while True:
                    candidate = attachments_root / f"{date_range}-copy{counter}"
                    if not candidate.exists():
                        dest_folder = candidate
                        break
                    counter += 1

            dest_folder.mkdir(parents=True, exist_ok=True)

            print(f"  Copying attachments for {mbox_path.name} -> {dest_folder}")
            # copy contents of mbox_output_dir into dest_folder
            for item in os.listdir(mbox_output_dir):
                s = os.path.join(mbox_output_dir, item)
                d = os.path.join(dest_folder, item)
                if os.path.isdir(s):
                    shutil.copytree(s, d)
                    # log files inside copied dir
                    if append_log:
                        for root, _, files in os.walk(d):
                            for fn in files:
                                fp = Path(root) / fn
                                try:
                                    size = fp.stat().st_size
                                    sha = compute_sha256(fp) if compute_sha256 else None
                                    entry = {
                                        'timestamp': now_iso(),
                                        'action': 'CREATE',
                                        'path': str(fp),
                                        'size': size,
                                        'sha256': sha
                                    }
                                    append_log(str(AUDIT_LOG_FILE), entry)
                                except Exception:
                                    pass
                else:
                    shutil.copy2(s, d)
                    if append_log:
                        try:
                            fp = Path(d)
                            size = fp.stat().st_size
                            sha = compute_sha256(fp) if compute_sha256 else None
                            entry = {
                                'timestamp': now_iso(),
                                'action': 'CREATE',
                                'path': str(fp),
                                'size': size,
                                'sha256': sha
                            }
                            append_log(str(AUDIT_LOG_FILE), entry)
                        except Exception:
                            pass

            created_folders.append(str(dest_folder))

        print(f"  ✓ Attachments copy complete")
        return created_folders
    except Exception as e:
        print(f"  ✗ Error copying attachments: {e}")
        return None


def process_gmail_takeout(tar_path):
    """
    Main processing function for Gmail Takeout files.
    
            root_sortme = swap_volume / 'SORT ME' / 'Google Takeout'
            root_sortme.mkdir(parents=True, exist_ok=True)
    1. Check for SWAP volume
            check_volume_safety(root_sortme)
    3. Find MBOX files
            root_dest = create_unique_folder_name(root_sortme, base_name)
            root_dest.mkdir(parents=True, exist_ok=True)
    5. Copy to SWAP/Mail
    """
    print("Gmail Takeout Processor")
    print("=" * 70)
    
    # Step 0: Check for SWAP volume
    print("\n[Step 0] Checking for SWAP volume...")
    swap_volume = find_swap_volume()
    
    if swap_volume is None:
        print("✗ FAILED: No volume with name starting 'SWAP' found in /Volumes/")
        print("  Please connect a SWAP volume before running this script.")
        return False
    
    print(f"  ✓ Found SWAP volume: {swap_volume}")
    
    # Verify tar file exists
    tar_path = Path(tar_path)
    if not tar_path.exists():
        print(f"\n✗ FAILED: Tar file not found: {tar_path}")
        return False
    
    # Step 1: Extract tar file
    print("\n[Step 1] Extracting tar file...")
    temp_extract_dir = Path('temp_gmail_extract')
    extracted_dir = extract_tar_file(tar_path, temp_extract_dir)
    
    if extracted_dir is None:
        print("✗ FAILED: Could not extract tar file")
        return False
    
    # Step 2: Locate MBOX files
    print("\n[Step 2] Locating MBOX files...")
    mbox_files = find_mbox_files(extracted_dir)
    
    if not mbox_files:
        print("✗ No MBOX files found in extracted contents")
        return False
    
    print(f"  ✓ Found {len(mbox_files)} MBOX file(s):")
    for mbox in mbox_files:
        print(f"    - {mbox.relative_to(extracted_dir)}")
    
    # Step 3: Extract attachments from each MBOX
    print("\n[Step 3] Extracting attachments...")
    
    # Create temporary output directory
    temp_output_dir = Path('temp_gmail_attachments')
    temp_output_dir.mkdir(parents=True, exist_ok=True)
    
    total_attachments = 0
    
    mbox_entries = []
    for mbox_path in mbox_files:
        mbox_name = mbox_path.stem
        mbox_output_dir = temp_output_dir / mbox_name
        mbox_output_dir.mkdir(parents=True, exist_ok=True)

        attachments_count, first_date, last_date = extract_attachments_from_mbox(mbox_path, mbox_output_dir)
        total_attachments += attachments_count
        mbox_entries.append((mbox_path, mbox_output_dir, first_date, last_date, attachments_count))
    
    print(f"\n  ✓ Total attachments extracted: {total_attachments}")
    
    # Step 4: Copy to SWAP volume
    print("\n[Step 4] Copying to SWAP volume...")
    
    base_name = tar_path.stem.replace('.tar', '').replace('.tgz', '')

    # Step 4a: Copy original MBOX files into SWAP/Mail/<base_name>_mboxes_
    print("\n[Step 4a] Copying original MBOX files to SWAP/Mail...")
    mbox_copy_dest = copy_mbox_files_to_mail(mbox_entries, swap_volume, base_name)
    if mbox_copy_dest is None:
        print("✗ FAILED: Could not copy MBOX files to SWAP volume")
        return False

    # Step 4b: Copy attachments to SWAP/Mail/SORT ME/<base_name>_
    print("\n[Step 4b] Copying attachments to SWAP/Mail/SORT ME...")
    attachments_copy_dest = copy_attachments_to_sortme(temp_output_dir, swap_volume, base_name, mbox_entries)
    
    if attachments_copy_dest is None:
        print("✗ FAILED: Could not copy attachments to SWAP volume")
        return False
    
    # Cleanup temporary directories
    print("\n[Cleanup] Removing temporary files...")
    try:
        shutil.rmtree(temp_extract_dir)
        shutil.rmtree(temp_output_dir)
        print("  ✓ Cleanup complete")
    except Exception as e:
        print(f"  Warning: Could not remove temp directories: {e}")
    
    print("\n" + "=" * 70)
    print(f"✓ SUCCESS: Gmail Takeout processed")
    print(f"  Original MBOX files copied to: {mbox_copy_dest}")
    print(f"  Attachments copied to: {attachments_copy_dest}")
    print(f"  Total attachments: {total_attachments}")
    
    return True


def main():
    """Main entry point."""
    args = sys.argv[1:]

    # If no arguments provided, process all .tgz/.tar.gz/.tar files in cwd
    if not args:
        cwd = Path('.')
        candidates = [p for p in cwd.iterdir() if p.is_file() and (
            p.name.endswith('.tgz') or p.name.endswith('.tar.gz') or p.name.endswith('.tar')
        )]

        if not candidates:
            print("No .tgz/.tar.gz/.tar files found in current directory to process.")
            print("Usage: python3 process_gmail_takeout.py <gmail_takeout.tar>")
            sys.exit(1)

        overall_success = True
        for tar_path in sorted(candidates):
            print(f"\n==> Processing {tar_path} <==")
            success = process_gmail_takeout(tar_path)
            if not success:
                overall_success = False

        sys.exit(0 if overall_success else 1)

    # Process files provided as arguments
    overall_success = True
    for tar_file in args:
        success = process_gmail_takeout(tar_file)
        if not success:
            overall_success = False

    sys.exit(0 if overall_success else 1)


if __name__ == "__main__":
    main()
