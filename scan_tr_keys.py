from pathlib import Path
import re
import json
root = Path('cellytics_ap/lib')
keypat = re.compile(r"tr\(\s*['\"]([^'\"]+)['\"]\s*\)")
keys = set()
for f in sorted(root.rglob('*.dart')):
    text = f.read_text(encoding='utf-8')
    for m in keypat.finditer(text):
        keys.add(m.group(1))
with open('cellytics_ap/assets/translations/en.json', encoding='utf-8') as fh:
    data = json.load(fh)

def flatten(d, prefix=''):
    for k, v in d.items():
        if isinstance(v, dict):
            yield from flatten(v, prefix + k + '.')
        else:
            yield prefix + k
existing = set(flatten(data))
missing = sorted(k for k in keys if k not in existing)
print('MISSING KEYS', len(missing))
for k in missing:
    print(k)
