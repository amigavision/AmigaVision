# Aleste 3 - experimental WHDLoad v0.1

First hardware-test package for the supplied `ggaleste3.adf`. No catalog entry
or thumbnails are installed yet. The test package contains the complete,
unchanged disk as `Disk.1`, a compiled slave and a generic Workbench icon.

## First test

Extract `Aleste3-WHDLoad-test-v0.1.lha`, open its Aleste3 drawer and double-click
Aleste3.slave. The icon uses WHDLoad with PRELOAD. Alternatively, from a Shell:

```
CD <your path>/Aleste3
WHDLoad Aleste3.slave PRELOAD
```

Requires WHDLoad 17+, OCS-compatible graphics and **1 MB Chip RAM**, plus enough
free memory for WHDLoad and optional disk preloading. The game uses addresses
above $b0000; this prototype does not claim 512 KB compatibility. No external
Kickstart ROM image is required. The adapter bypasses bootblock Exec calls, so
it is intended to be independent of whether the host uses Kickstart 1.3 or 3.1;
both still require hardware testing.

Test the title screen, start play, enter another stage, then press **F10** to
return to the launcher/Workbench. Test on both host Kickstarts if available.
Report the exact WHDLoad requester or the last screen reached if it fails.
The keyboard quit hook is experimental, particularly on a plain 68000.
No save/high-score disk writing has been implemented.

## How it works

- The outer bootblock uses Shrinkler and loads a second bootblock from $da200.
- The second bootblock reads $ea00 bytes from disk offset $400 to $b0000.
- That payload contains a ZX0 depacker at $b0040, reading $b016a and producing
  the main game at $5a550. The supplied payload expands to 260032 bytes.
- The slave loads that payload directly and calls its existing depacker.
- Opcode guards check the supplied version before applying any code patches.
- The synchronous sector reader at $93e8a is redirected to resload_DiskLoad.
  Its interface is D0.w = first sector, D1.w = count, A0 = destination. It
  preserves D1-D7/A0-A6 and returns D0=0 on success, as the original does.
- The game starts at its supervisor entry $94aa6, bypassing the TRAP #0 stub.
- A wrapper for the original VBL handler at $94c2c provides F10 exit and
  acknowledges other keyboard packets. Cache disabling accommodates the game's
  repeated decompression and modification of code/data.

## Static validation

The original disk's SHA256 is:

`62f15d4fe1efa808f464b0fc336583b10f0250f973cbfcea31ac0b9e04141278`

The ten resource groups contain fifteen disk-read records. All fifteen sector
ranges, destinations and the game's rolling data checksums were checked against
the supplied disk. Both the compressed boot/depack addresses and all executable
patch-site signatures were inspected. VASM assembles the slave for 68000 without
warnings. Archive extraction and byte comparisons verify the packaged disk and
slave. **No emulator or hardware gameplay validation has been performed.**

## Rebuild

Use VASM with the official WHDLoad developer Include directory and Amiga NDK
includes (the local AV-Base AsmPro includes also suffice):

```
vasmm68k_mot -quiet -m68000 -Fhunkexe \
  -I/path/to/WHDLoad/Include -I/path/to/NDK/Include_I \
  -o Aleste3.slave build/whdload/aleste3/Aleste3.s
```

This is a game-specific first adapter using the standard WHDLoad disk-image
interface, rather than a universal slave for arbitrary trackloader disks.
