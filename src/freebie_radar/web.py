"""Local web dashboard + JSON API (stdlib http.server, zero dependencies).

Radar Live dashboard: today tasks first, pure mode, live timeline.
Backend: validated params, error JSON, cache headers, request logging,
threaded server with a lock around event-file reads (concurrency-safe).
Red lines unchanged: discovery/checklists only, claiming and check-in
happen by the user on the official page; no auto-login.
"""
from __future__ import annotations

import json
import logging
import threading
from collections import Counter
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .core import (
    VALID_BINDINGS, build_plan, expiring_offers, filter_offers, pure_offers,
    ranked_offers, read_events, search_offers, today_tasks,
)

log = logging.getLogger("freebie_radar.web")
_BINDING_LABELS = {"email": "邮箱", "phone": "手机", "real-name": "实名",
                   "bank-card": "银行卡", "github": "GitHub", "google": "Google",
                   "student": "学生身份"}
_CATEGORIES = None  # derived per offers list


def _parse_bindings(raw: str):
    vals = {x.strip() for x in raw.split(",") if x.strip()}
    bad = vals - VALID_BINDINGS
    if bad:
        raise ValueError(f"未知绑定条件: {', '.join(sorted(bad))}（可选: {', '.join(sorted(VALID_BINDINGS))}）")
    return vals or None


def _bool(raw, name):
    if raw in (None, "", "0") or (isinstance(raw, str) and raw.lower() == "false"):
        return False
    if raw == "1" or (isinstance(raw, str) and raw.lower() == "true"):
        return True
    raise ValueError(f"{name} 只能是 1/0/true/false")


def _int_range(raw, name, lo, hi, default):
    try:
        val = int(raw) if raw not in (None, "") else default
    except (TypeError, ValueError):
        raise ValueError(f"{name} 必须是整数")
    if not lo <= val <= hi:
        raise ValueError(f"{name} 需在 {lo}-{hi} 之间")
    return val


def handle_api(path: str, query: dict, offers, events=None, today=None):
    """Pure API logic for tests. Returns (status, payload dict)."""
    today = today or date.today()
    q = {k: v[0] for k, v in query.items()}
    try:
        if path == "/api/offers":
            category = q.get("category") or None
            if category and category not in {o["category"] for o in offers}:
                raise ValueError(f"未知类别: {category}")
            status = q.get("status") or None
            if status and status not in ("verified", "conditional", "unverified"):
                raise ValueError(f"未知状态: {status}")
            if len(q.get("q", "")) > 100:
                raise ValueError("搜索词太长（≤100 字）")
            rows = filter_offers(offers, category=category,
                                 no_card=_bool(q.get("no_card"), "no_card"),
                                 status=status,
                                 has_bindings=_parse_bindings(q.get("has", "")))
            if _bool(q.get("pure"), "pure"):
                ids = {o["id"] for o in pure_offers(offers, today)}
                rows = [o for o in rows if o["id"] in ids]
            if q.get("q"):
                ids = {o["id"] for o in search_offers(offers, q["q"])}
                rows = [o for o in rows if o["id"] in ids]
            rows = ranked_offers(rows, has_bindings=_parse_bindings(q.get("has", "")), today=today)
            return 200, {"count": len(rows), "offers": rows}
        if path == "/api/plan":
            has = _parse_bindings(q.get("has", ""))
            owned = {x.strip() for x in q.get("owned", "").split(",") if x.strip()}
            unknown = owned - {o["id"] for o in offers}
            if unknown:
                raise ValueError(f"未知 offer id: {', '.join(sorted(unknown))}")
            plan = build_plan(offers, has_card=_bool(q.get("has_card"), "has_card"),
                              owned=owned, has_bindings=has,
                              pure=_bool(q.get("pure"), "pure"))
            return 200, {"plan_markdown": plan}
        if path == "/api/expiring":
            within = _int_range(q.get("within"), "within", 0, 3650, 30)
            rows = expiring_offers(offers, within_days=within, today=today)
            return 200, {"count": len(rows), "offers": rows}
        if path == "/api/today":
            within = _int_range(q.get("within"), "within", 0, 365, 7)
            t = today_tasks(offers, today=today, within_days=within)
            return 200, {"date": t["date"],
                         "checkin": t["checkin"], "periodic": t["periodic"],
                         "expiring": t["expiring"], "grabs": t["grabs"],
                         "vault_due": t["vault_due"]}
        if path == "/api/stats":
            soon = [o for o in expiring_offers(offers, 30, today) if o["days_left"] >= 0]
            return 200, {
                "total": len(offers),
                "no_card": sum(1 for o in offers if o["card_requirement"] == "none"),
                "pure": len(pure_offers(offers, today)),
                "verified": sum(1 for o in offers if o["status"] == "verified"),
                "expiring_30d": len(soon),
                "checkin": sum(1 for o in offers if o["keepalive"]["kind"] == "daily-checkin"),
                "grabs": len(today_tasks(offers, today=today)["grabs"]),
                "categories": dict(Counter(o["category"] for o in offers)),
                "card_requirement": dict(Counter(o["card_requirement"] for o in offers)),
                "keepalive": dict(Counter(o["keepalive"]["kind"] for o in offers)),
            }
        if path == "/api/events":
            limit = _int_range(q.get("limit"), "limit", 1, 500, 100)
            by_id = {o["id"]: o["name"] for o in offers}
            rows = [{**e, "name": by_id.get(e.get("id"), e.get("id", "?"))}
                    for e in sorted(events or [], key=lambda e: e.get("date", ""),
                                    reverse=True)]
            return 200, {"count": len(rows), "events": rows[:limit]}
        return 404, {"error": f"未知接口 {path}"}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception:  # never leak stack traces to the client
        log.exception("api error %s", path)
        return 500, {"error": "服务器内部错误，请看本地日志"}


