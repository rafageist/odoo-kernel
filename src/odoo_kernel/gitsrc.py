"""Read-only access to one upstream commit through the git CLI (no checkout needed)."""
from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


class GitError(RuntimeError):
    pass


def _run(args, *, input=None, text=True, check=True):
    p = subprocess.run(args, input=input, capture_output=True, text=text)
    if check and p.returncode:
        err = p.stderr if text else p.stderr.decode(errors='replace')
        raise GitError(f"{' '.join(map(str, args))}: {err.strip()}")
    return p


@dataclass
class GitSource:
    cache: Path
    commit: str
    repository: str | None = None
    branch: str | None = None          # only used as a fetch fallback

    def git(self, *args, **kw):
        return _run(['git', '-C', str(self.cache), *args], **kw)

    # -- acquisition -------------------------------------------------------------------------
    def has_commit(self) -> bool:
        return _run(['git', '-C', str(self.cache), 'cat-file', '-e', f'{self.commit}^{{commit}}'],
                    check=False).returncode == 0

    def _is_own_repo(self) -> bool:
        res = _run(['git', '-C', str(self.cache), 'rev-parse', '--absolute-git-dir'], check=False)
        return res.returncode == 0 and Path(res.stdout.strip()).resolve() in (
            (self.cache / '.git').resolve(), self.cache.resolve())

    def ensure(self) -> 'GitSource':
        """Make sure the commit is present in the cache (shallow fetch by SHA if needed)."""
        if not self.cache.exists() or not self.has_commit():
            if not self.repository:
                raise GitError(f'commit {self.commit} not in {self.cache} and no repository to fetch from')
            self.cache.mkdir(parents=True, exist_ok=True)
            if not self._is_own_repo():
                # never reuse an enclosing repository (e.g. a cache inside a project checkout)
                self.git('init', '-q')
            url = self.git('remote', 'get-url', 'origin', check=False)
            if url.returncode:
                self.git('remote', 'add', 'origin', self.repository)
            elif url.stdout.strip() != self.repository:
                self.git('remote', 'set-url', 'origin', self.repository)
            self._fetch()
        self.commit = self.git('rev-parse', f'{self.commit}^{{commit}}').stdout.strip()
        return self

    def _fetch(self, attempts: int = 4) -> None:
        """Shallow fetch by SHA, retried with backoff. GitHub can briefly answer "not our ref" for a
        commit just after its branch moves; as a last resort fetch the branch tip with some depth."""
        err = None
        for i in range(attempts):
            res = self.git('fetch', '-q', '--depth', '1', 'origin', self.commit, check=False)
            if res.returncode == 0:
                return
            err = res.stderr.strip()
            print(f'git fetch {self.commit[:12]} failed (attempt {i + 1}/{attempts}): {err}', file=sys.stderr)
            if i + 1 < attempts:
                time.sleep(5 * 2 ** i)
        if self.branch:
            self.git('fetch', '-q', '--depth', '200', 'origin', f'refs/heads/{self.branch}', check=False)
            if self.has_commit():
                return
        raise GitError(f'cannot fetch {self.commit} from {self.repository}: {err}')

    # -- queries -----------------------------------------------------------------------------
    def commit_timestamp(self) -> int:
        return int(self.git('show', '-s', '--format=%ct', self.commit).stdout.strip())

    def commit_date(self) -> str:
        return self.git('show', '-s', '--format=%cI', self.commit).stdout.strip()

    def tree_id(self, path: str = '') -> str:
        spec = f'{self.commit}:{path}' if path else f'{self.commit}^{{tree}}'
        return self.git('rev-parse', spec).stdout.strip()

    def exists(self, path: str) -> bool:
        return self.git('cat-file', '-e', f'{self.commit}:{path}', check=False).returncode == 0

    def ls_tree(self, *paths: str, recursive=True) -> dict[str, tuple[str, str]]:
        """path -> (mode, blob sha1) for the files at the commit."""
        args = ['ls-tree', '-z', '--full-tree']
        if recursive:
            args.append('-r')
        out = self.git(*args, self.commit, '--', *paths, text=False).stdout
        res = {}
        for entry in out.split(b'\0'):
            if entry:
                meta, path = entry.split(b'\t', 1)
                mode, _type, sha = meta.decode().split()
                res[path.decode()] = (mode, sha)
        return res

    def names(self, path: str) -> list[str]:
        out = self.git('ls-tree', '--name-only', '-z', self.commit, path.rstrip('/') + '/', text=False).stdout
        return [p.decode() for p in out.split(b'\0') if p]

    def read_many(self, paths: list[str]) -> dict[str, bytes]:
        if not paths:
            return {}
        data = self.git('cat-file', '--batch', input=''.join(f'{self.commit}:{p}\n' for p in paths).encode(),
                        text=False).stdout
        res, pos = {}, 0
        for p in paths:
            nl = data.index(b'\n', pos)
            header = data[pos:nl].split()
            if header[-1] == b'missing':
                raise GitError(f'{p} missing at {self.commit}')
            size = int(header[2])
            res[p] = data[nl + 1:nl + 1 + size]
            pos = nl + 1 + size + 1
        return res

    def read(self, path: str) -> bytes:
        return self.read_many([path])[path]

    def archive_stream(self, pathspecs: list[str]):
        """Popen streaming `git archive` (tar) of the pathspecs."""
        return subprocess.Popen(['git', '-C', str(self.cache), 'archive', '--format=tar', self.commit, '--', *pathspecs],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def grep_lines(self, pattern: str, pathspecs: list[str]) -> list[tuple[str, int, str]]:
        """(path, line number, line) of every match (POSIX ERE, text files) at the commit."""
        p = self.git('grep', '-nIE', '-e', pattern, self.commit, '--', *pathspecs, check=False)
        if p.returncode not in (0, 1):
            raise GitError(f'git grep failed: {p.stderr.strip()}')
        hits = []
        for ln in p.stdout.splitlines():
            _, path, num, text = ln.split(':', 3)
            hits.append((path, int(num), text))
        return hits

    def grep(self, pattern: str, pathspecs: list[str]) -> list[str]:
        p = self.git('grep', '-hoE', pattern, self.commit, '--', *pathspecs, check=False)
        return p.stdout.split()
