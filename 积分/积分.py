#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
积分系统 —— 基于《建立反馈机制》的积分玩法（积分 / PK / 情侣 / 亲情 / 悬赏）

用法（在 生活看板\\积分 目录里，或者任意位置用全路径）：
    python 积分.py 清单
    python 积分.py 记 每日登录
    python 积分.py 记 背单词 --量 30
    python 积分.py 记 看视频教程 --量 6 --完成度 0.8
    python 积分.py 记 不玩手机 --量 12          # 12 分钟 -> 100-60=40
    python 积分.py 记 不刷b站 --失败            # 破了，0 分但记一笔
    python 积分.py 记 跑步 --量 3
    python 积分.py 花 刷微博 --量 2             # 2×10 分钟 = -20
    python 积分.py 花 淘宝剁手 --量 35          # 35 元 = -350
    python 积分.py 状态
    python 积分.py 日报
    python 积分.py 自动日报 2026-10-30        # 补算某天能自动判的（早睡/早起/睡够/运动/手机/不刷X）
    python 积分.py 撤销                          # 去掉最后一条
"""
import json
import os
import sys
from datetime import date, datetime, timedelta

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "规则.json")
LEDGER = os.path.join(HERE, "账本.json")

# 手机相关的自动结算总开关。
# 2026-11-14 调整：重心转到备考和备课，人在外地也连不上手机，
# 「每天玩手机多久」「不刷微博/b站/小红书」这些不记了 —— 一心不能二用。
# 关掉之后自动日报不再吐出 不玩手机 / 不刷X 这几行，也不判失败。
# 以后想恢复：改回 True 就行。
TRACK_PHONE = False


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def rules():
    return load_json(RULES, {})


def ledger():
    d = load_json(LEDGER, {})
    d.setdefault("总积分", 0.0)
    d.setdefault("记录", [])
    d.setdefault("里程碑", [])
    if "建立" not in d:
        d["建立"] = datetime.now().isoformat(timespec="seconds")
    return d


def fmt(x):
    x = round(float(x), 2)
    return f"{x:g}"


def today():
    return date.today().isoformat()


def find_task(name, r):
    for group in ("每日任务", "普通任务", "副本任务", "进阶任务"):
        for key, cfg in r.get(group, {}).items():
            if name == key:
                return group, key, cfg
        # 模糊匹配
        for key, cfg in r.get(group, {}).items():
            if name in key or key in name:
                return group, key, cfg
    return None, None, None


def find_shop(name, r):
    for key, cfg in r.get("积分商店", {}).items():
        if name == key or name in key or key in name:
            return key, cfg
    return None, None


def today_points(d, task_key):
    """今天这项已经拿了多少分 / 记了几次"""
    pts, cnt = 0.0, 0
    for rec in d["记录"]:
        if rec.get("类型") == "任务" and rec.get("名称") == task_key and rec["t"][:10] == today():
            pts += rec.get("分值", 0)
            cnt += 1
    return pts, cnt


def parse_args(argv):
    opts = {"量": 1.0, "完成度": 1.0, "备注": "", "失败": False, "超时": False}
    name = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--量" and i + 1 < len(argv):
            opts["量"] = float(argv[i + 1]); i += 2
        elif a == "--完成度" and i + 1 < len(argv):
            opts["完成度"] = float(argv[i + 1]); i += 2
        elif a == "--备注" and i + 1 < len(argv):
            opts["备注"] = argv[i + 1]; i += 2
        elif a == "--失败":
            opts["失败"] = True; i += 1
        elif a == "--超时":
            opts["超时"] = True; i += 1
        elif name is None:
            name = a; i += 1
        else:
            i += 1
    return name, opts


def cmd_add(name, opts):
    r = rules()
    d = ledger()
    group, key, cfg = find_task(name, r)
    if not key:
        print(f"没有这项任务：{name}。用 `python 积分.py 清单` 看看有哪些。")
        return 1

    qty = opts["量"]
    ratio = opts["完成度"]

    if group == "每日任务":
        used = today_points(d, key)
        if used[1] >= cfg.get("每天上限次", 1):
            print(f"「{key}」今天已经记过了（上限 {cfg.get('每天上限次', 1)} 次），不重复给分。")
            return 0
        pts = cfg["积分"]

    elif group == "普通任务":
        pts = cfg["积分"] * qty * ratio
        cap = cfg.get("每天上限积分")
        if cap:
            already = today_points(d, key)[0]
            if already >= cap:
                print(f"「{key}」今天已经到上限 {cap} 分，不再加分。")
                return 0
            if already + pts > cap:
                pts = cap - already
                print(f"（到上限了，这次只算 {fmt(pts)} 分）")

    elif group == "副本任务":
        if opts["失败"]:
            pts = 0.0
            print(f"「{key}」破了，不给分，记一笔让你自己看见。")
        elif "扣分" in cfg:
            pts = cfg["积分"] - cfg["扣分"] * qty
            print(f"「{key}」满分 {cfg['积分']}，扣 {fmt(cfg['扣分'] * qty)}，得 {fmt(pts)} 分。")
        else:
            pts = cfg["积分"] * qty

    else:  # 进阶任务
        if cfg.get("一次") and key in d["里程碑"]:
            print(f"「{key}」之前已经发过了，不重复。")
            return 0
        if "触发" in cfg and d["总积分"] < cfg["触发"]:
            print(f"「{key}」要累计到 {cfg['触发']} 分才触发，现在是 {fmt(d['总积分'])}。")
            return 0
        pts = cfg["积分"]
        if cfg.get("一次"):
            d["里程碑"].append(key)

    rec = {
        "t": datetime.now().isoformat(timespec="seconds"),
        "类型": "任务",
        "组": group,
        "名称": key,
        "量": qty,
        "完成度": ratio,
        "分值": round(pts, 2),
        "备注": opts["备注"],
    }
    if opts["失败"]:
        rec["失败"] = True
    d["记录"].append(rec)
    d["总积分"] = round(d["总积分"] + pts, 2)
    save_json(LEDGER, d)

    print(f"+{fmt(pts)} 分  →  总积分 {fmt(d['总积分'])}")
    check_milestone(d)
    return 0


def check_milestone(d):
    r = rules()
    changed = False
    for key, cfg in r.get("进阶任务", {}).items():
        trig = cfg.get("触发")
        if not trig or key in d["里程碑"]:
            continue
        if d["总积分"] >= trig:
            d["里程碑"].append(key)
            d["记录"].append({
                "t": datetime.now().isoformat(timespec="seconds"),
                "类型": "系统",
                "组": "进阶任务",
                "名称": key,
                "量": 1,
                "完成度": 1,
                "分值": round(cfg["积分"], 2),
                "备注": f"累计过 {trig} 自动发放",
            })
            d["总积分"] = round(d["总积分"] + cfg["积分"], 2)
            print(f"🏅 里程碑「{key}」触发：+{fmt(cfg['积分'])} 分 → 总积分 {fmt(d['总积分'])}")
            changed = True
    if changed:
        save_json(LEDGER, d)


def cmd_spend(name, opts):
    r = rules()
    d = ledger()
    key, cfg = find_shop(name, r)
    if not key:
        print(f"商店里没有：{name}。")
        return 1
    ensure_punish(d)
    locked, n, need, win = lock_state(d)
    if locked:
        act = r.get("惩罚", {}).get("动作", "深蹲 30 个 / 俯卧撑 20 个")
        print(f"🔒 商店锁着：近 {win} 天失败 {n} 次，欠着一件惩罚（{act}）。")
        print("做完跑 `python 积分.py 罚完` 才能兑换。")
        return 1
    qty = opts["量"]
    unit_cost = cfg.get("超时花费", cfg["花费"]) if opts["超时"] else cfg["花费"]
    cost = unit_cost * qty
    rec = {
        "t": datetime.now().isoformat(timespec="seconds"),
        "类型": "消费",
        "组": "积分商店",
        "名称": key,
        "量": qty,
        "完成度": 1,
        "分值": round(-cost, 2),
        "备注": opts["备注"],
    }
    d["记录"].append(rec)
    d["总积分"] = round(d["总积分"] - cost, 2)
    save_json(LEDGER, d)
    unit = cfg.get("单位", "")
    print(f"-{fmt(cost)} 分（{key} {fmt(qty)} × {fmt(unit_cost)} 分/{unit}）  →  总积分 {fmt(d['总积分'])}")
    if d["总积分"] < 0:
        print("⚠ 已经透支了。你自己写的规则里没写能不能负，先记着。")
    return 0


def free_minutes(day, auto):
    """那天的免扣分钟：从「免扣起点」每天减「免扣每日减」，减到「免扣下限」就停。

    一下子从 6 小时砍到 2 小时会戒断，所以做成一条缓坡（2026-10-31 定的）。
    老规则只有 免扣分钟（固定值）的话照旧用那个数。
    """
    fixed = auto.get("免扣分钟")
    start = auto.get("免扣起点")
    step = auto.get("免扣每日减") or 0
    floor = auto.get("免扣下限")
    base = auto.get("免扣起算日")
    if start is None or not step or not base:
        return int(fixed if fixed is not None else 120)
    try:
        n = max(0, (date.fromisoformat(day) - date.fromisoformat(str(base))).days)
    except Exception:
        return int(fixed if fixed is not None else 120)
    val = int(start) - int(step) * n
    if floor is not None:
        val = max(int(floor), val)
    return val


def cmd_auto(when=None):
    """按手机亮屏时长自动结算「不玩手机」。

    规则（可在 规则.json 的 自动扣 里改）：
      免扣起点 360 / 免扣每日减 15 / 免扣下限 180
                     免扣分钟从 6 小时起每天少 15 分钟，到 3 小时就停
      每分扣   0.2    超出部分每分钟扣 0.2
      最低     0      扣到 0 就不再往下扣
    when: 'YYYY-MM-DD'，不传就是今天。
    """
    import re
    r = rules()
    d = ledger()
    group, key, cfg = find_task("不玩手机", r)
    if not key:
        print("规则里找不到「不玩手机」。")
        return 1
    auto = cfg.get("自动扣", {})
    per = auto.get("每分扣", 0.2)
    floor = auto.get("最低", 0)
    day = when or today()
    free = free_minutes(day, auto)

    if today_points(d, key)[1] > 0 and day == today():
        print(f"「{key}」今天已经记过了（{fmt(today_points(d, key)[0])} 分），不重复结算。")
        return 0

    phone_dir = os.path.join(os.path.dirname(HERE), "手机使用")
    p = os.path.join(phone_dir, f"{day}.json")
    if not os.path.exists(p):
        minutes = 0
        pts = 0.0
        note = f"自动结算：{day} 没有手机数据，按规则给 0 分"
        print(f"{day} 没有手机使用数据（{p}）。规则是「没数据当 0 分」，按 0 分记。")
    else:
        data = load_json(p, {})
        minutes = int(data.get("screen_minutes", 0) or 0)
        # B 站里的学习时长豁免（2026-10-31 定的）：按观看历史算出的学习占比，
        # 折到手机记的 B 站 App 时长上，再从总亮屏里减掉。没有历史文件就不豁免。
        bili_min = 0
        for a in (data.get("apps") or []):
            if a.get("pkg") == "tv.danmaku.bili":
                bili_min = int(a.get("min") or 0)
                break
        exempt = 0
        bili_path = os.path.join(phone_dir, f"bili-{day}.json")
        if bili_min and os.path.exists(bili_path):
            rec = load_json(bili_path, {})
            study = int(rec.get("study_min") or 0)
            watched = int(rec.get("watched_min") or 0)
            # 挂着直播听睡着那段：B 站 App 在前台，但历史里没有新的观看记录。
            # 只在当天有直播条目时才认（历史少记长视频的情况另说，宁可少豁免）。
            ground = 0
            if int(rec.get("live_count") or 0) > 0 and bili_min > watched:
                # 2026-11-01 修：原来把「App 时长 - 历史时长」的差额整块豁免，
                # 刷首页/看直播全被算成"挂着直播睡着了"（10-31 白送 321 分钟）。
                # 现在封顶 60 分钟。观看历史没有时间戳，做不了"只在 23 点后算"。
                ground = min(bili_min - watched, 60)
            exempt = min(minutes, study + ground)
        eff = max(0, minutes - exempt)
        over = max(0, eff - free)
        pts = max(floor, round(cfg["积分"] - over * per, 2))
        note = f"自动结算：{day} 亮屏 {minutes} 分钟"
        if exempt:
            note += f"（B站学习豁免 {exempt} 分钟）"
        print(f"{day} 亮屏 {minutes} 分钟"
              + (f"（B站学习豁免 {exempt}）" if exempt else "")
              + f"，算钱 {eff} - 免扣 {free} = 超出 {over} × {per} = 应扣 {round(over * per, 2)}，得 {fmt(pts)} 分")

    rec = {
        "t": f"{day}T23:59:00" if day != today() else datetime.now().isoformat(timespec="seconds"),
        "类型": "任务",
        "组": group,
        "名称": key,
        "量": minutes,
        "完成度": 1,
        "分值": round(pts, 2),
        "备注": note,
    }
    d["记录"].append(rec)
    d["总积分"] = round(d["总积分"] + pts, 2)
    save_json(LEDGER, d)
    print(f"+{fmt(pts)} 分  →  总积分 {fmt(d['总积分'])}")
    check_milestone(d)
    judge_day(d, day)
    return 0


def task_day_points(d, key, day):
    """某一天这项已经拿了多少分 / 记了几次（today_points 的按天版本）"""
    pts, cnt = 0.0, 0
    for rec in d["记录"]:
        if rec.get("类型") == "任务" and rec.get("名称") == key and rec["t"][:10] == day:
            pts += rec.get("分值", 0)
            cnt += 1
    return pts, cnt


def _hm(s):
    """'06:10' → 370 分钟；认不出返回 None"""
    try:
        h, m = str(s).replace("：", ":").split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _rest(day):
    """生活记录里那天的一行 + 手机反推的作息，合成一份能算的作息"""
    recs = load_json(os.path.join(os.path.dirname(HERE), "生活记录.json"), [])
    rec = next((x for x in recs if x.get("date") == day), {}) or {}
    ph = load_json(os.path.join(os.path.dirname(HERE), "手机使用", "每日作息.json"), {}) or {}
    rest = ph.get(day, {}) if isinstance(ph, dict) else {}
    sleep_at = rec.get("sleep_at") or rest.get("sleep_at")
    wake_at = rec.get("wake_at") or rest.get("wake_at")
    sm, wm = _hm(sleep_at), _hm(wake_at)
    hours = None
    if sm is not None and wm is not None:
        dur = wm - sm
        if dur <= 0:
            dur += 24 * 60
        hours = round(dur / 60.0, 1)
    return rec, sleep_at, wake_at, sm, wm, hours


def _app_min(day, rec, *names):
    """那天这几个 App 各用了多久（分钟）；生活记录的 apps 和手机 json 两种格式都认"""
    total = 0.0
    apps = rec.get("apps") or {}
    if isinstance(apps, dict) and apps:
        for k, v in apps.items():
            if any(n in str(k) for n in names):
                total += float(v or 0)
    if not total:
        raw = load_json(os.path.join(os.path.dirname(HERE), "手机使用", f"{day}.json"), {})
        for a in (raw.get("apps") or []):
            nm = str(a.get("name", "")) + str(a.get("pkg", ""))
            if any(n in nm for n in names):
                total += float(a.get("min", 0) or 0)
    return total


def cmd_auto_day(day=None):
    """把某一天能自动判的事一次算完，重复跑不会重复记。

    能自动判的：每日登录、早睡、早起、睡够 7 小时、运动、出门、看书（记录里勾过）、
    不玩手机（亮屏时长）、不刷微博 / 不刷b站 / 不刷小红书（手机 App 时长）。
    判不了的（写代码、写笔记、整理知识库、搞定麻烦事…）留给「记」手补。
    """
    r = rules()
    d = ledger()
    day = day or today()
    stamp = datetime.now().isoformat(timespec="seconds") if day == today() else f"{day}T23:59:00"
    rec, sleep_at, wake_at, sm, wm, hours = _rest(day)

    def want(key):
        return find_task(key, r)[2] or {}

    def done(key):
        return task_day_points(d, key, day)[1] > 0

    rows, added = [], 0

    def put(key, pts, note, fail=False):
        nonlocal added
        rows.append((key, pts, note))
        if done(key):
            rows[-1] = (key, task_day_points(d, key, day)[0], note + "（早已记过，跳过）")
            return
        if pts <= 0 and not fail:
            return
        cfg = want(key)
        group = find_task(key, r)[0] or "普通任务"
        item = {
            "t": stamp, "类型": "任务", "组": group, "名称": key,
            "量": 1, "完成度": 1, "分值": round(float(pts), 2), "备注": note,
        }
        if fail:
            item["失败"] = True
        d["记录"].append(item)
        d["总积分"] = round(d["总积分"] + float(pts), 2)
        added += 1

    # 登录：那天还没有任何任务记录才发
    if not any(x["t"][:10] == day for x in d["记录"]):
        put("每日登录", want("每日登录").get("积分", 5), f"{day} 第一次记分")

    # 作息三件
    if sm is None or wm is None:
        rows.append(("早睡/早起/睡够", 0, "那天没有作息数据，跳过"))
    else:
        early = 12 * 60 <= sm <= 23 * 60 + 30
        put("早睡", want("早睡").get("积分", 10) if early else 0,
            f"{sleep_at} 躺下" + ("（23:30 前）" if early else "（晚于 23:30）"))
        up = wm <= 8 * 60
        put("早起", want("早起").get("积分", 10) if up else 0,
            f"{wake_at} 起" + ("（8 点前）" if up else "（晚于 8 点）"))
        enough = hours is not None and hours >= 7
        put("睡够7小时", want("睡够7小时").get("积分", 10) if enough else 0,
            f"睡了 {hours} 小时" + ("（够 7）" if enough else "（不到 7）"))

    # 运动 / 出门 / 看书：看板不记录这几项（没有这个习惯），
    # 所以不自动判；要算就用「记 运动一次 / 出门办事 / 看书」手动补。

    # 手机那几项：2026-11-14 起整段停掉（原因见顶部 TRACK_PHONE）。
    if TRACK_PHONE:
        # 不玩手机：交给已有的自动扣（带日期）；那天已经结算过就直接读出来
        if task_day_points(d, "不玩手机", day)[1] > 0:
            rows.append(("不玩手机", task_day_points(d, "不玩手机", day)[0], "早就按亮屏时长结算过"))
        else:
            before = d["总积分"]
            cmd_auto(day)
            d = ledger()
            gap = round(d["总积分"] - before, 2)
            rows.append(("不玩手机", gap, "亮屏时长自动扣"))
            added += 1

        # 失败制三件：App 时长不到 5 分钟就算守住了
        # 但那得先有手机数据 —— 没数据时 _app_min 一律返回 0，会把「不知道」当成「没碰」
        # 白送 30 分（2026-11-11 修的，跟没数据判失败是同一个坑）
        has_phone = _has_phone_data(day)
        for key, names in (("不刷微博", ("微博", "Weibo")),
                           ("不刷b站", ("哔哩哔哩", "bili", "Bili")),
                           ("不刷小红书", ("小红书", "xhs"))):
            if not has_phone:
                put(key, 0, "没有手机数据，不判")
                continue
            mins = _app_min(day, rec, *names)
            held = mins < 5
            put(key, want(key).get("积分", 30) if held else 0,
                (f"{names[0]} 用了 {int(mins)} 分钟" if not held else "没碰"),
                fail=not held)

    save_json(LEDGER, d)
    judge_day(d, day)

    total = sum(task_day_points(d, k, day)[0] for k in set(x[0] for x in rows))
    print(f"\n【{day} 自动结算】")
    for key, pts, note in rows:
        print(f"  {key:<10} {'+' + fmt(pts) if pts > 0 else ' 0':>6}   {note}")
    print(f"\n  这天合计 {fmt(total)} 分（失败线 {r.get('考核', {}).get('失败线', 40)}）")
    print(f"  写入 {added} 条，总积分 {fmt(d['总积分'])}")
    return 0


def cmd_status():
    d = ledger()
    today_recs = [x for x in d["记录"] if x["t"][:10] == today()]
    earn = sum(x["分值"] for x in today_recs if x["分值"] > 0)
    spend = -sum(x["分值"] for x in today_recs if x["分值"] < 0)
    print(f"总积分：{fmt(d['总积分'])}")
    print(f"今天：+{fmt(earn)} / -{fmt(spend)}，共 {len(today_recs)} 条")
    print(f"连签：{streak(d)} 天")

    print("\n今天记的：")
    if not today_recs:
        print("  （还没记）")
    for r_ in today_recs:
        sign = "+" if r_["分值"] >= 0 else ""
        print(f"  {r_['t'][11:16]}  {r_['名称']:<8} {sign}{fmt(r_['分值'])}   {r_['备注']}".rstrip())

    print("\n最近 5 条：")
    for r_ in d["记录"][-5:]:
        sign = "+" if r_["分值"] >= 0 else ""
        print(f"  {r_['t'][:16].replace('T', ' ')}  {r_['名称']:<8} {sign}{fmt(r_['分值'])}")

    locked, n, need, win = lock_state(d)
    print(f"\n近 {win} 天失败 {n} 次（{need} 次触发惩罚）")
    if locked:
        print("🔒 商店已锁：欠着一件惩罚（python 积分.py 罚完）")
    elif len(recent_fails(d, win)) >= need:
        ensure_punish(d)
        print("🔒 商店已锁：刚记上一件惩罚（python 积分.py 罚完）")
    return 0


def streak(d):
    days = {x["t"][:10] for x in d["记录"] if x.get("分值", 0) > 0 and x.get("类型") == "任务"}
    if not days:
        return 0
    cur = date.today()
    if cur.isoformat() not in days:
        cur = cur - timedelta(days=1)
        if cur.isoformat() not in days:
            return 0
    n = 0
    while cur.isoformat() in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def day_points(d, day):
    """某一天的总得分（当天所有任务/消费加起来）"""
    return round(sum(x.get("分值", 0) for x in d["记录"] if x["t"][:10] == day), 2)


def recent_fails(d, days):
    """窗口内失败次数（类型=失败 的记录）"""
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    return [x for x in d["记录"] if x.get("类型") == "失败" and x["t"][:10] >= start]


def punish_pending(d):
    recs = [x for x in d["记录"] if x.get("类型") == "惩罚"]
    if not recs:
        return False
    return not recs[-1].get("已完成")


def ensure_punish(d):
    """失败够了但还没记欠账 → 记一件欠着（幂等）"""
    cfg = rules().get("考核", {})
    n = cfg.get("失败触发次数", 3)
    win = cfg.get("失败窗口天", 7)
    fails = recent_fails(d, win)
    if len(fails) < n:
        return False
    act = rules().get("惩罚", {}).get("动作", "深蹲 30 个 / 俯卧撑 20 个")
    last_fail = max(x["t"] for x in fails)
    if any(x.get("类型") == "惩罚" and x["t"] >= last_fail for x in d["记录"]):
        return False
    d["记录"].append({
        "t": datetime.now().isoformat(timespec="seconds"),
        "类型": "惩罚",
        "组": "考核",
        "名称": act,
        "量": 1,
        "完成度": 0,
        "分值": 0,
        "备注": f"近 {win} 天失败 {len(fails)} 次，欠一件",
        "已完成": False,
    })
    save_json(LEDGER, d)
    print(f"🔒 近 {win} 天失败 {len(fails)} 次，欠一件惩罚：{act}")
    return True


def lock_state(d):
    """商店是否被锁：窗口内失败够了，且上一件惩罚还没做完"""
    cfg = rules().get("考核", {})
    n = cfg.get("失败触发次数", 3)
    win = cfg.get("失败窗口天", 7)
    fails = recent_fails(d, win)
    locked = len(fails) >= n and punish_pending(d)
    return locked, len(fails), n, win


def _has_phone_data(day):
    """那天有没有真的抓到手机数据（没抓到就别拿它判失败）"""
    rec, *_ = _rest(day)
    return bool(rec.get("phone") or rec.get("screen_min") or rec.get("apps"))


def judge_day(d, day=None):
    """判一天过没过：当天的分 < 失败线就记一次失败（同一天只记一次）"""
    cfg = rules().get("考核", {})
    line = cfg.get("失败线", 40)
    day = day or today()
    if not _has_phone_data(day):
        print(f"· {day} 没有手机数据，不判失败（那天本来就记不全）。")
        return None
    pts = day_points(d, day)
    existing = [x for x in d["记录"] if x.get("类型") == "失败" and x["t"][:10] == day]
    if pts >= line:
        # 分后来补上来了（重跑结算、补记任务），就把之前误判的那条失败撤掉
        if existing:
            d["记录"] = [x for x in d["记录"] if x not in existing]
            save_json(LEDGER, d)
            print(f"✓ {day} 现在是 {fmt(pts)} 分，撤掉之前的误判失败。")
        return None
    if existing:
        return None
    rec = {
        "t": f"{day}T23:59:00" if day != today() else datetime.now().isoformat(timespec="seconds"),
        "类型": "失败",
        "组": "考核",
        "名称": "当天低于失败线",
        "量": 1,
        "完成度": 1,
        "分值": 0,
        "备注": f"{day} 得 {fmt(pts)} 分，低于 {line} 分",
    }
    d["记录"].append(rec)
    save_json(LEDGER, d)
    print(f"⚠ {day} 得 {fmt(pts)} 分 < {line}，记一次失败。")
    return rec


def cmd_judge():
    d = ledger()
    rec = judge_day(d)
    if not rec:
        cfg = rules().get("考核", {})
        print(f"今天 {fmt(day_points(d))} 分，没低于 {cfg.get('失败线', 40)}，不算失败。")
    d = ledger()
    ensure_punish(d)
    locked, n, need, win = lock_state(d)
    print(f"近 {win} 天失败 {n} 次（{need} 次触发惩罚）")
    if locked:
        print("🔒 商店已锁：先把惩罚做完（python 积分.py 罚完）")
    return 0


def cmd_punish():
    """看 / 清惩罚。用法：积分.py 惩罚          → 看状态
                积分.py 罚完            → 把最后一件标成做完
    """
    return _punish_view()


def _punish_view():
    d = ledger()
    r = rules()
    cfg = r.get("考核", {})
    act = r.get("惩罚", {}).get("动作", "深蹲 30 个 / 俯卧撑 20 个")
    ensure_punish(d)
    locked, n, need, win = lock_state(d)
    print(f"近 {win} 天失败 {n} 次，{need} 次触发惩罚。")
    print(f"惩罚动作：{act}")
    if punish_pending(d):
        print("状态：🔒 欠着一件没做（商店锁着）")
    else:
        print("状态：没有欠账")
    return 0


def cmd_punish_done():
    d = ledger()
    r = rules()
    act = r.get("惩罚", {}).get("动作", "深蹲 30 个 / 俯卧撑 20 个")
    if not punish_pending(d):
        print("没有欠着的惩罚。")
        return 0
    d["记录"].append({
        "t": datetime.now().isoformat(timespec="seconds"),
        "类型": "惩罚",
        "组": "考核",
        "名称": act,
        "量": 1,
        "完成度": 1,
        "分值": 0,
        "备注": "做完了，商店解锁",
        "已完成": True,
    })
    save_json(LEDGER, d)
    print(f"✅ 惩罚「{act}」记完成。商店解锁。")
    return 0


def cmd_report():
    d = ledger()
    recs = [x for x in d["记录"] if x["t"][:10] == today()]
    earn = sum(x["分值"] for x in recs if x["分值"] > 0)
    spend = -sum(x["分值"] for x in recs if x["分值"] < 0)
    lines = [
        f"# 积分日报 {today()}",
        "",
        f"- 总积分：**{fmt(d['总积分'])}**",
        f"- 今天：+{fmt(earn)} / -{fmt(spend)}",
        f"- 连签：{streak(d)} 天",
        "",
        "| 时间 | 项目 | 分值 | 备注 |",
        "| --- | --- | --- | --- |",
    ]
    for r_ in recs:
        sign = "+" if r_["分值"] >= 0 else ""
        lines.append(f"| {r_['t'][11:16]} | {r_['名称']} | {sign}{fmt(r_['分值'])} | {r_['备注']} |")
    if not recs:
        lines.append("| — | 今天还没记 | 0 | |")
    out = os.path.join(HERE, f"日报-{today()}.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:8]))
    print(f"\n已写：{out}")
    return 0


def cmd_undo():
    d = ledger()
    if not d["记录"]:
        print("没有可撤销的记录。")
        return 0
    last = d["记录"].pop()
    d["总积分"] = round(d["总积分"] - last["分值"], 2)
    if last["名称"] in d["里程碑"] and last["类型"] == "任务":
        d["里程碑"].remove(last["名称"])
    save_json(LEDGER, d)
    print(f"撤销：{last['名称']} {fmt(last['分值'])} 分 → 总积分 {fmt(d['总积分'])}")
    return 0


def cmd_list():
    r = rules()
    for group in ("每日任务", "普通任务", "副本任务", "进阶任务"):
        print(f"\n【{group}】")
        for key, cfg in r.get(group, {}).items():
            bits = [f"{fmt(cfg.get('积分'))} 分" + (f"/{cfg['单位']}" if cfg.get("单位") else "")]
            if cfg.get("每天上限次"):
                bits.append(f"每天 {cfg['每天上限次']} 次")
            if cfg.get("每天上限积分"):
                bits.append(f"每天上限 {cfg['每天上限积分']} 分")
            if cfg.get("扣分"):
                bits.append(f"每{cfg.get('扣分单位', '次')}扣 {fmt(cfg['扣分'])}")
            if cfg.get("触发"):
                bits.append(f"累计 {cfg['触发']} 触发")
            if cfg.get("失败制"):
                bits.append("失败制")
            print(f"  {key:<10} {'，'.join(bits)}")
    print("\n【积分商店】")
    for key, cfg in r.get("积分商店", {}).items():
        s = f"  {key:<10} -{fmt(cfg['花费'])} 分/{cfg.get('单位', '次')}"
        if cfg.get("超时花费"):
            s += f"（超时 -{fmt(cfg['超时花费'])}）"
        print(s)
    return 0


def main(argv):
    if not argv:
        return cmd_status()
    cmd = argv[0]
    if cmd in ("状态", "status"):
        return cmd_status()
    if cmd in ("清单", "列表", "list"):
        return cmd_list()
    if cmd in ("日报", "report"):
        return cmd_report()
    if cmd in ("自动日报", "auto_day", "补算"):
        rest = [x for x in argv[1:] if x not in ("--日期", "--date")]
        day = rest[0] if rest else None
        if day in ("昨天", "yesterday"):
            day = (date.today() - timedelta(days=1)).isoformat()
        return cmd_auto_day(day)
    if cmd in ("自动", "auto"):
        when = None
        rest = argv[1:]
        if len(rest) >= 2 and rest[0] in ("--日期", "--date"):
            when = rest[1]
        return cmd_auto(when)
    if cmd in ("撤销", "undo"):
        return cmd_undo()
    if cmd in ("判", "judge"):
        return cmd_judge()
    if cmd in ("惩罚", "罚", "punish"):
        return cmd_punish()
    if cmd in ("罚完", "punish_done", "做完"):
        return cmd_punish_done()
    if cmd in ("记", "加分"):
        name, opts = parse_args(argv[1:])
        if not name:
            print("要记哪个任务？例：python 积分.py 记 每日登录")
            return 1
        return cmd_add(name, opts)
    if cmd in ("花", "消费"):
        name, opts = parse_args(argv[1:])
        if not name:
            print("要买什么？例：python 积分.py 花 刷微博 --量 2")
            return 1
        return cmd_spend(name, opts)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
