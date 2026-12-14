"""Standalone Compo Player entries for the curated AmigaVision music folder."""
from pathlib import Path
import re
import shutil
import textwrap
import unicodedata


def amiga_quote(value):
    # AmigaDOS uses asterisk escapes, including inside quoted arguments.
    return '"' + str(value).replace('*', '**').replace('"', '*"').replace('\n', '*N') + '"'


def install_music(launcher, data, content, *, copy_tracks=True):
    category = Path(launcher) / 'Demo Scene.avs' / 'Music.avs'
    if not category.is_dir():
        return 0  # Mini and custom menus opt in by declaring the category.
    source = Path(content) / 'extra_dirs' / 'Music' / '1 AmigaVision Favorites'
    if not source.is_dir():
        raise FileNotFoundError(f'Music category requires {source}')
    tracks = sorted((p for p in source.iterdir() if p.is_file()
                     and p.suffix.lower() in {'.mod', '.ahx'}), key=lambda p: p.name.casefold())
    if not tracks:
        raise ValueError(f'No Compo Player tracks in {source}')
    destination = Path(data) / 'Music' / 'AmigaVision Favorites'
    # This directory and its scripts are generated; discard removed tracks on rebuild.
    shutil.rmtree(category)
    category.mkdir()
    if copy_tracks:
        shutil.rmtree(destination, ignore_errors=True)
        destination.mkdir(parents=True)
    for track in tracks:
        # macOS may return decomposed accents; Amiga scripts need Latin-1.
        name = unicodedata.normalize('NFC', track.name)
        stem = Path(name).stem
        match = re.fullmatch(r'(.+) \((.+)\)', stem)
        title, artist = match.groups() if match else (stem, '')
        # Full title/artist stay in the information panel and Favorites metadata.
        label = title[:30].rstrip()
        if (category / (label + '.run')).exists():
            raise ValueError(f'Duplicate music menu label: {label}')
        runtime = 'DH1:Music/AmigaVision Favorites/' + name
        script = ('; AmigaVision music: Escape returns to the launcher\n'
                  'DH1:Players/CompoPlayer/CoP ' + amiga_quote(runtime)
                  + ' "DH1:Players/CompoPlayer/AmigaVision.ilbm"\n')
        (category / (label + '.run')).write_text(script, encoding='latin-1')
        lines = [*textwrap.wrap(title, 48), artist, '',
                 'Space: Play/Pause  L: Load  Escape: Return']
        (category / (label + '.txt')).write_text(
            '\n'.join(line.center(48).rstrip() for line in lines) + '\n', encoding='latin-1')
        (category / (label + '.tmd')).write_text(title + '\nMusic', encoding='latin-1')
        if copy_tracks:
            shutil.copyfile(track, destination / name)
    print(f' > Music: {len(tracks)} AmigaVision Favorites')
    return len(tracks)
