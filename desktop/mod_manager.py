"""Manage local Unreal patch packages without replacing game archives."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path, PurePosixPath


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@lru_cache(maxsize=64)
def _package_assets(repak, path, size, mtime):
    try:
        proc = subprocess.run([str(repak), 'list', str(path)], capture_output=True,
                              text=True, encoding='utf-8', errors='replace', timeout=8,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('无法读取 Pak 清单：' + path.name) from exc
    if proc.returncode:
        raise ValueError('repak 无法读取 Pak 清单：' + path.name)
    assets = set()
    for raw in proc.stdout.splitlines():
        entry = PurePosixPath(raw.strip().replace('\\', '/').lower())
        if not entry.name:
            continue
        if entry.suffix in ('.uasset', '.uexp', '.ubulk', '.umap'):
            entry = entry.with_suffix('')
        if entry.name.startswith('dt_'):
            assets.add('数据表 ' + entry.name)
        assets.add(str(entry))
    return assets


class ModLibrary:
    def __init__(self, app_dir, repak):
        self.root = Path(app_dir) / 'mods'
        self.repak = Path(repak)

    def _assets(self, path):
        stat = path.stat()
        return _package_assets(self.repak, path, stat.st_size, stat.st_mtime_ns)

    def _paks_dir(self, raw_path):
        path = Path(str(raw_path or '').strip())
        if not path.is_absolute():
            raise ValueError('请选择游戏的 ProjectA\\Content\\Paks 目录')
        path = path.resolve()
        if tuple(part.lower() for part in path.parts[-3:]) != ('projecta', 'content', 'paks'):
            raise ValueError('目标必须是游戏的 ProjectA\\Content\\Paks 目录')
        if not (path / 'pakchunk0-Windows.pak').is_file():
            raise ValueError('该目录未找到游戏主包 pakchunk0-Windows.pak')
        return path

    def _write_meta(self, folder, meta):
        staging = folder / 'mod.json.tmp'
        staging.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
        staging.replace(folder / 'mod.json')

    def _entries(self):
        for file in sorted(self.root.glob('*/mod.json')):
            meta = json.loads(file.read_text(encoding='utf-8'))
            yield file.parent, meta

    def import_package(self, source_path, version):
        source = Path(str(source_path or '').strip()).resolve(strict=True)
        if not source.is_file() or not source.name.lower().endswith('_p.pak'):
            raise ValueError('请选择已有的 *_P.pak 补丁包')
        if not self._assets(source):
            raise ValueError('Pak 没有可识别的资源')
        checksum = _digest(source)
        if any(meta['sha256'] == checksum for _, meta in self._entries()):
            raise ValueError('已导入同一份 Pak')
        uid = uuid.uuid4().hex
        folder = self.root / uid
        folder.mkdir(parents=True)
        dest = folder / source.name
        try:
            shutil.copyfile(source, dest)
            if _digest(dest) != checksum:
                raise ValueError('源文件在导入时发生变化，请重试')
            self._write_meta(folder, dict(id=uid, filename=source.name, version=str(version or '').strip(),
                                         sha256=checksum, enabledIn=''))
        except Exception:
            dest.unlink(missing_ok=True)
            (folder / 'mod.json.tmp').unlink(missing_ok=True)
            folder.rmdir()
            raise

    def status(self, game_path=None):
        target = self._paks_dir(game_path) if game_path else None
        installed = {}
        unreadable = []
        if target:
            for path in target.iterdir():
                if path.is_file() and path.name.lower().endswith('_p.pak'):
                    try:
                        installed[path] = self._assets(path)
                    except ValueError:
                        unreadable.append(path.name)
        packages = [(folder, meta, self._assets(folder / meta['filename'])) for folder, meta in self._entries()]
        entries = []
        for folder, meta, assets in packages:
            source = folder / meta['filename']
            state = 'disabled'
            if meta['enabledIn']:
                deployed = Path(meta['enabledIn']) / source.name
                state = 'enabled' if deployed.is_file() and _digest(deployed) == meta['sha256'] else 'changed'
            conflicts = []
            for path, paths in installed.items():
                if meta['enabledIn'] and path == Path(meta['enabledIn']) / source.name:
                    continue
                overlaps = assets & paths
                if overlaps:
                    tables = sorted(x for x in overlaps if x.startswith('数据表 '))
                    conflicts.append(dict(file=path.name, paths=(tables or sorted(overlaps))[:8]))
            library_conflicts = [dict(file=other['filename'], paths=sorted(assets & paths)[:8])
                                 for _, other, paths in packages
                                 if other['id'] != meta['id'] and assets & paths]
            entries.append(dict(id=meta['id'], name=source.name, version=meta['version'], state=state,
                                location=meta['enabledIn'], conflicts=conflicts,
                                libraryConflicts=library_conflicts,
                                tables=sorted(x for x in assets if x.startswith('数据表 ')),
                                backups=sum(1 for _ in (folder / 'backup').glob('*.pak'))))
        return dict(mods=entries, unreadable=unreadable)

    def toggle(self, body):
        if type(body.get('enable')) is not bool:
            raise ValueError('请选择启用或停用')
        uid = str(body.get('id') or '')
        pair = next(((folder, meta) for folder, meta in self._entries() if meta['id'] == uid), None)
        if pair is None:
            raise ValueError('找不到已导入的 Mod')
        folder, meta = pair
        filename = meta['filename']
        target = self._paks_dir(body.get('game_path'))
        if Path(filename).name != filename or not filename.lower().endswith('_p.pak'):
            raise ValueError('Mod 文件名不合法')
        dest = target / filename
        if body.get('enable') is True:
            if meta['enabledIn'] or dest.exists() or dest.is_symlink():
                raise ValueError('该 Mod 已启用，或 Paks 中存在同名文件')
            game_version = str(body.get('game_version') or '').strip()
            if game_version and meta['version'] and game_version != meta['version']:
                raise ValueError('Mod 声明版本与填写的游戏版本不同')
            entry = next(row for row in self.status(target)['mods'] if row['id'] == uid)
            if entry['conflicts'] and body.get('confirmed_conflicts') != entry['conflicts']:
                return dict(conflicts=entry['conflicts'], changed=False)
            source = folder / filename
            if _digest(source) != meta['sha256']:
                raise ValueError('库内 Pak 已变化，请核对文件')
            with tempfile.NamedTemporaryFile(dir=target, suffix='.tmp', delete=False) as file:
                staging = Path(file.name)
            try:
                shutil.copyfile(source, staging)
                if _digest(staging) != meta['sha256']:
                    raise ValueError('复制校验失败')
                # 在同目录安装，目标存在时底层操作拒绝覆盖。
                if os.name == 'nt':
                    staging.rename(dest)
                else:
                    os.link(staging, dest)
                try:
                    meta['enabledIn'] = str(target)
                    self._write_meta(folder, meta)
                except Exception:
                    dest.unlink()
                    raise
            finally:
                staging.unlink(missing_ok=True)
        else:
            if not meta['enabledIn'] or target != Path(meta['enabledIn']):
                raise ValueError('请选择此 Mod 启用时的游戏 Paks 目录')
            if dest.is_symlink() or not dest.is_file() or _digest(dest) != meta['sha256']:
                raise ValueError('已安装 Pak 缺失或已被外部替换，请人工核对')
            backup = folder / 'backup' / (uuid.uuid4().hex + '.pak')
            backup.parent.mkdir(exist_ok=True)
            shutil.copy2(dest, backup)
            if _digest(backup) != meta['sha256'] or _digest(dest) != meta['sha256']:
                raise ValueError('备份校验失败，已保留安装文件')
            dest.unlink()
            meta['enabledIn'] = ''
            self._write_meta(folder, meta)
        return dict(changed=True)
