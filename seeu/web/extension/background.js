// SeeU 浏览器助手
// 插件只通过 Chrome 官方「本机消息」跟本机中转程序 com.seeu.bridge 说话(不联网);
// 中转程序再转给 SeeU(seeu/web.py)。只能碰用户在弹窗里点过「允许」的网站(Chrome 自己的可选网站权限)。
// 网站名单跟开关那条路合成一份(本机 ~/.seeu/seeu_web/allow.json,中转程序读写)。
//   要碰一个网站 = Chrome 授权了 且 在 SeeU 名单里。弹窗里允许/移除 → 两边一起改;
//   命令行 `python3 -m seeu disallow 网址` 移出名单 → 插件马上不碰,下次连上顺手收回 Chrome 授权;
//   命令行 allow 只进名单,Chrome 授权还得用户在弹窗里点一次(Chrome 规定只能用户亲手给)。

const HOST = "com.seeu.bridge";
const VERSION = chrome.runtime.getManifest().version;
// 浏览器启动时会读到新的 manifest(版本号是新的),却接着跑缓存里的旧代码 → 代码自己另带一个编号,SeeU 按它判断要不要重新载入。
// 🔴 改版本号时两处一起改(离线测试 chrome_ext_test 盯着)
const CODE = "0.3.7";
let port = null;
let retryMs = 2000;
let badgeTimer = null;
let seeuList = null;      // SeeU 统一名单(网站 = 协议://域名);null = 还不知道(老中转程序不带名单时不查这一层)
let seeuListErr = null;   // 名单文件读不懂时中转程序给的原因;这时一个网站都不碰,报 bad_list
let qidNext = 0;
const listWaiting = {};   // qid -> resolve

// 问中转程序要/改名单(op = get / add / remove),5 秒没回就当没连上。出错带 code(弹窗按它显示中文或英文)
function listCall(op, origin) {
  return new Promise((resolve, reject) => {
    if (!port) return reject(fail("no_host", "没连上本机 SeeU"));
    const qid = ++qidNext;
    const timer = setTimeout(() => { delete listWaiting[qid]; reject(fail("no_reply", "本机 SeeU 5 秒没回话")); }, 5000);
    listWaiting[qid] = r => { clearTimeout(timer); r.error ? reject(fail(r.code || "error", r.error)) : resolve(r.list); };
    port.postMessage({ list: op, origin: origin || "", qid });
  }).then(lst => { seeuList = lst; return lst; });
}

const toOrigin = pat => pat.replace(/\/\*$/, "");
// 火狐:网站权限的写法不认端口号(http://127.0.0.1:8080/* 直接报错)→ 授权按「协议 + 域名」,具体哪个端口由 SeeU 名单管
const FOX = chrome.runtime.getURL("").startsWith("moz-extension:");
const patOf = o => (FOX ? o.replace(/:\d+$/, "") : o) + "/*";

// 连上后对一次账:第一次用新版先把 Chrome 里已授权的网站并进名单(老用户不丢),以后名单里没有的就收回 Chrome 授权。
// 名单文件读不懂时中转程序报错(不再回空名单),走 catch,一个授权都不收
async function syncList() {
  try {
    const granted = ((await chrome.permissions.getAll()).origins || []).filter(o => o !== "<all_urls>");
    const { merged_v1 } = await chrome.storage.local.get("merged_v1");
    if (!merged_v1) {
      for (const o of granted) await listCall("add", toOrigin(o));
      await chrome.storage.local.set({ merged_v1: true });
    }
    const lst = await listCall("get");
    const want = lst.map(patOf), stale = granted.filter(o => !want.includes(o));
    if (stale.length) await chrome.permissions.remove({ origins: stale });
  } catch (_) { /* 没连上就下次再对 */ }
}

// Chrome 自己的扩展设置页里移除网站 → 名单也跟着移除(弹窗里的改动另外显式同步)
chrome.permissions.onRemoved.addListener(p => {
  for (const o of (p.origins || [])) if (o !== "<all_urls>")
    for (const x of FOX && seeuList ? seeuList.filter(x => patOf(x) === o) : [toOrigin(o)]) listCall("remove", x).catch(() => {});
});
// 火狐弹「要不要允许」的框时,SeeU 的弹窗可能先被收掉,弹窗里「允许完再加进名单」那一步就不跑了 → 后台接着加。
// 只加弹窗刚报过的那一个网站(两分钟内),不是谁授权了都往名单里加
let pending = null;
chrome.permissions.onAdded.addListener(p => {
  const w = pending;
  if (!w || Date.now() - w.t > 120000 || !(p.origins || []).includes(patOf(w.origin))) return;
  pending = null;
  listCall("add", w.origin).catch(() => {});
});

function setStatus(s) {
  chrome.storage.session.set({ status: s, statusAt: Date.now() }).catch(() => {});
}

function connect() {
  if (port) return;
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (e) {
    port = null;
    setStatus("没连上本机程序:" + e.message);
    setTimeout(connect, retryMs);
    return;
  }
  setStatus("已连上");
  port.onMessage.addListener(onRequest);
  port.onDisconnect.addListener(p => {
    const err = chrome.runtime.lastError ? chrome.runtime.lastError.message : (p && p.error && p.error.message) || "";
    port = null;
    setStatus("没连上本机程序" + (err ? ":" + err : ""));
    retryMs = Math.min(retryMs * 2, 60000);   // 退避重连,最长 1 分钟一次
    setTimeout(connect, retryMs);
  });
  port.postMessage({ hello: true, version: VERSION, code: CODE });
  retryMs = 2000;
  syncList();
}

chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
chrome.runtime.onMessage.addListener((msg, _s, reply) => {
  if (msg && msg.reconnect) { connect(); reply({ ok: true }); }
  if (msg && msg.pending) pending = { origin: msg.pending, t: Date.now() };
  if (msg && msg.list) {              // 弹窗要/改名单(弹窗连不了本机程序,经这里转)
    listCall(msg.list, msg.origin).then(list => reply({ list }), e => reply({ error: e.message, code: e.code }));
    return true;
  }
});
connect();

function busy() {
  chrome.action.setBadgeBackgroundColor({ color: "#7F77DD" });
  chrome.action.setBadgeText({ text: "●" });
  clearTimeout(badgeTimer);
  badgeTimer = setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2500);
}

async function onRequest(req) {
  if (req && req.qid !== undefined) {   // 名单回包
    const w = listWaiting[req.qid];
    if (w) { delete listWaiting[req.qid]; w(req); }
    return;
  }
  if (!req || req.id === undefined) return;
  if (Array.isArray(req.allow)) { seeuList = req.allow; seeuListErr = req.allow_error || null; }
  busy();
  let out;
  try {
    out = { id: req.id, ok: true, result: await handle(req.cmd, req.args || {}) };
  } catch (e) {
    out = { id: req.id, ok: false, error: String(e && e.message || e), code: (e && e.code) || "error" };
  }
  if (port) port.postMessage(out);
}

function fail(code, msg) {
  const e = new Error(msg);
  e.code = code;
  return e;
}

function originPattern(url) {
  const u = new URL(url);
  if (!/^https?:$/.test(u.protocol)) return null;
  return u.origin + "/*";
}

async function allowed(url) {
  if (!url) return false;
  const pat = originPattern(url);
  if (!pat) return false;
  if (seeuList && !seeuList.includes(toOrigin(pat))) return false;   // 不在 SeeU 统一名单里
  return chrome.permissions.contains({ origins: [patOf(toOrigin(pat))] });
}

async function pickTab(tabId) {
  let tab;
  if (tabId !== undefined && tabId !== null) {
    tab = await chrome.tabs.get(tabId).catch(() => null);
    if (!tab) throw fail("no_tab", "没有这个标签页(可能已关掉)");
  } else {
    [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    if (!tab) throw fail("no_tab", "没有打开的标签页");
  }
  if (seeuListErr) throw fail("bad_list", seeuListErr);
  if (!(await allowed(tab.url)))   // 没允许的网站拿不到网址,也碰不了
    throw fail("not_allowed", "这个网站还没允许 SeeU 操作:在这个网页上点浏览器右上角的 SeeU 图标,选「允许这个网站」" +
      "(用命令加进名单的网站,也要在这里点一次,浏览器才放行)");
  return tab;
}

// fresh = 刚开的标签:火狐先给一张「加载完了」的空白页,过一会儿才去要开的网址 → 空白页不算
async function waitLoaded(tabId, timeoutMs, fresh) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const t = await chrome.tabs.get(tabId).catch(() => null);
    if (!t) throw fail("no_tab", "标签页没了");
    if (t.status === "complete" && !(fresh && t.url === "about:blank")) return t;
    await new Promise(r => setTimeout(r, 250));
  }
  throw fail("timeout", `等了 ${Math.round(timeoutMs / 1000)} 秒页面还没加载完`);
}

// 开着加载时就把「读剪贴板当没授权」装进网页(加载完才装,腾讯表格一露面已经读过了 → 弹权限框)。加载途中网页可能跳转,隔一会儿装一遍
async function guardWhile(tabId, going) {
  while (going()) {
    const t = await chrome.tabs.get(tabId).catch(() => null);
    if (!t) return;
    if (await allowed(t.url).catch(() => false)) await run(t, pageAct, [-1, "awake", null, "replace"], true, true).catch(() => {});
    await new Promise(r => setTimeout(r, 200));
  }
}

async function run(tab, func, args, main, now) {
  // main = 在网页自己的环境里跑(默认是隔离环境:换掉的函数网页自己看不到);now = 不等网页加载完
  const [r] = await chrome.scripting.executeScript(Object.assign({ target: { tabId: tab.id }, func, args }, main ? { world: "MAIN" } : {}, now ? { injectImmediately: true } : {}));
  if (!r) throw fail("script", "页面里的程序没跑起来");
  if (r.error) throw fail("script", "页面里的程序出错:" + String(r.error.message || r.error).slice(0, 200));      // 火狐:出错不抛,放在结果里
  if (r.result && r.result.__err) throw fail(r.result.code || "page", r.result.__err);
  return r.result;
}

const soon = (p, ms, v) => Promise.race([p, new Promise(r => setTimeout(() => r(v), ms))]);
const STUCK_MS = 10000, LATE_MS = 25000;
// 网页卡着(弹了提示框在等人点)时什么都跑不了 → 先问一声,不应就明说没做。原来一直等着,框一点掉就把过时的那一下补做上。
//   不等加载完(慢网页正常也要等)
async function alive(t) {
  if (await soon(run(t, () => 1, [], true, true).catch(() => {}), STUCK_MS, "stuck") === "stuck")
    throw fail("page_stuck", `没做:网页 ${STUCK_MS / 1000} 秒没反应(可能弹了提示框在等人点,也可能卡住了)`);
}
const FIREFOX = /Firefox\//.test(navigator.userAgent);