def dashboard_html() -> str:
    bindings = "".join(
        f'<label class="chip"><input type="checkbox" class="bind" value="{k}"> {_BINDING_LABELS[k]}</label>'
        for k in ["email", "phone", "real-name", "bank-card", "github", "google", "student"])
    return """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>📡 Radar Live · FreebieRadar 白嫖雷达</title><style>
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;
background:#070c1a;color:#e8edf7;overflow-x:hidden}
.bg{position:fixed;inset:0;z-index:-1;background:
 radial-gradient(1000px 520px at 85% -10%,#1d3a6e88 0,transparent 60%),
 radial-gradient(700px 420px at -10% 30%,#12352466 0,transparent 55%),#070c1a}
.bg::before{content:"";position:absolute;inset:-40px;
 background-image:linear-gradient(#23325722 1px,transparent 1px),
 linear-gradient(90deg,#23325722 1px,transparent 1px);background-size:44px 44px;
 animation:gridDrift 26s linear infinite}
.bg::after{content:"";position:absolute;inset:0;
 background-image:radial-gradient(2px 2px at 12% 22%,#7be2a8aa 50%,transparent 51%),
 radial-gradient(2px 2px at 78% 14%,#6ea8ffaa 50%,transparent 51%),
 radial-gradient(1.5px 1.5px at 42% 68%,#ffcf7daa 50%,transparent 51%),
 radial-gradient(2px 2px at 90% 58%,#7be2a888 50%,transparent 51%),
 radial-gradient(1.5px 1.5px at 24% 86%,#6ea8ff88 50%,transparent 51%);
 animation:twinkle 5s ease-in-out infinite alternate}
@keyframes gridDrift{to{transform:translate(44px,44px)}}
@keyframes twinkle{from{opacity:.45}to{opacity:1}}
.wrap{max-width:1180px;margin:0 auto;padding:26px 18px 60px}
.hero{display:flex;gap:20px;align-items:center;flex-wrap:wrap}
.radar{position:relative;width:118px;height:118px;flex:0 0 auto;border-radius:50%;
 border:2px solid #2b3d68;background:radial-gradient(circle,#10203f 0 32%,#0b1730 33% 62%,#081226 63%);
 box-shadow:0 0 34px #2f6bff44,inset 0 0 24px #2f6bff33;overflow:hidden}
.radar::before,.radar::after{content:"";position:absolute;inset:18%;border:1px solid #2f6bff55;border-radius:50%}
.radar::after{inset:36%}
.sweep{position:absolute;inset:0;border-radius:50%;
 background:conic-gradient(from 0deg,#7be2a8cc 0deg,#7be2a833 42deg,transparent 90deg);
 animation:sweep 3.6s linear infinite;transform-origin:50% 50%}
.blip{position:absolute;width:8px;height:8px;border-radius:50%;background:#7be2a8;
 box-shadow:0 0 12px #7be2a8;animation:blip 3.6s ease-out infinite}
@keyframes sweep{to{transform:rotate(360deg)}}
@keyframes blip{0%,18%{opacity:0;transform:scale(.4)}26%{opacity:1;transform:scale(1.25)}70%,100%{opacity:.25;transform:scale(1)}}
h1{font-size:32px;margin:0 0 6px;letter-spacing:.5px}
.live{display:inline-block;background:#3d1620;color:#ff9db0;border:1px solid #ff5c7a66;
 border-radius:6px;padding:1px 8px;font-size:13px;vertical-align:middle;animation:pulse 1.8s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.55}}
.sub{color:#93a4c4;margin-bottom:20px;line-height:1.65}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:18px 0}
.stat{background:linear-gradient(145deg,#141d36,#10182c);border:1px solid #233257;border-radius:14px;padding:16px;
 transition:transform .25s,box-shadow .25s}
.stat:hover{transform:translateY(-3px);box-shadow:0 10px 26px #0008,0 0 18px #2f6bff33}
.stat b{font-size:29px;display:block}.stat span{color:#93a4c4;font-size:13px}
.today{background:linear-gradient(145deg,#16264a,#10182c);border:1px solid #2f6bff66;border-radius:16px;
 padding:18px;margin:18px 0;box-shadow:0 0 26px #2f6bff22}
.today h2{margin:0 0 4px}.today .hint{color:#93a4c4;font-size:13px;margin-bottom:12px}
.todayGrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px}
.taskCol{background:#0a1226aa;border:1px solid #233257;border-radius:12px;padding:13px}
.taskCol h3{margin:0 0 9px;font-size:15px}
.task{display:block;padding:8px 10px;margin:7px 0;border:1px solid #2b3d68;border-radius:10px;
 color:#dbe7ff;text-decoration:none;transition:transform .2s,border-color .2s,box-shadow .2s}
.task:hover{transform:translateY(-2px);border-color:#7be2a8;box-shadow:0 6px 18px #0007,0 0 14px #7be2a833}
.task small{display:block;color:#93a4c4;margin-top:2px;line-height:1.5}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:#10182c;border:1px solid #233257;
border-radius:14px;padding:14px;margin:16px 0 12px;position:sticky;top:10px;z-index:5;backdrop-filter:blur(8px)}
input[type=search],select{background:#0a0f1e;color:#e8edf7;border:1px solid #2b3d68;border-radius:9px;padding:10px 12px}
input[type=search]:focus,select:focus{outline:2px solid #2f6bff;outline-offset:1px}
kbd{background:#1a2748;border:1px solid #2b3d68;border-bottom-width:2px;border-radius:5px;padding:0 6px;font-size:12px}
.chip{border:1px solid #2b3d68;border-radius:999px;padding:7px 12px;cursor:pointer;font-size:13px;transition:all .2s}
.chip:has(input:checked){background:#123524;border-color:#7be2a8;color:#b9f4d2}
.chip.pure:has(input:checked){background:#3d2c10;border-color:#ffcf7d;color:#ffe3ae}
button{background:#2f6bff;color:#fff;border:0;border-radius:9px;padding:11px 18px;cursor:pointer;font-size:14px;
 transition:transform .2s,background .2s,box-shadow .2s}
button:hover{background:#4a80ff;transform:translateY(-1px);box-shadow:0 8px 20px #2f6bff44}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}
.card{background:linear-gradient(160deg,#121c34,#0e1629);border:1px solid #233257;border-radius:14px;padding:16px;
 opacity:0;transform:translateY(16px) scale(.985);animation:cardIn .55s cubic-bezier(.2,.8,.25,1) forwards;
 transition:border-color .25s,box-shadow .25s}
.card:hover{border-color:#3f5da3;box-shadow:0 14px 30px #0009,0 0 20px #2f6bff2e;transform:translateY(-4px)}
@keyframes cardIn{to{opacity:1;transform:translateY(0) scale(1)}}
.card.soon{border-color:#b7791f;animation:cardIn .55s cubic-bezier(.2,.8,.25,1) forwards,soonPulse 2.2s ease-in-out .6s infinite}
@keyframes soonPulse{0%,100%{box-shadow:0 0 0 1px #b7791f44}50%{box-shadow:0 0 0 3px #b7791f88,0 0 22px #b7791f55}}
.card h3{margin:0 44px 6px 0;font-size:17px}.allow{color:#bcd0f5;margin-bottom:9px;line-height:1.55}
.tag{display:inline-block;font-size:12px;border-radius:6px;padding:2px 8px;margin:2px 4px 2px 0;background:#1a2748;color:#a9bde0}
.tag.good{background:#123524;color:#7be2a8}.tag.warn{background:#3d2c10;color:#ffcf7d}
.tag.bad{background:#3d1620;color:#ff9db0}.tag.info{background:#16264a;color:#9fc2ff}
.score{float:right;font-weight:800;color:#7be2a8;font-size:18px}.score small{display:block;font-size:11px;color:#93a4c4;font-weight:400}
.meta{color:#93a4c4;font-size:13px;margin-top:9px;line-height:1.65;border-top:1px dashed #233257;padding-top:8px}
a{color:#6ea8ff}h2{margin:32px 0 12px}
.timeline{border-left:2px solid #233257;padding-left:18px}
.timeline div{margin:10px 0;color:#c6d3ee;opacity:0;transform:translateX(-14px);
 animation:slideIn .5s ease forwards}
@keyframes slideIn{to{opacity:1;transform:none}}
.timeline small{color:#93a4c4}
pre{white-space:pre-wrap;background:#0a0f1e;border:1px solid #233257;border-radius:12px;padding:14px;max-height:420px;overflow:auto}
.empty,.loading{grid-column:1/-1;text-align:center;color:#93a4c4;padding:44px 16px;border:1px dashed #2b3d68;border-radius:14px}
.spinner{width:34px;height:34px;margin:0 auto 12px;border-radius:50%;border:3px solid #233257;
 border-top-color:#7be2a8;animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media(max-width:640px){h1{font-size:24px}.radar{width:84px;height:84px}.wrap{padding:18px 12px 48px}
 .grid{grid-template-columns:1fr}.bar{top:6px}input[type=search]{flex:1 1 100%}
 .stats{grid-template-columns:repeat(2,1fr)}button{flex:1 1 auto}}
@media(prefers-reduced-motion:reduce){
 *,*::before,*::after{animation-duration:.001s!important;animation-iteration-count:1!important;
 transition-duration:.001s!important;scroll-behavior:auto!important}
 .card,.timeline div{opacity:1;transform:none}.sweep,.bg::before,.bg::after{animation:none}}
</style></head><body><div class="bg" aria-hidden="true"></div><div class="wrap">
<header class="hero"><div class="radar" aria-hidden="true"><div class="sweep"></div>
<span class="blip" style="left:68%;top:26%"></span><span class="blip" style="left:30%;top:62%;animation-delay:1.2s"></span>
<span class="blip" style="left:56%;top:76%;animation-delay:2.3s"></span></div>
<div><h1>📡 Radar Live · 白嫖雷达 <span class="live">● LIVE</span></h1>
<div class="sub">今日雷达：签到、保活、抢额度一页直达——第一次配好，之后每天一下。<br>
发现你能领取的免费权益，追踪每一次福利变化。领取与签到由你本人在官方页面完成。</div></div></header>
<section class="today" aria-label="今日任务"><h2>🎯 今日任务</h2>
<div class="hint">点卡片直达官方页，本人点一下完成签到 / 保活 / 领取；工具不自动登录、不抢购机器人。</div>
<div class="todayGrid" id="today"><div class="loading"><div class="spinner"></div>雷达扫描今日任务中…</div></div></section>
<div class="stats" id="stats"></div>
<div class="bar" role="search">
<input type="search" id="q" placeholder="搜索福利，如 vector / 额度（按 / 聚焦）" size="26" aria-label="搜索福利">
<select id="cat" aria-label="类别"><option value="">全部类别</option></select>
<label class="chip"><input type="checkbox" id="nocard"> 只看免绑卡</label>
<label class="chip pure"><input type="checkbox" id="pure"> ✨ 极致白嫖模式</label>
""" + bindings + """
<button id="planBtn">生成我的领取清单</button>
<span class="meta"><kbd>/</kbd> 搜索 · <kbd>Esc</kbd> 清空</span>
</div>
<div id="count" class="meta" aria-live="polite"></div><div class="grid" id="grid">
<div class="loading"><div class="spinner"></div>扫描福利中…</div></div>
<h2>🧾 我的领取清单</h2><pre id="plan">勾选你已有的绑定条件，点「生成我的领取清单」。开极致白嫖模式只留官方明确免绑卡、无预充值、无已知自动续费/超额扣费、核验未过期条目。</pre>
<h2>📣 实时通报</h2><div class="timeline" id="timeline">加载中…</div>
</div><script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cardTag=o=>o.card_requirement==='none'?'<span class="tag good">免绑卡</span>':
 o.card_requirement==='unknown'?'<span class="tag warn">绑卡未确认</span>':
 '<span class="tag bad">'+esc(o.card_requirement)+'</span>';
const kaLabel={'daily-checkin':'每日签到','weekly-ping':'每周保活','monthly-login':'每月活动',
 'expiry-only':'只看到期','none':'无需保活','unknown':'保活未核实'};
const grabLabel={'limited-time':'限时','limited-quota':'名额有限','first-come-first-served':'先到先得',
 'none':'常规领取','unknown':'抢额度未核实'};
let loadSeq=0;
function countUp(el,target){const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 if(reduced){el.textContent=target;return}
 const t0=performance.now(),dur=750;
 const step=t=>{const k=Math.min(1,(t-t0)/dur);el.textContent=Math.round(target*(1-Math.pow(1-k,3)));
  if(k<1)requestAnimationFrame(step)};requestAnimationFrame(step)}
async function load(){
 const seq=++loadSeq;
 $('grid').innerHTML='<div class="loading"><div class="spinner"></div>扫描福利中…</div>';
 const has=[...document.querySelectorAll('.bind:checked')].map(x=>x.value).join(',');
 const p=new URLSearchParams({q:$('q').value,category:$('cat').value,
   no_card:$('nocard').checked?'1':'',pure:$('pure').checked?'1':'',has});
 try{
  const r=await fetch('/api/offers?'+p);const d=await r.json();
  if(seq!==loadSeq)return;
  if(!r.ok)throw new Error(d.error||r.status);
  $('count').textContent='共 '+d.count+' 条（按资格评分排序）'+($('pure').checked?' · 极致白嫖模式':'');
  $('grid').innerHTML=d.offers.length?d.offers.map((o,i)=>{
   const soon=o.days_left!=null&&o.days_left>=0&&o.days_left<=30;
   return `<article class="card${soon?' soon':''}" style="animation-delay:${Math.min(i,18)*45}ms">
   <span class="score">${o.score}<small>资格分</small></span>
   <h3>${esc(o.name)}</h3><div class="allow">${esc(o.allowance)}</div>
   <span class="tag">${esc(o.category)}</span>${cardTag(o)}
   <span class="tag ${o.status==='verified'?'good':'warn'}">${esc(o.status)}</span>
   <span class="tag info">${kaLabel[o.keepalive.kind]||esc(o.keepalive.kind)}</span>
   ${o.grab.kind!=='none'?`<span class="tag warn">🎯 ${grabLabel[o.grab.kind]||esc(o.grab.kind)}</span>`:''}
   ${o.deadline?`<span class="tag warn">截止 ${esc(o.deadline)}</span>`:''}
   <div class="meta">需绑定: ${esc(o.requires.join(', '))}<br>推荐: ${esc(o.reasons.join('；'))}<br>
   保活: ${esc(o.keepalive.note||kaLabel[o.keepalive.kind])}${o.grab.window?'<br>抢额度: '+esc(o.grab.window):''}<br>
   <a href="${esc(o.url)}" target="_blank" rel="noopener">官方页面 →</a></div></article>`}).join('')
   :'<div class="empty">📭 没有匹配的福利。换个关键词，或取消极致白嫖/绑定筛选试试。</div>';
 }catch(e){if(seq===loadSeq)$('grid').innerHTML='<div class="empty">⚠️ 加载失败：'+esc(e.message)+'。刷新页面重试。</div>'}
}
function taskCol(title,rows,empty){
 return `<div class="taskCol"><h3>${title}</h3>`+(rows.length?rows.map(o=>
  `<a class="task" href="${esc(o.url)}" target="_blank" rel="noopener"><b>${esc(o.name)}</b>
   <small>${esc(o.allowance||'')} ${o.deadline?'· 截止 '+esc(o.deadline):''}
   ${o.grab&&o.grab.window?'· '+esc(o.grab.window):''}</small></a>`).join('')
  :`<div class="meta">${empty}</div>`)+'</div>'}
async function init(){
 try{
  const [s,t,ev]=await Promise.all([
   fetch('/api/stats').then(r=>r.json()),fetch('/api/today').then(r=>r.json()),
   fetch('/api/events').then(r=>r.json())]);
  $('today').innerHTML=
   taskCol('✅ 今日签到',t.checkin,'今日无签到条目')+
   taskCol('🔁 周期保活',t.periodic,'无周期保活条目')+
   taskCol('🎯 抢额度窗口',t.grabs,'当前无抢额度窗口')+
   taskCol('⚠️ 7天内截止',t.expiring,'7天内无截止');
  $('stats').innerHTML=[[s.total,'福利条目'],[s.pure,'极致白嫖'],[s.no_card,'免绑卡'],
   [s.verified,'已核验'],[s.expiring_30d,'30天内截止'],[s.checkin,'每日签到']]
   .map(x=>`<div class="stat"><b data-n="${x[0]}">0</b><span>${x[1]}</span></div>`).join('');
  document.querySelectorAll('.stat b').forEach(el=>countUp(el,+el.dataset.n));
  Object.keys(s.categories).sort().forEach(c=>{const o=document.createElement('option');
   o.value=c;o.textContent=c+' ('+s.categories[c]+')';$('cat').appendChild(o)});
  renderTimeline(ev);
 }catch(e){$('today').innerHTML='<div class="empty">⚠️ 今日任务加载失败：'+esc(e.message)+'</div>'}
 load();
}
function renderTimeline(ev){
  $('timeline').innerHTML=ev.events.length?ev.events.map((e,i)=>
   `<div style="animation-delay:${Math.min(i,14)*60}ms"><small>${esc(e.date)}</small> ${{added:'🆕 新增',removed:'🗑 移除',changed:'🔄 变化'}[e.type]||esc(e.type)}
    <b>${esc(e.name)}</b>${e.fields?'（'+esc(e.fields.join(', '))+'）':''}</div>`).join('')
   :'<div>暂无变化事件。运行 update --events events.jsonl 后这里通报新增/过期/条件变化（每分钟自动刷新）。</div>'}
async function refreshTimeline(){try{renderTimeline(await(await fetch('/api/events')).json())}catch(e){}}
setInterval(refreshTimeline,60000);
let debounce;const reload=()=>{clearTimeout(debounce);debounce=setTimeout(load,180)};
['q','cat','nocard','pure'].forEach(id=>$(id).addEventListener('input',reload));
document.querySelectorAll('.bind').forEach(x=>x.addEventListener('change',load));
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&!/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)){
  e.preventDefault();$('q').focus();$('q').select()}
 if(e.key==='Escape'&&document.activeElement===$('q')){$('q').value='';load();$('q').blur()}});
$('planBtn').onclick=async()=>{
 const has=[...document.querySelectorAll('.bind:checked')].map(x=>x.value).join(',');
 $('plan').textContent='生成中…';
 const hasCard=document.querySelector('.bind[value="bank-card"]').checked?'&has_card=1':'';
 const d=await(await fetch('/api/plan?has='+has+hasCard+($('pure').checked?'&pure=1':''))).json();
 $('plan').textContent=d.plan_markdown||('⚠️ '+d.error);};
init();
</script></body></html>"""


