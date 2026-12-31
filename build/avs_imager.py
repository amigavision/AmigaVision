#!/usr/bin/env python3

# AVSImager

# Database fields:
#
# id: Unique title identifier
# title: Full title (displayed in info box)
# title_short: Short title (displayed in list), *used as identifier for favorites feature and SAM integration*
# redundant: Exclude in add_all operations
# preferred_version: Use this version instead if title is fuzzy matched (i.e. not using precise name in yaml config)
# hardware: Hardware the title was originally targeting (OCS, OCS/CD, OCS/CDTV, AGA, AGA/CD, AGA/CD32, etc)
# aga: Title is AGA only (1=true)
# ntsc: Video mode and pixel aspect ratio (blank defaults to PAL)
#   0 = PAL at 50Hz (16:15 PAR @ 4X, 1:1 PAR @ 5X)
#   1 = NTSC at 60Hz (5:6 PAR @ 5X; NTSC crop correction)
#   2 = PAL60 at 60Hz (16:15 PAR @ 4X, 1:1 PAR @ 5X)
#   3 = NTSC50 at 50Hz (5:6 PAR @ 5X; PAL timing, NTSC crop correction)
# scale: Viewport integer scale factor at 1080p (PAL/PAL60: 4-6; NTSC/NTSC50: always 5)
# vshift: Viewport vertical shift (higher value -> screen is shifted up)
#   Expressible range (higher values allowed but have no effect):
#   NTSC-5X: -16 ... 9
#   NTSC-6X: -16 ... 45
#   PAL-4X:  -11 ... 5
#   PAL-5X:  -11 ... 59
#   PAL-6X:  -11 ... 95
# hshift: Viewport horizontal shift (super hires pixels, higher value -> screen is shifted left)
# killaga: Use killaga hack when invoking whdload (1=true)
# gamepad: Controller support (0=default, 1=gamepad, 2=dual-stick)
# lightgun: Title supports light gun (1=true)
# note: Extra prose displayed in the centered info box (without a label)
# issues: Known problems, displayed alongside notes and hack information
# hack: Modification/port information, displayed without a label
# release_date: Release date (YYYY or YYYY-MM-DD)
# country: Country of origin (comma separated list)
# language: Languages supported (comma separated list)
# developer: Developer (comma separated list)
# publisher: Publisher (comma separated list)
# players: Display wording, e.g. "4 Players (2 Simultaneously)"
# slave_args: Extra arguments passed in whdl invokation
# slave_version: WHDL install version (set by avs_index)
# slave_path: Path to WHDL slave in archive (set by avs_index)
# archive_path: th to WHDL install archive (set by avs_index)
# category: Category/genre (only used for demo scene auto-lists at the moment)
# subcategory: Subcategory/genre (only used for demo scene auto-lists at the moment)
# hol_id: Hall of Light ID
# lemon_id: Lemon Amiga ID

import argparse
from avs_runtime_assets import is_runtime_binary, menu_input_inventory, sync_launcher_binaries, remove_add_games_desktop
from av_base_tree import directory_fingerprint, stage_directory, remove_host_files
from avs_migration import migrate_staged_base
from avs_partition_layout import DEFAULT_IMAGE_SIZE_BYTES
from avs_image_update import prepare_plan, PLAN_NAME, format_duration, make_script
import ast
import hashlib
import json
import os
import shutil
import stat as stat_module
import subprocess
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED
from contextlib import contextmanager, nullcontext
from time import perf_counter
from sqlite3 import Connection

import avs_paths as paths
import avs_util as util
from avs_fs import build_pfs, calculate_pfs_partitions, extract_base_image, convert_filename_uae2a, get_base_hdf_cache_dir
from avs_make import count_tree_entries, make_autoentries, make_runscripts, make_tree, reset_warning_state, update_progress, warn_missing_archive
from avs_nsfw import make_nsfw_option, write_screenshot_scripts
from avs_make import report_missing_launcher_images, directory_cache_entries, prepare_menu_ordering
from avs_query import audit_missing_archive_entries, entry_is_notwhdl, get_amiga_whd_dir, get_archive_path, get_entry, get_missing_archive_entry, get_preferred_entry, get_whd_dir, sanitize_entry
from avs_strings import strings
from avs_types import EntryCollection
from datetime import datetime

# -----------------------------------------------------------------------------

@contextmanager
def timed_step(timings, label):
    start = perf_counter()
    try:
        yield
    finally:
        timings.append((label, perf_counter() - start))


def print_timing_summary(timings):
    if not timings:
        return
    total = sum(duration for _, duration in timings)
    print("Build timing summary:")
    for label, duration in timings:
        print("  {:<24} {:>9}".format(label, format_duration(duration)))
    print("  {:<24} {:>9}".format("total", format_duration(total)))

def print_collection_timing_summary(collection):
    if not getattr(collection, "timing", None):
        return
    print("AVS timing detail:")
    for label, duration in sorted(collection.timing.items()):
        print("  {:<24} {:>9}".format(label, format_duration(duration)))


def is_exclusion_key(key: str) -> bool:
    return key in {"Exclude", "_Exclude", "_exclude"}


def collect_excluded_titles(menu) -> set[str]:
    excluded = set()
    if not isinstance(menu, list):
        return excluded
    for item in menu:
        if isinstance(item, list):
            excluded.update(collect_excluded_titles(item))
            continue
        if not isinstance(item, dict):
            continue
        for key, value in item.items():
            if is_exclusion_key(key):
                if isinstance(value, list):
                    for row in value:
                        if isinstance(row, str):
                            excluded.add(row)
                continue
            if isinstance(value, list):
                excluded.update(collect_excluded_titles(value))
    return excluded


def resolve_excluded_entry_ids(db: Connection, excluded_names: set[str]) -> set[str]:
    excluded_ids = set()
    for name in excluded_names:
        entry, pref_entry = get_entry(db, name)
        if entry and entry.get("id"):
            excluded_ids.add(entry["id"].lower())
        if pref_entry and pref_entry.get("id"):
            excluded_ids.add(pref_entry["id"].lower())
    return excluded_ids


def menu_item_is_excluded(name: str, excluded_names: set[str], excluded_ids: set[str], db: Connection, cache: dict[str, bool]) -> bool:
    if name in excluded_names:
        return True
    cached = cache.get(name)
    if cached is not None:
        return cached
    entry, pref_entry = get_entry(db, name)
    entry_ids = set()
    if entry and entry.get("id"):
        entry_ids.add(entry["id"].lower())
    if pref_entry and pref_entry.get("id"):
        entry_ids.add(pref_entry["id"].lower())
    matched = bool(entry_ids & excluded_ids)
    cache[name] = matched
    return matched


def prune_excluded_titles(menu, excluded_names: set[str], db: Connection, excluded_ids: set[str], match_cache: dict[str, bool] | None = None):
    if not isinstance(menu, list):
        return menu
    if match_cache is None:
        match_cache = {}
    pruned = []
    for item in menu:
        if isinstance(item, str):
            if not menu_item_is_excluded(item, excluded_names, excluded_ids, db, match_cache):
                pruned.append(item)
            continue
        if isinstance(item, list):
            nested = prune_excluded_titles(item, excluded_names, db, excluded_ids, match_cache)
            if nested:
                pruned.append(nested)
            continue
        if not isinstance(item, dict):
            pruned.append(item)
            continue
        next_item = {}
        for key, value in item.items():
            if is_exclusion_key(key):
                continue
            if isinstance(value, dict):
                if any(value.get(k) for k in ('divider', 'file', 'favorites', 'exit')):
                    next_item[key] = dict(value)
                    continue
                if menu_item_is_excluded(key, excluded_names, excluded_ids, db, match_cache):
                    continue
                next_item[key] = value
                continue
            if isinstance(value, list):
                nested = prune_excluded_titles(value, excluded_names, db, excluded_ids, match_cache)
                # Explicit empty folders reserve positions for generated indexes
                # and shared options. Only remove folders emptied by exclusions.
                if nested or not value or key in {"image", "note", "ordering", "rank", "hidden", "label"}:
                    next_item[key] = nested
                continue
            next_item[key] = value
        if next_item:
            pruned.append(next_item)
    return pruned

# -----------------------------------------------------------------------------

def fingerprint_file(path: str) -> dict:
    stat = os.stat(path)
    return {
        "path": os.path.abspath(path),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }

def walk_tree_stats(path):
    """Read each entry's metadata once and reuse scandir's directory entries."""
    def visit(relative):
        try:
            with os.scandir(os.path.join(path, relative)) as scan:
                entries = [(entry.name, entry.stat(), entry.is_symlink()) for entry in scan]
        except FileNotFoundError:
            if not relative:
                return
            raise
        dirs = sorted((row for row in entries if stat_module.S_ISDIR(row[1].st_mode)), key=lambda row: row[0])
        files = sorted((row for row in entries if not stat_module.S_ISDIR(row[1].st_mode)), key=lambda row: row[0])
        yield relative, dirs, files
        for name, _, symlink in dirs:
            if not symlink:
                yield from visit(os.path.join(relative, name))
    yield from visit("")


def fingerprint_tree(path: str, workers=1) -> list[dict]:
    if workers > 1:
        return parallel_tree_inventory(path, workers)
    return [
        {"path": os.path.join(relative, name), "is_dir": stat_module.S_ISDIR(st.st_mode),
         "size": st.st_size, "mtime_ns": st.st_mtime_ns}
        for relative, dirs, files in walk_tree_stats(path)
        for name, st, _ in dirs + files
    ]


def ordered_inventory(rows):
    """Restore the legacy traversal order after a sparse update, in memory."""
    children = {}
    for row in rows:
        children.setdefault(os.path.dirname(row["path"]), []).append(row)
    def visit(parent):
        entries = children.get(parent, [])
        dirs = sorted((r for r in entries if r["is_dir"]), key=lambda r: r["path"])
        files = sorted((r for r in entries if not r["is_dir"]), key=lambda r: r["path"])
        yield from dirs
        yield from files
        for row in dirs:
            yield from visit(row["path"])
    return list(visit(""))


def parallel_tree_inventory(path, workers=4):
    """Overlap metadata I/O across directories, then restore stable ordering."""
    def scan(relative):
        rows, dirs = [], []
        try:
            with os.scandir(os.path.join(path, relative)) as entries:
                for entry in entries:
                    st = entry.stat()
                    is_dir = stat_module.S_ISDIR(st.st_mode)
                    name = os.path.join(relative, entry.name)
                    rows.append({"path": name, "is_dir": is_dir,
                                 "size": st.st_size, "mtime_ns": st.st_mtime_ns})
                    if is_dir and not entry.is_symlink():
                        dirs.append(name)
        except FileNotFoundError:
            if relative:
                raise
        return rows, dirs
    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(scan, "")}
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                records, dirs = future.result()
                rows.extend(records)
                pending.update(pool.submit(scan, name) for name in dirs)
    return ordered_inventory(rows)


