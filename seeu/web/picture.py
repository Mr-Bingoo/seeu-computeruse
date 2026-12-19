"""往网页里插一张图片(三个系统共用,只有纯逻辑,怎么发动作由外面传进来)。

两种放法(网页那头在 extension/background.js 的 img_*):
- 不给 target:往光标所在的编辑器派一个带图片的粘贴事件 —— 不弹选文件框、不碰用户的剪贴板;
- 给 target:先让网页的「选文件」框改由 SeeU 接手,再点那一项(如「插入图片」菜单里的「浮动图片」),网页要文件时直接给它。

图片会从用户电脑传到那个网站 → 只收真正的图片(看文件开头的字节,不看后缀名)、限大小,网站照旧要在允许名单里。
"""
import base64
import os
import time
import uuid

MAX_BYTES = 8 * 1024 * 1024
CHUNK = 300 * 1024               # base64 后一片多长(4 的倍数)。Safari 走命令行参数(总共 1MB 封顶),Chrome 插件一条消息也是 1MB
SEEN_WAIT = (0.7, 1.0, 1.5, 2.0, 2.5)          # 交出去以后隔多久看一次网页有没有跟着上传
FEED_WAIT = (0.3, 0.5, 0.7, 1.0, 1.5)      # 点完以后隔多久看一次网页要没要文件

NO_PATH = "没给图片路径。给用户指定的那张图片的完整路径"
NO_FILE = "没找到这个图片文件:\u2068{path}\u2069。跟用户核对一下路径"
CANT_READ = "这个图片文件读不了({why}):多半是系统没给权限,请用户把图片放到别的文件夹(如项目文件夹)再给一次路径"
NOT_IMAGE = "没插:这个文件不是图片(只收 PNG、JPG、GIF、WebP、BMP)"
TOO_BIG = "没插:图片太大({mb} MB),一次最多 {max} MB。先缩小再插"
PASTED = "图片交给网页了(放在光标的位置;没动用户的剪贴板),插上没有网页里核对不了:网页这边没有截图可看,请用户看一眼有没有这张图,别直接再插一次(会插两张)"
PASTED_AT = "图片交给表格了(放在 {at} 附近;没动用户的剪贴板),插上没有网页里核对不了:网页这边没有截图可看,请用户看一眼有没有这张图,别直接再插一次(会插两张)"
NOT_TAKEN = "图片发给网页了,但网页没说接没接住。网页这边没有截图可看,请用户看一眼有没有这张图;没有的话,改成给 target:网页「插入」菜单里会打开选文件框的那一项"
OUT = "没插:光标现在不在能放图片的地方。先点一下正文(或用名称框跳到要放的格子),再插"
SECRET = "没插:光标在{kind}里,SeeU 不碰(这一步请你自己来)"
USE_MENU = "没插:这个表格不收粘贴的图片。先点开网页的「插入 → 图片」,再用那一项(如「浮动图片」「单元格图片」)的编号当 target 重新插"
FED = "网页要选文件时,图片已经直接给它了(没弹选文件框)。上传要一会儿;网页这边没有截图可看,过几秒请用户看一眼有没有这张图,别直接再插一次"
SEEN = "交出去以后网页跟着上传了东西,多半插上了"
NOT_SEEN = "等了几秒,没看到网页上传图片:可能没接住(页面刚打开时会这样),也可能只是慢。过几秒请用户看一眼,确定没有这张图再重插"
NOT_ASKED = "点了,但网页没有要文件:这一项多半只是打开了下一层菜单。先 see,再把会打开选文件框的那一项的编号当 target"
REFUSED_TYPE = "没插:网页不收这种文件({why})"
MAYBE = "图片发出去后没等到网页回话,不知道插上没有。先 see 看一眼,别直接再插一次({why})"


class BadImage(ValueError):
    code = "bad_args"


def kind(head):
    """看开头的字节认图片 → (类型, 后缀);不是图片 → None。"""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif", ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if head[:2] == b"BM" and head[6:10] == b"\0\0\0\0" and len(head) >= 26:
        return "image/bmp", ".bmp"
    return None


