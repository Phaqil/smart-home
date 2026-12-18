#!/usr/bin/env python3
"""Обновляет app-initramfs.cpio.gz текущим кодом проекта.

Берёт готовый образ гостевой системы (Python 3.13 aarch64, FastAPI, Uvicorn,
pytest, модули usb-сети для QEMU), заменяет в нём /init на guest-init.sh и
целиком перекладывает /root/proj из этой папки: app, data/devices.json,
data/scenarios.json, tests, requirements.txt, run.py.

Запуск (из любой папки):

    python emulator/update-initramfs.py

Результат пишется туда же, откуда взят образ (атомарно). Других инструментов,
кроме Python 3, не нужно — скрипт работает и на Windows, и на Linux.
"""

from __future__ import annotations

import argparse
import gzip
import os
import stat
import sys
from pathlib import Path

EMULATOR_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EMULATOR_DIR.parent
DEFAULT_IMAGE = EMULATOR_DIR / "app-initramfs.cpio.gz"
DEFAULT_INIT = EMULATOR_DIR / "guest-init.sh"

PROJECT_ITEMS = ("app", "tests", "data/devices.json", "data/scenarios.json", "requirements.txt", "run.py")
SKIP_NAMES = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".tmp"}
GUEST_PREFIX = "root/proj"

CPIO_MAGIC = b"070701"
HEADER_SIZE = 110


def pad4(length: int) -> int:
    return (length + 3) & ~3


def parse_cpio(data: bytes) -> list[dict]:
    entries: list[dict] = []
    pos = 0
    while True:
        if data[pos:pos + 6] != CPIO_MAGIC:
            raise ValueError(f"Это не newc cpio: неверная сигнатура на смещении {pos}")
        header = data[pos:pos + HEADER_SIZE]
        fields = [int(header[6 + i * 8:6 + (i + 1) * 8], 16) for i in range(13)]
        (
            _ino,
            mode,
            uid,
            gid,
            nlink,
            mtime,
            filesize,
            devmajor,
            devminor,
            rdevmajor,
            rdevminor,
            namesize,
            _check,
        ) = fields
        pos += HEADER_SIZE
        name = data[pos:pos + namesize - 1].decode("utf-8")
        pos += namesize
        pos = (pos + 3) & ~3
        content = data[pos:pos + filesize]
        pos += filesize
        pos = (pos + 3) & ~3
        entries.append(
            {
                "name": name,
                "mode": mode,
                "uid": uid,
                "gid": gid,
                "nlink": nlink,
                "mtime": mtime,
                "devmajor": devmajor,
                "devminor": devminor,
                "rdevmajor": rdevmajor,
                "rdevminor": rdevminor,
                "content": content,
            }
        )
        if name == "TRAILER!!!":
            return entries


def make_entry(name: str, mode: int, content: bytes = b"", mtime: int = 0) -> dict:
    is_dir = stat.S_ISDIR(mode)
    is_link = stat.S_ISLNK(mode)
    return {
        "name": name,
        "mode": mode,
        "uid": 0,
        "gid": 0,
        "nlink": 2 if is_dir else 1,
        "mtime": mtime,
        "devmajor": 0,
        "devminor": 0,
        "rdevmajor": 0,
        "rdevminor": 0,
        "content": content,
    }


def build_cpio(entries: list[dict]) -> bytes:
    chunks: list[bytes] = []
    for ino, entry in enumerate(entries, start=1):
        name = entry["name"].encode("utf-8") + b"\0"
        content = entry["content"]
        header = (
            CPIO_MAGIC
            + b"%08X" % ino
            + b"%08X" % entry["mode"]
            + b"%08X" % entry["uid"]
            + b"%08X" % entry["gid"]
            + b"%08X" % entry["nlink"]
            + b"%08X" % entry["mtime"]
            + b"%08X" % len(content)
            + b"%08X" % entry["devmajor"]
            + b"%08X" % entry["devminor"]
            + b"%08X" % entry["rdevmajor"]
            + b"%08X" % entry["rdevminor"]
            + b"%08X" % len(name)
            + b"%08X" % 0
        )
        chunks.append(header)
        chunks.append(name)
        chunks.append(b"\0" * (pad4(HEADER_SIZE + len(name)) - HEADER_SIZE - len(name)))
        chunks.append(content)
        chunks.append(b"\0" * (pad4(len(content)) - len(content)))
    return b"".join(chunks)


