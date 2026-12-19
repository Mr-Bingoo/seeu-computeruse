// 隐私说明按浏览器语言显示中文或英文(扩展页面不许写在页面里的脚本,单放一个文件)
if (!chrome.i18n.getUILanguage().toLowerCase().startsWith("zh")) {
  document.getElementById("zh").hidden = true;
  document.getElementById("en").hidden = false;
  document.documentElement.lang = "en";
}
document.title = chrome.i18n.getMessage("privacyTitle") || document.title;
// 装在 Edge / Brave 里就写 Edge / Brave(扩展程序页的地址也跟着换)
const _br = seeuBrowser();
for (const e of document.querySelectorAll(".br")) e.textContent = _br.name;
for (const e of document.querySelectorAll(".extp")) e.textContent = _br.ext;
