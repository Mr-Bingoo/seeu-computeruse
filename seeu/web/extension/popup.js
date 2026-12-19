const $ = id => document.getElementById(id);
// 文字按浏览器语言走(_locales 里 zh_CN / en 两份,别的语言用英文);浏览器名字按实际装在哪个浏览器(browser.js)
const T = (k, ...sub) => chrome.i18n.getMessage(k, sub) || k;
const BR = seeuBrowser();
document.documentElement.lang = chrome.i18n.getUILanguage();
for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = T(el.dataset.i18n);
$("setupAsk").textContent = T("setupAsk", BR.name);
// Windows / Linux 上 SeeU 自带浏览器,不靠这个插件 → 直接说不用它就能用,别叫人去装本机那一半(装了也连不上)
const OS = (/Win/.exec(navigator.platform) && "Windows") || (/Linux/.exec(navigator.platform) && !/CrOS|Android/.test(navigator.userAgent) && "Linux") || "";
$("legendWarn").textContent = T("notGrantedLegend", BR.name);
$("listTitle").title = T("listNote");
// 后台 / 中转程序的报错按 code 换成当前语言;认不出的原样显示
const ERR = { no_host: "errNoHost", no_reply: "errNoReply", bad_list: "errBadList", busy: "errBusy" };
const errText = e => (ERR[e.code] ? T(ERR[e.code], BR.name) : e.message);

async function refreshStatus() {
  const { status } = await chrome.storage.session.get("status").catch(() => ({}));
  const ok = status === "已连上";     // 后台写的状态字(不显示给用户,只用来判断)
  $("dot").className = "dot " + (ok ? "ok" : "bad");
  $("status").textContent = T(ok ? "statusOk" : "statusBad");
  $("setup").hidden = ok;            // 没连上:说清怎么装本机这一半(原来只说「先在终端跑一次安装命令」)
  if (!ok) chrome.runtime.sendMessage({ reconnect: true }).catch(() => {});
}

$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("cmd").textContent); $("copy").textContent = T("copied"); }
  catch (_) { getSelection().selectAllChildren($("cmd")); }   // 复制不了就把命令选中,用户自己按 ⌘C
  setTimeout(() => { $("copy").textContent = T("copy"); }, 1500);
};

