"""F1 Manager 2024 (.sav) GVAS + zlib + Dual-SQLite container unpacker/repacker.

Binary format verified directly on F1 Manager 2024 v1.11.0 saves:
  [0 .. zpos-16)    : Unreal GVAS save header
  [zpos-16 .. zpos) : 4 x little-endian uint32:
                      (compressed_size, db1_size, db2_size, db3_size)
  [zpos .. EOF)     : zlib stream of (db1_bytes + db2_bytes + db3_bytes)
                      where db1 is the active SQLite3 database and db2/db3 are backup DBs.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import struct
import tempfile
import time
import zlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple


DEFAULT_SAVE_DIR = Path(os.environ.get("LOCALAPPDATA", "")) / "F1Manager24" / "Saved" / "SaveGames"


@dataclass
class SaveContainer:
    """In-memory unpacked representation of an F1 Manager 2024 .sav file."""

    path: Path
    gvas_header: bytes  # bytes [0 .. zpos-16)
    db1_bytes: bytes    # active SQLite3 database
    db2_bytes: bytes    # backup1 SQLite3 database (may be empty)
    db3_bytes: bytes    # backup2 SQLite3 database (may be empty)
    trailing_bytes: bytes
    mtime: float


def get_default_save_dir() -> Path:
    return DEFAULT_SAVE_DIR


def is_career_save(path: Path) -> bool:
    """Quick check whether a .sav file contains a compressed SQLite database."""
    if not path.is_file() or path.suffix.lower() != ".sav":
        return False
    name = path.name.lower()
    if name in ("player.sav", "customisation.sav", "settings.sav"):
        return False
    try:
        with open(path, "rb") as f:
            head = f.read(16384)
        if not head.startswith(b"GVAS"):
            return False
        # Career saves contain a zlib stream whose first bytes decompress to SQLite
        idx = 0
        while True:
            pos = head.find(b"\x78", idx)
            if pos == -1 or pos < 16:
                break
            if pos + 1 < len(head) and head[pos + 1] in (0x01, 0x5E, 0x9C, 0xDA):
                try:
                    dobj = zlib.decompressobj()
                    sample = dobj.decompress(head[pos:], 32)
                    if sample.startswith(b"SQLite format 3\x00"):
                        return True
                except Exception:
                    pass
            idx = pos + 1
        return False
    except OSError:
        return False


def _locate_sqlite_zlib_stream(raw: bytes) -> Tuple[int, bytes, bytes]:
    """Locate the zlib-compressed SQLite payload in a GVAS .sav buffer.

    Returns (zpos, decompressed_bytes, trailing_bytes).
    """
    if not raw.startswith(b"GVAS"):
        raise ValueError("不是有效的 F1 Manager 2024 存档文件（缺少 GVAS 文件头）。")

    idx = 16
    while True:
        pos = raw.find(b"\x78", idx)
        if pos == -1:
            break
        if pos + 1 < len(raw) and raw[pos + 1] in (0x01, 0x5E, 0x9C, 0xDA):
            try:
                dobj = zlib.decompressobj()
                probe = dobj.decompress(raw[pos:pos + 256], 32)
                if probe.startswith(b"SQLite format 3\x00"):
                    dobj_full = zlib.decompressobj()
                    dec = dobj_full.decompress(raw[pos:])
                    dec += dobj_full.flush()
                    return pos, dec, dobj_full.unused_data
            except Exception:
                pass
        idx = pos + 1

    raise ValueError("存档中未找到 SQLite 数据库载荷（该文件可能是设置或自定义外观存档，而非生涯存档）。")


def unpack_save(path: Path | str) -> SaveContainer:
    """Unpack an F1 Manager 2024 .sav file into its GVAS header and SQLite DB payloads."""
    p = Path(path)
    raw = p.read_bytes()
    mtime = p.stat().st_mtime
    zpos, dec, trailing = _locate_sqlite_zlib_stream(raw)

    if zpos < 16:
        raise ValueError("存档头部长度异常，无法读取大小字段。")

    comp_size, db1_size, db2_size, db3_size = struct.unpack_from("<IIII", raw, zpos - 16)
    expected_total = db1_size + db2_size + db3_size
    if expected_total == len(dec) and db1_size > 0:
        db1 = dec[:db1_size]
        db2 = dec[db1_size:db1_size + db2_size]
        db3 = dec[db1_size + db2_size:db1_size + db2_size + db3_size]
    else:
        # Fallback: split by SQLite headers if header layout differs slightly
        db1 = dec
        db2 = b""
        db3 = b""

    if not db1.startswith(b"SQLite format 3\x00"):
        raise ValueError("主数据库魔数校验失败。")

    return SaveContainer(
        path=p,
        gvas_header=raw[:zpos - 16],
        db1_bytes=db1,
        db2_bytes=db2,
        db3_bytes=db3,
        trailing_bytes=trailing,
        mtime=mtime,
    )


def pack_save(container: SaveContainer, new_db1_bytes: bytes) -> bytes:
    """Repack modified active SQLite DB back into a valid F1 Manager 2024 .sav binary."""
    if not new_db1_bytes.startswith(b"SQLite format 3\x00"):
        raise ValueError("待写入数据不是有效的 SQLite3 数据库。")

    payload = new_db1_bytes + container.db2_bytes + container.db3_bytes
    compressed = zlib.compress(payload, level=6)
    size_header = struct.pack(
        "<IIII",
        len(compressed),
        len(new_db1_bytes),
        len(container.db2_bytes),
        len(container.db3_bytes),
    )
    return container.gvas_header + size_header + compressed + container.trailing_bytes


def get_backup_dir(trainer_root: Path) -> Path:
    bdir = trainer_root / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    return bdir


def create_backup(save_path: Path, trainer_root: Path, tag: str = "") -> Path:
    """Create a timestamped backup before modifying any .sav file."""
    bdir = get_backup_dir(trainer_root)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = f"_{tag}" if tag else ""
    dest = bdir / f"{save_path.stem}_{ts}{suffix}.sav"
    # Avoid collision within the same second
    counter = 1
    while dest.exists():
        dest = bdir / f"{save_path.stem}_{ts}{suffix}_{counter}.sav"
        counter += 1
    shutil.copy2(save_path, dest)
    return dest


def list_backups(trainer_root: Path) -> List[dict]:
    bdir = get_backup_dir(trainer_root)
    items = []
    for f in sorted(bdir.glob("*.sav"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = f.stat()
        items.append({
            "name": f.name,
            "path": str(f),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "mtime_str": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return items


def atomic_write_bytes(dest: Path, data: bytes) -> None:
    """Write file atomically using a sibling temp file + os.replace to avoid corruption."""
    tmp_path = dest.with_suffix(dest.suffix + ".tmp")
    with open(tmp_path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, dest)


def scan_save_files(extra_dirs: Optional[List[Path]] = None) -> List[dict]:
    """Scan default F1 Manager 2024 save directory (and optional extra dirs) for career saves."""
    dirs: List[Path] = []
    if DEFAULT_SAVE_DIR.exists():
        dirs.append(DEFAULT_SAVE_DIR)
    if extra_dirs:
        for d in extra_dirs:
            if d.exists() and d not in dirs:
                dirs.append(d)

    seen = set()
    results = []
    for d in dirs:
        for f in d.glob("*.sav"):
            resolved = str(f.resolve())
            if resolved in seen:
                continue
            if not is_career_save(f):
                continue
            seen.add(resolved)
            st = f.stat()
            results.append({
                "name": f.name,
                "path": str(f),
                "size": st.st_size,
                "mtime": st.st_mtime,
                "mtime_str": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            })

    results.sort(key=lambda x: x["mtime"], reverse=True)
    return results


class SaveDatabaseSession:
    """Context-managed SQLite editing session backed by a temp DB file, repacked on save()."""

    def __init__(self, save_path: Path | str, trainer_root: Path):
        self.save_path = Path(save_path)
        self.trainer_root = trainer_root
        self.container: Optional[SaveContainer] = None
        self.temp_db_path: Optional[Path] = None
        self.conn: Optional[sqlite3.Connection] = None
        self.dirty: bool = False
        self.load()

    def load(self) -> None:
        self.close()
        self.container = unpack_save(self.save_path)
        fd, tmp = tempfile.mkstemp(prefix="f1m24_db_", suffix=".sqlite")
        os.close(fd)
        self.temp_db_path = Path(tmp)
        self.temp_db_path.write_bytes(self.container.db1_bytes)
        self.conn = sqlite3.connect(str(self.temp_db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = OFF")
        self.dirty = False

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None
        if self.temp_db_path is not None and self.temp_db_path.exists():
            try:
                self.temp_db_path.unlink()
            except Exception:
                pass
            self.temp_db_path = None

    def commit_to_save(self, backup: bool = True, tag: str = "") -> dict:
        """Flush SQLite changes, backup original .sav, and atomically write repacked .sav."""
        if self.conn is None or self.container is None or self.temp_db_path is None:
            raise RuntimeError("尚未加载存档。")

        self.conn.commit()
        # Flush WAL / journal cleanly by reopening or checkpointing
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.conn.close()
        self.conn = None

        try:
            new_db_bytes = self.temp_db_path.read_bytes()
            backup_path = None
            if backup and self.save_path.exists():
                backup_path = create_backup(self.save_path, self.trainer_root, tag=tag)

            packed = pack_save(self.container, new_db_bytes)
            atomic_write_bytes(self.save_path, packed)
            self.container.db1_bytes = new_db_bytes
            self.container.mtime = self.save_path.stat().st_mtime
            self.dirty = False
            return {
                "saved_path": str(self.save_path),
                "backup_path": str(backup_path) if backup_path else None,
                "new_size": len(packed),
                "mtime": self.container.mtime,
            }
        finally:
            self.conn = sqlite3.connect(str(self.temp_db_path), check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = OFF")

    def has_external_update(self) -> bool:
        """Check whether the underlying .sav file on disk changed externally (e.g. game saved)."""
        if self.container is None or not self.save_path.exists():
            return False
        try:
            return self.save_path.stat().st_mtime > self.container.mtime + 0.05
        except OSError:
            return False
