# AmericasGame – PS5 to PC Save Converter (BETA)

**Version 0.9.0-beta** · Windows · MIT licence · [Download (Releases)](../../releases/latest)

> ⚠ **This is a beta.** It was tested quickly: converted saves load, play and save again
> normally on PC. Its **long-term effect on your saves is not known yet**.
> Always keep a backup of your saves, and use it at your own risk.

### Who made this (a word from me)

I'm not a developer. **100% of this tool was made by Claude**, Anthropic's AI: the analysis of
the save format, every line of code, the window and this documentation. I just asked for it,
steered it, and tested it on my own saves.

That testing took me a while: around **20 restarts of the game** while we were figuring out the
format, then about **1 h 30 of real play** on my converted saves (loading, playing, saving again).
Everything worked for me, but it is surely **not perfect**. I don't know yet what it may do to
**quests, the story or anything later in the game**. So keep your backup, and if something
breaks, please open an issue (with the log, never with your save files).

At first I made this just for myself, to move my own progress to PC. I'm sharing it in case it
helps someone else. **Feel free to continue the project, fork it or improve it**: I don't mind
at all, just credit me (keep the licence file, which carries my name) and link back here.

A small, open-source Windows tool that moves your **AmericasGame** progress from PS5 to PC:
it turns **decrypted** PS5 saves into PC saves the game accepts.

