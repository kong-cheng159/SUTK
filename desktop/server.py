# -*- coding: utf-8 -*-
"""SUTK 修改器桌面界面。

只调用上一级目录里的 SUTKMod.pyw / MemScan.py，不改那些文件。
监听 127.0.0.1，不对外网开放。
"""
import importlib.machinery
import importlib.util
import json
import mimetypes
import os
import re
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
STATIC = os.path.join(HERE, 'static')


def _proj_doc(name):
    """用户文档优先 docs/，兼容旧版在仓库根目录。"""
    for rel in (os.path.join('docs', name), name):
        path = os.path.join(PROJ, rel)
        if os.path.isfile(path):
            return path
    return os.path.join(PROJ, 'docs', name)
NAMES_PATH = os.path.join(HERE, 'names_zh.json')
CITIES_PATH = os.path.join(HERE, 'cities_zh.json')
TROOP_KINDS_PATH = os.path.join(HERE, 'troop_kinds_zh.json')
HAN_OFFICIALS_PATH = os.path.join(HERE, 'officials_han_staffing.json')
OFFICIALS_MOD_PATH = os.path.join(HERE, 'data', 'officials_mod.json')
GAME_TITLES_PATH = os.path.join(HERE, 'game_titles_zh.json')
PORT = 8731
APP_ID = 'sutk-desktop'
API_VERSION = 2

sys.path.insert(0, PROJ)
from desktop.mod_manager import ModLibrary


def _load(name, filename):
    path = os.path.join(PROJ, filename)
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


M = _load('sutkmod_desktop', 'SUTKMod.pyw')
MS = _load('memscan_desktop', 'MemScan.py')
M.NOGUI = True


def _apply_app_dir():
    """Tauri 启动时把配置、备份、历史放到 exe 旁边，不改 SUTKMod.pyw。"""
    base = os.environ.get('SUTK_APP_DIR', '').strip()
    if not base:
        return
    base = os.path.abspath(base)
    os.makedirs(base, exist_ok=True)
    M.APP_DIR = base
    M.BACKUP_DIR = os.path.join(base, 'backup')
    M.HISTORY_DIR = os.path.join(base, 'history')
    M.TRASH_DIR = os.path.join(M.HISTORY_DIR, '_trash')
    M.CONFIG_PATH = os.path.join(base, 'config.json')
    try:
        MS.STATE_FILE = os.path.join(base, 'memscan.json')
    except Exception:
        pass


_apply_app_dir()

LOCK = threading.Lock()
HTTPD = None


class Capture:
    def __init__(self):
        self.lines = []
        self._old = None

    def __enter__(self):
        self._old = M.log

        def hook(msg):
            text = str(msg)
            if text:
                self.lines.extend(text.splitlines())

        M.log = hook
        return self

    def __exit__(self, *exc):
        M.log = self._old


def _cfg():
    cfg = M.load_cfg()
    M.apply_caps(cfg)
    return cfg


def _save_path(name):
    base = os.path.basename(str(name or ''))
    if not base or base != str(name) or not base.lower().endswith('.sav'):
        raise ValueError('存档名不合法')
    path = os.path.join(M.SAVES_DIR, base)
    if not os.path.isfile(path):
        raise ValueError('找不到存档: ' + base)
    return path


def _public_cfg(cfg):
    secs = M.parse_sections(cfg.get('sections')) or set()
    return {
        'scope': cfg.get('scope') or 'player',
        'sections': [k for k in M.SECTIONS_ALL if k in secs] if cfg.get('sections') != 'all'
        else list(M.SECTIONS_ALL),
        'sections_all': cfg.get('sections') == 'all' or secs == set(M.SECTIONS_ALL),
        'auto_apply': bool(cfg.get('auto_apply')),
        'snapshot_game': bool(cfg.get('snapshot_game')),
        'hotkey': bool(cfg.get('hotkey', True)),
        'caps': {k: M.CAPS.get(k) for k in M.CAPS},
        'stats': {k: M.STATS.get(k) for k in M.STAT_KEYS},
        'saves_dir': M._norm_user_path(cfg.get('saves_dir')),
        'extern_path': M._norm_user_path(cfg.get('extern_path')),
        'team_presets': M.get_team_presets(cfg),
    }


def _apply_path_fields(cfg, body):
    lines = []
    if 'saves_dir' in body:
        raw = body.get('saves_dir')
        if raw is None or str(raw).strip() == '':
            cfg['saves_dir'] = ''
            lines.append('存档目录已恢复为系统默认')
        else:
            p = M._norm_user_path(raw)
            if not os.path.isdir(p):
                raise ValueError('存档目录不存在或不是文件夹: ' + p)
            cfg['saves_dir'] = p
            lines.append('存档目录: ' + p)
    if 'extern_path' in body:
        raw = body.get('extern_path')
        if raw is None or str(raw).strip() == '':
            cfg['extern_path'] = ''
            lines.append('自建模板路径已随存档目录自动推导')
        else:
            p = M._norm_user_path(raw)
            if not os.path.isfile(p):
                raise ValueError('找不到 ExternPersonage.sav: ' + p)
            cfg['extern_path'] = p
            lines.append('自建模板: ' + p)
    if 'saves_dir' in body or 'extern_path' in body:
        M.apply_path_cfg(cfg)
    return lines


def api_status():
    M.seed_team_presets_if_empty()
    cfg = _cfg()
    n = 0
    if os.path.isdir(M.SAVES_DIR):
        n = len([x for x in os.listdir(M.SAVES_DIR) if x.lower().endswith('.sav')])
    try:
        admin = bool(MS.is_admin())
    except Exception:
        admin = False
    try:
        watchers = M._list_watcher_pids()
    except Exception:
        watchers = []
    return {
        'app': APP_ID,
        'api_version': API_VERSION,
        'features': {
            'custom_generals': True,
            'officials': True,
        },
        'saves_dir': M.SAVES_DIR,
        'saves_dir_default': M.default_saves_dir(),
        'saves_dir_ok': os.path.isdir(M.SAVES_DIR),
        'extern_path': M.EXTERN_PATH,
        'extern_path_default': M.default_extern_path(),
        'extern_ok': os.path.isfile(M.EXTERN_PATH),
        'backup_dir': M.BACKUP_DIR,
        'history_dir': M.HISTORY_DIR,
        'save_count': n,
        'game_running': bool(M.game_running()),
        'admin': admin,
        'watchers': watchers,
        'modules': [{'key': k, 'name': M.SECTIONS_NAME[k], 'tip': M.SECTIONS_TIP[k]}
                    for k in M.SECTIONS_ALL],
        'cap_label': M.CAP_LABEL,
        'stat_label': M.STAT_LABEL,
        'scope_name': M.SCOPE_NAME,
        'cfg': _public_cfg(cfg),
    }


def api_saves():
    _cfg()
    rows = []
    for mt, name, sz in M._saves_sorted():
        path = os.path.join(M.SAVES_DIR, name)
        state, player, money = '读取失败', '', None
        try:
            data = M._sav_json(M.read_sav(path))
            fid = M._player_fid(data)
            if not fid:
                state = '无玩家势力'
            else:
                player = _label_cn(M._faction_label(data, fid))
                money = ((data['factions'][fid].get('info') or {}).get('money'))
                state = '已修改' if money == M.CAPS['money'] else '原档'
        except Exception:
            pass
        rows.append({
            'name': name,
            'mtime': mt,
            'time': time.strftime('%m-%d %H:%M', time.localtime(mt)),
            'size': sz,
            'state': state,
            'player': player,
            'money': money,
            'has_orig': os.path.isfile(M.backup_path(path)),
            'recent': len(rows) == 0,
        })
    return {'saves': rows, 'game_running': bool(M.game_running())}


def _sections(body):
    raw = body.get('sections')
    if raw == 'all' or raw is None:
        return set(M.SECTIONS_ALL)
    if isinstance(raw, str):
        return M.parse_sections(raw) or set()
    return {k for k in raw if k in M.SECTIONS_ALL}


def api_apply(body):
    names = body.get('names') or []
    if isinstance(names, str):
        names = [names]
    names = [os.path.basename(n) for n in names if n]
    if not names:
        raise ValueError('先选择存档')
    secs = _sections(body)
    if not secs:
        raise ValueError('没有勾选任何模块')
    scope = body.get('scope') or _cfg().get('scope') or 'player'
    force = bool(body.get('force'))
    _cfg()
    total = [0, 0, 0]
    lines = []
    if M.game_running():
        lines.append('游戏正在运行：改动要退出到主菜单后重新读档才生效，中途存档会覆盖。')
    with Capture() as cap:
        for name in names:
            _save_path(name)
            done, skipped, failed, part = M.apply_all(
                scope=scope, secs=secs, only=name, force=force)
            total[0] += done
            total[1] += skipped
            total[2] += failed
            lines.extend(part)
    lines.extend(cap.lines)
    lines.append('模块：%s' % M.sections_label(secs))
    lines.append('完成 %d / 已是最新 %d / 失败 %d' % tuple(total))
    return {'lines': lines, 'done': total[0], 'skipped': total[1], 'failed': total[2]}


def api_restore(body):
    names = body.get('names') or []
    if isinstance(names, str):
        names = [names]
    names = [os.path.basename(n) for n in names if n]
    if not names:
        raise ValueError('先选择要还原的存档')
    lines = []
    n = 0
    with Capture() as cap:
        for name in names:
            _save_path(name)
            n1, part = M.restore_all(only=name)
            n += n1
            lines.extend(part)
    lines.extend(cap.lines)
    lines.append('已还原 %d 个存档' % n)
    return {'lines': lines, 'restored': n}


