# SeeU 业务图

> 编写 : @Mr_Bingoo x Claude · 文中「作者」= @Mr_Bingoo
>
> 用图讲「有什么、怎么走」,文档讲「为什么、踩过什么坑」。图用 Mermaid 写 : 改一行字图就跟着变,GitHub 能直接显示。
> 一共五种 : ① 全景图(由哪些部分组成)② 能力矩阵(每类场景能做到什么程度)③ 泳道图(做一步时谁做什么、怎么判断、怎么返回,每种动作一张,打字分两张)
> ④ 状态图(会处在哪些状态、怎么切换)⑤ 思维导图(功能全貌)。
> 授权名称 : 图和表里的「辅助功能」在新版 macOS 里叫「设备控制和数据访问」或「系统与App保护覆盖」,「屏幕与系统录音」叫「录屏与系统录音」。
>
> 图只画 SeeU 通用的做法;某一步是作者在实际场景里碰到问题才加的,图下面用「实例 : 」一小段说明场景。

> 💡 标了「Windows 预览版」「Linux 预览版」的是这两个系统的图(全景图、能力矩阵各一份;泳道图 3.7、3.8 是 Windows,3.9、3.10 是 Linux);3.1 一键接入、3.13 多任务排队三个系统通用;其余都按 Mac 版画,Windows 和 Linux 的差别见 [README](../README.md)。

**目录**

