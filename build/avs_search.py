"""Flat, deduplicated game/demo index for native launcher global search."""
from pathlib import Path
import re
from avs_util import sorted_natural


def build_search_index(launcher, collection):
    root = Path(launcher)
    choices = {}
    for relative, entry_id in collection.image_entries.items():
        entry = collection.by_id.get(entry_id, {})
        category = (entry.get('category') or '').lower()
        if category not in {'game', 'demo'} or entry.get('unavailable'):
            continue
        if not (root/(relative+'.run')).is_file():
            continue
        title = (entry.get('title_short') or entry.get('title') or Path(relative).name).strip()
        title = re.sub(r'[\r\n\t]+', ' ', title)
        key = (category, (entry.get('title') or title).strip().casefold())
        candidate = (bool(entry.get('preferred_version')), len(Path(relative).parts), relative.casefold())
        if key not in choices or candidate < choices[key][0]:
            metadata = ' '.join(str(entry.get(field) or '') for field in ('title', 'developer', 'publisher'))
            metadata = re.sub(r'[\r\n\t]+', ' ', metadata)
            choices[key] = (candidate, relative, title, category, metadata)
    values = list(choices.values())
    order = {name: i for i, name in enumerate(sorted_natural([v[2] for v in values]))}
    values.sort(key=lambda value: (order[value[2]], value[3], value[1]))
    rows = ['SGlobal search (type to jump)']
    for _, relative, title, _, metadata in values:
        # Q is a file alias: owned source path, TAB, searchable display title.
        row = 'QAVS:' + relative + '\t' + title
        encoded = row.encode('latin-1', errors='replace')
        if len(encoded) > 508:
            raise ValueError('Global search index row exceeds native cache buffer: '+relative)
        rows.append(encoded.decode('latin-1')+'\t'+metadata[:1024].encode('latin-1', errors='replace').decode('latin-1'))
    directory = root/'.search'
    directory.mkdir(exist_ok=True)
    (directory/'index').write_text('\n'.join(rows[1:])+'\n', encoding='latin-1')
    (directory/'.dir').write_text('2\nSSearch: \nS \n', encoding='latin-1')
    print(f' > Global search: {len(values)} unique game/demo titles')
    return len(values)
