#!/usr/bin/env python3
"""AmericasGame PS5 to PC Save Converter (BETA)  -  one file, no dependencies, MIT licence.

BETA: quickly tested on AmericasGame only; the long-term effect on saves is not known yet.
Always keep a backup of your saves.

Double-click (or run without arguments) to open the window.
Command line:
    python AmericasGame-PS5toPC.py convert <decrypted PS5 folder> <PC save folder>
    python AmericasGame-PS5toPC.py verify  <PC save folder>
    python AmericasGame-PS5toPC.py selftest

The file is organised in four parts:
    PART 1  the save format and its hashes
    PART 2  finding, converting and checking save folders
    PART 3  the window
    PART 4  command line and built-in self test
"""
import argparse
import datetime
import os
import queue
import random
import re
import shutil
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
from dataclasses import dataclass

__version__ = "0.9.0-beta"

# =============================================================================
# PART 1 - The ASAV save format
# =============================================================================
"""The ASAV save container and the three integrity values the PC game checks.

Every save file (on PS5 and on PC) starts with a 0x170-byte header:

    offset  size  meaning
    0x000   4     magic "ASAV"
    0x004   4     platform: 1 = PS5, 2 = PC
    0x008   4     save type
    0x00C   4     flags
    0x010   4     (varies by type)
    0x014   4     header size (always 0x170)
    0x018   4     header size + stored payload size (game saves only)
    0x01C   4     total / uncompressed size
    0x020   4     Unix timestamp of the save
    0x028   256   display name, UTF-16LE
    0x128   44    internal name, ASCII (also the PC folder name)
    0x154   4     game version / progress marker
    0x158   4     float (varies)
    0x15C   4     slot index
    0x160   4     header checksum  (see header_checksum)
    0x168   4     file size
    0x170   ...   payload (identical on PS5 and PC)

On PC each save lives in   <Name>~<fnv1a64(Name)>\\v<N>\\   with three files:
    0         the ASAV file above ("Save Game Data")
    1         a 296-byte descriptor ("Save Game Header"), see build_descriptor
    manifest  the list of blob names

All hashes are Bob Jenkins' one-at-a-time hash over *signed* bytes, with its
usual final mixing step. Nothing here is copied from the game: the algorithm
is public and the constants were checked against real saves.
"""


MAGIC = b"ASAV"
HEADER_SIZE = 0x170
PLATFORM_PS5 = 1
PLATFORM_PC = 2
HEADER_CHECKSUM_SEED = 0x4BF672ED
DESCRIPTOR_SIZE = 296
_M32 = 0xFFFFFFFF


def one_at_a_time(data: bytes, seed: int = 0) -> int:
    """Jenkins one-at-a-time hash, bytes read as signed chars, with finalisation."""
    h = seed & _M32
    for c in data:
        if c > 127:
            c -= 256
        h = (h + c) & _M32
        h = (h + (h << 10)) & _M32
        h ^= h >> 6
    h = (h + (h << 3)) & _M32
    h ^= h >> 11
    return (h + (h << 15)) & _M32