// 名单 = SeeU 统一名单(本机 allow.json,开关那条路同一份);能碰 = 在名单里 且 浏览器授权了
const toOrigin = pat => pat.replace(/\/\*$/, "");
// 火狐的网站权限不认端口号:授权按「协议 + 域名」,哪个端口由名单管(同 background.js patOf)
const FOX = BR.name === "Firefox";
const toPat = o => (FOX ? o.replace(/:\d+$/, "") : o) + "/*";
const host = o => o.replace(/^https?:\/\//, "");    // 卡片上只写域名,鼠标停上去看完整的

async function seeuList(op, origin) {
  const r = await chrome.runtime.sendMessage({ list: op || "get", origin }).catch(e => ({ error: e.message, code: "no_host" }));
  if (!r || r.error) {
    const e = new Error((r && r.error) || "no_host");
    e.code = (r && r.code) || "no_host";
    throw e;
  }
  return r.list;
}

async function granted() {
  return ((await chrome.permissions.getAll()).origins || []).filter(o => o !== "<all_urls>");      // 写法跟 toPat 出来的一样
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function btn(text, fn, cls, title) {
  const b = el("button", cls, text);
  if (title) b.title = title;
  b.onclick = async () => {
    try { await fn(); render(); }
    catch (e) { render(); setTimeout(() => { $("siteNote").textContent = errText(e); $("siteNote").hidden = false; }, 300); }
  };
  return b;
}

// 一行 = 颜色点 + 域名 + (浏览器还没授权时)允许按钮 + ✕
function row(o, ok, withButtons) {
  const li = el("li");
  li.title = ok ? o : o + " · " + T("notGranted", BR.name);
  li.append(el("span", "sd" + (ok ? "" : " w")), el("span", "host", host(o)));
  if (withButtons) {
    if (!ok) li.append(btn(T("allowInBrowser", BR.name), () => allowSite(o), "main"));
    li.append(removeBtn(o));
  }
  return li;
}

// ✕ 要点两下才删:第一下变成「确定移除?」,3 秒内再点才删,不点自动恢复;不另弹窗
const CONFIRM_MS = 3000;
function removeBtn(o) {
  const b = el("button", "x", "✕");
  b.title = T("remove");
  let timer = null;
  const reset = () => { clearTimeout(timer); timer = null; b.className = "x"; b.textContent = "✕"; };
  b.onclick = async () => {
    if (!timer) {
      b.className = "x sure";
      b.textContent = T("removeSure");
      timer = setTimeout(reset, CONFIRM_MS);
      return;
    }
    reset();
    try { await removeSite(o); render(); }
    catch (e) { render(); setTimeout(() => { $("siteNote").textContent = errText(e); $("siteNote").hidden = false; }, 300); }
  };
  return b;
}

function msg(text) {
  const li = el("li", "msg", text);
  return li;
}

async function allowSite(o) {
  // 🔴 request 要紧跟着用户的点击发:前面等过别的(await),火狐就不算用户点的、直接拒。所以先发 contains 不等它
  const had0 = chrome.permissions.contains({ origins: [toPat(o)] });       // 点之前浏览器里就授权过了吗
  chrome.runtime.sendMessage({ pending: o }).catch(() => {});      // 火狐弹框时可能把这个弹窗收掉,后台替它加名单
  const yes = await chrome.permissions.request({ origins: [toPat(o)] });
  if (!yes) return;   // 用户在浏览器框里点了拒绝
  const had = await had0;
  try { await seeuList("add", o); }
  catch (e) {
    // 名单没写进去就不留半截授权 —— 但只收回这次新给的;原来就有的授权不动
    if (!had) await chrome.permissions.remove({ origins: [toPat(o)] });
    throw e;
  }
}

async function removeSite(o) {
  const lst = FOX ? await seeuList().catch(() => []) : [];      // 火狐:同一个域名的别的端口还在名单里,授权就留着
  if (!lst.some(x => x !== o && toPat(x) === toPat(o))) await chrome.permissions.remove({ origins: [toPat(o)] }).catch(() => {});
  await seeuList("remove", o);
}

async function refreshList() {
  const ul = $("list");
  ul.textContent = "";
  $("count").textContent = "";
  $("legend").hidden = true;
  const g = await granted();
  let lst;
  try { lst = await seeuList(); }
  catch (e) {
    if (e.code === "bad_list") { ul.appendChild(msg(T("errBadList", BR.name))); return; }   // 名单文件坏了:照实说,不显示成「还没有」
    // 没连上本机 SeeU:只能显示浏览器这边授权过的
    for (const o of g) ul.appendChild(row(toOrigin(o), true, false));
    ul.appendChild(msg(g.length ? T("listPartial") : T("none")));
    return;
  }
  if (!lst.length) { ul.appendChild(msg(T("none"))); return; }
  $("count").textContent = String(lst.length);
  for (const o of lst) ul.appendChild(row(o, g.includes(toPat(o)), true));
  $("legend").hidden = false;
}

async function refreshSite() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const b = $("toggle");
  let o = null;
  try {
    const u = new URL(tab && (tab.url || tab.pendingUrl) || "");
    if (/^https?:$/.test(u.protocol)) o = u.origin;
  } catch (_) { }
  $("siteNote").hidden = true;
  if (!o) {
    // 点了插件图标后,浏览器会把当前网页的网址给插件(activeTab);拿不到 = 浏览器自己的页面(新标签页、设置页…),插件碰不了
    $("ic").textContent = "?";
    $("origin").hidden = true;
    $("siteNote").textContent = T(tab && tab.url ? "siteUnsupported" : "siteBrowserPage");
    $("siteNote").hidden = false;
    b.hidden = true;
    return;
  }
  $("origin").hidden = false;
  $("ic").textContent = host(o)[0].toUpperCase();
  $("origin").textContent = host(o);
  $("origin").title = o;
  let inList = false, listErr = null;
  try { inList = (await seeuList()).includes(o); } catch (e) { listErr = e; }
  if (listErr && listErr.code === "bad_list") {
    // 名单文件读不懂:不给「允许 / 取消允许」按钮(点了也写不进名单),照实说
    $("siteNote").textContent = errText(listErr);
    $("siteNote").hidden = false;
    b.hidden = true;
    return;
  }
  const has = inList && await chrome.permissions.contains({ origins: [toPat(o)] });
  b.hidden = false;
  b.textContent = T(has ? "disallowThis" : "allowThis");
  b.className = has ? "ghost" : "main";
  b.onclick = async () => {
    try { has ? await removeSite(o) : await allowSite(o); }
    catch (e) { $("siteNote").textContent = errText(e); $("siteNote").hidden = false; return; }
    render();
  };
}

$("privacy").onclick = e => { e.preventDefault(); chrome.tabs.create({ url: chrome.runtime.getURL("privacy.html") }); };

function render() { refreshStatus(); refreshList(); refreshSite(); }
function showBuiltin() {
  for (const el of document.querySelectorAll("#status, #setup, .site, .lt, #list, #legend, .foot")) el.hidden = true;
  $("dot").className = "dot ok";
  $("builtinText").textContent = T("builtinText", OS);
  $("builtin").hidden = false;
}
OS ? showBuiltin() : render();
