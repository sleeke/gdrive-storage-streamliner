#!/usr/bin/env python3
"""
Audit log utility for GDrive Storage Streamliner

Features:
- One-shot scan: compares current filesystem state to saved state and logs CREATE/MODIFY/DELETE/MOVE events
- Watch mode: poll a directory periodically and append events to a JSONL log
- Report mode: query the JSONL log by date, action, or glob pattern

Usage examples:
  # One-shot compare and append events to audit_log.jsonl
  python3 audit_log.py --scan /Volumes/SWAP-1/Mail --log-file audit_log.jsonl

  # Watch a directory (poll every 30s)
  python3 audit_log.py --watch /Volumes/SWAP-1/Mail --interval 30

  # Report events since 2024-02-01
  python3 audit_log.py --report --log-file audit_log.jsonl --since 2024-02-01

Notes:
- Uses SHA256 checksums to detect moved files (DELETE + CREATE with same checksum => MOVE)
- Stores state in a JSON file (default: .audit_state.json) and appends events to a JSONL log (default: audit_log.jsonl)
"""

import argparse
import json
import os
import time
import hashlib
from pathlib import Path
from datetime import datetime, timezone
import fnmatch

CHUNK_SIZE = 1 << 20


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat()


def compute_sha256(path):
    h = hashlib.sha256()
    try:
        with open(path, 'rb') as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def build_index(root, ignore_files=None):
    root = Path(root)
    ignore_files = set(ignore_files or [])
    index = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames:
            p = Path(dirpath) / name
            rel = str(p.relative_to(root))
            if rel in ignore_files:
                continue
            try:
                stat = p.stat()
                index[rel] = {
                    'size': stat.st_size,
                    'mtime': stat.st_mtime,
                    'sha256': None  # lazy compute
                }
            except Exception:
                continue
    return index


def compute_missing_checksums(root, index, require_sha=False):
    root = Path(root)
    for rel, meta in index.items():
        if meta.get('sha256') is None:
            p = root / rel
            sha = compute_sha256(p)
            meta['sha256'] = sha
        if require_sha and meta.get('sha256') is None:
            # if we could not compute, leave it anyway
            pass
    return index


