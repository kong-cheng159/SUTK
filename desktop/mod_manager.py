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

    def _profiles_path(self):
        return self.root / 'profiles.json'

    def profiles(self):
        path = self._profiles_path()
        if not path.is_file():
            return []
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        return data if isinstance(data, list) else []

    def save_profile(self, body):
        name = str(body.get('name') or '').strip()
        ids = body.get('ids')
        if not name or not isinstance(ids, list):
            raise ValueError('请填写配置名称并选择 Mod')
        known = {meta['id'] for _, meta in self._entries()}
        selected = list(dict.fromkeys(str(uid) for uid in ids if str(uid) in known))
        if not selected:
            raise ValueError('配置至少需要一个有效 Mod')
        profiles = [item for item in self.profiles() if item.get('name') != name]
        profiles.append(dict(name=name, ids=selected, game_version=str(body.get('game_version') or '').strip()))
        self.root.mkdir(parents=True, exist_ok=True)
        self._profiles_path().write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding='utf-8')
        return dict(name=name, ids=selected)

    def batch_preview(self, body):
        ids = body.get('ids')
        if not isinstance(ids, list) or not ids:
            raise ValueError('请选择要启用的 Mod')
        target = self._paks_dir(body.get('game_path'))
        game_version = str(body.get('game_version') or '').strip()
        status = {row['id']: row for row in self.status(target)['mods']}
        result = []
        for uid in dict.fromkeys(str(item) for item in ids):
            row = status.get(uid)
            if not row:
                result.append(dict(id=uid, action='skip', reason='找不到 Mod'))
            elif row['state'] == 'enabled':
                result.append(dict(id=uid, name=row['name'], action='skip', reason='已经启用'))
            elif row['state'] == 'changed':
                result.append(dict(id=uid, name=row['name'], action='skip', reason='安装文件已变化'))
            elif game_version and row['version'] and game_version != row['version']:
                result.append(dict(id=uid, name=row['name'], action='skip', reason='游戏版本不匹配'))
            elif row['conflicts'] or row['libraryConflicts']:
                overlaps = row['conflicts'] + row['libraryConflicts']
                result.append(dict(id=uid, name=row['name'], action='confirm', reason='存在资源重叠，请确认覆盖关系', conflicts=overlaps))
            else:
                result.append(dict(id=uid, name=row['name'], action='enable', reason='可以启用'))
        return dict(items=result, target=str(target))

    def batch_apply(self, body):
        preview = self.batch_preview(body)
        force = body.get('confirmed') is True
        results = []
        for item in preview['items']:
            if item['action'] == 'enable' or (item['action'] == 'confirm' and force):
                payload = dict(body, id=item['id'], enable=True,
                               confirmed_conflicts=item.get('conflicts') if force else None)
                outcome = self.toggle(payload)
                results.append(dict(id=item['id'], name=item.get('name', ''), status='enabled', detail=outcome))
            else:
                results.append(dict(id=item['id'], name=item.get('name', ''), status='skipped', reason=item['reason']))
        return dict(target=preview['target'], results=results)

    def resolve_conflict(self, body):
        uid = str(body.get('id') or '')
        target = self._paks_dir(body.get('game_path'))
        rows = self.status(target)['mods']
        keep = next((row for row in rows if row['id'] == uid), None)
        if keep is None:
            raise ValueError('找不到要保留的 Mod')
        installed_names = {item['file'] for item in keep.get('conflicts', [])}
        disabled = []
        for row in rows:
            if row['state'] == 'enabled' and row['name'] in installed_names and row['id'] != uid:
                self.toggle(dict(body, id=row['id'], enable=False))
                disabled.append(dict(id=row['id'], name=row['name']))
        refreshed = self.status(target)['mods']
        keep = next(row for row in refreshed if row['id'] == uid)
        if keep['state'] != 'enabled':
            self.toggle(dict(body, id=uid, enable=True, confirmed_conflicts=keep.get('conflicts', [])))
        return dict(target=str(target), kept=dict(id=uid, name=keep['name']), disabled=disabled)

    def backups(self):
        rows = []
        for folder, meta in self._entries():
            for path in sorted((folder / 'backup').glob('*.pak')):
                rows.append(dict(id=meta['id'], name=meta['filename'], backup=path.name,
                                 size=path.stat().st_size, modified=path.stat().st_mtime_ns))
        return rows

    def restore_backup(self, body):
        uid = str(body.get('id') or '')
        backup_name = str(body.get('backup') or '')
        pair = next(((folder, meta) for folder, meta in self._entries() if meta['id'] == uid), None)
        if pair is None or Path(backup_name).name != backup_name:
            raise ValueError('找不到备份文件')
        folder, meta = pair
        backup = folder / 'backup' / backup_name
        if not backup.is_file() or _digest(backup) != meta['sha256']:
            raise ValueError('备份文件校验失败')
        target = self._paks_dir(body.get('game_path'))
        dest = target / meta['filename']
        if dest.exists():
            raise ValueError('目标目录已有同名文件，请先核对或移除')
        shutil.copy2(backup, dest)
        if _digest(dest) != meta['sha256']:
            dest.unlink(missing_ok=True)
            raise ValueError('恢复后的文件校验失败')
        meta['enabledIn'] = str(target)
        self._write_meta(folder, meta)
        return dict(id=uid, name=meta['filename'], target=str(dest))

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

    def scan_import(self, folder_path, version):
        folder = Path(str(folder_path or '').strip()).resolve(strict=True)
        if not folder.is_dir():
            raise ValueError('请选择 Mod 文件夹')
        candidates = sorted(path for path in folder.rglob('*_P.pak') if path.is_file())
        if not candidates:
            raise ValueError('文件夹内没有找到 *_P.pak Mod 包')
        results = []
        for path in candidates:
            try:
                self.import_package(str(path), version)
                results.append(dict(file=path.name, status='imported', reason='已导入'))
            except ValueError as exc:
                results.append(dict(file=path.name, status='skipped', reason=str(exc)))
        return dict(folder=str(folder), total=len(candidates),
                    imported=sum(item['status'] == 'imported' for item in results),
                    skipped=sum(item['status'] == 'skipped' for item in results), results=results)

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
                    values = tables or sorted(overlaps)
                    conflicts.append(dict(file=path.name, paths=values[:50], total=len(values)))
            library_conflicts = [dict(file=other['filename'], paths=sorted(assets & paths)[:50], total=len(assets & paths))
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