_events_lock = threading.Lock()


_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def make_handler(offers, events_path=None, bind_host="127.0.0.1"):
    class Handler(BaseHTTPRequestHandler):
        server_version = "FreebieRadar/0.2"

        def do_GET(self):
            parsed = urlparse(self.path)
            if bind_host in _LOOPBACK:
                # DNS-rebinding guard: a public site resolving to 127.0.0.1
                # still sends its own Host header.
                host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
                if host and host not in _LOOPBACK:
                    self._send(403, json.dumps({"error": "forbidden host"}).encode(),
                               "application/json; charset=utf-8", cache="no-store")
                    return
            try:
                if parsed.path == "/":
                    self._send(200, dashboard_html().encode(), "text/html; charset=utf-8",
                               cache="no-cache")
                elif parsed.path.startswith("/api/"):
                    events = []
                    if parsed.path == "/api/events" and events_path:
                        with _events_lock:  # may be appended by update runs
                            events = read_events(events_path)
                    status, payload = handle_api(parsed.path, parse_qs(parsed.query),
                                                 offers, events)
                    self._send(status, json.dumps(payload, ensure_ascii=False).encode(),
                               "application/json; charset=utf-8",
                               cache="no-store" if status != 200 else "private, max-age=30")
                elif parsed.path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon", cache="public, max-age=86400")
                else:
                    self._send(404, json.dumps({"error": "not found"}).encode(),
                               "application/json; charset=utf-8", cache="no-store")
            except (BrokenPipeError, ConnectionResetError):
                log.info("client disconnected %s", parsed.path)
            except Exception:
                log.exception("request failed %s", parsed.path)
                try:
                    self._send(500, json.dumps({"error": "服务器内部错误"}).encode(),
                               "application/json; charset=utf-8", cache="no-store")
                except Exception:
                    pass

        def _send(self, status, body, ctype, cache="no-store"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; img-src 'self' data:; "
                             "frame-ancestors 'none'")
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, fmt, *args):
            log.info("%s - %s", self.address_string(), fmt % args)

    return Handler


def serve(offers, host="127.0.0.1", port=8765, events_path=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer((host, port),
                                 make_handler(offers, events_path, bind_host=host))
    server.daemon_threads = True
    print(f"📡 Radar Live dashboard: http://{host}:{port}  (Ctrl+C 停止)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
