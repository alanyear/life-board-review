# -*- coding: utf-8 -*-
"""把今天几本日志汇成一份摘要：饮食 / 练歌 / 运动 / 护肤 / 睡眠效率。

widget.py（小部件）和 server.py（网页 /api/today）都调这里，别各写一遍逻辑。
所有读取都容错：文件不在、字段缺、格式坏，一律当「今天还没有」，不抛异常。
"""
import json
import os
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))

# 护肤是按钟点给的那句（来自 护肤.md 的「三行规矩」），不是打卡记录
SKIN_SLOTS = (
    (5, 11, '早', '清水洗脸 → 水 → 乳 → 防晒'),
    (11, 17, '中', '只补防晒'),
    (17, 24, '晚', '卸妆水 → 洗面奶 → 水 → 乳/霜'),
    (0, 5, '晚', '卸妆水 → 洗面奶 → 水 → 乳/霜'),
)


def _load(name, default):
    try:
        with open(os.path.join(BASE, name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _hm(s):
    """'00:48' → 48（分钟）。'10:0x-10:3x' 这类非纯时间一律 None。"""
    if not s:
        return None
    parts = str(s).strip().split(':')
    if len(parts) != 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= h < 24 and 0 <= m < 60):
        return None
    return h * 60 + m


def _today():
    return date.today().isoformat()


def _clip(s, n=18):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n] + '…'


def diet():
    d = _load('饮食日志.json', {})
    rows = [e for e in (d.get('entries') or []) if e.get('date') == _today()]
    if not rows:
        return {'n': 0, 'food': '', 'state': ''}
    last = rows[-1]
    return {'n': len(rows), 'food': _clip(last.get('food'), 20),
            'state': _clip(last.get('state'), 14)}


def sing():
    d = _load('练歌日志.json', {})
    rows = [e for e in (d.get('sessions') or []) if e.get('date') == _today()]
    if not rows:
        return {'min': 0, 'song': ''}
    mins = 0
    for e in rows:
        try:
            mins += int(e.get('minutes') or 0)
        except (TypeError, ValueError):
            pass
    song = ''
    for e in reversed(rows):
        if e.get('唱了哪首'):
            song = _clip(e['唱了哪首'], 14)
            break
    return {'min': mins, 'song': song}


def train():
    d = _load('运动日志.json', {})
    rows = [e for e in (d.get('sessions') or []) if e.get('date') == _today()]
    if not rows:
        return {'done': False, 'label': ''}
    last = rows[-1]
    week = str(last.get('week') or '').strip()
    seq = last.get('seq')
    label = ' '.join(x for x in (week, ('第 %s 次' % seq) if seq else '') if x)
    return {'done': True, 'label': label or '练过了'}


def skin():
    h = datetime.now().hour
    for a, b, slot, todo in SKIN_SLOTS:
        if a <= h < b:
            return {'slot': slot, 'todo': todo}
    return {'slot': '早', 'todo': SKIN_SLOTS[0][3]}


def sleep_eff():
    """最近一条有数的睡眠效率。效率 = 实际睡眠 / 在床时间，按 85% 分档。"""
    d = _load('睡眠效率.json', {})
    rows = [e for e in (d.get('entries') or []) if e.get('date')]
    if not rows:
        return None
    e = sorted(rows, key=lambda x: str(x.get('date')))[-1]
    bed, off, wake = _hm(e.get('bed_at')), _hm(e.get('phone_off')), _hm(e.get('wake'))
    if bed is None or wake is None:
        return None
    if wake <= bed:
        wake += 1440
    if off is not None and off < bed:
        off += 1440
    inbed = wake - bed
    if inbed <= 0:
        return None
    asleep = (wake - off) if off is not None else inbed
    return {'date': str(e.get('date')), 'pct': round(asleep * 100.0 / inbed),
            'bed': e.get('bed_at'), 'wake': e.get('wake')}


def phone():
    """今天「不玩手机」的免扣分钟——积分规则里那条缓坡（6h 起，每天少 15 分，到 3h 停）。

    返回 {'free': 分钟, 'floor': 下限, 'days': 还有几天到下限}；读不到规则就 None。
    """
    cfg = None
    try:
        with open(os.path.join(BASE, '积分', '规则.json'), encoding='utf-8') as f:
            rules = json.load(f)

        def walk(o):
            if isinstance(o, dict):
                if '免扣起点' in o:
                    return o
                for v in o.values():
                    got = walk(v)
                    if got:
                        return got
            return None
        cfg = walk(rules)
    except Exception:
        cfg = None
    if not cfg:
        return None
    try:
        start = int(cfg.get('免扣起点') or 120)
        step = int(cfg.get('免扣每日减') or 0)
        floor = int(cfg.get('免扣下限') or 120)
    except (TypeError, ValueError):
        return None
    base = cfg.get('免扣起算日')
    n = 0
    if base and step:
        try:
            n = max(0, (date.today() - date.fromisoformat(str(base))).days)
        except Exception:
            n = 0
    free = max(floor, start - step * n) if step else start
    days = 0 if free <= floor or not step else (free - floor + step - 1) // step
    return {'free': free, 'floor': floor, 'days': days}


def bili():
    """B 站今天：学习多少、挂机多少、真娱乐多少（都按分钟）。

    分类来自 `bili_watch.py` 的历史文件：学习按分区/标题判；
    挂机 = App 在前台的分钟数减去历史里真看过的分钟，且当天有直播条目才算
    （挂着直播听睡着那段，2026-10-31 定的）。
    """
    rec = _load(os.path.join('手机使用', 'bili-%s.json' % _today()), None)
    if not rec:
        return None
    study = int(rec.get('study_min') or 0)
    watched = int(rec.get('watched_min') or 0)
    live = int(rec.get('live_count') or 0)
    total = 0
    day = _load(os.path.join('手机使用', '%s.json' % _today()), None) or {}
    for a in (day.get('apps') or []):
        if a.get('pkg') == 'tv.danmaku.bili':
            total = int(a.get('min') or 0)
            break
    if not total:
        total = watched
    ground = (total - watched) if (live > 0 and total > watched) else 0
    fun = max(0, total - study - ground)
    return {'total': total, 'study': study, 'ground': ground, 'fun': fun,
            'live': live}


def summary():
    return {'date': _today(), 'diet': diet(), 'sing': sing(), 'train': train(),
            'skin': skin(), 'sleep': sleep_eff(), 'phone': phone(), 'bili': bili()}


if __name__ == '__main__':
    print(json.dumps(summary(), ensure_ascii=False, indent=1))
