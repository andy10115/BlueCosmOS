#!/usr/bin/env python3
"""Import upstream recipe files with a small exclusion policy.
Preserve source bodies, attributes and aliases. Unsupported top-level syntax is
rejected rather than guessed. The real Just parser validates the result in CI.
"""
import argparse
from pathlib import Path
import re
import subprocess

NAME = r'[A-Za-z_][A-Za-z0-9_-]*'
ALIAS = re.compile(rf'^alias\s+({NAME})\s*:=\s*({NAME})\s*(?:#.*)?$')
RECIPE = re.compile(rf'^@?({NAME})(?=[:\s]).*?:')
DESKTOP = re.compile(r'\b(?:qdbus(?:-qt6)?|kwriteconfig\d*|kreadconfig\d*|kpackagetool\d*|plasmashell|plasma-apply-[\w-]+|kdialog|sddm|org\.kde\.[\w.]+)\b', re.I)


def blocks(text):
    out, pending, current = [], [], None
    for line in text.splitlines(keepends=True):
        if not line.strip() or line.startswith('#'):
            pending.append(line)
            continue
        if line[0].isspace():
            if current is None or current[1] is not None:
                raise ValueError(f'Unexpected indented line: {line.strip()}')
            current[2].extend(pending + [line]); pending = []
            continue
            # The Universal Blue header already supplies these settings.
        if line.strip() in {
            'set allow-duplicate-recipes := true',
            'set ignore-comments := true',
        }:
            continue
        if line.startswith('['):
            pending.append(line); continue
        a = ALIAS.match(line.rstrip())
        r = RECIPE.match(line)
        if a:
            current = [a[1], a[2], pending + [line]]
        elif r and not re.match(rf'^{NAME}\s*:=', line) and not re.match(r'^(?:set|export|import|mod|alias)\s', line):
            current = [r[1], None, pending + [line]]
        else:
            raise ValueError(f'Unsupported upstream Just syntax: {line.rstrip()}')
        pending = []; out.append(current)
    return out


def filter_sources(sources, excluded, core):
    all_blocks = [(path, name, alias, ''.join(lines)) for path, text in sources.items()
                  for name, alias, lines in blocks(text)]
    names = [b[1] for b in all_blocks]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate Aurora recipe/alias; review upstream')
    reasons = {name: 'configured exclusion' for name in excluded}
    reasons.update({name: 'already provided by Universal Blue' for name in core})
    for _, name, _, body in all_blocks:
        # Match executable recipe text, not comments or annotations.
        commands = '\n'.join(l for l in body.splitlines() if l[:1].isspace() and not l.strip().startswith('#'))
        if DESKTOP.search(commands):
            reasons.setdefault(name, 'KDE-specific command')
    changed = True
    while changed:
        changed = False
        for _, name, alias, body in all_blocks:
            if name in reasons:
                continue
            # Aurora aliases include both native aliases and wrapper recipes.
            refs = ([alias] if alias else []) + re.findall(rf'(?m)^\s+@?ujust\s+({NAME})\b', body)
            if any(ref in reasons and ref not in core for ref in refs):
                reasons[name] = 'references excluded recipe'; changed = True
    result = {path: '' for path in sources}
    for path, name, _, body in all_blocks:
        if name not in reasons:
            result[path] += body + '\n'
    report = {name: reasons[name] for name in names if name in reasons}
    return {path: text for path, text in result.items() if text.strip()}, report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--dest', type=Path, required=True)
    p.add_argument('--exclusions', type=Path, required=True)
    p.add_argument('--custom', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    # Query before adding our custom import; never overwrite core RPM recipes.
    core = set(subprocess.check_output(['ujust', '--summary'], text=True).split())
        # Import recipe collections, not Aurora's top-level Just configuration.
    files = [a.source / name for name in ('apps.just', 'system.just')]
    if not all(f.is_file() for f in files):
        raise ValueError('Aurora recipe layout changed')
    skipped = sorted(f.name for f in a.source.glob('*.just') if f not in files)
    print(f'Aurora Just files not imported: {skipped}')
    sources = {f.name: f.read_text() for f in files}
    exclusions = {line.split('#', 1)[0].strip() for line in a.exclusions.read_text().splitlines()} - {''}
    result, report = filter_sources(sources, exclusions, core)
    a.dest.mkdir(parents=True, exist_ok=True)
    if not result:
        raise ValueError('No Aurora recipes imported')
    imports = []
    for name, content in result.items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]+\.just', name):
            raise ValueError(f'Invalid recipe filename: {name}')
        target = a.dest/name
        target.write_text(content)
        imports.append(f'import "{target}"')
    with a.custom.open('a') as f:
        f.write('\n# Generated from Aurora Common at build time.\n'+'\n'.join(imports)+'\n')
    a.report.write_text('\n'.join(f'{n}: {r}' for n,r in sorted(report.items()))+'\n')
    print(a.report.read_text())

if __name__ == '__main__':
    main()
