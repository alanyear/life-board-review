// 拉手机使用统计 → 写进生活看板（真实测量，替代截图估读）
// 用法：node pull-usage.cjs [--dry]
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const net = require('net');

const ADB = process.env.ADB_PATH || 'adb';
const BOARD = path.resolve(__dirname, '..');
const DETAIL_DIR = path.join(BOARD, '手机使用');
const DRY = process.argv.includes('--dry');

const NAMES = {
  'tv.danmaku.bili': '哔哩哔哩', 'com.tencent.mm': '微信', 'com.android.settings': '系统设置',
  'com.dsh.android': 'DSH', 'com.bbk.launcher2': '桌面', 'moe.shizuku.privileged.api': 'Shizuku',
  'com.android.bbksoundrecorder': '录音机', 'com.mmbox.xbrowser': 'X浏览器', 'com.android.camera': '相机',
  'com.hpbr.bosszhipin': 'BOSS直聘', 'com.tencent.wework': '企业微信', 'com.vivo.permissionmanager': '权限管理',
  'com.kugou.android.lite': '酷狗音乐', 'com.taobao.taobao': '淘宝', 'com.ss.android.ugc.aweme': '抖音',
  'com.smile.gifmaker': '快手', 'com.xingin.xhs': '小红书', 'com.eg.android.AlipayGphone': '支付宝',
  'com.jingdong.app.mall': '京东', 'com.sankuai.meituan': '美团', 'com.netease.cloudmusic': '网易云音乐',
  'com.tencent.mobileqq': 'QQ', 'com.android.chrome': 'Chrome', 'com.vivo.systemuiplugin': '系统界面',
  'com.vivo.healthservice': '健康', 'com.android.dialer': '电话', 'com.android.mms': '短信',
};

// 应用分类表：包名 → 娱乐 / 工具 / 学习 / 社交 / 其他（放 应用分类.json，随时可改）
const CATS = (() => {
  try { return JSON.parse(fs.readFileSync(path.join(DETAIL_DIR, '应用分类.json'), 'utf8')); }
  catch { return {}; }
})();
const catOf = (pkg) => (typeof CATS[pkg] === 'string' ? CATS[pkg] : '其他');

/** 把 [{pkg,name,min}] 按分类汇总成 {娱乐圈: 435, 工具: 204, ...} */
function tallyCats(apps) {
  const out = {};
  for (const a of apps) {
    const c = catOf(a.pkg);
    out[c] = (out[c] || 0) + a.min;
  }
  return out;
}

const adb = (args, opts = {}) => spawnSync(ADB, args, { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, ...opts });
const ok = (r) => r.status === 0 && (r.stdout || '').includes('\tdevice');

function connect() {
  const listed = adb(['devices']).stdout || '';
  if (/\tdevice/.test(listed)) return (listed.split(/\r?\n/).find(l => /\tdevice/.test(l)) || '').split('\t')[0];

  // 先试上次连上的地址：换路由器后 IP 会变，但变完就稳定了，省掉每次扫网段
  try {
    const last = fs.readFileSync(path.join(DETAIL_DIR, '.last-ip'), 'utf8').trim();
    if (last) {
      adb(['connect', last]);
      if (ok(adb(['devices']))) return last;
    }
  } catch { /* 还没有缓存，继续往下找 */ }

  // 先问 adb 自己的 mdns：手机开着无线调试就会广播 _adb._tcp
  const mdns = adb(['mdns', 'services']).stdout || '';
  const hit = /(\d+\.\d+\.\d+\.\d+:\d+)\s*$/.exec(mdns.trim().split(/\r?\n/).pop() || '');
  if (hit) {
    adb(['connect', hit[1]]);
    if (ok(adb(['devices']))) return hit[1];
  }

  // 再扫网段：不只认 WLAN 那块网卡（有线、热点都算），跳过 WSL / 代理的虚拟网卡
  const ipsOut = spawnSync('powershell', ['-NoProfile', '-Command',
    "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127\\.|169\\.254\\.|198\\.18\\.|100\\.)' } | Select-Object -ExpandProperty IPAddress)"],
    { encoding: 'utf8' }).stdout || '';
  const prefixes = [...new Set((ipsOut.match(/\d+\.\d+\.\d+\.\d+/g) || []).map((ip) => ip.split('.').slice(0, 3).join('.')))];
  if (!prefixes.length) return null;
  const candidates = [];
  const before = Date.now();
  const { execFileSync } = require('child_process');
  for (const prefix of prefixes) {
    if (Date.now() - before > 30000) break;
    const ips = Array.from({ length: 254 }, (_, i) => `${prefix}.${i + 1}`);
    for (let i = 0; i < ips.length; i += 60) {
      if (Date.now() - before > 30000) break;
      const batch = ips.slice(i, i + 60);
      const js = `const net=require('net');const ips=${JSON.stringify(batch)};const hits=[];` +
        `const scan=h=>new Promise(r=>{const s=net.connect({host:h,port:5555});const d=k=>{s.destroy();if(k)hits.push(h);r()};` +
        `s.setTimeout(300);s.on('connect',()=>d(true));s.on('timeout',()=>d(false));s.on('error',()=>d(false))});` +
        `(async()=>{await Promise.all(ips.map(scan));console.log(hits.join(','))})()`;
      try {
        const out = execFileSync(process.execPath, ['-e', js], { encoding: 'utf8', timeout: 15000 }).trim();
        if (out) { candidates.push(out.split(',')[0]); break; }
      } catch { /* 这一批没结果，继续下一批 */ }
    }
    if (candidates.length) break;
  }
  for (const host of candidates) {
    adb(['connect', `${host}:5555`]);
    if (ok(adb(['devices']))) return `${host}:5555`;
  }
  return null;
}

