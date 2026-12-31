"""Assemble a clean per-user NSIS installer with bundled local dependencies."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'desktop'))
from mod_manager import ModLibrary


def quote(value):
    return str(value).replace('$', '$$').replace('"', '$\\"')


def build(compiler):
    out = ROOT / 'desktop-app/releases' / datetime.now().strftime('%Y%m%d-%H%M%S')
    payload = out / 'payload'
    payload.mkdir(parents=True)
    files = ['SUTKMod.pyw', 'MemScan.py', 'README.md', 'desktop/server.py', 'desktop/mod_manager.py']
    files += ['desktop/' + name for name in (
        'names_zh.json', 'cities_zh.json', 'troop_kinds_zh.json',
        'officials_han_staffing.json', 'game_titles_zh.json')]
    for name in files:
        dest = payload / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
    for name in ('桌面版使用说明.md', '使用说明.md', '经验总结.md'):
        shutil.copy2(ROOT / 'docs' / name, payload / name)
    for name in ('python', 'desktop/static', 'desktop/data'):
        shutil.copytree(ROOT / name, payload / name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyo'))
    # Include only assets referenced by the production entry point and its chunks.
    index = (payload / 'desktop/static/index.html').read_text(encoding='utf-8')
    import re
    assets = payload / 'desktop/static/assets'
    wanted = set(re.findall(r'assets/([^"\s]+)', index))
    pending = list(wanted)
    while pending:
        filename = pending.pop()
        asset = assets / filename
        if not asset.is_file():
            raise ValueError('Missing frontend asset: ' + filename)
        if asset.suffix != '.js':
            continue
        for child in re.findall(r'["\']\./([^"\']+\.(?:js|css))["\']', asset.read_text(encoding='utf-8')):
            if child not in wanted:
                wanted.add(child)
                pending.append(child)
    for asset in assets.iterdir():
        if asset.is_file() and asset.name not in wanted:
            asset.unlink()
    tools = payload / 'desktop/tools'
    tools.mkdir()
    shutil.copy2(ROOT / 'desktop/tools/repak.exe', tools)
    executable = ROOT / 'desktop-app/src-tauri/target/release/sutk-mod.exe'
    shutil.copy2(executable, payload / 'SUTK修改器.exe')

    library = ModLibrary(payload, tools / 'repak.exe')
    packages = sorted((ROOT / 'mods').glob('*/*.pak')) + sorted((ROOT / 'mods').glob('*/*/*.pak'))
    for pak in packages:
        library.import_package(str(pak), 'Steam Demo build 26970812')
    if any(row['state'] != 'disabled' for row in library.status()['mods']):
        raise ValueError('A bundled Mod must start disabled')
    checksums = {str(path.relative_to(payload)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in payload.rglob('*') if path.is_file()}
    (out / 'payload-sha256.json').write_text(json.dumps(checksums, ensure_ascii=False, indent=2), encoding='utf-8')
    (out / 'README.txt').write_text(
        '双击 SUTK修改器-1.0.0-Setup.exe 安装，完成后从桌面快捷方式启动。\n'
        '内置 Python、桌面界面和 9 个本地 Mod，Mod 默认停用。\n'
        '运行界面需要 Windows 的 Microsoft Edge WebView2。\n'
        '卸载保留用户配置、存档备份和 Mod 数据，可按需手动清理。\n', encoding='utf-8')
    regular = [path for path in payload.rglob('*') if path.is_file() and path.relative_to(payload).parts[0] != 'mods']
    mod_files = [path for path in payload.rglob('*') if path.is_file() and path.relative_to(payload).parts[0] == 'mods']
    installer = out / 'SUTK修改器-1.0.0-Setup.exe'
    lines = [
        'Unicode True', '!include "MUI2.nsh"', '!include "LogicLib.nsh"',
        'Name "SUTK 修改器"', f'OutFile "{quote(installer)}"',
        'InstallDir "$LOCALAPPDATA\\Programs\\SUTKMod"',
        'InstallDirRegKey HKCU "Software\\SUTKMod" "InstallDir"',
        'RequestExecutionLevel user', 'SetCompressor /SOLID lzma', 'SetCompressorDictSize 32',
        'VIProductVersion "1.0.0.0"',
        'VIAddVersionKey "ProductName" "SUTK 修改器"',
        'VIAddVersionKey "FileDescription" "SUTK 修改器安装程序"',
        'VIAddVersionKey "FileVersion" "1.0.0"',
        'VIAddVersionKey "LegalCopyright" "SUTK Mod Tools"',
        f'Icon "{quote(ROOT / "desktop-app/src-tauri/icons/icon.ico")}"',
        '!define MUI_ABORTWARNING', '!insertmacro MUI_PAGE_WELCOME',
        '!insertmacro MUI_PAGE_COMPONENTS', '!insertmacro MUI_PAGE_DIRECTORY',
        '!insertmacro MUI_PAGE_INSTFILES', '!insertmacro MUI_PAGE_FINISH',
        '!insertmacro MUI_UNPAGE_CONFIRM', '!insertmacro MUI_UNPAGE_INSTFILES',
        '!insertmacro MUI_LANGUAGE "SimpChinese"',
        'Section "应用程序（必选）" Main', 'SectionIn RO', 'SetShellVarContext current',
    ]
    for path in regular:
        rel = path.relative_to(payload)
        directory = str(rel.parent).replace('/', '\\')
        lines.extend([f'SetOutPath "$INSTDIR\\{quote(directory)}"', f'File "{quote(path)}"'])
    lines.append('SetOverwrite off')
    for path in mod_files:
        directory = str(path.relative_to(payload).parent).replace('/', '\\')
        lines.extend([f'SetOutPath "$INSTDIR\\{quote(directory)}"', f'File "{quote(path)}"'])
    lines.extend([
        'SetOverwrite on', 'SetOutPath "$INSTDIR"', 'WriteUninstaller "$INSTDIR\\Uninstall.exe"',
        'WriteRegStr HKCU "Software\\SUTKMod" "InstallDir" "$INSTDIR"',
        'WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod" "DisplayName" "SUTK 修改器"',
        'WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod" "DisplayVersion" "1.0.0"',
        'WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod" "UninstallString" \'$\\"$INSTDIR\\Uninstall.exe$\\"\'',
        'WriteRegStr HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod" "DisplayIcon" "$INSTDIR\\SUTK修改器.exe"',
        'WriteRegDWORD HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod" "NoModify" 1',
        'CreateDirectory "$SMPROGRAMS\\SUTK 修改器"',
        'CreateShortcut "$SMPROGRAMS\\SUTK 修改器\\SUTK 修改器.lnk" "$INSTDIR\\SUTK修改器.exe"',
        'CreateShortcut "$SMPROGRAMS\\SUTK 修改器\\卸载.lnk" "$INSTDIR\\Uninstall.exe"',
        'SectionEnd', 'Section "桌面快捷方式"',
        'CreateShortcut "$DESKTOP\\SUTK 修改器.lnk" "$INSTDIR\\SUTK修改器.exe"', 'SectionEnd',
        'Section "Uninstall"', 'SetShellVarContext current',
        'Delete "$DESKTOP\\SUTK 修改器.lnk"',
        'Delete "$SMPROGRAMS\\SUTK 修改器\\SUTK 修改器.lnk"',
        'Delete "$SMPROGRAMS\\SUTK 修改器\\卸载.lnk"',
        'RMDir "$SMPROGRAMS\\SUTK 修改器"',
    ])
    # Explicit installed filenames preserve generated user configuration, backups and Mods.
    for path in regular:
        lines.append('Delete "$INSTDIR\\' + quote(str(path.relative_to(payload))) + '"')
    directories = sorted({path.parent for path in regular}, key=lambda path: len(path.parts), reverse=True)
    for directory in directories:
        if directory != payload:
            lines.append('RMDir "$INSTDIR\\' + quote(str(directory.relative_to(payload))) + '"')
    lines.extend(['Delete "$INSTDIR\\Uninstall.exe"', 'RMDir "$INSTDIR"',
                  'DeleteRegKey HKCU "Software\\SUTKMod"',
                  'DeleteRegKey HKCU "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SUTKMod"', 'SectionEnd'])
    script = out / 'installer.nsi'
    script.write_text('\n'.join(lines) + '\n', encoding='utf-8-sig')
    subprocess.run([str(compiler), '/V2', str(script)], check=True)
    if installer.stat().st_size < 1000000 or installer.read_bytes()[:2] != b'MZ':
        raise ValueError('Installer output is invalid')
    print(json.dumps(dict(installer=str(installer), size=installer.stat().st_size,
                         payload=str(payload), bundled_mods=len(packages)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True, type=Path)
    build(parser.parse_args().compiler.resolve(strict=True))
