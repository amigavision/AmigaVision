"""Generate reversible screenshot options and permanent NSFW title removal."""

from pathlib import Path
import shutil

from avs_artwork import is_nsfw, nsfw_artwork_plan

from avs_make import make_canonical_name, wrap_note
from avs_fs import convert_filename_uae2a
from avs_query import get_amiga_whd_dir, get_runscript_paths


# Options menu actions start at character column 18 (zero-based index 17).
CONTENT_OPTION = f"{'NSFW Content':<17}Remove"
PREVIEW_OPTIONS = {action: f"{'NSFW Previews':<17}{action}"
                   for action in ('Restore', 'Remove')}
LEGACY_OPTIONS = ('Remove NSFW Titles', 'Restore NSFW screenshots', 'Remove NSFW screenshots')


def shell_quote(value):
    return '"' + value.replace('*', '**').replace('"', '*"') + '"'


def literal_pattern(value):
    # AmigaDOS pattern escaping is separate from Shell argument quoting.
    return ''.join("'" + c if c in "'?#()[]~|%" else c for c in value)


def make_screenshot_options(avs_path, collection):
    """Keep original artwork outside menu directories and toggle both launchers."""
    root = Path(avs_path)
    saved = root / 'NSFW'
    if saved.exists():
        shutil.rmtree(saved)
    saved.mkdir()
    for name, source in nsfw_artwork_plan(collection, 'medium').items():
        shutil.copyfile(source, saved / name)
    for restore in (True, False):
        action = 'Restore' if restore else 'Remove'
        progress = 'Restoring NSFW Thumbnails, this will take a while...' if restore else 'Removing NSFW Thumbnails, this will take a while...'
        # Announce progress before Execute loads the generated copy list.
        (saved / (action + '.run')).write_text(
            'Echo ' + shell_quote(progress) + '\n'
            'Execute "AVS:NSFW/' + action + 'Screenshots"\n', encoding='latin-1')
        (saved / (action + '.txt')).write_text(wrap_note(
            ('Show original screenshots for NSFW titles' if restore else 'Replace NSFW screenshots with the NSFW thumbnail') +
            '\nThis can be reversed\n'), encoding='latin-1')
    shutil.copyfile('data/img/NSFW.iff', saved / 'Placeholder.iff')
    options = root / 'Options.avs'
    options.mkdir(exist_ok=True)
    # Temporarily hide preview toggles while restoration needs extra disk space.
    for label in PREVIEW_OPTIONS.values():
        for suffix in ('.run', '.txt'):
            (options / (label + suffix)).unlink(missing_ok=True)


def write_screenshot_scripts(data_path, collection):
    """Generate exact operations after all launcher profiles have been published.

    Read the installed backup inventory, so med-res, ECS, and Mini scripts only
    name files actually included in those builds. No runtime probing is needed.
    """
    launchers = [Path(data_path) / name for name in ('AVS', 'AVS-MedRes')
                 if (Path(data_path) / name / 'NSFW').is_dir()]
    # Stock Copy rejects wildcard characters in literal destination filenames.
    # Join with one input is a binary copy and opens the destination literally.
    operations = {'Restore': [], 'Remove': []}
    cleanup = {'Restore': ['Wait 2'], 'Remove': ['Wait 2']}
    for root in launchers:
        prefix = 'Data:' + root.name + '/'
        saved = {path.name for path in (root / 'NSFW').glob('*.iff')}
        menu_cache = (root / 'Options.avs/.dir').read_text(encoding='latin-1')
        for action in ('Restore', 'Remove'):
            state = menu_cache
            for label in PREVIEW_OPTIONS.values():
                state = state.replace('F' + label + '\n', 'F' + PREVIEW_OPTIONS[action] + '\n')
            (root / 'NSFW' / ('Options' + action + '.dir')).write_text(state, encoding='latin-1')
        for path, entry_id in sorted(collection.image_entries.items()):
            if not is_nsfw(collection.by_id.get(entry_id, {})):
                continue
            if not (root / (path + '.run')).is_file() or entry_id + '.iff' not in saved:
                continue
            base = convert_filename_uae2a(prefix + path)
            suffixes = [suffix for suffix in ['.iff', '-QR.iff'] +
                        [f'-{i}.iff' for i in range(1, 10)] if entry_id + suffix in saved]
            for suffix in suffixes:
                source = prefix + 'NSFW/' + entry_id + suffix
                operations['Restore'].append('Join ' + shell_quote(source) +
                                             ' TO ' + shell_quote(base + suffix))
                if suffix != '.iff':
                    operations['Remove'].append('Delete >NIL: ' +
                        shell_quote(literal_pattern(base + suffix)) + ' QUIET')
            operations['Remove'].append('Join ' +
                shell_quote(prefix + 'NSFW/Placeholder.iff') + ' TO ' + shell_quote(base + '.iff'))
        for action, opposite in (('Restore', 'Remove'), ('Remove', 'Restore')):
            for suffix in ('.run', '.txt'):
                operations[action].append('Join ' +
                    shell_quote(prefix + 'NSFW/' + opposite + suffix) + ' TO ' +
                    shell_quote(prefix + 'Options.avs/' + PREVIEW_OPTIONS[opposite] + suffix))
                cleanup[action].append('Delete >NIL: ' + shell_quote(literal_pattern(
                    prefix + 'Options.avs/' + PREVIEW_OPTIONS[action] + suffix)) + ' QUIET')
            operations[action].append('Join ' +
                shell_quote(prefix + 'NSFW/Options' + opposite + '.dir') + ' TO ' +
                shell_quote(prefix + 'Options.avs/.dir'))
    for root in launchers:
        for action in ('Restore', 'Remove'):
            worker = operations[action] + ['Run <NIL: >NIL: Execute "AVS:NSFW/' + action + 'Cleanup"']
            (root / 'NSFW' / (action + 'Screenshots')).write_text(
                '\n'.join(worker) + '\n', encoding='latin-1')
            # The option's .run is still executing; delete it after it returns.
            (root / 'NSFW' / (action + 'Cleanup')).write_text(
                '\n'.join(cleanup[action]) + '\n', encoding='latin-1')