- One window: pick the PS5 folder, pick the PC folder, click **Convert**.
- Makes a `.zip` backup of your PC saves before touching anything.
- Checks every file it writes, and can check an existing PC save folder.
- A single Python file, no dependencies. Read it, build it yourself.
- Want to understand it, or do the same for another game? Read
  [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## What you need (and what this repo does NOT contain)

- **You must own the game** on PS5 and on PC.
- "AmericasGame" is a placeholder name, not the game's real title (see [Legal notice](#9-legal-notice)).
- **This repository contains no game files and no decryption tool.** It only contains the
  converter's source code and documentation. The `.exe` in the Releases is built from this
  source and from nothing else.
- Your PS5 saves must already be **decrypted**. It was tested with saves exported
  decrypted with
  [garlic-savemgr](https://github.com/earthonion/garlic-savemgr) (a separate project,
  not affiliated with this one). How to decrypt saves is not covered here.

## Installation

1. Go to [Releases](../../releases/latest) and download `AmericasGame-PS5toPC.exe`
   (or the `.zip`, which also contains the source and this guide).
2. Double-click it. Windows SmartScreen may warn about an unknown program:
   *More info* → *Run anyway*. If you prefer, [build it yourself](#5-build-the-exe-yourself).
3. Follow the three numbered steps in the window.

### Files in this repository

| File | What it is |
| --- | --- |
| `AmericasGame-PS5toPC.py` | The whole source code (one readable file). |
| `build_windows.bat` | Double-click to turn the `.py` into `AmericasGame-PS5toPC.exe`. |
| `docs/HOW-IT-WORKS.md` | How the save format was understood, step by step, to do it yourself. |
| `README.md` | This guide. |
| `LICENSE` | The MIT open-source licence. |

The ready-to-use `AmericasGame-PS5toPC.exe` is in the [Releases](../../releases/latest), not in the code.
It was built by GitHub Actions from `AmericasGame-PS5toPC.py`, with the built-in tests run before
and after the build. SHA-256 of the v0.9.0-beta `.exe`:
`73F40CE46A6189337E25DC6416C390E389902F8AD86DC6294D72890749314D83`
(check it with `certutil -hashfile AmericasGame-PS5toPC.exe SHA256`).

> **Made for AmericasGame only.** Other games may use a different format. In that case the
> tool will refuse the files (it never writes anything it cannot verify).

---

## Where are my saves? (read this first)

You need **two folders**. The window checks each one as soon as you choose it and tells you,
in green or red, whether it is the right one.

### Folder 1: your PS5 saves, already decrypted

```
  ✔ RIGHT                                   ✖ WRONG (still encrypted)
  PPSAxxxxx\                                PPSAxxxxx\
  ├── sdimg_SAVEDATA<Name>\    <- folders    ├── sdimg_SAVEDATA<Name>     <- one big file
  │   ├── <Name>                            ├── sdimg_SAVEDATA<Other>    <- one big file
  │   └── sce_sys\                          └── ...
  ├── sdimg_SAVEDATA<Other>\
  └── sdimg_sce_sdmemory\
      └── memory.dat
```

- Choose the folder **`PPSAxxxxx`** (the game's PS5 title ID), the one that **contains** the
  `sdimg_SAVEDATA...` folders. Choosing a folder above it also works.
- If every `sdimg_...` is a single file of several MB, your saves are still **encrypted**:
  decrypt them first with your PS5 save tool. This program cannot do it.
- The window shows: `✔ OK: 5 save(s) found: ...` when the folder is right.

### Folder 2: the game's save folder on your PC

**Easiest way:** start the game on PC, make **one save**, quit, then click **Find it for me**
in the window. It finds the folder by itself. If it works, you can skip the rest of this part.

**To find it by hand**, follow these steps in the File Explorer:

1. Start the game on PC, make **one save**, and quit. (This creates the folder.)
2. Click in the File Explorer **address bar**, type `%LOCALAPPDATA%` and press **Enter**.
3. Open the folder of the runner you play with:

   | Runner | Folder to open |
   | --- | --- |
   | Darner | `darner` |
   | Victory-based runners | `victory` |
   | CNF | `CNF-Larp` |

4. Open `data`.
5. Open the **only folder** inside. Its name is 8 letters/digits: it is the game's ID,
   the **same for everyone** (it is not written here on purpose).
6. Open `saves`.
7. Open the **only folder** inside (a name made of 16 digits).
8. Open the folder whose name starts with **`00000000-0000-0000-0000-0000`**.
   It ends with the same 8 letters/digits as the folder of step 5.
9. **You are in the right place** if you see one folder per save, each named
   `SomeName~` followed by 16 letters/digits. Copy the address of this folder
   (click in the address bar, `Ctrl+C`) and paste it in step 2 of the window.

What it looks like (the arrow shows where the saves go):

```
%LOCALAPPDATA%\
└── CNF-Larp\                              (or darner, or victory)
    └── data\
        └── XXXXXXXX\                      (the game's ID, 8 letters/digits)
            └── saves\
                └── 0000000000000000\      (16 digits)
                    └── 00000000-0000-0000-0000-0000xxxxxxxx\   <== PUT YOUR SAVES HERE
                        ├── SaveName~0123456789abcdef\          (one folder per save)
                        │   └── v1\
                        │       ├── 0
                        │       ├── 1
                        │       └── manifest
                        └── OtherSave~fedcba9876543210\
```

In full, the address looks like this (only `<your Windows name>` and the runner change
from one person to another):

```
C:\Users\<your Windows name>\AppData\Local\<runner>\data\XXXXXXXX\saves\0000000000000000\00000000-0000-0000-0000-0000xxxxxxxx
```

- The window shows: `✔ OK: game save folder with N existing save(s)` when it is right.
- Picked `saves` or a folder one or two levels too high? No problem, the program walks down
  to the right one.
- Not sure? Choose an **empty folder**: the converted saves are exported there and you copy
  them yourself into the `00000000-...` folder above.

---

## Contents

0. [Where are my saves? (read this first)](#where-are-my-saves-read-this-first)
1. [Before you start: you need a decrypted PS5 save](#1-before-you-start-you-need-a-decrypted-ps5-save)
2. [What the folders look like](#2-what-the-folders-look-like)
3. [How to use it (window)](#3-how-to-use-it-window)
4. [How to use it (command line)](#4-how-to-use-it-command-line)
5. [Build the .exe yourself](#5-build-the-exe-yourself)
6. [Troubleshooting](#6-troubleshooting)
7. [How it works (technical details)](#7-how-it-works-technical-details) · full guide: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md)
8. [Privacy and safety](#8-privacy-and-safety)
9. [Legal notice](#9-legal-notice)

---

## 1. Before you start: you need a decrypted PS5 save

PS5 saves are **encrypted by the console**. This tool **cannot** decrypt them and never will.
You must already have the decrypted save files, as exported by a PS5 save tool.
It was tested with saves exported decrypted with
[garlic-savemgr](https://github.com/earthonion/garlic-savemgr). If you only have the encrypted save images,
this tool cannot help you.

How to tell the difference:

| Decrypted (works) | Encrypted (does not work) |
| --- | --- |
| `sdimg_...` are **folders** | `sdimg_...` are single **files** of several MB |
| each folder has a `sce_sys` folder and a data file | no readable content |
| the data file starts with the 4 letters `ASAV` | random bytes |

---

## 2. What the folders look like

All names in angle brackets are examples: yours will differ.

### Input: decrypted PS5 save folder

Select the **title folder** (named after the game's title ID, like `PPSAxxxxx`), or any folder above it.

```
<PS5 export>\
└── PPSAxxxxx\                          <- select this folder (or its parent)
    ├── sdimg_SAVEDATA<SaveName>\
    │   ├── <SaveName>                  <- the save itself (starts with "ASAV")
    │   ├── chives.json                 (ignored)
    │   └── sce_sys\                    (ignored: param.sfo, keystone, icon0.png)
    ├── sdimg_SAVEDATA<OtherSave>\
    │   └── ...
    └── sdimg_sce_sdmemory\
        └── memory.dat                  <- usually holds the autosave
```

Each save is converted once. Folders the tool does not recognise are skipped and listed in the log.

### Output: the game's PC save folder

Select the folder that **directly contains** the save folders named `<SaveName>~<16 hex digits>`.
If you select a folder one or two levels above it, the tool walks down to it when there is only
one way to go.

```
%LOCALAPPDATA%\<runner>\data\<TITLE_ID>\saves\
└── <16-digit folder>\
    └── 00000000-0000-0000-0000-0000XXXXXXXX\    <- select this folder (or just "saves")
        ├── <SaveName>~0123456789abcdef\
        │   └── v1\
        │       ├── 0           save data      ("Save Game Data")
        │       ├── 1           296-byte header ("Save Game Header")
        │       └── manifest
        └── <OtherSave>~fedcba9876543210\
            └── v3\
                └── ...
```

Tip: start the game on PC once and save, so this folder exists. Then you know where it is.

You can also select an **empty folder**: the tool just exports the converted saves there,
and you copy them yourself.

---

## 3. How to use it (window)

1. **Close the game.**
2. Run `AmericasGame-PS5toPC.exe` (or double-click `AmericasGame-PS5toPC.py` if Python is installed).
3. **Decrypted PS5 save folder**: click *Browse...* and choose the `PPSAxxxxx` folder.
4. **PC save folder**: click *Find it for me* (or *Browse...* and choose the `0000...-XXXXXXXX` folder).
   Wait for the green `✔ OK` under each folder before going on.
5. **Make a backup**: keep *Back up the PC folder to a .zip first* ticked
   (or copy your PC save folder somewhere yourself).
6. Click **Convert**. The log lists every save found, its name and date, and ends with
   `SUCCESS` when everything was written and verified.
7. Start the game and load a save **from the Load menu** (not *Continue*) to check it.

What exactly happens to the PC folder:

- the whole folder is zipped next to itself as `<folder>_backup_<date>-<time>.zip`;
- for each PS5 save, any existing PC save **with the same name** is deleted and replaced;
- PC saves that have no PS5 counterpart are left untouched.

To undo: delete the folder's content and unzip the backup into it.

---

## 4. How to use it (command line)

Requires Python 3.9 or newer. No packages to install.

```bat
:: convert (a backup zip is made unless you add --no-backup)
python AmericasGame-PS5toPC.py convert "D:\PS5 export\PPSAxxxxx" "C:\...\00000000-0000-0000-0000-0000XXXXXXXX"

:: check that every save in a PC folder has valid hashes
python AmericasGame-PS5toPC.py verify "C:\...\00000000-0000-0000-0000-0000XXXXXXXX"

:: run the built-in tests (they only use fake saves made on the fly)
python AmericasGame-PS5toPC.py selftest

:: open the window
python AmericasGame-PS5toPC.py
```

---

## 5. Build the .exe yourself

You do not have to trust a downloaded `.exe`: build it from the source in a minute.
No need to download the Release: `Code` → `Download ZIP` on this page is enough.

1. Install Python 3.9+ from <https://www.python.org/downloads/> and tick *Add python.exe to PATH*.
2. Double-click `build_windows.bat`. It runs the built-in tests, installs PyInstaller
   (the standard tool that packs a Python script into an `.exe`) and builds the program.
3. `AmericasGame-PS5toPC.exe` appears next to the script.

The built-in tests only use fake saves generated on the fly. No real save is included.

---

## 6. Troubleshooting

| Message | Meaning / fix |
| --- | --- |
| `No decrypted PS5 save here` | Wrong folder: choose the one that contains the `sdimg_SAVEDATA...` folders. |
| `These PS5 saves are still ENCRYPTED` | Decrypt them first with your PS5 save tool (see section 1). |
| `This is a PC save folder. Put it in step 2` | You swapped the two folders. |
| `This looks like the PS5 folder. Put it in step 1` | You swapped the two folders. |
| `This does not look like the game's save folder` | Start the game on PC, save once, then use *Find it for me*. |
| `not an ASAV save file` | That file is not a save in this format (other game, or encrypted). |
| `skipped ...` in the log | A file was ignored. Harmless unless it is one of your saves. |
| Saves do not appear in game | Check that you selected the folder that holds the `Name~hash` folders. |
| Game says the save is corrupted | Please open an issue with the log text (never attach your save files publicly). |

Press **Verify PC folder** (or run `verify`) to check every save in a folder.

---

## 7. How it works (technical details)

Summary below. The full story (how each value was found, and how to do the same for
another game) is in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

The save payload (compressed and encrypted by the game) is **identical on PS5 and PC**.
Only the container around it differs, and three integrity values must be correct.

### ASAV header (0x170 bytes, little-endian)

| Offset | Size | Field |
| --- | --- | --- |
| 0x000 | 4 | magic `ASAV` |
| 0x004 | 4 | platform: `1` = PS5, `2` = PC |
| 0x008 | 4 | save type |
| 0x014 | 4 | header size (0x170) |
| 0x018 | 4 | header size + stored payload size |
| 0x01C | 4 | total / uncompressed size |
| 0x020 | 4 | Unix timestamp |
| 0x028 | 256 | display name (UTF-16LE) |
| 0x128 | 44 | internal name (ASCII) |
| 0x154 | 4 | game version / progress marker |
| 0x160 | 4 | **header checksum** |
| 0x168 | 4 | file size |
| 0x170 | ... | payload (copied unchanged) |

### The three integrity values

All three use Bob Jenkins' public *one-at-a-time* hash, with input bytes read as **signed**
values and the standard final mixing step (function `one_at_a_time` in the script).

1. **Header checksum** (`0` file, offset 0x160): hash of the 0x170-byte header with the
   checksum field set to zero, seed `0x4BF672ED`. Changing the platform byte changes it,
   so it is recomputed.
2. **Data hash** (`1` file, offset 0x08): hash of the whole `0` file, seed 0.
3. **Header hash** (`1` file, offset 0x0C): chained hash (each result seeds the next) of the
   `1` file's ranges 0x10–0x18, 0x24–0x124, 0x18–0x1C, 0x1C–0x20, 0x20–0x24, 0x08–0x0C.
   If it is wrong, the game hides the save.

### PC layout

- Folder name: `<InternalName>~<FNV-1a 64-bit hash of InternalName, 16 hex digits>`.
- `1` file (296 bytes): `u32 6`, `u32 data size`, data hash, header hash, `u64 timestamp`,
  `u32 version`, `u32` and `u32` copied from header 0x18 and 0x1C, display name.
- `manifest`: four length-prefixed strings: name, name, `Save Game Data`, `Save Game Header`.

### What the tool does

1. Finds every file that starts with `ASAV` under the PS5 folder (skipping `sce_sys`),
   and trims it to the size stored in its header (needed for `memory.dat`).
2. Sets the platform field to 2 and recomputes the header checksum.
3. Writes `0`, `1` and `manifest` into `<Name>~<hash>\v1\`.
4. Re-reads the whole folder and checks every hash before reporting success.

---

## 8. Privacy and safety

- The tool works **offline** and only touches the two folders you choose (plus the backup zip).
- It never runs, reads or modifies the game itself.
- **Do not share your save files publicly**: PS5 save folders (`param.sfo`) contain your
  console account ID. When reporting a bug, share the log text only.
- This is a **beta** (code 100% by Claude, tested by me for about 1 h 30 in game; effect on quests and story unknown): use at your own risk, keep the backup, and respect the game's terms of service.
- No game file, no save file and no decryption tool is, or will be, distributed here.

---

## 9. Legal notice

- This is an **independent, unofficial interoperability tool**. It is not affiliated with,
  endorsed by or connected to any game publisher or developer, Sony, Microsoft, or any runner.
- **"AmericasGame" is a made-up placeholder name.** It is not the title of any real game and
  is not used as anyone's trademark. All trademarks belong to their owners.
- The repository contains **no code, assets, text, keys or files from any game**, only original
  code written for this project.
- It does **not** bypass any copy protection, DRM or console encryption: it only works on saves
  that you already have in decrypted form, and the game's own save data is copied **unchanged**
  (it stays compressed and encrypted exactly as the game wrote it).
- The only values it needs (header layout, a public hash algorithm and its starting value) are
  the minimum required to make your own saves readable by your own copy of the game on another
  platform, i.e. for interoperability. They were found on a legally owned copy, and nothing was
  modified or redistributed.
- You need to own the game. Use it only with your own saves, and at your own risk.
- If you are a rights holder and have a concern, please open an issue and it will be handled
  quickly.