def api_save_config(body):
    cfg = _cfg()
    if 'scope' in body and body['scope'] in M.SCOPE_NAME:
        cfg['scope'] = body['scope']
    if 'sections' in body:
        secs = _sections(body)
        cfg['sections'] = ('all' if secs == set(M.SECTIONS_ALL)
                           else ','.join(k for k in M.SECTIONS_ALL if k in secs))
    if 'auto_apply' in body:
        cfg['auto_apply'] = bool(body['auto_apply'])
    if 'snapshot_game' in body:
        cfg['snapshot_game'] = bool(body['snapshot_game'])
    if 'hotkey' in body:
        cfg['hotkey'] = bool(body['hotkey'])
    caps = body.get('caps') or {}
    cfg.setdefault('caps', {})
    for k, v in caps.items():
        if k in M.CAPS and v is not None and str(v) != '':
            nv, _cut = M.clamp_cap(k, v)
            cfg['caps'][k] = nv
    stats = body.get('stats') or {}
    cfg.setdefault('stats', {})
    for k, v in stats.items():
        if k in M.STAT_KEYS and v is not None and str(v) != '':
            cfg['stats'][k] = max(1, min(M.STAT_MAX, int(float(v))))
    path_lines = _apply_path_fields(cfg, body)
    M.save_cfg(cfg)
    M.apply_caps(cfg)
    lines = path_lines if path_lines else ['配置已保存']
    if path_lines and '配置已保存' not in lines:
        lines.append('配置已保存')
    return {
        'cfg': _public_cfg(cfg),
        'lines': lines,
        'saves_dir': M.SAVES_DIR,
        'extern_path': M.EXTERN_PATH,
    }


