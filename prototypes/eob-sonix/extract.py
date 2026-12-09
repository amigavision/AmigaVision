#!/usr/bin/env python3
"""Extract original IFF scores, samples and instruments from EOB Amiga CPS files."""
import argparse
import json
from pathlib import Path


def unpack(data):
    kind = int.from_bytes(data[2:4], 'little')
    expected = int.from_bytes(data[4:8], 'little')
    source = data[10:]
    if kind == 0:
        result = source
    elif kind == 3:
        result = bytearray()
        pos = 0
        while pos < len(source):
            count = int.from_bytes(source[pos:pos + 1], 'big', signed=True)
            pos += 1
            if count > 0:
                result.extend(source[pos:pos + count])
                pos += count
            else:
                if count == 0:
                    count = int.from_bytes(source[pos:pos + 2], 'big')
                    pos += 2
                else:
                    count = -count
                result.extend(source[pos:pos + 1] * count)
                pos += 1
        result = bytes(result)
    else:
        raise ValueError(f'Unsupported CPS compression {kind}')
    if len(result) != expected:
        raise ValueError(f'Decoded size {len(result)} != {expected}')
    return result


def forms(data):
    pos = 0
    while pos < len(data):
        if data[pos:pos + 4] != b'FORM':
            raise ValueError(f'Expected FORM at {pos}')
        size = int.from_bytes(data[pos + 4:pos + 8], 'big')
        end = pos + 8 + size
        if end > len(data):
            raise ValueError('Truncated FORM')
        yield data[pos:end]
        pos = end + (size & 1)


def chunks(form):
    pos = 12
    while pos < len(form):
        tag = form[pos:pos + 4]
        size = int.from_bytes(form[pos + 4:pos + 8], 'big')
        end = pos + 8 + size
        if end > len(form):
            raise ValueError('Truncated chunk')
        yield tag, form[pos + 8:end]
        pos = end + (size & 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path, help='Extracted EyeOfTheBeholder/Data directory')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    files = {p.name.lower(): p for p in args.data.iterdir()}
    records = []
    for filename in ('NewIntro1.cps', 'CharGen1.cps', 'FINALE.CPS',
                     'INTRO1.CPS', 'INTRO2.CPS', 'INTRO4.CPS', 'INTRO5.CPS',
                     'FINALE1.CPS', 'FINALE2.CPS'):
        for form in forms(unpack(files[filename.lower()].read_bytes())):
            parts = list(chunks(form))
            name = next(value.split(b'\0')[0].decode('ascii') for tag, value in parts if tag == b'NAME')
            if Path(name).name != name or name in ('.', '..'):
                raise ValueError('Unsafe IFF name')
            kind = form[8:12].decode('ascii')
            # Sonix score requesters use the .smus suffix. The INST files below
            # are original game definitions, not converted Sonix instruments.
            output_name = (name if kind == 'SMUS'
                           else 'instr.' + name if kind == 'INST' else name)
            target = args.output / output_name
            if target.exists() and target.read_bytes() != form:
                raise ValueError(f'Conflicting file {target}')
            target.write_bytes(form)
            references = [value[4:].split(b'\0')[0].decode('ascii') if tag == b'INS1'
                          else value.split(b'\0')[0].decode('ascii')
                          for tag, value in parts if tag in (b'INS1', b'SAMP')]
            records.append(dict(source=filename, file=output_name, type=kind,
                                bytes=len(form), references=references))
    instruments = {r['file'][6:].lower() for r in records if r['type'] == 'INST'}
    samples = {r['file'].lower() for r in records if r['type'] == '8SVX'}
    for record in records:
        available = instruments if record['type'] == 'SMUS' else samples
        for ref in record['references']:
            if ref.lower() not in available:
                raise ValueError(f'Missing reference {ref} from {record["file"]}')
    (args.output / 'manifest.json').write_text(json.dumps(records, indent=2) + '\n')
    print(f'Extracted {len(records)} IFF files; all score and sample references resolved.')


if __name__ == '__main__':
    main()
