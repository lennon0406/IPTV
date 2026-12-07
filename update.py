import json
import re
import urllib.request

# 按优先级从高到低填写多个大神的源地址（第 1 个最优先）
UPSTREAM_URLS = [
    "https://raw.githubusercontent.com/大神A/repo/main/live.m3u",
    "https://raw.githubusercontent.com/大神B/repo/main/tv.m3u",
    "https://raw.githubusercontent.com/YueChan/Live/refs/heads/main/IPTV.m3u",
]

TEMPLATE_FILE = "my_template.m3u"
OUTPUT_FILE = "ipv4.m3u"
MAP_FILE = "alias_map.json"

# False = 按底版里每个频道原有的线路数量一对一替换（推荐）
# True  = 把所有大神源里找到的同频道链接全部塞进去
KEEP_ALL_UPSTREAM_LINKS = False

# 常见繁 -> 简字符对照表（无需额外安装第三方库即可自动兼容繁简体）
TRAD_TO_SIMP = str.maketrans({
    "綜": "综", "合": "合", "頻": "频", "道": "道", "衛": "卫", "視": "视",
    "臺": "台", "劇": "剧", "戲": "戏", "電": "电", "影": "影", "體": "体",
    "育": "育", "財": "财", "經": "经", "新": "新", "聞": "闻", "國": "国",
    "際": "际", "鳳": "凤", "凰": "凰", "華": "华", "東": "东", "廣": "广",
    "龍": "龙", "鳳": "凤", "歡": "欢", "樂": "乐", "兒": "儿", "童": "童",
    "動": "动", "畫": "画", "紀": "纪", "錄": "录", "資": "资", "訊": "讯",
    "娛": "娱", "樂": "乐", "音": "音", "樂": "乐", "廣": "广", "播": "播",
    "澳": "澳", "門": "门", "香": "香", "港": "港", "灣": "湾", "語": "语",
    "粵": "粤", "閩": "闽", "臺": "台", "獅": "狮", "城": "城", "衛": "卫",
    "強": "强", "專": "专", "題": "题", "精": "精", "選": "选", "級": "级",
    "超": "超", "清": "清", "藍": "蓝", "光": "光", "畫": "画", "質": "质",
    "賽": "赛", "球": "球", "盃": "杯", "聯": "联", "網": "网", "絡": "络",
    "數": "数", "碼": "码", "時": "时", "報": "报", "導": "导", "訪": "访",
    "談": "谈", "綜": "综", "藝": "艺", "選": "选", "秀": "秀", "聲": "声",
})


def to_simplified(text: str) -> str:
    return text.translate(TRAD_TO_SIMP)


def normalize_key(text: str) -> str:
    """统一归一化：转简体、转小写、去掉多余空格和常见连字符差异"""
    s = to_simplified(text).strip().lower()
    s = re.sub(r"\s+", "", s)
    return s


def extract_tvg_name(extinf_line: str) -> str | None:
    """从 #EXTINF 行提取 tvg-name="..." 的值"""
    match = re.search(r'tvg-name\s*=\s*"([^"]*)"', extinf_line, flags=re.IGNORECASE)
    if match:
        val = match.group(1).strip()
        return val if val else None
    return None


def extract_display_name(extinf_line: str) -> str | None:
    """从 #EXTINF 行提取最后一个逗号后面的频道名称"""
    if "," in extinf_line:
        val = extinf_line.rsplit(",", 1)[1].strip()
        return val if val else None
    return None


def fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def register_stream(index: dict[str, list[str]], key: str | None, url: str) -> None:
    """把频道链接同时登记到精确键和归一化繁简键下"""
    if not key:
        return

    for k in {key.strip(), normalize_key(key)}:
        if not k:
            continue
        bucket = index.setdefault(k, [])
        if url not in bucket:
            bucket.append(url)


def parse_single_m3u(m3u_text: str, streams: dict[str, list[str]]) -> None:
    """解析单个大神源，建立 tvg-name 与逗号后频道名的索引"""
    pending_tvg_name = None
    pending_display_name = None

    for raw_line in m3u_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("#EXTINF:"):
            pending_tvg_name = extract_tvg_name(line)
            pending_display_name = extract_display_name(line)
            continue

        if not line.startswith("#") and (pending_tvg_name or pending_display_name):
            # 优先登记 tvg-name，同时也登记逗号后的显示名作为备查
            register_stream(streams, pending_tvg_name, line)
            register_stream(streams, pending_display_name, line)
            pending_tvg_name = None
            pending_display_name = None


def fetch_all_upstreams(url_list: list[str]) -> dict[str, list[str]]:
    """依次抓取所有多个大神源；单个源失败不影响其余源"""
    merged_streams: dict[str, list[str]] = {}
    for url in url_list:
        try:
            text = fetch_text(url)
            parse_single_m3u(text, merged_streams)
            print(f"[成功] 已读取上游源: {url}")
        except Exception as e:
            print(f"[跳过] 读取失败 ({url}): {e}")
    return merged_streams


def load_alias_map(path: str) -> dict[str, list[str]]:
    """读取 alias_map.json，支持单字符串或字符串列表"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw_map = json.load(f)
    except FileNotFoundError:
        return {}

    parsed: dict[str, list[str]] = {}
    if isinstance(raw_map, dict):
        for k, v in raw_map.items():
            if isinstance(v, str):
                parsed[k] = [v]
                parsed[normalize_key(k)] = [v]
            elif isinstance(v, list):
                items = [str(x) for x in v if str(x).strip()]
                parsed[k] = items
                parsed[normalize_key(k)] = items
    return parsed


def build_lookup_candidates(
    tvg_name: str | None,
    display_name: str | None,
    alias_map: dict[str, list[str]],
) -> list[str]:
    """
    生成查询候选键顺序：
    1. tvg-name 原文 & 繁简归一化
    2. alias_map 中针对 tvg-name 或 display_name 配置的别名
    3. 逗号后 display_name 原文 & 繁简归一化
    """
    candidates: list[str] = []

    def add_key(k: str | None):
        if not k:
            return
        for variant in (k.strip(), normalize_key(k)):
            if variant and variant not in candidates:
                candidates.append(variant)

    # 第一顺位：tvg-name
    add_key(tvg_name)

    # 别名映射补充
    for raw_key in (tvg_name, display_name):
        if raw_key:
            for mapped in alias_map.get(raw_key, []) + alias_map.get(normalize_key(raw_key), []):
                add_key(mapped)

    # 第二顺位：逗号后的频道名称
    add_key(display_name)

    return candidates


def main():
    upstream_map = fetch_all_upstreams(UPSTREAM_URLS)
    alias_map = load_alias_map(MAP_FILE)

    with open(TEMPLATE_FILE, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

    out_lines: list[str] = []
    pending_extinf: str | None = None
    pending_tvg_name: str | None = None
    pending_display_name: str | None = None
    used_index: dict[str, int] = {}

    for raw_line in lines:
        line = raw_line.strip()

        if line.startswith("#EXTINF:"):
            pending_extinf = raw_line
            pending_tvg_name = extract_tvg_name(raw_line)
            pending_display_name = extract_display_name(raw_line)
            # 完整保留 #EXTINF 整行（tvg-name、tvg-logo、group-title、频道名全部不动）
            out_lines.append(raw_line)
            continue

        if pending_extinf is not None and line and not line.startswith("#"):
            lookup_keys = build_lookup_candidates(
                pending_tvg_name, pending_display_name, alias_map
            )

            matched_