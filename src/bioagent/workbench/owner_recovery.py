"""Explicit local operator recovery for one chat; never called by HTTP requests."""

import argparse
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4


def recover_owner(
    database: Path,
    target: UUID,
    source: UUID,
    backup_dir: Path,
    confirm: Callable[[str], str],
) -> Path:
    if target == source:
        raise ValueError("RECOVERY_SAME_CONVERSATION")
    # mode=rw prevents a typo from creating an empty user database.
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True, isolation_level=None)
    try:
        rows = dict(
            db.execute(
                "SELECT conversation_id, owner_token_sha256 FROM conversation_owners "
                "WHERE conversation_id IN (?, ?)",
                (str(target), str(source)),
            )
        )
        if len(rows) != 2:
            raise ValueError("RECOVERY_OWNER_NOT_FOUND")
        if rows[str(target)] == rows[str(source)]:
            raise ValueError("RECOVERY_ALREADY_AUTHORIZED")
        answer = confirm(
            f"Confirm you verified source chat {source} in the current browser. "
            f"To authorize access to ONLY target chat {target}, type its full UUID: "
        )
        if answer.strip() != str(target):
            raise ValueError("RECOVERY_NOT_CONFIRMED")
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        backup = backup_dir / f"workbench-before-owner-recovery-{stamp}-{uuid4().hex}.sqlite"
        # Back up the complete SQLite state (including WAL), never raw-copy an open DB.
        with backup.open("xb"):
            pass
        with sqlite3.connect(backup) as destination:
            db.backup(destination)
        db.execute("BEGIN IMMEDIATE")
        try:
            changed = db.execute(
                "UPDATE conversation_owners SET owner_token_sha256=? "
                "WHERE conversation_id=? AND owner_token_sha256=? AND EXISTS ("
                "SELECT 1 FROM conversation_owners "
                "WHERE conversation_id=? AND owner_token_sha256=?)",
                (rows[str(source)], str(target), rows[str(target)], str(source), rows[str(source)]),
            ).rowcount
            if changed != 1:
                raise ValueError("RECOVERY_STATE_CHANGED")
            db.commit()
        except BaseException:
            db.rollback()
            raise
        return backup
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--target", type=UUID, required=True)
    parser.add_argument("--source", type=UUID, required=True)
    parser.add_argument("--backup-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        backup = recover_owner(args.database, args.target, args.source, args.backup_dir, input)
    except (ValueError, sqlite3.Error, OSError, EOFError):
        # Do not print DB exception text, tokens, or hashes.
        parser.exit(1, "Recovery refused or failed; no ownership update was committed.\n")
    print(f"Recovered one chat. SQLite backup: {backup}")


if __name__ == "__main__":
    main()