async function handle(cmd, a) {
  switch (cmd) {
    case "ping":
      return { version: VERSION, code: CODE };
    case "reload":                      // 改了插件代码后让 SeeU 自己重载(开发者模式加载的插件不会自动更新)
      setTimeout(() => chrome.runtime.reload(), 200);
      return { reloading: true };
    case "allowed": {                   // 名单里且 Chrome 也授权了的(真正能碰的)
      const p = await chrome.permissions.getAll();
      return (p.origins || []).filter(o => o !== "<all_urls>" && (!seeuList || seeuList.some(x => patOf(x) === o)));
    }
    case "tabs": {
      const all = await chrome.tabs.query({});
      const out = [];
      for (const t of all) {
        if (await allowed(t.url))
          out.push({ id: t.id, title: t.title, url: t.url, active: t.active, windowId: t.windowId, status: t.status });
      }
      return { tabs: out, hidden: all.length - out.length };   // hidden = 没允许的网站,不告诉 SeeU 是什么
    }
    case "open": {
      if (!/^https?:\/\//.test(a.url || "")) throw fail("bad_url", "只开 http/https 网址");
      const mk = { url: a.url, active: !!a.active };
      // 给了窗口就开在那个窗口(不给 = 用户最近用的那个窗口,可能不是原来那页所在的);窗口没了照旧
      const t = a.window ? await chrome.tabs.create(Object.assign({ windowId: a.window }, mk)).catch(() => chrome.tabs.create(mk)) : await chrome.tabs.create(mk);
      let loading = true;
      guardWhile(t.id, () => loading).catch(() => {});
      const done = await waitLoaded(t.id, (a.timeout || 20) * 1000, true).catch(e => ({ err: e.message }));
      loading = false;
      return { id: t.id, allowed: await allowed(a.url), loaded: !done.err, note: done.err || "" };
    }
    case "activate": {
      const t = await pickTab(a.tab);
      await Promise.race([run(t, pageAct, [-1, "awake", null, "replace"], true, true).catch(() => {}), new Promise(r => setTimeout(r, 1000))]);      // 那一页卡住时不干等。一露面网页就可能去读剪贴板,先装好
      await chrome.tabs.update(t.id, { active: true });
      return { id: t.id };
    }
    case "close": {
      const t = await pickTab(a.tab);
      // 网页有没保存的内容时,关标签会弹「离开此网站?」留在用户屏幕上,之后问浏览器的命令全卡住 → 先问网页,有就不关
      //   火狐里插件关标签不弹框、直接关 → 问不出来(网页卡着)就不关;别家问不出来照旧关,浏览器自己会弹框拦
      const un = await soon(run(t, pageUnsaved, [], true, true).catch(() => null), 1500, null);
      if (!un && FIREFOX)
        throw fail("unsaved", "没关:网页没回话(可能卡住了,或弹了提示框在等人点),问不出有没有没保存的内容。留着没动,告诉用户,由用户自己决定关不关");
      if (un && un.unsaved)
        throw fail("unsaved", "没关:这个网页说还有没保存的内容,关掉可能会丢。留着没动,告诉用户,由用户自己决定关不关");
      // 上面没问出来(嵌入页里的、网页卡着)、框还是弹了:不干等,说清
      if (await soon(chrome.tabs.remove(t.id).then(() => true), 4000, false) !== true && await soon(chrome.tabs.get(t.id).then(() => true, () => false), 1000, true))
        throw fail("unsaved", "没关成:浏览器多半弹了「离开此网站?」的框在等回答(可能有没保存的内容)。告诉用户,由用户在框里选");
      return Object.assign({ id: t.id }, FIREFOX && un.blind ? { note: "关了。页面里还嵌着别的网站的小网页,那里面有没有没保存的内容问不了" } : {});
    }
    case "wait": {
      const t = await pickTab(a.tab);
      await waitLoaded(t.id, (a.timeout || 20) * 1000);
      return { id: t.id };
    }
    case "snapshot": {
      const t = await pickTab(a.tab);
      await run(t, pageAct, [-1, "awake", null, "replace"], true).catch(() => {});      // 动画帧要在网页自己的环境里接
      const r = await run(t, pageSnapshot, [a.max || 400, a.text_max || 20000]);
      r.tab = { id: t.id, title: t.title, url: t.url, active: t.active };
      return r;
    }
    case "act": {
      const t = await pickTab(a.tab);
      const own = /^(copy_start|copy_get|copy_end|awake|pop_arm|pop_get|grid_paste|grid_back|grid_at|grid_put|grid_key|img_\w+)$/.test(a.action || "");      // 读画布正文要接住网页自己的复制命令,不然可能写进用户的剪贴板
      const t0 = Date.now();
      const does = !own || /^(grid_paste|grid_put|grid_key|img_paste|pop_arm)$/.test(a.action);
      if (does) await alive(t);
      // 等它加载完再做。SeeU 那头最多等 30 秒:到 25 秒还没好就不做了,别等那头走了再补做
      if (does && await soon(run(t, own ? () => 1 : pageAct, own ? [] : [-1, "awake", null, "replace"], true).catch(() => {}), LATE_MS - (Date.now() - t0), "stuck") === "stuck")
        throw fail("page_stuck", `没做:网页 ${LATE_MS / 1000} 秒没反应(可能弹了提示框在等人点,也可能卡住了)`);
      return await run(t, pageAct, [a.i, a.action, a.value === undefined ? null : a.value, a.mode || "replace"], own);
    }
    case "read": {
      const t = await pickTab(a.tab);
      await alive(t);
      return await run(t, pageRead, [a.max || 50000]);
    }
    default:
      throw fail("bad_cmd", "不认识的命令:" + cmd);
  }
}

// ---------------- 下面两个函数会被注入网页里跑(要自带一切,不能引用外面的变量) ----------------

// 现在关掉这一页,网页会不会拦(跟浏览器关之前问它的是同一个事件;自己派的不会弹框)
// 同一个网站的嵌入页也一起问:火狐里插件关标签不弹框、直接关,嵌入页里没保存的就丢了
function pageUnsaved() {
  let blind = 0;
  const ask = (w, deep) => {
    try {
      const e = w.document.createEvent("BeforeUnloadEvent");
      e.initEvent("beforeunload", false, true);
      w.dispatchEvent(e);
      if (e.defaultPrevented || !!e.returnValue) return true;
      for (let i = 0; deep < 4 && i < w.frames.length && i < 30; i++) if (ask(w.frames[i], deep + 1)) return true;
    } catch (x) { blind++; }      // 别的网站的嵌入页:问不了
    return false;
  };
  return { unsaved: ask(window, 0), blind };
}

function pageSnapshot(max, textMax) {
  // 浏览器藏着 / 标签在后台时动画帧一下都不跑,网页编辑器的活常做一半(飞书多维表格连着写三格丢两格、画布不画)。
  //   SeeU 在这一页动手时把动画帧换成定时器;只在页面藏着、且最近 60 秒 SeeU 动过时生效,过了或页面露出来就还是浏览器自己的
  const awake = () => { try {
    // SeeU 的隐形浏览器自称「看得见」,可没有显卡的机器上画布页 2 秒才出一两帧(Ubuntu 虚拟机,真飞书:格子录不进去、全挤进一格)→ 也用定时器顶
    const blind = () => document.visibilityState === "hidden" || /HeadlessChrome/.test(navigator.userAgent);
    if (!blind()) return;
    window.__seeuRafUntil = Date.now() + 60000;
    if (window.__seeuRafWake) { window.__seeuRafWake(); return; }
    const N = window.requestAnimationFrame.bind(window), C = window.cancelAnimationFrame.bind(window), M = new Map();
    let id = 1e9;
    const soon = (k, e) => { e.t = setTimeout(() => { if (M.get(k) !== e) return; M.delete(k); e.cb(performance.now()); }, 16); };
    window.requestAnimationFrame = cb => {
      const k = ++id, e = { cb };
      M.set(k, e);
      if (!blind() || Date.now() > window.__seeuRafUntil)
        e.n = N(ts => { if (M.get(k) !== e) return; M.delete(k); cb(ts); });
      else soon(k, e);
      return k;
    };
    window.cancelAnimationFrame = k => { const e = M.get(k); if (!e) return C(k); M.delete(k); if (e.t) clearTimeout(e.t); if (e.n !== undefined) C(e.n); };
    // SeeU 歇了一阵再来:这期间排给浏览器的帧藏着时永远不回调,网页「排过了就不再排」→ 从此不重画。改用定时器补跑
    // Chrome 里看不见的网页,「空闲时再做」一次都不跑(编辑器常拿它来存、来算)→ 同样换成定时器,只在藏着、SeeU 动过的 60 秒内
    if (window.requestIdleCallback) {
      const I = window.requestIdleCallback.bind(window), X = window.cancelIdleCallback.bind(window), Q = new Map();
      window.requestIdleCallback = (cb, o) => {
        if (!blind() || Date.now() > window.__seeuRafUntil) return I(cb, o);
        const k = ++id; Q.set(k, setTimeout(() => { Q.delete(k); cb({ didTimeout: false, timeRemaining: () => 10 }); }, 30)); return k; };
      window.cancelIdleCallback = k => { if (Q.has(k)) { clearTimeout(Q.get(k)); Q.delete(k); } else X(k); };
    }
    window.__seeuRafWake = () => { for (const [k, e] of M) if (e.n !== undefined) { C(e.n); e.n = undefined; soon(k, e); } };
  } catch (e) {} };
  awake();
  const SEL = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=checkbox],[role=radio],' +
    '[role=tab],[role=menuitem],[role=switch],[role=option],[role=combobox],[role=textbox],[contenteditable=""],' +
    '[contenteditable=true],[tabindex]:not([tabindex="-1"])' +
    (location.hostname === "docs.qq.com" ? ",.chart-type-selector-option-icon" : "");      // 腾讯表格「图表」面板的缩略图:没有手型、没有名字,原来整排漏掉
  const vw = innerWidth, vh = innerHeight;
  const seen = new Set();
  const els = [];
  const items = [];
  const clean = s => (s || "").replace(/\s+/g, " ").trim();
  // 没有字的图标按钮退用 textContent 时,去掉里面的样式 / 程序代码(WPS 的图标里塞着 <style>,名字成了一串代码)
  const plain = el => {
    if (!el.querySelector("style,script")) return el.textContent;
    const c = el.cloneNode(true);
    c.querySelectorAll("style,script").forEach(n => n.remove());
    return c.textContent;
  };
  // Chrome 里 svg 自带的 <style> 会算进 innerText(Safari 不会)→ 从显示的字里去掉;去完没字就当没有字
  const shown = el => {
    let t = el.innerText || "";
    if (t) for (const n of el.querySelectorAll("svg style,svg script")) { const s = n.textContent.trim(); if (s) t = t.split(s).join(" "); }
    return t.trim() ? t : "";
  };
  // 有的网站把长文件名的后半截倒着存、再用样式(rtl + bidi-override)倒着显示,屏幕上是正的、读出来是反的
  //   (WPS 文件列表「SeeU表格 xslx.321cba」)→ 照屏幕上看到的顺序翻回来,接在前半截后面(中间那个空格是排版产生的)
  const unflip = (el, t) => { try {
    if (!t || t.length > 300 || el.getElementsByTagName("*").length > 60) return t;
    if (/[\u0590-\u08ff\ufb1d-\ufefc]/.test(t)) return t;      // 真的希伯来文 / 阿拉伯文本来就这样写,不翻
    for (const n of [el, ...el.getElementsByTagName("*")]) {
      if (n.children.length || !n.textContent.trim()) continue;
      const cs = (n.ownerDocument.defaultView || window).getComputedStyle(n);
      if (cs.direction !== "rtl" || !/bidi-override|isolate-override/.test(cs.unicodeBidi)) continue;
      const raw = n.textContent.trim(), at = t.indexOf(raw);
      if (at >= 0) t = t.slice(0, at).replace(/\n$/, "") + [...raw].reverse().join("") + t.slice(at + raw.length);
    }
    return t;
  } catch (e) { return t; } };
  // 浏览器藏着时动画帧不跑,刚弹出来的框停在淡入的第一帧(透明度 0),其实已经打开了 → 不当成看不见。
  //   只认「页面藏着 + 正处在进场动画里」(Vue / React 过渡的 enter / appear 类名,或有动画在跑),别的透明照旧不收
  const hid = new Set();               // 看不见、没收的控件 / 容器:里面的东西也不收
  const gone = (el, cs) => {
    if (cs.visibility === "hidden" || cs.display === "none") return true;
    if (+cs.opacity !== 0) return false;
    if (document.visibilityState !== "hidden") return true;
    if (/(^|[\s_-])(enter|appear)(-(from|active|start|prepare))?(\s|$)/.test(String(el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className || ""))) return false;
    try { return !el.getAnimations().some(a => a.playState === "running"); } catch (e) { return true; }
  };
  // 没有字、也没有说明的图标按钮,用图标自带的英文名(data-name、或 xxx-icon-名字 这类类名),写成「图标 undo」。
  //   语雀的工具栏三十来个按钮原来全是空名字,AI 分不出哪个是哪个
  const iconOf = el => { try {
    for (const n of [el, ...[...el.getElementsByTagName("*")].slice(0, 12)]) {
      let v = n.getAttribute("data-name") || n.getAttribute("data-icon") || "";
      if (!v) {
        const c = String(n.className && n.className.baseVal !== undefined ? n.className.baseVal : n.className || "");
        const m = /(?:^|\s)(?:[a-z]+-)?(?:icon|anticon)-(?:\d+_)?(?!svg\b|pro\b|btn\b|button\b|wrap|only\b|left\b|right\b|top\b|bottom\b|white\b|black\b|container\b|inner\b|size|regular\b|small\b|large\b)([a-z][a-z_-]{2,30}\d{0,2})(?=\s|$)/i.exec(c) || /(?:^|\s)([a-z]{3,}(?:_[a-z0-9]+)*)_icon(?=\s|$)/.exec(c);
        v = m ? m[1] : "";
        if (!v && n.tagName.toLowerCase() === "svg" && /(^|\.)notion\.(so|com)$/.test(location.hostname)) v = c.split(" ")[0];      // Notion:图标名是 svg 的第一个类名(textBold)
      }
      if (/^[A-Za-z][\w-]{1,30}$/.test(v)) return "图标 " + v.replace(/^t-/, "");
    }
  } catch (e) {}
  return ""; };
  // 空的可编辑区自带的灰色提示语(「输入评论」这类),写在属性里、或用样式画出来的。飞书表格的评论框和公式栏都没名字,靠它分
  const bare = t => String(t || "").replace(/[\u200b\u200c\u200d\u2060\ufeff\s]/g, "");      // 只有零宽字符的框(飞书评论框)也是空的
  const phOf = el => { try {
    for (const n of [el, ...[...el.getElementsByTagName("*")].slice(0, 6)]) {
      let t = n.getAttribute("data-placeholder") || n.getAttribute("aria-placeholder") || "";
      for (const k of t ? [] : ["::before", "::after"]) { const m = /^"((?:[^"\\]|\\.)*)"$/.exec(getComputedStyle(n, k).content || ""); if (m && /[\p{L}]/u.test(m[1])) { t = m[1]; break; } }
      if (clean(t)) return clean(t).slice(0, 40);
    }
  } catch (e) {}
  return ""; };
  const labelOf = el => labelOf0(el) || (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable ? "" : iconOf(el));
  const labelOf0 = el => {
    const al = el.getAttribute("aria-label");
    if (al) return clean(al);
    const by = el.getAttribute("aria-labelledby");
    if (by) {
      const t = by.split(/\s+/).map(id => el.ownerDocument.getElementById(id)).filter(Boolean).map(n => n.innerText).join(" ");
      if (clean(t)) return clean(t);
    }
    if (el.labels && el.labels.length) {
      // 标签包着控件时(<label>城市 <select>…</select></label>),去掉控件自己的字(下拉选项等)只留标签文字
      const t = [...el.labels].map(l => {
        const c = l.cloneNode(true);
        c.querySelectorAll("input,select,textarea,button,style,script").forEach(n => n.remove());
        return c.textContent;
      }).join(" ");
      if (clean(t)) return clean(t);
    }
    if (el.tagName === "INPUT" && /^(button|submit|reset)$/.test(el.type)) return clean(el.value);
    if (el.tagName === "IMG") return clean(el.alt);
    const t = clean(unflip(el, shown(el) || plain(el)));
    if (t) return t.slice(0, 80);
    return clean(el.getAttribute("placeholder") || el.getAttribute("title") || el.getAttribute("alt") ||
      (el.querySelector("img[alt]") || {}).alt || "");
  };
  // 不碰的框:返回种类,不是返回 ""。🔴 跟 seeu/ax.py 的 SECRET_WORDS 同一套词,改一边要改另一边;
  // 本函数被注入网页跑,不能引用外面的变量,pageSnapshot / pageAct 各抄一份
  const secretKind = el => {
    if (el.tagName !== "INPUT") return "";
    const ac = (el.getAttribute("autocomplete") || "").toLowerCase();
    if (/(^|\s)cc-/.test(ac)) return "银行卡框";
    if (/new-password/.test(ac)) return "新密码框";
    if (/one-time-code/.test(ac)) return "验证码框";
    if (/^(button|submit|reset|checkbox|radio|hidden|file|image|range|color|search)$/.test(el.type)) return "";
    const t = [el.getAttribute("aria-label"), el.getAttribute("placeholder"), el.name, el.id, el.title,
      ...[...(el.labels || [])].map(l => l.textContent)].filter(Boolean).join(" ");
    if (/新密码|确认密码|重复密码|再次输入密码|new[ _-]?pass(word)?|confirm[ _-]?pass(word)?|re-?type[ _-]?pass(word)?|repeat[ _-]?pass(word)?/i.test(t))
      return "新密码框";
    if (/验证码|校验码|动态码|动态密码|短信码|一次性密码|captcha|verif(y|ication)[ _-]?code|sms[ _-]?code|one[ _-]?time[ _-]?(code|pass)|security[ _-]?code|auth(entication)?[ _-]?code|\b2fa\b|two[ _-]?factor|vcode|checkcode/i.test(t)
        || /(^|[^A-Za-z])otp(?![a-z])|Otp(?![a-z])|(^|[^A-Z])OTP(?![A-Z])/.test(t))
      return "验证码框";
    // 安全对齐:银行卡框按词认(原来只认 autocomplete="cc-…");同 seeu/ax.py SECRET_WORDS
    if (/银行卡号?|信用卡号?|储蓄卡号?|借记卡号?|持卡人|安全码|card[ _-]?(number|num|no)\b|credit[ _-]?card|debit[ _-]?card|cc[ _-]?(num|number)\b|\bcvv2?\b|\bcvc2?\b|\bcsc\b|card[ _-]?(expir|security)/i.test(t))
      return "银行卡框";
    if (el.type === "password" || /current-password/.test(ac) || /密码|口令|pass(word|code|phrase)|\bpin[ _-]?(code|码)|pin码/i.test(t)
        || /(^|[^A-Za-z])pwd(?![a-z])|Pwd(?![a-z])|(^|[^A-Z])PWD(?![A-Z])/.test(t)) return "密码框";
    return "";
  };
  // 组件库的勾选框 / 单选框(Ant Design 这类)真 input 透明,看得见的是外层 label → 用外层代表它(点外层 = 点它)
  // 没有 label 包着时退用父元素,但父元素里只许有它这一个勾选 / 单选框(几个共用一个父元素时代表不了)
  const hostOf = (el, r, cs) => {
    if (!(el.tagName === "INPUT" && /^(checkbox|radio)$/.test(el.type) && (+cs.opacity === 0 || r.width < 1 || r.height < 1))) return null;
    const lab = el.closest("label"), par = el.parentElement;
    const host = lab || (par && par.querySelectorAll("input[type=checkbox],input[type=radio]").length === 1 ? par : null);
    if (!host || host === el.ownerDocument.body || seen.has(host)) return null;
    const hr = host.getBoundingClientRect(), hs = (el.ownerDocument.defaultView || window).getComputedStyle(host);
    return hr.width >= 1 && hr.height >= 1 && hs.visibility !== "hidden" && hs.display !== "none" && +hs.opacity !== 0 ? { host, hr } : null;
  };
  // 工具栏按钮「已按下」(加粗、居中…)。网页标了 aria-pressed 的照它;没标的(飞书)只认工具栏里带 active 这个类名的按钮
  const pressedOf = el => { const p = el.getAttribute("aria-pressed");
    if (p !== null) return p === "true" || p === "mixed";
    if (!/^(BUTTON|DIV|SPAN|LI|A)$/.test(el.tagName) || /^(tab|option|menuitem)$/.test(el.getAttribute("role") || "")) return false;
    return /(^|\s)(is-)?active(\s|$)/.test(String(el.getAttribute("class") || "")) && !!el.closest('[role=toolbar],[class*=toolbar i],.wo-button.is-selected'); };      // 最后一个是金山
  // 表格的名称框(左上角写着「A1」的小框,多半没有名字):往里写格子再按回车就跳过去。只在有大画布的页面上认
  //   (名称框在大画布上方、不压着它;登录框、表单里的不算。跟 pageAct 里的 isNameBox 一致)
  let bigCv;
  const nameBoxOf = el => { if (el.tagName !== "INPUT" || !/^\s*\$?([A-Za-z]{1,3}\$?[1-9]\d{0,6}(:\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?|[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|[1-9]\d{0,6}:\$?[1-9]\d{0,6})\s*$/.test(el.value || "")) return false;
    if (!/^(text|search|)$/.test(el.type || "") || el.closest("form") || !/^(off|)$/.test(el.getAttribute("autocomplete") || "")) return false;
    if (bigCv === undefined) bigCv = [...document.querySelectorAll("canvas")].map(c => c.getBoundingClientRect()).filter(q => q.width * q.height >= vw * vh * 0.3);
    const b = el.getBoundingClientRect();
    return bigCv.some(q => b.bottom <= q.top + 4); };
  for (const el of document.querySelectorAll(SEL)) {
    if (els.length >= max * 5) break;
    if (seen.has(el)) continue;
    seen.add(el);
    if (el.tagName === "INPUT" && el.type === "hidden") continue;
    let tgt = el;
    let r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const ho = hostOf(el, r, cs);
    if (ho) { tgt = ho.host; r = ho.hr; seen.add(tgt); tgt.__seeuInput = el; }
    // 金山表格的批注框自己在小画布上画字,收字的是个透明小框 → 光标在里面时列出来,不然 AI 以为没有地方写
    const ink = tgt === el && el === document.activeElement && el.tagName === "INPUT" && +cs.opacity <= 0.05 && el.closest('[class*="comment" i]');
    if (ink) { els.push(el); const b = ink.getBoundingClientRect();
      items.push({ i: els.length - 1, role: "textbox", name: "批注框 / comment box (不带编号直接打字 / type without a target)", hint: "光标已经在里面",
        disabled: false, rect: [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)], inView: true }); continue; }
    if (tgt === el && gone(el, cs)) { hid.add(el); continue; }
    if (r.width < 1 || r.height < 1) continue;
    const role = el.getAttribute("role") || (el.tagName === "INPUT" ? "input:" + el.type : el.tagName.toLowerCase());
    const it = { i: els.length, role, name: labelOf(el), disabled: !!el.disabled || el.getAttribute("aria-disabled") === "true",
      rect: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
      inView: r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw };
    const kind = secretKind(el);
    if (kind) it.secret = kind;
    else if ("value" in el && el.tagName !== "LI" && el.tagName !== "BUTTON" && !(el.tagName === "INPUT" && /^(button|submit|reset)$/.test(el.type)))
      it.value = String(el.value).slice(0, 200);
    if (el.isContentEditable) it.value = clean(el.innerText).slice(0, 200);
    if (el.isContentEditable) { if (bare(it.value) === "") it.value = ""; if (bare(it.name) === "") it.name = ""; if (!it.name && !it.value) it.hint = phOf(el) || "空的正文区,可以写字"; }      // 语雀空文档的正文没有名字,AI 认不出
    if (el.type === "checkbox" || el.type === "radio") it.checked = el.checked;
    const ac = el.getAttribute("aria-checked");
    if (ac !== null) it.checked = ac === "true";
    const ph = el.getAttribute("placeholder");
    if (ph) it.hint = clean(ph);
    if (!kind && pressedOf(el)) it.pressed = true;
    if (!kind && nameBoxOf(el)) { it.nameBox = true; if (!it.name) it.name = "名称框 / name box"; }
    if (el.tagName === "SELECT") it.options = [...el.options].slice(0, 50).map(o => clean(o.text));
    if (el.tagName === "A") it.href = el.href;
    els.push(tgt);
    items.push(it);
  }
  // 同一网站嵌在页面里的小网页(同源 iframe,如腾讯文档「新建表格」那个框)里的控件也收,排在最后(原有编号不变),
  //   位置换算成整页上的、标 frame;能点的字(手型)也收(那个框里的「空白表格」是带手型的 div)。
  //   别的网站嵌进来的(跨域)浏览器不让读,只数个数告诉 AI。最多往里找两层
  let frameText = "", xFrames = 0;
  const frames = [];
  const walkFrames = (doc, ox, oy, depth, clip) => {
    if (depth > 2) return;
    for (const f of doc.querySelectorAll("iframe,frame")) {
      const fr = f.getBoundingClientRect();
      if (fr.width < 20 || fr.height < 20) continue;
      const fcs = (doc.defaultView || window).getComputedStyle(f);
      if (gone(f, fcs)) continue;
      // 外面那几层是透明的(面板收起来了,嵌入框还留着)→ 里面的也看不见,不收
      let off = false;
      for (let p = f.parentElement, k = 0; p && k < 8 && !off; p = p.parentElement, k++) off = gone(p, (p.ownerDocument.defaultView || window).getComputedStyle(p));
      if (off) continue;
      let d2 = null;
      try { d2 = f.contentDocument; } catch (e) { d2 = null; }
      if (!d2 || !d2.body) { xFrames++; continue; }
      const fx = ox + fr.x + f.clientLeft, fy = oy + fr.y + f.clientTop;
      // 露在外面的那一块(嵌入框自己和上一层嵌入框都会裁掉一部分):落在外面的控件不算看得见
      const c2 = [Math.max(clip[0], ox + fr.left), Math.max(clip[1], oy + fr.top), Math.min(clip[2], ox + fr.right), Math.min(clip[3], oy + fr.bottom)];
      frames.push({ d: d2, x: fx, y: fy, clip: c2 });
      walkFrames(d2, fx, fy, depth + 1, c2);
    }
  };
  try { walkFrames(document, 0, 0, 1, [0, 0, vw, vh]); } catch (e) { /* 读不了就当没有 */ }
  // 名额(max)不够时先给看得见的(飞书模板中心:屏幕外几百个「预览 / 使用」把眼前的挤没了),
  //   屏幕外的先放一边(spare),给后面几轮(手型字、画布、嵌入页)留位子;最后还有空位再补回来(排在末尾)
  const forFrames = frames.length ? Math.min(40, Math.floor(max / 5)) : 0;
  const cap = Math.max(1, max - Math.min(80, Math.floor(max / 4)));
  const spare = [];
  if (els.length > cap) {
    const vis = items.filter(it => it.inView).length;
    let a = Math.min(vis, max - forFrames), b = Math.max(0, cap - a);
    const all = items.map((it, k) => ({ it, el: els[k] }));
    els.length = 0; items.length = 0;
    const late = [];
    for (const x of all) {
      if (x.it.inView ? a-- > 0 : b-- > 0) { els.push(x.el); items.push(x.it); }
      else (x.it.inView ? spare : late).push(x);
    }
    spare.push(...late);
  }
  // v2.0.0:可编辑区里「点了才变成正文」的提示行(飞书空文档正文的「输入"/"快速插入内容」):本身不能编辑、网页脚本点不动。
  //   收进清单(role = placeholder);点它时 SeeU 改用真正的点击(Mac 后台点击 / 调试端口鼠标事件,见 seeu/web tap)
  //   飞书空文档的提示行不在可编辑区里面,是盖在旁边的一层 → 认法:往上 8 层之内有能编辑的区域
  for (const ph of document.querySelectorAll('[class*="placeholder"]')) {
    if (els.length >= max) break;
    if (seen.has(ph) || ph.isContentEditable || ph.querySelector('[class*="placeholder"]')) continue;   // 只收最里层、本身不能编辑的
    const t = clean(ph.innerText || ph.textContent);
    if (!t || t.length > 80) continue;
    let host = null;
    for (let p = ph.parentElement, k = 0; p && k < 8 && !host; p = p.parentElement, k++)
      if (p.querySelector('[contenteditable="true"],[contenteditable=""]')) host = p;
    if (!host) continue;
    const pr = ph.getBoundingClientRect();
    if (pr.width < 1 || pr.height < 1) continue;
    const pcs = getComputedStyle(ph);
    if (pcs.visibility === "hidden" || pcs.display === "none" || +pcs.opacity === 0) continue;
    seen.add(ph);
    items.push({ i: els.length, role: "placeholder", name: t, disabled: false,
      rect: [Math.round(pr.x), Math.round(pr.y), Math.round(pr.width), Math.round(pr.height)],
      inView: pr.bottom > 0 && pr.right > 0 && pr.top < vh && pr.left < vw });
    els.push(ph);
  }
  // Notion 数据库的表格:格子没有角色、没有名字,清单里原来看不到 → 列成「列名 · 第几行」+ 现在的值(最多 120 格,先收看得见的)
  try {
    const at = new Map(els.map((e, k) => [e, k]));
    const cells = [...document.querySelectorAll(".notion-table-view .notion-table-view-cell[data-row-index]")].filter(c => { const q = c.getBoundingClientRect(); return q.width > 1 && q.bottom > 0 && q.top < vh; }).slice(0, 120);
    for (const c of cells) {
      const t = c.querySelector("[data-testid=property-value]"), tb = c.closest(".notion-table-view"), q = c.getBoundingClientRect();      // 真能点的是里面这层(原来在清单里是没名字的 button)
      if (!t || !c.closest(".notion-page-block") || c.querySelector("input[type=checkbox],[role=checkbox]")) continue;
      const head = [...tb.querySelectorAll(".notion-table-view-header-cell")][+c.dataset.colIndex];
      const o = t.cloneNode(true);
      o.querySelectorAll(".quickActionContainer").forEach(n => n.remove());      // 鼠标移上去才有的「打开」
      for (const g of o.querySelectorAll("img[alt]")) if (g.alt.length <= 16) g.replaceWith(g.alt);      // 表情是小图片
      const it = { role: "cell", name: (head ? clean(head.innerText) : "第 " + (+c.dataset.colIndex + 1) + " 列") + " · " + (+c.dataset.rowIndex + 1), value: clean(o.textContent.replace(/[\u200b\ufeff]/g, "")).slice(0, 120),
        disabled: false, rect: [q.x, q.y, q.width, q.height].map(v => Math.round(v)), inView: true };
      if (at.has(t)) { const k = at.get(t); items[k] = Object.assign({ i: items[k].i }, it); continue; }
      if (els.length >= max) break;
      items.push(Object.assign({ i: els.length }, it));
      seen.add(t);
      els.push(t);
    }
  } catch (e) {}
  // 正文 / 格子画在画布上的网页编辑器(腾讯文档文字、谷歌文档、网页表格这类):页面上没有正文这一项,AI 没法放光标。
  //   把可视区里最大的那块画布(占三成以上)收成一项(role = canvas),点它 = 点画布看得见部分的正中。
  //   画布上常盖着一层透明的东西接鼠标:那一点上是画布本身、或同一块里没有字、不是按钮 / 弹框的层才算(当背景的动画画布不收)
  // 盖在画布上的整层(跟画布差不多大):里面别处的提示字(腾讯空白文档的「请输入正文」)不算挡住这一点;里面有弹框、按钮的照旧算
  const layerText = (n, area) => { const z = n.getBoundingClientRect();
    if (z.width * z.height < area * 0.6 || n.querySelector('[role=dialog],[aria-modal=true],button,input,a[href]')) return !!(n.innerText || "").trim();
    return [...n.childNodes].some(k => k.nodeType === 3 && k.data.trim()); };
  // 真火狐(飞书):插的图表 / 图片正好浮在正中,整块正文就列不出来了 → 正中是编辑器里浮着的小块时,换旁边四个点再试;弹框、菜单挡着的照旧算挡住
  const floats = c => { try {
    const q = c.getBoundingClientRect(), l = Math.max(q.left, 0), t = Math.max(q.top, 0), w = Math.min(q.right, innerWidth) - l, h = Math.min(q.bottom, innerHeight) - t;
    let p = document.elementFromPoint(l + w / 2, t + h / 2), top = null;
    if (!p || p === c || p.closest('[role=dialog],[aria-modal=true],[role=menu],[role=listbox],[contenteditable=true],[contenteditable=""]')) return false;
    for (let k = 0; p && p !== document.body && k < 14; p = p.parentElement, k++) { if (p.contains(c)) return !!top && !top.querySelector("input:not([type=hidden]),textarea,select,form"); const z = p.getBoundingClientRect(); if (z.width > 1 && z.height > 1 && z.width * z.height < w * h * 0.5) top = p; }
    return false;
  } catch (e) { return false; } };
  // 旁边那点落在弹框的遮罩上也不算(没写 role 的弹框:遮罩 + 面板):遮罩有底色;或者它跟正中那块同在一个不含画布的外层里
  const mask = (c, h) => { if (h === c) return false;
    const g = getComputedStyle(h), m = /rgba?\(([^)]*)\)/.exec(g.backgroundColor || ""), v = m ? m[1].split(/[,\/\s]+/).filter(Boolean) : [];
    if (m && (v.length < 4 || parseFloat(v[3]) > 0.02) || /blur/.test(g.backdropFilter || "")) return true;
    const q = c.getBoundingClientRect(), x = (Math.max(q.left, 0) + Math.min(q.right, innerWidth)) / 2, y = (Math.max(q.top, 0) + Math.min(q.bottom, innerHeight)) / 2;
    let p = document.elementFromPoint(x, y); while (p && !p.contains(h)) p = p.parentElement;
    return !!p && p !== h && !p.contains(c); };
  const canvasSpot = c => { const p = canvasAt(c, 0.5, 0.5); if (p || !floats(c)) return p;
    for (const [a, b] of [[0.2, 0.2], [0.8, 0.2], [0.2, 0.8], [0.8, 0.8]]) { const r = canvasAt(c, a, b); if (r && !mask(c, r.hit)) { r.moved = true; return r; } }
    return null; };
  const canvasAt = (c, fx, fy) => { try {
    const q = c.getBoundingClientRect(), l = Math.max(q.left, 0), t = Math.max(q.top, 0);
    const w = Math.min(q.right, innerWidth) - l, h = Math.min(q.bottom, innerHeight) - t;
    if (w <= 0 || h <= 0 || w * h < innerWidth * innerHeight * (/svg/i.test(c.tagName) ? 0.15 : 0.3)) return null;
    const cs = getComputedStyle(c);
    if (cs.visibility === "hidden" || cs.display === "none" || +cs.opacity === 0) return null;
    const x = l + w * fx, y = t + h * fy, hit = document.elementFromPoint(x, y);
    if (!hit) return null;
    if (hit !== c) {
      if (hit === document.body || hit === document.documentElement || /^(IMG|VIDEO|PICTURE|IFRAME|OBJECT|EMBED)$/.test(hit.tagName) || hit.closest("svg") && hit.closest("svg") !== c) return null;
      // 压在画布上的小编辑框(表格正在选中的那一格)算画布自己的
      const ed = hit.closest('[contenteditable=true],[contenteditable=""]'), er = ed && ed.getBoundingClientRect();
      const cell = !!er && er.width * er.height < w * h * 0.1;
      if (!cell && (layerText(hit, w * h) || hit.closest('a[href],button,input,select,textarea,[role=button],[role=dialog],[aria-modal=true],[contenteditable=true],[contenteditable=""]'))) return null;
      if (cell) return { x, y, hit, rect: [l, t, w, h], ed };
      let near = false;
      for (let p = hit, k = 0; p && p !== document.body && k < 6 && !near; p = p.parentElement, k++) near = p.contains(c);
      if (!near) return null;
    }
    return { x, y, hit, rect: [l, t, w, h] };
  } catch (e) { return null; } };
  // 金山文字的正文是 SVG 画的(一页一张 svg.text-page),按画布正文收;一页比窗口窄,占一成半就算
  window.__seeuCanvas = null;               // 哪一块画布是「画布正文」(别的画布 —— 小游戏、签名板、图表按钮 —— 照普通控件点)
  if (els.length < max) {
    let best = null;
    for (const c of document.querySelectorAll("canvas,svg.text-page")) {
      const p = seen.has(c) ? null : canvasSpot(c);
      if (p && (!best || p.rect[2] * p.rect[3] > best.p.rect[2] * best.p.rect[3])) best = { c, p };
    }
    if (best) {
      seen.add(best.c);
      window.__seeuCanvas = best.c;
      items.push({ i: els.length, role: "canvas", name: "画布正文 / document body", disabled: false, rect: best.p.rect.map(v => Math.round(v)), inView: true });
      els.push(best.c);
    }
  }
  // 没有控件角色、但看得出能点的字(手型光标 / onclick,如魔搭设置页的「Edit」span)原来不在清单里、
  // 按文字也点不到。补一轮,排在后面(原有编号不变),role 写 clickable。收手型那一段的最外层(外层字太长 / 大过半屏 / 包着控件时,
  // 往里找第一层合格的;html / body 整页设手型的不往里找,免得满页小字都进清单)和里面带 onclick 的字;字短(≤ 80)、不大过半屏、
  // 不在已收的控件里面。原来最多看 4000 个元素、后面静默漏 → 改成限时(先扫 4000 个,超过 150 毫秒才停,停了告诉 AI)。
  // 单独限 80 项、先收看得见的(日历 / 表情这类满屏小格不把清单撑满);「包着控件」改用 querySelector(原来每个候选拷一遍 seen)。
  // 只是带 tabindex 的大容器(弹出面板这类,里面还包着别的控件)不算「一个控件」,里面的字照收(WPS「新建」面板里的「表格」)
  const shell = new Map();
  const isShell = p => {
    if (!shell.has(p)) shell.set(p, /^(DIV|SECTION|UL|NAV|MAIN|ASIDE|ARTICLE|FORM)$/.test(p.tagName) && !p.isContentEditable &&
      !/^(button|link|checkbox|radio|tab|menuitem|switch|option|combobox|textbox)$/.test(p.getAttribute("role") || "") &&
      (/^(tabpanel|tooltip|dialog|menu|listbox|group|region|list|toolbar)$/.test(p.getAttribute("role") || "") || !!p.querySelector(SEL)));
    return shell.get(p);
  };
  const inPicked = el => { for (let p = el; p; p = p.parentElement) if (hid.has(p) || (seen.has(p) && (p === el || !isShell(p)))) return true; return false; };
  const room = Math.max(0, Math.min(80, max - els.length - forFrames));
  const all = room > 0 && document.body ? document.body.getElementsByTagName("*") : [];   // 已收满就不白扫
  const cand = [];
  const tooBig = new Set();                 // 手型外层不合格(字太长 / 大过半屏 / 包着控件):里面的另算一层
  const t0 = performance.now();
  let cut = false;
  for (let k = 0; k < all.length; k++) {
    if (k >= 4000 && performance.now() - t0 > 150) { cut = true; break; }
    const el = all[k];
    if (seen.has(el)) continue;
    const pointer = el.hasAttribute("onclick") || getComputedStyle(el).cursor === "pointer";
    if (!pointer) continue;
    const par = el.parentElement;
    if (par && !el.hasAttribute("onclick") && !tooBig.has(par) && getComputedStyle(par).cursor === "pointer") continue;  // 手型是从上面继承的
    if (inPicked(el)) continue;
    const cs = getComputedStyle(el);
    if (gone(el, cs)) { hid.add(el); continue; }
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) { tooBig.add(el); continue; }      // 只是一层没有大小的壳(Notion 的选项、display:contents):往里找,不然里面的字全漏
    // 大块嵌套(子孙很多、字很长)不算 innerText(一层层重算很贵),直接当「外层不合格」往里找;小的照常算
    const big = (el.textContent || "").length > 400 && el.getElementsByTagName("*").length > 200;
    const t = big ? "" : clean(shown(el) || plain(el));
    if (big || t.length > 80 || r.width * r.height > vw * vh / 2 || el.querySelector(SEL)) {
      // 把整个可视区都盖住的容器(#app、#root 这类整页手型)跟 html / body 一样不往里找,免得满页小字刷满清单;
      // 只是很长(信息流、长列表)的不算,照常往里找
      if (!(r.left <= 0 && r.top <= 0 && r.right >= vw && r.bottom >= vh)) tooBig.add(el);
      continue;
    }
    if (!t && !(r.width <= 72 && r.height <= 72 && labelOf(el))) continue;      // 没有字的小图标:叫得出名字才收
    cand.push({ el, r, inView: r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw });
  }
  // 看得见的就超了名额(弹框盖在一整页列表上)→ 没被盖住的先收
  let seeable = cand.filter(c => c.inView);
  if (seeable.length > room) {
    const onTop = c => { try { const h = document.elementFromPoint(c.r.x + c.r.width / 2, c.r.y + c.r.height / 2); return !!h && (c.el.contains(h) || h.contains(c.el)); } catch (e) { return true; } };
    const top = new Set(seeable.filter(onTop));
    seeable = seeable.filter(c => top.has(c)).concat(seeable.filter(c => !top.has(c)));
  }
  if (cand.length > room) cut = true;        // 没收全要告诉 AI
  const left = [];
  const keep = seeable.concat(cand.filter(c => !c.inView)).slice(0, Math.max(0, room));
  const kept = new Set(keep);
  for (const c of cand) {                                    // 按页面顺序编号;手型外层和里面带 onclick 的字都收(两处各有各的动作)
    if (!kept.has(c)) { if (c.inView && left.length < 80 - room) left.push(c); continue; }
    seen.add(c.el);
    items.push({ i: els.length, role: "clickable", name: labelOf(c.el), disabled: false, pressed: pressedOf(c.el) || undefined,
      rect: [Math.round(c.r.x), Math.round(c.r.y), Math.round(c.r.width), Math.round(c.r.height)], inView: c.inView });
    els.push(c.el);
  }
  for (const F of frames) {
    const W2 = F.d.defaultView || window;
    const tooBigF = new Set();
    const pushF = (el, role, r, tgt) => {
      const rr = [Math.round(r.x + F.x), Math.round(r.y + F.y), Math.round(r.width), Math.round(r.height)];
      const it = { i: els.length, role, name: labelOf(el), disabled: !!el.disabled || el.getAttribute("aria-disabled") === "true",
        rect: rr, inView: rr[1] + rr[3] > F.clip[1] && rr[0] + rr[2] > F.clip[0] && rr[1] < F.clip[3] && rr[0] < F.clip[2], frame: true };
      const kind = secretKind(el);
      if (kind) it.secret = kind;
      else if ("value" in el && el.tagName !== "LI" && el.tagName !== "BUTTON" && role !== "clickable" && !(el.tagName === "INPUT" && /^(button|submit|reset)$/.test(el.type)))
        it.value = String(el.value).slice(0, 200);
      if (el.isContentEditable) it.value = clean(el.innerText).slice(0, 200);
    if (el.isContentEditable) { if (bare(it.value) === "") it.value = ""; if (bare(it.name) === "") it.name = ""; if (!it.name && !it.value) it.hint = phOf(el) || "空的正文区,可以写字"; }      // 语雀空文档的正文没有名字,AI 认不出
      if (el.type === "checkbox" || el.type === "radio") it.checked = el.checked;
      const ac = el.getAttribute("aria-checked");
      if (ac !== null) it.checked = ac === "true";
      const ph = el.getAttribute("placeholder");
      if (ph) it.hint = clean(ph);
      if (el.tagName === "SELECT") it.options = [...el.options].slice(0, 50).map(o => clean(o.text));
      if (el.tagName === "A") it.href = el.href;
      seen.add(el); els.push(tgt || el); items.push(it);
    };
    const t1 = performance.now();
    for (const el of F.d.querySelectorAll(SEL)) {
      if (els.length >= max || performance.now() - t1 > 150) { cut = true; break; }
      if (seen.has(el) || (el.tagName === "INPUT" && el.type === "hidden")) continue;
      let r = el.getBoundingClientRect();
      const cs = W2.getComputedStyle(el), ho = hostOf(el, r, cs);
      if (ho) { seen.add(ho.host); ho.host.__seeuInput = el; r = ho.hr; }
      else if (r.width < 1 || r.height < 1 || gone(el, cs)) continue;
      pushF(el, el.getAttribute("role") || (el.tagName === "INPUT" ? "input:" + el.type : el.tagName.toLowerCase()), r, ho && ho.host);
    }
    const inPickedF = el => { for (let p = el; p; p = p.parentElement) if (seen.has(p)) return true; return false; };
    const allF = F.d.body.getElementsByTagName("*");
    for (let k = 0; k < allF.length; k++) {
      if (els.length >= max || (k >= 3000 && performance.now() - t1 > 250)) { cut = true; break; }
      const el = allF[k];
      if (seen.has(el)) continue;
      const cs = W2.getComputedStyle(el);
      if (cs.cursor !== "pointer" && !el.hasAttribute("onclick")) continue;
      const par = el.parentElement;
      if (par && !el.hasAttribute("onclick") && !tooBigF.has(par) && W2.getComputedStyle(par).cursor === "pointer") continue;
      if (inPickedF(el)) continue;
      const r = el.getBoundingClientRect();
      if (gone(el, cs)) continue;
      if (r.width < 1 || r.height < 1) { tooBigF.add(el); continue; }
      const t = clean(shown(el) || plain(el));
      if (t.length > 80 || el.querySelector(SEL) || r.width * r.height > vw * vh / 2) { tooBigF.add(el); continue; }
      if (!t) continue;
      pushF(el, "clickable", r);
    }
    frameText += "\n\n[嵌入页]\n" + (F.d.body.innerText || "").slice(0, 3000);
  }
  spare.unshift(...left.filter(c => !seen.has(c.el)).map(c => ({ el: c.el, it: { role: "clickable", name: labelOf(c.el), disabled: false,
    rect: [Math.round(c.r.x), Math.round(c.r.y), Math.round(c.r.width), Math.round(c.r.height)], inView: true } })));
  while (spare.length && els.length < max) { const x = spare.shift(); els.push(x.el); items.push(x.it); }
  items.forEach((it, k) => { it.i = k; });
  window.__seeuEd = null;   // 上一次打字记的「Notion 哪一段」作废(编号换了意思)
  window.__seeuEls = els;   // 隔离环境里的全局,下次 act 按编号找回元素(网页自己的脚本看不到)
  return {
    url: location.href, title: document.title, items, crossFrames: xFrames || undefined,
    text: (document.body ? document.body.innerText : "").slice(0, textMax) + frameText.slice(0, 6000),
    view: { w: vw, h: vh, sx: screenX, sy: screenY, ow: outerWidth, oh: outerHeight, dpr: devicePixelRatio,
            scrollY: Math.round(scrollY), docH: document.documentElement.scrollHeight },
    clickableCut: cut || spare.length > 0 || undefined,
    // 藏着的浏览器里新打开的画布表格(飞书多维表格)要等真显示出来才算尺寸,之前是 0×0、点不到
    undrawn: document.visibilityState === "hidden" && !window.__seeuCanvas && [...document.querySelectorAll("canvas")].some(c => {
      const q = c.getBoundingClientRect();
      if ((q.width > 1 && q.height > 1) || !c.getClientRects().length) return false;      // display:none 的(统计、指纹用的)不算
      for (let p = c.parentElement, k = 0; p && p !== document.body && k < 5; p = p.parentElement, k++) { const z = p.getBoundingClientRect(); if (z.width * z.height >= vw * vh * 0.3) return true; }
      return false; }) || undefined
  };
}

