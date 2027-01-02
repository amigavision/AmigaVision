"""Keep oversized new files out of AV-Content commits."""

import os
from pathlib import Path
import stat
import subprocess

from avs_paths import env_path


LIMIT = 100 * 1024 * 1024


def ignore_large_files(root):
    # A content directory can also be an ordinary folder inside another repo.
    if not (root / ".git").exists():
        return

    names = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=root
    )
    rules = []
    for name in os.fsdecode(names).split("\0"):
        if not name:
            continue
        info = (root / name).lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size <= LIMIT:
            continue
        if "\n" in name or "\r" in name:
            print(f"Cannot represent filename in .gitignore: {name!r}")
            continue
        # Anchor at the checkout root and quote Git glob characters literally.
        literal = "".join("\\" + c if c in "\\*?[ " else c for c in name)
        rules.append("/" + literal)

    if rules:
        ignore = root / ".gitignore"
        existing = ignore.read_bytes() if ignore.exists() else b""
        newline = b"\r\n" if b"\r\n" in existing else b"\n"
        with ignore.open("ab") as out:
            if existing and not existing.endswith(b"\n"):
                out.write(newline)
            for rule in rules:
                out.write(os.fsencode(rule) + newline)
                print(f"AV-Content: ignoring file over 100 MiB: {rule}")


if __name__ == "__main__":
    content = env_path("AVSCONTENT")
    if content:
        ignore_large_files(Path(content))