def api_open_folder(body):
    kind = (body or {}).get('kind') or 'saves'
    if kind == 'extern':
        path = M.EXTERN_PATH
        if not os.path.isfile(path):
            raise ValueError('文件不存在: ' + path)
        os.startfile(os.path.dirname(path))
    elif kind == 'officials-mod':
        path = OFFICIALS_MOD_PATH
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        if not os.path.isfile(path):
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(
                    {
                        'version': 1,
                        'description': '官职模组：append_rows 追加，override_rows 覆盖同 id',
                        'append_rows': [],
                        'override_rows': [],
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
        os.startfile(folder)
    else:
        path = M.SAVES_DIR
        if not os.path.isdir(path):
            raise ValueError('目录不存在: ' + path)
        os.startfile(path)
    return {'lines': ['已打开: ' + path]}


def _load_json_map(path):
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if v}
    except Exception:
        pass
    return {}


_NAMES = _load_json_map(NAMES_PATH)
_NAMES_LOWER = {str(k).lower(): v for k, v in _NAMES.items()}


def _merge_fullnames_from_locres():
    """names_zh 不全时，用 tools/Game.zh-CN.locres 的 FullName_* 补全。"""
    global _NAMES, _NAMES_LOWER
    path = os.path.join(HERE, 'tools', 'Game.zh-CN.locres')
    helper = os.path.join(HERE, 'tools', 'build_officials.py')
    if not os.path.isfile(path) or not os.path.isfile(helper):
        return
    try:
        spec = importlib.util.spec_from_file_location('sutk_build_officials', helper)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with open(path, 'rb') as f:
            by_ns = mod.parse_locres_bytes(f.read())
        table = by_ns.get('Game') or by_ns.get('game') or {}
        for k, v in table.items():
            ks = str(k)
            if not ks.startswith('FullName_'):
                continue
            cn = str(v or '').strip()
            if not cn:
                continue
            rid = ks[9:]
            if rid.lower() in _NAMES_LOWER:
                continue
            _NAMES[rid] = cn
            _NAMES_LOWER[rid.lower()] = cn
    except Exception:
        pass


_merge_fullnames_from_locres()
_CITIES = _load_json_map(CITIES_PATH)
_TROOP_KINDS = _load_json_map(TROOP_KINDS_PATH)


def _name_from_key(key):
    """personages 键多为小驼峰，names_zh 为大驼峰；按 key 不区分大小写查中文名。"""
    key = str(key or '').strip()
    if not key or key == 'None':
        return ''
    if key in _NAMES:
        return _NAMES[key]
    hit = _NAMES_LOWER.get(key.lower())
    if hit:
        return hit
    camel = key[:1].upper() + key[1:] if key else ''
    if camel in _NAMES:
        return _NAMES[camel]
    return _NAMES_LOWER.get(camel.lower()) or ''


def _name_node_text(node):
    if not isinstance(node, dict):
        return ''
    k = str(node.get('key') or '').strip()
    if not k:
        return ''
    if k.startswith('FullName_'):
        k = k[9:]
    if not k:
        return ''
    if any(ord(c) > 127 for c in k):
        return k
    return _name_from_key(k) or ''

_PANEL_OFFICIAL_ROWS = None
_PANEL_OFFICIAL_NAME = {}
_PANEL_OFFICIAL_IDS = set()
_PANEL_BASE_IDS = set()
_PANEL_MOD_META = {'append': 0, 'override': 0}
_PANEL_CACHE_KEY = None
_FACTION_RANK_LABEL = {}
_CENTRAL_OFFICIAL_CN = {}


def _panel_cache_key():
    parts = []
    for p in (HAN_OFFICIALS_PATH, OFFICIALS_MOD_PATH):
        try:
            parts.append('%s:%d' % (p, os.path.getmtime(p)))
        except Exception:
            parts.append(p + ':missing')
    return '|'.join(parts)


def _load_central_official_cn():
    global _CENTRAL_OFFICIAL_CN
    if _CENTRAL_OFFICIAL_CN:
        return _CENTRAL_OFFICIAL_CN
    try:
        with open(GAME_TITLES_PATH, encoding='utf-8') as f:
            data = json.load(f)
        for r in data.get('central_officials') or []:
            rid = str(r.get('id') or '')
            if rid:
                _CENTRAL_OFFICIAL_CN[rid] = str(r.get('name') or rid)
    except Exception:
        pass
    return _CENTRAL_OFFICIAL_CN


def _load_panel_official_rows():
    """汉系基准表 + data/officials_mod.json（追加/覆盖）。"""
    global _PANEL_OFFICIAL_ROWS, _PANEL_OFFICIAL_NAME, _PANEL_OFFICIAL_IDS
    global _PANEL_BASE_IDS, _PANEL_MOD_META, _PANEL_CACHE_KEY
    key = _panel_cache_key()
    if _PANEL_OFFICIAL_ROWS is not None and key == _PANEL_CACHE_KEY:
        return _PANEL_OFFICIAL_ROWS
    try:
        with open(HAN_OFFICIALS_PATH, encoding='utf-8') as f:
            base_rows = json.load(f).get('rows') or []
    except FileNotFoundError:
        raise ValueError(
            '缺少官职数据文件 officials_han_staffing.json（应在 desktop 目录，与 server.py 同级）'
        )
    except Exception as e:
        raise ValueError('读取官职数据失败: %s' % e)
    _PANEL_BASE_IDS = {str(r['id']) for r in base_rows if r.get('id') is not None}
    by_id = {}
    for r in base_rows:
        rid = str(r['id'])
        by_id[rid] = dict(r)
        by_id[rid]['mod'] = False
    mod_append = 0
    mod_override = 0
    if os.path.isfile(OFFICIALS_MOD_PATH):
        try:
            with open(OFFICIALS_MOD_PATH, encoding='utf-8') as f:
                mod = json.load(f)
            for r in mod.get('override_rows') or []:
                rid = str(r.get('id') or '')
                if not rid:
                    continue
                prev = by_id.get(rid, {'id': rid})
                merged = dict(prev)
                merged.update(r)
                merged['mod'] = True
                by_id[rid] = merged
                if rid in _PANEL_BASE_IDS:
                    mod_override += 1
            cn_map = _load_central_official_cn()
            for r in mod.get('append_rows') or []:
                rid = str(r.get('id') or '')
                if not rid:
                    continue
                row = dict(r)
                row['mod'] = True
                gname = cn_map.get(rid) or ''
                if gname and gname != row.get('name'):
                    row.setdefault('game_name', gname)
                if rid not in by_id:
                    mod_append += 1
                by_id[rid] = row
        except Exception as e:
            raise ValueError('读取官职模组失败: %s' % e)
    def _row_sort(r):
        try:
            lv = int(r.get('level') or 0)
        except Exception:
            lv = 0
        try:
            oid = int(r.get('id') or 0)
        except Exception:
            oid = 0
        return (-lv, -oid)
    rows = sorted(by_id.values(), key=_row_sort)
    _PANEL_OFFICIAL_ROWS = rows
    _PANEL_OFFICIAL_NAME = {str(r['id']): str(r.get('name') or '') for r in rows if r.get('id') is not None}
    _PANEL_OFFICIAL_IDS = set(_PANEL_OFFICIAL_NAME.keys())
    _PANEL_MOD_META = {'append': mod_append, 'override': mod_override}
    _PANEL_CACHE_KEY = key
    return _PANEL_OFFICIAL_ROWS


def _load_han_official_rows():
    return _load_panel_official_rows()


def _load_faction_rank_labels():
    global _FACTION_RANK_LABEL
    if _FACTION_RANK_LABEL:
        return _FACTION_RANK_LABEL
    try:
        with open(GAME_TITLES_PATH, encoding='utf-8') as f:
            data = json.load(f)
        for r in data.get('faction_ranks') or []:
            rid = str(r.get('id') or '')
            if rid:
                name = str(r.get('name') or rid)
                _FACTION_RANK_LABEL[rid] = name
                _FACTION_RANK_LABEL[rid.lower()] = name
    except Exception:
        pass
    return _FACTION_RANK_LABEL


def _official_cn(oid):
    oid = str(oid or '')
    if not oid or oid == 'None':
        return ''
    _load_panel_official_rows()
    return _PANEL_OFFICIAL_NAME.get(oid) or _load_central_official_cn().get(oid) or ''


def _set_person_official(inf, official_id):
    inf = inf or {}
    val = 'None' if not official_id or str(official_id) == 'None' else str(official_id)
    if 'official' in inf:
        return M._set(inf, 'official', val)
    inf['official'] = val
    return True


def _player_generals_for_officials(data, fid):
    """[(pid, cn, official_id, official_name)] 本国在世武将。"""
    _load_han_official_rows()
    out = []
    for pid, per in (data.get('personages') or {}).items():
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            continue
        if inf.get('tag1') in ('Death', 'Dead'):
            continue
        bi = per.get('baseInfo') or {}
        if not bi:
            continue
        oid = str(inf.get('official') or 'None')
        out.append({
            'pid': pid,
            'cn': _person_cn(pid, bi) or pid,
            'official': oid if oid != 'None' else '',
            'official_name': _official_cn(oid),
        })
    out.sort(key=lambda x: (-len(x['cn']), x['cn']))
    return out


def _troop_kind_cn(kind_id):
    k = str(kind_id or '').strip()
    if not k:
        return ''
    return _TROOP_KINDS.get(k) or _TROOP_KINDS.get(k.split('_')[0]) or ''


def _lookup_cn(token):
    return _name_from_key(token)


def _label_cn(label):
    label = str(label or '')
    head, sep, tail = label.partition('(')
    cn = _lookup_cn(head)
    if cn and sep:
        return cn + '(' + tail
    return cn or label


def _prefect_cn(data, pid):
    pid = str(pid or '')
    if not pid or pid == 'None':
        return '无'
    hit = _lookup_cn(pid)
    if hit:
        return hit
    ps = data.get('personages') or {}
    per = ps.get(pid)
    if per is None:
        low = pid.lower()
        for k, v in ps.items():
            if str(k).lower() == low:
                per = v
                break
    if per:
        cn = _person_cn(pid, per.get('baseInfo') or {})
        if cn:
            return cn
    return pid


def _person_cn(pid, bi):
    """原版武将用 names_zh；自建武将的汉字在 fullName/surname/name 的 key 里。"""
    bi = bi or {}
    hit = _name_node_text(bi.get('fullName'))
    if hit:
        return hit
    sn = _name_node_text(bi.get('surname'))
    nm = _name_node_text(bi.get('name'))
    if sn or nm:
        combo = sn + nm
        if combo and any(ord(c) > 127 for c in combo):
            return combo
        merged = _name_from_key(combo) or _name_from_key(nm) or _name_from_key(sn)
        if merged:
            return merged
        if combo:
            return combo
    return _name_from_key(pid) or ''


def _open_save(name):
    path = _save_path(name)
    sav, data = M._load_save_json(path)
    return path, sav, data


def api_generals(name):
    _path, _sav, data = _open_save(name)
    fid = M._player_fid(data)
    if not fid:
        raise ValueError('这个存档里找不到玩家势力')
    roster = M._known_roster() or set()
    rows = []
    for tot, pid, bi in M._own_generals(data, fid):
        rows.append({
            'pid': pid,
            'cn': _person_cn(pid, bi),
            'total': tot,
            'custom': bool(roster) and pid not in roster,
            'stats': {k: bi.get(k) for k in M.STAT_KEYS},
        })
    return {
        'name': os.path.basename(_path),
        'faction': fid,
        'label': M._faction_label(data, fid),
        'targets': {k: M.STATS[k] for k in M.STAT_KEYS},
        'generals': rows,
    }


def api_edit_general(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    rows = M._own_generals(data, fid)
    targets = {k: M.STATS[k] for k in M.STAT_KEYS}
    changed = 0
    people = 0
    if body.get('apply_targets'):
        for _tot, _pid, bi in rows:
            for k in M.STAT_KEYS:
                if k in bi and M._set(bi, k, targets[k]):
                    changed += 1
            people += 1
    else:
        want = body.get('pid')
        values = body.get('values') or {}
        found = None
        for _tot, pid, bi in rows:
            if pid == want:
                found = bi
                break
        if found is None:
            raise ValueError('找不到武将: ' + str(want))
        for k, v in values.items():
            if k not in M.STAT_KEYS or v is None or str(v) == '':
                continue
            nv = max(1, min(M.STAT_MAX, int(float(v))))
            if M._set(found, k, nv):
                changed += 1
        people = 1 if changed else 0
    if changed:
        M._write_save_json(path, sav, data)
    msg = '已修改 %d 项' % changed if changed else '没有改动'
    if M.game_running() and changed:
        msg += '。游戏正在运行，需要重新读档才生效'
    return {'lines': [msg], 'changed': changed, 'people': people}


def _preset_guid_index(presets):
    """GUID(大写) -> [预设显示名, ...]"""
    out = {}
    for p in presets or []:
        label = str(p.get('name') or p.get('id') or '预设').strip()
        for g in p.get('generals') or []:
            gu = str(g or '').strip().upper()
            if gu and gu != 'NONE':
                out.setdefault(gu, []).append(label)
    return out


def _person_on_player_faction(data, per, player_fid):
    """与 _own_generals 一致：按势力表 canonical 键比较。"""
    if not player_fid or not per:
        return False
    inf = per.get('info') or {}
    pfk = M._faction_key(data, player_fid)
    ofk = M._faction_key(data, inf.get('faction'))
    if pfk and ofk:
        return str(pfk).lower() == str(ofk).lower()
    return str(inf.get('faction', '')).lower() == str(player_fid).lower()


def _save_custom_presence_index(data, player_fid):
    """GUID(大写) -> {in_file, on_player, state, dead}"""
    out = {}
    if not data:
        return out
    for pid, per in (data.get('personages') or {}).items():
        gu = str(pid).upper()
        inf = per.get('info') or {}
        dead = inf.get('tag1') in ('Death', 'Dead')
        on_player = _person_on_player_faction(data, per, player_fid)
        ent = {
            'in_file': True,
            'on_player': on_player and not dead,
            'state': str(per.get('state') or '') or '—',
            'dead': dead,
        }
        out[gu] = ent
    return out


def api_custom_generals(body):
    """仅 newInfos：自建模板名录，可选对照当前存档是否在档、是否在编队预设。"""
    save_name = (body or {}).get('name') or ''
    data, _raw = M.read_extern()
    if data is None:
        return {
            'path': M.EXTERN_PATH,
            'missing': True,
            'rows': [],
            'save_name': save_name or None,
            'lines': ['找不到 ExternPersonage.sav'],
        }
    cfg = _cfg()
    preset_ix = _preset_guid_index(M.get_team_presets(cfg))
    save_data = None
    player_fid = None
    if save_name:
        try:
            _path, _sav, save_data = _open_save(save_name)
            save_name = os.path.basename(_path)
            player_fid = M._player_fid(save_data)
        except Exception:
            save_data = None

    save_ix = _save_custom_presence_index(save_data, player_fid) if save_data else {}

    rows = []
    for gid, info, kind in M._extern_rows(data):
        if kind != 'new':
            continue
        sn = str(info.get('surname') or '').strip()
        nm = str(info.get('name') or '').strip()
        full = M._extern_name(info)
        team_char = nm[0] if len(nm) >= 2 else ''
        role_char = nm[1] if len(nm) >= 2 else ''
        gu = str(gid).upper()
        presets = preset_ix.get(gu) or []
        in_save = False
        in_save_file = False
        save_state = ''
        save_dead = False
        if save_data is not None:
            ent = save_ix.get(gu)
            if ent:
                in_save_file = True
                save_dead = bool(ent.get('dead'))
                in_save = bool(ent.get('on_player'))
                save_state = ent.get('state') or '—'
        rows.append({
            'guid': gid,
            'name': full,
            'surname': sn,
            'given': nm,
            'team_char': team_char,
            'role_char': role_char,
            'tactical': info.get('tactical'),
            'stats': {k: info.get(k) for k in M.STAT_KEYS},
            'presets': presets,
            'in_preset': bool(presets),
            'in_save': in_save,
            'in_save_file': in_save_file,
            'save_state': save_state,
            'save_dead': save_dead,
        })

    rows.sort(key=lambda r: (r.get('team_char') or '～', r.get('name') or ''))
    team_groups = {}
    for r in rows:
        tc = r.get('team_char') or '—'
        team_groups[tc] = team_groups.get(tc, 0) + 1

    return {
        'path': M.EXTERN_PATH,
        'missing': False,
        'save_name': save_name or None,
        'rows': rows,
        'total': len(rows),
        'modify_count': len(data.get('modifyInfos') or {}),
        'team_groups': team_groups,
        'lines': [
            '自建模板 %d 人（modifyInfos 改造 %d 人未列入本页）'
            % (len(rows), len(data.get('modifyInfos') or {})),
        ],
    }


def api_extern():
    data, _raw = M.read_extern()
    if data is None:
        return {'path': M.EXTERN_PATH, 'missing': True, 'rows': []}
    rows = []
    for gid, info, kind in M._extern_rows(data):
        rows.append({
            'guid': gid,
            'kind': kind,
            'name': M._extern_name(info),
            'tactical': info.get('tactical'),
            'stats': {k: info.get(k) for k in M.STAT_KEYS},
        })
    return {
        'path': M.EXTERN_PATH,
        'missing': False,
        'rows': rows,
        'lines': ['改的是模板，只影响以后新建的战役，已有存档不变'],
    }


def api_extern_clone(body):
    body = body or {}
    source = str(body.get('source_guid') or body.get('source') or '').strip()
    if not source:
        source = '6CD5900E4F37C42335D7F981B59DA06D'
    surname = body.get('surname') or ''
    name = body.get('name') or ''
    tactical = body.get('tactical')
    new_gid, cn = M.clone_custom_extern(source, surname, name, tactical=tactical)
    lines = [
        '已在 ExternPersonage.sav 新建模板：%s（%s）' % (cn, new_gid),
        '新开战役会自动带上；已有战役需勾选「同时加入当前存档」或手动在游戏里登用。',
    ]
    added_save = False
    if body.get('add_to_save'):
        save_fn = body.get('save') or body.get('save_name') or body.get('sav')
        path, sav, data = _open_save(save_fn)
        save_source = body.get('save_source_guid') or source
        M.spawn_custom_in_save(data, save_source, new_gid, surname, name)
        M._write_save_json(path, sav, data)
        added_save = True
        lines.append('已写入存档 %s，请回主菜单重新读档后在「存档武将」查看。' % os.path.basename(path))
        if M.game_running():
            lines.append('游戏正在运行：读档前不要在游戏里覆盖存档。')
    return {'guid': new_gid, 'name': cn, 'lines': lines, 'added_to_save': added_save}


def api_edit_extern(body):
    data, _raw = M.read_extern()
    if data is None:
        raise ValueError('没找到 ExternPersonage.sav')
    gid = str(body.get('guid') or '')
    kind = body.get('kind')
    bucket = 'newInfos' if kind == 'new' else 'modifyInfos'
    holder = (data.get(bucket) or {}).get(gid)
    if not isinstance(holder, dict):
        raise ValueError('找不到这个模板武将')
    changed = 0
    for k, v in (body.get('values') or {}).items():
        if k not in M.STAT_KEYS or v is None or str(v) == '':
            continue
        nv = max(1, min(M.STAT_MAX, int(float(v))))
        if holder.get(k) != nv:
            holder[k] = nv
            changed += 1
    if changed:
        ok = M.write_extern(data)
        if not ok:
            raise ValueError('写回模板失败')
    return {'lines': ['已修改 %d 项。只影响以后的新开局' % changed if changed else '没有改动'],
            'changed': changed}


def api_cities(name):
    _path, _sav, data = _open_save(name)
    rows = []
    for row in M.city_rows(data):
        item = dict(row)
        item['cn'] = _CITIES.get(str(item['key']).lower()) or item.get('cn') or ''
        item['label'] = _label_cn(item.get('label'))
        item['prefect'] = _prefect_cn(data, item.get('prefect'))
        rows.append(item)
    facs = []
    arch = data.get('architectures') or {}
    for fid, fac in (data.get('factions') or {}).items():
        n = sum(1 for a in arch.values()
                if str((a.get('info') or {}).get('faction')).lower() == str(fid).lower())
        inf = fac.get('info') or {}
        facs.append({
            'id': fid,
            'label': _label_cn(M._faction_label(data, fid)),
            'king': inf.get('kingId') or '',
            'cities': n,
            'player': bool(fac.get('bIsPlayerCtrl')),
            'destroyed': bool(fac.get('bDestroyed')),
        })
    facs.sort(key=lambda x: (-x['cities'], str(x['id'])))
    with Capture() as cap:
        problems = M.check_map(data)
    return {
        'name': os.path.basename(_path),
        'player': M._player_fid(data),
        'cities': rows,
        'factions': facs,
        'problems': problems,
        'lines': cap.lines,
    }


def api_officials(name):
    _path, _sav, data = _open_save(name)
    fid = M._player_fid(data)
    if not fid:
        raise ValueError('这个存档里找不到玩家势力')
    _load_han_official_rows()
    rank_labels = _load_faction_rank_labels()
    fac = (data.get('factions') or {}).get(fid) or {}
    inf_fac = fac.get('info') or {}
    rank_id = str(inf_fac.get('rankId') or '')
    rank_label = rank_labels.get(rank_id) or rank_labels.get(rank_id.lower()) or rank_id
    holders = {}
    appointed = 0
    for pid, per in (data.get('personages') or {}).items():
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            continue
        if inf.get('tag1') in ('Death', 'Dead'):
            continue
        oid = str(inf.get('official') or 'None')
        if oid == 'None' or oid not in _PANEL_OFFICIAL_IDS:
            continue
        bi = per.get('baseInfo') or {}
        holders[oid] = {
            'pid': pid,
            'cn': _person_cn(pid, bi) or pid,
        }
        appointed += 1
    rows = []
    for tpl in _load_han_official_rows():
        oid = str(tpl['id'])
        level = int(tpl.get('level') or 0)
        h = holders.get(oid)
        gname = tpl.get('game_name') or ''
        rows.append({
            'id': oid,
            'name': tpl.get('name') or _official_cn(oid),
            'game_name': gname,
            'level': level,
            'staffing': int(tpl.get('staffing') or (level + 3) * 1000),
            'salary': level * 2 + 2,
            'holder_pid': h['pid'] if h else '',
            'holder_cn': h['cn'] if h else '',
            'mod': bool(tpl.get('mod')),
        })
    warning = None
    if not os.path.isfile(OFFICIALS_MOD_PATH):
        warning = (
            '未找到官职模组文件：%s。追加职（如 4091 伏波）不会出现；'
            '请点「官职模组」打开目录，或从开发包复制 officials_mod.json 后重启界面服务。'
            % OFFICIALS_MOD_PATH
        )
    mod_n = _PANEL_MOD_META.get('append', 0) + _PANEL_MOD_META.get('override', 0)
    if mod_n:
        warning = (
            '已加载官职模组 %d 项（追加 %d、覆盖 %d）。修改器可任免；'
            '游戏内要出现新职名/编制/效果，还需改 pak 的 DT_Official 与本地化。'
            % (mod_n, _PANEL_MOD_META.get('append', 0), _PANEL_MOD_META.get('override', 0))
        )
    elif rank_id and not rank_id.lower().startswith('han'):
        warning = (
            '当前爵位路线为「%s」，游戏内任免面板可能不是汉系 1–144 表；'
            '本页仍按面板职名展示与修改 info.official。'
            % (rank_label or rank_id)
        )
    game_running = bool(M.game_running())
    hint = '%s · 玩家 %s · 爵位 %s%s' % (
        os.path.basename(_path),
        _label_cn(M._faction_label(data, fid)),
        rank_label or '—',
        ' · 游戏运行中，读档后生效' if game_running else '',
    )
    return {
        'name': os.path.basename(_path),
        'faction': fid,
        'label': M._faction_label(data, fid),
        'rank_id': rank_id,
        'rank_label': rank_label,
        'warning': warning,
        'appointed_count': appointed,
        'rows': rows,
        'generals': _player_generals_for_officials(data, fid),
        'hint': hint,
        'game_running': game_running,
        'mod': dict(_PANEL_MOD_META),
        'panel_count': len(_PANEL_OFFICIAL_ROWS or []),
    }


def api_officials_assign(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    if not fid:
        raise ValueError('这个存档里找不到玩家势力')
    _load_han_official_rows()
    oid = str(body.get('official_id') or '')
    if oid not in _PANEL_OFFICIAL_IDS:
        raise ValueError('无效的官职 id: ' + oid)
    pid = body.get('pid')
    pid = '' if pid is None else str(pid).strip()
    changed = 0
    ps = data.get('personages') or {}
    for _pid, per in ps.items():
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            continue
        if str(inf.get('official') or 'None') != oid:
            continue
        if _set_person_official(inf, 'None'):
            changed += 1
    name_line = _official_cn(oid) or oid
    if pid:
        per = ps.get(pid)
        if per is None:
            low = pid.lower()
            for k, v in ps.items():
                if str(k).lower() == low:
                    per = v
                    pid = k
                    break
        if per is None:
            raise ValueError('找不到武将: ' + str(body.get('pid')))
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            raise ValueError('该武将不属于玩家势力')
        if inf.get('tag1') in ('Death', 'Dead'):
            raise ValueError('不能任命已死亡武将')
        if _set_person_official(inf, oid):
            changed += 1
        cn = _person_cn(pid, per.get('baseInfo') or {}) or pid
        msg = '已将「%s」任命为 %s（id %s）' % (cn, name_line, oid)
    else:
        msg = '已清空官职 %s（id %s）的任职' % (name_line, oid)
    if changed:
        M._write_save_json(path, sav, data)
    if M.game_running() and changed:
        msg += '。游戏正在运行，需要重新读档才生效'
    return {'lines': [msg], 'changed': changed}


def api_officials_auto_assign(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    if not fid:
        raise ValueError('这个存档里找不到玩家势力')
    rows = _load_han_official_rows()
    only_vacant = body.get('only_vacant', True) is not False
    with Capture() as cap:
        n, part, summary = M.auto_assign_han_officials(
            data, fid=fid, rows=rows, only_vacant=only_vacant)
        if n:
            M._write_save_json(path, sav, data)
    lines = list(cap.lines)
    lines.extend(summary or [])
    lines.extend(part or [])
    lines.append('已任命 %d 个汉系官职' % n)
    if M.game_running() and n:
        lines.append('游戏正在运行：请回主菜单重新读档后生效。')
    return {'lines': lines, 'assigned': n}


def api_officials_clear_han(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    if not fid:
        raise ValueError('这个存档里找不到玩家势力')
    _load_han_official_rows()
    changed = 0
    for _pid, per in (data.get('personages') or {}).items():
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            continue
        oid = str(inf.get('official') or 'None')
        if oid in _PANEL_OFFICIAL_IDS and _set_person_official(inf, 'None'):
            changed += 1
    msg = '已清空本国 %d 名武将在汉系官职（1–144）上的任职' % changed if changed else '没有汉系官职任职需要清空'
    if changed:
        M._write_save_json(path, sav, data)
    if M.game_running() and changed:
        msg += '。游戏正在运行，需要重新读档才生效'
    return {'lines': [msg], 'changed': changed}


def api_assign_prefects(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    if fid is None:
        raise ValueError('这个存档里找不到玩家势力')
    all_player = bool(body.get('all_player'))
    keys = body.get('keys')
    if keys is not None and not isinstance(keys, list):
        keys = [keys]
    city_keys = None
    if all_player:
        city_keys = None
    else:
        keys = [str(k) for k in (keys or []) if k]
        if not keys:
            raise ValueError('请先勾选城市，或使用「本国全部无太守城市」')
        arch = data.get('architectures') or {}
        city_keys = []
        for k in keys:
            a = arch.get(k)
            if not a:
                continue
            inf = a.get('info') or {}
            if str(inf.get('faction')).lower() != str(fid).lower():
                continue
            city_keys.append(k)
        if not city_keys:
            raise ValueError('所选城市里没有属于你的、且无太守可任命的城')
    combat_threshold = body.get('combat_threshold')
    lines = [
        '范围：仅玩家势力「%s」，不修改他国城市与太守'
        % _label_cn(M._faction_label(data, fid)),
    ]
    with Capture() as cap:
        n, part, summary = M.auto_assign_prefects(
            data, fid=fid, city_keys=city_keys, combat_threshold=combat_threshold)
        if n:
            M._write_save_json(path, sav, data)
        problems = M.check_map(data)
    lines.extend(cap.lines)
    lines.extend(summary or [])
    lines.append('已任命 %d 座城的太守' % n)
    lines.extend(part)
    if problems:
        lines.append('一致性问题 %d 项（见记录）' % len(problems))
        lines.extend(problems[:10])
    else:
        lines.append('一致性自检通过')
    if M.game_running() and n:
        lines.append('游戏正在运行：请回主菜单重新读档后生效。')
    return {'lines': lines, 'assigned': n, 'problems': problems}


def api_troop_kinds_get():
    return {'kinds': _TROOP_KINDS}


_PARALLEL_GUID_LABELS = None


def _parallel_guid_labels():
    global _PARALLEL_GUID_LABELS
    if _PARALLEL_GUID_LABELS is not None:
        return _PARALLEL_GUID_LABELS
    _PARALLEL_GUID_LABELS = {}
    path = os.path.join(HERE, 'data', 'custom_roster_parallel.json')
    try:
        with open(path, encoding='utf-8') as f:
            raw = json.load(f)
        if isinstance(raw, list):
            for r in raw:
                if not isinstance(r, dict):
                    continue
                for gkey, nkey in (
                    ('new_guid', 'new'),
                    ('source_guid', 'old'),
                ):
                    g = str(r.get(gkey) or '').strip().upper()
                    n = str(r.get(nkey) or '').strip()
                    if g and n:
                        _PARALLEL_GUID_LABELS[g] = n
    except Exception:
        pass
    return _PARALLEL_GUID_LABELS


def _build_guid_label_map(data=None, fid=None):
    m = dict(_parallel_guid_labels())
    if data is None:
        return m
    if fid is None:
        fid = M._player_fid(data)
    if not fid:
        return m
    for pid, per in (data.get('personages') or {}).items():
        inf = per.get('info') or {}
        if str(inf.get('faction', '')).lower() != str(fid).lower():
            continue
        if inf.get('tag1') in ('Death', 'Dead'):
            continue
        cn = _person_cn(pid, per.get('baseInfo') or {})
        if cn:
            m[str(pid).upper()] = cn
    return m


def _label_general_token(token, labels):
    token = str(token or '').strip()
    if not token or token in ('None', 'none'):
        return ''
    hit = labels.get(token.upper())
    if hit:
        return hit
    if len(token) >= 32 and all(c in '0123456789abcdefABCDEF' for c in token):
        return token[:8] + '…'
    return _name_from_key(token) or token


def _enrich_team_presets(presets, save_name=None):
    data = None
    if save_name:
        try:
            _path, _sav, data = _open_save(save_name)
        except Exception:
            data = None
    labels = _build_guid_label_map(data)
    out = []
    for p in presets:
        q = dict(p)
        gens = list(q.get('generals') or [])
        while len(gens) < 3:
            gens.append('None')
        q['generals_cn'] = [_label_general_token(g, labels) for g in gens[:3]]
        kind = str(q.get('troopKindId') or '')
        cap = M.troop_kind_max_teams(kind)
        q['troopKindMaxTeams'] = cap if cap < 999 else None
        q['troopKindUnique'] = cap == 1
        if cap == 1:
            q['troopKindLimitHint'] = '唯一兵种：本势力最多 1 支'
        elif cap < 999:
            q['troopKindLimitHint'] = '本势力最多 %d 支（同兵种系共享名额）' % cap
        q['troopKindSpecial'] = M.is_special_troop_kind(kind)
        pf = M._player_fid(data) if data else None
        st = M.troop_staffing_for_preset(p, data, pf)
        q['troopStaffing'] = st if st > 0 else None
        if int(p.get('staffing') or 0) > 0:
            q['troopStaffingHint'] = '预设指定编制'
        elif st > 0:
            q['troopStaffingHint'] = '创建时单队编制（自动）'
        else:
            q['troopStaffingHint'] = '随档内同兵种模板（未收录上限表）'
        out.append(q)
    return out, labels


def api_team_presets_get(body=None):
    body = body or {}
    presets, labels = _enrich_team_presets(
        M.seed_team_presets_if_empty(), body.get('name'))
    return {'presets': presets, 'guid_labels': labels}


def api_team_presets_save(body):
    presets = body.get('presets')
    if presets is None:
        raise ValueError('缺少 presets')
    saved = M.save_team_presets(presets)
    enriched, labels = _enrich_team_presets(saved, body.get('name'))
    return {
        'presets': enriched,
        'guid_labels': labels,
        'lines': ['已保存 %d 个三人编队预设' % len(enriched)],
    }


def api_team_presets_repair(body):
    body = body or {}
    fixed = M.ensure_team_presets()
    enriched, labels = _enrich_team_presets(fixed, body.get('name'))
    return {
        'presets': enriched,
        'guid_labels': labels,
        'lines': ['已整理编队预设：共 %d 条（去重并补全内置 id）' % len(enriched)],
    }


def api_team_presets_reset_builtin(body):
    body = body or {}
    save_data = None
    if body.get('name'):
        try:
            _path, _sav, save_data = _open_save(body.get('name'))
        except Exception:
            save_data = None
    fixed = M.reset_team_presets_builtin(save_data)
    enriched, labels = _enrich_team_presets(fixed, body.get('name'))
    lines = ['已恢复内置 %d 支编队预设' % len(enriched)]
    lines.extend(M.team_preset_grouping_lines(fixed))
    return {
        'presets': enriched,
        'guid_labels': labels,
        'lines': lines,
    }


def api_team_presets_apply_grouping(body):
    body = body or {}
    fixed = M.apply_team_presets_grouping_save()
    enriched, labels = _enrich_team_presets(fixed, body.get('name'))
    lines = ['已按内置规则写入编组号（gameTeamId）']
    lines.extend(M.team_preset_grouping_lines(fixed))
    return {
        'presets': enriched,
        'guid_labels': labels,
        'lines': lines,
    }


def _resolve_general_cn(data, token):
    token = str(token or '')
    if not token or token == 'None':
        return '—'
    ps = data.get('personages') or {}
    per = ps.get(token)
    real = token
    if per is None:
        for k, v in ps.items():
            if str(k).lower() == token.lower():
                per = v
                real = k
                break
    if per:
        cn = _person_cn(real, per.get('baseInfo') or {})
        if cn:
            return cn
    return _lookup_cn(token) or token


def api_teams_list(body):
    path, sav, data = _open_save(body.get('name'))
    fid = M._player_fid(data)
    teams = M.list_player_teams(data, fid=fid)
    for t in teams:
        cn = _troop_kind_cn(t.get('troopKindId'))
        if cn:
            t['troopKindCn'] = cn
        gens = t.get('generals') or []
        cn_list = [_resolve_general_cn(data, g) for g in gens]
        if cn_list:
            t['generals_cn'] = cn_list
            if cn_list[0] not in ('—', 'None'):
                t['name'] = cn_list[0]
            t['label'] = ' / '.join(cn_list)
    return {'teams': teams, 'name': os.path.basename(path)}


def _save_revision(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns, st.st_ino]


def _mod_library():
    return ModLibrary(M.APP_DIR, os.path.join(HERE, 'tools', 'repak.exe'))


def api_mods(body):
    return _mod_library().status(body.get('game_path'))


def api_mods_import(body):
    _mod_library().import_package(body.get('source'), body.get('version'))
    return {}


def api_mods_scan_import(body):
    return _mod_library().scan_import(body.get('folder'), body.get('version'))


def api_mods_toggle(body):
    if M.game_running():
        raise ValueError('请完全退出游戏后再启用或停用 Mod')
    return _mod_library().toggle(body)

def api_mods_profiles(body):
    library = _mod_library()
    if body.get('_method') == 'save':
        return library.save_profile(body)
    return dict(profiles=library.profiles())

def api_mods_batch_preview(body):
    return _mod_library().batch_preview(body)

def api_mods_batch_apply(body):
    if M.game_running():
        raise ValueError('请完全退出游戏后再批量启用 Mod')
    return _mod_library().batch_apply(body)

def api_mods_conflict_resolve(body):
    if M.game_running():
        raise ValueError('请完全退出游戏后再处理 Mod 冲突')
    return _mod_library().resolve_conflict(body)

def api_mods_backups(body):
    if body.get('_method') == 'restore':
        if M.game_running():
            raise ValueError('请完全退出游戏后再恢复 Mod')
        return _mod_library().restore_backup(body)
    return dict(backups=_mod_library().backups())


def api_city_support(body, preview_only=False):
    action = body.get('action')
    keys = body.get('keys')
    if action not in ('repair', 'priority') or not isinstance(keys, list) or not keys:
        raise ValueError('请选择城市和支援操作')
    keys = list(dict.fromkeys(map(str, keys)))
    if action == 'priority' and len(keys) != 1:
        raise ValueError('每个势力只能选一座优先供粮城市')
    path = _save_path(body.get('name'))
    revision = _save_revision(path)
    sav, data = M._load_save_json(path)
    rows = M.support_player_cities(data, keys, action)
    summary = dict(name=os.path.basename(path), action=action, revision=revision, rows=rows)
    if _save_revision(path) != revision:
        raise ValueError('存档已变化，请重新预览')
    if preview_only:
        return {'preview': summary}
    if body.get('preview') != summary:
        return {'stale': True, 'preview': summary}
    changed = [row for row in rows if row['changed']]
    if changed:
        M._write_save_json(path, sav, data)
    title = '修城墙' if action == 'repair' else '设置优先供粮'
    return {**summary, 'updated': changed, 'lines': [
        '「%s」%s：实际更新 %d 座城市' % (summary['name'], title, len(changed)),
        *['  %s：%s → %s' % (row['name'], row['before'], row['after']) for row in changed],
    ]}


def api_general_dispatch(body):
    if body.get('commit') is True and M.game_running():
        raise ValueError('请完全退出游戏后再写入武将调任')
    path, sav, data = _open_save(body.get('name'))
    revision = _save_revision(path)
    fid = M._player_fid(data)
    if fid is None:
        raise ValueError('找不到玩家势力')
    people = M.player_dispatch_rows(data, fid)
    cities = [dict(key=key, name=M._city_cn(key) or key) for key, city in data['architectures'].items()
              if str((city.get('info') or {}).get('faction')).lower() == str(fid).lower()]
    for row in people:
        row['officialCn'] = _official_cn(row['official']) or (
            '无' if row['official'].lower() in ('none', '0', '') else row['official'])
    target = body.get('city_key')
    if target is None:
        return dict(name=os.path.basename(path), generals=people, cities=cities)
    city = next((row for row in cities if row['key'] == target), None)
    if city is None:
        raise ValueError('目标城市必须属于玩家势力')
    ids = body.get('pids')
    if not isinstance(ids, list) or not ids:
        raise ValueError('请勾选要预览的武将')
    by_pid = {row['pid']: row for row in people}
    rows = []
    for pid in dict.fromkeys(map(str, ids)):
        row = by_pid.get(pid)
        reason = '武将已离开玩家势力或不存在'
        if row:
            reason = row['reason'] or ('已在目标城市' if M._arch_matches_city(row['cityKey'], target) else '')
        rows.append({**(row or dict(pid=pid, name=pid, city='未知')), 'reason': reason, 'canMove': not reason})
    summary = dict(name=os.path.basename(path), target=city['name'], city_key=target,
                   revision=revision, rows=rows)
    if body.get('commit') is not True:
        return summary
    if body.get('preview') != summary:
        return dict(stale=True, preview=summary)
    if _save_revision(path) != revision:
        raise ValueError('存档已变化，请重新预览')
    updated = M.apply_player_dispatch(data, fid, target, [row['pid'] for row in rows if row['canMove']])
    if updated:
        M._write_save_json(path, sav, data)
    return {**summary, 'updated': updated, 'lines': [
        '「%s」实际调任 %d 名武将' % (summary['name'], len(updated)),
        *['  %s：%s → %s' % (row['name'], row['before'], row['after']) for row in updated],
    ]}


def _prepare_teams_refill(body):
    ids = body.get('troop_ids')
    if not isinstance(ids, list) or not ids:
        raise ValueError('请勾选要补员的部队')
    ids = list(dict.fromkeys(map(str, ids)))
    if any(not re.fullmatch(r'[1-9][0-9]{0,9}', tid) for tid in ids):
        raise ValueError('部队编号不合法')
    path = _save_path(body.get('name'))
    revision = _save_revision(path)
    sav, data = M._load_save_json(path)
    rows = M.refill_player_troops(data, ids)
    for row in rows:
        kind = row.get('troopKindId')
        if kind:
            row['troopKindCn'] = _troop_kind_cn(kind) or kind
    if _save_revision(path) != revision:
        raise ValueError('存档在读取期间发生变化，请重新预览。')
    return path, sav, data, {'name': os.path.basename(path), 'revision': revision, 'rows': rows}


def api_teams_refill_preview(body):
    return {'preview': _prepare_teams_refill(body)[3]}


def api_teams_refill(body):
    if not isinstance(body.get('preview'), dict):
        raise ValueError('请先预览补员结果')
    path, sav, data, summary = _prepare_teams_refill(body)
    if summary != body['preview']:
        return {'stale': True, 'preview': summary, 'updated': []}
    updated = [row for row in summary['rows'] if row['canRefill']]
    if updated:
        if _save_revision(path) != summary['revision']:
            raise ValueError('存档在写入前发生变化，请重新预览。')
        M._write_save_json(path, sav, data)
    lines = ['已向「%s」写入 %d 支部队的补员结果' % (summary['name'], len(updated))
             if updated else '没有需要补员的部队，存档未写入']
    for row in summary['rows']:
        if row['canRefill']:
            lines.append('  #%s %s：兵力 %d → %d，伤兵 %d → %d' % (
                row['troopId'], row['name'], row['healthyNum'], row['afterHealthyNum'],
                row['injuriedNum'], row['afterInjuriedNum']))
        else:
            lines.append('  跳过 #%s：%s' % (row['troopId'], row['reason']))
    return {**summary, 'updated': updated, 'lines': lines}


def _prepare_team_deployment(body):
    path = _save_path(body.get('name'))
    revision = _save_revision(path)
    sav, data = M._load_save_json(path)
    city_key = str(body.get('city_key') or body.get('city') or '').strip()
    if not city_key:
        raise ValueError('请指定 city_key（目标城市）')
    all_presets = M.get_team_presets(_cfg())
    by_id = {str(p.get('id')): p for p in all_presets}
    ids = body.get('preset_ids')
    if ids is not None and not isinstance(ids, list):
        ids = [ids]
    if not ids:
        pid = str(body.get('preset_id') or body.get('preset') or '').strip()
        ids = [pid] if pid else []
    if not ids:
        raise ValueError('请勾选或指定 preset_id / preset_ids')
    chosen = []
    for pid in dict.fromkeys(map(str, ids)):
        p = by_id.get(str(pid))
        if p is None:
            raise ValueError('找不到预设: ' + str(pid))
        chosen.append(p)
    rows = M.deploy_team_presets_at_city(
        data, city_key, chosen, game_team_id=body.get('team_id') or body.get('game_team_id'))
    for row in rows:
        row['troopKindCn'] = _troop_kind_cn(row['troopKindId']) or row['troopKindId']
    if _save_revision(path) != revision:
        raise ValueError('预检期间存档发生变化，请重新预检。')
    summary = {
        'name': os.path.basename(path),
        'city_key': city_key,
        'city': M._city_cn(city_key) or city_key,
        'revision': revision,
        'rows': rows,
    }
    return path, sav, data, summary


def api_teams_deploy_preview(body):
    return {'preview': _prepare_team_deployment(body)[3]}


def api_teams_deploy(body):
    with Capture() as cap:
        path, sav, data, summary = _prepare_team_deployment(body)
        expected = body.get('preview')
        if expected is not None and expected != summary:
            return {'preview': summary, 'stale': True, 'troops': 0, 'created': []}
        created = [row for row in summary['rows'] if row['canCreate']]
        problems = M.check_map(data) if created else []
        if created:
            if _save_revision(path) != summary['revision']:
                raise ValueError('写入前存档发生变化，请重新预检。')
            M._write_save_json(path, sav, data)
    lines = list(cap.lines)
    save_name = summary['name']
    n = len(created)
    if n:
        lines.append('已在 %s 创建 %d 支三人编队（%d 个预设），写入 %s'
                     % (summary['city'], n, len(summary['rows']), save_name))
    else:
        lines.append('没有创建部队，存档未写入：' + save_name)
    for row in summary['rows']:
        if row['canCreate']:
            lines.append('  %s · #%s · %s · %s' % (
                row['presetName'], row['troopId'], row['troopKindCn'], ' / '.join(row['generals_cn'])))
        else:
            lines.append('  跳过「%s」：%s' % (row['presetName'], row['reason']))
    if problems:
        lines.append('一致性问题 %d 项' % len(problems))
        lines.extend(problems[:8])
    elif n:
        lines.append('一致性自检通过')
    if M.game_running() and n:
        lines.append('游戏正在运行：请直接回主菜单，期间不要保存，然后重新加载「%s」。'
                     % save_name)
    return {**summary, 'lines': lines, 'team_id': body.get('team_id') or body.get('game_team_id') or 0,
            'troops': n, 'created': created, 'problems': problems}


def api_transfer(body):
    path, sav, data = _open_save(body.get('name'))
    keys = [str(k) for k in (body.get('keys') or [])]
    target = str(body.get('target') or '')
    if not keys or not target:
        raise ValueError('先选择城市和目标势力')
    keep_one = body.get('keep_one', True)
    if keep_one is None:
        keep_one = True
    move = bool(body.get('move_officers'))
    lines = []
    with Capture() as cap:
        M.backup_before_transfer(path)
        done, part, warns = M.transfer_cities(
            data, keys, target, move_officers=move, keep_one=bool(keep_one))
        if done:
            M._write_save_json(path, sav, data)
        problems = M.check_map(data)
    lines.extend(cap.lines)
    lines.append('已转移 %d 城' % done)
    lines.extend(part)
    lines.extend(warns)
    if problems:
        lines.append('一致性问题 %d 项' % len(problems))
        lines.extend(problems[:12])
    else:
        lines.append('一致性自检通过')
    if M.game_running() and done:
        lines.append('游戏正在运行：退出到主菜单后重新载入，不要中途存档。')
    return {'lines': lines, 'done': done, 'problems': problems}


def api_health(name):
    with Capture() as cap:
        M.check_save_health(only=name)
    return {'lines': cap.lines or ['检查完成']}


def api_repair(body):
    name = os.path.basename(str(body.get('name') or ''))
    src = body.get('src') or None
    if src:
        src = os.path.basename(str(src))
    with Capture() as cap:
        M.repair_annex(only=name or None, src=src)
    return {'lines': cap.lines or ['修复流程已结束']}


def _diplo_rows(tbl):
    rows = []
    side = tbl.get('side') or {}
    for fid, rel in tbl['rels'].items():
        info = rel.get('info') or {}
        mine, other = M._favour_vals(rel, side.get(fid, 2))
        rows.append({
            'fid': fid,
            'king': tbl['king'].get(fid, ''),
            'destroyed': bool(tbl['facs'].get(fid, {}).get('bDestroyed')),
            'relation': rel.get('relationValue'),
            'friend': bool(info.get('isFriend')),
            'armistice': bool(info.get('isArmistice')),
            'favour': mine,
            'favour_other': other,
        })
    rows.sort(key=lambda r: -float(r['relation'] or 0))
    return rows


def api_diplo(name):
    path = _save_path(name)
    tbl = M.diplo_table(path)
    if tbl is None:
        raise ValueError('这个档里找不到玩家势力')
    return {
        'name': os.path.basename(path),
        'player': tbl['pfid'],
        'king': tbl['king'].get(tbl['pfid'], ''),
        'rows': _diplo_rows(tbl),
        'game_running': bool(M.game_running()),
    }


def api_diplo_write(body):
    path = _save_path(body.get('name'))
    tbl = M.diplo_table(path)
    if tbl is None:
        raise ValueError('这个档里找不到玩家势力')
    changes = body.get('changes') or []
    if not changes:
        raise ValueError('没有要写入的外交改动')
    clean = []
    for ch in changes:
        if not isinstance(ch, dict) or not ch.get('fid'):
            continue
        item = {'fid': ch['fid']}
        if ch.get('relation') is not None and str(ch.get('relation')) != '':
            item['relation'] = max(-100, min(100, int(float(ch['relation']))))
        if 'friend' in ch and ch['friend'] is not None:
            item['friend'] = bool(ch['friend'])
        if 'armistice' in ch and ch['armistice'] is not None:
            item['armistice'] = bool(ch['armistice'])
        if ch.get('favour') is not None and str(ch.get('favour')) != '':
            item['favour'] = max(0, min(100, float(ch['favour'])))
        if ch.get('favour_other') is not None and str(ch.get('favour_other')) != '':
            item['favour_other'] = max(0, min(100, float(ch['favour_other'])))
        if len(item) > 1:
            clean.append(item)
    if not clean:
        raise ValueError('没有有效的外交改动')
    M.snapshot_save(path, 'diplo')
    n = M.diplo_write(tbl, path, clean)
    lines = ['已写入 %d 条外交改动' % n]
    if M.game_running():
        lines.append('游戏正在运行：读档后生效；若再存档会被覆盖。')
    return {'lines': lines, 'written': n}


def api_audit(name):
    with Capture() as cap:
        nerr, warn = M.audit_save(only=name, verbose=True)
    return {'lines': cap.lines, 'errors': nerr, 'warnings': warn or []}


def _group_for(name):
    base = os.path.basename(str(name))
    groups = M._history_groups()
    for key, val in groups.items():
        if key.lower() == base.lower():
            return key, val
    return None, None


def api_history(name=None):
    groups = M._history_groups()
    if name:
        key, val = _group_for(name)
        groups = {key: val} if key else {}
    out = []
    for save, info in groups.items():
        if not info:
            continue
        versions = []
        for sn in info['snaps']:
            versions.append({
                'kind': '快照',
                'file': sn['file'],
                'time': sn['time'],
                'when': time.strftime('%m-%d %H:%M:%S', time.localtime(sn['time'])),
                'size': sn['size'],
                'note': sn['note'],
            })
        orig = info.get('orig')
        if orig and os.path.isfile(orig):
            st = os.stat(orig)
            versions.append({
                'kind': '原始档',
                'file': os.path.basename(orig),
                'time': st.st_mtime,
                'when': time.strftime('%m-%d %H:%M:%S', time.localtime(st.st_mtime)),
                'size': st.st_size,
                'note': '工具首次改动前',
            })
        out.append({
            'name': save,
            'snaps': len(info['snaps']),
            'orig': bool(orig),
            'versions': versions,
        })
    out.sort(key=lambda x: -(x['versions'][0]['time'] if x['versions'] else 0))
    return {'saves': out, 'keep': M.HIST_KEEP}


def api_undo(body):
    key, info = _group_for(body.get('name'))
    if not key or not info:
        raise ValueError('这个存档没有可回滚的记录')
    want = os.path.basename(str(body.get('file') or ''))
    src = None
    kind = ''
    for sn in info['snaps']:
        if sn['file'] == want:
            src = sn['path']
            kind = '快照'
            break
    orig = info.get('orig')
    if src is None and orig and os.path.basename(orig) == want:
        src = orig
        kind = '原始档'
    if not src or not os.path.isfile(src):
        raise ValueError('找不到这个版本')
    real = os.path.abspath(src)
    allowed = [os.path.abspath(M.HISTORY_DIR), os.path.abspath(M.BACKUP_DIR)]
    if not any(real.lower().startswith(a.lower() + os.sep) or real.lower() == a.lower()
               for a in allowed):
        raise ValueError('版本路径不在历史目录里')
    dst = os.path.join(M.SAVES_DIR, key)
    if os.path.exists(dst):
        M.snapshot_save(dst, 'before_restore')
    import shutil
    shutil.copy2(src, dst)
    os.utime(dst, None)
    return {'lines': ['已回滚 %s ← %s（%s）。进游戏重新载入，不要中途存档。' % (key, want, kind)]}


def api_orphans():
    targets = M._orphan_targets()
    return {'targets': targets, 'trash': M.TRASH_DIR, 'days': M.TRASH_KEEP_DAYS}


def api_cleanup():
    with Capture() as cap:
        total, cnt = M.reap_orphans(verbose=True, with_backup=True)
        M.purge_trash()
    lines = list(cap.lines)
    lines.append('已清理 %d 份副本（涉及 %d 个已删除存档）' % (total, cnt))
    return {'lines': lines, 'copies': total, 'saves': cnt}


def api_watcher():
    pid = M.start_watcher()
    return {'lines': ['已尝试启动后台热键 pid=%s' % pid], 'pid': pid}


def api_uninstall():
    with Capture() as cap:
        M.uninstall(quiet=True)
    return {'lines': cap.lines or ['卸载完成']}


def api_guide():
    """桌面「说明」页：优先用户向文档，否则经验总结。"""
    for name in ('桌面版使用说明.md', '经验总结.md'):
        path = _proj_doc(name)
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as f:
                return {'text': f.read(), 'source': name}
    raise ValueError('没找到 桌面版使用说明.md 或 经验总结.md')


def _i32(value):
    n = int(float(value))
    if n > 2147483647 or n < -2147483648:
        raise ValueError('超出游戏 int32 范围（最大 2147483647）')
    return n


def _mem_state():
    if not os.path.isfile(MS.STATE_FILE):
        return None
    try:
        return json.load(open(MS.STATE_FILE, encoding='utf-8'))
    except Exception:
        return None


def api_mem_status():
    st = _mem_state()
    game = None
    try:
        game = MS.find_game()
    except Exception:
        game = None
    return {
        'admin': bool(MS.is_admin()),
        'game': {'pid': game[0], 'kb': game[1]} if game else None,
        'hits': len(st['hits']) if st and st.get('hits') is not None else 0,
        'value': None if not st else st.get('value'),
        'type': None if not st else st.get('type'),
        'sample': (st.get('hits') or [])[:8] if st else [],
    }


def _need_admin():
    if MS.is_admin():
        return None
    return {'ok': False, 'need_admin': True,
            'error': '读取游戏内存需要管理员权限。请点「用管理员身份重新打开」。'}


def _game_handle():
    game = MS.find_game()
    if not game:
        raise ValueError('游戏没在运行')
    return game, MS.open_target(game[0])


def api_mem_scan(body):
    denied = _need_admin()
    if denied:
        return denied
    field = body.get('field') or 'money'
    if body.get('seed') not in (None, ''):
        seed = _i32(body['seed'])
    else:
        path = _save_path(body.get('name'))
        data = M._sav_json(M.read_sav(path))
        seed = None
        for fac in (data.get('factions') or {}).values():
            if not fac.get('bIsPlayerCtrl'):
                continue
            if field == 'food':
                seed = fac.get('food')
            else:
                seed = (fac.get('info') or {}).get(field)
            break
        if seed is None:
            raise ValueError('存档里没有这个数值')
        seed = _i32(seed)
    game, handle = _game_handle()
    try:
        t0 = time.time()
        hits = MS.scan(handle, seed, 'int32')
        spent = time.time() - t0
    finally:
        MS.k32.CloseHandle(handle)
    json.dump({'hits': hits, 'value': seed, 'type': 'int32', 'pid': game[0]},
              open(MS.STATE_FILE, 'w', encoding='utf-8'))
    return {
        'ok': True,
        'lines': ['扫描 %s 完成：命中 %d 处，用时 %.1f 秒' % (seed, len(hits), spent),
                  '回游戏把这个数花掉或打掉一些，再用新数值过滤。'],
        'hits': len(hits),
        'value': seed,
    }


def api_mem_filter(body):
    denied = _need_admin()
    if denied:
        return denied
    st = _mem_state()
    if not st or not st.get('hits'):
        raise ValueError('还没有候选，先扫描')
    value = _i32(body.get('value'))
    _game, handle = _game_handle()
    try:
        keep = MS.filter_hits(handle, st['hits'], value, st.get('type') or 'int32')
    finally:
        MS.k32.CloseHandle(handle)
    st['hits'] = keep
    st['value'] = value
    json.dump(st, open(MS.STATE_FILE, 'w', encoding='utf-8'))
    return {'ok': True, 'lines': ['过滤 %s 后保留 %d 处' % (value, len(keep))],
            'hits': len(keep), 'value': value}


def api_mem_write(body):
    denied = _need_admin()
    if denied:
        return denied
    st = _mem_state()
    if not st or not st.get('hits'):
        raise ValueError('没有可写的地址')
    if len(st['hits']) > int(body.get('max_hits') or 20):
        raise ValueError('候选还有 %d 处，先继续过滤到不超过 %d 处再写入'
                         % (len(st['hits']), int(body.get('max_hits') or 20)))
    value = _i32(body.get('value'))
    _game, handle = _game_handle()
    try:
        n = MS.write_hits(handle, st['hits'], value, st.get('type') or 'int32')
        back = MS.filter_hits(handle, st['hits'], value, st.get('type') or 'int32')
    finally:
        MS.k32.CloseHandle(handle)
    return {'ok': True,
            'lines': ['写入 %s：成功 %d 处，回读确认 %d 处。回游戏看数值变了没有。' % (value, n, len(back))],
            'written': n, 'confirmed': len(back)}


def api_elevate():
    if MS.is_admin():
        return {'lines': ['当前已经是管理员'], 'admin': True}
    exe = os.path.join(PROJ, 'python', 'pythonw.exe')
    if not os.path.isfile(exe):
        exe = os.path.join(PROJ, 'python', 'python.exe')
    script = os.path.abspath(__file__)
    app_dir = os.environ.get('SUTK_APP_DIR', '').strip() or getattr(M, 'APP_DIR', PROJ)
    params = '"%s" --elevated --no-browser --port %d' % (script, PORT)
    if app_dir:
        params += ' --app-dir "%s"' % app_dir.replace('"', '')
    r = __import__('ctypes').windll.shell32.ShellExecuteW(
        None, 'runas', exe, params, PROJ, 0)
    if r <= 32:
        raise ValueError('提权被取消或失败（%s）' % r)

    def _stop():
        time.sleep(0.4)
        if HTTPD is not None:
            threading.Thread(target=HTTPD.shutdown, daemon=True).start()

    threading.Thread(target=_stop, daemon=True).start()
    return {'lines': ['已请求管理员权限。在用户账户控制窗口点「是」后，界面会重新连上。'],
            'restarting': True}


def api_server_restart(_body):
    """拉起新进程后关闭当前服务（用于 dev 或新版后端自助重启）。"""
    import subprocess

    exe = os.path.join(PROJ, 'python', 'python.exe')
    if not os.path.isfile(exe):
        raise ValueError('找不到 Python：' + exe)
    script = os.path.abspath(__file__)
    app_dir = os.environ.get('SUTK_APP_DIR', '').strip()
    port = PORT
    args = [exe, script, '--no-browser', '--port', str(port)]
    env = os.environ.copy()
    if app_dir:
        env['SUTK_APP_DIR'] = app_dir

    def _relay():
        time.sleep(0.35)
        try:
            subprocess.Popen(
                args,
                cwd=PROJ,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except Exception:
            pass
        time.sleep(0.25)
        if HTTPD is not None:
            threading.Thread(target=HTTPD.shutdown, daemon=True).start()

    threading.Thread(target=_relay, daemon=True).start()
    return {'lines': ['正在重启界面服务…'], 'restarting': True}


ROUTES = {
    '/api/status': ('GET', lambda b: api_status()),
    '/api/saves': ('GET', lambda b: api_saves()),
    '/api/apply': ('POST', api_apply),
    '/api/restore': ('POST', api_restore),
    '/api/config': ('POST', api_save_config),
    '/api/open-folder': ('POST', api_open_folder),
    '/api/generals': ('GET', lambda b: api_generals(b.get('name'))),
    '/api/generals/edit': ('POST', api_edit_general),
    '/api/custom-generals': ('GET', lambda b: api_custom_generals(b)),
    '/api/extern': ('GET', lambda b: api_extern()),
    '/api/extern/clone': ('POST', api_extern_clone),
    '/api/extern/edit': ('POST', api_edit_extern),
    '/api/cities': ('GET', lambda b: api_cities(b.get('name'))),
    '/api/officials': ('GET', lambda b: api_officials(b.get('name'))),
    '/api/officials/assign': ('POST', api_officials_assign),
    '/api/officials/auto-assign': ('POST', api_officials_auto_assign),
    '/api/officials/clear-han': ('POST', api_officials_clear_han),
    '/api/transfer': ('POST', api_transfer),
    '/api/cities/assign-prefects': ('POST', api_assign_prefects),
    '/api/troop-kinds': ('GET', lambda b: api_troop_kinds_get()),
    '/api/team-presets': ('GET', lambda b: api_team_presets_get(b)),
    '/api/team-presets/save': ('POST', api_team_presets_save),
    '/api/team-presets/repair': ('POST', lambda b: api_team_presets_repair(b)),
    '/api/team-presets/reset-builtin': ('POST', lambda b: api_team_presets_reset_builtin(b)),
    '/api/team-presets/apply-grouping': ('POST', lambda b: api_team_presets_apply_grouping(b)),
    '/api/teams': ('GET', lambda b: api_teams_list(b)),
    '/api/teams/refill/preview': ('POST', api_teams_refill_preview),
    '/api/teams/refill': ('POST', api_teams_refill),
    '/api/teams/deploy/preview': ('POST', api_teams_deploy_preview),
    '/api/cities/support/preview': ('POST', lambda b: api_city_support(b, preview_only=True)),
    '/api/cities/support': ('POST', api_city_support),
    '/api/generals/dispatch': ('GET', api_general_dispatch),
    '/api/generals/dispatch/preview': ('POST', api_general_dispatch),
    '/api/generals/dispatch/apply': ('POST', api_general_dispatch),
    '/api/mods': ('GET', api_mods),
    '/api/mods/import': ('POST', api_mods_import),
    '/api/mods/scan-import': ('POST', api_mods_scan_import),
    '/api/mods/toggle': ('POST', api_mods_toggle),
    '/api/mods/profiles': ('POST', api_mods_profiles),
    '/api/mods/batch/preview': ('POST', api_mods_batch_preview),
    '/api/mods/batch/apply': ('POST', api_mods_batch_apply),
    '/api/mods/conflicts/resolve': ('POST', api_mods_conflict_resolve),
    '/api/mods/backups': ('POST', api_mods_backups),
    '/api/teams/deploy': ('POST', api_teams_deploy),
    '/api/health': ('GET', lambda b: api_health(b.get('name'))),
    '/api/repair': ('POST', api_repair),
    '/api/diplo': ('GET', lambda b: api_diplo(b.get('name'))),
    '/api/diplo/write': ('POST', api_diplo_write),
    '/api/audit': ('GET', lambda b: api_audit(b.get('name'))),
    '/api/history': ('GET', lambda b: api_history(b.get('name'))),
    '/api/undo': ('POST', api_undo),
    '/api/orphans': ('GET', lambda b: api_orphans()),
    '/api/cleanup': ('POST', lambda b: api_cleanup()),
    '/api/watcher': ('POST', lambda b: api_watcher()),
    '/api/uninstall': ('POST', lambda b: api_uninstall()),
    '/api/guide': ('GET', lambda b: api_guide()),
    '/api/mem/status': ('GET', lambda b: api_mem_status()),
    '/api/mem/scan': ('POST', api_mem_scan),
    '/api/mem/filter': ('POST', api_mem_filter),
    '/api/mem/write': ('POST', api_mem_write),
    '/api/elevate': ('POST', lambda b: api_elevate()),
    '/api/server/restart': ('POST', lambda b: api_server_restart(b)),
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        return

    def _query(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        return parsed.path, {k: v[0] for k, v in qs.items()}

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 2_000_000:
            raise ValueError('请求过大')
        if n <= 0:
            return {}
        raw = self.rfile.read(n)
        if not raw:
            return {}
        return json.loads(raw.decode('utf-8'))

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path, ctype):
        data = open(path, 'rb').read()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, method):
        path, query = self._query()
        if method == 'GET' and path in ('/', '/index.html'):
            self._file(os.path.join(STATIC, 'index.html'), 'text/html; charset=utf-8')
            return
        if method == 'GET' and path == '/app.css':
            self._file(os.path.join(STATIC, 'app.css'), 'text/css; charset=utf-8')
            return
        if method == 'GET' and path == '/app.js':
            self._file(os.path.join(STATIC, 'app.js'), 'text/javascript; charset=utf-8')
            return
        if method == 'GET' and path.startswith('/assets/'):
            rel = path.lstrip('/').replace('/', os.sep)
            fp = os.path.join(STATIC, rel)
            if os.path.isfile(fp):
                ctype = mimetypes.guess_type(fp)[0] or 'application/octet-stream'
                self._file(fp, ctype)
                return
        route = ROUTES.get(path)
        if route is None or route[0] != method:
            self._json({'ok': False, 'error': '没有这个接口'}, 404)
            return
        body = query if method == 'GET' else self._body()
        try:
            with LOCK:
                result = route[1](body)
        except Exception as e:
            self._json({'ok': False, 'error': str(e), 'lines': [str(e)]})
            return
        if not isinstance(result, dict):
            result = {'result': result}
        result.setdefault('ok', True)
        self._json(result)

    def do_GET(self):
        try:
            self._handle('GET')
        except Exception:
            traceback.print_exc()
            self._json({'ok': False, 'error': '服务器内部错误'}, 500)

    def do_POST(self):
        try:
            self._handle('POST')
        except Exception:
            traceback.print_exc()
            self._json({'ok': False, 'error': '服务器内部错误'}, 500)


def _ours(port):
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/status' % port, timeout=1) as resp:
            return APP_ID.encode() in resp.read()
    except Exception:
        return False


def _open_window(url):
    candidates = [
        os.path.expandvars(r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe'),
        os.path.expandvars(r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe'),
        os.path.join(os.environ.get('LOCALAPPDATA', ''), r'Microsoft\Edge\Application\msedge.exe'),
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            __import__('subprocess').Popen(
                [exe, '--app=' + url, '--window-size=1280,860'],
                stdout=__import__('subprocess').DEVNULL,
                stderr=__import__('subprocess').DEVNULL)
            return
    __import__('ctypes').windll.shell32.ShellExecuteW(None, 'open', url, None, None, 1)


def main():
    global HTTPD, PORT
    args = sys.argv[1:]
    if '--app-dir' in args:
        os.environ['SUTK_APP_DIR'] = args[args.index('--app-dir') + 1]
        _apply_app_dir()
    if '--port' in args:
        PORT = int(args[args.index('--port') + 1])
    no_browser = '--no-browser' in args
    if '--elevated' in args:
        for _ in range(40):
            if not _ours(PORT):
                break
            time.sleep(0.25)
    elif _ours(PORT):
        if not no_browser:
            _open_window('http://127.0.0.1:%d/' % PORT)
        return
    try:
        HTTPD = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError:
        HTTPD = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        PORT = HTTPD.server_address[1]
    url = 'http://127.0.0.1:%d/' % PORT
    try:
        with open(os.path.join(HERE, 'server.log'), 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), url))
    except Exception:
        pass
    port_dir = os.environ.get('SUTK_APP_DIR', '').strip() or HERE
    try:
        with open(os.path.join(port_dir, 'port.txt'), 'w', encoding='ascii') as f:
            f.write(str(PORT))
    except Exception:
        pass
    if not no_browser:
        threading.Timer(0.3, lambda: _open_window(url)).start()
    HTTPD.serve_forever()


if __name__ == '__main__':
    main()