/**
 * 从屏幕事件反推作息：灭屏后至少 4 小时没碰手机 = 睡了一觉。
 * 返回 [{ date(醒来那天), sleep_at, wake_at, hours }]，同一天取最早那次。
 */
function inferRest(events, { minGapH = 4, maxGapH = 16 } = {}) {
  const ons = [], offs = [];
  for (const e of events) {
    if (e.type === 'SCREEN_INTERACTIVE') ons.push(e.t);
    else if (e.type === 'SCREEN_NON_INTERACTIVE') offs.push(e.t);
  }
  const key = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const hm = (d) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  const seen = new Map();
  for (const off of offs) {
    const on = ons.find((x) => x > off);
    if (!on) continue;
    const gapH = (on - off) / 3600000;
    if (gapH < minGapH || gapH > maxGapH) continue;
    const offH = off.getHours(), onH = on.getHours();
    const evening = offH >= 18 || offH < 6;      // 睡下去的时间得在晚上/凌晨
    const morning = onH >= 4 && onH < 18;        // 醒来在白天（放宽到 18 点，晚起也算）
    if (!evening || !morning) continue;
    const date = key(on);
    if (seen.has(date)) continue;
    seen.set(date, { date, sleep_at: hm(off), wake_at: hm(on), hours: Math.round(gapH * 10) / 10 });
  }
  return [...seen.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
}

function parse(raw) {
  const events = [];
  for (const l of raw.split(/\r?\n/)) {
    const t = l.trim();
    if (!t.startsWith('time="')) continue;
    const m = t.match(/^time="([\d-]+ [\d:]+)" type=(\w+) package=([\w.]+)(?: class=\S+)?(?: instanceId=(\d+))?/);
    if (m) events.push({ t: new Date(m[1].replace(' ', 'T')), type: m[2], pkg: m[3], inst: m[4] || null });
  }
  events.sort((a, b) => a.t - b.t);
  if (!events.length) return null;

  const now = events[events.length - 1].t;
  const day0 = new Date(now); day0.setHours(0, 0, 0, 0);
  const perApp = new Map();
  const active = new Map();
  const add = (p, ms) => { if (ms > 0) perApp.set(p, (perApp.get(p) || 0) + ms); };
  const closeAll = (ts) => { for (const [id, v] of active) { add(v.pkg, ts - v.start); active.delete(id); } };
  let screenOn = false, screenStart = null, screenTotal = 0, unlocks = 0, firstOn = null, lastOff = null;

  for (const e of events) {
    if (e.t < day0) continue;
    if (e.type === 'SCREEN_INTERACTIVE') {
      if (!screenOn) { screenOn = true; screenStart = e.t; unlocks++; if (!firstOn) firstOn = e.t; }
    } else if (e.type === 'SCREEN_NON_INTERACTIVE') {
      if (screenOn) screenTotal += e.t - screenStart;
      screenOn = false; screenStart = null; lastOff = e.t; closeAll(e.t);
    } else if (e.type === 'KEYGUARD_SHOWN') {
      closeAll(e.t);
    } else if (e.type === 'ACTIVITY_RESUMED' || e.type === 'MOVE_TO_FOREGROUND') {
      active.set(e.inst || 'pkg:' + e.pkg, { pkg: e.pkg, start: e.t });
    } else if (e.type === 'ACTIVITY_PAUSED' || e.type === 'ACTIVITY_STOPPED' || e.type === 'MOVE_TO_BACKGROUND') {
      const id = e.inst || 'pkg:' + e.pkg;
      const v = active.get(id);
      if (v) { add(v.pkg, e.t - v.start); active.delete(id); }
    }
  }
  if (screenOn) screenTotal += now - screenStart;
  closeAll(now);

  // 作息反推：只在「灭屏 → 下次亮屏」的长空档上认一次睡眠。
  // 用整份事件流（含零点前的），因为熬夜到半夜的睡点落在次日凌晨。
  const rest = inferRest(events);

  const hhmm = (d) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  const apps = [...perApp.entries()].map(([pkg, ms]) => ({ pkg, name: NAMES[pkg] || pkg, min: Math.round(ms / 60000) }))
    .filter(a => a.min >= 1).sort((a, b) => b.min - a.min);
  return {
    date: `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`,
    generated_at: hhmm(now),
    screen_minutes: Math.round(screenTotal / 60000),
    unlocks, first_on: hhmm(firstOn), last_off: lastOff ? hhmm(lastOff) : null,
    apps,
    rest_days: rest,
  };
}

function main() {
  // --file=<路径>：离线解析已有的 dumpsys 结果（手机暂时连不上时用）
  const fileArg = process.argv.find((a) => a.startsWith('--file='));
  let dev = 'offline';
  let raw;
  if (fileArg) {
    raw = fs.readFileSync(fileArg.slice('--file='.length), 'utf8');
  } else {
    dev = connect();
    if (!dev) { console.error('连不上手机：确认和电脑同一 WiFi、开发者选项里的调试开着。'); process.exit(1); }
    try { fs.mkdirSync(DETAIL_DIR, { recursive: true }); fs.writeFileSync(path.join(DETAIL_DIR, '.last-ip'), dev, 'utf8'); } catch { /* 缓存写不进去不影响本次 */ }
    const r = adb(['-s', dev, 'shell', 'dumpsys usagestats']);
    if (r.status !== 0 || !r.stdout) { console.error('读不到使用统计：' + (r.stderr || '').trim()); process.exit(1); }
    raw = r.stdout;
  }
  const d = parse(raw);
  if (!d) { console.error('使用统计里没有事件。'); process.exit(1); }

  const hours = Math.round((d.screen_minutes / 60) * 10) / 10;
  const top = d.apps.slice(0, 8).reduce((o, a) => (o[a.name] = a.min, o), {});
  const cats = tallyCats(d.apps);
  d.cats = cats;
  console.log(`设备 ${dev}　日期 ${d.date}　亮屏 ${d.screen_minutes} 分（${hours} 小时）　解锁 ${d.unlocks} 次`);
  console.log(`首次亮屏 ${d.first_on}　最近灭屏 ${d.last_off}`);
  console.log('分类：' + Object.entries(cats).map(([k, v]) => `${k} ${v} 分`).join('　'));
  for (const a of d.apps.slice(0, 10)) console.log(`  ${String(a.min).padStart(4)} 分  ${a.name}`);
  if (d.rest_days && d.rest_days.length) {
    console.log('--- 从屏幕事件反推的作息:');
    for (const r of d.rest_days) console.log(`  ${r.date}  睡 ${r.sleep_at} → 起 ${r.wake_at}  (${r.hours}h)`);
  }

  if (DRY) { console.log('\n（--dry：不写文件）'); return; }

  fs.mkdirSync(DETAIL_DIR, { recursive: true });
  fs.writeFileSync(path.join(DETAIL_DIR, `${d.date}.json`), JSON.stringify(d, null, 2), 'utf8');

  const recPath = path.join(BOARD, '生活记录.json');
  const records = JSON.parse(fs.readFileSync(recPath, 'utf8'));
  let rec = records.find(x => x.date === d.date);
  if (!rec) { rec = { date: d.date, sleep_at: null, wake_at: null, out: false, sport: false, read: false, train: null, note: '' }; records.push(rec); }
  rec.phone = hours;
  rec.cats = cats;
  rec.screen_min = d.screen_minutes;
  rec.apps = top;
  rec.phone_src = 'adb';
  rec.unlocks = d.unlocks;
  rec.first_on = d.first_on;
  rec.saved_at = d.generated_at;

  // 作息反推结果填进看板：只补空着的，不动手工填的、也不动对话推出来的
  const restFilled = [];
  for (const r of d.rest_days || []) {
    let row = records.find((x) => x.date === r.date);
    if (!row) {
      row = { date: r.date, sleep_at: null, wake_at: null, out: false, sport: false, read: false, train: null, note: '' };
      records.push(row);
    }
    if (!row.sleep_at) { row.sleep_at = r.sleep_at; restFilled.push(`${r.date} 睡 ${r.sleep_at}`); }
    if (!row.wake_at) { row.wake_at = r.wake_at; restFilled.push(`${r.date} 起 ${r.wake_at}`); }
  }
  if (restFilled.length) console.log('作息反推：' + restFilled.join('　'));

  // 留一份明细，方便以后核对
  try {
    const restPath = path.join(DETAIL_DIR, '每日作息.json');
    let all = {};
    try { all = JSON.parse(fs.readFileSync(restPath, 'utf8')); } catch {}
    for (const r of d.rest_days || []) all[r.date] = r;
    fs.writeFileSync(restPath, JSON.stringify(all, null, 1), 'utf8');
  } catch (err) { console.log('作息明细写不了：' + err.message); }
  fs.writeFileSync(recPath, JSON.stringify(records, null, 1), 'utf8');
  fs.writeFileSync(path.join(BOARD, 'data.js'), 'window.RECORDS = ' + JSON.stringify(records), 'utf8');
  console.log('\n已写入 生活记录.json / data.js / 手机使用\\' + d.date + '.json');
}

main();