- [名词解释](#名词解释)
- [① 全景图](#-全景图)
- [② 能力矩阵](#-能力矩阵)
- [③ 泳道图](#-泳道图)
  - [3.1 一键接入(把链接丢给 AI)](#31-一键接入把链接丢给-ai)
  - [3.2 点击一个按钮(原生 App)](#32-点击一个按钮原生-app)
  - [3.3 打字](#33-打字)
  - [3.4 iPhone 镜像 : 后台点击和滚动(私有接口)](#34-iphone-镜像--后台点击和滚动私有接口)
  - [3.5 后台浏览器干活,被叫出来](#35-后台浏览器干活被叫出来)
  - [3.6 Electron App 走调试端口(以 VS Code 为例)](#36-electron-app-走调试端口以-vs-code-为例)
  - [3.7 Windows 预览版 : 点击一个按钮](#37-windows-预览版--点击一个按钮)
  - [3.8 Windows 预览版 : 网页走后台浏览器](#38-windows-预览版--网页走后台浏览器)
  - [3.9 Linux 预览版 : 点击一个按钮、往输入框里写字](#39-linux-预览版--点击一个按钮往输入框里写字)
  - [3.10 Linux 预览版 : 网页走后台浏览器](#310-linux-预览版--网页走后台浏览器)
  - [3.11 按键盘上的键 / 快捷键(原生 App)](#311-按键盘上的键--快捷键原生-app)
  - [3.12 在你自己开着的 Safari / Chrome 里查看、点击、填写](#312-在你自己开着的-safari--chrome-里查看点击填写)
  - [3.13 几个任务同时用 SeeU(排队调度)](#313-几个任务同时用-seeu排队调度)
- [④ 状态图](#-状态图)
  - [4.1 后台浏览器](#41-后台浏览器)
  - [4.2 悬浮标和悬浮窗](#42-悬浮标和悬浮窗)
  - [4.3 I See(我知风险,授权先做再说)](#43-i-see我知风险授权先做再说)
- [⑤ 思维导图](#-思维导图)

## 名词解释

图里反复出现、容易看混的词,可以在这里查看解释。

**浏览器**

<table>
<tr><th align="center" width="14%">叫法</th><th align="center" width="17%">是什么</th><th align="center" width="33%">登录状态</th><th align="center" width="13%">你看得到窗口吗</th><th align="center" width="23%">SeeU 在里面做什么</th></tr>
<tr><th align="center">你自己开着的浏览器</th><td align="center">你平时用的那个,窗口就在屏幕上</td><td>就是你平时的样子 : 你登了哪些网站,它就登着哪些</td><td align="center">看得到</td><td>Mac : 能查看、点击、填写(见 3.12);Windows、Linux : 只看不动</td></tr>
<tr><th align="center">后台浏览器</th><td align="center">SeeU 另外启动、藏起来干活的浏览器,三个系统都这么叫</td><td>Mac 的 Safari : 跟你平时的 Safari 是同一份,登录状态一样(你自己已经开着 Safari 时 SeeU 不这样用它)。Mac 的 Chrome、Windows 和 Linux 的 : 单独的一份,一开始哪个网站都没登;要登录时叫出来让你自己登,登过的会留着</td><td align="center">看不到</td><td>查看、点击、填写(见 3.5、3.8、3.10);Mac 上你把它点开露出窗口,SeeU 立刻停手</td></tr>
</table>

<table>
<tr><th align="center" width="14%">分类</th><th align="center" width="17%">名词</th><th align="center" width="69%">意思</th></tr>
<tr><th rowspan="5" align="center">浏览器</th><td align="center">隐身</td><td>后台浏览器藏着的状态(比如卡片上写的「隐身中,看不了画面」)。不是另一种浏览器,也不是浏览器的无痕模式</td></tr>
<tr><td align="center">被叫出来</td><td>后台浏览器被你点开、露出了窗口</td></tr>
<tr><td align="center">允许名单</td><td>SeeU 可以操作的网站清单,只有你能加</td></tr>
<tr><td align="center">调试端口</td><td>浏览器和 Electron App 自带的一个接口,只对本机开放;SeeU 通过它直接读写网页,不用动鼠标键盘</td></tr>
<tr><td align="center">Electron App</td><td>用网页技术做的桌面程序,VS Code 这类</td></tr>
<tr><th rowspan="7" align="center">屏幕上看得到的</th><td align="center">悬浮标</td><td>屏幕右上角写着「SeeU」的小标,是收起的样子,只显示状态</td></tr>
<tr><td align="center">悬浮窗</td><td>悬浮标点开后的样子,写着现在在做哪一步</td></tr>
<tr><td align="center">卡片</td><td>悬浮窗里写「正在…」的那一块</td></tr>
<tr><td align="center">灵动岛</td><td>两个以上任务同时用 SeeU 时,点开悬浮标看到的任务列表,每个任务一行</td></tr>
<tr><td align="center">代理光标</td><td>SeeU 自己的那只光标(也叫代理鼠标)。AI 的点击由它完成,跟你手里的鼠标互不干扰;平时是紫色,借你的鼠标时变成橙色</td></tr>
<tr><td align="center">提示条</td><td>屏幕右上角弹出来的一条提示,比如问你借不借鼠标</td></tr>
<tr><td align="center">光圈</td><td>屏幕四周的一圈光,亮不亮看悬浮窗上的「灯光」档位 : 关、只在借鼠标时亮橙色(默认)、只要在操作就亮紫色</td></tr>
<tr><th rowspan="10" align="center">怎么动手</th><td align="center">后台</td><td>不把窗口拉到前面、不动你的鼠标键盘,就把事做了</td></tr>
<tr><td align="center">借真鼠标、借键盘</td><td>后台做不成时,临时用你的系统鼠标或键盘几秒 : 先等你停手,用完还原</td></tr>
<tr><td align="center">「借用鼠标」设置</td><td>借不借由你定 : 开(默认,借之前在屏幕上提醒)、问我(每次先问)、关(从不借)</td></tr>
<tr><td align="center">让路</td><td>你正在用电脑时,SeeU 先等着或停下,把鼠标键盘让给你</td></tr>
<tr><td align="center">排队</td><td>同一个 App 一次只给一个任务用;借鼠标时,整台电脑一次只借给一个任务</td></tr>
<tr><td align="center">按编号、按名字、按位置</td><td>AI 指明目标的三种办法。编号是 SeeU 看画面时给每个能点击的东西编的号,最准;位置是截图上的一点</td></tr>
<tr><td align="center">读控件</td><td>向系统问出窗口里有哪些按钮、输入框,各叫什么</td></tr>
<tr><td align="center">认字</td><td>读不到控件时,从截图里把字认出来</td></tr>
<tr><td align="center">辅助功能</td><td>系统提供的、让一个程序读写另一个程序界面的能力;Mac 上要你授权</td></tr>
<tr><td align="center">入口、操作路线</td><td>图里的两个角色。入口负责排队、选哪条路、核实、回报;操作路线是真正动手的几种办法</td></tr>
<tr><th rowspan="5" align="center">安全</th><td align="center">安全底线</td><td>每一步动手前都要过的一组写死的规则 : 终端、密码框、危险按钮这类一律不碰。图里也写成「安全检查」</td></tr>
<tr><td align="center">只看不动</td><td>能看画面、读内容,但不点击、不打字</td></tr>
<tr><td align="center">截图靠不住、画面靠不住</td><td>窗口被挡着、在别的桌面、锁着屏时,截到的图可能是旧的;这时不照着截图上的位置点击</td></tr>
<tr><td align="center">I See</td><td>「我知风险」模式 : 开了以后 SeeU 中途不停下来问你,做不到的先跳过,最后给一份报告</td></tr>
<tr><td align="center">预览版</td><td>Windows 和 Linux 版,功能还没有 Mac 版全</td></tr>
<tr><th rowspan="8" align="center">AI 收到的结果</th><td align="center">delivered</td><td>做了,也核实过了</td></tr>
<tr><td align="center">unverified</td><td>做了,但核实不了;请 AI 先看一眼,别直接重做</td></tr>
<tr><td align="center">ineffective</td><td>画面没变,多半没生效</td></tr>
<tr><td align="center">partial</td><td>字只打进去一部分</td></tr>
<tr><td align="center">refused</td><td>被安全规则拦下了,这一步请你自己来</td></tr>
<tr><td align="center">failed</td><td>出错了。其中 stale 是 AI 手里的画面过期了,要先重新看一眼</td></tr>
<tr><td align="center">busy</td><td>别的任务正占着,等一会儿再来</td></tr>
<tr><td align="center">ask_user</td><td>要先问你,你点头了 AI 再做</td></tr>
</table>

## ① 全景图

**Mac 版**

```mermaid
block-beta
  columns 6
  H1["① 谁来调用"]:6
  U1["你的 Python 程序<br/>定时任务、自动化程序"]:2
  U2["AI(Claude、Codex、千问、DeepSeek…)<br/>MCP 工具 + Skill 说明<br/>一键接入 · npx 启动包 · AI 自己加"]:2
  U3["命令行<br/>检查授权、取证、I See"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["判断<br/>入口:排路·换路·核实·回报<br/>安全底线 · 让路 · 借鼠标排队<br/>I See"]:2
  R["操作路线<br/>浏览器:插件/开关/辅助<br/>后台浏览器 · 调试端口<br/>辅助功能 · 后台点击 · 借真鼠标"]:2
  FB["看画面与反馈<br/>截图 + 认字<br/>悬浮窗 · 灵动岛 · 代理光标<br/>光圈 · 提示条 · 检查授权 · 取证"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ 靠的系统能力"]:6
  P1["辅助功能授权<br/>屏幕与系统录音授权"]:2
  P3["后台点击私有接口<br/>失效退回真鼠标"]:2
  P4["AppleScript 按 App 授权<br/>调试端口(Chromium)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ 六类场景"]:6
  A1["Safari"] A2["Chrome 等"] A3["Electron App"] A4["原生 App"] A5["模拟器"] A6["iPhone 镜像"]
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

**Windows 预览版**

```mermaid
block-beta
  columns 6
  H1["① 谁来调用"]:6
  U1["你的 Python 程序<br/>定时任务、自动化程序"]:2
  U2["AI(Claude、Codex、千问、DeepSeek…)<br/>MCP 工具 + Skill 说明<br/>一键接入 · npx 启动包 · AI 自己加"]:2
  U3["命令行<br/>检查、取证、设置"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["判断<br/>入口:排路·换路·核实·回报<br/>安全底线 · 让路 · 画面靠不住不按位置点击<br/>I See"]:2
  R["操作路线<br/>后台浏览器(调试端口)<br/>读控件 · 发窗口消息<br/>借前台按下 · 借真鼠标"]:2
  FB["看画面与反馈<br/>截窗口 + 认字<br/>悬浮窗 · 灵动岛 · 代理光标<br/>提示条 · 检查 · 取证"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ 靠的系统能力(不用开授权)"]:6
  P1["控件接口<br/>(UI Automation)"]:2
  P3["给窗口发鼠标键盘消息<br/>不行再借前台 / 真鼠标"]:2
  P4["截窗口 · Windows 自带认字<br/>调试端口(Chrome / Edge)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ 三类场景"]:6
  A1["原生 App"]:2 A2["Chrome / Edge 网页"]:2 A3["模拟器 · 自绘界面 App"]:2
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

**Linux 预览版**

```mermaid
block-beta
  columns 6
  H1["① 谁来调用"]:6
  U1["你的 Python 程序<br/>定时任务、自动化程序"]:2
  U2["AI(Claude Code、Codex、Cursor…)<br/>MCP 工具 + Skill 说明<br/>一键接入"]:2
  U3["命令行<br/>检查(能自动补)、设置、更新"]:2
  D1<["&nbsp;"]>(down):6
  H2["② SeeU"]:6
  J["判断<br/>入口:排路·换路·核实·回报<br/>安全底线(含锁屏、系统弹框)· 让路 · 排队<br/>I See"]:2
  R["操作路线<br/>后台浏览器(调试端口)<br/>按控件 · 菜单栏<br/>借真鼠标键盘"]:2
  FB["看画面与反馈<br/>截图 + 认字<br/>悬浮标 · 灵动岛 · 代理光标<br/>光圈 · 提示条 · 检查"]:2
  D2<["&nbsp;"]>(down):6
  H3["③ 靠的系统能力"]:6
  P1["辅助功能接口(AT-SPI)<br/>辅助功能总开关"]:2
  P3["系统截图授权<br/>系统远程操作授权"]:2
  P4["SeeU 的 GNOME 小插件<br/>调试端口(Chromium / Chrome)"]:2
  D3<["&nbsp;"]>(down):6
  H4["④ 三类场景"]:6
  A1["原生 App(GTK / Qt)"]:2 A2["Chromium / Chrome 网页"]:2 A3["模拟器 · 自绘界面 App"]:2
  classDef head fill:none,stroke:none,font-weight:bold
  class H1,H2,H3,H4 head
```

## ② 能力矩阵

图例 : ✅ 后台,不打扰 · ⚡ 会借一下前台或你的鼠标 · ⚠️ 有条件 · ❌ 做不到

**Mac 版**

<table>
<tr><th align="center" width="17%">场景</th><th align="center" width="10%">读内容</th><th align="center" width="15%">点击</th><th align="center" width="10%">打字</th><th align="center" width="10%">滚动</th><th align="center" width="19%">藏起来也能干活</th><th align="center" width="19%">操作所需的授权</th></tr>
<tr><td align="center">Safari</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>后台 Safari</td><td>辅助功能、Safari 开关(要输密码)、控制 Safari</td></tr>
<tr><td align="center">Chrome 等</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>后台 Chrome(启动闪 0.2~0.4 秒)</td><td>辅助功能、插件或开关;后台 Chrome 走调试端口,什么都不用开</td></tr>
<tr><td align="center">Electron App(用网页技术做的桌面软件,Electron、CEF 等都算;如 VS Code)</td><td align="center">✅<br>SeeU 单独打开的那份<br>⚠️<br>你那份要窗口露着</td><td align="center">✅<br>SeeU 单独打开的那份<br>⚠️<br>你那份要窗口露着</td><td align="center">✅<br>SeeU 单独打开的那份<br>⚠️<br>你那份要窗口露着</td><td align="center">✅<br>SeeU 单独打开的那份<br>⚠️<br>你那份要窗口露着</td><td align="center">✅<br>SeeU 单独打开的那份<br>❌<br>你自己那份</td><td>单独打开的那份不用;你那份要辅助功能、屏幕与系统录音</td></tr>
<tr><td align="center">原生 App(备忘录…)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>「打开某一条备忘录」会闪一下</td><td>辅助功能;用 AppleScript 时控制该 App</td></tr>
<tr><td align="center">模拟器(如 MuMu、BlueStacks)</td><td align="center">✅<br>认字</td><td align="center">✅<br>后台点击(私有接口)</td><td align="center">✅</td><td align="center">✅</td><td align="center">❌<br>窗口要在</td><td>辅助功能、屏幕与系统录音</td></tr>
<tr><td align="center">iPhone 镜像</td><td align="center">✅<br>认字</td><td align="center">✅<br>后台点击(私有接口)</td><td align="center">✅</td><td align="center">✅<br>卡住会补小拖动</td><td align="center">❌<br>窗口要在,大小不限</td><td>辅助功能、屏幕与系统录音</td></tr>
<tr><td align="center">拖动(浏览器里除外)</td><td align="center">—</td><td align="center">✅<br>iPhone 镜像先试后台(私有接口)<br>⚡<br>不行、或别的场景借真鼠标</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td>同上</td></tr>
</table>

拖动(三个系统都一样) : 浏览器里不拖(按屏幕位置操作会绕开允许名单);给 AI 用的工具里没有拖动,只能从 Python 或命令行调用。

所有场景都先过安全底线 : 终端、系统权限弹窗、系统设置的「隐私与安全性」、存密码的 App(钥匙串、密码、1Password 等)、运行 SeeU 的 AI 客户端自己(如 Claude、Codex)、SeeU 自己的悬浮窗按钮(防 AI 自己打开 I See)、危险快捷键 / 命令 / 菜单一律拦;密码框、验证码框、银行卡框不碰。后台打开 App 时(千问、DeepSeek、Kimi、ZCode、豆包、WorkBuddy 等客户端里才有这个工具),终端、能跑脚本的、存密码的、系统设置、浏览器、别的 AI 客户端和远程协助程序都不开。编辑器和开发工具(VS Code、JetBrains、Xcode 这类)里的运行 / 调试入口不按 : 运行键(F5、⌘R 这类)、「运行」「调试」菜单和按钮、命令面板里的运行命令;写代码、改代码照常(三个系统一样)。

「后台点击(私有接口)」= 用 macOS 没公开的接口把点击直接投给窗口,系统升级可能失效,失效自动退回真鼠标(见 3.4)。

模拟器建议优先用 ADB(安卓官方的调试工具,公开接口,不经过 SeeU) : 点击、滑动、截图都完全后台、坐标准;SeeU 用后台点击补充,比如打中文(ADB 自带输入只支持英文和数字)、模拟器没开 ADB 的时候。

**Windows 预览版**

<table>
<tr><th align="center" width="17%">场景</th><th align="center" width="10%">读内容</th><th align="center" width="15%">点击</th><th align="center" width="10%">打字</th><th align="center" width="10%">滚动</th><th align="center" width="19%">藏起来也能干活</th><th align="center" width="19%">操作所需的授权</th></tr>
<tr><td align="center">原生 App(记事本、资源管理器…)</td><td align="center">✅<br>读控件</td><td align="center">✅<br>后台点击<br>⚡<br>新式界面(如新版记事本的弹窗)借前台按一下</td><td align="center">✅</td><td align="center">✅</td><td align="center">⚠️<br>被别的窗口挡着行;最小化就看不到</td><td>不用</td></tr>
<tr><td align="center">Chrome / Edge 网页(后台浏览器)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>一直不出窗口;要登录时才叫出来让你自己登</td><td>不用;只碰允许名单里的网站</td></tr>
<tr><td align="center">Electron App(如 VS Code)</td><td align="center">✅<br>读控件</td><td align="center">✅<br>后台点击</td><td align="center">✅<br>要先指定输入框</td><td align="center">✅</td><td align="center">❌<br>窗口被挡着时里面点不进</td><td>不用</td></tr>
<tr><td align="center">你自己开着的浏览器(Chrome、Edge、Firefox…)</td><td align="center">✅<br>只看</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">—</td><td>不碰 : 会绕开允许名单、带着你的登录;网页走后台浏览器</td></tr>
<tr><td align="center">模拟器、自绘界面 App</td><td align="center">✅<br>认字</td><td align="center">✅<br>后台点击</td><td align="center">✅</td><td align="center">✅</td><td align="center">❌<br>窗口要在,不能最小化</td><td>不用;认字要装 Windows 的文字识别语言包</td></tr>
<tr><td align="center">拖动(浏览器里除外)</td><td align="center">—</td><td align="center">✅<br>先试后台<br>⚡<br>不行借真鼠标</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td align="center">—</td></tr>
</table>

Windows 上另外三条 : 以管理员身份运行的窗口碰不了(系统规定);窗口在别的虚拟桌面上时不借鼠标、不把你切过去;画面靠不住时(窗口被挡、机器很忙、在别的桌面)不照着截图上的位置点击,改按控件点击或请 AI 先再看一次。

**Linux 预览版**

<table>
<tr><th align="center" width="17%">场景</th><th align="center" width="10%">读内容</th><th align="center" width="15%">点击</th><th align="center" width="10%">打字</th><th align="center" width="10%">滚动</th><th align="center" width="19%">藏起来也能干活</th><th align="center" width="19%">操作所需的授权</th></tr>
<tr><td align="center">原生 App(文本编辑器、FeatherPad…)</td><td align="center">✅<br>读控件</td><td align="center">✅<br>按控件点击<br>⚡<br>按屏幕位置点击要借真鼠标</td><td align="center">✅</td><td align="center">✅<br>有滚动条的<br>⚡<br>没有的借鼠标</td><td align="center">⚠️<br>被挡着、最小化、在别的工作区也能按编号点击,但截不到它的画面</td><td>截图授权;Qt 程序还要辅助功能总开关;按屏幕位置点击要远程操作授权</td></tr>
<tr><td align="center">Chromium / Chrome 网页(后台浏览器)</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅</td><td align="center">✅<br>一直不出窗口;要登录时才叫出来让你自己登</td><td>不用授权,但要先装 Chromium 或 Chrome;只碰允许名单里的网站</td></tr>
<tr><td align="center">VS Code 这类网页技术做的程序</td><td align="center">✅<br>读控件(VS Code 要带辅助功能参数启动)</td><td align="center">✅<br>按控件点击</td><td align="center">⚡<br>借键盘几秒</td><td align="center">⚡<br>借鼠标</td><td align="center">❌<br>要借键盘鼠标时,窗口得在当前工作区、没最小化</td><td>辅助功能总开关、带 ACCESSIBILITY_ENABLED=1 启动、远程操作授权</td></tr>
<tr><td align="center">你自己开着的浏览器(Firefox、Chrome…)</td><td align="center">✅<br>只看</td><td align="center">❌</td><td align="center">❌</td><td align="center">❌</td><td align="center">—</td><td>不碰 : 会绕开允许名单、带着你的登录;网页走后台浏览器</td></tr>
<tr><td align="center">模拟器、自绘界面 App</td><td align="center">✅<br>认字(要装 Tesseract)</td><td align="center">⚡<br>借真鼠标</td><td align="center">⚡<br>借键盘</td><td align="center">⚡<br>借鼠标</td><td align="center">❌<br>窗口要露着</td><td>截图授权、远程操作授权</td></tr>
<tr><td align="center">长按、拖动(浏览器里除外)</td><td align="center">—</td><td align="center">⚡<br>借真鼠标</td><td align="center">—</td><td align="center">—</td><td align="center">—</td><td>远程操作授权</td></tr>
</table>

Linux 上另外几条 : 只支持 GNOME 45 以上的桌面(推荐 Wayland),SeeU 的 GNOME 小插件装上或更新后要注销重新登录一次;锁屏时什么都不做,系统弹框(输密码、授权)开着时不借你的鼠标键盘;按屏幕位置点击时,那一点被别的窗口挡着就不点击。

## ③ 泳道图

每张图一列一个模块,从上往下是时间。`alt` = 二选一的判断,`opt` = 满足条件才发生,`loop` = 重复(都有上限)。
「桌面反馈」那一列是你在屏幕上看到的东西;光圈要看悬浮窗上的「灯光」档位 : 关 / 抢占(只在借鼠标时亮橙色,默认)/ 被控(只要在操作就亮紫色)。
悬浮标平时只写「SeeU」,I See 开着时写「I See」(圆点呼吸 = 在干活);借鼠标、卡住不靠颜色,悬浮窗自己展开写清楚。

### 3.1 一键接入(把链接丢给 AI)

> 你只说一句「帮我装上 SeeU : <https://github.com/Mr-Bingoo/seeu-computeruse>」,剩下的 AI 照 SeeU 给它的说明自己做;要你动手的只有开权限(Mac)、sudo 装系统软件和注销重登(Linux);Windows 不用额外做什么,照 AI 的提示走就行。
> 用插件装(Claude Code / Codex)、用 uvx 装,省掉的是下面的「下载、接入」两步,授权那段一样。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI 客户端
  participant I as SeeU 接入程序
  participant C as 客户端设置
  participant M as 系统设置(Mac)
  U->>AI: 帮我装上 SeeU + 链接
  AI->>AI: 下载 SeeU,装好 Python 库
  opt Linux 缺系统软件 / GNOME 小插件
    AI-->>U: 给出 sudo 命令,请你自己运行
    U->>U: 运行,装完注销重新登录一次
  end
  AI->>I: 接入 自动
  I->>I: 认出是哪家 AI 在运行这条命令
  alt Claude、Codex(有自己的命令)
    I->>C: 先备份设置,再用它家自带的命令加上 seeu
  else Cursor、Trae、VS Code、Kilo、反重力(改设置文件)
    I->>C: 先备份,只往 mcp.json 里加 seeu 这一条,别的不动
  else 别的客户端
    AI->>C: 自己把 SeeU 加进 MCP 设置
  end
  I->>I: 没装过就顺手装上 SeeU 的使用说明(Skill)
  I->>I: 试连一次,数一数有几个工具
  I-->>AI: 接好了 / 连不上(附报错怎么看)
  AI-->>U: 新开一个会话(有的要重开客户端)
  U->>AI: 用 SeeU 看一下访达<br/>(Windows 上是资源管理器)
  AI->>AI: 调 SeeU 检查
  alt Windows
    AI-->>U: 不用开系统授权,照 AI 的提示走就行
  else Mac 缺授权
    AI->>M: 打开该开的那一页(辅助功能 / 屏幕录制)
    AI-->>U: 照原话转告 : 给哪个程序开、开完重开它
    U->>M: 亲手打开开关
    Note over U,M: 授权记在「启动 SeeU 的程序」头上 :<br/>Claude Code 页是 claude,聊天页是 SeeU 小程序,<br/>Cursor 里是 Cursor……SeeU 检查会说清是谁
  end
  AI-->>U: 能用了
```

不想用了 : `python3 -m seeu 移除 <客户端>`,有备份的就把设置照原样恢复。

### 3.2 点击一个按钮(原生 App)

分两张 : 第一张讲点击之前(排队、过安全检查、找准目标),第二张讲动手和点击之后(三条路、核实、借真鼠标),编号接着排。浏览器网页另走 3.12。

**第一张 : 点击之前 —— 排队、过安全检查、找准目标**

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant Q as 排队
  participant S as 安全
  participant F as 桌面反馈
  AI->>E: 点击某个按钮(编号 / 名字 / 截图上的位置)
  E->>F: 悬浮标「SeeU」呼吸,<br/>卡片写「正在点『确定』」<br/>(只有坐标时认点击处的字:<br/>点在字上照写,<br/>点在字旁边才写「正在点『确定』附近」)
  opt AI 调用时写了原因
    E->>F: 「正在…」下面灰字写原因,<br/>看画面时写在画面底部,<br/>3 秒淡出
  end
  E->>Q: 排队
  Note over Q: iPhone 镜像 / 模拟器(MuMu、BlueStacks)正被你别的自动化程序占着 → refused(device_busy)<br/>同一个 App 一次一个任务,最多等 30 秒,等不到 → busy<br/>按位置点击、排了 3 秒以上才轮到 : 窗口挪了或点击处画面变了 → stale(先重新看)
  E->>S: 安全底线检查
  alt 命中(终端、密码类 App、系统弹窗、<br/>运行 SeeU 的 AI 客户端自己…)
    S-->>AI: refused「这一步请你自己来」
    AI-->>U: 转告
  end
  E->>E: 找目标
  alt 按编号
    E->>E: 先问一下这个控件现在还在不在、在哪<br/>(不在、或看的窗口换了 → stale,请 AI 先再看一次)
  else 按名字
    E->>E: 按名字找控件
  else 按截图上的位置
    alt Chrome / Electron 这类窗口被整个盖住、在别的桌面、<br/>被藏起来,或 Mac 锁屏、显示器睡着(截图靠不住)
      E-->>AI: 不点击(failed),请改用编号、菜单或快捷键,<br/>或请你把窗口露出来
    else 那一点正好是一个能按的按钮
      E->>E: 改成直接按这个按钮(跟按编号一样准)
    end
  end
  E->>S: 再查要点击的是什么
  Note over S: 按钮、菜单叫「清空废纸篓」「永久删除」「注销」「关机」<br/>「重新启动」「切换用户」「抹掉」这类 → refused<br/>「粘贴」(或带 ⌘V / ⌘X / ⌘Z 的菜单项),而光标在密码框、<br/>验证码框里 → refused<br/>编辑器里的「运行」「调试」按钮和菜单 → refused(run_in_editor)
  E->>E: 排路 : 辅助功能按控件 → 后台点击 → 借真鼠标
  Note over E: 反重力、Gemini、Kimi、ZCode 收到后台点击会把界面弄崩,<br/>这几家跳过后台点击那一条
```

**第二张 : 动手和点击之后 —— 三条路、核实、借真鼠标**

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标 App
  participant F as 桌面反馈
  E->>R: 第 1 条 : 辅助功能按控件
  R->>A: 按下(不抢前台、不动鼠标)
  opt 灯光 = 被控
    F-->>U: 屏幕四周紫色光圈
  end
  F-->>U: 紫色代理光标「SeeU」移到按钮上
  E->>E: 核实 : 按前按后比截图(0.4 秒一张,最多 2.5 秒),<br/>也比窗口里的文字<br/>勾选框、开关 : 0.6 秒内读它自己的值变没变
  alt 生效
    E-->>AI: delivered<br/>(写明按到哪个控件,按编号的带编号,<br/>如 Button「删除」(#14))
  else 普通按钮按下了,画面几乎没变
    E-->>AI: unverified<br/>(以按钮为准,不再换路重按,<br/>免得按两次,请 AI 先看一眼)
    Note over E: 20 秒内 AI 又点击同一个按钮 :<br/>这次跳过第 1 条,走后台点击,再不行借真鼠标
  else 画面大半自己在动(视频、轮播)
    E-->>AI: unverified(截图下不了结论,不再做一遍)
  else 没生效 / 按不了
    E->>R: 第 2 条 : 后台点击<br/>(只聚焦、不到前台,点击完同样比截图,<br/>没变 = 换下一条)
    E->>E: 借鼠标前先查两种,不白借 :<br/>点击的是输入框、光标已在框里 → delivered<br/>不支持「按下」的按钮、勾选框 : 读它的状态、焦点、<br/>点击处附近,还没变化 → unverified,请 AI 先看<br/>(60 秒内 AI 再点击同一个,才照老路借鼠标)
    alt 借用鼠标 = 关
      E-->>AI: ineffective「按设置没借你的鼠标,<br/>先看看是不是其实已经生效」
    else 借用鼠标 = 问我
      F-->>U: 右上角提示条 12 秒 :<br/>仅此一次 / 这一轮都自动 / 拒绝
      E-->>AI: ask_user(你选了 AI 带着你的选择再来一次)
    else 借用鼠标 = 开(默认)
      E->>R: 第 3 条 : 借真鼠标
      R->>S: 能借吗
      alt 窗口在别的桌面
        S-->>AI: refused(other_desktop)<br/>「请你切过去,或把窗口挪过来」
      else 你 1 秒内动过鼠标键盘
        S->>S: 先等你停手(最多 6 秒)
        S-->>AI: 一直在用 → refused(user_busy)<br/>「你正在用电脑,先不借」<br/>等的时候窗口或要点击的地方变了 → failed(stale),请 AI 先看<br/>停手了、没变 → 接着往下借
      else 目标 App 弹着对话框
        S-->>AI: 不点击<br/>(例外 : 要点击的就在 AI 上次看到的那个弹窗里)
      end
      S->>S: 借鼠标排队<br/>(全电脑一次只借给一个任务,最多等 15 秒,<br/>等不到 → busy；被你别的项目占着 → refused)
      F-->>U: 悬浮窗自己展开:<br/>「正在借用你的系统鼠标<br/>(点『确定』)/ 请别动鼠标,<br/>几秒后还你」<br/>(多任务时排灵动岛最顶)
      F-->>U: 亮橙色代理光标,<br/>名牌写你设的署名
      opt 灯光 = 抢占或被控
        F-->>U: 屏幕四周橙色光圈
      end
      F->>F: 悬浮标先让开<br/>(这几秒不接鼠标)
      S->>S: 还盖着自家悬浮标就拒绝
      Note over S,F: 防 AI 点击自家悬浮窗按钮、自己打开 I See
      S->>A: 切到前台,真鼠标点击
      Note over U,S: 借的过程中你一动鼠标键盘,这一步就停下交还给你,<br/>并切回你原来的程序(免得你正打的字落进刚切出来的程序)。<br/>程序 / 定时任务调用时换一档 : 连续动键鼠超过约 1.5 秒才暂停,<br/>停手约 3 秒后自动继续
      S->>A: 还原原来的前台和鼠标位置
      F-->>U: 借完 2.5 秒,<br/>展开的悬浮窗自己收回
      E->>E: 核实(同样比截图；光标进了点击的输入框也算成)
      alt 成功
        E-->>AI: delivered
      else 还是不行
        E-->>AI: 失败(卡在哪·原因·怎么办)<br/>(原生 App 点击不成不展开「卡住了」,<br/>由 AI 转告你)
      end
    end
  end
```

谁展开的谁收 : 借鼠标时自己弹出来的,借完 2.5 秒自己收;你点开的不替你收,点击收起才收,借鼠标时只换上提示、还完换回来。卡住也是自己展开,等你点击收起,或 AI 接着干活时变回普通样子。
兜底 : 60 秒没动作缩回悬浮标,再 60 秒淡出;Windows、Linux 上是 120 秒没动作直接消失。卡住的例外 : 展开着最多留 1 小时,没人理再照这样收。

**多个任务同时跑**(画成图见 3.13)

- SeeU 怎么做:
  - 同一个 App(Windows 和 Linux 上是同一个窗口)一次只让一个任务动手,做完一步留几秒给它接着做下一步;别的任务排队,最多等 30 秒,等不到就告诉 AI「忙,稍后再试」,不会硬插队。同一个 AI 客户端里的几个会话、Claude 和 Codex 这类不同客户端,都按这个排。
  - 打一长段字这类慢活,做的过程中一直报「还在做」,别人插不进来;因为别的任务刚动过这个 App 而被拦下、什么都没做的那一步,马上让出。
  - 按位置点击的那一步要是排队超过 3 秒才轮到,而这期间窗口挪了、或点击的地方附近画面变了,就不点击,先让 AI 重新看一眼;别的任务动过同一个 App 的焦点,不指定输入框的打字、按键这次不做,让 AI 指定输入框(点击框和打字连着做完,中间不让人插进来)。
  - 同一时间只让一个任务借真鼠标,别的任务排队等;借之前要是等过,等完再拍一张「动作前」的画面来比,不会把等的时候画面自己变了当成点成了。
  - 某个任务意外退出没放手,过一会儿自动作废,不会一直占着。
  - 每个任务一只自己的光标,名牌写着是哪个会话(Claude、Claude2…),颜色各不相同,排队的那只打瞌睡(Zz)、变淡;灵动岛上分两段,下段是排队中的。
- 建议:
  - 多个定时任务错开时间,尤其是要借鼠标的(拖动、后台点不进的);
  - 借鼠标多的任务安排在你不用电脑的时候跑;
  - 给 SeeU 单独留一个桌面,你在别的桌面干活,互不打扰;
  - 能走后台的都走后台(模拟器优先 ADB,Electron App 用 SeeU 单独打开的那份),借鼠标的次数越少越好。

实例 : 同时跑好几个自动化项目(手机 App、安卓模拟器、网页填表)时,要有一套跨项目的协作规则 : 谁在用鼠标、谁该让、定时任务怎么错开、程序崩了留下的占用怎么接管。上面的排队就是从这套规则里拿出来的最小部分。

### 3.3 打字

分两张 : 第一部分讲打字之前(能不能打、往哪打),第二部分讲打字之后(打进去没有、要不要回车),编号接着排。

**第一部分 : 打字之前 —— 排队、过安全检查、选路**

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标 App
  participant F as 桌面反馈
  AI->>E: 往输入框打一段字<br/>(可指定输入框、可带回车)
  opt 别的任务也在用这个 App
    E->>E: 排队,最多等 30 秒
    alt 等不到
      E-->>AI: busy「忙,稍后再试」
    else 别的任务动过焦点,<br/>这次又没指定输入框
      E-->>AI: 不打(focus_moved):<br/>「指定输入框再打一次」
    end
  end
  E->>S: 打字前过六道关
  Note over E,S: ① Mac 锁着屏,或系统正在输密码<br/>② 字里有危险命令<br/>③ 光标在密码框、验证码框、银行卡框<br/>④ 光标在编辑器的内置终端里<br/>⑤ 浏览器:当前网页不在允许名单<br/>⑥ 读不到光标的 App:画面上认出了密码框
  alt 任一命中
    E-->>AI: refused「这一步请你自己来」
    AI-->>U: 转告
  else 都通过
    opt 指定了输入框
      E->>R: 先后台点击一下那个框<br/>(点击框和打字连着做完,<br/>中间不让别的任务插进来,<br/>框没点上就不打)
    end
    E->>F: 卡片写「正在往『搜索框』里打字」<br/>(AI 写了原因就在下面灰字显示)
    alt SeeU 单独打开的那份(调试端口)
      R->>A: 字直接交给页面(窗口藏着也行),<br/>要回车就接着按
      E-->>AI: unverified<br/>(这条路读不回,请 AI 看一眼)
    else 其余
      E->>S: 拿这个 App 的打字锁<br/>(别的任务正往里打就等,最多 10 秒)
      opt 真等过(排队、等你停手)
        S->>S: 重查 ③④⑥,<br/>重读框里现在的字当「打字前」
      end
      S->>S: 光标还在要打的那个窗口吗
      alt 不在
        E-->>AI: 不打(wrong_window):<br/>「先点击那个窗口里的输入框」
      else 在
        E->>R: 第 1 条:后台打字
        R->>A: 只聚焦不置前,<br/>逐字发进目标进程(中英文都行)
        Note over E,A: 字发出去了 → 接第二部分,从第 18 步起
      end
    end
  end
```

**第二部分 : 打字之后 —— 核对、回车、没打进去怎么办**

```mermaid
sequenceDiagram
  autonumber 18
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标 App
  participant F as 桌面反馈
  Note over E,A: 接第一部分第 17 步:字已经发进目标 App
  E->>E: 核对:读框里的字,<br/>读不到(网页做的框、镜像画面)<br/>就截图认字找最后几个字
  alt 新打的字都在、顺序也对
    Note over E: App 自动纠正了拼写的<br/>也算打进去了,<br/>结果里写明改了哪个词
    opt 要回车
      E->>S: 回车前再查:<br/>光标没跑到别处 ·<br/>默认按钮不是危险按钮
      alt 查过了
        E->>R: 单独按一次回车<br/>(投给目标进程,不重试)
      else 没过
        E->>E: 不按回车,结果里写原因
      end
    end
    E-->>AI: delivered
  else 字都在,但顺序对不上
    E-->>AI: unverified,不按回车:<br/>「先看一眼,错了删掉那段重打」
  else 没找到最后几个字,<br/>或新打进去的字比要打的少
    E-->>AI: partial(只打进一部分,<br/>或中间漏了字):<br/>不按回车,也不重打(重打会叠字)
  else 没打进去(画面没变)
    alt 浏览器 · 读不到字的网页壳 App
      E-->>AI: unverified,不借键盘重打:<br/>「先看框里的字,在就别重打」
    else 模拟器
      E-->>AI: ineffective<br/>(不走前台打字,见下面实例)
    else 借鼠标设成「关」或「问我」
      E-->>AI: 关:ineffective + 说明<br/>问我:请 AI 去问你
    else 其余
      E->>R: 第 2 条:前台打字
      R->>S: 让路把关 + 借鼠标排队
      F-->>U: 悬浮窗展开:「正在借用你的系统键盘<br/>/ 请别碰键盘,几秒后还你」
      S->>A: 切到前台打字
      S->>A: 还原前台
      E->>E: 回到第 18 步再核对一遍<br/>(顺序、结尾、回车前检查都一样)
      E-->>AI: delivered / unverified /<br/>partial / ineffective
    end
  end
```

**Windows 预览版打字跟上面的不同**(骨架一样 : 先过安全检查、后台打、再核对;Linux 完全另一套,见 3.9 第二张)

<table>
<tr><th align="center" width="17%">环节</th><th align="center" width="83%">Windows 怎么做</th></tr>
<tr><th align="center">打字之前</th><td>锁屏、管理员窗口、读不出是哪个程序的不打;指定的框是密码、验证码、银行卡框,或叫危险名字,不打;按截图位置指定而截图靠不住,不点击也不打;窗口里有弹窗挡着,不打(failed);资源管理器地址栏只打已有文件夹的路径</td></tr>
<tr><th align="center">你自己的浏览器</th><td>只往 SeeU 刚点进去过的框里打</td></tr>
<tr><th align="center">怎么打</th><td>先在后台点击一下那个框,再后台逐字发进去;不借前台</td></tr>
<tr><th align="center">核对</th><td>先看画面、读回的字、窗口标题、控件有没有变;变了再读回,看最后 3 个字进去没有(读回慢最多再等 1.2 秒)。没有截图认字找结尾那一步</td></tr>
<tr><th align="center">字序乱、中间漏字</th><td>少于 4 个字不判;在你自己的浏览器里不判(「缺最后几个字」照判)</td></tr>
<tr><th align="center">只打进去一部分(partial)</th><td>四种 : 后台打到一半换行没按成;借键盘打到一半你切走了窗口;读回找不到最后几个字;读回比要打的少(隔 0.4 秒再读一次还少)</td></tr>
<tr><th align="center">Windows 独有</th><td>打字前读到了框里的内容,打完读回一字没变 → unverified,回车不按</td></tr>
<tr><th align="center">没打进去</th><td>只有读得回、并确认一个字都没进,才按「借用鼠标」设置借键盘重打(借之前同样要过 : 不在别的虚拟桌面、设置允许、排得上队);读不回就不借,免得打两遍。借键盘打完只看有没有变化,不再查字序和结尾</td></tr>
<tr><th align="center">回车</th><td>后台打进去的 : 只查资源管理器地址栏是不是已有的文件夹,不是就不按。借键盘打进去的 : 回车也借键盘按,按之前再查光标是不是在密码类的框里、目标窗口还在不在最前面</td></tr>
<tr><th align="center">自动纠拼写</th><td>没有(只 Mac 有)</td></tr>
</table>

实例 : 作者在 BlueStacks(安卓模拟器)里测试时,打不进字是安卓里的输入连接断了,真键盘也打不进;窗口在别的桌面时切前台也只会白抢一次前台。所以模拟器不走前台打字,直接报没生效。

### 3.4 iPhone 镜像 : 后台点击和滚动(私有接口)

> **亮点** : 镜像里点击、滚动用的是 macOS 没公开的 SkyLight 接口(`SLEventPostToPid`),把事件直接投给镜像窗口 : **不动你的鼠标、不抢前台**。这是 SeeU 能在 iPhone 镜像、模拟器里真后台干活的关键。
> **⚠️ 提前知道** : ① 系统升级可能改掉它 → 每次先查接口还在不在,不在就直接走真鼠标;② 投出去没有回执,不知道点没点进 → 靠截图对比核实,没变就退回真鼠标;
> ③ 找按钮靠截图认字,不依赖这个接口,失效了照常能用;④ 做法学自开源项目 Cua 的公开代码,不逆向任何闭源程序。

```mermaid
sequenceDiagram
  autonumber
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant R as 后台点击
  participant M as iPhone 镜像
  participant S as 安全·让路
  participant F as 桌面反馈
  AI->>E: 点击「确定」/ 在某处往下滚<br/>(可给一个空白点)
  E->>E: 只抓镜像窗口截图认字,<br/>找到「确定」在哪<br/>(公开接口,不算手机截屏)
  E->>R: 私有接口还在吗
  alt 不在(系统升级改掉了)
    R-->>E: 不可用
    E->>S: 点击 → 直接走真鼠标<br/>(让路 + 借鼠标排队,<br/>见 3.2)<br/>滚动 → 直接报失败
  else 在
    E->>F: 卡片写「正在点『确定』」<br/>(点在字旁边写「…附近」)<br/>/「正在往下滚」
    opt 你开着 Apps<br/>或 Spotlight<br/>(后台点击会把它们关掉)
      E->>E: 最多等 15 秒让你用完,<br/>超时照点并截图存下面板
    end
    R->>M: 先让镜像窗口「只聚焦、不到前台」:<br/>点击前在窗口左上角外垫点一下,<br/>滚动前发一串「鼠标从窗外移进来」
    R->>M: 把点击 / 滚轮事件直接投给镜像进程<br/>(不动鼠标、不抢前台)
    Note over R,M: 投出去没有回执,收没收到只能看画面
    E->>E: 截图对比
    alt 画面变了
      E-->>AI: 成功
    else 没变 · 点击
      E->>S: 退回真鼠标再点击<br/>(让路 + 借鼠标排队)
      E-->>AI: 成功 / 失败(卡在哪·原因·<br/>怎么办)
    else 没变 · 刚点击过后的第一次滚
      R->>M: 在空白点补一下小拖动解卡<br/>(不误点击列表行)
      R->>M: 再滚一次
      E-->>AI: 滚动了 / 没动<br/>(调用方自己再决定)
    end
  end
```

拖动 : iPhone 镜像里先后台拖(同一个私有接口,作者在手机 App 里画手势解锁、翻面板都靠它),画面没变或私有接口失效再借真鼠标(见 3.2);别的 Mac 场景后台拖不动,照旧直接借真鼠标。拖完拿不准有没有生效时不再拖第二遍(手势解锁输错有次数)。

实例 : 作者用 iPhone 镜像操作某个 App 里的小程序页面(App 里内嵌的网页)时发现,后台点击过一次之后,弹出面板会滚不动;上面「补一下小拖动」就是为它加的,落在列表空白处免得误点击。
自动化程序要求镜像窗口固定成 391×859 时,可以打开「固定尺寸」开关(`SEEU_BASELINE=1`);SeeU 默认不钉,窗口大小不限。

### 3.5 后台浏览器干活,被叫出来

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant ST as 后台浏览器
  participant W as 看门狗
  participant B as 浏览器
  participant F as 桌面反馈
  AI->>ST: 隐身拉起 Safari / Chrome 并打开页面
  alt 这个浏览器你正开着
    ST-->>AI: 不碰(只给 SeeU 用)
  else 没开着
    ST->>B: 拉起后马上藏起来<br/>(Safari 不露窗口,<br/>Chrome 露 0.2~0.4 秒)
    ST->>W: 开看门狗,<br/>每 0.3 秒看一眼窗口露没露
    loop 干活
      AI->>B: 读网页 / 点击 / 填<br/>(Safari 走 Apple 事件开关,<br/>Chrome 走调试端口)
      F-->>U: 悬浮标只写 SeeU,<br/>卡片写「Safari 在后台隐身干活,<br/>别点开它」,看画面变灰
    end
    opt 你点击了程序坞图标或「看画面」
      B-->>W: 窗口露出来了
      W->>W: 约 0.3 秒内发现<br/>(窗口在别的桌面时约 1.5 秒),<br/>记下「被叫出来过」
      W->>F: 悬浮窗自己展开「卡住了:<br/>被叫到桌面上了 / 怎么办:<br/>一键重开」+ 提示条
      W->>W: 后台自动取证一次
      AI->>B: 再点击 / 再打字
      W-->>AI: 一律拒绝(藏回去也不放行)
      U->>ST: 看完后运行一键重开
      ST->>B: 关掉 → 隐身重开 → 标签照原样开回来
      ST->>W: 新的看门狗
    end
    AI->>ST: 干完退出
  end
```

### 3.6 Electron App 走调试端口(以 VS Code 为例)

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant C as 调试端口
  participant A as Electron App
  participant F as 桌面反馈
  AI->>E: 在 VS Code 里改一段字并保存
  alt 要改的是你自己开着的那份
    E->>A: 接不上调试端口,走老办法<br/>(辅助功能 → 后台打字)
    E->>A: ⌘S 这类先按菜单里对应的<br/>「文件 → 保存」,后台完成
    E-->>AI: 成功,<br/>并说明按的是哪个菜单
  else 交给 SeeU 独立干
    alt SeeU 单独打开的那份已经在跑
      E->>C: 直接接上
    else 还没开
      E->>C: 开 SeeU 单独打开的那份<br/>(单独配置,随机端口,<br/>只对本机开放)
      C->>A: 一出窗口就藏起来,<br/>前台还给你(可能闪一下)
    end
    F-->>U: 悬浮窗写「正在操作 VS Code」
    C->>A: 让页面以为自己有焦点
    alt 焦点在 VS Code 内置终端 / 要打危险命令 /<br/>要按运行、调试键(F5 这类)
      C-->>E: 拒绝(安全底线)
      E-->>AI: refused「这一步请你自己来」
    else 正常
      C->>A: 读整个文件 / 写字 / 发 ⌘S 保存
      C-->>E: 发出去了(这条路读不回结果)
      E-->>AI: unverified<br/>(请 AI 再读一次文件核对)
    end
    opt 你点击程序坞把它叫出来
      F-->>U: 约 0.3 秒内停手(在别的桌面时约 1.5 秒),<br/>悬浮窗自己展开说明 + 提示条
      U->>E: 看完运行一键重开<br/>(同样的文件)
    end
    E->>C: 干完关掉,端口跟着关
  end
```

### 3.7 Windows 预览版 : 点击一个按钮

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标窗口
  participant F as 桌面反馈
  AI->>E: 点击某个按钮<br/>(编号 / 名字 / 屏幕位置)
  E->>F: 悬浮标「SeeU」呼吸,<br/>卡片写「正在点『确定』」
  E->>S: 安全底线检查
  alt 命中(锁屏中(含停在锁屏时钟那一页)、管理员窗口、读不出是哪个程序<br/>或是不是管理员、命令行窗口、密码 App、<br/>开始菜单 / Windows 搜索 / 设置、<br/>SeeU 自己的悬浮窗、运行 SeeU 的 AI 客户端自己…)<br/>你自己开着的浏览器、启动器(PowerToys Run 这类): 只看不动
    S-->>E: 拒绝
    E-->>AI: refused「这一步请你自己来」
    AI-->>U: 转告
  else 通过
    E->>E: 找目标:编号先核对控件还在不在<br/>(不在就不点击,请 AI 先再看一次),<br/>名字先找控件,找不到再在认字结果里找
    Note over E: 同一个程序开着几个窗口 : 最上面的换了就不点击,<br/>请 AI 用「#窗口号」指定。<br/>按钮叫「清空回收站」「关机」「注销」这类危险名字 → 不点击<br/>编辑器里的「运行」「调试」按钮和菜单、内置终端 → 不点击
    opt 只有屏幕位置(或认字结果)
      E->>E: 画面靠得住吗<br/>(窗口被挡、机器很忙、在别的虚拟桌面)
      alt 靠不住
        E-->>AI: 不点击,请改按编号或先再看一次
      end
    end
    F-->>U: 紫色代理光标移到按钮上
    E->>R: 第 1 档:后台点击
    R->>A: 给那一点下的子窗口发鼠标消息<br/>(不抢前台、不动鼠标)
    E->>E: 核实(画面、窗口标题、<br/>控件内容、读回的文字,<br/>任一变了就算生效)
    alt 生效
      E-->>AI: delivered<br/>(结果写明按到的是哪个控件)
    else 没生效
      E->>S: 能往下借吗
      alt 窗口在别的虚拟桌面
        S-->>E: 不借、不把你切过去
        E-->>AI: refused「请你切过去,或把窗口挪过来」
      else 借用鼠标 = 关
        E-->>AI: 停下,说明卡在哪
      else 借用鼠标 = 问我
        F-->>U: 橙色提示条:要借一下
        E-->>AI: ask_user(你答应了 AI 再来一次)
      else 借用鼠标 = 开(默认)
        E->>S: 跟别的 SeeU 任务排队借<br/>(一次只借给一个,最多等 15 秒)
        Note over E,S: 排不上 → busy。<br/>后台那一下已经发出去了的,改报 ineffective(busy_after_try),<br/>请 AI 先看一眼再决定
        opt 这个控件能「按下」(按钮、勾选框、<br/>下拉、选项这类能直接触发的)
          loop 你正在动鼠标键盘(最多等约 3 秒)
            S->>S: 等你停手
          end
          alt 同一个按钮 20 秒内刚借前台按过、画面没变
            E->>E: 这次跳过借前台,直接往下借真鼠标
          else 3 秒后还在用
            E-->>AI: refused(user_busy)<br/>「你正在用电脑,先不借前台」
          else 停手了
            F-->>U: 光标颜色不变,名字加「 · 借前台」
            E->>R: 第 2 档:借前台按下
            R->>A: 拉到前台约 0.03~0.2 秒按下,<br/>马上把前台还你
            alt 生效
              E-->>AI: delivered
            else 是按钮、按下了但画面没变
              E-->>AI: unverified<br/>(以按钮为准,不再往下借真鼠标)
            else 别的控件没变化
              E->>E: 接着往下借真鼠标
            end
          end
        end
        E->>R: 第 3 档:借真鼠标(不是按钮,<br/>或按不下去时)
        R->>S: 你在用电脑吗
        loop 最近 1 秒动过鼠标键盘(最多等 6 秒)
          S->>S: 等你停手
        end
        alt 一直在用
          E-->>AI: refused「你正在用电脑,先不借」
        else 停手了
          F-->>U: 亮橙色代理光标,<br/>悬浮窗变橙写「正在借用你的系统鼠标」<br/>(这几秒不挡鼠标,用完 2.5 秒恢复)
          opt 灯光 = 抢占(默认)或被控
            F-->>U: 屏幕四周橙色光圈
          end
          R->>A: 拉到前台、核对那一点没被挡,<br/>真鼠标点击(约 0.2 秒)
          R->>A: 鼠标放回原处,前台还给原来的程序
          E->>E: 核实
          E-->>AI: delivered,或失败(卡在哪·原因·怎么办)
        end
      end
    end
  end
```

跟 Mac(3.2)的主要不同 : Windows 没有私有接口那一档,后台点击是给窗口发消息;中间多一档「借前台按下」,比借真鼠标快、不动鼠标;不用开任何系统授权。

### 3.8 Windows 预览版 : 网页走后台浏览器

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant N as 允许名单
  participant B as 后台浏览器
  participant F as 桌面反馈
  AI->>E: 打开某个网页
  opt 锁着屏
    E-->>AI: refused(锁屏时网页工具也不做)
  end
  E->>N: 这个网站在名单里吗<br/>(I See 开着时不限)
  alt 不在
    E-->>AI: refused「不在允许名单」
    AI-->>U: 问你要不要加
    opt 你答应了
      AI->>N: 加进名单,再开一次
    end
  else 在
    alt 后台浏览器已经在跑
      E->>B: 直接接上
    else 还没开
      E->>B: 起一份 SeeU 专用的 Chrome 或 Edge<br/>(无界面、单独配置、随机端口,<br/>只对本机开放,不碰你自己的浏览器)
    end
    loop 干活
      AI->>E: 看网页 / 按编号点击 / 填
      E->>B: 走调试端口
      alt 光标在密码框、验证码框、银行卡框
        B-->>E: 不打字、不按会改内容的键
        E-->>AI: refused「这一步请你自己来」
      else 正常
        B-->>E: 核实(点击 : 比页面文字和网址；<br/>打字 : 读回)
        alt 对上了
          E-->>AI: delivered
        else 点击了但页面看不出变化
          E-->>AI: unverified
        else 打字读回没看到
          E-->>AI: ineffective(不按回车)
        end
        Note over E,B: 按键这条路读不回结果,一律 unverified
      end
      F-->>U: 悬浮窗写正在操作网页,<br/>「看画面」变灰(没有窗口可看)
    end
    opt 网站要登录
      AI-->>U: 请你自己登
      U->>E: 同意叫出来
      E->>B: 先逐页问 : 有没有没保存的内容
      opt 有没保存的,或网页没回话
        E-->>AI: refused(unsaved),什么都不关
        AI-->>U: 问你还要不要,<br/>你说不要了才重开
      end
      E->>B: 关掉,开成普通窗口
      U->>B: 自己登录
      E->>B: 关掉窗口,无界面重开<br/>(登录留在这份配置里；<br/>关之前同样先问有没有没保存的)
    end
  end
```

浏览器里不长按、不拖动(这两样按屏幕位置操作,会绕开允许名单),网页上的东西只按编号点击。

### 3.9 Linux 预览版 : 点击一个按钮、往输入框里写字

分两张 : 第一张点击按钮,第二张往输入框里写字。

**第一张 : 点击一个按钮**

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标窗口
  participant F as 桌面反馈
  AI->>E: 点击某个按钮<br/>(编号 / 名字 / 屏幕位置)
  E->>F: 悬浮标「SeeU」呼吸,<br/>卡片写「正在点『确定』」
  E->>S: 安全底线检查
  alt 命中(终端、密码框、锁屏中、「设置」、<br/>运行 SeeU 的 AI 客户端自己…)<br/>你自己开着的浏览器、启动器 : 只看不动<br/>按钮 / 菜单叫「清空回收站」「关机」「注销」「运行」这类 : 不点击
    S-->>E: 拒绝
    E-->>AI: refused「这一步请你自己来」
    AI-->>U: 转告
  else 通过
    E->>E: 排队 : 同一个窗口一次一个任务,最多等 30 秒
    Note over E: 按位置点击、排了 3 秒以上才轮到 :<br/>窗口挪了或改了大小就不点击(stale)<br/>(Linux 拍不到窗口截图,不比点击处的画面)
    E->>E: 找目标:回到上次看的那个窗口<br/>(同名的几个窗口不写错),<br/>编号先核对控件还在不在
    alt 按编号 / 名字,控件自己能按
      F-->>U: 紫色代理光标滑到目标
      E->>R: 第 1 档:按控件
      R->>A: 按控件自己的动作<br/>(不动鼠标键盘、不抢前台、被挡着也行)
      E->>E: 核实(控件、窗口标题变了,<br/>或读回的文字对上)
      alt 变了
        E-->>AI: delivered
      else 控件灰着
        E-->>AI: ineffective
      else 看不出变化
        E-->>AI: unverified(不再借真鼠标,请 AI 先看一眼)
      end
    else 只有屏幕位置,或后台做不到<br/>(VS Code 的输入框,模拟器)
      opt 只有屏幕位置
        E->>E: 那一点被别的窗口挡着吗
        alt 挡着
          E-->>AI: 不点击,请改按编号或先再看一次
        end
      end
      E->>S: 能借吗
      alt 锁屏、系统弹框开着、停在活动概览、<br/>问不到你在不在用电脑(当你在用)、<br/>窗口最小化或在别的工作区
        S-->>E: 不借
        E-->>AI: refused(写明原因)
      else 借用鼠标 = 关
        E-->>AI: 停下,说明卡在哪
      else 借用鼠标 = 问我
        F-->>U: 橙色提示条:要借一下
        E-->>AI: ask_user(你答应了 AI 再来一次)
      else 借用鼠标 = 开(默认)
        E->>S: 跟别的 SeeU 任务排队,一次一个
        R->>S: 系统远程操作授权
        alt 从没允许过
          S-->>AI: refused(need_grant)<br/>「请你运行一次 python3 -m seeu 检查 --fix,<br/>在弹框里点击允许」
        else 允许过但授权失效了
          S-->>U: 系统可能再弹框,等你 20 秒
          Note over S: 没点击允许 → refused(need_grant),作废旧授权
        end
        loop 最近 1 秒动过鼠标键盘(最多等 6 秒)
          S->>S: 等你停手
        end
        alt 一直在用
          E-->>AI: refused「你正在用电脑,先不借」
        else 停手了
          F-->>U: 橙色署名光标 + 屏幕四周橙色光圈,<br/>悬浮窗自己展开「正在借用你的系统鼠标」,<br/>借完 2.5 秒收回
          R->>A: 拉到前台、挪指针,点击
          R->>A: 指针放回原处,前台还给原来的程序<br/>(你已经自己切到别的程序就不拉回)
          E->>E: 核实
          E-->>AI: delivered,或失败(卡在哪·原因·怎么办)
        end
      end
    end
  end
```

**第二张 : 往输入框里写字**

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全·让路
  participant R as 操作路线
  participant A as 目标窗口
  participant F as 桌面反馈
  AI->>E: 往某个框里写一段字(可带「打完回车」)
  E->>S: 安全底线检查
  Note over S: 危险命令不打 · 锁屏不做 · 你自己开着的浏览器不写<br/>密码类的框、内嵌终端、不是输入框 → 不写<br/>能执行命令的框里,sudo 这类再拦一次
  E->>E: 找框 : 指定了就用它(不能按屏幕位置指定)<br/>没指定就依次用上次写过的框、有焦点的框、<br/>窗口里唯一的输入框,都没有才请 AI 指定
  E->>E: 记下框里原来的字
  alt 框允许直接改字
    F-->>U: 紫色代理光标滑到框上
    E->>R: 第 1 档 : 用控件接口把字插到光标处<br/>(不抢前台、不动键盘)
  else 不允许(Chrome、Electron 这类),或插字出错
    E->>S: 能借键盘吗(同 第一张 的「能借吗」)
    alt 借用鼠标 = 关 / 问我
      E-->>AI: refused / ask_user
    else 开(默认)
      S->>S: 排队 → 等你停手
      R->>A: 点进框 → 核对焦点还在这个框、<br/>不在密码框或终端 → 确认前台
      loop 逐个按键
        R->>A: 每 20 个字、每次换行前确认<br/>目标窗口还在最前面,换了就停
      end
      Note over R,A: 超过 200 个字,或有中文这类按键打不出的字 :<br/>整段借剪贴板贴,贴完还你原来剪贴板里的字<br/>(剪贴板里是图片或文件时不贴,照实报做不到)
      Note over E: 借的结果 : 排不上 → busy,你在用 → user_busy,<br/>没授权 → need_grant,中途你切走 / 问不到前台 → partial
    end
  end
  E->>E: 核对 : 1.2 秒内读回里多出这段字?
  alt 多出来了
    E-->>AI: delivered(记住这个框,下次不指定就写这里)
  else 对不上 / 字序乱
    E-->>AI: unverified(回车不按)
  end
  opt 要回车,而且是 delivered
    alt 多行框
      R->>A: 直接插一个换行
    else 单行框
      R->>A: 用它自己的「确认」动作
    else 两样都不行、设置允许借
      R->>A: 借键盘按回车(单行框先点进去,按之前再核对焦点)
    else 不允许借
      E-->>AI: 不按,照实说
    end
  end
```

跟 Windows(3.7)的主要不同 : Linux 的后台只有「按控件」这一档(不能给窗口发鼠标消息),做不到就直接借真鼠标键盘;借之前要过系统的远程操作授权(要你先运行一次「检查 --fix」点击允许);锁屏、系统弹框开着时一律不借。

### 3.10 Linux 预览版 : 网页走后台浏览器

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant N as 允许名单
  participant B as 后台浏览器
  participant F as 桌面反馈
  AI->>E: 打开某个网页
  opt 锁着屏
    E-->>AI: refused(锁屏时网页工具也不做)
  end
  E->>N: 这个网站在名单里吗<br/>(I See 开着时不限)
  alt 不在
    E-->>AI: refused「不在允许名单」
    AI-->>U: 问你要不要加
    opt 你答应了
      AI->>N: 加进名单,再开一次
    end
  else 在
    alt 后台浏览器已经在跑
      E->>B: 直接接上
    else 还没开
      E->>B: 起一份 SeeU 专用的 Chromium 或 Chrome<br/>(无界面、单独配置、随机端口,<br/>只对本机开放,不碰你自己的浏览器)
    end
    loop 干活
      AI->>E: 看网页 / 按编号点击 / 填
      E->>B: 走调试端口
      alt 光标在密码框、验证码框、银行卡框
        B-->>E: 不打字、不按会改内容的键
        E-->>AI: refused「这一步请你自己来」
      else 正常
        B-->>E: 核实(点击 : 比页面文字和网址；<br/>打字 : 读回)
        alt 对上了
          E-->>AI: delivered
        else 点击了但页面看不出变化
          E-->>AI: unverified
        else 打字读回没看到
          E-->>AI: ineffective(不按回车)
        end
        Note over E,B: 按键这条路读不回结果,一律 unverified
      end
      F-->>U: 悬浮窗写正在操作网页,<br/>「看画面」变灰(没有窗口可看)
    end
    opt 网站要登录
      AI-->>U: 请你自己登
      U->>E: 同意叫出来
      E->>B: 先逐页问 : 有没有没保存的内容
      opt 有没保存的,或网页没回话
        E-->>AI: refused(unsaved),什么都不关
        AI-->>U: 问你还要不要,<br/>你说不要了才重开
      end
      E->>B: 关掉,开成普通窗口
      U->>B: 自己登录
      E->>B: 关掉窗口,无界面重开<br/>(登录留在这份配置里；<br/>关之前同样先问有没有没保存的)
    end
  end
```

跟 Windows(3.8)一样;不同只在浏览器 : Linux 用 Chromium 或 Chrome(Ubuntu 上 snap 版 Chromium 也行)。你自己开着的浏览器 SeeU 只看不动(点击、打字、按键、滚动都拒),网页一律交给这份后台浏览器。

### 3.11 按键盘上的键 / 快捷键(原生 App)

> 按键**没有借真键盘的退路** : 后台按不进就照实报,不会借你的键盘再按一遍(怕回车、⌘V 这类按两次)。

```mermaid
sequenceDiagram
  autonumber
  participant AI as AI / 项目
  participant E as SeeU 入口
  participant S as 安全
  participant R as 操作路线
  participant A as 目标 App
  participant F as 桌面反馈
  AI->>E: 按回车 / ⌘S / Tab …
  E->>F: 卡片写「正在按 ⌘S」(带原因的话写灰字)
  E->>E: 排队(同一个 App 一次一个任务,最多等 30 秒)
  Note over E: 等不到 → busy；设备被别的项目占着 → refused<br/>别的任务刚动过这个 App 的焦点 → failed(focus_moved),<br/>请 AI 先点击一下那个地方再按
  E->>S: 危险快捷键?<br/>(清空废纸篓、锁屏、注销、强制退出)
  opt 是
    S-->>AI: refused
  end
  E->>S: 编辑器里的运行 / 调试键?<br/>(F5、⌘R 这类)
  opt 是
    S-->>AI: refused(run_in_editor)<br/>「这一步请你自己按」
  end
  alt SeeU 单独打开的那份(VS Code、Chrome…)在跑
    E->>R: 按窗口标题找到对应页面<br/>(认不出 → wrong_window)
    alt 焦点在内置终端 / 密码框,或网站不在允许名单
      R-->>AI: refused
    else 正常
      R->>A: 走调试端口发键
      R-->>AI: unverified(这条路读不回结果)
    end
  else 别的情况(原生 App、你自己开着的浏览器)
    E->>S: 按之前查一圈
    Note over S: 会把字放进框里 / 提交的键 :<br/>光标在密码、验证码、银行卡框 → refused<br/>浏览器 : 当前网页不在允许名单 → refused<br/>回车 / 空格 : 焦点按钮叫「删除」这类危险名字,<br/>或在浏览器自己的按钮、插件页上 → refused<br/>焦点在编辑器内置终端 → refused<br/>指明了窗口而 App 没回话 → failed(no_reply)
    alt 带 ⌘ 的单字符键、菜单里有同快捷键的项(浏览器除外)
      R->>A: 按那个菜单项(比如「文件 → 保存」)
      alt 画面变了
        R-->>AI: delivered(写明按的是哪个菜单)
      else 没变 / App 迟迟不回话
        R-->>AI: unverified(不再发键,免得做两遍)
      end
    else ⌘A 而菜单里「全选」是灰的(App 藏着时常见)
      R->>A: 找到有焦点的输入框,直接把选中范围设成全文,读回核对
      R-->>AI: delivered
    else 其余
      R->>A: 只聚焦不置前,<br/>指明了窗口先核对焦点在那个窗口(不在 → wrong_window)
      R->>S: 发键前再查一遍密码框、终端、窗口
      R->>A: 把键直接投给目标进程(后台,不动你的键盘)
      E->>E: 核实 : 先比截图,再比文字、光标、焦点
      alt 变了
        E-->>AI: delivered
      else 往输入框打一个字,文字和光标都读得到却都没动
        E-->>AI: ineffective(真没进去)
      else 看不出
        E-->>AI: unverified「先看一眼,别直接重按」
      end
    end
  end
```

### 3.12 在你自己开着的 Safari / Chrome 里查看、点击、填写

> 这是你平时用的那个浏览器(不是 3.5 的后台浏览器)。SeeU 只碰**允许名单里的网站**,名单只有你能加 : AI 要加,得先问你,把你的原话带上。
> 三条路按顺序试 : ① 浏览器插件 ② 浏览器自带的「允许 Apple 事件里的 JavaScript」开关 ③ 辅助功能(谁都有,但只读得到当前显示的那个标签页)。Firefox 这类只有第 ③ 条。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant AI as AI / 项目
  participant W as SeeU 网页层
  participant P as 三条路<br/>(插件 / 开关 / 辅助功能)
  participant B as 你的浏览器
  participant F as 桌面反馈
  AI->>W: 看这个网页
  opt SeeU 单独打开的那份(调试端口)在跑
    W->>B: 走它；名单外的页不读
  end
  W->>P: ① 插件装好、连着?
  alt 网站已允许
    P->>B: 读出网页(编号清单 + 文字)
  else 插件没允许这个网站
    P-->>W: 「在网页上点击 SeeU 图标允许」<br/>(开着 I See 就换下一条)
  else 浏览器不许插件碰的页(应用商店等)
    P-->>W: 换下一条,并写明原因
  end
  W->>P: ② 开关开着、网站在允许名单?
  alt 在
    P->>B: 读出网页
  else 不在名单
    P-->>W: 没指定标签 → 退到 ③；<br/>指定了标签 → not_allowed_ae
  end
  W->>P: ③ 辅助功能(只读当前显示的标签页)
  W-->>AI: 清单 + 走的是哪条路
  AI->>W: 点击 12 号 / 往 5 号框里填字
  W->>W: 只认上一次看到的清单<br/>(没看过、换了标签 → stale,先再看一眼)
  W->>W: 打字前查 : 危险命令、<br/>密码 / 验证码 / 银行卡框 → refused<br/>(网页里打字必须带框的编号)
  W->>B: 现查这一刻的网址
  alt 已经跳到名单外的网站
    W-->>AI: 不做,说明原因
  else 还在名单里
    P->>B: 点击 / 填(不动你的鼠标键盘)
    W->>W: 核实 : 点击完比页面文字和网址<br/>(约 1.5 秒内最多再读 4 次)；打字读回
    alt 生效
      W-->>AI: delivered
    else 没开 I See、做不成
      F-->>U: 悬浮窗自己展开「卡住了:原因 / 怎么办」
      W-->>AI: 失败(原因 · 怎么办)
    else 开着 I See、页面变了
      W->>W: 自动重看再做,最多 3 次
    end
  end
  opt AI 要开新网站,而它不在名单里(没开 I See)
    W-->>AI: 不打开,请 AI 先问你
    AI-->>U: 「要不要允许 xxx.com?」
    U-->>AI: 可以
    AI->>W: 加名单(带上你的原话)
    W->>F: 提示条写明加了哪个网站、你的原话前 40 字<br/>(原话是空的 → refused)
    Note over U,F: 走插件那条路的,还要你在网页上亲手点击一次 SeeU 图标
  end
```

不做的事 : 浏览器里不长按、不拖动、不按坐标点击;滚动先问网页能不能滚。

### 3.13 几个任务同时用 SeeU(排队调度)

> 「任务」= 一个 AI 会话或一个自动化项目。同一个 App(Windows、Linux 上是同一个窗口)一次只让一个任务动手;借真鼠标全电脑一次只借给一个任务。

```mermaid
sequenceDiagram
  autonumber
  participant T1 as 任务 1<br/>(如 Claude)
  participant T2 as 任务 2<br/>(如 Codex)
  participant Q as SeeU 排队
  participant A as 同一个 App
  participant F as 桌面反馈
  T1->>Q: 要点击 A 里的按钮
  Q->>A: 没人占 → 任务 1 动手
  F-->>F: 任务 1 的光标(名牌「Claude」)
  T2->>Q: 也要动 A
  Q-->>T2: 排队等(最多 30 秒)
  F-->>F: 任务 2 的光标打瞌睡(Zz)、变淡,<br/>灵动岛下段写「排队中」
  loop 任务 1 做得久(比如打一长段字)
    T1->>Q: 每 20 秒报一次「还在做」,别人插不进来
  end
  A-->>T1: 这一步做完
  Q->>Q: 给任务 1 留 5 秒接着做下一步<br/>(有人已经排了 10 秒以上,就不再续,让出)
  alt 30 秒内轮到任务 2
    opt 这一步是按位置点击,而且排了 3 秒以上
      Q->>A: 比一下点击处附近的画面、窗口位置
      alt 变了(超过 3%)/ 窗口挪了
        Q-->>T2: 不点击,stale「先重新看一眼」
      end
    end
    opt 任务 1 动过 A 的焦点,任务 2 要打字 / 按键又没指定输入框
      Q-->>T2: failed(focus_moved)<br/>「指定输入框再打,点击框和打字连着做完」
    end
    Q->>A: 任务 2 动手
  else 等满 30 秒
    Q-->>T2: busy「忙,稍后再试」(不硬插队)
  end
  opt 任何任务要借真鼠标
    Q->>Q: 全电脑排一个队,最多等 15 秒<br/>(等不到 → busy)
    Q->>Q: 等过的话,轮到时重拍一张「动作前」画面再比
  end
  opt 某个任务意外退出没放手
    Q->>Q: 2 分钟没报到当卡死,自动清掉
  end
```

只在**同一个 App** 上排队 : 任务 1 在备忘录、任务 2 在 VS Code,各干各的,不用等。Mac 和 Linux 上,浏览器和 SeeU 单独打开的那份里,点击和滚动走网页里的脚本,不占 App,只有打字占;Windows 上一律占。

## ④ 状态图

### 4.1 后台浏览器

```mermaid
stateDiagram-v2
  NotOpen: 没开着
  Hidden: 藏着干活
  Out: 被叫出来
  Stopped: 停手
  [*] --> NotOpen
  NotOpen --> Hidden: 隐身拉起(你自己开着就不碰)
  Hidden --> Hidden: 读 / 点击 / 打字
  Hidden --> Out: 你点击了程序坞图标或看画面
  Out --> Stopped: 约 0.3 秒内发现(在别的桌面约 1.5 秒),悬浮窗展开说明 + 提示条 + 取证
  Stopped --> Stopped: 再操作一律拒绝(藏回去也不放行)
  Stopped --> Hidden: 你运行一键重开(标签照原样)
  Hidden --> NotOpen: 干完退出
```

### 4.2 悬浮标和悬浮窗

```mermaid
stateDiagram-v2
  None: 不显示
  Badge: 悬浮标
  Win: 悬浮窗
  Borrow: 借用提示(自动展开的)
  WinBorrow: 你开着的悬浮窗,换成借用提示
  Stuck: 卡住说明
  Island: 灵动岛
  [*] --> None
  None --> Badge: SeeU 开始动手(每次从悬浮标开始,不记上次)
  Badge --> Win: 你点开
  Win --> Badge: 你点击收起,或 60 秒没动作
  Badge --> None: 自动 · 再 60 秒没动作,淡出
  Badge --> Borrow: 自动 · 借鼠标 / 借键盘 / 借前台 / 切桌面
  Borrow --> Badge: 自动 · 还回去 2.5 秒后收回
  Win --> WinBorrow: 自动 · 借鼠标 / 借键盘 / 借前台 / 切桌面
  WinBorrow --> Win: 自动 · 还完换回来,不替你收
  Badge --> Stuck: 自动 · 某一步卡住
  Win --> Stuck: 自动 · 某一步卡住
  Stuck --> Win: 自动 · AI 接着干活,窗口还开着
  Stuck --> Badge: 你点击收起,或 1 小时没人理
  state Win {
    Live: 看画面
    Steps: 看操作
    [*] --> Live
    Live --> Steps: 点击「看操作」(后台浏览器只有这个)
    Steps --> Live: 点击「看画面」
  }
  Badge --> Island: 两个以上任务同时在跑(位置跟悬浮标共用)
  Island --> Badge: 只剩一个
  note right of Badge
    平时只写「SeeU」,I See 开着时写「I See」
    圆点颜色 = 当前模式(紫 = 后台,橙 = 借鼠标,可在设置里改),呼吸 = 在干活
  end note
  note left of Win
    AI 在用时:「正在…」下面灰字写原因
    按钮栏多一个「原因」开关(默认开)
  end note
  note left of Borrow
    四种提示,各写一句
    借鼠标「正在借用你的系统鼠标」、借键盘「正在借用你的系统键盘」
    借前台「正在把应用切到最前面」、切桌面「可能切到应用所在桌面」(切桌面只在 Mac)
  end note
  note right of Island
    点开每个任务一行
    排序:借鼠标 > 卡住 > 最近有动作
  end note
```

### 4.3 I See(我知风险,授权先做再说)

```mermaid
stateDiagram-v2
  Off: 关
  On: 开
  [*] --> Off
  Off --> On: 你亲手点击悬浮窗按钮(SeeU 不点击自己,AI 不替你开)/ 你自己用命令行打开
  On --> Off: 你关掉
  On --> Off: 默认 24 小时到期自动关(浏览器额外权限还开着就提醒你关)
  state On {
    Work: 干活
    Try: 换办法
    Skip: 跳过
    Halt: 卡住
    [*] --> Work
    Work --> Try: 遇到问题不停下问你
    Try --> Work: 换通了(网页变了自动重看再做,最多 3 次)
    Try --> Skip: 做不了,后面不靠它(记一笔,最后汇报)
    Skip --> Work
    Try --> Halt: 后面都靠它(立刻停下报告)
  }
  note right of Off
    关着时做不到就直接报告
    卡在哪、原因、怎么办
    只管网页操作 · 让路、密码框、安全底线开了也照样有效
  end note
```

## ⑤ 思维导图

SeeU 能做的全部事情,一张图看完。

```mermaid
mindmap
  root((SeeU))
    看
      截图认字
      辅助功能读控件
      网页元素清单
    做
      点击 · 长按
      打字 · 按键 · 菜单
      滚动 · 卡住补拖
      拖动 : 镜像后台 · 其余借鼠标
    六类场景
      Safari
      Chrome 等浏览器
      Electron App
      原生 App
      模拟器
      iPhone 镜像
    不打扰你
      后台点击 · 不抢前台
      让路 · 借鼠标排队
      几个 AI 一起用 · 同 App 轮流
      后台浏览器
      调试端口
    让你看得见
      悬浮窗 · 悬浮标
      灵动岛 · 多任务
      代理光标 · 光圈
      提示条
      AI 写的原因
      借鼠标一律提示
      借前台 · 切桌面也提示
    守底线
      安全底线写死
      密码 App 不碰
      不点击自己的悬浮标
      AI 规矩:不替你提交和付款
      I See 我知风险
    出事有据
      检查授权
      一键取证
      被叫出来就停手
    谁来用
      Python 程序
      AI · MCP 加 Skill
      一条命令接 Claude、Codex、Cursor 等
      手动加 WorkBuddy、豆包、千问
      AI 自己加 DeepSeek、Kimi、ZCode 等
      后台打开 App · 千问、DeepSeek 等
      命令行
```
