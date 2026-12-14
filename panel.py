"""生活看板 · 桌面面板（pywebview 壳）。

Tk 没有阴影、毛玻璃和平滑动画，想要「好看 100 倍」只能交给 Chromium 渲染，
Python 这边只负责开窗、保证本地服务活着、以及接页面的最小化/关闭按钮。
"""
import os
import subprocess
import sys
import time
import urllib.request
import ctypes

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = 8848
URL = 'http://127.0.0.1:%d/panel' % PORT
ICO = os.path.join(BASE, 'feiyu.ico')
TITLE = '生活看板'


def url_now():
    """带时间戳打开，躲开 WebView2 的页面缓存（改完 HTML 重启就能看到）。"""
    return URL + '?v=%d' % int(time.time())
NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def server_up():
    try:
        urllib.request.urlopen('http://127.0.0.1:%d/' % PORT, timeout=1.2)
        return True
    except Exception:
        return False


def ensure_server():
    if server_up():
        return True
    subprocess.Popen([sys.executable, os.path.join(BASE, 'server.py')],
                     cwd=BASE, creationflags=NO_WINDOW)
    for _ in range(50):
        time.sleep(0.15)
        if server_up():
            return True
    return False


class Api:
    """frameless 窗口没有系统标题栏，页面的 — 和 × 走这里。

    三层：工作台（大窗两列）→ 看板（现在的尺寸）→ 小条（只剩一行标题）。
    Python 只管改窗口大小，页面靠 body 上的 class 换布局。
    """

    def __init__(self):
        self._win = None

    def _place(self, w, h, cls):
        """改尺寸 + 重新贴右上角（贴边开在屏幕右侧，变宽后不挪就会伸出屏幕）。"""
        try:
            import ctypes
            sw = ctypes.windll.user32.GetSystemMetrics(0)
        except Exception:
            sw = 1920
        try:
            self._win.resize(w, h)
        except Exception:
            pass
        try:
            self._win.move(sw - w - 20, 60)
        except Exception:
            pass
        try:
            self._win.evaluate_js(
                "document.body.classList.remove('mini','work');"
                + ("document.body.classList.add('%s');" % cls if cls else ""))
        except Exception:
            pass

    def minimize(self):
        """三级：缩成一条。"""
        self._place(300, 100, 'mini')

    def restore(self):
        """二级：看板。"""
        self._place(300, 620, '')

    def workbench(self):
        """一级：工作台，加宽成两列。"""
        self._place(560, 780, 'work')

    # 拖拽：WebView2 不认 -webkit-app-region，只能 JS 算偏移再让 Python 挪窗
    def pos(self):
        try:
            return [int(self._win.x), int(self._win.y)]
        except Exception:
            return [0, 0]

    def begin_drag(self):
        """开始拖窗：JS 只通知一次，之后全由这里轮询鼠标搬窗口。

        为什么不在 JS 里跟着 mousemove 调 move_to —— 那是跨进程同步调用，
        鼠标一动就把 WebView 的 UI 线程堵住，表现就是光标变沙漏、整窗点不动。
        这里用 SetWindowPos 直接搬 hwnd，不经过 WinForms，不阻塞界面。
        """
        if getattr(self, '_dragging', False):
            return {'ok': True}
        import threading
        self._dragging = True
        threading.Thread(target=self._drag_loop, daemon=True).start()
        return {'ok': True}

    def _drag_loop(self):
        try:
            import ctypes
            import ctypes.wintypes as wt
            u = ctypes.windll.user32
            hwnd = u.FindWindowW(None, TITLE)
            if not hwnd:
                return
            pt = wt.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            ax, ay = pt.x, pt.y
            r = wt.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            wx, wy = r.left, r.top
            SWP = 0x0001 | 0x0004 | 0x0010     # NOSIZE | NOZORDER | NOACTIVATE
            while u.GetAsyncKeyState(0x01) & 0x8000:
                u.GetCursorPos(ctypes.byref(pt))
                u.SetWindowPos(hwnd, 0, wx + pt.x - ax, wy + pt.y - ay, 0, 0, SWP)
                time.sleep(0.012)
        except Exception:
            pass
        finally:
            self._dragging = False

    def move_to(self, x, y):
        """拖拽落点。必须钳住：拖到屏幕外就再也抓不回来了。"""
        try:
            import ctypes
            u = ctypes.windll.user32
            sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        except Exception:
            sw, sh = 1920, 1080
        try:
            x = int(x)
            y = int(y)
        except (TypeError, ValueError):
            return
        # 至少留 80px 在屏幕内，且顶部别让标题栏钻到屏幕上方
        x = max(-(self._win.width or 300) + 80, min(x, sw - 80))
        y = max(0, min(y, sh - 60))
        try:
            self._win.move(x, y)
        except Exception:
            pass

    def close(self):
        try:
            self._win.destroy()
        except Exception:
            pass

    def open_board(self):
        """页面上的「设置」→ 打开大看板网页（那边才有完整设置）。"""
        import webbrowser
        webbrowser.open('http://127.0.0.1:%d/' % PORT)