def fnv1a64(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for c in data:
        h = ((h ^ c) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def u32(buf, off):
    return struct.unpack_from("<I", buf, off)[0]


class AsavError(ValueError):
    pass


def check_is_asav(data: bytes, where: str = "file") -> None:
    if len(data) < HEADER_SIZE or data[:4] != MAGIC:
        raise AsavError(f"{where}: not an ASAV save file (wrong magic). "
                        "Is the PS5 save really decrypted?")


def file_size(data: bytes) -> int:
    return u32(data, 0x168)


def platform(data: bytes) -> int:
    return u32(data, 0x04)


def internal_name(data: bytes) -> str:
    raw = data[0x128:0x154].split(b"\0", 1)[0]
    try:
        name = raw.decode("ascii")
    except UnicodeDecodeError:
        raise AsavError("internal save name is not ASCII")
    if not name or any(ch in name for ch in '\\/:*?"<>|~'):
        raise AsavError(f"unexpected internal save name {name!r}")
    return name


def display_name(data: bytes) -> str:
    return data[0x28:0x128].decode("utf-16-le", "replace").split("\0", 1)[0]


def header_checksum(data: bytes) -> int:
    """Checksum stored at 0x160: hash of the 0x170-byte header with that field zeroed."""
    h = bytearray(data[:HEADER_SIZE])
    h[0x160:0x164] = bytes(4)
    return one_at_a_time(h, HEADER_CHECKSUM_SEED)


def header_checksum_ok(data: bytes) -> bool:
    return u32(data, 0x160) == header_checksum(data)


def set_platform(data: bytes, plat: int) -> bytes:
    """Return a copy with the platform field changed and the checksum recomputed."""
    out = bytearray(data)
    struct.pack_into("<I", out, 0x04, plat)
    struct.pack_into("<I", out, 0x160, header_checksum(out))
    return bytes(out)


def descriptor_hash(desc: bytes) -> int:
    """Hash stored at 0x0C of the PC descriptor ('1' file)."""
    h = one_at_a_time(desc[0x10:0x18])
    for a, b in ((0x24, 0x124), (0x18, 0x1C), (0x1C, 0x20), (0x20, 0x24), (0x08, 0x0C)):
        h = one_at_a_time(desc[a:b], h)
    return h


def build_descriptor(data: bytes) -> bytes:
    """Build the 296-byte PC descriptor ('1' file) for an ASAV file."""
    d = bytearray(DESCRIPTOR_SIZE)
    struct.pack_into("<II", d, 0x00, 6, len(data))
    struct.pack_into("<I", d, 0x08, one_at_a_time(data))          # hash of the data file
    struct.pack_into("<I", d, 0x10, u32(data, 0x20))              # timestamp
    struct.pack_into("<III", d, 0x18, u32(data, 0x154), u32(data, 0x18), u32(data, 0x1C))
    d[0x24:0x124] = data[0x28:0x128]                               # display name
    struct.pack_into("<I", d, 0x0C, descriptor_hash(d))           # hash of this descriptor
    return bytes(d)


def descriptor_ok(desc: bytes, data: bytes) -> bool:
    return (len(desc) == DESCRIPTOR_SIZE
            and u32(desc, 0x08) == one_at_a_time(data)
            and u32(desc, 0x0C) == descriptor_hash(desc))


def build_manifest(name: str) -> bytes:
    out = b""
    for s in (name, name, "Save Game Data", "Save Game Header"):
        b = s.encode("ascii")
        out += struct.pack("<I", len(b)) + b
    return out


def pc_folder_name(name: str) -> str:
    return f"{name}~{fnv1a64(name.encode('ascii')):016x}"

# =============================================================================
# PART 2 - Folders: find PS5 saves, write the PC layout, back up, verify
# =============================================================================


MAX_INPUT_FILE = 64 * 1024 * 1024


@dataclass
class FoundSave:
    source: str        # path of the PS5 file
    name: str          # internal name, e.g. the PC folder name
    title: str         # display name shown in game
    timestamp: int
    data: bytes        # the ASAV file (trimmed)


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _log(log, msg):
    if log:
        log(msg)


def find_ps5_saves(ps5_dir: str, log=None):
    """Return the ASAV saves found under a decrypted PS5 save folder.

    Accepts the title folder (the one holding the sdimg_* folders), its parent,
    or a single sdimg_* folder. Files under sce_sys are ignored.
    """
    if not os.path.isdir(ps5_dir):
        raise FileNotFoundError(f"PS5 folder not found: {ps5_dir}")
    found = {}
    root_depth = ps5_dir.rstrip("\\/").count(os.sep)
    for root, dirs, files in os.walk(ps5_dir):
        dirs[:] = [d for d in dirs if d.lower() != "sce_sys"]
        if root.count(os.sep) - root_depth >= 4:
            dirs[:] = []
        for f in files:
            p = os.path.join(root, f)
            if f.lower().endswith((".json", ".png", ".sfo")) or os.path.getsize(p) > MAX_INPUT_FILE:
                continue
            with open(p, "rb") as fh:
                if fh.read(4) != MAGIC:
                    continue
                fh.seek(0)
                raw = fh.read()
            try:
                check_is_asav(raw, p)
                size = file_size(raw)
                if not HEADER_SIZE <= size <= len(raw):
                    raise AsavError("size field out of range")
                data = raw[:size]   # e.g. the autosave block holds one ASAV file + padding
                name = internal_name(data)
            except AsavError as e:
                _log(log, f"  skipped {p}: {e}")
                continue
            if platform(data) != PLATFORM_PS5:
                _log(log, f"  note: {os.path.basename(p)} is not marked as a PS5 save "
                          f"(platform {platform(data)}), converting anyway")
            if not header_checksum_ok(data):
                _log(log, f"  warning: {os.path.basename(p)} has a bad checksum on PS5 already")
            s = FoundSave(p, name, display_name(data), u32(data, 0x20), data)
            if name in found and found[name].timestamp >= s.timestamp:
                _log(log, f"  duplicate save '{name}', keeping the newer one")
                continue
            found[name] = s
    return [found[k] for k in sorted(found)]


def locate_pc_save_folder(pc_dir: str) -> str:
    """If the user picked a parent folder, walk down to the folder that holds Name~hash folders."""
    def has_saves(d):
        return any("~" in e and os.path.isdir(os.path.join(d, e)) for e in os.listdir(d))
    cur = pc_dir
    for _ in range(3):
        if has_saves(cur):
            return cur
        subs = [e for e in os.listdir(cur) if os.path.isdir(os.path.join(cur, e))]
        if len(subs) != 1:
            break
        cur = os.path.join(cur, subs[0])
    return pc_dir


def backup_folder(folder: str, log=None) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    parent = os.path.dirname(os.path.abspath(folder))
    target = os.path.join(parent, f"{os.path.basename(os.path.abspath(folder))}_backup_{stamp}.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder):
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, folder))
    _log(log, f"Backup written: {target}")
    return target


def write_pc_save(pc_dir: str, data: bytes) -> str:
    name = internal_name(data)
    # remove any previous version of this save so the game only sees ours
    for e in os.listdir(pc_dir):
        if e.split("~", 1)[0] == name and "~" in e and os.path.isdir(os.path.join(pc_dir, e)):
            shutil.rmtree(os.path.join(pc_dir, e))
    vdir = os.path.join(pc_dir, pc_folder_name(name), "v1")
    os.makedirs(vdir, exist_ok=True)
    with open(os.path.join(vdir, "0"), "wb") as f:
        f.write(data)
    with open(os.path.join(vdir, "1"), "wb") as f:
        f.write(build_descriptor(data))
    with open(os.path.join(vdir, "manifest"), "wb") as f:
        f.write(build_manifest(name))
    return vdir


def convert(ps5_dir: str, pc_dir: str, backup: bool = True, log=None) -> int:
    """Convert every save found in ps5_dir into pc_dir. Returns the number converted."""
    _log(log, f"Reading PS5 saves from: {ps5_dir}")
    ok, msg = diagnose_ps5_folder(ps5_dir)
    if not ok:
        raise AsavError(msg)
    saves = find_ps5_saves(ps5_dir, log)
    if not saves:
        raise AsavError(diagnose_ps5_folder(ps5_dir)[1])
    if os.path.isdir(pc_dir) and diagnose_pc_folder(pc_dir)[0] == "error":
        raise AsavError(diagnose_pc_folder(pc_dir)[1])
    os.makedirs(pc_dir, exist_ok=True)
    pc_dir = locate_pc_save_folder(pc_dir)
    _log(log, f"Writing PC saves to: {pc_dir}")
    if backup and os.listdir(pc_dir):
        backup_folder(pc_dir, log)
    for s in saves:
        data = set_platform(s.data, PLATFORM_PC)
        vdir = write_pc_save(pc_dir, data)
        when = datetime.datetime.fromtimestamp(s.timestamp).strftime("%Y-%m-%d %H:%M")
        _log(log, f"  OK  {s.name:<28} '{s.title}' ({when}) -> {os.path.relpath(vdir, pc_dir)}")
    problems = verify_pc_folder(pc_dir)
    if problems:
        raise AsavError("Verification failed:\n" + "\n".join(problems))
    _log(log, f"Done: {len(saves)} save(s) converted and verified.")
    return len(saves)


def verify_pc_folder(pc_dir: str):
    """Check every save in a PC save folder. Returns a list of problems (empty = all good)."""
    problems = []
    for e in sorted(os.listdir(pc_dir)):
        sdir = os.path.join(pc_dir, e)
        if "~" not in e or not os.path.isdir(sdir):
            continue
        for v in sorted(os.listdir(sdir)):
            vdir = os.path.join(sdir, v)
            try:
                data = _read(os.path.join(vdir, "0"))
                desc = _read(os.path.join(vdir, "1"))
                man = _read(os.path.join(vdir, "manifest"))
            except OSError as ex:
                problems.append(f"{e}\\{v}: missing file ({ex.filename})")
                continue
            try:
                check_is_asav(data, f"{e}\\{v}\\0")
                name = internal_name(data)
            except AsavError as ex:
                problems.append(str(ex))
                continue
            if e != pc_folder_name(name):
                problems.append(f"{e}: folder name does not match save name {name}")
            if platform(data) != PLATFORM_PC:
                problems.append(f"{e}: platform field is not PC")
            if not header_checksum_ok(data):
                problems.append(f"{e}: bad header checksum")
            if not descriptor_ok(desc, data):
                problems.append(f"{e}: bad descriptor ('1' file) hash")
            if man != build_manifest(name):
                problems.append(f"{e}: unexpected manifest")
    return problems

# --- helpers that explain to the user what a folder is -----------------------
SAVE_DIR_RE = re.compile(r"^.+~[0-9a-fA-F]{16}$")


def count_pc_saves(folder: str) -> int:
    try:
        return sum(1 for e in os.listdir(folder)
                   if SAVE_DIR_RE.match(e) and os.path.isdir(os.path.join(folder, e)))
    except OSError:
        return 0


def diagnose_ps5_folder(path: str):
    """Return (ok, message) describing what the chosen PS5 folder contains."""
    if not path:
        return False, "Choose the folder that contains the sdimg_SAVEDATA... folders."
    if not os.path.isdir(path):
        return False, "This folder does not exist."
    if count_pc_saves(locate_pc_save_folder(path)):
        return False, "This is a PC save folder. Put it in step 2, not here."
    saves = find_ps5_saves(path)
    if saves:
        names = ", ".join(f"'{s.title or s.name}'" for s in saves[:6])
        more = f" and {len(saves) - 6} more" if len(saves) > 6 else ""
        return True, f"OK: {len(saves)} save(s) found: {names}{more}."
    # explain the most likely mistake
    big_sdimg_files = []
    for root, dirs, files in os.walk(path):
        if root.count(os.sep) - path.rstrip("\\/").count(os.sep) > 2:
            dirs[:] = []
        big_sdimg_files += [f for f in files if f.startswith("sdimg_")
                            and os.path.getsize(os.path.join(root, f)) > 1024 * 1024]
    if big_sdimg_files:
        return False, ("These PS5 saves are still ENCRYPTED (each sdimg_... is one big file). "
                       "Decrypt them first: see 'Where are my saves?' in the README.")
    return False, ("No decrypted PS5 save here. Choose the folder that contains the "
                   "sdimg_SAVEDATA... folders (each one has a sce_sys folder inside).")


def diagnose_pc_folder(path: str):
    """Return (level, message, real_folder). level: 'ok', 'warn' or 'error'."""
    if not path:
        return "error", "Choose the game's PC save folder, or click 'Find it for me'.", path
    if not os.path.isdir(path):
        return "warn", "This folder does not exist yet: it will be created and the saves exported into it.", path
    real = locate_pc_save_folder(path)
    n = count_pc_saves(real)
    if n:
        extra = "" if real == path else f" (inside {real})"
        return "ok", f"OK: game save folder with {n} existing save(s){extra}. They will be backed up first.", real
    if any(e.startswith("sdimg_") for e in os.listdir(path)) or find_ps5_saves(path):
        return "error", "This looks like the PS5 folder. Put it in step 1, not here.", path
    if not os.listdir(path):
        return "warn", ("Empty folder: the converted saves will be exported here. "
                        "You will then copy them into the game's save folder yourself."), path
    return "warn", ("This does not look like the game's save folder (no folders named like "
                    "Name~0123456789abcdef). Did you start the game on PC and save once?"), path


# Where the PC runners keep their saves:  %LOCALAPPDATA%/<runner>/data/<TITLE_ID>/saves
PC_RUNNERS = (("Darner", "darner"), ("Victory-based runners", "victory"), ("CNF", "CNF-Larp"))


def known_pc_save_roots():
    """Existing  %LOCALAPPDATA%/<runner>/data/<TITLE_ID>/saves  folders, as (runner, path)."""
    local = os.environ.get("LOCALAPPDATA")
    out = []
    if not local:
        return out
    for label, runner in PC_RUNNERS:
        data = os.path.join(local, runner, "data")
        if not os.path.isdir(data):
            continue
        for title in sorted(os.listdir(data)):
            saves = os.path.join(data, title, "saves")
            if os.path.isdir(saves):
                out.append((label, saves))
    return out


def _save_folders_under(root, max_depth=4):
    found = []
    base = root.rstrip("\\/").count(os.sep)
    for cur, dirs, _ in os.walk(root):
        if any(SAVE_DIR_RE.match(d) for d in dirs):
            found.append(cur)
            dirs[:] = []
        elif cur.count(os.sep) - base >= max_depth:
            dirs[:] = []
    return found


def find_pc_save_folders(max_seconds: float = 25.0):
    """Look for folders that hold Name~hash save folders: the runners' folders first,
    then the usual user folders."""
    import time
    found = []
    for _, saves in known_pc_save_roots():
        found += [f for f in _save_folders_under(saves) if f not in found]
    if found:
        return found
    home = os.path.expanduser("~")
    roots = [os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA"),
             os.path.join(home, "AppData", "LocalLow"), os.path.join(home, "Saved Games"),
             os.path.join(home, "Documents"), os.environ.get("PUBLIC")]
    skip = {"node_modules", ".git", "cache", "caches", "temp", "tmp", "crashdumps",
            "microsoft", "google", "mozilla", "packages", "nvidia", "nvidia corporation"}
    start = time.time()
    for root in [r for r in roots if r and os.path.isdir(r)]:
        base = root.rstrip("\\/").count(os.sep)
        for cur, dirs, _ in os.walk(root):
            if time.time() - start > max_seconds:
                return found
            depth = cur.count(os.sep) - base
            if any(SAVE_DIR_RE.match(d) for d in dirs):
                n = count_pc_saves(cur)
                if n and cur not in found:
                    found.append(cur)
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d.lower() not in skip] if depth < 7 else []
    return found


