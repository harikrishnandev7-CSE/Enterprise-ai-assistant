"""
server/scripts/backup_restore.py
--------------------------------
Controlled backup and restore utility for Enterprise AI Assistant persistent data:
  - chroma/
  - uploads/
  - processed/
  - analytics.json
  - customer_config.json
  - users.json

Read-only during backup (never mutates source data).
"""

import argparse
import shutil
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def create_backup(data_dir: Path, dest_root: Path) -> Path:
    if not data_dir.exists():
        raise FileNotFoundError(f"Source data directory not found: {data_dir}")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    snapshot_dir = dest_root / f"backup-{ts}"
    shutil.copytree(data_dir, snapshot_dir)
    return snapshot_dir


def restore_backup(snapshot_dir: Path, target_data_dir: Path) -> None:
    if not snapshot_dir.exists():
        raise FileNotFoundError(f"Backup snapshot not found: {snapshot_dir}")
    if target_data_dir.exists():
        shutil.rmtree(target_data_dir)
    shutil.copytree(snapshot_dir, target_data_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backup and restore Enterprise AI Assistant data.")
    sub = parser.add_subparsers(dest="command", required=True)

    b_cmd = sub.add_parser("backup", help="Create a timestamped snapshot")
    b_cmd.add_argument("--src", type=Path, default=DEFAULT_DATA_DIR)
    b_cmd.add_argument("--dest", type=Path, required=True)

    r_cmd = sub.add_parser("restore", help="Restore snapshot into target directory")
    r_cmd.add_argument("--src", type=Path, required=True)
    r_cmd.add_argument("--target", type=Path, required=True)

    args = parser.parse_args()
    if args.command == "backup":
        out = create_backup(args.src, args.dest)
        print(f"Backup created: {out}")
    elif args.command == "restore":
        restore_backup(args.src, args.target)
        print(f"Restored to: {args.target}")
