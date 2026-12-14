#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把积分账本算成 看板.html 能吃的一小份 JS。

用法：python 同步看板.py       # 写 积分-data.js
"""
import json
import os
from datetime import date, datetime, timedelta

try:
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(HERE, "账本.json")
OUT = os.path.join(HERE, "积分-data.js")
PHONE_DIR = os.path.join(os.path.dirname(HERE), "手机使用")


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def streak(records):
    days = {r["t"][:10] for r in records if r.get("分值", 0) > 0 and r.get("类型") == "任务"}
    if not days:
        return 0
    cur = date.today()
    if cur.isoformat() not in days:
        cur -= timedelta(days=1)
        if cur.isoformat() not in days:
            return 0
    n = 0
    while cur.isoformat() in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def phone_today():
    import re
    today = date.today().isoformat()
    p = os.path.join(PHONE_DIR, f"{today}.json")
    if not os.path.exists(p):
        pat = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
        files = sorted(f for f in os.listdir(PHONE_DIR) if pat.match(f)) if os.path.isdir(PHONE_DIR) else []
        if not files:
            return None
        p = os.path.join(PHONE_DIR, files[-1])
    d = load(p, {})
    return {
        "date": d.get("date", ""),
        "min": d.get("screen_minutes", 0),
        "unlocks": d.get("unlocks", 0),
        "apps": d.get("apps", []),
    }


def tasks_today(recs, today):
    """任务清单 + 今天每项拿了多少（看板要显示）"""
    r = load(os.path.join(HERE, "规则.json"), {})
    earned = {}
    for x in recs:
        if x.get("t", "")[:10] == today and x.get("类型") == "任务":
            earned[x["名称"]] = earned.get(x["名称"], 0) + x.get("分值", 0)
    out = []
    for group in ("每日任务", "普通任务", "副本任务"):
        for name, cfg in r.get(group, {}).items():
            cat = cfg.get("分类") or {"每日任务": "每日", "普通任务": "其他", "副本任务": "副本"}.get(group, group)
            out.append({
                "name": name,
                "cat": cat,
                "pts": cfg.get("积分", 0),
                "unit": cfg.get("单位", ""),
                "today": round(earned.get(name, 0), 2),
            })
    return out


def fail_info(recs):
    cfg = load(os.path.join(HERE, "规则.json"), {}).get("考核", {})
    n = cfg.get("失败触发次数", 3)
    win = cfg.get("失败窗口天", 7)
    start = (date.today() - timedelta(days=win - 1)).isoformat()
    fails = [r for r in recs if r.get("类型") == "失败" and r.get("t", "")[:10] >= start]
    pun = [r for r in recs if r.get("类型") == "惩罚"]
    pending = bool(pun) and not pun[-1].get("已完成")
    return {"fails": len(fails), "need": n, "win": win, "locked": len(fails) >= n and pending}


def build_data():
    """按当前账本算出看板要的那份数据（不落盘，server.py 也直接调它）。"""
    d = load(LEDGER, {"总积分": 0, "记录": []})
    recs = d.get("记录", [])
    today = date.today().isoformat()
    todays = [r for r in recs if r.get("t", "")[:10] == today]
    earn = round(sum(r["分值"] for r in todays if r.get("分值", 0) > 0), 2)
    spend = round(-sum(r["分值"] for r in todays if r.get("分值", 0) < 0), 2)

    ph = phone_today()
    phone = {"min": 0, "note": "今天没手机数据"}
    if ph:
        phone = {
            "min": ph["min"],
            "note": f"{ph['date']} · 解锁 {ph['unlocks']} 次",
        }
        if ph["apps"]:
            top = sorted(ph["apps"], key=lambda x: -x.get("min", 0))[:2]
            phone["note"] += " · " + " / ".join(f"{a['name']} {a['min']}m" for a in top)

    data = {
        "date": today,
        "total": d.get("总积分", 0),
        "today_earn": earn,
        "today_spend": spend,
        "streak": streak(recs),
        "items": [{"t": r["t"][11:16], "name": r["名称"], "pts": r["分值"]} for r in todays],
        "tasks": tasks_today(recs, today),
        "fails": fail_info(recs),
        "phone": phone,
        "updated": datetime.now().strftime("%H:%M"),
    }
    return data


def main():
    data = build_data()
    js = "window.JIFEN = " + json.dumps(data, ensure_ascii=False) + ";\n"
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(js)
    print(f"写好：{OUT}")
    print(f"总积分 {data['total']} / 今天 +{data['today_earn']} -{data['today_spend']} / 连签 {data['streak']} 天")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
