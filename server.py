# -*- coding: utf-8 -*-
"""生活看板 · 本地小程序服务（只绑 127.0.0.1，不对外）"""
import json
import os
import sys
import threading
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

BASE = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(BASE, '生活记录.json')
JS_PATH = os.path.join(BASE, 'data.js')
HTML_PATH = os.path.join(BASE, '看板.html')
BOARD_PATH = os.path.join(BASE, '看板配置.json')
CUSTOM_PATH = os.path.join(BASE, '自定义板块.json')
PORT = 8848
# 每个请求一个线程（ThreadingHTTPServer），喝水是读-改-写同一个文件，必须串行
_WATER_LOCK = threading.RLock()
# 记录也是读-改-写：先读旧记录、合并补丁再写回，两个写请求不能交叉
_RECORD_LOCK = threading.RLock()
_POMO_LOCK = threading.RLock()


def _read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f)
        return v if isinstance(v, dict) else default
    except Exception:
        return default


def water_payload():
    """今天喝了几杯（跟小部件读同一个 喝水记录.json）。"""
    with _WATER_LOCK:
        p = os.path.join(BASE, '喝水记录.json')
        try:
            with open(p, encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            d = {}
        cups = d.get(date.today().isoformat()) or []
        return {'cups': len(cups), 'ml': sum(c.get('ml', 0) for c in cups),
                'last': cups[-1].get('t') if cups else None}


def add_water(ml=200):
    with _WATER_LOCK:
        p = os.path.join(BASE, '喝水记录.json')
        try:
            with open(p, encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            d = {}
        if not isinstance(d, dict):
            d = {}
        key = date.today().isoformat()
        d.setdefault(key, []).append({'t': datetime.now().strftime('%H:%M'), 'ml': int(ml)})
        # 先写临时文件再 os.replace，读请求不会读到写了一半的 JSON
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        return water_payload()


def points_payload():
    """积分：总数 / 今天赚的 / 近 7 天失败数（跟桌面小部件读同一本账）。"""
    from datetime import timedelta
    p = os.path.join(BASE, '积分', '账本.json')
    out = {'total': 0, 'today': 0, 'fails': 0, 'locked': False}
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return out
    recs = d.get('记录', [])
    today = date.today().isoformat()
    out['total'] = d.get('总积分', 0)
    out['today'] = sum(r.get('分值', 0) for r in recs
                       if r.get('t', '')[:10] == today and r.get('分值', 0) > 0)
    start = (date.today() - timedelta(days=6)).isoformat()
    fails = len([r for r in recs
                 if r.get('类型') == '失败' and r.get('t', '')[:10] >= start])
    out['fails'] = fails
    pun = [r for r in recs if r.get('类型') == '惩罚']
    out['locked'] = bool(pun) and not pun[-1].get('已完成') and fails >= 3
    return out


def pomo_payload():
    """今天的番茄完成数（跟桌面面板共用 番茄钟.json）。"""
    d = _read_json(os.path.join(BASE, '番茄钟.json'), {})
    today = date.today().isoformat()
    n = d.get('n', 0) if d.get('date') == today else 0
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        n = 0
    return {'date': today, 'n': n}


def bump_pomo():
    with _POMO_LOCK:
        d = pomo_payload()
        d['n'] += 1
        p = os.path.join(BASE, '番茄钟.json')
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        return d


def board_payload():
    """板块配置 + 自建板块今天的数据，网页那边据此渲染（和桌面小部件共用一份）。"""
    cfg = _read_json(BOARD_PATH, {})
    data = _read_json(CUSTOM_PATH, {})
    today = date.today().isoformat()
    out = []
    for s in (cfg.get('sections') or []):
        if not isinstance(s, dict) or not s.get('key'):
            continue
        item = dict(s)
        if item.get('custom'):
            slot = data.get(item['key']) or {}
            if (item.get('reset') or 'daily') == 'forever':
                vals = slot.get(max(slot)) if slot else {}
            else:
                vals = slot.get(today)
            item['values'] = vals or {}
        out.append(item)
    return {'sections': out}


def load():
    try:
        with open(JSON_PATH, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def save(records):
    records.sort(key=lambda r: r.get('date', ''))
    tmp_json = JSON_PATH + '.tmp'
    with open(tmp_json, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_json, JSON_PATH)
    tmp_js = JS_PATH + '.tmp'
    with open(tmp_js, 'w', encoding='utf-8') as f:
        f.write('window.RECORDS = ')
        f.write(json.dumps(records, ensure_ascii=False))
        f.write(';\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_js, JS_PATH)


def jifen_js():
    """现算积分 JS：账本一更新，看板刷新就能看到，不再等手动同步。"""
    import importlib.util
    path = os.path.join(BASE, '积分', '同步看板.py')
    spec = importlib.util.spec_from_file_location('_lifeboard_jifen', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.build_data()
    return 'window.JIFEN = ' + json.dumps(data, ensure_ascii=False) + ';\n'


def clean_text(v):
    v = '' if v is None else str(v).strip()
    return v or None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = unquote(self.path.split('?')[0])
        if p in ('/', '/index.html'):
            with open(HTML_PATH, encoding='utf-8') as f:
                return self._send(200, f.read(), 'text/html; charset=utf-8')
        if p == '/学习-data.js':
            fp = os.path.join(BASE, '学习-data.js')
            if os.path.exists(fp):
                with open(fp, encoding='utf-8') as f:
                    return self._send(200, f.read(), 'application/javascript; charset=utf-8')
            return self._send(404, json.dumps({'ok': False, 'error': 'no study data'}))
        if p == '/积分/积分-data.js':
            try:
                return self._send(200, jifen_js(), 'application/javascript; charset=utf-8')
            except Exception as e:
                return self._send(500, json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False))
        if p == '/data.js':
            return self._send(
                200,
                'window.RECORDS = ' + json.dumps(load(), ensure_ascii=False) + ';\n',
                'application/javascript; charset=utf-8')
        if p == '/api/records':
            return self._send(200, json.dumps(load(), ensure_ascii=False))
        if p == '/api/today':
            # 今天那几本日志（饮食/练歌/运动/护肤/睡眠效率）汇成一份，网页只发一次请求
            try:
                import today_summary
                return self._send(200, json.dumps(today_summary.summary(),
                                                  ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({'ok': False, 'error': str(e)},
                                                  ensure_ascii=False))
        if p == '/api/board':
            return self._send(200, json.dumps(board_payload(), ensure_ascii=False))
        if p == '/api/points':
            return self._send(200, json.dumps(points_payload(), ensure_ascii=False))
        if p == '/api/pomo':
            return self._send(200, json.dumps(pomo_payload(), ensure_ascii=False))
        if p == '/api/water':
            return self._send(200, json.dumps(water_payload(), ensure_ascii=False))
        if p in ('/panel', '/panel.html'):
            fp = os.path.join(BASE, 'panel.html')
            if os.path.exists(fp):
                with open(fp, encoding='utf-8') as f:
                    return self._send(200, f.read(), 'text/html; charset=utf-8')
            return self._send(404, json.dumps({'ok': False, 'error': 'no panel'}))
        self._send(404, json.dumps({'ok': False, 'error': 'not found'}))

    def do_POST(self):
        path = self.path.split('?')[0]
        if path == '/api/water':
            n = int(self.headers.get('Content-Length') or 0)
            try:
                body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
            except Exception:
                # 坏 JSON 不能当成「记了 200ml」——那等于把误请求写进真实记录
                return self._send(400, json.dumps({'ok': False, 'error': 'bad json'}))
            try:
                ml = int(body.get('ml', 200))
            except (TypeError, ValueError):
                return self._send(400, json.dumps({'ok': False, 'error': 'bad ml'}))
            if not 0 < ml <= 2000:
                return self._send(400, json.dumps({'ok': False, 'error': 'ml out of range'}))
            return self._send(200, json.dumps(add_water(ml), ensure_ascii=False))
        if path == '/api/custom':
            n = int(self.headers.get('Content-Length') or 0)
            try:
                body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
            except Exception:
                return self._send(400, json.dumps({'ok': False}))
            key = str(body.get('key') or '')
            name = str(body.get('name') or '')
            if not key or not name:
                return self._send(400, json.dumps({'ok': False}))
            d = _read_json(CUSTOM_PATH, {})
            d.setdefault(key, {}).setdefault(date.today().isoformat(), {})[name] = \
                body.get('value')
            try:
                with open(CUSTOM_PATH, 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
            except Exception as e:
                return self._send(500, json.dumps({'ok': False, 'error': str(e)}))
            return self._send(200, json.dumps({'ok': True}))
        if path == '/api/pomo':
            n = int(self.headers.get('Content-Length') or 0)
            if n:
                self.rfile.read(n)          # 丢弃请求体；当前只支持完成一个 +1
            return self._send(200, json.dumps(bump_pomo(), ensure_ascii=False))
        if path != '/api/records':
            return self._send(404, json.dumps({'ok': False}))
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
        except Exception:
            return self._send(400, json.dumps({'ok': False, 'error': 'bad json'}, ensure_ascii=False))

        if not isinstance(body, dict):
            return self._send(400, json.dumps({'ok': False, 'error': 'bad json'}))
        with _RECORD_LOCK:
            records = load()
            date_key = str(body.get('date') or date.today().isoformat())
            old = next((r for r in records if r.get('date') == date_key), None)
            rec = dict(old) if isinstance(old, dict) else {}   # 保留 cats / apps 等本服务不认识的字段
            rec['date'] = date_key
            if 'sleep_at' in body:
                rec['sleep_at'] = clean_text(body.get('sleep_at'))
            if 'wake_at' in body:
                rec['wake_at'] = clean_text(body.get('wake_at'))
            for k in ('out', 'sport', 'read', 'quiz', 'teach'):
                if k in body:
                    rec[k] = bool(body.get(k))
            if 'train' in body:
                t = str(body.get('train') or '').strip().upper()[:1]
                rec['train'] = t if t in ('A', 'B', 'W') else None
            if 'phone' in body:
                v = body.get('phone')
                if v is None or v == '':
                    rec['phone'] = None
                else:
                    try:
                        rec['phone'] = int(float(v))
                    except (TypeError, ValueError):
                        rec['phone'] = None
            if 'note' in body:
                rec['note'] = clean_text(body.get('note'))
            rec['saved_at'] = datetime.now().strftime('%H:%M')
            records = [r for r in records if r.get('date') != date_key]
            records.append(rec)
            save(records)
        self._send(200, json.dumps({'ok': True, 'date': rec['date'], 'count': len(records),
                                    'record': rec}, ensure_ascii=False))


def main():
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError:
        print('服务已经在跑（端口 %d 被占），不用重复启动。' % PORT)
        return
    print('生活看板服务：http://127.0.0.1:%d/' % PORT)
    srv.serve_forever()


if __name__ == '__main__':
    main()