def make_nsfw_option(db, avs_path, collection):
    # Retire previous generated labels when rebuilding an existing workspace.
    for name in LEGACY_OPTIONS:
        for suffix in ('.run', '.txt'):
            (Path(avs_path) / 'Options.avs' / (name + suffix)).unlink(missing_ok=True)
    make_screenshot_options(avs_path, collection)
    rows = [dict(row) for row in db.execute('SELECT * FROM titles')]
    tagged = {row['id']: row for row in rows
              if 'nsfw' in {tag.strip().lower() for tag in row['subcategory'].split(',')}}
    content_dirs = set()
    protected_dirs = set()
    run_paths = set()
    for row in rows:
        if not row.get('slave_path'):
            continue
        row['slave_dir'] = row['slave_path'].split('/')[0]
        directory = get_amiga_whd_dir(row)
        if directory:
            (content_dirs if row['id'] in tagged else protected_dirs).add(directory)
        if row['id'] in tagged:
            for folder in get_runscript_paths(row):
                if folder:
                    run_paths.add(folder + '/' + make_canonical_name(row))
    if {p.casefold() for p in content_dirs} & {p.casefold() for p in protected_dirs}:
        raise ValueError('NSFW removal would delete an installation shared with an untagged title')

    menu_paths = {path for path, entry_id in collection.image_entries.items() if entry_id in tagged}
    # Include entries with custom artwork, which are absent from image_entries.
    targets = {'execute "AVS:' + path + '"' for path in run_paths}
    for path in Path(avs_path).rglob('*.run'):
        relative = path.relative_to(avs_path)
        if relative.parts[0] in ('Run', 'RunQuiet') or relative.as_posix()[:-4] in collection.image_entries:
            continue
        if path.read_text(encoding='latin-1').strip() in targets:
            menu_paths.add(relative.as_posix()[:-4])

    lines = ['; Generated from titles.csv NSFW tags. Deletes installed files permanently.',
             'FailAt 21', 'Echo "Removing NSFW titles, be patient while we delete the files..."']
    for root in ('Data:AVS/', 'Data:AVS-MedRes/'):
        for path in sorted(menu_paths):
            base = literal_pattern(convert_filename_uae2a(root + path))
            pattern = base + '(.run|.txt|.iff|-QR.iff|-[1-9].iff)'
            lines.append('Delete >NIL: ' + shell_quote(pattern) + ' FORCE QUIET')
        for path in sorted(run_paths):
            lines.append('Delete >NIL: ' + shell_quote(literal_pattern(convert_filename_uae2a(root + path))) + ' FORCE QUIET')
        for folder in sorted({str(Path(path).parent) for path in menu_paths}):
            lines.append('Delete >NIL: ' + shell_quote(literal_pattern(convert_filename_uae2a(root + folder + '/.dir'))) + ' FORCE QUIET')
    for path in sorted(content_dirs):
        lines.append('Delete >NIL: ' + shell_quote(literal_pattern('WHD0:' + path)) + ' ALL FORCE QUIET')
    # Run cleanup after this script returns: AmigaDOS may lock an executing file.
    cleanup = ['; Remove the completed option after its executing script closes.', 'Wait 2']
    for root in ('Data:AVS/', 'Data:AVS-MedRes/'):
        for action in ('Restore', 'Remove'):
            base = literal_pattern(root + 'Options.avs/' + PREVIEW_OPTIONS[action])
            cleanup.append('Delete >NIL: ' + shell_quote(base + '(.run|.txt)') + ' FORCE QUIET')
        cleanup.append('Delete >NIL: ' + shell_quote(root + 'NSFW') + ' ALL FORCE QUIET')
        base = literal_pattern(root + 'Options.avs/' + CONTENT_OPTION)
        cleanup.append('Delete >NIL: ' + shell_quote(base + '(.run|.txt|.iff|-QR.iff|-[1-9].iff)') + ' FORCE QUIET')
        cleanup.append('Delete >NIL: ' + shell_quote(literal_pattern(root + 'Options.avs/.dir')) + ' FORCE QUIET')
    cleanup.insert(1, 'FailAt 21')
    Path(avs_path, 'RemoveNSFWCleanup').write_text('\n'.join(cleanup) + '\n', encoding='latin-1')
    lines += ['Echo "NSFW titles removed."', 'Wait 3',
              'Run >NIL: Execute "AVS:RemoveNSFWCleanup"']
    option = Path(avs_path) / 'Options.avs' / CONTENT_OPTION
    option.parent.mkdir(parents=True, exist_ok=True)
    option.with_suffix('.run').write_text('\n'.join(lines) + '\n', encoding='latin-1')
    option.with_suffix('.txt').write_text(wrap_note(
        'Permanently delete NSFW titles\n'
        'Removes installed content; saved games are retained\n'
        'Note that this is permanent, re-download to restore\n'), encoding='latin-1')
    return menu_paths, content_dirs
