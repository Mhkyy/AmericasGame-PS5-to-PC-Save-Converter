# How it works, and how to do it yourself

This page explains how the AmericasGame save format was understood, so that anyone can
check the converter, improve it, or apply the same method to another game.
("AmericasGame" is a placeholder name. Like the rest of the project, this analysis and this
page were done by Claude, Anthropic's AI; I tested the results in game.)

The goal is **interoperability only**: making your own saves readable by your own copy of the
game on another platform. Nothing here bypasses copy protection or console encryption, and no
game code or data is reproduced.

Nothing here requires the game files to be shared: every step is done on **your own copy**
of the game and **your own saves**. This repository contains no game file and no
decryption tool.

---

## 1. The starting point

You need, for the same game:

- a few **decrypted PS5 saves** (tested: saves exported decrypted with
  [garlic-savemgr](https://github.com/earthonion/garlic-savemgr));
- a few **PC saves** made by the game on PC;
- ideally, saves whose content you know (for example two manual saves made a
  minute apart), because small known differences make comparison much easier.

Tools used: a hex editor (HxD, ImHex...), Python, and for the last part a disassembler
(Ghidra, IDA Free, or Python with `pefile` + `capstone`).

---

## 2. Compare the PS5 and PC files

Put a PS5 save file and a PC save file side by side in the hex editor.

What we saw for AmericasGame:

- Both start with the 4 letters `ASAV`: same container on both platforms.
- The first **0x170 bytes** are a header (names, sizes, a date...). After it, the bytes look
  random: that is the save content, **compressed and encrypted by the game itself**.
- For the same save, that payload is **byte-for-byte identical** on PS5 and PC.
  So there is nothing to decrypt or re-encode: only the header and the files around it differ.
- Header differences: the field at **0x04** is `1` on PS5 and `2` on PC (platform), and
  the 4 bytes at **0x160** change every time anything else in the header changes
  (a checksum).
- The PS5 autosave lives in `sdimg_sce_sdmemory/memory.dat`, padded with zeros. The real size
  is written in the header at **0x168**, so the file is simply cut to that size.

On PC, each save is a folder:

```
<InternalName>~<16 hex digits>/
└── v1/
    ├── 0          the ASAV file (same as on PS5, platform = 2)
    ├── 1          a 296-byte description of the save
    └── manifest   list of the files
```

- The 16 hex digits are the **FNV-1a 64-bit** hash of the internal name (header 0x128).
  It was found by trying common hashes on the name: FNV-1a matched on every save.
- `manifest` is four strings, each prefixed by its length (u32): name, name,
  `Save Game Data`, `Save Game Header`.
- `1` copies several header fields (size, date, version, display name) plus **two 32-bit
  values that change for every save**: two more hashes.

## 3. Black-box tests: one change at a time

Before reading any code, test what the game accepts. Always on a **copy** of your saves,
with a backup of the real save folder.

1. Copy a PS5 save into the PC layout with only the platform byte changed.
   → refused as corrupted: the checksum at 0x160 is checked.
2. Put a PC save's `0` file in another save's folder.
   → the save is hidden from the list: the values in `1` are checked too.
3. Change one byte at a time and note what makes the save corrupted, hidden or fine.

Tests like these tell you **which** values are checked, but not **how** they are computed.
Classic checksums (CRC32, Adler, xxHash, Murmur, FNV...) with every common seed did not match.

## 4. Find the hash in your own copy of the game

The answer is in the game's PC executable. You only read your own installed copy;
nothing is modified or shared.

1. **Find the header code.** The magic `ASAV` plus the platform value are written by the code
   that creates a header. Search the executable's code for the constant `0x41534156` /
   the bytes `41 53 41 56` (and for a 64-bit immediate that contains them).
2. **Follow the callers.** The function that builds the header is called by the save writer
   and by the save loader. In the writer, just before the header is written, a function is
   called on the 0x170-byte header with the field at 0x160 set to zero: that is the checksum.
3. **Recognise the algorithm.** That function is a short loop over the bytes with:
   `h += byte; h += h << 10; h ^= h >> 6;` and after the loop
   `h += h << 3; h ^= h >> 11; h += h << 15;`.
   That is **Bob Jenkins' one-at-a-time hash**, a well-known public algorithm.
   Two details matter:
   - the bytes are read as **signed** values (`movsx`), so bytes ≥ 0x80 are negative;
   - the starting value (seed) for the header is the constant **`0x4BF672ED`**.
4. **Same function, other places.** The same hash is used for the PC `1` file:
   - offset **0x08** = hash of the whole `0` file, seed 0;
   - offset **0x0C** = the same hash applied in a chain (each result is the seed of the next)
     to the `1` file's ranges `0x10–0x18`, `0x24–0x124`, `0x18–0x1C`, `0x1C–0x20`,
     `0x20–0x24`, `0x08–0x0C`. The order was read in the code that writes `1`.

## 5. Check against every sample

A formula is only right if it reproduces **all** real files. The script does exactly that:
on every PS5 and PC save available, the recomputed header checksum, data hash and header hash
were equal to the stored values. Only then was a converted save tried in the game:
it appeared in the list, loaded, and could be saved again.

The converter re-checks everything it writes (`verify`), and its `selftest` checks the hashes
on fake saves generated on the fly.

---

## 6. Reference

### ASAV header (0x170 bytes, little-endian)

| Offset | Size | Field |
| --- | --- | --- |
| 0x000 | 4 | magic `ASAV` |
| 0x004 | 4 | platform: `1` = PS5, `2` = PC |
| 0x008 | 4 | save type |
| 0x00C | 4 | flags |
| 0x014 | 4 | header size (0x170) |
| 0x018 | 4 | header size + stored payload size |
| 0x01C | 4 | total / uncompressed size |
| 0x020 | 4 | Unix timestamp |
| 0x028 | 256 | display name (UTF-16LE) |
| 0x128 | 44 | internal name (ASCII) |
| 0x154 | 4 | game version / progress marker |
| 0x158 | 4 | float |
| 0x15C | 4 | slot index |
| 0x160 | 4 | header checksum |
| 0x168 | 4 | file size |
| 0x170 | ... | payload (copied unchanged) |

### PC `1` file (296 bytes)

| Offset | Size | Field |
| --- | --- | --- |
| 0x00 | 4 | `6` |
| 0x04 | 4 | size of the `0` file |
| 0x08 | 4 | data hash |
| 0x0C | 4 | header hash |
| 0x10 | 8 | timestamp |
| 0x18 | 4 | header 0x154 |
| 0x1C | 4 | header 0x018 |
| 0x20 | 4 | header 0x01C |
| 0x24 | 256 | display name (UTF-16LE) |

### The hash in Python

```python
def one_at_a_time(data: bytes, seed: int = 0) -> int:
    h = seed & 0xFFFFFFFF
    for b in data:
        if b >= 0x80:          # bytes are read as signed values
            b -= 0x100
        h = (h + b) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h
```

### Conversion in one sentence

Cut the PS5 file to its header size, set the platform to 2, recompute the header checksum,
then write it as `0` with a freshly built `1` and `manifest` in
`<InternalName>~<fnv1a64(InternalName)>/v1/`.

---

## 7. Going further

- **PC → PS5** should work the same way in reverse (platform 1, PS5 folder layout), but the
  console must then re-encrypt the save, which is outside the scope of this tool.
- **Other games**: if they use the same `ASAV` container, the same method applies; the seed
  or the `1` layout may differ. Contributions are welcome. Never attach real save files to an
  issue: PS5 save folders contain your console account ID.