def hash_payload(payload) -> str:
    return hashlib.sha1(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

def build_or_reuse_hires_launcher(avs_path, hires_path, collection, workspace_state, append_delta=None, source_trees=None, single_image=False):
    from avs_hires_cache import sync_hires_tree
    cache_path = Path(hires_path).parent.parent / '.hires-launcher-cache'
    # The previous tree waits outside DH1 while layers are merged into medium.
    # Publish by rename on the same filesystem, without a second full copy.
    outputs = sync_hires_tree(avs_path, cache_path, collection, str(cache_path) + '.files.json', single_image=single_image)
    util.rm_path(hires_path)
    os.replace(cache_path, hires_path)
    Path(str(cache_path) + '.active').unlink(missing_ok=True)
    report_missing_launcher_images(avs_path, hires_path, collection, hires_files=outputs)
    workspace_state.pop('hires_cache_key', None)
    workspace_state.pop('hires_output_fingerprint', None)


def remove_launcher_resolution_options(avs_path, collection):
    """A single-resolution build has no alternate launcher to switch to."""
    options = Path(avs_path) / 'Options.avs'
    for label in ('Launcher Res     High', 'Launcher Res     Medium'):
        for asset in options.glob(label + '.*'):
            asset.unlink()
    if options.is_dir():
        cache = directory_cache_entries(str(options),
                                        [p.name for p in options.iterdir() if p.is_dir()],
                                        [p.name for p in options.iterdir() if p.is_file()],
                                        collection.path_sort_rank)
        (options / '.dir').write_text(str(len(cache)) + '\n' +
                                      '\n'.join(convert_filename_uae2a(row) for row in cache) + '\n',
                                      encoding='latin-1', errors='replace')


def publish_medium_only_launcher(avs_path, data_path, collection):
    """Publish the single launcher at the boot script's canonical AVS path."""
    for asset in (Path(avs_path)/'Options.avs').glob('Launcher Refresh *kHz.*'):
        asset.unlink()
    remove_launcher_resolution_options(avs_path, collection)
    destination = Path(data_path) / 'AVS'
    util.rm_path(str(destination))
    os.rename(avs_path, destination)


def fingerprint_python_defs(path: str, names: list[str]) -> str:
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
    lines = source.splitlines()
    tree = ast.parse(source, filename=path)
    wanted = set(names)
    found = []
    for node in tree.body:
        node_name = getattr(node, "name", None)
        if node_name in wanted and hasattr(node, "lineno") and hasattr(node, "end_lineno"):
            segment = "\n".join(lines[node.lineno - 1:node.end_lineno])
            found.append((node_name, segment))
            continue
        if isinstance(node, ast.Assign):
            target_names = [target.id for target in node.targets if isinstance(target, ast.Name)]
            for target_name in target_names:
                if target_name in wanted and hasattr(node, "lineno") and hasattr(node, "end_lineno"):
                    segment = "\n".join(lines[node.lineno - 1:node.end_lineno])
                    found.append((target_name, segment))
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_name = node.target.id
            if target_name in wanted and hasattr(node, "lineno") and hasattr(node, "end_lineno"):
                segment = "\n".join(lines[node.lineno - 1:node.end_lineno])
                found.append((target_name, segment))
    found.sort(key=lambda item: item[0])
    return hash_payload({
        "path": path,
        "defs": found,
        "missing": sorted(wanted - {name for name, _ in found}),
    })

AVS_TREE_BEHAVIOR_FINGERPRINT = hash_payload([
    fingerprint_file("build/avs_artwork.py"),
    "launcher-on-DH1-hires-default-v2",
    fingerprint_file('build/avs_ecs.py'),
    fingerprint_file('configs/ecs-preferred-versions.json'),
    fingerprint_python_defs("build/avs_make.py", ["prepare_menu_ordering", "make_tree", "make_divider", "make_menu_item", "directory_cache_entries", "make_entries", "make_entry", "make_autoentries", "make_runscripts", "make_runscript", "AVS_INFO_WIDTH", "AVS_INFO_HEIGHT", "make_note", "metadata_system", "metadata_blocks", "metadata_date", "metadata_wrap", "balanced_wrap", "wrap_note"]),
    fingerprint_python_defs("build/avs_query.py", ["get_entry", "get_missing_archive_entry", "get_missing_archive_entry_by_id", "get_preferred_entry", "name_is_fuzzy", "get_runscript_paths", "get_amiga_whd_dir", "get_whd_slavename", "entry_is_notwhdl"]),
    fingerprint_python_defs("build/avs_compositor.py", ["compose", "out_iff"]),
])

ARCHIVE_TREE_BEHAVIOR_FINGERPRINT = hash_payload([
    fingerprint_python_defs("build/avs_imager.py", ["get_archive_extract_cache_dir", "get_unique_archive_entries", "extract_entry", "extract_entries"]),
    fingerprint_python_defs("build/avs_query.py", ["get_archive_path", "get_amiga_whd_dir", "entry_is_notwhdl"]),
])

PFS_PARTITION_BEHAVIOR_FINGERPRINT = hash_payload([
    fingerprint_file("build/avs_runtime_assets.py"),
    fingerprint_file("build/avs_search.py"),
    "launcher-on-DH1-hires-default-v2",
    fingerprint_python_defs("build/avs_fs.py", ["get_pfs_free_mb", "calculate_pfs_partitions", "build_pfs"]),
    fingerprint_file("build/avs_partition_layout.py"),
    fingerprint_python_defs("build/avs_util.py", ["get_dir_size"]),
])

AUTOENTRIES_BEHAVIOR_FINGERPRINT = hash_payload([
    fingerprint_file("build/avs_artwork.py"),
    fingerprint_python_defs("build/avs_make.py", ["make_autoentries", "make_entry", "make_image", "wrap_note", "AVS_INFO_WIDTH", "AVS_INFO_HEIGHT", "make_note", "metadata_system", "metadata_blocks", "metadata_date", "metadata_wrap", "balanced_wrap"]),
    fingerprint_python_defs("build/avs_query.py", ["has_english_language", "get_languages", "get_publishers", "get_countries"]),
    fingerprint_python_defs("build/avs_strings.py", ["strings"]),
    fingerprint_python_defs("build/avs_compositor.py", ["compose", "out_iff"]),
])

def get_avs_tree_cache_state(menu, db_path: str, base_avs: str, runscript_template_path: str, config_file: str, args) -> dict:
    return {
        "menu": hash_payload(menu),
        "db": hash_payload(fingerprint_file(db_path)),
        "base_avs": hash_payload(menu_input_inventory(fingerprint_tree(base_avs))),
        "runscript_template": hash_payload(fingerprint_file(runscript_template_path)),
        "args": hash_payload({
            "all_games": bool(args.all_games),
            "all_demos": bool(args.all_demos),
            "all_demoscene": bool(args.all_demoscene),
            "auto_lists": bool(args.auto_lists),
            "chipset_profile": getattr(args, "chipset_profile", "any"),
            "ecs_workspace": paths.tmp() if getattr(args, "chipset_profile", "any") == "ecs" else None,
        }),
        "behavior": AVS_TREE_BEHAVIOR_FINGERPRINT,
    }

def append_input_state(db, cache_state, source_trees=None):
    """Keep row identities independently of the SQLite container's mtime."""
    assets = {}
    for root in ("data/img", "data/img_highres", "data/avs-highres"):
        rows = []
        for relative, dirs, files in walk_tree_stats(root):
            for name, st, _ in dirs + files:
                path = os.path.join(relative, name)
                rows.append({"path": path, "is_dir": stat_module.S_ISDIR(st.st_mode),
                             "size": st.st_size, "mtime_ns": st.st_mtime_ns})
            for name, st, _ in files:
                if root == "data/avs-highres" and is_runtime_binary(os.path.join(relative, name)):
                    continue
                assets[os.path.join(root, relative, name)] = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
        if source_trees is not None and root != "data/img":
            source_trees[root] = rows
    return {
        "inputs": {"append_version": 1, **{k: v for k, v in cache_state.items() if k != "db"}},
        "rows": {row["id"]: hash_payload(dict(row)) for row in db.execute("SELECT * FROM titles")},
        "archive_inputs": {row["id"]: fingerprint_file(util.path(paths.titles(), row["archive_path"]))
                           if row["archive_path"] and util.is_file(util.path(paths.titles(), row["archive_path"])) else None
                           for row in db.execute("SELECT id, archive_path FROM titles")},
        "preferences": [row[0].strip().lower() for row in db.execute("SELECT preferred_version FROM titles WHERE preferred_version IS NOT NULL")],
        "assets": assets,
    }


def append_only_ids(previous, current, menu, reasons=None):
    """Reject changes that could alter an existing title or curated lookup."""
    def reject(reason):
        if reasons is not None:
            reasons.append(reason)
        return None

    # Native scripts are refreshed after cache reuse. Their edits need not
    # invalidate menu trees or block title additions.
    previous_inputs = {k: v for k, v in (previous or {}).get("inputs", {}).items()
                       if k != "native_runscripts"}
    if not previous or previous_inputs != current["inputs"]:
        changed = [key for key, value in current["inputs"].items()
                   if previous_inputs.get(key) != value]
        return reject("launcher inputs changed: " + ", ".join(changed))
    if any(current["rows"].get(k) != v for k, v in previous["rows"].items()):
        return reject("existing database entries changed or were removed")
    if any(current["archive_inputs"].get(k) != v for k, v in previous.get("archive_inputs", {}).items()):
        return reject("existing archives changed or were removed")
    if any(current["assets"].get(k) != v for k, v in previous["assets"].items()):
        return reject("existing artwork changed or was removed")
    added = set(current["rows"]) - set(previous["rows"])
    if added.intersection(previous.get("preferences", [])):
        return reject("a new title changes an existing preferred-version link")
    for path in set(current["assets"]) - set(previous["assets"]):
        stem = Path(path).stem.lower()
        if not any(stem == i.lower() or stem.startswith(i.lower() + "-") for i in added):
            return reject("new artwork is not confined to the added titles")
    # Use SQLite LIKE itself, including its wildcard/case rules. Checking only
    # the added IDs avoids repeating thousands of searches over the full DB.
    from sqlite3 import connect
    from avs_query import get_entry_lookup_patterns
    with connect(":memory:") as lookup:
        lookup.execute("CREATE TABLE additions (id TEXT)")
        lookup.executemany("INSERT INTO additions VALUES (?)", [(i,) for i in added])
        for name in iter_requested_menu_names(menu):
            for pattern in [name.lower()] + get_entry_lookup_patterns(name.lower()):
                if lookup.execute("SELECT 1 FROM additions WHERE id LIKE ? LIMIT 1", (pattern,)).fetchone():
                    return reject("a new title matches an existing curated lookup")
    return added


def merge_new_tree(source, destination, reject_runs=False):
    """Preflight before any writes; Amiga names are case insensitive."""
    files = [p for p in Path(source).rglob("*") if p.is_file()]
    directories = {}
    for p in files:
        target = Path(destination) / p.relative_to(source)
        if reject_runs and (p.suffix == ".run" or p.relative_to(source).parts[0] in {"Run", "RunQuiet"}):
            parent = target.parent
            if parent not in directories:
                directories[parent] = {n.name.casefold() for n in parent.iterdir()} if parent.is_dir() else set()
            if target.name.casefold() in directories[parent]:
                return False
    util.copytree(str(source), str(destination))
    return True


def try_append_launcher(db, args, menu, previous, current, clone_path, avs_path,
                        collection, runscript_template, workspace_state):
    if args.chipset_profile != "any" or not util.is_dir(avs_path):
        return None
    reasons = []
    added = append_only_ids(previous, current, menu, reasons)
    if added is None:
        print(" > Incremental launcher append unavailable: " + "; ".join(reasons))
    if added is None or not restore_workspace_avs_collection_snapshot(clone_path, collection):
        return None
    selected = EntryCollection()
    if args.all_games:
        add_all(db, selected, "Game")
    if args.all_demos:
        add_all(db, selected, "Demo", exclude_subcategories=["Disk Magazine", "Slide Show"])
    if args.all_demoscene:
        add_all(db, selected, "Demo")
    # Sanitation/preferred resolution must leave every existing auto entry intact.
    if any(i not in collection.by_id and i not in added for i in selected.by_id):
        return None
    delta = EntryCollection()
    delta.by_id = {i: e for i, e in selected.by_id.items() if i not in collection.by_id}
    with tempfile.TemporaryDirectory(prefix="avs-append-", dir=clone_path) as temporary:
        medium = util.path(temporary, "medium")
        util.make_dir(medium)
        if args.all_games or args.all_demos or args.all_demoscene or args.auto_lists:
            make_autoentries(delta, medium, games=args.all_games | args.auto_lists,
                             demos=args.all_demos | args.all_demoscene | args.auto_lists)
        make_runscripts(delta, medium, template=runscript_template)
        # Persist invalidation before touching the reusable tree. An interruption
        # must force a full rebuild, never reuse a partially appended workspace.
        workspace_state.pop("append_inputs", None)
        workspace_state.pop("avs_cache_key", None)
        save_workspace_state(clone_path, workspace_state)
        if not merge_new_tree(medium, avs_path, reject_runs=True):
            return None
        snapshot_path = util.path(temporary, "collection.json")
        save_collection_snapshot(snapshot_path, delta)
        with open(snapshot_path) as source:
            snapshot = relativize_collection_snapshot(json.load(source), medium)
        merge_collection_snapshot(snapshot, collection, avs_path)
    print(" > Appended {} selected title(s); preserved existing launcher entries".format(len(delta.by_id)))
    return delta


def get_avs_tree_cache_key(cache_state: dict) -> str:
    return hash_payload(cache_state)

def get_avs_tree_state_path() -> str:
    return util.path(paths.cache(), "avs-tree", "last-run.json")

def get_workspace_state_path(clone_path: str) -> str:
    return util.path(clone_path, ".workspace-state.json")

def get_workspace_avs_collection_path(clone_path: str) -> str:
    return util.path(clone_path, ".workspace-avs-collection.json")

def load_workspace_state(clone_path: str) -> dict:
    state_path = get_workspace_state_path(clone_path)
    if not util.is_file(state_path):
        return {}
    with open(state_path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_workspace_state(clone_path: str, state: dict) -> None:
    state_path = get_workspace_state_path(clone_path)
    util.make_dir(os.path.dirname(state_path))
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, sort_keys=True, separators=(",", ":"))

def restore_workspace_avs_collection_snapshot(clone_path: str, collection: EntryCollection) -> bool:
    snapshot_path = get_workspace_avs_collection_path(clone_path)
    if not util.is_file(snapshot_path):
        return False
    load_collection_snapshot(snapshot_path, collection)
    return True

def save_workspace_avs_collection_snapshot(clone_path: str, collection: EntryCollection) -> None:
    save_collection_snapshot(get_workspace_avs_collection_path(clone_path), collection)

def report_avs_tree_cache_miss(cache_state: dict) -> None:
    state_path = get_avs_tree_state_path()
    if not util.is_file(state_path):
        print(" > AVS Cache Miss: no prior cache state")
        return
    with open(state_path, "r", encoding="utf-8") as f:
        previous = json.load(f)
    changed = [name for name, digest in cache_state.items() if previous.get(name) != digest]
    if changed:
        print(" > AVS Cache Miss:", ", ".join(changed))
    else:
        print(" > AVS Cache Miss: cache payload missing")

def save_avs_tree_state(cache_state: dict) -> None:
    state_path = get_avs_tree_state_path()
    util.make_dir(os.path.dirname(state_path))
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(cache_state, f, sort_keys=True, separators=(",", ":"))

def prune_cache_root(cache_root: str, keep_dirs=None, keep_files=None) -> None:
    if not util.is_dir(cache_root):
        return
    keep_dir_names = set(keep_dirs or [])
    keep_file_names = set(keep_files or [])
    for name in os.listdir(cache_root):
        path = util.path(cache_root, name)
        if name.endswith(".tmp"):
            util.rm_path(path)
            continue
        if util.is_dir(path):
            if name not in keep_dir_names:
                util.rm_path(path)
            continue
        if keep_files is not None and util.is_file(path) and name not in keep_file_names:
            util.rm_path(path)

def prune_interrupted_cache_artifacts() -> None:
    cache_root = paths.cache()
    for relpath in [
        "avs-tree",
        "avs-subtree",
        "avs-auto",
        "archive-tree",
        "archive-extract",
        "base-hdf",
        "pfs-partitions",
    ]:
        root = util.path(cache_root, relpath)
        if not util.is_dir(root):
            continue
        for name in os.listdir(root):
            if name.endswith(".tmp"):
                util.rm_path(util.path(root, name))

def prune_build_caches(
    base_hdf_cache_dir: str | None,
    avs_cache_key: str,
    menu_subtree_cache_keys: list[str],
    autoentries_cache_key: str | None,
    archive_tree_cache_key: str | None,
    archive_extract_cache_keys: set[str],
    pfs_partition_cache_key: str | None,
) -> None:
    cache_root = paths.cache()

    base_hdf_keep = []
    if base_hdf_cache_dir:
        base_hdf_keep.append(os.path.basename(base_hdf_cache_dir))
    prune_cache_root(util.path(cache_root, "base-hdf"), keep_dirs=base_hdf_keep)

    avs_tree_keep = [avs_cache_key]
    avs_tree_state = os.path.basename(get_avs_tree_state_path())
    prune_cache_root(util.path(cache_root, "avs-tree"), keep_dirs=avs_tree_keep, keep_files=[avs_tree_state])

    prune_cache_root(util.path(cache_root, "avs-subtree"), keep_dirs=menu_subtree_cache_keys)

    auto_keep = [autoentries_cache_key] if autoentries_cache_key else []
    prune_cache_root(util.path(cache_root, "avs-auto"), keep_dirs=auto_keep)

    archive_tree_keep = [archive_tree_cache_key] if archive_tree_cache_key else []
    prune_cache_root(util.path(cache_root, "archive-tree"), keep_dirs=archive_tree_keep)

    prune_cache_root(util.path(cache_root, "archive-extract"), keep_dirs=sorted(archive_extract_cache_keys))

    pfs_keep = [pfs_partition_cache_key + ".json"] if pfs_partition_cache_key else []
    prune_cache_root(util.path(cache_root, "pfs-partitions"), keep_files=pfs_keep)

def get_avs_tree_cache_paths(cache_key: str) -> tuple[str, str]:
    cache_root = util.path(paths.cache(), "avs-tree", cache_key)
    return (
        util.path(cache_root, "AVS"),
        util.path(cache_root, "collection.json"),
    )

def load_collection_snapshot(path: str, collection: EntryCollection) -> None:
    with open(path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    collection.image_entries = snapshot.get("image_entries", {})
    collection.by_id = {entry["id"]: entry for entry in snapshot.get("entries", [])}
    collection.path_sort_rank = {k: int(v) for k, v in snapshot.get("path_sort_rank", {}).items()}
    collection.path_ids = {
        (row[0], row[1])
        for row in snapshot.get("path_ids", [])
        if isinstance(row, list) and len(row) == 2
    }

def save_collection_snapshot(path: str, collection: EntryCollection) -> None:
    util.make_dir(os.path.dirname(path))
    snapshot = {
        "image_entries": collection.image_entries,
        "entries": list(collection.by_id.values()),
        "path_sort_rank": collection.path_sort_rank,
        "path_ids": sorted([list(row) for row in collection.path_ids]),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, sort_keys=True, separators=(",", ":"))

def relativize_collection_snapshot(snapshot: dict, root_path: str) -> dict:
    normalized_root = os.path.abspath(root_path)
    rel_snapshot = {
        "image_entries": snapshot.get("image_entries", {}),
        "entries": snapshot.get("entries", []),
        "path_sort_rank": {},
        "path_ids": [],
    }
    for path, rank in snapshot.get("path_sort_rank", {}).items():
        rel_snapshot["path_sort_rank"][os.path.relpath(path, normalized_root)] = int(rank)
    for row in snapshot.get("path_ids", []):
        if isinstance(row, list) and len(row) == 2:
            rel_snapshot["path_ids"].append([row[0], os.path.relpath(row[1], normalized_root)])
    return rel_snapshot

def merge_collection_snapshot(snapshot: dict, collection: EntryCollection, root_path: str | None = None) -> None:
    collection.image_entries.update(snapshot.get("image_entries", {}))
    normalized_root = os.path.abspath(root_path) if root_path else None
    for entry in snapshot.get("entries", []):
        if isinstance(entry, dict) and entry.get("id"):
            collection.by_id[entry["id"]] = entry
    for path, rank in snapshot.get("path_sort_rank", {}).items():
        merged_path = util.path(normalized_root, path) if normalized_root else path
        collection.path_sort_rank[merged_path] = int(rank)
    for row in snapshot.get("path_ids", []):
        if isinstance(row, list) and len(row) == 2:
            merged_path = util.path(normalized_root, row[1]) if normalized_root else row[1]
            collection.path_ids.add((row[0], merged_path))

def restore_avs_tree_cache(cache_key: str, amiga_avs_path: str, collection: EntryCollection) -> bool:
    cache_avs_path, cache_collection_path = get_avs_tree_cache_paths(cache_key)
    if not util.is_dir(cache_avs_path) or not util.is_file(cache_collection_path):
        return False
    util.rm_path(amiga_avs_path)
    util.clone_tree(cache_avs_path, amiga_avs_path)
    load_collection_snapshot(cache_collection_path, collection)
    return True

def restore_avs_collection_snapshot(cache_key: str, collection: EntryCollection) -> bool:
    _, cache_collection_path = get_avs_tree_cache_paths(cache_key)
    if not util.is_file(cache_collection_path):
        return False
    load_collection_snapshot(cache_collection_path, collection)
    return True

def save_avs_tree_cache(cache_key: str, amiga_avs_path: str, collection: EntryCollection) -> None:
    cache_avs_path, cache_collection_path = get_avs_tree_cache_paths(cache_key)
    cache_root = os.path.dirname(cache_avs_path)
    tmp_root = cache_root + ".tmp"
    util.rm_path(tmp_root)
    util.make_dir(tmp_root)
    util.clone_tree(amiga_avs_path, util.path(tmp_root, "AVS"))
    save_collection_snapshot(util.path(tmp_root, "collection.json"), collection)
    util.rm_path(cache_root)
    os.rename(tmp_root, cache_root)

def supports_top_level_menu_cache(menu) -> bool:
    try:
        items = flatten_top_level_menu_items(menu)
    except ValueError:
        return False
    for item in items:
        if not (isinstance(item, dict) and len(item) == 1):
            return False
    return True

def flatten_top_level_menu_items(menu) -> list:
    if not isinstance(menu, list):
        raise ValueError("menu is not a list")
    items = []
    for item in menu:
        if isinstance(item, list):
            for nested in item:
                if not isinstance(nested, dict):
                    raise ValueError("nested top-level item is not a dict")
                items.append(nested)
        else:
            if not isinstance(item, dict):
                raise ValueError("top-level item is not a dict")
            items.append(item)
    return items

def get_menu_subtree_cache_paths(cache_key: str) -> tuple[str, str]:
    cache_root = util.path(paths.cache(), "avs-subtree", cache_key)
    return (
        util.path(cache_root, "AVS"),
        util.path(cache_root, "collection.json"),
    )

def get_menu_subtree_cache_state(item, index: int, db_path: str, base_avs: str, runscript_template_path: str, args) -> dict:
    return {
        "index": index,
        "item": hash_payload(item),
        "db": hash_payload(fingerprint_file(db_path)),
        "base_avs": hash_payload(menu_input_inventory(fingerprint_tree(base_avs))),
        "runscript_template": hash_payload(fingerprint_file(runscript_template_path)),
        "args": hash_payload({
            "all_games": bool(args.all_games),
            "all_demos": bool(args.all_demos),
            "all_demoscene": bool(args.all_demoscene),
            "auto_lists": bool(args.auto_lists),
            "chipset_profile": getattr(args, "chipset_profile", "any"),
            "ecs_workspace": paths.tmp() if getattr(args, "chipset_profile", "any") == "ecs" else None,
        }),
        "behavior": AVS_TREE_BEHAVIOR_FINGERPRINT,
    }

def get_menu_subtree_cache_key(cache_state: dict) -> str:
    return hash_payload(cache_state)

def restore_menu_subtree_cache(cache_key: str, amiga_avs_path: str, collection: EntryCollection) -> bool:
    cache_avs_path, cache_collection_path = get_menu_subtree_cache_paths(cache_key)
    if not util.is_dir(cache_avs_path) or not util.is_file(cache_collection_path):
        return False
    util.clone_tree(cache_avs_path, amiga_avs_path)
    with open(cache_collection_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    merge_collection_snapshot(snapshot, collection, amiga_avs_path)
    return True

def save_menu_subtree_cache(cache_key: str, subtree_avs_path: str, collection: EntryCollection) -> None:
    cache_avs_path, cache_collection_path = get_menu_subtree_cache_paths(cache_key)
    cache_root = os.path.dirname(cache_avs_path)
    tmp_root = cache_root + ".tmp"
    util.rm_path(tmp_root)
    util.make_dir(tmp_root)
    util.clone_tree(subtree_avs_path, util.path(tmp_root, "AVS"))
    rel_snapshot = relativize_collection_snapshot({
        "image_entries": collection.image_entries,
        "entries": list(collection.by_id.values()),
        "path_sort_rank": collection.path_sort_rank,
        "path_ids": [list(row) for row in collection.path_ids],
    }, subtree_avs_path)
    with open(util.path(tmp_root, "collection.json"), "w", encoding="utf-8") as f:
        json.dump(rel_snapshot, f, sort_keys=True, separators=(",", ":"))
    util.rm_path(cache_root)
    os.rename(tmp_root, cache_root)

def build_top_level_menu_with_cache(
    db: Connection,
    collection: EntryCollection,
    amiga_avs_path: str,
    menu,
    db_path: str,
    base_avs: str,
    runscript_template_path: str,
    args,
    runscript_template: str,
    verbose: bool,
) -> None:
    items = flatten_top_level_menu_items(menu)
    restored_count = 0
    built_count = 0
    for index, item in enumerate(items):
        cache_key = get_menu_subtree_cache_key(
            get_menu_subtree_cache_state(item, index, db_path, base_avs, runscript_template_path, args)
        )
        restored = restore_menu_subtree_cache(cache_key, amiga_avs_path, collection)
        if restored:
            restored_count += 1
            collection.progress_current += count_tree_entries([item])
            update_progress(collection, verbose)
            continue
        # Menu subtrees are small and short-lived. Keep them on the native Mac
        # filesystem: exFAT's macOS driver can leave Unicode entries/AppleDouble
        # files behind during TemporaryDirectory cleanup. TMPDIR is also on the
        # selected distro drive, so explicitly bypass it on macOS.
        subtree_temp_dir = "/private/tmp" if sys.platform == "darwin" else paths.tmp()
        with tempfile.TemporaryDirectory(prefix="avs-subtree-", dir=subtree_temp_dir) as subtree_root:
            subtree_collection = EntryCollection()
            make_tree(db, subtree_collection, subtree_root, [item], template=runscript_template, verbose=verbose)
            util.clone_tree(subtree_root, amiga_avs_path)
            merge_collection_snapshot(relativize_collection_snapshot({
                "image_entries": subtree_collection.image_entries,
                "entries": list(subtree_collection.by_id.values()),
                "path_sort_rank": subtree_collection.path_sort_rank,
                "path_ids": [list(row) for row in subtree_collection.path_ids],
            }, subtree_root), collection, amiga_avs_path)
            collection.progress_current += count_tree_entries([item])
            update_progress(collection, verbose)
            save_menu_subtree_cache(cache_key, subtree_root, subtree_collection)
            built_count += 1
    if verbose:
        print("")
        print(" > Configured-menu sections: {} reused from cache, {} built".format(restored_count, built_count))

# -----------------------------------------------------------------------------

def get_archive_tree_cache_state(entries) -> dict:
    archive_keys = []
    for entry in entries:
        arc_path = get_archive_path(entry)
        if not arc_path:
            archive_keys.append({"id": entry.get("id", ""), "missing": True})
            continue
        archive_keys.append({
            "id": entry.get("id", ""),
            "cache": os.path.basename(get_archive_extract_cache_dir(arc_path, entry) or ""),
            "whd_dir": get_amiga_whd_dir(entry) or "",
        })
    return {
        "archives": hash_payload(sorted(archive_keys, key=lambda row: row["id"])),
        "behavior": ARCHIVE_TREE_BEHAVIOR_FINGERPRINT,
    }

def archive_entry_states(entries):
    result = {}
    for entry in entries:
        archive = get_archive_path(entry)
        result[entry["id"]] = {
            "cache": get_archive_extract_cache_dir(archive, entry) if archive else None,
            "destination": get_amiga_whd_dir(entry),
        }
    return result


def try_append_archives(clone_path, entries, current, workspace_state):
    previous = workspace_state.get("archive_entries")
    if (not previous or workspace_state.get("archive_behavior") != ARCHIVE_TREE_BEHAVIOR_FINGERPRINT
            or not Path(clone_path, "DH1", "WHD").is_dir()
            or any(current.get(i) != value for i, value in previous.items())):
        return False
    added = [entry for entry in entries if entry["id"] not in previous]
    with tempfile.TemporaryDirectory(prefix="archive-append-", dir=clone_path) as temporary:
        extract_entries(temporary, added, verbose=True)
        source = Path(temporary, "DH1", "WHD")
        target = Path(clone_path, "DH1", "WHD")
        if source.is_dir():
            # Archives can contain additional top-level files. Check actual
            # extraction results, including non-WHDLoad titles, before merging.
            names = {}
            for item in source.rglob("*"):
                if not item.is_file():
                    continue
                destination = target / item.relative_to(source)
                parent = destination.parent
                if parent not in names:
                    names[parent] = {p.name.casefold() for p in parent.iterdir()} if parent.is_dir() else set()
                if destination.name.casefold() in names[parent]:
                    return False
            workspace_state.pop("archive_entries", None)
            workspace_state.pop("archive_tree_cache_key", None)
            save_workspace_state(clone_path, workspace_state)
            util.copytree(str(source), str(target))
    print(" > Appended {} archive(s); preserved existing extracted files".format(len(added)))
    return True


def get_archive_tree_cache_key(cache_state: dict) -> str:
    return hash_payload(cache_state)

def get_archive_tree_cache_path(cache_key: str) -> str:
    return util.path(paths.cache(), "archive-tree", cache_key, "WHD")

def restore_archive_tree_cache(cache_key: str, clone_path: str) -> bool:
    cache_path = get_archive_tree_cache_path(cache_key)
    if not util.is_dir(cache_path):
        return False
    util.clone_tree(cache_path, util.path(clone_path, "DH1", "WHD"))
    return True

def save_archive_tree_cache(cache_key: str, clone_path: str) -> None:
    source_path = util.path(clone_path, "DH1", "WHD")
    if not util.is_dir(source_path):
        return
    cache_path = get_archive_tree_cache_path(cache_key)
    cache_root = os.path.dirname(cache_path)
    tmp_root = cache_root + ".tmp"
    util.rm_path(tmp_root)
    util.make_dir(tmp_root)
    util.clone_tree(source_path, util.path(tmp_root, "WHD"))
    util.rm_path(cache_root)
    os.rename(tmp_root, cache_root)

def get_menu_subtree_cache_keys(menu, db_path: str, base_avs: str, runscript_template_path: str, args) -> list[str]:
    items = flatten_top_level_menu_items(menu)
    return [
        get_menu_subtree_cache_key(
            get_menu_subtree_cache_state(item, index, db_path, base_avs, runscript_template_path, args)
        )
        for index, item in enumerate(items)
    ]

def get_pfs_partition_cache_state(
    base_hdf_cache_dir: str,
    menu_subtree_cache_keys: list[str],
    autoentries_cache_key: str | None,
    archive_tree_cache_key: str,
    layer_sources: list[tuple[str, str]],
    add_dirs: list[str] | None,
    base_avs: str = "data/avs",
) -> dict:
    layers = []
    for src_dir, dst in layer_sources:
        layers.append({
            "src": os.path.abspath(src_dir),
            "dst": dst,
            "tree": hash_payload(fingerprint_tree(src_dir)),
        })
    extra_dirs = []
    for spec in add_dirs or []:
        src_dir, dst = spec.split("::", 1)
        extra_dirs.append({
            "src": os.path.abspath(src_dir),
            "dst": dst,
            "tree": hash_payload(fingerprint_file(src_dir) if util.is_file(src_dir) else fingerprint_tree(src_dir)),
        })
    return {
        "base_hdf_cache_dir": base_hdf_cache_dir,
        "menu_subtrees": menu_subtree_cache_keys,
        "autoentries_cache_key": autoentries_cache_key or "",
        "archive_tree_cache_key": archive_tree_cache_key,
        "layers": layers,
        "launcher_binaries": hash_payload([
            fingerprint_file(str(Path(root)/name))
            for root in dict.fromkeys((base_avs, "data/avs-highres", "data/avs-ecs", "data/avs-ecs-medres"))
            for name in ("AVSMenu", "AVSHelper") if (Path(root)/name).is_file()
        ]),
        "hires_assets": hash_payload([fingerprint_tree("data/avs-highres"), fingerprint_tree("data/img_highres")]),
        "hires_behavior": fingerprint_python_defs("build/avs_make.py", ["make_hires_tree", "make_hires_artwork"]),
        "hires_encoder": [fingerprint_file("build/repair_hires_palettes.py"), fingerprint_file("build/iff_ilbm.py")],
        "ecs_medres_assets": hash_payload(fingerprint_tree("data/avs-ecs-medres")),
        "ecs_medres_encoder": [fingerprint_file("build/avs_ecs_medres.py"), fingerprint_file("build/ecs_palette.py")],
        "extra_dirs": extra_dirs,
        "behavior": PFS_PARTITION_BEHAVIOR_FINGERPRINT,
    }

def get_pfs_partition_cache_key(cache_state: dict) -> str:
    return hash_payload(cache_state)

def get_add_dirs_cache_state(add_dirs: list[str] | None) -> list[dict]:
    state = []
    for spec in add_dirs or []:
        src_dir, dst = spec.split("::", 1)
        state.append({
            "src": os.path.abspath(src_dir),
            "dst": dst,
            "tree": hash_payload(fingerprint_file(src_dir) if util.is_file(src_dir) else fingerprint_tree(src_dir)),
        })
    return state

def get_add_dirs_destinations(add_dirs: list[str] | None) -> list[str]:
    destinations = []
    for spec in add_dirs or []:
        _, dst = spec.split("::", 1)
        destinations.append(dst)
    return destinations

def count_files_in_tree(path: str) -> int:
    total = 0
    for _, _, files in os.walk(path):
        total += sum(1 for name in files if name != ".DS_Store")
    return total

def print_add_dir_progress(src_dir: str, verbose: bool, prefix: str = "    > ") -> None:
    if util.is_file(src_dir):
        if verbose:
            print("{}{} (file)".format(prefix, os.path.basename(src_dir)))
        return
    entries = sorted(os.listdir(src_dir), key=str.casefold)
    top_dirs = [name for name in entries if util.is_dir(util.path(src_dir, name))]
    top_files = [name for name in entries if util.is_file(util.path(src_dir, name)) and name != ".DS_Store"]

    for index, name in enumerate(top_dirs, start=1):
        src_path = util.path(src_dir, name)
        if verbose:
            print("{}{}. {} ({} files)".format(prefix, index, name, count_files_in_tree(src_path)))

    file_offset = len(top_dirs)
    for index, name in enumerate(top_files, start=1):
        if verbose:
            print("{}{}. {} (file)".format(prefix, file_offset + index, name))

def copy_add_dir_with_progress(src_dir: str, dest: str, verbose: bool, *, independent=False) -> None:
    if util.is_file(src_dir):
        util.make_dir(os.path.dirname(dest))
        shutil.copy2(src_dir, dest)
        print_add_dir_progress(src_dir, verbose)
        return
    entries = sorted(os.listdir(src_dir), key=str.casefold)
    top_dirs = [name for name in entries if util.is_dir(util.path(src_dir, name))]
    top_files = [name for name in entries if util.is_file(util.path(src_dir, name)) and name != ".DS_Store"]

    util.make_dir(dest)

    print_add_dir_progress(src_dir, verbose)

    for name in top_dirs:
        src_path = util.path(src_dir, name)
        dest_path = util.path(dest, name)
        util.clone_tree(src_path, dest_path, independent=independent)

    for name in top_files:
        src_path = util.path(src_dir, name)
        dest_path = util.path(dest, name)
        shutil.copy2(src_path, dest_path)

def remove_ignored_host_files(path: str) -> None:
    remove_host_files(path)

def get_pfs_partition_cache_path(cache_key: str) -> str:
    return util.path(paths.cache(), "pfs-partitions", cache_key + ".json")

def restore_pfs_partition_cache(cache_key: str, workspace_state: dict) -> list[tuple[str, int]] | None:
    candidates = []
    cache_path = get_pfs_partition_cache_path(cache_key)
    if util.is_file(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            candidates.append(json.load(f))
    if workspace_state.get("pfs_partition_cache_key") == cache_key:
        candidates.append(workspace_state.get("pfs_partitions"))
    for raw_partitions in candidates:
        if not isinstance(raw_partitions, list) or not raw_partitions:
            continue
        parsed = []
        for row in raw_partitions:
            if isinstance(row, dict) and "name" in row and "cyls" in row:
                parsed.append((str(row["name"]), int(row["cyls"])))
        if parsed:
            return parsed
    return None

def save_pfs_partition_cache(cache_key: str, partitions: list[tuple[str, int]], workspace_state: dict) -> None:
    raw_partitions = [{"name": name, "cyls": cyls} for name, cyls in partitions]
    cache_path = get_pfs_partition_cache_path(cache_key)
    util.make_dir(os.path.dirname(cache_path))
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(raw_partitions, f, sort_keys=True, separators=(",", ":"))
    workspace_state["pfs_partition_cache_key"] = cache_key
    workspace_state["pfs_partitions"] = raw_partitions

AUTO_ROOT_DIR_KEYS = [
    "allgames",
    "allgames_year",
    "allgames_nonenglish",
]

AUTO_SCENE_DIR_KEYS = [
    "demos",
    "demos_country",
    "demos_group",
    "demos_year",
    "demos_cracktro",
    "demos_intro",
    "diskmags",
    "diskmags_date",
    "musicdisks",
    "musicdisks_year",
    "slideshows",
]

AUTO_NONENGLISH_DIR_KEYS = [
    "unique_nonenglish",
]

def get_autoentries_cache_paths(cache_key: str) -> tuple[str, str]:
    cache_root = util.path(paths.cache(), "avs-auto", cache_key)
    return (
        util.path(cache_root, "AVS"),
        util.path(cache_root, "collection.json"),
    )

def get_autoentries_cache_state(collection: EntryCollection, args) -> dict:
    entries = sorted([entry for entry in collection.by_id.values() if isinstance(entry, dict) and entry.get("id")], key=lambda e: e["id"])
    return {
        "entries": hash_payload(entries),
        "args": hash_payload({
            "all_games": bool(args.all_games),
            "all_demos": bool(args.all_demos),
            "all_demoscene": bool(args.all_demoscene),
            "auto_lists": bool(args.auto_lists),
            "chipset_profile": getattr(args, "chipset_profile", "any"),
            "ecs_workspace": paths.tmp() if getattr(args, "chipset_profile", "any") == "ecs" else None,
        }),
        "behavior": AUTOENTRIES_BEHAVIOR_FINGERPRINT,
    }

def get_autoentries_cache_key(cache_state: dict) -> str:
    return hash_payload(cache_state)

def get_autoentries_generated_relpaths() -> list[str]:
    relpaths = []
    for key in AUTO_ROOT_DIR_KEYS:
        name = strings["dirs"][key]
        relpaths.extend([name + ".avs", name + ".txt", name + ".iff"])
    scene_root = strings["dirs"]["scene"] + ".avs"
    scene_name = strings["dirs"]["scene"]
    relpaths.extend([scene_name + ".txt", scene_name + ".iff"])
    for key in AUTO_SCENE_DIR_KEYS:
        name = strings["dirs"][key]
        relpaths.extend([
            util.path(scene_root, name + ".avs"),
            util.path(scene_root, name + ".txt"),
            util.path(scene_root, name + ".iff"),
        ])
    nonenglish_root = strings["dirs"]["allgames_nonenglish"] + ".avs"
    for key in AUTO_NONENGLISH_DIR_KEYS:
        name = strings["dirs"][key]
        relpaths.extend([
            util.path(nonenglish_root, name + ".avs"),
            util.path(nonenglish_root, name + ".txt"),
            util.path(nonenglish_root, name + ".iff"),
        ])
    return relpaths

def is_autoentries_relpath(relpath: str) -> bool:
    normalized = relpath.replace("\\", "/")
    for candidate in get_autoentries_generated_relpaths():
        candidate_norm = candidate.replace("\\", "/")
        if normalized == candidate_norm or normalized.startswith(candidate_norm + "/"):
            return True
    return False

def collect_autoentries_tree_snapshot(avs_path: str, dest_root: str) -> None:
    for relpath in get_autoentries_generated_relpaths():
        source_path = util.path(avs_path, relpath)
        if util.is_dir(source_path):
            util.clone_tree(source_path, util.path(dest_root, relpath))
        elif util.is_file(source_path):
            util.make_dir(os.path.dirname(util.path(dest_root, relpath)))
            shutil.copy2(source_path, util.path(dest_root, relpath))

def extract_autoentries_collection_delta(avs_path: str, before_path_ids: set, before_sort_rank: dict, collection: EntryCollection) -> dict:
    delta_path_ids = []
    for entry_id, path in sorted(collection.path_ids - before_path_ids):
        relpath = os.path.relpath(path, avs_path)
        if is_autoentries_relpath(relpath):
            delta_path_ids.append([entry_id, relpath])
    delta_sort_rank = {}
    for path, rank in collection.path_sort_rank.items():
        if before_sort_rank.get(path) == rank:
            continue
        relpath = os.path.relpath(path, avs_path)
        if is_autoentries_relpath(relpath):
            delta_sort_rank[relpath] = int(rank)
    return {
        "entries": [],
        "image_entries": {path: entry_id for path, entry_id in collection.image_entries.items() if is_autoentries_relpath(path)},
        "path_ids": delta_path_ids,
        "path_sort_rank": delta_sort_rank,
    }

def restore_autoentries_cache(cache_key: str, amiga_avs_path: str, collection: EntryCollection) -> bool:
    cache_avs_path, cache_collection_path = get_autoentries_cache_paths(cache_key)
    if not util.is_dir(cache_avs_path) or not util.is_file(cache_collection_path):
        return False
    util.clone_tree(cache_avs_path, amiga_avs_path)
    with open(cache_collection_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    merge_collection_snapshot(snapshot, collection, amiga_avs_path)
    return True

def save_autoentries_cache(cache_key: str, amiga_avs_path: str, collection_delta: dict) -> None:
    cache_avs_path, cache_collection_path = get_autoentries_cache_paths(cache_key)
    cache_root = os.path.dirname(cache_avs_path)
    tmp_root = cache_root + ".tmp"
    util.rm_path(tmp_root)
    util.make_dir(tmp_root)
    collect_autoentries_tree_snapshot(amiga_avs_path, util.path(tmp_root, "AVS"))
    with open(util.path(tmp_root, "collection.json"), "w", encoding="utf-8") as f:
        json.dump(collection_delta, f, sort_keys=True, separators=(",", ":"))
    util.rm_path(cache_root)
    os.rename(tmp_root, cache_root)

# -----------------------------------------------------------------------------

def make_clone_progress_lines(clone_path: str) -> list[str]:
    stats_paths = [
        ("DH0", util.path(clone_path, "DH0")),
        ("DH1/AVS", util.path(clone_path, "DH1", "AVS")),
        ("DH1/AVS-MedRes", util.path(clone_path, "DH1", "AVS-MedRes")),
        ("DH1/Music", util.path(clone_path, "DH1", "Music")),
    ]
    whd_stats_paths = [
        ("DH1/WHD/D", util.path(clone_path, "DH1", "WHD", "D")),
        ("DH1/WHD/G", util.path(clone_path, "DH1", "WHD", "G")),
        ("DH1/WHD/M", util.path(clone_path, "DH1", "WHD", "M")),
        ("DH1/WHD/N", util.path(clone_path, "DH1", "WHD", "N")),
    ]
    lines = [
        "Clone payload summary:",
        "  Stage                    Files   Dirs   Size",
    ]
    for label, path in stats_paths:
        if util.is_dir(path):
            stats = util.get_tree_stats(path)
            lines.append(
                "  {:<22} {:>7} {:>6} {:>8}".format(
                    label,
                    stats["files"],
                    stats["dirs"],
                    util.format_bytes(stats["bytes"]),
                )
            )
    lines.append("")
    lines.append("  WHD subdirectories:")
    lines.append("  Stage                    Files   Dirs   Size")
    for label, path in whd_stats_paths:
        if util.is_dir(path):
            stats = util.get_tree_stats(path)
            lines.append(
                "  {:<22} {:>7} {:>6} {:>8}".format(
                    label,
                    stats["files"],
                    stats["dirs"],
                    util.format_bytes(stats["bytes"]),
                )
            )
    lines.append("")
    lines.append("Amiga clone stages:")
    lines.append("  DH0")
    lines.append("  WHD (D, G, M, N)")
    lines.append("  Music")
    return lines

def write_clone_progress(clone_path: str, lines=None) -> None:
    with open(util.path(clone_path, "clone-progress"), mode="w", encoding="latin-1", errors="replace") as f:
        f.write("\n".join(lines if lines is not None else make_clone_progress_lines(clone_path)) + "\n")

def inject_clone_progress(clone_script_path: str, clone_path: str, lines=None) -> None:
    progress_block = "\n".join('echo "{}"'.format(line.replace('"', "'")) for line in (lines if lines is not None else make_clone_progress_lines(clone_path)))
    with open(clone_script_path, "r", encoding="latin-1", errors="replace") as f:
        script = f.read()
    script = script.replace(
        'if exists tmp:clone-progress\n  type tmp:clone-progress\nendif',
        progress_block
    )
    with open(clone_script_path, "w", encoding="latin-1", errors="replace") as f:
        f.write(script)

# -----------------------------------------------------------------------------

def add_all(db: Connection, c: EntryCollection, category: str, exclude_subcategories=None) -> None:
    if getattr(db, 'ecs_selector', None):
        for row in db.execute('SELECT * FROM titles WHERE category=? AND (redundant IS NULL OR redundant="")', (category,)):
            entry = db.ecs_selector.resolve(row['id'])
            if entry and not any((entry.get('subcategory') or '').lower().startswith(s.lower())
                                 for s in (exclude_subcategories or [])):
                c.by_id[entry['id']] = entry
        return
    for r in db.cursor().execute('SELECT * FROM titles WHERE category=? AND (redundant IS NULL OR redundant="")', (category,)):
        entry = sanitize_entry(r)
        if not entry and r["archive_path"]:
            archive_path = r["archive_path"]
            archive_full_path = util.path(paths.titles(), archive_path)
            if not util.is_file(archive_full_path):
                warn_missing_archive(r["title_short"] or r["id"], archive_path)
        preferred_entry = get_preferred_entry(db, entry)
        if entry:
            if exclude_subcategories:
                exclude_entry = False
                for subcategory in exclude_subcategories:
                    if entry.get("subcategory", "").lower().startswith(subcategory.lower()): exclude_entry = True
                if not exclude_entry:
                    c.by_id[entry["id"]] = entry
            else:
                c.by_id[entry["id"]] = entry
        if preferred_entry:
            if exclude_subcategories:
                exclude_entry = False
                for subcategory in exclude_subcategories:
                    if preferred_entry.get("subcategory", "").lower().startswith(subcategory.lower()): exclude_entry = True
                if not exclude_entry:
                    c.by_id[preferred_entry["id"]] = preferred_entry
            else:
                c.by_id[preferred_entry["id"]] = preferred_entry

def iter_requested_menu_names(node):
    if isinstance(node, str):
        yield node
        return
    if isinstance(node, list):
        for item in node:
            yield from iter_requested_menu_names(item)
        return
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"image", "note", "ordering", "rank", "hidden", "label"}:
                continue
            if isinstance(value, dict):
                if not any(value.get(k) for k in ('divider', 'informational', 'file', 'favorites', 'exit')):
                    yield key
            else:
                yield from iter_requested_menu_names(value)

def audit_missing_archives(db: Connection, menu, args) -> None:
    names = list(iter_requested_menu_names(menu))
    requested, missing_rows = audit_missing_archive_entries(db, names)
    for name in names:
        missing_entry = requested.get(name)
        if missing_entry:
            warn_missing_archive(name, missing_entry["archive_path"])

    categories: list[tuple[str, list[str] | None]] = []
    if args.all_games:
        categories.append(("Game", None))
    if args.all_demos:
        categories.append(("Demo", ["Disk Magazine", "Slide Show"]))
    if args.all_demoscene:
        categories.append(("Demo", None))

    for category, exclude_subcategories in categories:
        for row in missing_rows:
            if row['category'] != category or row['redundant'] not in (None, ''):
                continue
            if exclude_subcategories:
                subcategory = (row["subcategory"] or "").lower()
                if any(subcategory.startswith(excluded.lower()) for excluded in exclude_subcategories):
                    continue
            warn_missing_archive(row["title_short"] or row["id"], row["archive_path"])


def get_archive_extract_cache_dir(arc_path: str, entry) -> str | None:
    stat = os.stat(arc_path)
    key_source = "|".join([
        os.path.abspath(arc_path),
        str(stat.st_size),
        str(stat.st_mtime_ns),
        entry.get("id", ""),
        entry.get("slave_dir", ""),
        "notwhdl" if entry_is_notwhdl(entry) else "whdl",
        "lha-extract-v2",  # Skip archive root entries; invalidate older extracts.
    ])
    key = hashlib.sha1(key_source.encode("utf-8")).hexdigest()
    return util.path(paths.cache(), "archive-extract", key)

def get_unique_archive_entries(entries):
    seen = set()
    unique = []
    for entry in entries:
        archive_path = entry.get("archive_path")
        if not archive_path or archive_path in seen:
            continue
        seen.add(archive_path)
        unique.append(entry)
    return unique

def get_archive_extract_cache_keys(entries) -> set[str]:
    keys = set()
    for entry in get_unique_archive_entries(entries):
        arc_path = get_archive_path(entry)
        if not arc_path:
            continue
        cache_dir = get_archive_extract_cache_dir(arc_path, entry)
        if cache_dir:
            keys.add(os.path.basename(cache_dir))
    return keys

def extract_entries(clone_path, entries, verbose=False, use_cache=True, *, isolate=False):
    pending = get_unique_archive_entries(entries)
    total = len(pending)
    if total == 0:
        return

    max_workers = min(4, os.cpu_count() or 1, total)
    if max_workers <= 1:
        for done, entry in enumerate(pending, start=1):
            if verbose:
                print("\r > Extracting archives [{}/{}]".format(done, total), end="", flush=True)
            extract_entry(clone_path, entry, use_cache=use_cache, isolate=isolate)
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(extract_entry, clone_path, entry, use_cache=use_cache, isolate=isolate) for entry in pending]
            done = 0
            for future in as_completed(futures):
                future.result()
                done += 1
                if verbose:
                    print("\r > Extracting archives [{}/{}]".format(done, total), end="", flush=True)
    if verbose and total > 0:
        print("")

def extract_entry(clone_path, entry, use_cache=True, *, isolate=False):
    arc_path = get_archive_path(entry)
    if not arc_path:
        print(" > WARNING: archive not found for", entry["id"])
    else:
        dest = get_whd_dir(clone_path, entry)
        cache_dir = get_archive_extract_cache_dir(arc_path, entry) if use_cache else None
        if cache_dir and util.is_dir(cache_dir):
            util.clone_tree(cache_dir, dest)
            return

        extracted_path = dest
        if cache_dir:
            util.make_dir(os.path.dirname(cache_dir))
            extracted_path = cache_dir + ".tmp"
            util.rm_path(extracted_path)

        # The native fallback clears its output. Isolate each uncached archive
        # before merging it into a drawer shared by several titles.
        extraction = (tempfile.TemporaryDirectory(prefix=".archive-", dir=clone_path)
                      if isolate else nullcontext(extracted_path))
        with extraction as scratch:
            util.lha_extract(arc_path, scratch)
            if not entry_is_notwhdl(entry):
                info_path = util.path(scratch, entry["slave_dir"] + ".info")
                if util.is_file(info_path):
                    os.remove(info_path)
            if isolate:
                shutil.copytree(scratch, dest, dirs_exist_ok=True, copy_function=shutil.move)
            elif cache_dir:
                util.rm_path(cache_dir)
                os.rename(scratch, cache_dir)
                util.clone_tree(cache_dir, dest)

# -----------------------------------------------------------------------------
# command line interface

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-c", "--config", dest="config_file", required=True, metavar="FILE", type=lambda x: util.argparse_is_file(parser, x),  help="configuration file")
    parser.add_argument("-o", "--out-dir", dest="out_dir", metavar="FILE", type=lambda x: util.argparse_is_dir(parser, x),  help="output directory")
    parser.add_argument("--no-build-cache", action="store_true", help="build directly without reading or saving reusable build trees")
    parser.add_argument("--prepare-only", action="store_true", help="finish DH0 and DH1 without making an image")
    parser.add_argument("--stage-id", help="identify a completed preparation for downstream packaging")
    parser.add_argument("--incremental", action="store_true", help="prepare a transactional incremental Amiberry image update")
    parser.add_argument("--image-size-bytes", type=int, default=DEFAULT_IMAGE_SIZE_BYTES,
                        help="maximum whole-image size in decimal bytes (default: %(default)s bytes; 0 sizes to payload)")
    parser.add_argument("--boot-extra-bytes", type=int, default=0,
                        help="additional mandatory DH0 reserve in decimal bytes (default: 0; fixed-size images may reclaim optional reserve space)")
    base_source = parser.add_mutually_exclusive_group()
    base_source.add_argument("-b", "--base-hdf", dest="base_hdf", metavar="FILE", help="use a legacy base HDF instead of the native base directory")
    base_source.add_argument("--base-dir", metavar="DIR", help="native base directory (default: AVSBASE or sibling AV-Base checkout)")
    parser.add_argument("-a", "--avs-dir", dest="avs_dir", metavar="FILE", type=lambda x: util.argparse_is_dir(parser, x),  help="AVS configuration directory")
    parser.add_argument("-d", "--add-dir", dest="add_dirs", action="append", help="add a directory or file to the Amiga filesystem (example '~/Amiga/Music::DH1:Music')")

    parser.add_argument("--all-games", dest="all_games", action="store_true", default=False, help="include all games")
    parser.add_argument("--all-demos", dest="all_demos", action="store_true", default=False, help="include all demos")
    parser.add_argument("--all-demoscene", dest="all_demoscene", action="store_true", default=False, help="include all demo scene content")
    parser.add_argument("--auto-lists", dest="auto_lists", action="store_true", default=False, help="create automatic lists")
    parser.add_argument("--only-avs-tree", dest="only_avs_tree", action="store_true", default=False, help="only generate AVS tree")
    parser.add_argument('--chipset-profile', choices=['any', 'ecs'], default='any', help='Select compatible canonical versions for the build')
    launcher_profile = parser.add_mutually_exclusive_group()
    launcher_profile.add_argument('--medium-resolution-only', action='store_true',
                        help='ship only the medium-resolution launcher at Data:AVS (Mini)')
    launcher_profile.add_argument('--single-image-hires', action='store_true',
                        help='ship only hi-res AVS with one screenshot per title, preferring slot 3 (Mini)')
    parser.add_argument('--temp-dir', help='Override the temporary workspace after .env has loaded')

    
    print("Build started: ")
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    try:
        paths.verify()
        args = parser.parse_args()
        if args.prepare_only and (args.only_avs_tree or args.incremental or not args.no_build_cache):
            parser.error("--prepare-only requires --no-build-cache and a full, non-incremental preparation")
        if args.stage_id is not None and (args.only_avs_tree or not args.stage_id.isalnum()):
            parser.error("--stage-id requires a full preparation and an alphanumeric ID")
        if args.image_size_bytes < 0 or args.boot_extra_bytes < 0:
            raise ValueError("Image size and DH0 reserve must be nonnegative")
        if (args.medium_resolution_only or args.single_image_hires) and args.chipset_profile == 'ecs':
            raise ValueError('Single-resolution launcher modes cannot be combined with the ECS profile')
        if args.temp_dir:
            os.environ['AVSTEMP'] = os.path.abspath(args.temp_dir)
        elif args.chipset_profile == 'ecs':
            os.environ['AVSTEMP'] = paths.tmp() + '-ECS'
        if args.chipset_profile == 'ecs':
            os.environ['AVSCACHEGEN'] = 'ecs'
            if not Path('data/img_ecs').is_dir():
                raise FileNotFoundError('Static ECS artwork missing; run make ecs-artwork first')
        timings = []

        db_path = "data/db/titles.sqlite3"
        if args.prepare_only:
            util.make_dir(paths.tmp())
            db_path = util.path(paths.tmp(), "titles.sqlite3")
        with timed_step(timings, "db setup"):
            db = util.get_db(True, db_path)
            collection = EntryCollection()
            if args.chipset_profile == 'ecs':
                from avs_ecs import ECSSelector, ECSDatabase, make_sanitizer
                overrides = json.loads(Path('configs/ecs-preferred-versions.json').read_text())
                sanitize_ecs = make_sanitizer(sanitize_entry)
                selector = ECSSelector(db.execute('SELECT * FROM titles'), sanitize_ecs, overrides)
                selector.report.extend(sanitize_ecs.excluded)
                selector.write_report(util.path(paths.cache(), 'ecs-selection-report.json'))
                ambiguous = [r for r in selector.report if r['status'] == 'ambiguous']
                if ambiguous:
                    raise ValueError('Ambiguous ECS fallback families; curate configs/ecs-preferred-versions.json: ' + ', '.join(r['title'] for r in ambiguous))
                db = ECSDatabase(db, selector)

        if args.out_dir:
            out_dir = args.out_dir

        clone_path = paths.tmp()
        amiga_boot_path = util.path(clone_path, "DH0")
        amiga_data_path = util.path(clone_path, "DH1")
        amiga_avs_path = util.path(amiga_data_path, "AVS" if args.chipset_profile == "ecs" else "AVS-MedRes")
        util.make_dir(clone_path)
        workspace_state = {} if args.no_build_cache else load_workspace_state(clone_path)
        workspace_state.pop("completed_stage", None)
        independent = bool(args.stage_id or args.prepare_only)
        if not args.no_build_cache:
            prune_interrupted_cache_artifacts()

        data_dir = "data"
        if not util.is_dir(data_dir):
            raise IOError("data dir not found ({})".format(data_dir))

        # parse configuration
        config_dir = os.path.dirname(args.config_file)
        config_base_name = os.path.splitext(os.path.basename(args.config_file))[0]

        runscript_template_path = util.path(config_dir, config_base_name) + ".runscript"
        if not util.is_file(runscript_template_path):
            raise IOError("run script template not found ({})".format(runscript_template_path))

        with timed_step(timings, "parse config"):
            print("Parsing menu...")
            menu = util.yaml_load(args.config_file)
            if not isinstance(menu, list):
                raise ValueError("config file not a list ({})".format(args.config_file))
            excluded_titles = sorted(collect_excluded_titles(menu))
            if excluded_titles:
                excluded_title_set = set(excluded_titles)
                excluded_entry_ids = resolve_excluded_entry_ids(db, excluded_title_set)
                print(" > Excluding {} Mini title(s) from config ({} resolved IDs)".format(len(excluded_titles), len(excluded_entry_ids)))
                menu = prune_excluded_titles(menu, excluded_title_set, db, excluded_entry_ids)
            menu = prepare_menu_ordering(menu)
            with open(runscript_template_path, 'r') as f:
                runscript_template = f.read()

        # Native DH0 is authoritative; legacy HDF input remains an explicit override.
        base_hdf = None
        base_directory = None if args.base_hdf else os.path.abspath(args.base_dir or paths.base())
        if base_directory:
            if not util.is_dir(base_directory):
                raise IOError("native base directory not found ({}); clone AV-Base alongside AmigaVision or set AVSBASE".format(base_directory))
            base_hdf_state = {
                "base_hdf": base_directory,
                "base_hdf_cache_dir": "native-v1-" + directory_fingerprint(base_directory),
            }
        else:
            base_hdf = args.base_hdf
            if not util.is_file(base_hdf):
                raise IOError("base HDF not found ({})".format(base_hdf))
            base_hdf_state = {
                "base_hdf": os.path.abspath(base_hdf),
                "base_hdf_cache_dir": get_base_hdf_cache_dir(base_hdf),
            }

        with timed_step(timings, "workspace init"):
            with timed_step(timings, "workspace cleanup"):
                if workspace_state.get("base_hdf") != base_hdf_state["base_hdf"] or workspace_state.get("base_hdf_cache_dir") != base_hdf_state["base_hdf_cache_dir"]:
                    util.rm_path(amiga_boot_path)
                    workspace_state.pop("avs_cache_key", None)
                    workspace_state.pop("archive_tree_cache_key", None)
            with timed_step(timings, "workspace prepare"):
                util.make_dir(amiga_boot_path)

        if not args.only_avs_tree:
            with timed_step(timings, "stage base directory" if base_directory else "extract base hdf"):
                util.rm_path(amiga_boot_path)
                if base_directory:
                    print("Staging native base directory: {}".format(base_directory))
                    stage_directory(base_directory, amiga_boot_path)
                else:
                    print("Extracting base HDF image: {}".format(base_hdf))
                    used_cache = extract_base_image(base_hdf, amiga_boot_path, use_cache=not args.no_build_cache)
                    if used_cache:
                        print(" > Using cached base HDF unpack")
                workspace_state["base_hdf"] = base_hdf_state["base_hdf"]
                workspace_state["base_hdf_cache_dir"] = base_hdf_state["base_hdf_cache_dir"]

        # Old base images and workspaces may still contain system-disk launchers.
        # Rebuild them on DH1 instead of retaining a second, stale copy on DH0.
        migrate_staged_base(amiga_boot_path)
        # A published system image must ask about its display on first boot.
        Path(amiga_boot_path, 'Prefs/Env-Archive/Prefs/AVSLauncherFrequency').unlink(missing_ok=True)
        Path(amiga_boot_path, 'Prefs/Env-Archive/Prefs/AVSResolutionSetup').unlink(missing_ok=True)
        for launcher_name in ("AGS", "AGS2", "AGS-MedRes", "AGS-HiRes"):
            util.rm_path(util.path(amiga_boot_path, launcher_name))
            util.rm_path(util.path(amiga_data_path, launcher_name))
        for launcher_name in ("AVS", "AVS-MedRes", "AVS-HiRes"):
            util.rm_path(util.path(amiga_boot_path, launcher_name))

        # Preserve the existing hi-res files outside DH1 while shared layers
        # use AVS as their staging name. Subsequent runs only rename this tree.
        if args.chipset_profile == 'any' and not args.medium_resolution_only:
            from avs_hires_cache import preserve_hires_tree
            preserve_hires_tree(Path(amiga_data_path) / 'AVS',
                                Path(clone_path) / '.hires-launcher-cache')
        if args.medium_resolution_only:
            util.rm_path(util.path(clone_path, '.hires-launcher-cache'))
            for suffix in ('.active', '.files.json'):
                Path(clone_path, '.hires-launcher-cache' + suffix).unlink(missing_ok=True)

        # Remove obsolete destinations before base layers populate AVS again.
        util.rm_path(util.path(amiga_data_path, "AVS"))
        # Remove the obsolete high-resolution destination from reused workspaces.
        util.rm_path(util.path(amiga_data_path, "AVS-HiRes"))

        # copy base AVS config
        print("Building AVS menus...")
        base_avs = args.avs_dir
        if not base_avs:
            base_avs = util.path("data", "avs")
        if not util.is_dir(base_avs):
            raise IOError("configuration directory not found ({})".format(base_avs))
        print(" > Launcher assets: {}".format(base_avs))
        print(" > Menu configuration: {}".format(args.config_file))

        avs_cache_state = get_avs_tree_cache_state(menu, db_path, base_avs, runscript_template_path, args.config_file, args)
        avs_cache_key = get_avs_tree_cache_key(avs_cache_state)
        hires_source_trees = {}
        with timed_step(timings, "check entry changes"):
            current_append_inputs = append_input_state(db, avs_cache_state, hires_source_trees) if args.chipset_profile == "any" else None
        append_delta = None
        if not args.no_build_cache and workspace_state.get("avs_cache_key") != avs_cache_key and current_append_inputs:
            with timed_step(timings, "append launcher entries"):
                append_delta = try_append_launcher(
                    db, args, menu, workspace_state.get("append_inputs"), current_append_inputs,
                    clone_path, amiga_avs_path, collection, runscript_template, workspace_state)
        used_avs_cache = append_delta is not None
        menu_subtree_cache_keys = []
        if not args.no_build_cache and supports_top_level_menu_cache(menu):
            menu_subtree_cache_keys = get_menu_subtree_cache_keys(
                menu,
                db_path,
                base_avs,
                runscript_template_path,
                args,
            )
        autoentries_cache_key = None
        archive_tree_cache_key = None
        archive_extract_cache_keys = set()
        pfs_partition_cache_key = None

        with timed_step(timings, "copy avs base"):
            if used_avs_cache:
                pass
            elif not args.no_build_cache and workspace_state.get("avs_cache_key") == avs_cache_key and util.is_dir(amiga_avs_path) and (
                restore_workspace_avs_collection_snapshot(clone_path, collection)
                or restore_avs_collection_snapshot(avs_cache_key, collection)
            ):
                used_avs_cache = True
                print(" > Reusing cached AVS workspace")
            elif args.no_build_cache or not restore_avs_tree_cache(avs_cache_key, amiga_avs_path, collection):
                if args.no_build_cache:
                    print(" > Build caches disabled")
                else:
                    report_avs_tree_cache_miss(avs_cache_state)
                collection = EntryCollection()
                util.rm_path(amiga_avs_path)
                util.copytree(base_avs, amiga_avs_path)
            else:
                used_avs_cache = True
                print(" > Using cached AVS tree")

        # A cache hit restores generated menus, never the authority for runtime code.
        refreshed_binaries = sync_launcher_binaries(base_avs, amiga_avs_path)
        if refreshed_binaries:
            print(f" > Refreshed {refreshed_binaries} launcher runtime binaries")

        if util.is_dir(amiga_avs_path) and collection.by_id:
            save_workspace_avs_collection_snapshot(clone_path, collection)

        # collect entries
        if not used_avs_cache:
            reset_warning_state()
            with timed_step(timings, "collect menu entries"):
                collection.progress_current = 0
                collection.progress_total = count_tree_entries(menu) + len(collection.by_id)
                collection.progress_label = "Building configured menus"
                if menu:
                    if not args.no_build_cache and supports_top_level_menu_cache(menu):
                        build_top_level_menu_with_cache(
                            db,
                            collection,
                            amiga_avs_path,
                            menu,
                            db_path,
                            base_avs,
                            runscript_template_path,
                            args,
                            runscript_template,
                            True,
                        )
                    else:
                        make_tree(db, collection, amiga_avs_path, menu, template=runscript_template, verbose=True)
            with timed_step(timings, "collect all entries"):
                if args.all_games:
                    add_all(db, collection, "Game")
                if args.all_demos:
                    add_all(db, collection, "Demo", exclude_subcategories=["Disk Magazine", "Slide Show"])
                if args.all_demoscene:
                    add_all(db, collection, "Demo")
            with timed_step(timings, "build auto entries"):
                if args.all_games or args.all_demos or args.all_demoscene or args.auto_lists:
                    collection.progress_current = 0
                    collection.progress_total = len(collection.by_id)
                    collection.progress_label = "Indexing titles"
                    kinds = []
                    if args.all_games or args.auto_lists:
                        kinds.append("games")
                    if args.all_demos or args.all_demoscene or args.auto_lists:
                        kinds.append("demos")
                    print("\n > Building automatic indexes for {}...".format(" and ".join(kinds)))
                    autoentries_cache_key = get_autoentries_cache_key(get_autoentries_cache_state(collection, args))
                    if not args.no_build_cache and restore_autoentries_cache(autoentries_cache_key, amiga_avs_path, collection):
                        print(" > Using cached automatic indexes")
                    else:
                        before_path_ids = set(collection.path_ids)
                        before_sort_rank = dict(collection.path_sort_rank)
                        make_autoentries(collection, amiga_avs_path, games=args.all_games|args.auto_lists, demos=args.all_demos|args.all_demoscene|args.auto_lists)
                        update_progress(collection, True)
                        if not args.no_build_cache:
                            save_autoentries_cache(
                                autoentries_cache_key,
                                amiga_avs_path,
                                extract_autoentries_collection_delta(amiga_avs_path, before_path_ids, before_sort_rank, collection),
                            )
                if collection.progress_total > 0:
                    print("")

            # generate run scripts
            with timed_step(timings, "generate runscripts"):
                make_runscripts(collection, amiga_avs_path, template=runscript_template)
            if not args.no_build_cache:
                save_avs_tree_cache(avs_cache_key, amiga_avs_path, collection)
                save_avs_tree_state(avs_cache_state)
            workspace_state["avs_cache_key"] = avs_cache_key
        else:
            timings.append(("collect menu entries", 0.0))
            timings.append(("collect all entries", 0.0))
            timings.append(("build auto entries", 0.0))
            with timed_step(timings, "generate runscripts"):
                refreshed = make_runscripts(collection, amiga_avs_path,
                                           template=runscript_template, refresh_native=True)
                if refreshed:
                    print(f" > Refreshed {refreshed} native launch scripts from current sources")
            save_avs_tree_state(avs_cache_state)
            workspace_state["avs_cache_key"] = avs_cache_key

        if append_delta is not None:
            workspace_state["appended_workspace"] = True
        elif not used_avs_cache:
            workspace_state.pop("appended_workspace", None)

        if args.all_games or args.all_demos or args.all_demoscene or args.auto_lists:
            autoentries_cache_key = get_autoentries_cache_key(get_autoentries_cache_state(collection, args))

        if util.is_dir(amiga_avs_path) and collection.by_id:
            save_workspace_avs_collection_snapshot(clone_path, collection)

        reset_warning_state()
        with timed_step(timings, "audit missing archives"):
            audit_missing_archives(db, menu, args)

        # extract whdloaders
        if not args.only_avs_tree:
            with timed_step(timings, "extract archives"):
                print("Extracting {} content archives...".format(len(collection.by_id.items())))
                archive_tree_cache_key = get_archive_tree_cache_key(get_archive_tree_cache_state(collection.ids()))
                current_archive_entries = archive_entry_states(collection.ids())
                archive_tree_restored = False
                workspace_archive_path = util.path(clone_path, "DH1", "WHD")
                if args.no_build_cache:
                    util.rm_path(workspace_archive_path)
                    extract_entries(clone_path, collection.ids(), verbose=True, use_cache=False,
                                    isolate=independent)
                elif workspace_state.get("archive_tree_cache_key") == archive_tree_cache_key and util.is_dir(workspace_archive_path):
                    archive_tree_restored = True
                    print(" > Reusing cached archive workspace")
                elif try_append_archives(clone_path, list(collection.ids()), current_archive_entries, workspace_state):
                    archive_tree_restored = True
                    workspace_state["appended_workspace"] = True
                else:
                    # Invalidate before replacing the staged tree.
                    workspace_state.pop("archive_entries", None)
                    workspace_state.pop("archive_tree_cache_key", None)
                    save_workspace_state(clone_path, workspace_state)
                    util.rm_path(workspace_archive_path)
                    print(" > Checking cached archive tree...")
                    with timed_step(timings, "archive tree restore"):
                        archive_tree_restored = restore_archive_tree_cache(archive_tree_cache_key, clone_path)
                    if archive_tree_restored:
                        print(" > Using cached archive tree")
                    else:
                        print(" > Rebuilding archive tree...")
                        extract_entries(clone_path, collection.ids(), verbose=True)
                        print(" > Saving cached archive tree...")
                        with timed_step(timings, "archive tree save"):
                            save_archive_tree_cache(archive_tree_cache_key, clone_path)
                workspace_state["archive_tree_cache_key"] = archive_tree_cache_key
                workspace_state["archive_entries"] = current_archive_entries
                workspace_state["archive_behavior"] = ARCHIVE_TREE_BEHAVIOR_FINGERPRINT
                if not args.no_build_cache:
                    archive_extract_cache_keys = get_archive_extract_cache_keys(collection.ids())

        layers = []
        # DH1/AVS is the shared-layer staging directory for AGA builds. Discard
        # the previous hi-res output before staging, so removed/renamed assets
        # cannot leak back into the medium-resolution source tree.
        shared_layer = util.path(amiga_data_path, "AVS")
        if shared_layer != amiga_avs_path:
            util.rm_path(shared_layer)

        # Options are supplied by layers and regenerated below (including NSFW).
        # Reused workspace trees still contain the previous layer's files;
        # merging alone would preserve removed or renamed options indefinitely.
        util.rm_path(util.path(amiga_avs_path, "Options.avs"))

        # copy layers
        with timed_step(timings, "copy layers"):
            print("Adding layers...")
            layers_path = util.path(config_dir, config_base_name) + ".layers.yaml"
            if util.is_file(layers_path):
                layers = util.yaml_load(layers_path)
                if not isinstance(layers, list):
                    raise ValueError("layers definition not a list ({})".format(layers_path))
                for layer in layers:
                    if not (isinstance(layer, dict) and len(layer.keys()) == 1):
                        raise ValueError("layer definition malformed: {}".format(layer))
                    for src, dst in layer.items():
                        src_dir = util.path(config_dir, src)
                        if not util.is_dir(src_dir):
                            raise IOError("layer source not a directory ({})".format(src_dir))
                        if not (isinstance(dst, str) and dst[0] == "/"):
                            raise ValueError("layer destination malformed: ({})".format(dst))
                        print(" > '{}' -> '{}'".format(src, dst))
                        util.clone_tree(src_dir, util.path(clone_path, dst[1:]), independent=independent)

        remove_add_games_desktop(util.path(clone_path, "DH0"))

        # Base layers put shared options/notes at AVS. Medium-resolution builds
        # merge them into their separate tree; ECS already builds at AVS.
        shared_layer = util.path(amiga_data_path, "AVS")
        if shared_layer != amiga_avs_path and util.is_dir(shared_layer):
            util.clone_tree(shared_layer, amiga_avs_path, independent=independent)
            util.rm_path(shared_layer)

        # copy additional directories
        if not args.only_avs_tree and args.add_dirs:
            with timed_step(timings, "copy extra dirs"):
                print("Copying additional directories...")
                add_dirs_cache_state = get_add_dirs_cache_state(args.add_dirs)
                add_dirs_destinations = get_add_dirs_destinations(args.add_dirs)
                if workspace_state.get("add_dirs_cache_state") == add_dirs_cache_state and all(
                    os.path.exists(util.path(clone_path, dst.replace(":", "/"))) for dst in add_dirs_destinations
                ):
                    print(" > Reusing staged extra directories")
                    for s in args.add_dirs:
                        src_dir, dst = s.split("::", 1)
                        remove_ignored_host_files(util.path(clone_path, dst.replace(":", "/")))
                        print(" > '{}' -> '{}'".format(src_dir, dst))
                        print_add_dir_progress(src_dir, True)
                else:
                    for dst in workspace_state.get("add_dirs_destinations", []):
                        util.rm_path(util.path(clone_path, dst.replace(":", "/")))
                    for s in args.add_dirs:
                        d = s.split("::")
                        if len(d) != 2:
                            raise ValueError("--add-dir parameter malformed ({})".format(s))
                        elif util.is_dir(d[0]) or util.is_file(d[0]):
                            dest = util.path(clone_path, d[1].replace(":", "/"))
                            util.rm_path(dest)
                            print(" > '{}' -> '{}'".format(d[0], d[1]))
                            copy_add_dir_with_progress(d[0], dest, True, independent=independent)
                            remove_ignored_host_files(dest)
                        else:
                            raise IOError("--add-dir source not found ({})".format(d[0]))
                    workspace_state["add_dirs_cache_state"] = add_dirs_cache_state
                    workspace_state["add_dirs_destinations"] = add_dirs_destinations

        from avs_music import install_music
        install_music(amiga_avs_path, amiga_data_path, paths.content(),
                      copy_tracks=not args.only_avs_tree)

        # Retire the pre-rename category inherited from older cached trees.
        from avs_migration import migrate_language_category
        migrate_language_category(amiga_avs_path)

        # Generate after layers so the option covers the final menu filenames.
        if args.chipset_profile == 'ecs':
            from avs_ecs import prepare_menu, prepare_display_profile
            prepare_display_profile(amiga_boot_path)
            removed_categories = prepare_menu(amiga_avs_path, collection)
            for removed in removed_categories:
                print(f" > ECS category {removed['reason']}: {removed['category']}")
        make_nsfw_option(db, amiga_avs_path, collection)

        from avs_search import build_search_index
        build_search_index(amiga_avs_path, collection)

        # create directory caches
        with timed_step(timings, "build dir caches"):
            for path, dirs, files in os.walk(amiga_avs_path):
                cache = directory_cache_entries(path, dirs, files, collection.path_sort_rank)

                # A missing run file exits AVS; keep this action last at the root.
                if path == amiga_avs_path and not any(
                    row == 'FExit to Workbench' for row in cache
                ):
                    cache.append("FExit to Workbench")

                if cache:
                    cachefile = "{}\n".format(len(cache))
                    for line in cache: cachefile += "{}\n".format(convert_filename_uae2a(line))
                    open(util.path(path, ".dir"), mode="w", encoding="latin-1", errors="replace").write(cachefile)

        with timed_step(timings, "publish medium launcher" if args.medium_resolution_only else "build hi-res launcher"):
            if args.medium_resolution_only:
                publish_medium_only_launcher(amiga_avs_path, amiga_data_path, collection)
                workspace_state.pop('hires_cache_key', None)
                workspace_state.pop('hires_output_fingerprint', None)
            elif args.chipset_profile == 'ecs':
                from avs_ecs import install_launcher
                from avs_ecs_medres import build_launcher as build_ecs_medres
                build_ecs_medres(amiga_avs_path, util.path(amiga_data_path, 'AVS-MedRes'))
                install_launcher(amiga_avs_path, collection)
            else:
                if args.single_image_hires:
                    remove_launcher_resolution_options(amiga_avs_path, collection)
                build_or_reuse_hires_launcher(amiga_avs_path, util.path(amiga_data_path, "AVS"), collection, workspace_state, append_delta, source_trees=hires_source_trees, single_image=args.single_image_hires)
                if args.single_image_hires:
                    util.rm_path(amiga_avs_path)

        write_screenshot_scripts(amiga_data_path, collection)

        # build PFS container
        if not (args.only_avs_tree or args.prepare_only):
            with timed_step(timings, "build pfs image"):
                output_image = util.path(out_dir, config_base_name + ".hdf")
                if args.incremental:
                    prepare_plan(clone_path, output_image, None, config_base_name,
                                 util.path("data", "pfs3", "pfs3.bin"),
                                 image_size_bytes=args.image_size_bytes,
                                 boot_extra_bytes=args.boot_extra_bytes)
                    print(" > Reusing existing partition layout; capacity is checked during incremental comparison")
                else:
                    layer_sources = []
                    for layer in layers:
                        for src, dst in layer.items():
                            layer_sources.append((util.path(config_dir, src), dst))
                    pfs_cache_state = get_pfs_partition_cache_state(
                        base_hdf_state["base_hdf_cache_dir"],
                        menu_subtree_cache_keys,
                        autoentries_cache_key,
                        archive_tree_cache_key,
                        layer_sources,
                        args.add_dirs,
                        base_avs=base_avs,
                    )
                    pfs_cache_state["image_size_bytes"] = args.image_size_bytes
                    pfs_cache_state["boot_extra_bytes"] = args.boot_extra_bytes
                    pfs_cache_state["medium_resolution_only"] = args.medium_resolution_only
                    pfs_cache_state["single_image_hires"] = args.single_image_hires
                    pfs_partition_cache_key = get_pfs_partition_cache_key(pfs_cache_state)
                    pfs_partitions = None if args.no_build_cache else restore_pfs_partition_cache(pfs_partition_cache_key, workspace_state)
                    if pfs_partitions is None:
                        with timed_step(timings, "calculate pfs sizes"):
                            pfs_partitions = calculate_pfs_partitions(clone_path, args.image_size_bytes, args.boot_extra_bytes)
                        if not args.no_build_cache:
                            save_pfs_partition_cache(pfs_partition_cache_key, pfs_partitions, workspace_state)
                    else:
                        print(" > Using cached partition sizes")
                    Path(clone_path, PLAN_NAME).unlink(missing_ok=True)
                    build_pfs(output_image, clone_path, True, partitions=list(pfs_partitions))

        with timed_step(timings, "prune caches"):
            if not args.no_build_cache and not workspace_state.get("appended_workspace"):
                prune_build_caches(
                    base_hdf_state["base_hdf_cache_dir"],
                    avs_cache_key,
                    menu_subtree_cache_keys,
                    autoentries_cache_key,
                    archive_tree_cache_key,
                    archive_extract_cache_keys,
                    pfs_partition_cache_key,
                )

        # set up cloner environment
        if not (args.only_avs_tree or args.prepare_only):
            with timed_step(timings, "setup cloner"):
                cloner_adf = util.path("data", "cloner", "boot.adf")
                cloner_cfg_amiberry = util.path("data", "cloner", "template.uae")
                clone_script = util.path(os.path.dirname(args.config_file), config_base_name) + ".clonescript"
                if util.is_file(cloner_adf) and util.is_file(cloner_cfg_amiberry) and util.is_file(clone_script):
                    print("Copying cloner config...")
                    output_hdf_path = util.path(out_dir, config_base_name + ".hdf")
                    target_hdf_link_path = util.path(clone_path, "target.hdf")
                    shutil.copyfile(cloner_adf, util.path(clone_path, "boot.adf"))
                    util.make_dir(os.path.dirname(target_hdf_link_path))
                    util.rm_path(target_hdf_link_path)
                    os.symlink(output_hdf_path, target_hdf_link_path)
                    # create amiberry config from template
                    with open(cloner_cfg_amiberry, 'r') as f:
                        cfg = f.read()
                        cfg = cfg.replace("<config_base_name>", config_base_name)
                        cfg = cfg.replace("$AVSCONTENT", util.path(os.getenv("AVSCONTENT")))
                        cfg = cfg.replace("$AVSTEMP", paths.tmp())
                        cfg = cfg.replace("$AVSDEST", util.path(os.getenv("AVSDEST")))
                        cfg = cfg.replace("$KICKSTART_ROM", os.path.abspath(util.path(os.getenv("KICKSTART_ROM"))))
                        open(util.path(clone_path, "cfg.uae"), mode="w").write(cfg)
                    # copy clone script and write Amiga file metadata
                    clone_script_output = util.path(clone_path, "clone")
                    if args.incremental or not args.stage_id:
                        shutil.copyfile(clone_script, clone_script_output)
                    open(util.path(clone_path, "clone.uaem"), mode="w").write("-s--rwed 2020-02-02 22:22:22.00")
                    if args.incremental:
                        # The updater generates its own script after comparison.
                        Path(clone_path, "clone-progress").unlink(missing_ok=True)
                    elif args.stage_id:
                        # The legacy full clone has no guest success signal. Use the
                        # same checked format/copy/wait sequence as incremental rebuilds.
                        root = Path(clone_path)
                        (root / "cloner-temp").mkdir(exist_ok=True)
                        shutil.copyfile(root / "DH0/C/Wait", root / "image-update-wait")
                        script = make_script(pfs_partitions, [], ["DH0", "DH1"], True, args.stage_id)
                        Path(clone_script_output).write_text(script, encoding="latin-1")
                    else:
                        progress_lines = make_clone_progress_lines(clone_path)
                        write_clone_progress(clone_path, progress_lines)
                        inject_clone_progress(clone_script_output, clone_path, progress_lines)
                else:
                    raise IOError("cloner config files not found ({}, {}, {})".format(cloner_adf, cloner_cfg_amiberry, clone_script))

        # clean output directory
        with timed_step(timings, "cleanup temp tree"):
            # Incremental comparison filters host files in its existing payload walk.
            if not args.incremental or args.only_avs_tree:
                for r, _, f in os.walk(clone_path):
                    for name in f:
                        if name == ".DS_Store":
                            os.remove(util.path(r, name))

        # run post-build script
        post_build_sh_path = util.path(os.path.dirname(args.config_file), config_base_name) + ".sh"
        if util.is_file(post_build_sh_path):
            with timed_step(timings, "post-build script"):
                r = subprocess.call(["sh", post_build_sh_path])
                if r != 0: return r

        if current_append_inputs is not None:
            workspace_state["append_inputs"] = current_append_inputs
        if args.stage_id:
            workspace_state["completed_stage"] = {
                "id": args.stage_id, "config": config_base_name, "profile": args.chipset_profile,
                "mode": "prepare" if args.prepare_only else "incremental" if args.incremental else "full",
                "arguments": sys.argv[1:],
            }
        save_workspace_state(clone_path, workspace_state)

        # done
        print_timing_summary(timings)
        print_collection_timing_summary(collection)
        return 0

    # except Exception as err:
    except IOError as err:
        print("IO error - {}".format(err))
        sys.exit(1)
    except ValueError as err:
        print("Value error - {}".format(err))
        sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