def screen_xy(win_w=300):
    """贴着右上角开，跟原来那块 Tk 小部件一个位置。"""
    try:
        import ctypes
        u = ctypes.windll.user32
        return u.GetSystemMetrics(0) - win_w - 20, 60
    except Exception:
        return 100, 100


def apply_icon():
    """把自己画的鱼塞进窗口和任务栏。

    frameless 窗口没有系统标题栏，但任务栏那格仍取窗口图标。
    三个槽都要设（ICON_SMALL / ICON_BIG / ICON_SMALL2），任务栏用的是 SMALL2。
    """
    try:
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, TITLE)
        if not hwnd or not os.path.exists(ICO):
            return False
        LR_LOADFROMFILE, IMAGE_ICON, WM_SETICON = 0x10, 1, 0x80
        for which, size in ((0, 16), (1, 32), (2, 16)):
            h = u.LoadImageW(0, ICO, IMAGE_ICON, size, size, LR_LOADFROMFILE)
            if h:
                # 只能 PostMessage：SendMessage 会等目标窗口线程处理完，
                # 而窗口线程此时正卡在 WebView2 里，两边互等 = 整个界面死掉
                u.PostMessageW(hwnd, WM_SETICON, which, h)
        return True
    except Exception:
        return False


def already_running():
    """双击桌面图标时，别开第二个窗口，把已有的顶到前面。"""
    try:
        u = ctypes.windll.user32
        hwnd = u.FindWindowW(None, TITLE)
        if not hwnd:
            return False
        u.ShowWindow(hwnd, 9)          # SW_RESTORE
        u.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        'Feiyu.LifeBoard.Panel')
    if already_running():
        return 0
    if not ensure_server():
        print('local server did not start', file=sys.stderr)
        return 1
    import webview
    api = Api()
    x, y = screen_xy()
    api._win = webview.create_window(
        TITLE, url_now(),
        width=300, height=620, x=x, y=y,
        # easy_drag 会把整窗当成拖拽面，页面里的按钮全按不动；
        # 拖动交给 CSS 的 -webkit-app-region:drag（.top 那条），这里必须关。
        frameless=True, on_top=True, easy_drag=False,
        resizable=False, background_color='#F4F8FD',
        js_api=api,
    )
    # frameless 是在建窗之后设的，WinForms 会保留带边框时的 ClientSize（实测 284×581）。
    # 但别在 events.shown 里 resize：pywebview 会在同一轮消息里再派发事件，
    # 窗口卡死在 UI 线程（实测 Responding=False、鼠标变沙漏）。启动后在后台线程补一次。
    def _fix_size():
        time.sleep(1.0)
        try:
            if api._win:
                api._win.resize(300, 620)
        except Exception:
            pass

    def _late_icon():
        # events.loaded 有时比窗口句柄就绪早，等两秒再设一次更稳。
        # 注意：SendMessageW 是同步的，WebView2 的窗口线程会跟它互等死锁
        # （实测进程 Responding=False，界面卡死），所以只发异步消息。
        for _ in range(3):
            time.sleep(1.2)
            if apply_icon():
                return

    import threading
    if os.environ.get('PANEL_NO_ICON') != '1':
        threading.Thread(target=_late_icon, daemon=True).start()
    threading.Thread(target=_fix_size, daemon=True).start()
    # private_mode 默认 True = 每次建临时 profile（实测在系统临时目录的 EBWebView 子目录），
    # localStorage（板块显隐/顺序、番茄计数）重启就清空。必须落盘，否则「设置」等于没做。
    webview.start(private_mode=False,
                  storage_path=os.path.join(BASE, '.webview'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
