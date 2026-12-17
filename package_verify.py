"""Check the build manifest without trusting it as an authenticity signature."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import recovery_guard


def verify(root):
    root=Path(root)
    manifest=root/'SHA256SUMS.txt'
    recovery_guard.ordinary_path(manifest)
    if manifest.stat().st_size>8*1024*1024:
        raise RuntimeError('Manifest too large')
    names=set(); bad=[]
    for line in manifest.read_text(encoding='utf-8').splitlines():
        digest,sep,name=line.partition('  ')
        path=PurePosixPath(name)
        if not sep or not re.fullmatch(r'[a-f0-9]{64}',digest) or not name or '\\' in name or ':' in name or path.is_absolute() or '..' in path.parts or path.as_posix()!=name or name.casefold() in names:
            raise RuntimeError('Invalid package manifest entry')
        names.add(name.casefold())
        file=root.joinpath(*path.parts)
        recovery_guard.ordinary_path(file)
        try:
            with file.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
        except OSError: actual=None
        if actual!=digest: bad.append(name)
    required={'reborn.exe','tools/reborncli.exe','admin/rebornadmin.exe'}
    if not required.issubset(names): raise RuntimeError('Manifest missing portable components')
    return {'verified':not bad,'files':len(names),'missing_or_changed':bad}
