"""Deterministic tar / tar.gz archives of a distribution directory."""
from __future__ import annotations

import gzip
import hashlib
import os
import tarfile
from pathlib import Path


class _HashWriter:
    def __init__(self, sink=None):
        self.h, self.sink, self.size = hashlib.sha256(), sink, 0

    def write(self, b):
        self.h.update(b)
        self.size += len(b)
        if self.sink is not None:
            self.sink.write(b)
        return len(b)

    def flush(self):
        if self.sink is not None:
            self.sink.flush()


def entries(root: Path) -> list[str]:
    """All relative paths (dirs and files), sorted bytewise for a stable order."""
    out = []
    for dp, dns, fns in os.walk(root):
        rel = os.path.relpath(dp, root)
        for n in dns + fns:
            out.append(n if rel == '.' else f'{rel}/{n}')
    return sorted(out, key=lambda s: s.encode())


def write_archive(dist: Path, name: str, mtime: int, out_dir: Path) -> dict:
    """Write <name>.tar.gz with normalized metadata (owner 0:0, fixed mtime, 0644/0755,
    GNU format, gzip header without name/time). Returns the tar and tar.gz sha256."""
    out_dir.mkdir(parents=True, exist_ok=True)
    gz_path = out_dir / f'{name}.tar.gz'
    tmp = gz_path.with_suffix('.gz.tmp')
    with open(tmp, 'wb') as f:
        gz_hash = _HashWriter(f)
        gz = gzip.GzipFile(filename='', mode='wb', fileobj=gz_hash, mtime=0, compresslevel=9)
        tar_hash = _HashWriter(gz)
        with tarfile.open(fileobj=tar_hash, mode='w|', format=tarfile.GNU_FORMAT) as tf:
            def add(rel, path):
                st = path.lstat()
                ti = tarfile.TarInfo(f'{name}/{rel}' if rel else name)
                ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = mtime, 0, 0, '', ''
                if path.is_dir():
                    ti.type, ti.mode = tarfile.DIRTYPE, 0o755
                    tf.addfile(ti)
                else:
                    ti.mode = 0o755 if st.st_mode & 0o100 else 0o644
                    ti.size = st.st_size
                    with open(path, 'rb') as fh:
                        tf.addfile(ti, fh)
            add('', dist)
            for rel in entries(dist):
                add(rel, dist / rel)
        gz.close()
    os.replace(tmp, gz_path)
    gz_sha = gz_hash.h.hexdigest()
    (out_dir / f'{name}.tar.gz.sha256').write_text(f'{gz_sha}  {name}.tar.gz\n')
    return {'file': gz_path.name, 'sha256': gz_sha, 'size': gz_hash.size,
            'tar_sha256': tar_hash.h.hexdigest(), 'tar_size': tar_hash.size}
