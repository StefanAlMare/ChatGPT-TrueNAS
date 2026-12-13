#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import os
ROOT = Path(os.environ["CHATGPT_LIVE_ROOT"])
if not ROOT.is_absolute() or ROOT.name != "ChatGPT-Live" or ROOT.is_symlink():
    raise ValueError("An absolute managed ChatGPT-Live root is required")
TTL = timedelta(days=7)
BATCH_RE = re.compile(r"^(\d{8}T\d{6}Z)-")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CATEGORIES = {
    "Poze",
    "Documente",
    "Loguri",
    "Arhive",
    "Video",
    "Audio",
    "Diverse",
}


@dataclass(frozen=True)
class ExpiredBatch:
    path: Path
    created_at: datetime
    expires_at: datetime


def parse_batch_time(name: str) -> datetime | None:
    match = BATCH_RE.match(name)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def discover_expired(now: datetime) -> list[ExpiredBatch]:
    if not ROOT.is_dir():
        raise RuntimeError(f"ROOT_MISSING={ROOT}")

    expired: list[ExpiredBatch] = []
    for category in sorted(CATEGORIES):
        category_dir = ROOT / category
        if not category_dir.is_dir() or category_dir.is_symlink():
            continue

        for date_dir in sorted(category_dir.iterdir()):
            if not date_dir.is_dir() or date_dir.is_symlink() or not DATE_RE.match(date_dir.name):
                continue

            for batch_dir in sorted(date_dir.iterdir()):
                if not batch_dir.is_dir() or batch_dir.is_symlink():
                    continue
                created = parse_batch_time(batch_dir.name)
                if created is None:
                    continue
                expires = created + TTL
                if now >= expires:
                    expired.append(ExpiredBatch(batch_dir, created, expires))

    return expired


def remove_batch(batch: ExpiredBatch) -> None:
    resolved_root = ROOT.resolve()
    resolved = batch.path.resolve()
    if resolved_root not in resolved.parents:
        raise RuntimeError(f"SAFETY_REFUSE_OUTSIDE_ROOT={resolved}")
    if batch.path.is_symlink():
        raise RuntimeError(f"SAFETY_REFUSE_SYMLINK={batch.path}")

    shutil.rmtree(batch.path)
    print(
        "TTL_DELETE=PASS "
        f"PATH={batch.path} "
        f"CREATED_UTC={batch.created_at.isoformat()} "
        f"EXPIRED_UTC={batch.expires_at.isoformat()}"
    )

    date_dir = batch.path.parent
    try:
        if date_dir.is_dir() and not any(date_dir.iterdir()):
            date_dir.rmdir()
            print(f"TTL_EMPTY_DATE_DIR_REMOVED={date_dir}")
    except OSError:
        pass


def trigger_cloud_sync(task_id: int) -> None:
    cmd = [
        "/usr/bin/midclt",
        "call",
        "cloudsync.sync",
        str(task_id),
        json.dumps({"dry_run": False}),
    ]
    proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = proc.stdout.strip().replace("\n", " | ")
    if proc.returncode == 0:
        print(f"GOOGLE_DRIVE_SYNC_TRIGGER=PASS TASK_ID={task_id} OUTPUT={output}")
    else:
        print(
            f"GOOGLE_DRIVE_SYNC_TRIGGER=FAIL TASK_ID={task_id} "
            f"EXIT={proc.returncode} OUTPUT={output}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Expire ChatGPT-Live batch directories after 7 days.")
    parser.add_argument("--apply", action="store_true", help="Actually delete expired batches. Default is dry-run.")
    parser.add_argument("--cloudsync-id", type=int, default=None, help="TrueNAS Cloud Sync task ID to trigger after deletions.")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    print(f"TTL_ROOT={ROOT}")
    print(f"TTL_SECONDS={int(TTL.total_seconds())}")
    print(f"NOW_UTC={now.isoformat()}")
    print(f"MODE={'APPLY' if args.apply else 'DRY_RUN'}")

    expired = discover_expired(now)
    print(f"EXPIRED_BATCHES={len(expired)}")

    if not args.apply:
        for batch in expired:
            print(
                "TTL_WOULD_DELETE "
                f"PATH={batch.path} "
                f"CREATED_UTC={batch.created_at.isoformat()} "
                f"EXPIRED_UTC={batch.expires_at.isoformat()}"
            )
        print("TTL_RETENTION_DRY_RUN=PASS")
        return 0

    deleted = 0
    for batch in expired:
        remove_batch(batch)
        deleted += 1

    print(f"TTL_DELETED_BATCHES={deleted}")
    print("TTL_RETENTION_APPLY=PASS")

    if deleted and args.cloudsync_id is not None:
        trigger_cloud_sync(args.cloudsync_id)
    elif deleted:
        print("GOOGLE_DRIVE_SYNC_TRIGGER=SKIPPED_NO_TASK_ID")
    else:
        print("GOOGLE_DRIVE_SYNC_TRIGGER=NOT_NEEDED")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
