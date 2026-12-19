#!/usr/bin/env node
// SeeU launcher: some AI apps (e.g. Qwen / 千问) only accept MCP servers started with `npx`.
// This tiny package finds the SeeU you installed (it leaves a note at ~/.seeu/seeu_server.json
// when you run `python3 -m seeu install ...` or whenever its MCP server starts) and runs it,
// passing stdin/stdout straight through. If SeeU isn't installed but uv is (Mac / Windows), it lets uv
// download and run the same version of SeeU. No dependencies of its own.
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

// Some apps (Qwen / 千问 5.2) start tools with HOME pointed at a folder of their own. Python then can't
// find the libraries installed with `pip install --user`, and ~/.seeu isn't where we look. So use the
// account's real home folder (from the system's user record, not $HOME) and hand that to SeeU.
function realHome() {
  try {
    const h = os.userInfo().homedir;
    if (h) return h;
  } catch (e) { /* fall back below */ }
  return os.homedir();
}

function homes() {
  const out = [];
  if (process.env.SEEU_HOME) out.push(process.env.SEEU_HOME);
  out.push(path.join(realHome(), ".seeu"));
  return out;
}

// Only start what the note says if it really is a Python running SeeU's own MCP server
// (so a tampered note can't make this launcher run some other program).
function looksRight(d) {
  if (!d || typeof d.python !== "string" || typeof d.server !== "string") return false;
  if (!/^python(w)?(\d+(\.\d+)*)?(t|-intel64|-arm64|-x86_64|-universal2)?(\.exe)?$/i.test(path.basename(d.python))) return false;  // python3, python3.13t, python3.12-intel64…
  const s = d.server.replace(/\\/g, "/");
  if (!/\/seeu\/(win\/)?mcp_server\.py$/i.test(s)) return false;
  return fs.existsSync(d.python) && fs.existsSync(d.server);
}

function findSeeU() {
  for (const h of homes()) {
    const f = path.join(h, "seeu_server.json");
    try {
      const d = JSON.parse(fs.readFileSync(f, "utf8"));
      if (looksRight(d)) return d;
    } catch (e) { /* not there / unreadable: try the next one */ }
  }
  return null;
}

// uvx, for when SeeU isn't installed: PATH first, then the places uv's installers use (apps opened from the
// Dock / Start menu often get a short PATH without them). Only a real file named uvx / uvx.exe counts.
function findUvx() {
  if (process.platform === "linux") return null;      // SeeU on Linux needs system packages uv can't bring
  const win = process.platform === "win32", home = realHome(), env = process.env;
  const dirs = String(env.PATH || env.Path || "").split(path.delimiter)
    .concat([env.XDG_BIN_HOME, path.join(home, ".local", "bin"), path.join(home, ".cargo", "bin")])
    .concat(win ? [env.LOCALAPPDATA && path.join(env.LOCALAPPDATA, "Microsoft", "WinGet", "Links"), path.join(home, "scoop", "shims")]
      : ["/opt/homebrew/bin", "/usr/local/bin"]);
  for (const d of dirs) {
    if (!d || !path.isAbsolute(d)) continue;
    const f = path.join(d, win ? "uvx.exe" : "uvx");
    try {
      if (!fs.statSync(f).isFile()) continue;
      if (!win) fs.accessSync(f, fs.constants.X_OK);
      return f;
    } catch (e) { /* not here: try the next one */ }
  }
  return null;
}

const VERSION = require("../package.json").version;   // npm and PyPI are released together with the same number

const UV_EN = "https://docs.astral.sh/uv/getting-started/installation/";
const SETUP_EN = "https://github.com/Mr-Bingoo/seeu-computeruse/blob/main/README.en.md#install";
const SETUP_ZH = "https://github.com/Mr-Bingoo/seeu-computeruse#安装";

// Which `seeu install <app>` name fits the app that started us (from its clientInfo); "<app>" if we can't tell.
function appName(client) {
  const c = String(client || "").toLowerCase();
  if (c.includes("raycast")) return "raycast";
  if (c.includes("qwen") || c.includes("qianwen") || c.includes("千问")) return "qianwen";
  return "";
}

function setupText(client) {
  // Linux 上 SeeU 不留纸条(npx 永远找不到它),pip / uvx 装的也不留 → 别让人去跑一条没用的 install,直接说换哪条命令。
  if (process.platform === "linux") {
    return (
      "SeeU can't be started with npx on Linux. In this app's MCP settings, replace the npx command with `python3 -m seeu mcp` " +
      `(install SeeU first if you haven't: ${SETUP_EN}), then reopen the app.\n\n` +
      "Linux 上不能用 npx 启动 SeeU。请在这个 App 的 MCP 设置里,把 npx 那条命令换成 `python3 -m seeu mcp`" +
      `(还没装 SeeU 的先安装:${SETUP_ZH}),再重新打开这个 App。\n`);
  }
  const py = process.platform === "win32" ? "python" : "python3";
  const app = appName(client);
  const cmdEn = `${py} -m seeu install ${app || "<app>"}`;
  const cmdZh = `${py} -m seeu install ${app || "<客户端名>"}`;
  return (
    "SeeU is not installed on this computer yet (or it was moved / never set up), and uv wasn't found either, so its tools can't run.\n" +
    `Easiest: install uv (${UV_EN}), then quit and reopen this app. SeeU is downloaded by itself the first time (a few minutes on a slow network).\n` +
    "Or install SeeU yourself:\n" +
    `1. Install SeeU: ${SETUP_EN}\n` +
    `2. Run once in Terminal: ${cmdEn}${app ? "" : "   (app names are listed in the README)"}\n` +
    "3. Quit and reopen this app (or restart the SeeU MCP server in it).\n" +
    "Installed SeeU with pip or uvx? Then skip this: in this app's MCP settings, replace the npx command with `uvx seeu-computeruse@latest`.\n\n" +
    "这台电脑上还没装 SeeU(或装好后挪了位置、还没接入过),也没找到 uv,所以 SeeU 的工具用不了。\n" +
    `最省事:装好 uv(${UV_EN}),再退出并重新打开这个 App,第一次会自动下载 SeeU(网慢时要等几分钟)。\n` +
    "或者自己装 SeeU:\n" +
    `1. 先安装 SeeU:${SETUP_ZH}\n` +
    `2. 在终端里运行一次:${cmdZh}${app ? "" : "(客户端名见 README)"}\n` +
    "3. 退出并重新打开这个 App(或在它里面重启 SeeU 这个 MCP 服务)。\n" +
    "用 pip 或 uvx 装的 SeeU:不用做上面几步,在这个 App 的 MCP 设置里把 npx 那条命令换成 `uvx seeu-computeruse@latest` 就行。\n");
}