def load(path):
    """读图片 → dict(id, name, type, b64)。不行抛 BadImage(话是给 AI 看的)。"""
    p = str(path or "").strip()
    if not p:
        raise BadImage(NO_PATH)
    p = os.path.abspath(os.path.expanduser(p))
    if not os.path.isfile(p):
        raise BadImage(NO_FILE.format(path=p))
    try:
        n = os.path.getsize(p)
        if n > MAX_BYTES:
            raise BadImage(TOO_BIG.format(mb=round(n / 1048576, 1), max=MAX_BYTES // 1048576))
        with open(p, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as ex:
        raise BadImage(CANT_READ.format(why=ex.__class__.__name__)) from ex
    k = kind(data[:32])
    if not k:
        raise BadImage(NOT_IMAGE)
    if len(data) > MAX_BYTES:
        raise BadImage(TOO_BIG.format(mb=round(len(data) / 1048576, 1), max=MAX_BYTES // 1048576))
    stem, ext = os.path.splitext(os.path.basename(p))
    ok = (".jpg", ".jpeg") if k[1] == ".jpg" else (k[1],)
    return dict(id=uuid.uuid4().hex, name=stem + (ext if ext.lower() in ok else k[1]), type=k[0], b64=base64.b64encode(data).decode())


def send(act, img):
    """一片片送进网页。act(动作, 值)。"""
    b = img["b64"]
    for k, at in enumerate(range(0, len(b), CHUNK)):
        v = dict(id=img["id"], k=k, b64=b[at: at + CHUNK])
        if not k:
            v.update(name=img["name"], type=img["type"])
        act("img_add", v)


def _why(t):
    """网页自己写的那段(收哪些文件)原样给,不翻。"""
    return "只收 \u2068" + t[3:] + "\u2069" if t.startswith("只收 ") else t


def _seen(act, img, sleep):
    """网页有没有跟着上传 → 给 AI 的一句旁证(没看到不等于没插上)。"""
    for w in SEEN_WAIT:
        sleep(w)
        try:
            if (act("img_state", img["id"]) or {}).get("up"):
                return SEEN
        except Exception:   # noqa: BLE001
            return None
    return NOT_SEEN


def insert(act, img, res, tap=None, not_done=(), sleep=time.sleep):
    """把图放进网页 → SeeU 的结果。res(outcome, reason, **kw) 造结果;tap() = 点 target 那一项(不给 = 粘贴到光标处)。
    not_done:这些错误码 = 明确没做。"""
    try:
        send(act, img)
        if tap is None:
            try:
                st = act("img_paste", img["id"]) or {}
            except Exception as ex:   # noqa: BLE001
                if getattr(ex, "code", None) in not_done:
                    raise
                return res("unverified", MAYBE.format(why=str(ex)[:80]))
            if st.get("secret"):
                return res("refused", SECRET.format(kind=st["secret"]))
            if st.get("out"):
                return res("ineffective", OUT, code="not_found")
            if st.get("menu"):
                return res("ineffective", USE_MENU, code="bad_args")
            if not st.get("took"):
                return res("unverified", NOT_TAKEN, how="粘贴事件")
            return res("unverified", PASTED_AT.format(at=st["at"]) if st.get("at") else PASTED, how="粘贴事件", note=_seen(act, img, sleep))
        act("img_arm", img["id"])
        r = tap() or {}
        if r.get("outcome") in ("refused", "busy", "ask_user") or r.get("outcome") == "failed" and r.get("code") in not_done:
            return r
        bad = r if r.get("outcome") == "failed" else None      # 点那一下说不准点没点上:看网页要没要文件再说(直接报没成,AI 会再插一张)
        st = {}
        for w in FEED_WAIT:
            sleep(w)
            try:
                st = act("img_state", img["id"]) or {}
            except Exception as ex:   # noqa: BLE001 —— 点完页面换了:图可能给了、可能没给
                return res("unverified", MAYBE.format(why=str(ex)[:80]))
            if st.get("fed") or st.get("refused"):
                break
        if st.get("refused"):
            return res("ineffective", REFUSED_TYPE.format(why=_why(str(st["refused"])[:80])), code="bad_args")
        if not st.get("fed") and bad:
            return bad
        if not st.get("fed"):
            return res("ineffective", NOT_ASKED, code="not_found")
        return res("unverified", FED, note=_seen(act, img, sleep))      # 给的那一下在网页里晚 0.05 秒才派出去,也要等它派完再收
    finally:
        try:
            act("img_drop", None)
        except Exception:   # noqa: BLE001
            pass