function pageAct(i, action, value, mode) {
  const err = (code, msg) => ({ __err: msg, code });
  // 同 pageSnapshot(注入网页跑,只能各抄一份)。浏览器藏着 / 标签在后台时动画帧一下都不跑,网页编辑器的活常做一半(飞书多维表格连着写三格丢两格、画布不画)。
  //   SeeU 在这一页动手时把动画帧换成定时器;只在页面藏着、且最近 60 秒 SeeU 动过时生效,过了或页面露出来就还是浏览器自己的
  const awake = () => { try {
    // SeeU 的隐形浏览器自称「看得见」,可没有显卡的机器上画布页 2 秒才出一两帧(Ubuntu 虚拟机,真飞书:格子录不进去、全挤进一格)→ 也用定时器顶
    const blind = () => document.visibilityState === "hidden" || /HeadlessChrome/.test(navigator.userAgent);
    if (!blind()) return;
    window.__seeuRafUntil = Date.now() + 60000;
    if (window.__seeuRafWake) { window.__seeuRafWake(); return; }
    const N = window.requestAnimationFrame.bind(window), C = window.cancelAnimationFrame.bind(window), M = new Map();
    let id = 1e9;
    const soon = (k, e) => { e.t = setTimeout(() => { if (M.get(k) !== e) return; M.delete(k); e.cb(performance.now()); }, 16); };
    window.requestAnimationFrame = cb => {
      const k = ++id, e = { cb };
      M.set(k, e);
      if (!blind() || Date.now() > window.__seeuRafUntil)
        e.n = N(ts => { if (M.get(k) !== e) return; M.delete(k); cb(ts); });
      else soon(k, e);
      return k;
    };
    window.cancelAnimationFrame = k => { const e = M.get(k); if (!e) return C(k); M.delete(k); if (e.t) clearTimeout(e.t); if (e.n !== undefined) C(e.n); };
    // SeeU 歇了一阵再来:这期间排给浏览器的帧藏着时永远不回调,网页「排过了就不再排」→ 从此不重画。改用定时器补跑
    // Chrome 里看不见的网页,「空闲时再做」一次都不跑(编辑器常拿它来存、来算)→ 同样换成定时器,只在藏着、SeeU 动过的 60 秒内
    if (window.requestIdleCallback) {
      const I = window.requestIdleCallback.bind(window), X = window.cancelIdleCallback.bind(window), Q = new Map();
      window.requestIdleCallback = (cb, o) => {
        if (!blind() || Date.now() > window.__seeuRafUntil) return I(cb, o);
        const k = ++id; Q.set(k, setTimeout(() => { Q.delete(k); cb({ didTimeout: false, timeRemaining: () => 10 }); }, 30)); return k; };
      window.cancelIdleCallback = k => { if (Q.has(k)) { clearTimeout(Q.get(k)); Q.delete(k); } else X(k); };
    }
    window.__seeuRafWake = () => { for (const [k, e] of M) if (e.n !== undefined) { C(e.n); e.n = undefined; soon(k, e); } };
  } catch (e) {} };
  // 造一个带内容的剪贴板事件。火狐造事件时会把给它的内容丢掉 → 事后装上去;火狐的插件环境跟网页隔着一层,
  //   装的、造的都得是网页那边的对象(wrappedJSObject),不然网页看到的是空的
  const clipData = V => new (V.wrappedJSObject || V).DataTransfer();
  const clipEvent = (V, type, dt, composed = true) => {
    const X = V.wrappedJSObject;
    const o = X ? new X.Object() : {};
    Object.assign(o, { bubbles: true, cancelable: true, composed, clipboardData: dt });
    const e = new (X || V).ClipboardEvent(type, o);
    if (e.clipboardData !== dt) Object.defineProperty(e, "clipboardData", { value: dt, configurable: true });
    return e;
  };
  const sure = mode === "replace_all";      // AI 说清了要整篇替换(见下面 has_content)
  if (sure) mode = "replace";
  awake();
  // 网页点完要开新标签,脚本点的不算人点的 → 被浏览器的弹窗拦截挡掉(文件其实已经建好了,再点一次会多建一份,飞书)。
  //   点之前接上 window.open:挡掉的网址记下来,外面直接开那个网址。value = "take":连真点击那一下也接过来(真点击开新标签会把浏览器拉到最前面)
  //   pop_get 的 value = "end":看完了,马上还原(不然之后用户自己点的也被接走)
  if (action === "pop_get" && value === "end") for (const w of [window, ...[...document.querySelectorAll("iframe")].map(f => { try { return f.contentDocument && f.contentWindow; } catch (e) { return null; } })])
    try { if (w && w.__seeuOpen) w.__seeuOpen(); } catch (e) {}
  if (action === "pop_get") return { urls: (window.__seeuPop || []).slice(0, 3), url: location.href };
  if (action === "pop_arm") {
    const got = window.__seeuPop = [], ws = [window], take = value === "take";
    try { for (const f of document.querySelectorAll("iframe")) { try { if (f.contentDocument && f.contentWindow) ws.push(f.contentWindow); } catch (e) {} } } catch (e) {}
    for (const w of ws) { try {
      if (w.__seeuOpen) w.__seeuOpen();
      const O = w.open, own = Object.prototype.hasOwnProperty.call(w, "open");
      const F = function (u, ...a) {
        let h = ""; try { h = u ? new URL(String(u), w.document.baseURI).href : ""; } catch (e) {}
        const web = /^https?:/.test(h);
        if (take && web) { got.push(h); return null; }
        const r = O.call(this === undefined ? w : this, u, ...a);
        if (!r && web) got.push(h);
        return r;
      };
      w.open = F;
      // 另一种开法:临时造一个 <a target=_blank> 用脚本点(金山文档)
      const P = w.HTMLAnchorElement.prototype, ownC = Object.prototype.hasOwnProperty.call(P, "click"), C = P.click, ownD = Object.prototype.hasOwnProperty.call(P, "dispatchEvent"), E = P.dispatchEvent;
      // 下载链接不算;网页自己拦了默认动作的(页内跳转)也不算 → 等点击派发完再记
      const want = a => { const t = a.target || ""; return /^https?:/.test(a.href) && !a.hasAttribute("download") && t && !/^_(self|parent|top)$/.test(t) ? a.href : ""; };
      const watch = (a, run) => { const h = want(a); if (!h) return run();
        let ev = null, hit = false;
        const on = a.isConnected ? w : a, last = e => { if (take && !e.defaultPrevented) { e.preventDefault(); hit = true; } };
        // take 时:网页半路截住冒泡(或派的点击本来就不冒泡),外层等不到 → 截住那一刻先拦下;网页随后自己拦默认动作的,不算
        const seen = e => { ev = e; if (!take) return;
          if (!e.bubbles) a.addEventListener("click", last, { once: true });
          const pd = e.preventDefault;
          e.preventDefault = function () { hit = false; return pd.call(e); };
          for (const k of ["stopPropagation", "stopImmediatePropagation"]) { const O = e[k]; e[k] = function () { last(e); return O.call(e); }; } };
        a.addEventListener("click", seen, true); on.addEventListener("click", last);
        try { return run(); } finally { a.removeEventListener("click", seen, true); a.removeEventListener("click", last); on.removeEventListener("click", last);
          if (hit || ev && !ev.defaultPrevented) got.push(h); } };
      const C2 = function () { return watch(this, () => C.apply(this, arguments)); };
      const E2 = function (e) { return e && e.type === "click" && !e.isTrusted ? watch(this, () => E.apply(this, arguments)) : E.apply(this, arguments); };
      P.click = C2; P.dispatchEvent = E2;
      const backA = () => { if (P.click === C2) { if (ownC) P.click = C; else delete P.click; } if (P.dispatchEvent === E2) { if (ownD) P.dispatchEvent = E; else delete P.dispatchEvent; } };
      const back = w.__seeuOpen = () => { try { backA(); if (w.open === F) { if (own) w.open = O; else { delete w.open; if (w.open !== O) w.open = O; } } w.__seeuOpen = null; } catch (e) {} };
      setTimeout(back, 10000);
    } catch (e) {} }
    return { urls: [], url: location.href };
  }
  if (action === "scroll") {
    const dy = Number(value) || innerHeight * 0.8;
    scrollBy(0, dy);
    return { scrollY: Math.round(scrollY) };
  }
  if (action === "mut") {              // 上次点击(含 probe 之后的真点击)以来页面有没有任何改动、收到的真点击
    const d = window.__seeuDown || null;
    return { n: typeof window.__seeuMut === "number" ? window.__seeuMut : -1, url: location.href,
      down: d ? { x: d.x, y: d.y } : null, vis: document.visibilityState };
  }
  if (action === "editable_at") {      // v2.0.0:点提示行后看那一点是不是变成了可编辑的(提示行本身点完常会被换掉,不能按编号找)
    const p = value || {};
    const x = Number(p.x) || 0, y = Number(p.y) || 0;
    const at = document.elementFromPoint(x, y);
    // 点开后提示字常还盖在上面(elementFromPoint 拿到的是它):再看光标是不是落在这一点所在那一行的可编辑区里
    const sel = getSelection();
    const n = sel.rangeCount ? sel.getRangeAt(0).startContainer : null;
    const ne = n ? (n.nodeType === 1 ? n : n.parentElement) : null;
    const q = ne && ne.isContentEditable ? ne.getBoundingClientRect() : null;
    const caret = !!(q && y >= q.top - 12 && y <= q.bottom + 12);
    // 回传 probe 之后这一页收到的最后一下真点击(没有 = 点击没落到这一页,比如窗口还没「接住」)
    const d = window.__seeuDown || null;
    return { editable: !!(at && at.isContentEditable) || caret, url: location.href,
      down: d ? { x: d.x, y: d.y } : null };
  }
  // 点画布正文后看光标在不在编辑器藏着的收字框里(看得见的普通输入框不算:那是点之前就在别处的光标)。
  //   same = 点之前就在同一个框里(看不出这一下有没有点上)
  const deepActive = () => { let a = document.activeElement;
    try { for (let k = 0; k < 3 && a && /^I?FRAME$/.test(a.tagName) && a.contentDocument; k++) a = a.contentDocument.activeElement || a; } catch (e) {}
    return a; };
  const smart = typeof location !== "undefined" && location.hostname === "docs.qq.com" && /^\/smartsheet\//.test(location.pathname);      // 腾讯智能表格
  const svgDoc = a => !!a && a.tagName === "INPUT" && /(^|\s)virtual-input(\s|$)/.test(String(a.className)) && !!document.querySelector("svg.text-page");      // 金山文字的收字框
  const capture = a => {
    if (!a || !(a.isContentEditable || a.tagName === "TEXTAREA" || a.tagName === "INPUT")) return false;
    if (a.tagName === "INPUT" && /^(checkbox|radio|button|submit|reset|file|range|color|image|hidden)$/.test(a.type)) return false;
    if (/bitable-text-editor|BITABLE_EDITOR/.test(String(a.className))) return true;
    if (svgDoc(a) || smart && a.tagName === "TEXTAREA" && /auto-resize-textarea/.test(String(a.className))) return true;      // 后一个:智能表格数字列的格子
    try {
      const V = a.ownerDocument.defaultView;
      const cvs = [];                        // 收字框那一页到最外层,每一层的画布(大小跟各自那一页的可视区比)
      for (let w = a.ownerDocument.defaultView, k = 0; w && k < 4; w = w.parent, k++) {
        for (const c of w.document.querySelectorAll("canvas")) { const z = c.getBoundingClientRect(); cvs.push({ z, own: w === V, big: z.width * z.height >= w.innerWidth * w.innerHeight * 0.3 }); }
        if (w === window || w === w.parent) break;
      }
      if (!cvs.length) return false;         // 没有画布的页面上,藏着的框多半是勾选框、上传框、滚出屏幕的输入框
      const q = a.getBoundingClientRect(), cs = V.getComputedStyle(a);
      if (q.width < 8 || q.height < 8 || +cs.opacity <= 0.05 || cs.visibility !== "visible" || /rect\(\s*0/.test(cs.clip) ||
        /^rgba\(.*,\s*0\)$/.test(cs.color)) return true;
      if (!cvs.some(c => c.big)) return false;
      // 嵌入页自己有大画布(整个编辑器都在嵌入页里)→ 跟平常一样按那一页量,看得见的搜索框、评论框不算;
      //   嵌入页里没有、外层才有(专门收字的小嵌入页,谷歌文档)→ 里面的可编辑区就是收字框
      const big = cvs.filter(c => c.big && c.own).map(c => c.z);
      if (!big.length) return a.isContentEditable;
      if (q.right <= 0 || q.bottom <= 0 || q.left >= V.innerWidth || q.top >= V.innerHeight) return true;
      // 压在大画布上的小编辑框(腾讯表格正在选中的那一格,看得见、不透明)
      return a.isContentEditable && big.some(k => q.width * q.height < k.width * k.height * 0.1 &&
        q.left >= k.left - 2 && q.top >= k.top - 2 && q.right <= k.right + 2 && q.bottom <= k.bottom + 2);
    } catch (e) { return false; }
  };
  // Chrome 没在用(被盖着、在别的桌面)时,光标进了收字框也不发 focus 通知,编辑器以为自己没焦点:字进得去,回车、退格、全选都不理
  //   (腾讯文字)→ 光标在收字框里、页面又没真焦点时补发一次。同一个框只补一次,浏览器真的失焦过再补
  const refocus = () => { try {
    const a = deepActive();
    if (document.hasFocus() || !capture(a)) return false;
    if (!window.__seeuFocHook) { window.__seeuFocHook = true; addEventListener("blur", e => { if (e.isTrusted && e.target === window) window.__seeuFoc = null; }, true); }
    if (window.__seeuFoc === a) return false;
    window.__seeuFoc = a;
    const V = a.ownerDocument.defaultView;
    for (const w of V === window ? [window] : [window, V]) w.dispatchEvent(new w.FocusEvent("focus"));
    a.dispatchEvent(new V.FocusEvent("focus", { composed: true }));
    a.dispatchEvent(new V.FocusEvent("focusin", { bubbles: true, composed: true }));
    return true;
  } catch (e) { return false; } };
  // 网页表格。名称框 = 写着「B2」「A1:C3」的输入框,页面上还有大画布;有它才当成表格(文字文档没有)
  //   认出过一次就记住那个框:之后写着「销售额」这种自己起的名字也认得。行号不以 0 开头、框在大画布上方、不在表单里(登录页的粒子背景、色号框不算)
  const CELL_RE = /^\s*\$?([A-Za-z]{1,3}\$?[1-9]\d{0,6}(:\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?|[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|[1-9]\d{0,6}:\$?[1-9]\d{0,6})\s*$/;
  const isNameBox = a => { try {
    if (!a || a.tagName !== "INPUT") return false;
    if (a === window.__seeuNB && a.isConnected) return true;
    if (!CELL_RE.test(a.value || "") || !/^(text|search|)$/.test(a.type || "") || a.closest("form") || !/^(off|)$/.test(a.getAttribute("autocomplete") || "")) return false;
    const V = a.ownerDocument.defaultView, b = a.getBoundingClientRect();
    if (!(b.width > 1 && b.height > 1)) return false;
    if (![...a.ownerDocument.querySelectorAll("canvas")].some(c => { const q = c.getBoundingClientRect(); return q.width * q.height >= V.innerWidth * V.innerHeight * 0.3 && b.bottom <= q.top + 4; })) return false;
    window.__seeuNB = a;
    return true;
  } catch (e) { return false; } };
  // 名称框在最外层,或在光标所在的那个嵌入页里
  const nameBox = () => { const a = deepActive(), ds = [document]; if (a && a.ownerDocument !== document) ds.push(a.ownerDocument);
    for (const d of ds) for (const x of d.querySelectorAll("input")) { if (!isNameBox(x)) continue; const q = x.getBoundingClientRect(); if (q.width > 1 && q.height > 1) return x; }
    return null; };
  const isSheet = () => !!nameBox();
  const cellAt = x => x && CELL_RE.test(x.value || "") ? x.value.trim().toUpperCase().replace(/\$/g, "") : "";
  try { if (document.querySelector("canvas")) nameBox(); } catch (e) {}
  // 记住表格的收字框:跳格子后光标可能落在空处(腾讯),要还回去
  try { const a0 = deepActive(); if (a0 && a0 !== window.__seeuBox && capture(a0)) window.__seeuBox = a0; } catch (e) {}
  // 光标在名称框里时记下要去的是不是一片:金山、飞书选了一片,名称框里也只写左上角那一格,事后认不出来
  const noteRange = () => { const a = deepActive(); if (isNameBox(a)) { const t = cellAt(a); window.__seeuRange = t.includes(":") ? t : null; } };
  // 网页自己弹着的框(谷歌「范围无效」):开着时表格不理全选,整份读会只剩一小片、也不报错
  const dialogOf = () => { try { for (const d of document.querySelectorAll('[role=alertdialog],[role=dialog][aria-modal=true],.modal-dialog')) {
    const q = d.getBoundingClientRect(), c = getComputedStyle(d), t = (d.innerText || "").replace(/\s+/g, " ").trim();
    if (q.width >= 160 && q.height >= 60 && t && c.visibility !== "hidden" && +c.opacity !== 0) return t.slice(0, 60);
  } } catch (e) {} return undefined; };
  // 在名称框里按完回车:光标落在空处 → 还给表格。还在名称框里(没跳成 / 还没反应过来)不动,免得字写进原来那一格
  if (action === "grid_back") {
    const a = deepActive(), dialog = dialogOf();
    if (dialog) return { dialog, url: location.href };
    if (isNameBox(a)) return { still: true, url: location.href };
    if (capture(a)) { refocus(); return { editable: true, url: location.href }; }
    if (a && a !== document.body && a !== document.documentElement) return { editable: false, url: location.href };
    const b = window.__seeuBox && window.__seeuBox.isConnected ? window.__seeuBox : document.querySelector("#alloy-rich-text-editor");
    if (!b || !isSheet()) return { editable: false, url: location.href };
    b.focus({ preventScroll: true });
    refocus();
    return { editable: deepActive() === b, back: true, url: location.href };
  }
  // 在网页里面直接写字、按键(给光标所在的框派事件),不发系统按键。系统按键每按一下都要先告诉浏览器「键盘归你」,
  //   连着几十下会打断用户自己正在别处打的字。只给网页表格用:光标要在格子的收字框里(按键还可以在名称框里)
  if (action === "grid_put" || action === "grid_key") {
    const a = deepActive(), nb = isNameBox(a);
    if (!isSheet() || (a && a.type === "password") || !(capture(a) || (nb && action === "grid_key"))) return { ok: false, url: location.href };
    const V = a.ownerDocument.defaultView;
    const K = { return: ["Enter", 13], tab: ["Tab", 9], left: ["ArrowLeft", 37], down: ["ArrowDown", 40], escape: ["Escape", 27] };
    const fire = (type, key, code, n) => a.dispatchEvent(new V.KeyboardEvent(type, { key, code, keyCode: n, which: n, charCode: type === "keypress" ? n : 0, bubbles: true, cancelable: true, composed: true }));
    if (action === "grid_key") {
      if (nb) noteRange();
      const k = K[value];
      if (!k) return err("bad_args", "不认识的键");
      const took = !fire("keydown", k[0], k[0], k[1]);      // 网页接住了(拦了默认动作):外面就不再补按系统按键
      if (k[1] === 13) fire("keypress", k[0], k[0], k[1]);
      fire("keyup", k[0], k[0], k[1]);
      return { ok: true, took, url: location.href };
    }
    const t = String(value || "");
    // 照真按键的顺序派(飞书):少了 keypress / beforeinput,字留在收字框里、录入的是空格子;229(输入法)那种也不认
    const c0 = [...t][0] || "", first = (ty, n) => a.dispatchEvent(new V.KeyboardEvent(ty, { key: c0, code: "KeyA", keyCode: n, which: n, charCode: ty === "keypress" ? n : 0, bubbles: true, cancelable: true, composed: true }));
    first("keydown", 65);
    first("keypress", c0.charCodeAt(0) || 0);
    // Safari 写字(execCommand)时自己会发 beforeinput,再补一次飞书就写成双份(「甲甲」);Chrome 不发,要补
    if (!/^Apple/.test(navigator.vendor || "")) a.dispatchEvent(new V.InputEvent("beforeinput", { inputType: "insertText", data: t, bubbles: true, cancelable: true, composed: true }));
    // 火狐:标签在后台时,脚本给的焦点不带光标(选区是空的),写不进去 → 补一个,放在末尾
    const sl = a.isContentEditable && V.getSelection();
    if (sl && !(sl.rangeCount && a.contains(sl.anchorNode))) { sl.selectAllChildren(a); sl.collapseToEnd(); }
    let put = a.ownerDocument.execCommand("insertText", false, t);
    if (!put && "value" in a) {
      const P = a.tagName === "TEXTAREA" ? V.HTMLTextAreaElement.prototype : V.HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(P, "value").set.call(a, t);
      a.dispatchEvent(new V.InputEvent("input", { bubbles: true, inputType: "insertText", data: t }));
      put = true;
    }
    first("keyup", 65);
    return { ok: !!put, url: location.href };
  }
  // 隐形浏览器:每一步都重新连一次,窗口会失焦再得焦,金山把光标从名称框拽回表格 → 放光标、写地址跟按回车在同一次连接里做(value = 地址)
  if (action === "nb_set") {
    const x = nameBox();
    if (!x) return { nb: false, url: location.href };
    x.focus({ preventScroll: true });
    const V = x.ownerDocument.defaultView;
    Object.getOwnPropertyDescriptor(V.HTMLInputElement.prototype, "value").set.call(x, String(value));
    x.dispatchEvent(new V.InputEvent("input", { bubbles: true, inputType: "insertText", data: String(value) }));
    return { nb: deepActive() === x, at: cellAt(x) || undefined, url: location.href };
  }
  // 现在选中的是哪一格(名称框里写的)
  if (action === "grid_at") {
    return { at: cellAt(nameBox()), url: location.href };
  }
  // 一次写几行几列:走粘贴事件(自己的临时容器,不碰用户的剪贴板)。飞书的粘贴会憋在正在编辑的格子里 → cells = 外面一格一格打
  if (action === "grid_paste") {
    const a = deepActive();
    // 腾讯智能表格:整片粘贴会弹「拆分为多个字段」、自己加列;Tab / Shift + 回车打进去页面会卡死→ 不打,让外面说清
    if (smart) return { grid: true, single: true, url: location.href };
    // 文字文档里的几行字也走粘贴事件:金山文字按 Shift + 回车会吞掉前后刚打的字;腾讯、谷歌文档那是软换行,几行还是同一段,设标题会一起变
    if (svgDoc(a) || capture(a) && /^docs\.(qq\.com\/doc|google\.com\/document)\//.test(location.hostname + location.pathname)) {
      const V = a.ownerDocument.defaultView, dt = clipData(V);
      dt.setData("text/plain", value && typeof value === "object" ? value.raw : String(value || ""));
      const took = !a.dispatchEvent(clipEvent(V, "paste", dt));
      // 谷歌文档收了也不拦默认动作:照「没接住」再打一遍就成双份 → 派了就算
      return took || location.hostname === "docs.google.com" ? { grid: true, doc: true, pasted: true, url: location.href } : { grid: false, url: location.href };
    }
    // 明明是表格的网址、却认不出名称框:几行字照老路(Shift + 回车)会倒着写、盖掉上面的格子 → 说清,不打
    if (!isSheet()) return capture(a) && /^(docs\.google\.com\/spreadsheets|docs\.qq\.com\/sheet|[\w.-]*(feishu\.cn|larksuite\.com|larkoffice\.com)\/sheets)\//.test(location.hostname + location.pathname)
      ? { grid: true, unknown: true, url: location.href } : { grid: false, url: location.href };
    if (isNameBox(a) || !a || a === document.body || a === document.documentElement) return { grid: true, out: true, url: location.href };
    if (!capture(a)) return { grid: false, url: location.href };
    // 选着一片时:谷歌、腾讯照样整片写;别家(金山)超出那一片的行会丢 → 不写,让外面说清
    const host = location.hostname, goog = host === "docs.google.com", qq = host === "docs.qq.com";
    const now = cellAt(nameBox()), was = window.__seeuRange || "", at = now && was.split(":")[0] === now ? was : now;      // 还停在上次选的那一片上
    if (at.includes(":") && !goog && !qq) return { grid: true, range: at, url: location.href };
    if (/(^|\.)(feishu\.cn|larksuite\.com|larkoffice\.com)$/.test(location.hostname)) return { grid: true, cells: true, url: location.href };
    // 带英文双引号的:谷歌照表格规则认引号 → 用包好的那份;腾讯原样写;金山有引号就写不全 → 一格一格打
    const v = value && typeof value === "object" ? value : { raw: String(value || "") };
    if (v.quoted !== undefined && !goog && !qq) return { grid: true, cells: true, url: location.href };
    const V = a.ownerDocument.defaultView, dt = clipData(V);
    dt.setData("text/plain", goog && v.quoted !== undefined ? v.quoted : v.raw);
    const took = !a.dispatchEvent(clipEvent(V, "paste", dt));
    return { grid: true, pasted: took, cells: !took, url: location.href };
  }
  // SeeU 操作的这几秒里,网页自己去读剪贴板一律当「没授权」:不然 Chrome 会弹「想查看剪贴板」的框、把自己带到最前面
  //   (腾讯表格收到 focus 就去读),AI 操作时也不该让网页看到用户的剪贴板。用户自己按 ⌘V 走粘贴事件,不受影响
  if (action === "awake") try {
    window.__seeuClipUntil = Date.now() + 15000;
    const P = window.Clipboard && window.Clipboard.prototype;
    if (P && !window.__seeuClip) {
      window.__seeuClip = true;
      for (const k of ["read", "readText"]) {
        const O = P[k];
        if (!O) continue;
        P[k] = function () { return Date.now() < window.__seeuClipUntil ? Promise.reject(new DOMException("Read permission denied.", "NotAllowedError")) : O.apply(this, arguments); };
      }
    }
  } catch (e) {}
  if (action === "awake") noteRange();
  if (action === "awake") return { vis: document.visibilityState, foc: value === "keys" ? refocus() : undefined, nb: isNameBox(deepActive()) || undefined, at: isNameBox(deepActive()) ? cellAt(deepActive()) : undefined,
    unshown: value === "keys" && document.visibilityState === "hidden" && window.outerWidth === 0 || undefined, url: location.href };
  if (action === "caret") {
    const a = deepActive(), cap = capture(a);
    return { editable: cap, same: cap && a === window.__seeuCaret, url: location.href };
  }
  // 读画布正文 / 整张表:给编辑器派「全选」和「复制」,内容由它写进我们自己的临时容器,**不碰用户的剪贴板**
  //   (网页真去写系统剪贴板的几个入口先接过来,读完还原)。编辑器常慢半拍才写进去 → 外面过一会儿用 copy_get 取
  // 全选着就打字会把整篇盖掉 → 内容一到手就收回选区(派 →);收不收得回都记着,外面要告诉 AI
  // 腾讯智能表格复制时把光标挪进它自己的临时框、完了不还 → 后面的按键、打字全丢。落在空处才还,用户点到别处的不抢
  const regain = C => { const a = document.activeElement; if (C && C.ed && C.ed.isConnected && (!a || a === document.body)) C.ed.focus({ preventScroll: true }); };
  const collapse = C => {
    if (!C || !C.all || C.collapsed) return;
    // 腾讯智能表格:方向键收不回全选(之后打字丢、按删除会清掉整张)→ 点一下第一格
    if (smart) {
      const c = [...document.querySelectorAll("canvas")].map(x => x.getBoundingClientRect()).sort((x, y) => y.width * y.height - x.width * x.height)[0];
      const x = c.left + Math.min(200, c.width * 0.15), y = c.top + Math.min(52, c.height * 0.15), h = document.elementFromPoint(x, y);
      if (!h || h.closest('[role=dialog],[aria-modal=true],button,input')) return;      // 被盖住了:没收回来,照实报
      for (const t of ["pointerover", "pointermove", "mousemove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"])
        h.dispatchEvent(new (t.startsWith("pointer") ? PointerEvent : MouseEvent)(t, { bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, button: 0,
          buttons: t.endsWith("down") ? 1 : 0, detail: 1, pointerType: "mouse", isPrimary: true }));
      C.collapsed = true;
      return;
    }
    regain(C);
    const a = C.ed && C.ed.isConnected ? C.ed : deepActive();
    if (!a || !a.ownerDocument.defaultView) { C.collapsed = true; return; }      // 编辑器那个嵌入页已经没了:没有选区可收
    for (const t of ["keydown", "keyup"])
      a.dispatchEvent(new a.ownerDocument.defaultView.KeyboardEvent(t, { key: "ArrowRight", code: "ArrowRight", keyCode: 39, which: 39, bubbles: true, cancelable: true, composed: true }));
    C.collapsed = true;
  };
  const copied = C => { let t = C.text || ""; try { t = C.dt.getData("text/plain") || t; } catch (e) {} return String(t); };
  if (action === "copy_end") {
    const C = window.__seeuCopy;
    if (C) { try { collapse(C); } catch (e) {} C.restore(); window.__seeuCopy = null; try { regain(C); } catch (e) {} }      // 无论如何都要还原网页的复制功能
    return { url: location.href, collapsed: !C || !C.all || !!C.collapsed };
  }
  if (action === "copy_get") {
    const C = window.__seeuCopy;
    if (!C) return err("stale", "没有正在读的内容");
    const t = copied(C);
    if (t) try { collapse(C); } catch (e) {}
    return { text: t.slice(0, 400000), total: t.length, got: !!t, wait: C.wait || C.late || undefined, unsure: C.unsure || undefined, exact: C.exact || undefined, url: location.href };
  }
  if (action === "copy_start") {           // value = true:先全选("again" = 全选按两下)
    const a = deepActive();
    if (value) refocus();
    const dialog = value && document.querySelector("canvas,svg.text-page") ? dialogOf() : undefined;
    if (dialog) return { editor: false, dialog, url: location.href };
    if (!capture(a)) return { editor: false, canvas: document.querySelectorAll("canvas").length, url: location.href };
    if (window.__seeuCopy) window.__seeuCopy.restore();
    const mac = /Mac/.test(navigator.platform), V = a.ownerDocument.defaultView;
    const C = window.__seeuCopy = { all: !!value, ed: a, dt: new V.DataTransfer(), text: "", execs: 0, human: 0 };
    // 编辑器可能在嵌入页里、写剪贴板的代码在最外层:从编辑器那一层到最外层,每一层都接
    const layers = [];
    for (let w = V; w && layers.length < 4; w = w.parent) { layers.push(w); if (w === window || w === w.parent) break; }
    const undo = [];
    const person = e => { if (e.isTrusted) C.human = Date.now(); };      // 用户自己正好在这时按键 / 点击:那一下的复制放行
    const mine = () => Date.now() - C.human > 1500;
    const copyEv = () => { const t = deepActive() || a, w = t.ownerDocument.defaultView;
      const dt = w === V ? C.dt : (C.dt = new w.DataTransfer());
      return !t.dispatchEvent(clipEvent(w, "copy", dt)); };
    for (const w of layers) {
      const d = w.document, P = w.Clipboard && w.Clipboard.prototype, ow = P && P.write, ot = P && P.writeText, ox = d.execCommand;
      const hadX = Object.prototype.hasOwnProperty.call(d, "execCommand");
      if (P) {
        P.writeText = async function (t) { if (!mine()) return ot.apply(this, arguments); C.text = String(t); };
        P.write = async function (list) { if (!mine()) return ow.apply(this, arguments);
          for (const it of list || []) if ((it.types || []).includes("text/plain")) { const b = await it.getType("text/plain"); C.text = typeof b === "string" ? b : await b.text(); } };
      }
      d.execCommand = function (c) {         // 腾讯表格:自己调一次复制命令,等复制事件来了才填内容
        if (String(c).toLowerCase() !== "copy" || !mine()) return ox.apply(d, arguments);
        if (C.execs++ < 3) copyEv();
        return true;
      };
      for (const t of ["keydown", "pointerdown", "mousedown"]) w.addEventListener(t, person, true);
      undo.push(() => {
        if (P) { P.write = ow; P.writeText = ot; }
        if (hadX) d.execCommand = ox; else delete d.execCommand;
        for (const t of ["keydown", "pointerdown", "mousedown"]) w.removeEventListener(t, person, true);
      });
    }
    let off = false;
    C.restore = () => { if (off) return; off = true; for (const f of undo) try { f(); } catch (e) {} };
    // 外面万一没来收尾:自己收选区、还原。表格要自己选好才复制的(下面 api),选好后重新计时
    const guard = ms => { clearTimeout(C.timer); C.timer = setTimeout(() => { if (!off) { C.late = C.wait; try { collapse(C); } catch (e) {} C.restore(); } }, ms); };
    guard(8000);
    const key = (k, code, n) => { for (const t of ["keydown", "keyup"]) a.dispatchEvent(new V.KeyboardEvent(t, { key: k, code, keyCode: n, which: n,
      metaKey: mac, ctrlKey: !mac, bubbles: true, cancelable: true, composed: true })); };
    // value = "again":按两下(表格第一下常只选光标所在的那一片,见 web._copy_body)
    const selectAll = () => { key("a", "KeyA", 65); if (value === "again") key("a", "KeyA", 65); };
    const grab = () => {
      key("c", "KeyC", 67);
      if (!C.execs) copyEv();
      if (copied(C)) collapse(C);          // 当场就写好的(谷歌、腾讯、多维表格):同一口气收回,用户这时打字也不会盖掉整篇
    };
    // WPS 表格藏着时,光标在数据里(或挨着数据)按 ⌘A 选区一动不动,只复制出那一格 → 用网页自带的接口选「从 A1 到最后一格」
    const api = value && window.WPSOpenApi && (window.WPSOpenApi.Application || window.WPSOpenApi);
    if (api) {
      C.wait = true;
      let picked = false;                    // 「选中」发出去没有:没发出去就没有选区可收
      guard(12000);
      (async () => {
        const s = await api.ActiveSheet;
        if (!s) return false;                // WPS 文字这类:没有工作表,照平常全选
        C.unsure = true;
        const end = String(await (await s.UsedRange).Address()).split(":").pop().replace(/\$/g, "");
        if (off) return true;
        const g = await s.Range("A1:" + end);
        if (off) return true;
        picked = true;
        await g.Select();
        C.unsure = false;
        C.exact = true;                      // 从 A1 到最后一格明确选上的,外面不用再读第二遍
        return true;
      })().catch(() => false).then(done => {
        C.wait = false;
        if (off) { if (picked) { C.collapsed = false; try { collapse(C); } catch (e) {} } return; }      // 外面已经收尾了才选好:选区也要收回来
        guard(8000);
        if (!done) selectAll();
        grab();
      });
      return { editor: true, url: location.href };
    }
    if (value) {
      // 谷歌表格的 ⌘A 是「一片 → 整张 → 原来那一格」轮着来,起点不同第一下不同(光标在 A2 时原来三遍都错过整张)
      //   → 当场就写好的编辑器,同一口气连按三下、每下抄一份,留最长的;抄完再收回选区
      let best = "", n = 0;
      for (; n < 3; n++) {
        key("a", "KeyA", 65);
        C.dt = new V.DataTransfer(); C.text = ""; C.execs = 0;
        key("c", "KeyC", 67);
        if (!C.execs) copyEv();
        const t = copied(C);
        if (!t) break;                       // 慢半拍才写的(飞书表格…):走下面老办法
        if (t.length > best.length) best = t;
      }
      if (best) {
        C.dt = new V.DataTransfer(); C.text = best; C.exact = n === 3 || undefined;
        collapse(C);
        return { editor: true, url: location.href };
      }
      if (value === "again") { key("a", "KeyA", 65); C.dt = new V.DataTransfer(); C.text = ""; C.execs = 0; grab(); }
      return { editor: true, url: location.href };
    }
    grab();
    return { editor: true, url: location.href };
  }
  // 同 pageSnapshot 里的 secretKind(注入网页跑,只能各抄一份)
  const secretKind = el => {
    if (el.tagName !== "INPUT") return "";
    const ac = (el.getAttribute("autocomplete") || "").toLowerCase();
    if (/(^|\s)cc-/.test(ac)) return "银行卡框";
    if (/new-password/.test(ac)) return "新密码框";
    if (/one-time-code/.test(ac)) return "验证码框";
    if (/^(button|submit|reset|checkbox|radio|hidden|file|image|range|color|search)$/.test(el.type)) return "";
    const t = [el.getAttribute("aria-label"), el.getAttribute("placeholder"), el.name, el.id, el.title,
      ...[...(el.labels || [])].map(l => l.textContent)].filter(Boolean).join(" ");
    if (/新密码|确认密码|重复密码|再次输入密码|new[ _-]?pass(word)?|confirm[ _-]?pass(word)?|re-?type[ _-]?pass(word)?|repeat[ _-]?pass(word)?/i.test(t))
      return "新密码框";
    if (/验证码|校验码|动态码|动态密码|短信码|一次性密码|captcha|verif(y|ication)[ _-]?code|sms[ _-]?code|one[ _-]?time[ _-]?(code|pass)|security[ _-]?code|auth(entication)?[ _-]?code|\b2fa\b|two[ _-]?factor|vcode|checkcode/i.test(t)
        || /(^|[^A-Za-z])otp(?![a-z])|Otp(?![a-z])|(^|[^A-Z])OTP(?![A-Z])/.test(t))
      return "验证码框";
    // 安全对齐:银行卡框按词认(原来只认 autocomplete="cc-…");同 seeu/ax.py SECRET_WORDS
    if (/银行卡号?|信用卡号?|储蓄卡号?|借记卡号?|持卡人|安全码|card[ _-]?(number|num|no)\b|credit[ _-]?card|debit[ _-]?card|cc[ _-]?(num|number)\b|\bcvv2?\b|\bcvc2?\b|\bcsc\b|card[ _-]?(expir|security)/i.test(t))
      return "银行卡框";
    if (el.type === "password" || /current-password/.test(ac) || /密码|口令|pass(word|code|phrase)|\bpin[ _-]?(code|码)|pin码/i.test(t)
        || /(^|[^A-Za-z])pwd(?![a-z])|Pwd(?![a-z])|(^|[^A-Z])PWD(?![A-Z])/.test(t)) return "密码框";
    return "";
  };
  // 现在有光标的框是哪一种密码类的框("" = 不是);canvas = 是不是画布编辑器的收字框
  // 往网页里插图片。图由外面一片片送进来(img_add),两种放法:
  //   img_paste = 往光标所在的编辑器派一个带图片的粘贴事件(不碰用户的剪贴板);
  //   img_arm   = 接住网页接下来 15 秒内要开的「选文件」框,直接把图给它(不弹系统的选文件框),img_state 看给了没有。
  // 都在网页自己的环境里跑;用完 img_drop 清掉
  if (action === "img_add") {
    const v = value || {};
    if (v.k === 0) window.__seeuImg = { id: v.id, parts: [], name: String(v.name || "image.png"), type: String(v.type || "image/png") };
    const I = window.__seeuImg;
    if (!I || I.id !== v.id || I.parts.length !== v.k) return err("stale", "图片没送全(页面可能刷新了),先 see 一次再试");
    I.parts.push(String(v.b64 || ""));
    return { got: I.parts.length, url: location.href };
  }
  if (action === "img_drop") { try { window.__seeuImg.po.disconnect(); } catch (e) {} window.__seeuImg = null; return { url: location.href }; }
  if (action === "img_paste" || action === "img_arm" || action === "img_state") {
    const I = window.__seeuImg;
    if (!I || I.id !== value) return err("stale", "图片没送到这一页(页面可能刷新了),先 see 一次再试");
    // 交给网页以后,网页有没有跟着上传 / 把图画出来(藏着的浏览器截不了图,给 AI 一个旁证)
    const watch = () => { I.t = performance.now(); I.up = 0; try { if (I.po) I.po.disconnect();
      I.po = new PerformanceObserver(l => { for (const e of l.getEntries())
        // 只认真正的上传(各家网址里带 upload;金山是 office/file/…/object/…)。原来连带 file、image 字样的也算,网页自己加载东西就误报「多半插上了」
        if (e.startTime >= I.t && (/^blob:/.test(e.name) && /^(img|image)$/.test(e.initiatorType) || /^(xmlhttprequest|fetch|beacon)$/.test(e.initiatorType) &&
          /upload|\/office\/file\/[^/]+\/object\//i.test(e.name.split("?")[0]))) I.up++; });
      I.po.observe({ type: "resource" }); } catch (e) {} };
    if (action === "img_state") return { up: I.up || 0, fed: I.fed || 0, refused: I.refused, armed: Date.now() < (I.until || 0), url: location.href };
    const bytes = () => { if (I.u8) return I.u8;
      const b = atob(I.parts.join("")), u = new Uint8Array(b.length);
      for (let k = 0; k < b.length; k++) u[k] = b.charCodeAt(k);
      return I.u8 = u; };
    const pack = V => { const dt = new V.DataTransfer(); dt.items.add(new V.File([bytes()], I.name, { type: I.type })); return dt; };
    if (action === "img_paste") {
      const a = deepActive(), host = location.hostname;
      if (isNameBox(a)) return { out: true, url: location.href };
      if (!a || !(a.isContentEditable || a.tagName === "TEXTAREA" || a.tagName === "INPUT" && capture(a))) return { out: true, url: location.href };
      if (secretKind(a)) return { secret: secretKind(a), url: location.href };
      // 飞书表格会拦下粘贴、却不放图→ 走它自己的「插入 → 图片」
      if (isSheet() && /(^|\.)(feishu\.cn|larksuite\.com|larkoffice\.com)$/.test(host)) return { menu: true, url: location.href };
      const V = a.ownerDocument.defaultView, dt = pack(V);
      // 谷歌表格拿粘贴里的文字跟它自己上次复制的比:读过空格子(或读完又合并过)以后它记的是空的,图片也没文字 → 当成内部粘贴,图就丢了。
      // 带一个看不见的字让两边不一样,它就照外来的图片收(只带网页代码 / 网址没用)
      if (isSheet() && /^docs\.google\.com$/.test(host)) dt.setData("text/plain", "\u200b");
      const e = clipEvent(V, "paste", dt);
      watch();
      return { took: !a.dispatchEvent(e), sheet: isSheet(), at: isSheet() ? cellAt(nameBox()) : undefined, url: location.href };
    }
    I.fed = 0; I.refused = undefined; I.until = Date.now() + 15000;
    const okType = i => { const ac = String(i.accept || "").toLowerCase().split(",").map(x => x.trim()).filter(Boolean);
      const ext = "." + I.name.toLowerCase().split(".").pop();
      return !ac.length || ac.some(x => x === "*/*" || x === "*" || x === "image/*" && /^image\//.test(I.type) || x === I.type || x === ext || x === "image/jpg" && I.type === "image/jpeg" || x === ".jpeg" && ext === ".jpg" || x === ".jpg" && ext === ".jpeg"); };
    // 每次都重新看 window.__seeuImg:同一页再插一张时,换上去的函数不用重装
    const feed = i => { const J = window.__seeuImg;
      if (!J || J.fed || !(Date.now() < (J.until || 0))) return false;
      if (i.webkitdirectory || !J.ok(i)) { J.refused = i.webkitdirectory ? "要的是文件夹" : "只收 " + String(i.accept).slice(0, 60); return true; }
      J.fed = 1; J.watch();
      // 等网页把「选好了」的监听挂上再给(有的是先弹框、后挂)
      setTimeout(() => { try { i.files = J.pack(i.ownerDocument.defaultView || window).files;
        const E = (i.ownerDocument.defaultView || window).Event;
        i.dispatchEvent(new E("input", { bubbles: true })); i.dispatchEvent(new E("change", { bubbles: true })); } catch (x) { J.fed = 0; J.refused = String(x).slice(0, 80); } }, 50);
      return true; };
    I.pack = pack; I.ok = okType; I.watch = watch;
    const hook = w => { try {
      if (w.__seeuFileHook) return;
      w.__seeuFileHook = true;
      const P = w.HTMLInputElement.prototype;
      for (const k of ["click", "showPicker"]) { const O = P[k]; if (O) P[k] = function () { if (this.type === "file" && feed(this)) return; return O.apply(this, arguments); }; }
      w.document.addEventListener("click", e => { const t = e.composedPath ? e.composedPath()[0] : e.target;
        if (t && t.tagName === "INPUT" && t.type === "file" && feed(t)) e.preventDefault(); }, true);
      if (w.showOpenFilePicker) { const O = w.showOpenFilePicker;
        w.showOpenFilePicker = function () { const J = window.__seeuImg;
          if (!J || J.fed || !(Date.now() < (J.until || 0))) return O.apply(this, arguments);
          J.fed = 1; J.watch();
          const f = J.pack(w).files[0];
          return Promise.resolve([{ kind: "file", name: f.name, getFile: async () => f, queryPermission: async () => "granted", requestPermission: async () => "granted" }]); }; }
    } catch (e) {} };
    hook(window);
    for (const f of document.querySelectorAll("iframe")) { try { if (f.contentWindow && f.contentWindow.document) hook(f.contentWindow); } catch (e) {} }
    return { armed: true, url: location.href };
  }
  if (action === "focus_kind") {
    const a = deepActive();
    return { kind: a && a.tagName ? secretKind(a) : "", canvas: capture(a), tag: a ? a.tagName : "", url: location.href };
  }
  const els = window.__seeuEls || [];
  let el = els[i];
  if (!el) return err("stale", "没有这个编号,先重新看一次页面");
  // Notion 清空 / 写字后可能把这一段整个换成新的节点 → 按段落编号找回同一段(只在同一次打字里)
  const Ed = window.__seeuEd;
  if (!el.isConnected && Ed && Ed.i === i && Ed.el === el && /^(type|reread|ed_del|ed_commit|ed_prep)$/.test(action)) {
    let n = Ed.id ? document.querySelector('[data-block-id="' + CSS.escape(Ed.id) + '"] [contenteditable=true]') : null;
    if (!n && action === "reread" && Ed.same === 0 && String(value || "").trim()) {
      // 粘贴多行后连段落编号都换了 → 找内容就是刚写的那一段;恰好一段、而且写之前没有这样的段落才认(不然会认到别的段落)
      const L = [...document.querySelectorAll("[data-block-id] [contenteditable=true][role=textbox]")].filter(x => x.innerText.replace(/\s+/g, "") === String(value).replace(/\s+/g, ""));
      if (L.length === 1) n = L[0];
    }
    if (n) {
      if (window.__seeuOld && window.__seeuOld.el === el) window.__seeuOld.el = n;
      el = els[i] = Ed.el = n;
    }
  }
  if (!el.isConnected) return err("stale", "这个控件已经不在页面上了(页面变了),先重新看一次");
  // 控件可能在同源嵌入页里:选区、插入文字、取值设置器、可视区都用它自己那一页的;位置加上嵌入页的偏移换成整页的
  // 取不到(测试里的假控件、没有网页的环境)就当在最外层这一页,不出错
  const D = el.ownerDocument || (typeof document !== "undefined" ? document : null);
  const W = (D && D.defaultView) || (typeof window !== "undefined" ? window : globalThis);
  const offOf = () => { let x = 0, y = 0;
    try { for (let w = W; w && typeof window !== "undefined" && w !== window && w.frameElement; w = w.parent) {
      const fe = w.frameElement, q = fe.getBoundingClientRect(); x += q.x + fe.clientLeft; y += q.y + fe.clientTop; } } catch (e) {}
    return { x, y }; };
  let off = offOf();
  const kind = secretKind(el);
  if (kind) return err("refused", kind + ",SeeU 不碰(这一步请你自己来)");
  const box = (el.__seeuInput && el.__seeuInput.isConnected) ? el.__seeuInput : el;   // 透明勾选框:清单里是外层 label,状态看里面的 input
  const isBody = /^(canvas|svg)$/i.test(el.tagName) && window.__seeuCanvas === el;
  if (!isBody) el.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });      // 横向原来也滚到正中,Notion 整页被挪到侧边栏底下、刷新才好 → 看不见才滚
       // 网站开了平滑滚动时,藏着的页面根本滚不动、露着的也要等
  off = offOf();                           // 外层也可能滚了     // 画布正文不滚动页面
  const r = el.getBoundingClientRect();
  const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
  // has:打字后「整段字在不在框里」在网页里比完只回对错(原来只回前 200 字让外面比,超过 200 字就误报没生效,AI 重打出重复内容)
  const typing0 = action === "type" || action === "reread";
  const notionTitle = !!el.isContentEditable && el.tagName === "H1" && !!el.closest("[data-block-id].notion-page-block,[data-block-id].notion-collection_view_page-block");
  // 可编辑区一律读显示的字(语雀给正文 div 挂了个空的 value,原来读成空的、误报没写进去);li 的 value 是序号
  // 表情用小图片显示的编辑器(Windows 上的 Notion,img.alt = 表情):innerText 里没有它 → 比对不上,误报「没写进去」、叫 AI 重写
  const withEmoji = e => { if (![...e.querySelectorAll("img[alt]")].some(x => /\p{Extended_Pictographic}/u.test(x.alt))) return e.innerText;
    let t = "";                              // 按顺序拼:字、表情、换行(比对时空白当成一样)
    const go = n => { for (const c of n.childNodes) {
      if (c.nodeType === 3) t += c.data;
      else if (c.nodeType === 1) { if (c.tagName === "IMG") t += (c.alt || "").length <= 16 ? c.alt : ""; else if (c.tagName === "BR") t += "\n"; else { if (/^(DIV|P|LI|H[1-6])$/.test(c.tagName) && t) t += "\n"; go(c); } } } };
    go(e);
    return t; };
  const full = () => /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(el.tagName) || (!el.isContentEditable && "value" in el && el.tagName !== "LI") ? String(el.value)
    : (el.isContentEditable ? withEmoji(el) : undefined);
  // v2.0.0:比对时换行、各种空白(含编辑器塞的零宽字符)当成一样 —— 飞书读回把换行变成空格,原来整段对不上就误报没写进去
  // 零宽字符直接删掉(原来换成空格,读回带零宽字符的就对不上);只有空白的字不走宽松比对(压完是空串,怎么比都「对」)
  const sq = t => String(t).replace(/[\u200b\u200c\u200d\u2060\ufeff]/g, "").replace(/[\s\u00a0]+/g, " ").trim();
  // v2.0.0:画布做的表格(飞书表格、腾讯文档这类)改的只是网页里的值,编辑器不认 → 打字结果不能算已核实
  // 只在往框里打字时判(选下拉框不判);读不出来当没有
  const typing = () => (action === "type" || action === "reread") && el.tagName !== "SELECT";
  // 看得见的普通输入框(input / textarea)不按「画布页」判 —— 背景有大画布动画的登录页、表单页,字其实进了框;
  // 飞书 / 腾讯的编辑栏是可编辑 div 照判,藏着的格子编辑框靠 offscreen 判
  const plainBox = () => { if (!(el.tagName === "INPUT" || el.tagName === "TEXTAREA") || offscreen()) return false;
    try { const cs = getComputedStyle(el);   // 透明 / 隐藏 / 被裁掉的(画布表格常这样藏接收输入的框)不算看得见
      return Number(cs.opacity) > 0.05 && cs.visibility === "visible" && !/rect\(\s*0/.test(cs.clip) && !/inset\(\s*(50%|100%)/.test(cs.clipPath);
    } catch (e) { return false; } };
  // 表格页上的批注框、评论框是看得见的可编辑区,不是画布的收字框(原来一律说「没确认」)。只认外层标着 comment / 批注的:
  //   表格上方的公式栏也是看得见的可编辑区,按编号写进去编辑器不理,照旧不算
  const noteBox = () => { if (!el.isContentEditable || offscreen()) return false;
    try {
      if (Number(getComputedStyle(el).opacity) <= 0.05) return false;
      const N = /comment|annotation|评论|批注/i;
      for (let p = el, k = 0; p && k < 10 && p !== D.body; p = p.parentElement, k++) {
        const q = p.getBoundingClientRect();
        if (q.width * q.height > W.innerWidth * W.innerHeight * 0.5) return false;
        if (N.test([p.id, p.getAttribute("class"), p.getAttribute("aria-label"), p.getAttribute("placeholder"), p.getAttribute("data-placeholder")].join(" "))) return true;
      }
    } catch (e) {}
    return false; };
  const canvasPage = () => { try { return [...document.querySelectorAll("canvas")].some(c => {
    const q = c.getBoundingClientRect();
    const w = Math.max(0, Math.min(q.right, innerWidth) - Math.max(q.left, 0)), h = Math.max(0, Math.min(q.bottom, innerHeight) - Math.max(q.top, 0));
    return w * h >= innerWidth * innerHeight * 0.3;
  }); } catch (e) { return false; } };
  const offscreen = () => { try { const q = el.getBoundingClientRect();
    return q.width < 2 || q.height < 2 || q.right <= 0 || q.bottom <= 0 || q.left >= W.innerWidth || q.top >= W.innerHeight; } catch (e) { return false; } };
  // 藏着的收字框(网页代码编辑器 vscode.dev 这类):框在屏幕上,但本身透明 / 字是透明的 / 被藏起来,
  //   编辑器自己画字、只从这个框里取输入 —— 读回框里的值对上了,编辑器实际会丢字。只判 input / textarea
  const ghost = () => { if (!(el.tagName === "INPUT" || el.tagName === "TEXTAREA")) return false;
    try { const cs = getComputedStyle(el);
      const alpha = c => { const m = /rgba?\(([^)]*)\)/.exec(c || ""); if (!m) return 1; const p = m[1].split(/[,\/\s]+/).filter(Boolean); return p.length >= 4 ? parseFloat(p[3]) : 1; };
      return Number(cs.opacity) <= 0.05 || cs.visibility !== "visible" || /rect\(\s*0/.test(cs.clip) || /inset\(\s*(50%|100%)/.test(cs.clipPath)
        || alpha(cs.color) <= 0.05;
    } catch (e) { return false; } };
  // 「清空再写」后剩下的字跟写之前的旧字对得上 = 旧字没清掉(编辑器自己带的字数、提示语不算)
  const leftOver = () => {
    const now = sq(full()), v = sq(value), o = window.__seeuOld && window.__seeuOld.el === el ? window.__seeuOld.t : "", at = now.indexOf(v);
    if (!o || at < 0 || now.length <= v.length + 1) return false;
    const rest = (now.slice(0, at) + " " + now.slice(at + v.length)).trim();
    return rest.length > 1 && !v.includes(rest) && (o.includes(rest) || rest.includes(o) || (rest.length >= 4 && (o.includes(rest.slice(0, 4)) || o.includes(rest.slice(-4)))));
  };
  const state = () => ({ value: full() === undefined ? undefined : full().slice(0, 200),
    has: (typing0 && typeof value === "string" && full() !== undefined) ? (full().includes(value) || (sq(value) !== "" && sq(full()).includes(sq(value)))) : undefined,
    canvas: typing() && !plainBox() && !noteBox() ? (canvasPage() || undefined) : undefined,
    offscreen: typing() ? (offscreen() || undefined) : undefined,
    ghost: typing() ? (ghost() || undefined) : undefined,
    // nl = 字都在、只是换行没了(几行并成一行);extra = 「清空再写」后框里还有别的字(旧字没清掉)。只判可编辑区
    nl: typing() && el.isContentEditable && typeof value === "string" && /\n/.test(value.trim()) && !sq(full()).includes(sq(value)) &&
      sq(full()).replace(/ /g, "").includes(sq(value).replace(/ /g, "")) || undefined,
    // Notion 页面标题:存上了浏览器标签的标题会跟着变,没变 = 只改了页面上的字
    unsaved: typing() && notionTitle && mode === "replace" && typeof value === "string" && sq(value) !== "" && !sq(document.title).includes(sq(value)) || undefined,
    extra: typing() && el.isContentEditable && mode === "replace" && typeof value === "string" && sq(value) !== "" && leftOver() || undefined,
    focused: action === "click" ? deepActive() === el || undefined : undefined,
    // 可编辑区里面的链接、按钮也会继承「可编辑」,它们不是输入框(没反应时要能升级成真点击)
    field: action === "click" ? (el.isContentEditable && el.hasAttribute("contenteditable") && !/^(A|BUTTON)$/.test(el.tagName) &&
      !/^(button|link|menuitem|tab|option|checkbox|radio|switch)$/.test(el.getAttribute("role") || "")) || el.tagName === "TEXTAREA" || (el.tagName === "INPUT" &&
      !/^(checkbox|radio|button|submit|reset|file|range|color|image|hidden)$/.test(el.type)) || undefined : undefined,
    checked: (box.type === "checkbox" || box.type === "radio") ? box.checked : undefined, url: location.href,
    rect: [Math.round(r.x + off.x), Math.round(r.y + off.y), Math.round(r.width), Math.round(r.height)] });
  const fire = (type, Ctor) => el.dispatchEvent(new Ctor(type, { bubbles: true, cancelable: true, composed: true,
    clientX: cx, clientY: cy, button: 0, buttons: type.endsWith("down") ? 1 : 0, pointerType: "mouse", isPrimary: true }));
  const click = () => {
    fire("pointerover", PointerEvent); fire("mouseover", MouseEvent);
    fire("pointerdown", PointerEvent);
    // 网页拦了 mousedown = 不让光标离开正文(编辑器的工具栏都这样)→ 跟真人点一样不挪光标;原来硬挪到按钮上,接着按的键全丢(语雀)
    if (fire("mousedown", MouseEvent) && el.focus) el.focus({ preventScroll: true });
    fire("pointerup", PointerEvent); fire("mouseup", MouseEvent);
    fire("click", MouseEvent);
  };
  // 点之前开始数页面改动(增删节点、改属性、改字),外面点完读 "mut":一点改动都没有 = 页面没理这一下
  //   (腾讯文档「新建 → 表格」这类只认真人点击的按钮),同一个再点时外面改用真点击
  // 记下网页真收到的点击(isTrusted)落在哪
  const hookDown = () => { if (window.__seeuDownHook) return;
    window.__seeuDownHook = true;
    const rec = e => { if (e.isTrusted) window.__seeuDown = { x: e.clientX, y: e.clientY }; };
    addEventListener("pointerdown", rec, true); addEventListener("mousedown", rec, true); };
  const arm = () => { try {
    if (window.__seeuMutObs) window.__seeuMutObs.disconnect();
    window.__seeuMut = 0;
    window.__seeuMutObs = new MutationObserver(l => { window.__seeuMut += l.length; });
    window.__seeuMutObs.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
    if (D && D !== document) window.__seeuMutObs.observe(D, { subtree: true, childList: true, attributes: true, characterData: true });
    const o = window.__seeuMutObs;          // 20 秒后自己停(数到的数留着),别在用户的页面上一直挂着
    setTimeout(() => { try { o.disconnect(); } catch (e) {} }, 20000);
  } catch (e) { window.__seeuMut = -1; } };
  if (isBody) {       // 画布正文:不滚动页面,点看得见部分的正中;现在被弹框、按钮盖住就不点
    // 盖在画布上的整层(跟画布差不多大):里面别处的提示字(腾讯空白文档的「请输入正文」)不算挡住这一点;里面有弹框、按钮的照旧算
  const layerText = (n, area) => { const z = n.getBoundingClientRect();
    if (z.width * z.height < area * 0.6 || n.querySelector('[role=dialog],[aria-modal=true],button,input,a[href]')) return !!(n.innerText || "").trim();
    return [...n.childNodes].some(k => k.nodeType === 3 && k.data.trim()); };
  // 真火狐(飞书):插的图表 / 图片正好浮在正中,整块正文就列不出来了 → 正中是编辑器里浮着的小块时,换旁边四个点再试;弹框、菜单挡着的照旧算挡住
  const floats = c => { try {
    const q = c.getBoundingClientRect(), l = Math.max(q.left, 0), t = Math.max(q.top, 0), w = Math.min(q.right, innerWidth) - l, h = Math.min(q.bottom, innerHeight) - t;
    let p = document.elementFromPoint(l + w / 2, t + h / 2), top = null;
    if (!p || p === c || p.closest('[role=dialog],[aria-modal=true],[role=menu],[role=listbox],[contenteditable=true],[contenteditable=""]')) return false;
    for (let k = 0; p && p !== document.body && k < 14; p = p.parentElement, k++) { if (p.contains(c)) return !!top && !top.querySelector("input:not([type=hidden]),textarea,select,form"); const z = p.getBoundingClientRect(); if (z.width > 1 && z.height > 1 && z.width * z.height < w * h * 0.5) top = p; }
    return false;
  } catch (e) { return false; } };
  // 旁边那点落在弹框的遮罩上也不算(没写 role 的弹框:遮罩 + 面板):遮罩有底色;或者它跟正中那块同在一个不含画布的外层里
  const mask = (c, h) => { if (h === c) return false;
    const g = getComputedStyle(h), m = /rgba?\(([^)]*)\)/.exec(g.backgroundColor || ""), v = m ? m[1].split(/[,\/\s]+/).filter(Boolean) : [];
    if (m && (v.length < 4 || parseFloat(v[3]) > 0.02) || /blur/.test(g.backdropFilter || "")) return true;
    const q = c.getBoundingClientRect(), x = (Math.max(q.left, 0) + Math.min(q.right, innerWidth)) / 2, y = (Math.max(q.top, 0) + Math.min(q.bottom, innerHeight)) / 2;
    let p = document.elementFromPoint(x, y); while (p && !p.contains(h)) p = p.parentElement;
    return !!p && p !== h && !p.contains(c); };
  const canvasSpot = c => { const p = canvasAt(c, 0.5, 0.5); if (p || !floats(c)) return p;
    for (const [a, b] of [[0.2, 0.2], [0.8, 0.2], [0.2, 0.8], [0.8, 0.8]]) { const r = canvasAt(c, a, b); if (r && !mask(c, r.hit)) { r.moved = true; return r; } }
    return null; };
  const canvasAt = (c, fx, fy) => { try {
      const q = c.getBoundingClientRect(), l = Math.max(q.left, 0), t = Math.max(q.top, 0);
      const w = Math.min(q.right, innerWidth) - l, h = Math.min(q.bottom, innerHeight) - t;
      if (w <= 0 || h <= 0 || w * h < innerWidth * innerHeight * (/svg/i.test(c.tagName) ? 0.15 : 0.3)) return null;
      const cs = getComputedStyle(c);
      if (cs.visibility === "hidden" || cs.display === "none" || +cs.opacity === 0) return null;
      const x = l + w * fx, y = t + h * fy, hit = document.elementFromPoint(x, y);
      if (!hit) return null;
      if (hit !== c) {
        if (hit === document.body || hit === document.documentElement || /^(IMG|VIDEO|PICTURE|IFRAME|OBJECT|EMBED)$/.test(hit.tagName) || hit.closest("svg") && hit.closest("svg") !== c) return null;
        // 压在画布上的小编辑框(表格正在选中的那一格)算画布自己的
      const ed = hit.closest('[contenteditable=true],[contenteditable=""]'), er = ed && ed.getBoundingClientRect();
      const cell = !!er && er.width * er.height < w * h * 0.1;
      if (!cell && (layerText(hit, w * h) || hit.closest('a[href],button,input,select,textarea,[role=button],[role=dialog],[aria-modal=true],[contenteditable=true],[contenteditable=""]'))) return null;
      if (cell) return { x, y, hit, rect: [l, t, w, h], ed };
        let near = false;
        for (let p = hit, k = 0; p && p !== document.body && k < 6 && !near; p = p.parentElement, k++) near = p.contains(c);
        if (!near) return null;
      }
      return { x, y, hit, rect: [l, t, w, h] };
    } catch (e) { return null; } };
    if (action !== "click" && action !== "probe") return err("bad_target", "画布正文不能按编号打字:先 seeu_tap 点它放光标,再不带编号打字(发按键)");
    const p = canvasSpot(el);
    if (!p) return err("covered", "画布正文现在被别的东西盖住了(弹框、菜单这类)或滚出去了,没点;先 see 一次");
    // 腾讯智能表格:正中常是空白,点了光标也进收字框、却没选中格子,接着打的字全丢 → 一律点第一格
    if (smart && value !== "peek") { value = "tl"; p.ed = null; }
    if (value === "tl") {                  // 正中是空白的表(行少的多维表格)→ 点左上角第一格附近
      p.x = p.rect[0] + Math.min(200, p.rect[2] * 0.15); p.y = p.rect[1] + Math.min(52, p.rect[3] * 0.15);
      const h = document.elementFromPoint(p.x, p.y);
      if (!h || !(h === p.hit || h === el || p.hit.contains(h) && !(h.innerText || "").trim())) return err("covered", "那个位置上是别的东西,没点");
      p.hit = h;
    }
    if (action === "probe" && value === "peek") return { x: p.x, y: p.y, url: location.href };
    if (action === "probe") { arm(); hookDown(); window.__seeuCaret = deepActive(); window.__seeuDown = null; return { x: p.x, y: p.y, tl: value === "tl" || undefined, moved: p.moved, ow: outerWidth, oh: outerHeight, iw: innerWidth, ih: innerHeight, scx: screenX, scy: screenY,
      sx: screenX + (outerWidth - innerWidth), sy: screenY + (outerHeight - innerHeight), dpr: devicePixelRatio, vis: document.visibilityState, url: location.href }; }
    window.__seeuCaret = deepActive();
    arm();
    const tl = value === "tl" || undefined;
    if (p.ed && value !== "tl") { p.ed.focus(); return { url: location.href, x: p.x, y: p.y }; }      // 正中就是正在选中的那一格
    for (const t of ["pointerover", "pointermove", "mousemove", "pointerdown", "mousedown", "pointerup", "mouseup", "click"])
      p.hit.dispatchEvent(new (t.startsWith("pointer") ? PointerEvent : MouseEvent)(t, { bubbles: true, cancelable: true, composed: true,
        clientX: p.x, clientY: p.y, button: 0, buttons: t.endsWith("down") ? 1 : 0, detail: 1, pointerType: "mouse", isPrimary: true }));
    return { url: location.href, x: p.x, y: p.y, tl, moved: p.moved };
  }
  if (action === "click") { arm(); click(); return state(); }
  // 右键(网页自己的右键菜单)/ 悬停(悬停才出现的按钮)。prevented = 网页接住了右键(有自己的菜单);
  //   没接住的页面外面不再发真右键(会弹出浏览器自带的菜单)
  if (action === "context") {
    arm();
    fire("pointerdown", PointerEvent);
    const ev = new MouseEvent("contextmenu", { bubbles: true, cancelable: true, composed: true, clientX: cx, clientY: cy, button: 2, buttons: 2 });
    const notPrevented = el.dispatchEvent(ev);
    return Object.assign(state(), { prevented: !notPrevented });
  }
  if (action === "hover") {
    arm();
    for (const t of ["pointerover", "pointerenter", "mouseover", "mouseenter", "pointermove", "mousemove"])
      fire(t, t.startsWith("pointer") ? PointerEvent : MouseEvent);
    return state();
  }
  // 真点击按位置点,那一点最上面得是它自己、它里面的东西、包着它的那层(或它的 label);嵌入页一层层往里找
  const onTop = (px, py) => { try {
    let d = document, x = px, y = py, h = null;
    for (let k = 0; k < 4; k++) {
      h = d.elementFromPoint(x, y);
      if (!h) return false;
      if (h === el || el.contains(h)) return true;
      let d2 = null;
      if (/^I?FRAME$/.test(h.tagName) && D !== d) { try { d2 = h.contentDocument; } catch (e) { d2 = null; } }
      if (!d2) break;
      const q = h.getBoundingClientRect();
      x -= q.x + h.clientLeft; y -= q.y + h.clientTop; d = d2;
    }
    return (h.contains(el) && h !== d.body && h !== d.documentElement) || (h.closest && h.closest("label") && h.closest("label").control === el);
  } catch (e) { return false; } };
  const spot = (px, py) => {
    // ① 回传这一页是不是正显示着(后面的标签页 / 最小化 = hidden,真点击会落到别的页面上,外面不点);
    // ② 记下之后收到的真点击(isTrusted)落在哪,外面点第二下前核对第一下有没有点偏
    window.__seeuDown = null;
    hookDown();
    // 在嵌入页里的,点击只发给那一页 → 那一页也挂上,位置换算成整页的
    try {
      const V = D && D !== document ? D.defaultView : null;
      if (V && !V.__seeuDownHook) {
        V.__seeuDownHook = true;
        const ox = off.x, oy = off.y, recF = e => { if (e.isTrusted) window.__seeuDown = { x: e.clientX + ox, y: e.clientY + oy }; };
        V.addEventListener("pointerdown", recF, true); V.addEventListener("mousedown", recF, true);
      }
    } catch (e) {}
    return { x: px, y: py, ow: outerWidth, oh: outerHeight, iw: innerWidth, ih: innerHeight, scx: screenX, scy: screenY,
      sx: screenX + (outerWidth - innerWidth), sy: screenY + (outerHeight - innerHeight),
      dpr: devicePixelRatio, vis: document.visibilityState, url: location.href };
  };
  if (action === "probe") {           // v2.0.0:真点击前要的位置(点在提示行左边一点、竖直居中)
    // value = "center" 点控件正中(按钮的真点击);默认点在左边一点(提示行)
    // 折成两行的链接:外框正中常是旁边的字 → 用最宽那一段的正中
    // value = "peek" 同 center,只看够不够得着:不重新数改动、不清收到的点击(原来点完再量一次就把计数清零,误报「没反应」)
    const peek = value === "peek", ctr = value === "center" || peek;
    const q0 = ctr ? [...el.getClientRects()].sort((a, b) => b.width - a.width)[0] || r : r;
    if (ctr && el.getClientRects().length > 1) {
      const x1 = off.x + q0.x + q0.width / 2, y1 = off.y + q0.y + q0.height / 2;
      if (onTop(x1, y1)) { if (peek) return { x: x1, y: y1, url: location.href }; arm(); return spot(x1, y1); }
    }
    let px = off.x + (ctr ? r.x + r.width / 2 : r.x + Math.min(20, r.width / 2)), py = off.y + r.y + r.height / 2;
    // 横向只滚到看得见(见上面 scrollIntoView):贴着边、压在冻结列或箭头底下时,把它外面那个能横着滚的框滚到让它居中(只动真能滚的,不动 overflow: hidden 的)
    if (ctr && !peek && (px < 0 || px >= innerWidth || !onTop(px, py))) {      // peek 只看不动:点完再看一眼时滚了,会把刚弹出的菜单滚没
      for (let p = el.parentElement; p; p = p.parentElement) {
        if (p.scrollWidth <= p.clientWidth + 1 || !/auto|scroll/.test(W.getComputedStyle(p).overflowX)) continue;
        const a = p.getBoundingClientRect(), b = el.getBoundingClientRect();
        const was = p.scrollLeft, go = x => p.scrollTo({ left: x, behavior: "instant" });
        go(was + b.x + b.width / 2 - (a.x + a.width / 2));
        const z = el.getBoundingClientRect(); px = off.x + z.x + z.width / 2; py = off.y + z.y + z.height / 2;
        if (px < 0 || px >= innerWidth || !onTop(px, py)) go(was);      // 滚了也够不着(弹框挡着):放回原处,别把用户的表格挪走
        break;
      } }
    if (ctr && (px < 0 || py < 0 || px >= innerWidth || py >= innerHeight)) return err("covered", "没能把它滚到看得见的地方,按位置点不了;先 see 一次再试");
    if (ctr && !onTop(px, py)) return err("covered", "要点的位置上现在是别的东西(弹框、悬浮按钮,或别的网站嵌进来的小网页),没点;先 see 一次");
    if (peek) return { x: px, y: py, url: location.href };
    if (ctr) arm();
    return spot(px, py);
  }
  if (action === "focus") { el.focus(); return state(); }
  if (action === "check") {           // value = true/false:想要的勾选状态,已经是就不动
    const want = value !== false && value !== "false";
    const cur = (box.type === "checkbox" || box.type === "radio") ? box.checked : el.getAttribute("aria-checked") === "true";
    if (cur !== want) {
      // 透明勾选框用外层代表:外层是 label 就点外层(浏览器会切里面的框);不是 label 就直接点里面的框
      // (点击照样冒泡给外层的处理;不先点外层再补,免得异步更新的框架切两次)
      if (box !== el && el.tagName !== "LABEL") box.click();
      else click();
    }
    return state();
  }
  // 往下拉框「打字」= 按选项文字(或值)选上(原来走输入框的写值,报 HTMLInputElement setter 错,AI 只能让用户点)
  const pickOption = () => {
    // 灰掉的下拉框选了也不算数;多选框写 value 会清掉别的已选项 → 都不做
    if (el.disabled) return err("bad_target", "这个下拉框是灰的(现在不能选)");
    if (el.multiple) return err("bad_target", "这是多选列表,SeeU 不替你改(会把别的已选项清掉),这一步请你自己来");
    const v = String(value == null ? "" : value).trim(), lv = v.toLowerCase(), opts = [...el.options].filter(o => !o.disabled);
    // 先比文字(全等 → 不分大小写),最后才比值(值是编号的网站,「1」别先对上值为 1 的「10」);
    // 「包含」只在恰好一项对上时选,几项都包含就不猜、列出来让 AI 说清;按下标选(值重复的选项不会选到别的同值项)
    const exact = opts.find(o => o.text.trim() === v) || opts.find(o => o.text.trim().toLowerCase() === lv);
    const byVal = exact ? undefined : opts.find(o => o.value === v);
    const part = exact || byVal || !v ? [] : opts.filter(o => o.text.includes(v));
    if (part.length > 1) return err("not_found", "下拉框里有几项都包含「" + v.slice(0, 40) + "」,说清是哪一项(照选项的字原样写):" +
      part.map(o => o.text.trim().slice(0, 40)).slice(0, 10).join(" / "));
    const opt = exact || byVal || part[0];
    if (!opt) return err("not_found", "下拉框里没有「" + v + "」,可选:" + opts.map(o => o.text.trim()).filter(Boolean).slice(0, 30).join(" / "));
    el.focus();
    el.selectedIndex = opt.index;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    const now = el.options[el.selectedIndex];
    return Object.assign(state(), { value: now ? now.text.trim().slice(0, 200) : "", has: now === opt, selected: now ? now.text.trim() : "",
      fuzzy: !exact });   // 按值、按包含选上的都算 fuzzy:回执写明选的是哪项
  };
  if (action === "select") {          // value = 选项文字或值
    if (el.tagName !== "SELECT") return err("bad_target", "这不是下拉框");
    return pickOption();
  }
  if (action === "type" && el.tagName === "SELECT") return pickOption();
  // 自己记光标的网页编辑器。Notion:脚本选中后要等它反应过来(外面停一下)再写,同一口气写的字只改了页面、没存上;
  //   语雀:脚本选中它不理,只认按键 —— 派 ⌘A(追加再派 →)它会接住,然后走粘贴事件(换行也在)
  const edKind = !el.isContentEditable ? "" : el.closest(".ne-engine") ? "yuque" : el.closest("[data-block-id].notion-selectable") ? "notion"
    : /bitable-text-editor|BITABLE_EDITOR/.test(String(el.className)) ? "bitable" : "";
  const putCaret = () => {
    const sel = W.getSelection(), rg = D.createRange();
    rg.selectNodeContents(el);
    if (mode !== "replace") rg.collapse(false);
    sel.removeAllRanges();
    sel.addRange(rg);
  };
  const pasteText = t => {
    const dt = clipData(W);
    dt.setData("text/plain", t);
    return !el.dispatchEvent(clipEvent(W, "paste", dt, false));
  };
  // 页面没真拿到焦点(浏览器被盖着、在别的桌面)时,focus() / blur() 不发通知,编辑器不知道光标来过、走了(飞书多维表格的卡片就不收字)→ 补发
  const tell = (...ts) => { if (document.hasFocus()) return;
    for (const t of ts) try { el.dispatchEvent(new W.FocusEvent(t, { bubbles: t === "focusin" || t === "focusout", composed: true })); } catch (e) {} };
  if ((action === "ed_prep" || action === "type") && el.isContentEditable) {
    // 外框:里面一段一段单独可编辑(Notion、飞书的整页外框);别家里面只有几个单独可编辑的格子(表格、图注)不算,但清空会连它们一起清
    const inner = [...el.querySelectorAll('[contenteditable]:not([contenteditable="false"]):not([contenteditable="inherit"])')].filter(x => x.isContentEditable);
    const blocks = inner.some(x => x.closest("[data-block-id]") && x.closest("[data-block-id]") !== el.closest("[data-block-id]") || x.matches(".zone-container"));
    const within = inner.filter(x => !inner.some(y => y !== x && y.contains(x))).reduce((a, x) => a + sq(x.innerText).length, 0);
    if (blocks || (mode === "replace" && !sure && inner.length && within * 2 >= sq(el.innerText).length && within > 0))
      return err("bad_target", "这是整页的外框,里面一段一段各有编号,往要写的那一段打字(写外框会把整页清掉)");
  }
  // 整篇正文是一个框的编辑器(语雀、各种富文本框)里已经有内容时,「清空再写」= 清掉整篇 → 默认不清,要说清才换
  if (action === "ed_prep" && value !== "go" && el.isContentEditable) {
    window.__seeuOld = { el, t: sq(full()) };
    // 飞书文档:连着的几行正文是同一个框(一行一个 .ace-line)→ 有两行以上带字的就是「整片正文」,跟语雀一样默认不清(悄悄清掉了整片)
    const zone = el.closest(".zone-container"), many = !!zone && [...zone.querySelectorAll(".ace-line")].filter(x => sq(x.innerText)).length >= 2;
    const one = edKind === "notion" || edKind === "bitable" || !!zone && !many;      // 一段一段的,换掉的只是这一段
    const t = sq(full()), lines = String(full()).split("\n").filter(x => x.trim()).length;
    // 图片、表格、视频也是内容(只贴了截图的草稿);小表情图不算
    const media = [...el.querySelectorAll("img,table,video")].some(x => { const z = x.getBoundingClientRect(); return x.tagName !== "IMG" || z.width >= 40 || z.height >= 40; });
    if (mode === "replace" && !sure && !one && (media || (edKind === "yuque" || many ? t.length > 0 : t.length > 200 || lines >= 6)))
      return err("has_content", "这里已经有内容(约 " + t.length + " 个字),直接写会清掉整篇,所以没写。要接在后面写:mode = append;用户确实要整篇替换:mode = replace_all。邮件里下面是签名 / 引用时先问用户写在哪");
  }
  const slow = document.visibilityState === "hidden" || undefined;      // 藏着 / 后台标签:网页的定时器被降到约 1 秒一次,外面多等一会儿
  if (action === "ed_prep") {          // 打字前先把光标放好,外面停一下再发 type
    if (!el.isContentEditable) return { ce: false };
    const b = el.closest("[data-block-id]");
    if (value !== "go") window.__seeuEd = { i, el, id: edKind === "notion" && b ? b.getAttribute("data-block-id") : "",
      same: edKind === "notion" ? [...document.querySelectorAll("[data-block-id] [contenteditable=true][role=textbox]")].filter(x => x.innerText.replace(/\s+/g, "") === String(value || "").replace(/\s+/g, "")).length : 1 };
    // Notion 以为窗口没焦点时(后台标签、藏着的浏览器)改页面标题它不认:字在页面上、没存。补发一次窗口的 focus 事件它就认;
    //   发完要停一下再选中(同一口气选中会被它收掉,旧字清不掉)→ 外面隔一会儿再来第二趟(value = "go")
    if (edKind === "notion" && value !== "go") { W.dispatchEvent(new W.Event("focus"));
      if (notionTitle && el.closest(".notion-collection_view_page-block")) click();      // 数据库的标题:刚打开时没点过就写,字只在页面上、没存
      return { ce: true, kind: edKind, again: true, slow, old: String(full()).slice(0, 300) }; }
    el.focus();
    if (edKind === "bitable") tell("focus", "focusin");
    if (edKind !== "yuque") putCaret();
    return { ce: true, kind: edKind, slow };
  }
  if (action === "ed_del") {
    el.focus();
    const g = W.getSelection();             // 停的这一下用户点了别处:只删这一段里的
    if (!(g.rangeCount && el.contains(g.anchorNode) && el.contains(g.focusNode))) putCaret();
    D.execCommand("delete", false);
    return state();
  }
  // 飞书多维表格的记录卡片:写完不在别处按一下,它不算你填了(提交上去是空的)→ 失焦 + 在卡片空白处按一下
  if (action === "ed_commit") {
    const st = state(), box2 = el.closest("[class*=drawer],[role=dialog]") || document.body;
    el.blur();
    tell("blur", "focusout");
    for (const [t, C] of [["pointerdown", PointerEvent], ["mousedown", MouseEvent], ["pointerup", PointerEvent], ["mouseup", MouseEvent]])
      box2.dispatchEvent(new C(t, { bubbles: true, cancelable: true, composed: true, button: 0 }));
    return st;
  }
  if (action === "reread") return state();
  if (action === "type" && edKind === "yuque") {
    const text = String(value == null ? "" : value);
    const mac = /Mac/.test(navigator.platform);
    const press = (k, code, kc, all) => !el.dispatchEvent(new W.KeyboardEvent("keydown", { key: k, code, keyCode: kc, which: kc,
      metaKey: !!all && mac, ctrlKey: !!all && !mac, bubbles: true, cancelable: true }));
    el.focus();
    if (!press("a", "KeyA", 65, true) || (mode !== "replace" && !press("ArrowRight", "ArrowRight", 39, false)))
      return err("bad_target", "这个编辑器没接住按键,字没写");      // 光标在哪不知道就不写,免得插错地方
    if (text && !pasteText(text)) {
      press("ArrowRight", "ArrowRight", 39, false);      // 还全选着:收回选区,不然下一个字会盖掉整篇
      return err("bad_target", "这个编辑器没接住粘贴,字没写");
    }
    if (!text) D.execCommand("delete", false);
    return state();
  }
  if (action === "type" && edKind === "notion" && /\n/.test(String(value || ""))) {   // 多行:外面已经清空(replace)/ 光标已在末尾(append)
    el.focus();
    if (!pasteText(String(value))) return err("bad_target", "这个编辑器没接住粘贴,字没写");
    return state();
  }
  // 飞书文档在 Chrome 里:insertText 带换行时页面上三行都在,它只收到第一行,刷新后面的就没了(Safari 没事)→ 走粘贴事件
  if (action === "type" && /\n/.test(String(value || "")) && el.closest(".zone-container") && navigator.userAgentData) {
    el.focus();
    putCaret();
    if (pasteText(String(value))) return state();
  }
  if (action === "type") {            // mode = replace(清空再写)/ append(接在后面)
    const text = String(value == null ? "" : value);
    el.focus();
    if (el.isContentEditable) {
      // v2.0.0:光标明确放进这一块(原来只 focus:整页都可编辑的编辑器里光标留在原处,字落到标题这类别的块里;
      //   「清空再写」原来用全选,选中的范围看光标停在哪,可能清错地方)。replace = 选中这一块的内容,append = 光标挪到末尾
      // Notion:ed_prep 已经放好、它也反应过来了,这里再放一次它又要等 → 光标还在这一段里就不动
      const s0 = W.getSelection();
      if (!(edKind === "notion" && s0.rangeCount && el.contains(s0.anchorNode) && s0.isCollapsed === (mode !== "replace" || !sq(full())))) putCaret();
      // 整段一次插入(带换行也一次插):飞书这类编辑器收到字后自己慢半拍改页面,分行连着插时光标还没更新,
      //   后面的行会插到前面去;整段插进去换行照样显示成分行,读回比对时换行和空格当成一样(见下面 sq)
      if (text) D.execCommand("insertText", false, text);
      else if (mode === "replace") D.execCommand("delete", false);
    } else if ("value" in el) {
      // 用原生的 value 设置器 + input 事件,React/Vue 这类框架才认(直接 el.value = 会被框架当没变)
      const proto = el.tagName === "TEXTAREA" ? (W.HTMLTextAreaElement || HTMLTextAreaElement).prototype : (W.HTMLInputElement || HTMLInputElement).prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
      setter.call(el, mode === "append" ? el.value + text : text);
      el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      return err("bad_target", "这个控件不能打字");
    }
    return state();
  }
  if (action === "enter") {
    for (const t of ["keydown", "keypress", "keyup"])
      el.dispatchEvent(new KeyboardEvent(t, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
    if (el.form && el.tagName === "INPUT") { /* 不替调用方提交表单:要提交就点提交按钮 */ }
    return state();
  }
  return err("bad_action", "不认识的动作:" + action);
}

function pageRead(max) {
  return { url: location.href, title: document.title, text: (document.body ? document.body.innerText : "").slice(0, max) };
}
