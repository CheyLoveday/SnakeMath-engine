# Recover a governed journal

Keep snapshots and SHA-256 receipts on storage that survives loss of the working directory. A snapshot is recovery material for a local allocation. It can contain unreviewed returns and may contain private source or evidence. A research packet serves a different purpose. Its checkpoint freezes the selected evidence for an independent replay.

## Snapshot and verify

From the directory holding the original `Mathfile.yaml`, after the first journal event is recorded, run:

```sh
snakemath --authority ./authority journal snapshot ./round-1.zip > round-1.receipt.json
snapshot_sha256=$(python -c 'import json; print(json.load(open("round-1.receipt.json"))["snapshot_sha256"])')
snakemath journal verify ./round-1.zip --sha256 "$snapshot_sha256"
```

Keep the receipt independently of the archive. The manifest binds the campaign, allocation, journal database, checkpoint and active revisions. It also binds the exact Mathfile and declared input bytes and lists the retained returns and their artifact digests. Verification compares those input bytes with your selected campaign, checks the database, and replays its events. Verify can run without the original authority directory. The original campaign files and a separately selected admission policy are still needed to assess or independently verify a research packet.

If the project files were lost, compare the full archive SHA-256 with the retained receipt first. Recover the expected project files from the archive's `inputs/` directory into a fresh project directory, keeping their paths relative to the Mathfile. Then run `journal verify` against that Mathfile before restoring the allocation.

## Restore and resume

Stop other writers before recovering a lost allocation. Preserve surviving files, including SQLite sidecars, before making changes. If the journal database is missing, restore it at the canonical path named by the original Mathfile:

```sh
snakemath --authority ./authority journal restore ./round-1.zip --sha256 "$snapshot_sha256"
snakemath --authority ./authority journal recover
```

Restore creates the missing database atomically. Repeating an identical restore succeeds while it still selects those exact bytes. An existing database with different bytes, an allocation with SQLite sidecars, a foreign allocation path or a foreign campaign fails verification or restore. Recreating the original directory requires the same canonical path. Authority relocation has no recovery command.

Use `outstanding_attempts[].identity` from `journal recover` as the `attempt`
in each subsequent return or event:

| Interruption | Continue from |
| --- | --- |
| After reservation, without a retained return | `AWAIT_ORIGINAL_RETURN`. Find the original attempt's output or establish its outcome before deciding whether a retry is safe. |
| After computation, with output available | Supply that attempt's return with `journal recover --submission RETURN.json`. Use the same card and attempt identity. |
| After return retention | `AWAIT_INDEPENDENT_REVIEW`. Review the existing canonical return bytes. |
| During review | Inspect the recovered state, then finish the existing attempt through the normal review path. Re-ingesting the exact terminal event is idempotent. |
| During packet export | Verify the published file against the selected checkpoint, or repeat the export if the destination is absent. |

`journal recover` adds no events unless you supply returns. Recovery can resolve an interrupted SQLite transaction. You can repeat `--submission` to retain multiple returns together. If one fails validation, the batch appends no events. Submissions require existing reservations and preserve each attempt and return identity. The command performs no computation or review, so recovered returns still need independent review and explicit admission. A later joint packet can preserve every attempt and return from the common journal.

## Durability boundary

Snapshot reads a committed SQLite view through `Connection.backup`, including committed pages in a live WAL, then validates and publishes the resulting standalone database and its replay in one ZIP. Snapshot and restore flush the staging file and destination directory on the supported local POSIX filesystem. A lock conflict can time out without publishing a snapshot. The archived record represents one committed state and excludes later writes and any return files that were never retained. Back up available external output and the separately selected admission policy as well.

The implementation follows the CPython 3.12 and SQLite documentation reviewed on 5 December 2026. The local checks used SQLite 3.45.1 and exercised a committed WAL with a concurrent uncommitted writer, rollback after a killed process, semantic replay and exclusive publication. Power-loss durability depends on the storage and filesystem honoring sync operations. [Python backup API](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.backup) · [SQLite Online Backup API](https://www.sqlite.org/backup.html) · [SQLite backup locking](https://www.sqlite.org/c3ref/backup_finish.html) · [SQLite integrity check](https://www.sqlite.org/pragma.html#pragma_integrity_check) · [Python file synchronization](https://docs.python.org/3.12/library/os.html#os.fsync)