# =============================================================================
# PART 3 - The window
# =============================================================================
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk
except ImportError:  # the command line still works without Tk
    tk = None

GREEN, ORANGE, RED, GREY = "#1a7f37", "#b35900", "#c62828", "#555555"

STEP1_HELP = (
    "Your PS5 saves, already DECRYPTED (this tool cannot decrypt them).\n"
    "Choose the folder that contains folders named  sdimg_SAVEDATA...\n"
    "Example:  D:\\PS5 export\\PPSAxxxxx\\   holding  sdimg_SAVEDATA<Name>\\<Name>")
STEP2_HELP = (
    "The folder where the PC game keeps its saves. Depending on your runner it is in:\n"
    "   %LOCALAPPDATA%\\darner\\data\\<TITLE_ID>\\saves      (Darner)\n"
    "   %LOCALAPPDATA%\\victory\\data\\<TITLE_ID>\\saves     (Victory-based runners)\n"
    "   %LOCALAPPDATA%\\CNF-Larp\\data\\<TITLE_ID>\\saves    (CNF)\n"
    "Start the game on PC and save once so it exists, then click 'Find it for me'.\n"
    "(Or choose an empty folder to just export the files.)")
STEP3_HELP = ("1. Close the game first.   2. Keep the backup option ticked: "
              "a .zip copy of your PC saves is made before anything changes.")
