"""Keep generated launcher menus independent of replaceable runtime executables."""
import os
from pathlib import Path
import shutil
import tempfile

RUNTIME_BINARIES = frozenset({'AVSMenu', 'AVSHelper'})


def remove_add_games_desktop(system):
    """Keep the wizard in Apps while removing its previous desktop shortcut."""
    backdrop = Path(system) / '.backdrop'
    if not backdrop.exists():
        return
    lines = backdrop.read_text(encoding='latin-1').splitlines()
    kept = [line for line in lines if line.casefold() != ':apps/add games']
    if kept != lines:
        backdrop.write_text('\n'.join(kept) + ('\n' if kept else ''), encoding='latin-1')


def is_runtime_binary(relative):
    return str(relative).casefold() in {name.casefold() for name in RUNTIME_BINARIES}


def menu_input_inventory(rows):
    return [row for row in rows if row['is_dir'] or not is_runtime_binary(row['path'])]


def sync_launcher_binaries(source, destination):
    """Refresh even cached trees; replace atomically to avoid changing hardlinks."""
    source, destination = Path(source), Path(destination)
    changed = 0
    for name in sorted(RUNTIME_BINARIES):
        src, dst = source/name, destination/name
        if not src.is_file():
            if dst.is_file() or dst.is_symlink():
                dst.unlink()
                changed += 1
            continue
        if dst.is_file() and src.read_bytes() == dst.read_bytes() and src.stat().st_mode == dst.stat().st_mode:
            continue
        destination.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='.'+name+'.', dir=destination)
        os.close(fd)
        try:
            shutil.copy2(src, temporary)
            os.replace(temporary, dst)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        changed += 1
    return changed
