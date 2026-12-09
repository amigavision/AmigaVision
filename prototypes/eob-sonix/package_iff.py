#!/usr/bin/env python3
"""Map extracted EOB game instruments to Sonix IFF .instr files."""
import argparse
import json
from pathlib import Path
import struct
import zipfile
from extract import chunks


def package(source, output):
    output.mkdir(parents=True, exist_ok=True)
    instruments = output / 'Instruments'
    scores = output / 'Scores'
    instruments.mkdir(exist_ok=True)
    scores.mkdir(exist_ok=True)
    index = {p.name.lower(): p for p in source.iterdir() if p.is_file()}
    definitions = {}
    for key, path in index.items():
        if key.startswith('instr.'):
            definitions[key[6:]] = dict(chunks(path.read_bytes()))
    aliases = {key: key for key in definitions}
    for score in sorted(source.glob('*.smus')):
        (scores / score.name).write_bytes(score.read_bytes())
        for tag, value in chunks(score.read_bytes()):
            if tag == b'INS1':
                name = value[4:].split(b'\0')[0].decode('ascii')
                aliases[name.lower()] = name
    records = []
    for key, name in aliases.items():
        definition = definitions[key]
        sample_name = definition[b'SAMP'].split(b'\0')[0].decode('ascii')
        sample = index[sample_name.lower()].read_bytes()
        assert sample[:12:1][:4] == b'FORM' and sample[8:12] == b'8SVX'
        parts = dict(chunks(sample))
        one, repeat, cycle, rate, octaves, compression, volume = struct.unpack('>IIIHBBI', parts[b'VHDR'])
        if compression != 0 or len(parts[b'BODY']) != (one + repeat) * ((1 << octaves) - 1):
            raise ValueError(f'Invalid uncompressed multi-octave sample {sample_name}')
        target = instruments / (name + '.instr')
        target.write_bytes(sample)
        records.append(dict(instrument=name, file='Instruments/' + target.name,
                            sample=sample_name, sample_bytes_unchanged=True,
                            game_volume_sequence=definition[b'VLUM'].hex(),
                            game_volume_sequence_applied=False))
    (output / 'manifest.json').write_text(json.dumps(records, indent=2) + '\n')
    (output / 'README.txt').write_text('Eye of the Beholder - Sonix IFF instrument loading candidate\n\n'
        'Copy the contents of Instruments into the instrument directory used by\n'
        'Sonix, alongside its existing .instr files. Load Scores/NewIntro1.smus\n'
        'from the SCORE screen. If PanFlute is still missing, choose Rename and\n'
        'select Instruments/PanFlute.instr explicitly. Repeat for the others.\n\n'
        'These .instr files are original IFF 8SVX samples, named for the SMUS\n'
        'instrument references. No game FORM INST definitions are presented as\n'
        'Sonix instruments. Every sample byte, loop and octave header is retained.\n'
        'Existing Sonix collection .instr files use the same FORM 8SVX container.\n\n'
        'All score references have matching .instr files; sample lengths match\n'
        'their multi-octave headers. Actual Sonix loading and playback are not\n'
        'yet verified. Pitch, rate interpretation and note release need listening\n'
        'tests. Game VLUM sequences are recorded in manifest.json but not mapped\n'
        'to Sonix envelopes. Choir and ChoirFade currently share identical audio;\n'
        'PanFade also shares PanFlute audio without its game fade sequence.\n')
    archive = output.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zipout:
        for path in sorted(output.rglob('*')):
            if path.is_file():
                zipout.write(path, output.name + '/' + str(path.relative_to(output)))
    with zipfile.ZipFile(archive) as zipin:
        assert zipin.testzip() is None
    print(f'Packaged {len(records)} IFF instruments and {len(list(scores.glob("*.smus")))} scores: {archive}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    package(args.source, args.output)