BETA_NOTE = ("BETA: quickly tested with AmericasGame only. The long-term effect on your saves is not "
             "known yet. Always keep a backup.")

if tk is not None:
    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title(f"AmericasGame - PS5 to PC Save Converter {__version__} (BETA)")
            self.minsize(780, 600)
            self.q = queue.Queue()
            self.ps5 = tk.StringVar()
            self.pc = tk.StringVar()
            self.backup = tk.BooleanVar(value=True)
            self._pending = {}

            frm = ttk.Frame(self, padding=12)
            frm.pack(fill="both", expand=True)
            frm.columnconfigure(0, weight=1)
            bold = ("Segoe UI", 10, "bold")
            ttk.Label(frm, text="\u26a0 " + BETA_NOTE, foreground=ORANGE, font=bold,
                      wraplength=740, justify="left").grid(row=0, column=0, sticky="w", pady=(0, 8))

            # step 1
            s1 = ttk.LabelFrame(frm, text=" Step 1 - Your decrypted PS5 saves ", padding=8)
            s1.grid(row=1, column=0, sticky="ew")
            s1.columnconfigure(0, weight=1)
            ttk.Label(s1, text=STEP1_HELP, foreground=GREY, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
            ttk.Entry(s1, textvariable=self.ps5).grid(row=1, column=0, sticky="ew", pady=4)
            ttk.Button(s1, text="Browse...", command=lambda: self.pick(self.ps5)).grid(row=1, column=1, padx=(6, 0))
            self.st1 = ttk.Label(s1, text="", wraplength=700, justify="left", font=bold)
            self.st1.grid(row=2, column=0, columnspan=2, sticky="w")

            # step 2
            s2 = ttk.LabelFrame(frm, text=" Step 2 - The game's PC save folder ", padding=8)
            s2.grid(row=2, column=0, sticky="ew", pady=8)
            s2.columnconfigure(0, weight=1)
            ttk.Label(s2, text=STEP2_HELP, foreground=GREY, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
            ttk.Entry(s2, textvariable=self.pc).grid(row=1, column=0, sticky="ew", pady=4)
            ttk.Button(s2, text="Browse...", command=lambda: self.pick(self.pc)).grid(row=1, column=1, padx=(6, 0))
            self.find_btn = ttk.Button(s2, text="Find it for me", command=self.find_pc)
            self.find_btn.grid(row=1, column=2, padx=(6, 0))
            self.st2 = ttk.Label(s2, text="", wraplength=700, justify="left", font=bold)
            self.st2.grid(row=2, column=0, columnspan=3, sticky="w")

            # step 3
            s3 = ttk.LabelFrame(frm, text=" Step 3 - Convert ", padding=8)
            s3.grid(row=3, column=0, sticky="ew")
            ttk.Label(s3, text=STEP3_HELP, foreground=GREY, wraplength=700, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
            ttk.Checkbutton(s3, text="Back up the PC folder to a .zip first (recommended)",
                            variable=self.backup).grid(row=1, column=0, sticky="w", pady=4)
            bar = ttk.Frame(s3)
            bar.grid(row=2, column=0, sticky="w")
            self.btn = ttk.Button(bar, text="Convert", command=self.run)
            self.btn.pack(side="left")
            ttk.Button(bar, text="Verify PC folder", command=self.verify).pack(side="left", padx=6)
            ttk.Button(bar, text="Open PC folder", command=self.open_pc).pack(side="left")

            self.out = scrolledtext.ScrolledText(frm, height=10, font=("Consolas", 9))
            self.out.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
            frm.rowconfigure(4, weight=1)

            self.ps5.trace_add("write", lambda *_: self.later("ps5", self.check_ps5))
            self.pc.trace_add("write", lambda *_: self.later("pc", self.check_pc))
            self.check_ps5()
            self.check_pc()
            self.after(100, self.pump)

        # --- small utilities -------------------------------------------------
        def later(self, key, fn):
            if key in self._pending:
                self.after_cancel(self._pending[key])
            self._pending[key] = self.after(400, fn)

        def status(self, label, level, text):
            color = {"ok": GREEN, "warn": ORANGE, "error": RED}[level]
            mark = {"ok": "\u2714 ", "warn": "\u26a0 ", "error": "\u2716 "}[level]
            label.configure(text=mark + text, foreground=color)

        def pick(self, var):
            d = filedialog.askdirectory(initialdir=var.get() or os.path.expanduser("~"))
            if d:
                var.set(os.path.normpath(d))

        def log(self, msg):
            self.q.put(msg)

        def pump(self):
            while not self.q.empty():
                item = self.q.get()
                if item is None:
                    self.btn.state(["!disabled"])
                elif isinstance(item, tuple):
                    item[0](*item[1:])
                else:
                    self.out.insert("end", item + "\n")
                    self.out.see("end")
            self.after(100, self.pump)

        # --- live checks -------------------------------------------------------
        def check_ps5(self):
            try:
                ok, msg = diagnose_ps5_folder(self.ps5.get().strip())
            except Exception as e:  # noqa: BLE001
                ok, msg = False, str(e)
            self.ps5_ok = ok
            self.status(self.st1, "ok" if ok else "error", msg)

        def check_pc(self):
            try:
                level, msg, _ = diagnose_pc_folder(self.pc.get().strip())
            except Exception as e:  # noqa: BLE001
                level, msg = "error", str(e)
            self.pc_level = level
            self.status(self.st2, level, msg)

        # --- find the PC folder -----------------------------------------------
        def find_pc(self):
            self.find_btn.state(["disabled"])
            self.status(self.st2, "warn", "Searching your user folders (up to 25 seconds)...")

            def work():
                found = find_pc_save_folders()
                self.q.put((self.found_pc, found))
            threading.Thread(target=work, daemon=True).start()

        def found_pc(self, found):
            self.find_btn.state(["!disabled"])
            if not found:
                self.check_pc()
                messagebox.showinfo("Not found", (
                    "No PC save folder was found automatically.\n\n"
                    "1. Start the game on PC, make a save, quit.\n"
                    "2. Click 'Find it for me' again.\n\n"
                    "If it is still not found, use Browse and look for a folder containing "
                    "folders named like Name~0123456789abcdef (see the README)."))
                return
            if len(found) == 1:
                self.pc.set(found[0])
                return
            win = tk.Toplevel(self)
            win.title("Choose the save folder")
            ttk.Label(win, text="Several save folders were found. Pick the one of this game:",
                      padding=8).pack(anchor="w")
            lb = tk.Listbox(win, width=110, height=min(10, len(found)))
            for f in found:
                lb.insert("end", f"{f}    ({count_pc_saves(f)} saves)")
            lb.pack(padx=8, fill="both", expand=True)
            lb.selection_set(0)

            def choose():
                sel = lb.curselection()
                if sel:
                    self.pc.set(found[sel[0]])
                win.destroy()
            ttk.Button(win, text="Use this folder", command=choose).pack(pady=8)

        # --- actions -------------------------------------------------------------
        def run(self):
            ps5, pc = self.ps5.get().strip(), self.pc.get().strip()
            self.check_ps5()
            self.check_pc()
            if not self.ps5_ok:
                messagebox.showerror("Step 1", self.st1.cget("text"))
                return
            if self.pc_level == "error":
                messagebox.showerror("Step 2", self.st2.cget("text"))
                return
            if self.pc_level == "warn" and not messagebox.askyesno(
                    "Step 2", self.st2.cget("text") + "\n\nContinue anyway?"):
                return
            if not self.backup.get() and not messagebox.askyesno(
                    "No backup", "Convert without backing up the PC folder?"):
                return
            do_backup = self.backup.get()   # read Tk variables on the UI thread only
            self.btn.state(["disabled"])
            self.out.delete("1.0", "end")

            def work():
                try:
                    n = convert(ps5, pc, backup=do_backup, log=self.log)
                    self.log(f"\nSUCCESS: {n} save(s) converted. You can start the game now "
                             "and load a save from the Load menu.")
                    self.q.put((self.check_pc,))
                except Exception as e:  # noqa: BLE001
                    self.log(f"\nERROR: {e}")
                self.q.put(None)
            threading.Thread(target=work, daemon=True).start()

        def verify(self):
            pc = self.pc.get().strip()
            if not pc or not os.path.isdir(pc):
                messagebox.showwarning("Step 2", "Please choose the PC save folder first.")
                return
            folder = locate_pc_save_folder(pc)
            problems = verify_pc_folder(folder)
            self.log("\n".join(problems) if problems else f"All saves in {folder} are valid.")

        def open_pc(self):
            pc = self.pc.get().strip()
            if pc and os.path.isdir(pc) and hasattr(os, "startfile"):
                os.startfile(locate_pc_save_folder(pc))


# =============================================================================
# PART 4 - Command line and self test (the tests only use fake saves)
# =============================================================================


def run_cli(argv):
    ap = argparse.ArgumentParser(prog="AmericasGame-PS5toPC", description="AmericasGame PS5 -> PC save converter")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("convert", help="convert decrypted PS5 saves into a PC save folder")
    p.add_argument("ps5_dir", help="decrypted PS5 title folder (holds the sdimg_... folders)")
    p.add_argument("pc_dir", help="PC save folder (or an empty folder to export into)")
    p.add_argument("--no-backup", action="store_true", help="do not zip the PC folder first")
    v = sub.add_parser("verify", help="check the hashes of every save in a PC save folder")
    v.add_argument("pc_dir")
    sub.add_parser("selftest", help="run the built-in tests (fake saves only)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "selftest":
            return self_test()
        if a.cmd == "convert":
            convert(a.ps5_dir, a.pc_dir, backup=not a.no_backup, log=print)
        else:
            pc = locate_pc_save_folder(a.pc_dir)
            problems = verify_pc_folder(pc)
            print("\n".join(problems) if problems else f"All saves in {pc} are valid.")
            return 1 if problems else 0
    except Exception as e:  # noqa: BLE001 - show a readable message to end users
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def fake_save(name="Slot0000", title="Example save", platform=PLATFORM_PS5, payload=4000, seed=1):
    rnd = random.Random(seed)
    body = bytes(rnd.getrandbits(8) for _ in range(payload))
    h = bytearray(HEADER_SIZE)
    h[0:4] = MAGIC
    struct.pack_into("<IIIIII", h, 4, platform, 1, 3, 0x180, HEADER_SIZE, HEADER_SIZE + payload)
    struct.pack_into("<II", h, 0x1C, payload * 3, 1700000000)
    t = title.encode("utf-16-le")
    h[0x28:0x28 + len(t)] = t
    n = name.encode("ascii")
    h[0x128:0x128 + len(n)] = n
    struct.pack_into("<I", h, 0x168, HEADER_SIZE + payload)
    data = bytes(h) + body
    return set_platform(data, platform)


def _test_write(path, data):
    with open(path, "wb") as fh:
        fh.write(data)


class Hashes(unittest.TestCase):
    def test_one_at_a_time_reference_values(self):
        self.assertEqual(one_at_a_time(b"a"), 0xCA2E9442)
        self.assertEqual(one_at_a_time(b"The quick brown fox jumps over the lazy dog"), 0x519E91F5)

    def test_signed_bytes(self):
        # bytes >= 0x80 are read as negative numbers by the game
        self.assertNotEqual(one_at_a_time(b"\xff"), one_at_a_time(b"\x7f"))

    def test_fnv1a64(self):
        self.assertEqual(fnv1a64(b""), 0xCBF29CE484222325)
        self.assertEqual(fnv1a64(b"a"), 0xAF63DC4C8601EC8C)

    def test_set_platform_updates_checksum(self):
        d = fake_save()
        self.assertTrue(header_checksum_ok(d))
        pc = set_platform(d, PLATFORM_PC)
        self.assertEqual(platform(pc), PLATFORM_PC)
        self.assertTrue(header_checksum_ok(pc))
        self.assertEqual(pc[HEADER_SIZE:], d[HEADER_SIZE:])

    def test_descriptor(self):
        d = set_platform(fake_save(), PLATFORM_PC)
        desc = build_descriptor(d)
        self.assertEqual(len(desc), DESCRIPTOR_SIZE)
        self.assertTrue(descriptor_ok(desc, d))
        tampered = bytearray(desc)
        tampered[0x10] ^= 1
        self.assertFalse(descriptor_ok(bytes(tampered), d))


class Folders(unittest.TestCase):
    def make_ps5_tree(self, root):
        title = os.path.join(root, "Decrypted", "TITLE00000")
        for i, nm in enumerate(["Slot0000", "Slot0001", "Profile"]):
            sd = os.path.join(title, f"sdimg_SAVEDATA{nm}")
            os.makedirs(os.path.join(sd, "sce_sys"))
            _test_write(os.path.join(sd, nm), fake_save(nm, f"Save {i}", seed=i))
            _test_write(os.path.join(sd, "sce_sys", "param.sfo"), b"\0PSF")
        # autosave stored inside a bigger zero-padded block
        sd = os.path.join(title, "sdimg_sce_sdmemory")
        os.makedirs(sd)
        _test_write(os.path.join(sd, "memory.dat"), fake_save("Slot0015", "(Auto)", seed=9) + bytes(9000))
        return title

    def test_convert_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps5 = self.make_ps5_tree(tmp)
            pc = os.path.join(tmp, "pc")
            n = convert(os.path.dirname(ps5), pc, log=None)
            self.assertEqual(n, 4)
            self.assertEqual(verify_pc_folder(pc), [])
            self.assertTrue(os.path.isdir(os.path.join(pc, pc_folder_name("Slot0015"), "v1")))

    def test_replaces_old_version_and_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps5 = self.make_ps5_tree(tmp)
            pc = os.path.join(tmp, "pc")
            old = os.path.join(pc, pc_folder_name("Slot0000"), "v7")
            os.makedirs(old)
            _test_write(os.path.join(old, "0"), b"old")
            convert(ps5, pc, log=None)
            self.assertFalse(os.path.exists(old))
            self.assertTrue(any(f.endswith(".zip") for f in os.listdir(tmp)))

    def test_diagnose_messages(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps5 = self.make_ps5_tree(tmp)
            ok, msg = diagnose_ps5_folder(ps5)
            self.assertTrue(ok)
            self.assertIn("4 save(s)", msg)
            enc = os.path.join(tmp, "enc")
            os.makedirs(enc)
            _test_write(os.path.join(enc, "sdimg_SAVEDATASlot0000"), os.urandom(2 * 1024 * 1024))
            ok, msg = diagnose_ps5_folder(enc)
            self.assertFalse(ok)
            self.assertIn("ENCRYPTED", msg)
            self.assertEqual(diagnose_pc_folder(ps5)[0], "error")      # PS5 folder put in step 2
            pc = os.path.join(tmp, "AppData", "Game", "0000", "user")
            convert(ps5, pc, backup=False)
            self.assertEqual(diagnose_pc_folder(os.path.join(tmp, "AppData", "Game"))[0], "ok")
            self.assertIn("PC save folder", diagnose_ps5_folder(pc)[1])  # PC folder put in step 1
            runner_pc = os.path.join(tmp, "AppData", "victory", "data", "ABCD1234", "saves",
                                     "0000000000000000", "00000000-0000-0000-0000-0000ABCD1234")
            convert(ps5, runner_pc, backup=False)
            old = os.environ.get("LOCALAPPDATA")
            os.environ["LOCALAPPDATA"] = os.path.join(tmp, "AppData")
            try:
                self.assertEqual(find_pc_save_folders(10), [runner_pc])   # runner folders first
                shutil.rmtree(os.path.join(tmp, "AppData", "victory"))
                self.assertIn(pc, find_pc_save_folders(10))              # then the generic search
            finally:
                if old is None:
                    del os.environ["LOCALAPPDATA"]
                else:
                    os.environ["LOCALAPPDATA"] = old

    def test_rejects_encrypted_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            _test_write(os.path.join(tmp, "sdimg_SAVEDATASlot0000"), os.urandom(4096))
            with self.assertRaises(AsavError):
                convert(tmp, os.path.join(tmp, "pc"), log=None)


def self_test():
    suite = unittest.TestSuite()
    for case in (Hashes, Folders):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main():
    # a windowed .exe has no console: give print() somewhere to go
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))
    if len(sys.argv) > 1:
        return run_cli(sys.argv[1:])
    if tk is None:
        print("Tkinter is not available: use the command line (see --help).")
        return 1
    App().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
