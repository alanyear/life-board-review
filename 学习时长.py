# -*- coding: utf-8 -*-
"""按 DeepTutor 的提问时间估算每天学习时长，输出 学习-data.js 给看板用。

每天给四项：
  m   统计时间 = 提问时间戳合并后的活跃分钟（间隔 <=15 分钟算同一段，单段最多 120 分钟）
  est 预估时间 = 统计时间 x 1.5（补上看答案、做题、写字的粗估，不是精确值）
  s/e 当天第一条 / 最后一条提问的时间（HH:MM）

只算下限，不含离开电脑继续看书的时间。

用法：
  python 学习时长.py
"""

import json
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

DASH = os.path.dirname(os.path.abspath(__file__))
WORKSPACE = os.path.dirname(DASH)
DB = os.path.join(WORKSPACE, '.deeptutor', 'data', 'user', 'chat_history.db')
OUT = os.path.join(DASH, '学习-data.js')
OUT_JSON = os.path.join(DASH, '学习-data.json')
TZ = timezone(timedelta(hours=8))
GAP = 15 * 60          # 间隔 <= 15 分钟算同一段
CAP = 120 * 60         # 单段最多记 2 小时
EST_FACTOR = 1.5       # 预估时间 = 统计时间 x 1.5


def main():
    if not os.path.exists(DB):
        print('找不到 DeepTutor 数据库: %s' % DB)
        return 1
    conn = sqlite3.connect('file:%s?mode=ro' % DB.replace('\\', '/'), uri=True)
    rows = conn.execute(
        "select created_at from messages where role='user' and created_at > 0 order by created_at"
    ).fetchall()
    conn.close()

    by_day = defaultdict(list)
    for (ts,) in rows:
        by_day[datetime.fromtimestamp(ts, TZ).date().isoformat()].append(ts)

    days = {}
    for day, stamps in sorted(by_day.items()):
        stamps.sort()
        total = 0.0
        start = prev = stamps[0]
        for ts in stamps[1:]:
            if ts - prev <= GAP:
                prev = ts
            else:
                total += min((prev - start), CAP)
                start = prev = ts
        total += min((prev - start), CAP)
        m = int(round(total / 60))
        days[day] = {
            'm': m,
            'est': int(round(m * EST_FACTOR)),
            'q': len(stamps),
            's': datetime.fromtimestamp(stamps[0], TZ).strftime('%H:%M'),
            'e': datetime.fromtimestamp(stamps[-1], TZ).strftime('%H:%M'),
        }

    payload = {
        'generated_at': datetime.now(TZ).strftime('%Y-%m-%d %H:%M'),
        'rule': '统计=间隔≤15分钟合并、单段≤2小时；预估=统计×1.5（下限）',
        'days': days,
    }
    js = 'window.STUDY = ' + json.dumps(payload, ensure_ascii=False) + ';\n'
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(js)
    with open(OUT_JSON, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    today = datetime.now(TZ).date()
    t = days.get(today.isoformat())
    last7 = [days.get((today - timedelta(days=i)).isoformat()) for i in range(7)]
    avg = round(sum(d['est'] for d in last7 if d) / 7)
    if t:
        print('OK 今天 统计%s分 预估%s分 %s-%s 问%s | 近7天预估均值%s分/天' % (
            t['m'], t['est'], t['s'], t['e'], t['q'], avg))
    else:
        print('OK 今天还没记录 | 近7天预估均值%s分/天' % avg)
    return 0


if __name__ == '__main__':
    sys.exit(main())
