const fs = require('fs');
const path = require('path');
const d = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OUT = process.argv[3];
const total = d.screen_minutes || 1;
const fmt = (m) => (m >= 60 ? `${Math.floor(m / 60)} 小时 ${m % 60} 分` : `${m} 分`);
const maxMin = Math.max(...d.apps.map((a) => a.min));
const rows = d.apps.slice(0, 14).map((a) => {
  const pct = Math.round((a.min / total) * 100);
  const w = Math.max(2, Math.round((a.min / maxMin) * 100));
  return `<div class="row">
    <div class="name">${a.name}</div>
    <div class="track"><div class="bar" style="width:${w}%"></div></div>
    <div class="val">${fmt(a.min)}<span class="pct">${pct}%</span></div>
  </div>`;
}).join('');

const others = d.apps.slice(14).reduce((s, a) => s + a.min, 0);

const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>手机使用 ${d.date}</title>
<style>
  :root { --ink:#1a1a1a; --dim:#8a8a8a; --line:#e8e6e2; --accent:#2f6f4e; --bg:#faf9f7; }
  * { box-sizing:border-box; }
  body { margin:0; padding:28px 20px 40px; background:var(--bg); color:var(--ink);
         font:15px/1.55 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif; }
  .wrap { max-width:620px; margin:0 auto; }
  h1 { font-size:20px; margin:0 0 2px; letter-spacing:.3px; }
  .sub { color:var(--dim); font-size:13px; margin-bottom:22px; }
  .cards { display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin-bottom:26px; }
  .card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px 10px; }
  .card b { display:block; font-size:17px; letter-spacing:.2px; }
  .card span { color:var(--dim); font-size:12px; }
  h2 { font-size:13px; color:var(--dim); font-weight:600; letter-spacing:1px; margin:0 0 12px; }
  .row { display:grid; grid-template-columns:88px 1fr 96px; align-items:center; gap:10px; padding:5px 0; }
  .name { font-size:14px; }
  .track { background:#efedea; border-radius:5px; height:9px; overflow:hidden; }
  .bar { height:100%; background:var(--accent); border-radius:5px; }
  .val { text-align:right; font-size:13px; color:#444; font-variant-numeric:tabular-nums; }
  .pct { color:var(--dim); font-size:11px; margin-left:6px; }
  .foot { margin-top:22px; color:var(--dim); font-size:12px; line-height:1.7; }
  @media (max-width:520px){ .cards{grid-template-columns:repeat(2,1fr)} .row{grid-template-columns:74px 1fr 88px} }
</style></head>
<body><div class="wrap">
  <h1>手机使用 · ${d.date}</h1>
  <div class="sub">统计截至 ${d.generated_at}（当天 00:00 起）</div>
  <div class="cards">
    <div class="card"><b>${fmt(d.screen_minutes)}</b><span>亮屏总时长</span></div>
    <div class="card"><b>${d.unlocks} 次</b><span>解锁次数</span></div>
    <div class="card"><b>${d.first_on || '—'}</b><span>首次亮屏</span></div>
    <div class="card"><b>${d.last_off || '—'}</b><span>最近灭屏</span></div>
  </div>
  <h2>应用用时排序</h2>
  ${rows}
  ${others > 0 ? `<div class="row"><div class="name" style="color:#8a8a8a">其它 ${d.apps.length - 14} 个</div><div></div><div class="val" style="color:#8a8a8a">${fmt(others)}</div></div>` : ''}
  <div class="foot">
    数据来源：手机 <code>dumpsys usagestats</code> 事件流，按前台 Activity 计时（不含后台）。<br>
    已同步到生活看板：<code>生活记录.json</code> 里今日 phone = ${(d.screen_minutes / 60).toFixed(1)} 小时。
  </div>
</div></body></html>`;

fs.writeFileSync(OUT, html, 'utf8');
console.log('已生成 ' + OUT);
