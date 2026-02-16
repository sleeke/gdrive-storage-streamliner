#!/usr/bin/env python3
"""
MBOX Attachment Extractor

This script extracts all attachments from MBOX files in the current directory.
Attachments are organized by type into: extracted/[mbox_filename]/[category]/[attachments]

Categories include:
- Images (with subfolder for small images < 1KB)
- Documents (PDF, Word, text files, etc.)
- Spreadsheets, Presentations, Videos, Audio, Archives, Code, Executables
- Other (for uncategorized files)
"""

import mailbox
import os
import email
from email.header import decode_header
import sys
from pathlib import Path
import hashlib
from datetime import datetime
try:
    from audit_log import append_log, compute_sha256, now_iso
    AUDIT_LOG_FILE = Path('audit_log.jsonl')
except Exception:
    append_log = None
    compute_sha256 = None
    now_iso = lambda: datetime.now().isoformat()
    AUDIT_LOG_FILE = None


# File type categories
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


def get_file_category(filename, file_size):
    """Determine the category folder for a file based on its extension and size."""
    if not filename:
        return 'Other'
    
    # Get file extension
    ext = os.path.splitext(filename)[1].lower()
    
    # Find matching category
    for category, config in FILE_CATEGORIES.items():
        if ext in config['extensions']:
            # Check if this category has size-based subfolders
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
    
    # Decode if it's encoded
    decoded_parts = decode_header(filename)
    decoded_filename = ''
    
    for part, encoding in decoded_parts:
        if isinstance(part, bytes):
            decoded_filename += part.decode(encoding or 'utf-8', errors='ignore')
        else:
            decoded_filename += part
    
    return decoded_filename


def sanitize_filename(filename):
    """Remove or replace invalid characters in filename."""
    if not filename:
        return "unnamed_attachment"
    
    # Replace problematic characters
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    # Remove leading/trailing spaces and dots
    filename = filename.strip('. ')
    
    return filename or "unnamed_attachment"


def extract_attachments_from_message(message, base_output_dir, message_index):
    """Extract all attachments from a single email message."""
    attachment_count = 0
    
    for part in message.walk():
        # Skip multipart containers
        if part.get_content_maintype() == 'multipart':
            continue
        
        # Check if this part is an attachment
        content_disposition = part.get('Content-Disposition', '')
        
        if 'attachment' in content_disposition or part.get_filename():
            filename = part.get_filename()
            
            if filename:
                # Decode and sanitize filename
                filename = decode_filename(filename)
                filename = sanitize_filename(filename)
                
                # Extract and determine category
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        file_size = len(payload)
                        
                        # Determine category and create folder structure
                        category = get_file_category(filename, file_size)
                        category_dir = os.path.join(base_output_dir, category)
                        os.makedirs(category_dir, exist_ok=True)
                        
                        # Create unique filename if file already exists
                        output_path = os.path.join(category_dir, filename)
                        base, ext = os.path.splitext(filename)
                        counter = 1
                        
                        while os.path.exists(output_path):
                            output_path = os.path.join(category_dir, f"{base}_{counter}{ext}")
                            counter += 1
                        
                        # Save attachment
                        with open(output_path, 'wb') as f:
                            f.write(payload)

                        # Show relative path from base output dir
                        rel_path = os.path.relpath(output_path, base_output_dir)
                        print(f"  Extracted: {rel_path}")
                        attachment_count += 1

                        # Audit log the new file
                        try:
                            if append_log:
                                size = os.path.getsize(output_path)
                                sha = compute_sha256(output_path) if compute_sha256 else None
                                entry = {
                                    'timestamp': now_iso(),
                                    'action': 'CREATE',
                                    'path': str(Path(output_path).resolve()),
                                    'size': size,
                                    'sha256': sha
                                }
                                append_log(str(AUDIT_LOG_FILE), entry)
                        except Exception:
                            pass
                except Exception as e:
                    print(f"  Error extracting {filename}: {e}")
    
    return attachment_count


def extract_attachments_from_mbox(mbox_path):
    """Extract all attachments from an MBOX file."""
    print(f"\nProcessing: {mbox_path}")
    
    # Create output directory
    mbox_name = Path(mbox_path).stem
    output_dir = os.path.join('extracted', mbox_name)
    os.makedirs(output_dir, exist_ok=True)
    
    try:
        # Open the MBOX file
        mbox = mailbox.mbox(mbox_path)
        
        total_messages = len(mbox)
        total_attachments = 0
        
        print(f"Found {total_messages} messages")
        
        # Process each message
        for idx, message in enumerate(mbox, 1):
            attachments = extract_attachments_from_message(message, output_dir, idx)
            total_attachments += attachments
            
            # Progress indicator
            if idx % 100 == 0:
                print(f"  Processed {idx}/{total_messages} messages...")
        
        print(f"Completed: {total_attachments} attachments extracted to '{output_dir}'")
        return total_attachments
        
    except Exception as e:
        print(f"Error processing {mbox_path}: {e}")
        return 0


def main():
    """Main function to find and process all MBOX files."""
    print("MBOX Attachment Extractor")
    print("=" * 50)
    
    # Find all .mbox files in current directory
    mbox_files = [f for f in os.listdir('.') if f.endswith('.mbox')]
    
    if not mbox_files:
        print("No .mbox files found in current directory")
        return
    
    print(f"Found {len(mbox_files)} MBOX file(s)")
    
    total_attachments = 0
    
    # Process each MBOX file
    for mbox_file in mbox_files:
        attachments = extract_attachments_from_mbox(mbox_file)
        total_attachments += attachments
    
    print("\n" + "=" * 50)
    print(f"Total attachments extracted: {total_attachments}")
    print(f"Attachments saved in 'extracted' directory")


if __name__ == "__main__":
    main()
