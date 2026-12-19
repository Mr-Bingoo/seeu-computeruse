// 插件装在哪个浏览器里(Chrome / Edge / Brave…),弹窗按钮和隐私说明跟着写这个名字;认不出就写「浏览器」。
// 按浏览器自己报的品牌认(navigator.userAgentData.brands);Arc、Vivaldi 这类报成 Chrome / Chromium 的,照它报的写。
const SEEU_BROWSERS = [["Microsoft Edge", "Edge", "edge://extensions"], ["Brave", "Brave", "brave://extensions"],
  ["Opera", "Opera", "opera://extensions"], ["Google Chrome", "Chrome", "chrome://extensions"]];

function seeuBrowser() {
  if (chrome.runtime && chrome.runtime.getURL && chrome.runtime.getURL("").startsWith("moz-extension:")) return { name: "Firefox", ext: "about:addons" };      // 火狐不报品牌
  const brands = ((navigator.userAgentData && navigator.userAgentData.brands) || []).map(b => b.brand);
  for (const [brand, name, ext] of SEEU_BROWSERS) if (brands.includes(brand)) return { name, ext };
  return { name: chrome.i18n.getMessage("browserGeneric") || "浏览器", ext: "chrome://extensions" };
}
