# -*- coding: utf-8 -*-
"""生活看板 · 记录一条（只记录，不提醒、不评判）"""
import json
import os
import sys
from datetime import datetime, date, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(BASE, '生活记录.json')
JS_PATH = os.path.join(BASE, 'data.js')


def ask(prompt, default=''):
    try:
        v = input(prompt).strip()
    except EOFError:
        v = ''
    return v if v else default


def parse_hm(s):
    """'23:30' -> 分钟数（跨午夜按 24+ 处理稍后在统计里做）"""
    try:
        h, m = s.replace('：', ':').split(':')
        return int(h) * 60 + int(m)
    except Exception:
        return None


def main():
    records = []
    if os.path.exists(JSON_PATH):
        try:
            records = json.load(open(JSON_PATH, encoding='utf-8'))
        except Exception:
            records = []

    today = date.today().isoformat()
    print('\n  生活记录（回车＝跳过，不做判断）\n')
    sleep_at = ask('  昨晚几点睡（如 1:20）：')
    wake_at = ask('  今早几点起（如 8:40）：')
    out = ask('  今天出门了吗（y/n）：', 'n')
    sport = ask('  运动了吗（y/n）：', 'n')
    read = ask('  读书/学习了吗（y/n）：', 'n')
    train = ask('  今天训练了吗（A / B / 走路W / 没练回车）：', '')
    phone = ask('  手机大概几小时（整数，回车跳过）：')
    note = ask('  一句话（可空）：')

    rec = {
        'date': today,
        'sleep_at': sleep_at or None,
        'wake_at': wake_at or None,
        'out': out.lower().startswith('y'),
        'sport': sport.lower().startswith('y'),
        'read': read.lower().startswith('y'),
        'train': (train.strip().upper()[:1] if train.strip() else None),
        'phone': int(phone) if phone.isdigit() else None,
        'note': note or None,
        'saved_at': datetime.now().strftime('%H:%M'),
    }
    # 同一天再记就覆盖
    records = [r for r in records if r.get('date') != today]
    records.append(rec)
    records.sort(key=lambda r: r.get('date', ''))

    json.dump(records, open(JSON_PATH, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # 同步给看板（file:// 下 fetch 会被拦，所以写成 js）
    with open(JS_PATH, 'w', encoding='utf-8') as f:
        f.write('window.RECORDS = ')
        f.write(json.dumps(records, ensure_ascii=False))
        f.write(';\n')

    print(f'\n  记下了（共 {len(records)} 天）。\n')


if __name__ == '__main__':
    main()
