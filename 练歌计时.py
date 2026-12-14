"""练歌计时：开声 / 音阶 / 整首 / 收声 四段倒计时，结束时把这一笔记进 练歌日志.json。

用法（在 生活看板 目录，或双击 练歌计时.bat）：
    python 练歌计时.py          # 完整 30 分钟
    python 练歌计时.py 短        # 15 分钟版（赶时间的时候）
    python 练歌计时.py --fast   # 自检用：把「分钟」当「秒」跑一遍
"""

import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "练歌日志.json")

FULL = [
    ("开声（打嘟 / 哼鸣 / 叹气）", 5),
    ("音阶（五度滑音 / 长音）", 10),
    ("整首（跟唱一遍 + 清唱一遍）", 13),
    ("收声（哼鸣下行 + 温水）", 2),
]
SHORT = [
    ("开声（打嘟 / 哼鸣）", 3),
    ("音阶（五度滑音）", 5),
    ("整首（跟唱一遍）", 6),
    ("收声（哼鸣下行）", 1),
]

BAR_W = 24


def beep(pattern=((880, 180), (1174, 260))):
    try:
        import winsound
        for hz, ms in pattern:
            winsound.Beep(hz, ms)
    except Exception:
        print("\a", end="", flush=True)


def bar(done, total):
    n = int(BAR_W * done / total) if total else BAR_W
    return "[" + "#" * n + "-" * (BAR_W - n) + "]"


def run_stage(name, seconds, idx, total_stages):
    start = time.monotonic()
    end = start + seconds
    shown = False
    while True:
        left = end - time.monotonic()
        if left <= 0:
            break
        m, s = divmod(int(left + 0.999), 60)
        line = f"{idx}/{total_stages} {name[:14]:<14} {m:02d}:{s:02d} {bar(seconds - left, seconds)}"
        print("\r" + line.ljust(60), end="", flush=True)
        shown = True
        time.sleep(min(0.2, left))
    if shown:
        print("\r" + f"{idx}/{total_stages} {name[:14]:<14} 00:00 [{'#' * BAR_W}] 完成".ljust(60))
    return time.monotonic() - start


def save(elapsed_min, mode, done_names, complete):
    d = {"note": "练歌日志：每次练歌记一段（日期/分钟/唱了哪首/哪里卡住）。由 练歌计时.py 和 大肥鱼 追加。",
         "sessions": []}
    if os.path.exists(LOG):
        try:
            with open(LOG, "r", encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old.get("sessions"), list):
                d["sessions"] = old["sessions"]
            if old.get("note"):
                d["note"] = old["note"]
        except Exception:
            pass
    d["sessions"].append({
        "date": datetime.now().strftime("%Y-%m-%d"),
        "t": datetime.now().strftime("%H:%M"),
        "minutes": round(elapsed_min, 1),
        "模式": mode,
        "完成": complete,
        "做了哪几段": done_names,
        "唱了哪首": "",
        "卡在哪": "",
    })
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main(argv):
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    fast = "--fast" in argv
    short = "短" in argv
    stages = SHORT if short else FULL
    unit = 1 if fast else 60
    mode = ("15 分钟版" if short else "完整 30 分钟") + ("（fast 自检）" if fast else "")

    print(f"练歌计时 · {mode} · 共 {sum(m for _, m in stages)} 分钟")
    print("Ctrl+C 可以中途停，已经练的时间也会记上。\n")
    time.sleep(0.6)

    done, spent = [], 0.0
    complete = True
    try:
        for i, (name, minutes) in enumerate(stages, 1):
            beep(((988, 120),))
            spent += run_stage(name, minutes * unit, i, len(stages))
            done.append(name.split("（")[0])
            beep()
    except KeyboardInterrupt:
        complete = False
        print("\n\n中断了，记上已经做的部分。")

    total = spent / unit
    save(total, mode, done, complete)
    beep(((660, 120), (880, 120), (1320, 260)))
    print(f"\n这次 {total:.1f} 分钟" + ("· 完整跑完" if complete else "· 中途停"))
    half = round(total / 30, 1)
    if half >= 0.5:
        print("记积分（复制这一行）：python 积分.py 记 练歌 --量 %g" % half)
    else:
        print("不到 15 分钟，这次先不记分了。")
    print(f"日志：{LOG}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