def collect_project_entries(project_root: Path) -> list[dict]:
    """Файлы и папки /root/proj из текущего проекта."""
    entries: dict[str, dict] = {}

    def add_dir(rel: str) -> None:
        if rel and rel not in entries:
            entries[rel] = make_entry(rel, stat.S_IFDIR | 0o755)

    def add_file(rel: str, source: Path) -> None:
        parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if parent:
            add_dir(parent)
        entries[rel] = make_entry(rel, stat.S_IFREG | 0o644, source.read_bytes())

    for item in PROJECT_ITEMS:
        source = project_root / item
        if not source.exists():
            raise FileNotFoundError(f"В проекте нет {source}")
        if source.is_file():
            add_file(f"{GUEST_PREFIX}/{item}", source)
            continue

        add_dir(f"{GUEST_PREFIX}/{item}")
        for dirpath, dirnames, filenames in os.walk(source):
            dirnames[:] = sorted(
                d for d in dirnames if d not in SKIP_NAMES
            )
            rel_dir = Path(dirpath).relative_to(project_root).as_posix()
            add_dir(f"{GUEST_PREFIX}/{rel_dir}")
            for filename in sorted(filenames):
                if filename in SKIP_NAMES or Path(filename).suffix in SKIP_SUFFIXES:
                    continue
                full = Path(dirpath) / filename
                add_file(f"{GUEST_PREFIX}/{rel_dir}/{filename}", full)

    return [entries[name] for name in sorted(entries)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=DEFAULT_IMAGE, help="исходный образ cpio.gz")
    parser.add_argument("--out", type=Path, default=None, help="куда сохранить (по умолчанию поверх --base)")
    parser.add_argument("--init", type=Path, default=DEFAULT_INIT, help="текст /init")
    parser.add_argument("--project", type=Path, default=PROJECT_ROOT, help="папка проекта")
    args = parser.parse_args()

    base_path: Path = args.base.resolve()
    out_path: Path = (args.out or args.base).resolve()
    init_path: Path = args.init.resolve()
    project_root: Path = args.project.resolve()

    if not base_path.is_file():
        parser.error(f"Нет базового образа: {base_path}")
    if not init_path.is_file():
        parser.error(f"Нет файла init: {init_path}")

    raw = gzip.decompress(base_path.read_bytes())
    entries = parse_cpio(raw)

    names = {entry["name"] for entry in entries}
    if "usr/bin/python3" not in names or "usr/local/lib/python3.13/dist-packages" not in names:
        parser.error("Базовый образ не похож на гостевую систему проекта (нет Python 3.13)")

    kept = [
        entry
        for entry in entries
        if entry["name"] != "init"
        and entry["name"] != GUEST_PREFIX
        and not entry["name"].startswith(GUEST_PREFIX + "/")
    ]

    new_entries = [make_entry("init", stat.S_IFREG | 0o755, init_path.read_bytes())]
    project_entries = collect_project_entries(project_root)
    new_entries.extend(project_entries)

    trailer = [entry for entry in kept if entry["name"] == "TRAILER!!!"]
    if not trailer:
        raise ValueError("В образе нет TRAILER!!!")
    kept = [entry for entry in kept if entry["name"] != "TRAILER!!!"]

    cpio = build_cpio(kept + new_entries + trailer)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    with tmp_path.open("wb") as raw_file:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_file, compresslevel=9, mtime=0) as gz:
            gz.write(cpio)
    tmp_path.replace(out_path)

    file_count = sum(1 for e in project_entries if stat.S_ISREG(e["mode"]))
    dir_count = len(project_entries) - file_count
    print(f"init: {len(init_path.read_bytes())} байт")
    print(f"проект в образе: {file_count} файлов, {dir_count} папок")
    print(f"записей в образе: {len(kept) + len(new_entries) + len(trailer)}")
    print(f"образ: {out_path} ({out_path.stat().st_size} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