def load_state(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(path, root, index):
    # save full paths relative to root
    payload = {
        'root': str(root),
        'generated': now_iso(),
        'files': index
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f)


def append_log(log_file, entry):
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


def diff_indices(prev, curr):
    # prev and curr are dicts keyed by relpath -> {size, mtime, sha256}
    events = []

    prev_keys = set(prev.keys())
    curr_keys = set(curr.keys())

    created = curr_keys - prev_keys
    deleted = prev_keys - curr_keys
    maybe_same = prev_keys & curr_keys

    for rel in created:
        events.append(('CREATE', rel))
    for rel in deleted:
        events.append(('DELETE', rel))
    for rel in maybe_same:
        pmeta = prev[rel]
        cmeta = curr[rel]
        if pmeta.get('size') != cmeta.get('size') or int(pmeta.get('mtime',0)) != int(cmeta.get('mtime',0)):
            events.append(('MODIFY', rel))
    return events


def detect_moves(prev, curr):
    # Build map sha->paths for prev and curr
    prev_sha = {}
    curr_sha = {}
    for path, meta in prev.items():
        sha = meta.get('sha256')
        if sha:
            prev_sha.setdefault(sha, []).append(path)
    for path, meta in curr.items():
        sha = meta.get('sha256')
        if sha:
            curr_sha.setdefault(sha, []).append(path)

    moves = []
    for sha, prev_paths in prev_sha.items():
        if sha in curr_sha:
            for pp in prev_paths:
                for cp in curr_sha[sha]:
                    if pp != cp:
                        moves.append((pp, cp, sha))
    return moves


def scan_and_log(root, state_file, log_file, compute_checksums=False):
    root = Path(root)
    state_path = Path(state_file)

    prev_payload = load_state(state_path) if state_path.exists() else None
    prev_index = {}
    prev_root = None
    if prev_payload:
        prev_root = prev_payload.get('root')
        prev_index = prev_payload.get('files', {})

    ignore = [os.path.basename(state_file), os.path.basename(log_file)]
    curr_index = build_index(root, ignore_files=ignore)

    # compute checksums if requested to improve move detection
    if compute_checksums:
        curr_index = compute_missing_checksums(root, curr_index, require_sha=True)
        if prev_index:
            prev_index = compute_missing_checksums(prev_root or root, prev_index, require_sha=True)

    events = diff_indices(prev_index, curr_index)

    # Basic events: CREATE/DELETE/MODIFY
    for action, rel in events:
        path = str(root / rel)
        entry = {
            'timestamp': now_iso(),
            'action': action,
            'path': path,
            'size': curr_index.get(rel, {}).get('size') if action != 'DELETE' else prev_index.get(rel, {}).get('size'),
            'sha256': curr_index.get(rel, {}).get('sha256') if action != 'DELETE' else prev_index.get(rel, {}).get('sha256')
        }
        append_log(log_file, entry)

    # detect moves
    if compute_checksums and prev_index and curr_index:
        moves = detect_moves(prev_index, curr_index)
        for src, dst, sha in moves:
            entry = {
                'timestamp': now_iso(),
                'action': 'MOVE',
                'src': str(root / src),
                'dst': str(root / dst),
                'sha256': sha
            }
            append_log(log_file, entry)

    # save new state
    save_state(state_file, root, curr_index)
    return True


def watch(root, state_file, log_file, interval, compute_checksums):
    print(f"Watching {root} every {interval}s. Logs -> {log_file}")
    try:
        while True:
            scan_and_log(root, state_file, log_file, compute_checksums=compute_checksums)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("Stopped watching")


def parse_date(s):
    try:
        return datetime.fromisoformat(s)
    except Exception:
        try:
            return datetime.strptime(s, '%Y-%m-%d')
        except Exception:
            return None


def report(log_file, since=None, until=None, action=None, pattern=None):
    since_dt = parse_date(since) if since else None
    until_dt = parse_date(until) if until else None

    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                obj = json.loads(line)
            except Exception:
                continue
            ts = parse_date(obj.get('timestamp'))
            if since_dt and ts and ts < since_dt:
                continue
            if until_dt and ts and ts > until_dt:
                continue
            if action and obj.get('action') != action:
                continue
            if pattern:
                matched = False
                for key in ('path','src','dst'):
                    val = obj.get(key)
                    if val and fnmatch.fnmatch(val, pattern):
                        matched = True
                        break
                if not matched:
                    continue
            print(json.dumps(obj, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description='Audit log utility (scan/watch/report)')
    p.add_argument('--scan', help='One-shot scan directory', metavar='DIR')
    p.add_argument('--watch', help='Watch directory (poll)', metavar='DIR')
    p.add_argument('--interval', type=int, default=30, help='Poll interval in seconds')
    p.add_argument('--log-file', default='audit_log.jsonl', help='JSONL log file')
    p.add_argument('--state-file', default='.audit_state.json', help='State file path')
    p.add_argument('--report', action='store_true', help='Report from log file')
    p.add_argument('--since', help='Report since date (YYYY-MM-DD or ISO)')
    p.add_argument('--until', help='Report until date (YYYY-MM-DD or ISO)')
    p.add_argument('--action', help='Filter by action (CREATE, MODIFY, DELETE, MOVE)')
    p.add_argument('--pattern', help='Glob pattern to filter paths')
    p.add_argument('--checksums', action='store_true', help='Compute SHA256 checksums to improve move detection')

    args = p.parse_args()

    if args.report:
        report(args.log_file, since=args.since, until=args.until, action=args.action, pattern=args.pattern)
        return

    if args.watch:
        watch(args.watch, args.state_file, args.log_file, args.interval, compute_checksums=args.checksums)
        return

    if args.scan:
        scan_and_log(args.scan, args.state_file, args.log_file, compute_checksums=args.checksums)
        print('Scan complete')
        return

    p.print_help()


if __name__ == '__main__':
    main()
