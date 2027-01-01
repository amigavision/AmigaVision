#!/usr/bin/env python3
"""Generate native MiSTer CD32 launchers and their visual settings."""

import argparse
import os
from pathlib import Path
import re
import shutil
from xml.sax.saxutils import escape, quoteattr

# Keep legacy CD32-*.cfg files from overriding the native preset on upgrades.
PREFIX = "CD32_"
MAX_TOTAL = 30
TRAIL_TRIM_RE = re.compile(r"[ .-_]+$")

# Per-game 5xPAL Overscale VSHIFT mapping
VSHIFT_MAP_RAW = {
    "Arabian Nights": -4,
    "Beavers": 6,
    "Beneath a Steel Sky": 26,
    "Black Viper": 0,
    "Brian the Lion": 1,
    "Brutal Paws of Fury": 14,
    "Brutal Football": 12,
    "Bubba N Stix": 5,
    "Castles II - Siege & Conquest": 0,
    "Chambers of Shaolin": 7,
    "Chaos Engine": 10,
    "D/Generation": 26,
    "Darkseed": 26,
    "Death Mask": 0,
    "Dennis": 6,
    "Diggers": 26,
    "Disposable Hero": 6,
    "Emerald Mines": 1,
    "Exile": 12,
    "Fields of Glory": 26,
    "Fire Force": 0,
    "Flink": 24,
    "Fly Harder": 12,
    "Frontier - Elite II": 0,
    "Fury of the Furries": 4,
    "Global Effect": 26,
    "Guardian": 12,
    "Gulp": 12,
    "Gunship 2000": 20,
    "Heimdall 2": 6,
    "Humans": 26,
    "Impossible Mission 2025": 0,
    "International Karate": 8,
    "James Pond 2 - Robocod": 2,
    "John Barnes European Football": 4,
    "Jungle Strike": 0,
    "Kid Chaos": 26,
    "Labyrinth of Time": 0,
    "Lamborghini American Challenge": 0,
    "Legends": 0,
    "Lotus Trilogy": 2,
    "Marvin's Marvellous Adventure": 0,
    "Nigel Mansell's World Championship": 0,
    "PGA European Tour": 0,
    "Pirates Gold": 20,
    "Projekt Lila": 0,
    "Rise of the Robots": 28,
    "Road Avenger": 8,
    "Roadkill": 24,
    "Ryder Cup by Johnnie Walker": 8,
    "Seven Gates of Jambala": 2,
    "Soccer Kid": 15,
    "Speedball 2": 0,
    "Strip Pot": 0,
    "Subwar 2050": 0,
    "Summer Olympix": 0,
    "Super Street Fighter II Turbo": 0,
    "Surf Ninjas": 0,
    "Syndicate": 8,
    "Theme Park": 12,
    "TimeGal": 24,
    "Top Gear 2": -6,
    "Total Carnage": 9,
    "Trolls": 18,
    "UFO - Enemy Unknown": 30,
    "Vital Light": 18,
    "Whale's Voyage": 0,
    "Wild Cup Soccer": 12,
    "Wing Commander": 26
}

def _norm_title(s: str) -> str:
    """Local normalizer just for 5xPAL logic (no global dependency)."""
    s = re.sub(r"\s*\([^)]*\)", "", s)
    s = re.sub(r"[^A-Za-z0-9]+", " ", s)
    return " ".join(s.lower().split())


VSHIFT_MAP = {_norm_title(title): shift for title, shift in VSHIFT_MAP_RAW.items()}


def make_setname(chd_basename_no_ext: str) -> str:
    """
    Make display setname 'CD32_...' enforcing 30-char total limit,
    while preserving a trailing year ' (YYYY)' if present.
    """
    # Detect trailing year e.g., "Name (1994)"
    m = re.search(r"\s*\((\d{4})\)\s*$", chd_basename_no_ext)
    year_suffix = ""
    if m:
        year_suffix = f" ({m.group(1)})"
        base_no_year = chd_basename_no_ext[:m.start()]
    else:
        base_no_year = chd_basename_no_ext

    # Remove other parenthetical content from the base (but NOT the year suffix)
    base = re.sub(r"\s*\([^)]*\)", "", base_no_year).strip()

    # Compute room for base + optional year within MAX_TOTAL
    room = MAX_TOTAL - len(PREFIX)
    if room < 0:
        room = 0

    # If we have a year suffix, reserve space for it
    if year_suffix:
        room_for_base = max(0, room - len(year_suffix))
    else:
        room_for_base = room

    trimmed_base = base[:room_for_base]
    trimmed_base = TRAIL_TRIM_RE.sub("", trimmed_base)

    if not trimmed_base and room > 0:
        trimmed_base = (base[:room]).rstrip()

    final = PREFIX + trimmed_base + (year_suffix if trimmed_base else "")
    return final[:MAX_TOTAL]


def build_mgl_text(setname: str, filename: str) -> str:
    path = quoteattr(f"AmigaCD32/{filename}")
    return f"""<mistergamedescription>
    <rbf>_computer/minimig</rbf>
    <setname same_dir="1">{escape(setname)}</setname>
    <file delay="1" type="s" index="4" root="games" path={path}/>
</mistergamedescription>
"""


def cd32_output_dir() -> Path:
    """Return the generated CD32 output directory outside the repo when possible."""
    repo_root = Path(__file__).resolve().parent.parent
    avsdest = os.getenv("AVSDEST", "").strip().strip('"').strip("'")
    if avsdest:
        return Path(avsdest).expanduser() / "CD32-Output"
    return repo_root.with_name("AV-Output") / "CD32-Output"


def generate(root: Path, output: Path) -> None:
    games = sorted((root / "AmigaCD32").glob("*.chd"))
    if not games:
        raise FileNotFoundError(f"No CHD filenames under {root / 'AmigaCD32'}")

    content = Path(os.environ["AVSCONTENT"].strip('"').strip("'")).expanduser()
    rom = content / "cd32" / "games" / "AmigaCD32" / "CD32.rom"
    if rom.stat().st_size != 1024 * 1024:
        raise ValueError(f"Expected a combined 1 MiB CD32 ROM at {rom}")
    rom_dir = output / "games" / "Amiga"
    rom_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(rom, rom_dir / "CD32.rom")

    visuals = root.parent / "content" / "distro_mister"
    launchers = output / "_Console" / "_Amiga CD32 Games"
    config = output / "config"
    launchers.mkdir(parents=True, exist_ok=True)
    config.mkdir(exist_ok=True)
    for folder in ("Presets", "Shadow_Masks", "Filters"):
        shutil.copytree(visuals / folder, output / folder, dirs_exist_ok=True)

    for game in games:
        name = make_setname(game.stem)
        launcher = launchers / game.with_suffix(".mgl").name
        launcher.write_text(build_mgl_text(name, game.name), encoding="utf-8")
        for suffix in ("_gamma.cfg", "_scaler.cfg", "_shmask.cfg", "_vadjust.dat"):
            source = visuals / "config" / f"Amiga{suffix}"
            if suffix == "_vadjust.dat":
                shift = VSHIFT_MAP.get(_norm_title(game.stem))
                if shift is not None:
                    source = root / "Offsets" / f"5xPAL{shift}.dat"
            shutil.copyfile(source, config / f"{name}{suffix}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    output = cd32_output_dir()
    generate(Path(__file__).resolve().parent, output)
    if not args.quiet:
        print(f"Generated native CD32 launchers and visual settings in {output}")


if __name__ == "__main__":
    main()