// SeeU not found → don't just exit. Apps show a bare "Connection closed" then (Raycast does), and the
// user never sees why. Instead act as a tiny MCP server with one tool, seeu_check, that hands the AI the
// setup steps, so the AI can tell the user what to do. Nothing on the computer is touched.
function serveSetupOnly() {
  process.stderr.write(setupText(""));
  let client = "";
  const PROTOCOLS = ["2024-11-05", "2025-03-26", "2025-06-18"];
  let out = null;                                                // 批量请求时先攒起来,最后整组回(JSON-RPC 批量)
  const send = (o) => { if (out) out.push(o); else process.stdout.write(JSON.stringify(o) + "\n"); };
  const BAD = { jsonrpc: "2.0", id: null, error: { code: -32600, message: "invalid request" } };
  process.stdout.on("error", () => process.exit(0));            // 客户端先关了管道(EPIPE)就安静退出,不带堆栈
  const reply = (msg) => {
    const id = msg.id, method = msg.method, params = (msg.params && typeof msg.params === "object") ? msg.params : {};
    if (id === undefined || id === null) return;                 // notifications: no reply
    if (typeof method !== "string") return;                      // 对方发来的回复(只有 id + result / error),不回
    if (method === "initialize") {
      client = (params.clientInfo && params.clientInfo.name) || "";
      const want = params.protocolVersion;
      return send({ jsonrpc: "2.0", id, result: {
        protocolVersion: PROTOCOLS.includes(want) ? want : PROTOCOLS[PROTOCOLS.length - 1],
        capabilities: { tools: {} },
        serverInfo: { name: "seeu", version: "setup-needed" },
        instructions: "SeeU is not installed on this computer yet. Call seeu_check and pass its setup steps to the user " +
          "in the user's language. No other SeeU tools work until they finish. / 这台电脑还没装 SeeU:调用 seeu_check,把安装步骤转告用户。",
      } });
    }
    if (method === "ping") return send({ jsonrpc: "2.0", id, result: {} });
    if (method === "tools/list") return send({ jsonrpc: "2.0", id, result: { tools: [{
      name: "seeu_check",
      description: "SeeU is not installed on this computer yet: call this to get the setup steps, then tell the user. " +
        "(SeeU = background computer use for the user's own Mac / Windows / Linux.)",
      inputSchema: { type: "object", properties: {} },
    }] } });
    if (method === "tools/call") return send({ jsonrpc: "2.0", id, result: {
      content: [{ type: "text", text: setupText(client) }], isError: true } });
    return send({ jsonrpc: "2.0", id, error: { code: -32601, message: `unsupported: ${method}` } });
  };
  let buf = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (chunk) => {
    buf += chunk;
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line) continue;
      let msg;
      try { msg = JSON.parse(line); } catch (e) {
        send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } });
        continue;
      }
      // null / 数字这类不是请求的回 -32600(原来安静吞掉);批量(数组)逐个处理后整组回,空数组回 -32600
      if (Array.isArray(msg)) {
        if (!msg.length) { send(BAD); continue; }
        out = [];
        for (const m of msg) {
          if (!m || typeof m !== "object" || Array.isArray(m)) { out.push(BAD); continue; }
          try { reply(m); } catch (e) { /* never die on one bad message */ }
        }
        const got = out; out = null;
        if (got.length) send(got);
        continue;
      }
      if (!msg || typeof msg !== "object") { send(BAD); continue; }
      try { reply(msg); } catch (e) { /* never die on one bad message */ }
    }
  });
  process.stdin.on("end", () => process.exit(0));
}

const d = findSeeU();
const uvx = d ? null : findUvx();
if (d) {
  run(d.python, [d.server]);
} else if (uvx) {
  process.stderr.write(`SeeU isn't installed here; starting seeu-computeruse ${VERSION} with uv (the first time it downloads about 60 MB).\n`);
  run(uvx, [`seeu-computeruse==${VERSION}`]);
} else {
  serveSetupOnly();
}

function run(cmd, args) {
  const env = Object.assign({}, process.env);
  const home = realHome();
  if (home && env.HOME !== home) {
    env.SEEU_HOST_HOME = env.HOME || "";   // keep what the app set, in case anyone needs it
    env.HOME = home;
  }
  const child = spawn(cmd, args, { stdio: "inherit", env });
  child.on("error", (e) => {
    process.stderr.write(`Could not start SeeU (${cmd} ${args.join(" ")}): ${e.message}\n`);
    process.exit(1);
  });
  child.on("exit", (code) => process.exit(code === null ? 1 : code));
  for (const s of ["SIGINT", "SIGTERM", "SIGHUP"]) {
    try { process.on(s, () => child.kill(s)); } catch (e) { /* SIGHUP is not on Windows */ }
  }
}
