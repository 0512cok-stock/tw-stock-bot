import datetime as dt
import re
import requests
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK TC", "Noto Sans CJK JP", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False

TWSE_URL = "https://www.twse.com.tw/rwd/zh/fund/BFI82U"
TPEX_URL = "https://www.tpex.org.tw/web/stock/3insti/3insti_summary/3itrdsum_result.php"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def fetch_twse(day):
    r = requests.get(
        TWSE_URL,
        params={"type": "day", "dayDate": day.strftime("%Y%m%d"), "response": "json"},
        headers=HEADERS,
        timeout=30,
    )
    j = r.json()
    return j if j.get("stat") == "OK" else None


def twse_num(row):
    return int(row[3].replace(",", "")) / 1e8


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", str(s)).strip()


def to_int(s):
    try:
        return int(float(strip_tags(s).replace(",", "")))
    except ValueError:
        return None


def collect_rows(obj, out):
    """從 JSON 裡找出所有「一列資料」(只含文字或數字的清單)"""
    if isinstance(obj, list):
        if len(obj) >= 2 and all(not isinstance(x, (list, dict)) for x in obj):
            out.append(obj)
        else:
            for x in obj:
                collect_rows(x, out)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_rows(v, out)


def html_rows(text):
    rows = []
    for tr in re.findall(r"<tr.*?>(.*?)</tr>", text, re.S):
        cells = [strip_tags(c) for c in re.findall(r"<t[dh].*?>(.*?)</t[dh]>", tr, re.S)]
        if cells:
            rows.append(cells)
    return rows


def fetch_tpex(day):
    """回傳 (外資, 投信, 自營商) 買賣超,單位億元;失敗回傳 None"""
    roc = f"{day.year - 1911}/{day.month:02d}/{day.day:02d}"
    for fmt in ("json", "htm"):
        rows = []
        try:
            r = requests.get(
                TPEX_URL,
                params={"l": "zh-tw", "t": "D", "p": "1", "d": roc, "o": fmt},
                headers=HEADERS,
                timeout=30,
            )
            if fmt == "json":
                collect_rows(r.json(), rows)
            else:
                rows = html_rows(r.text)
        except Exception as e:
            print(f"上櫃({fmt})讀取失敗:{e}")
            continue

        vals = {}
        for row in rows:
            name = strip_tags(row[0])
            v = to_int(row[-1])
            if name and v is not None and name not in vals:
                vals[name] = v / 1e8

        foreign = next((v for k, v in vals.items() if k.startswith("外資及陸資") and "不含" in k), None)
        trust = vals.get("投信")
        dealer = vals.get("自營商合計", vals.get("自營商"))
        if None in (foreign, trust, dealer):
            print(f"上櫃({fmt})欄位無法辨識,抓到的名稱:{list(vals)[:12]}")
            continue
        print(f"上櫃資料OK({fmt}):外資{foreign:.1f} 投信{trust:.1f} 自營商{dealer:.1f}")
        return foreign, trust, dealer
    return None


def main():
    tw = dt.timezone(dt.timedelta(hours=8))
    now = dt.datetime.now(tw)
    today = now.date()
    # 排程被延遲到半夜才跑時,目標改為最近一個交易日,不要因為跨日就跳過
    overnight = now.hour < 12

    data = None
    for i in range(8):
        data = fetch_twse(today - dt.timedelta(days=i))
        if data:
            break
    if not data:
        raise SystemExit("找不到資料")

    yesterday = (today - dt.timedelta(days=1)).strftime("%Y%m%d")
    if data["date"] != today.strftime("%Y%m%d") and not (
        overnight and data["date"] == yesterday
    ):
        # 半夜補發只接受昨天的資料,避免休市日排程延遲到隔天早上重複發
        print("今天沒有新資料(休市或尚未公布),不發文")
        raise SystemExit(0)

    rows = {r[0]: twse_num(r) for r in data["data"]}
    foreign = rows["外資及陸資(不含外資自營商)"] + rows["外資自營商"]
    trust = rows["投信"]
    dealer = rows["自營商(自行買賣)"] + rows["自營商(避險)"]

    scope = "上市"
    source = "臺灣證券交易所"
    tpex = fetch_tpex(dt.datetime.strptime(data["date"], "%Y%m%d").date())
    if tpex:
        foreign += tpex[0]
        trust += tpex[1]
        dealer += tpex[2]
        scope = "上市+上櫃"
        source = "臺灣證券交易所、證券櫃檯買賣中心"
    else:
        print("沒有取得上櫃資料,這次只用上市資料")
    total = foreign + trust + dealer

    names = ["外資", "投信", "自營商", "三大法人合計"]
    values = [foreign, trust, dealer, total]
    BG, CARD, BORDER = "#F8FAFC", "#FFFFFF", "#E2E8F0"
    INK, MUTED, PANEL = "#0F172A", "#64748B", "#F1F5F9"
    UP, UP_BG, DOWN, DOWN_BG = "#DC2626", "#FEE2E2", "#16A34A", "#DCFCE7"
    colors = [UP if v >= 0 else DOWN for v in values]

    d = data["date"]
    date_text = f"{d[:4]}/{d[4:6]}/{d[6:]}"

    fig = plt.figure(figsize=(9, 9), dpi=120)
    fig.patch.set_facecolor(BG)
    fig.add_artist(FancyBboxPatch(
        (0.03, 0.03), 0.94, 0.94, boxstyle="round,pad=0,rounding_size=0.025",
        facecolor=CARD, edgecolor=BORDER, linewidth=1.2,
        transform=fig.transFigure, zorder=0))
    fig.text(0.09, 0.925, "台股盤後籌碼速報", fontsize=15, color=MUTED, va="center")
    fig.text(0.91, 0.925, date_text, fontsize=15, color=MUTED, va="center", ha="right")
    fig.text(0.09, 0.878, f"三大法人買賣超（{scope}）", fontsize=30, color=INK,
             va="center", fontweight="bold")
    total_text = fig.text(0.09, 0.812, f"{total:+,.1f}", fontsize=52,
                          color=UP if total >= 0 else DOWN, va="center",
                          fontweight="bold")
    fig.canvas.draw()
    bbox = total_text.get_window_extent().transformed(fig.transFigure.inverted())
    fig.text(bbox.x1 + 0.012, bbox.y0 + 0.012, "億元", fontsize=20,
             color=MUTED, va="bottom")
    capsule_x = bbox.x1 + 0.097
    fig.add_artist(FancyBboxPatch(
        (capsule_x, 0.782), 0.24, 0.052,
        boxstyle="round,pad=0,rounding_size=0.026",
        facecolor=UP_BG if total >= 0 else DOWN_BG, edgecolor="none",
        transform=fig.transFigure, zorder=1))
    fig.text(capsule_x + 0.12, 0.808,
             "▲ 合計買超" if total >= 0 else "▼ 合計賣超", fontsize=19,
             color=UP if total >= 0 else DOWN, va="center", ha="center",
             fontweight="bold", zorder=2)

    ax = fig.add_axes([0.09, 0.30, 0.82, 0.40])
    ax.set_facecolor(CARD)
    bars = ax.bar(names, values, color=colors, width=0.58, zorder=3)
    ax.axhline(0, color=BORDER, linewidth=1.2, zorder=2)
    ax.grid(axis="y", color=BORDER, linestyle="--", linewidth=0.9, zorder=1)
    ax.set_axisbelow(True)
    for sp in ["top", "right", "left"]:
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(BORDER)
    ax.set_yticks([])
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(["外資", "投信", "自營商", "合計"], fontsize=15, color=INK)
    for b, v in zip(bars, values):
        ax.annotate(f"{v:+,.1f}", (b.get_x() + b.get_width() / 2, v),
                    ha="center", va="bottom" if v >= 0 else "top", fontsize=16,
                    fontweight="bold", color=UP if v >= 0 else DOWN,
                    xytext=(0, 6 if v >= 0 else -6), textcoords="offset points")
    ax.margins(y=0.18)

    for k, (label, v) in enumerate(zip(names[:3], values[:3])):
        left = 0.09 + k * 0.283
        fig.add_artist(FancyBboxPatch(
            (left, 0.115), 0.263, 0.125,
            boxstyle="round,pad=0,rounding_size=0.018",
            facecolor=PANEL, edgecolor="none",
            transform=fig.transFigure, zorder=1))
        fig.text(left + 0.1315, 0.205, f"{label}（億元）", fontsize=13.5,
                 color=MUTED, ha="center", va="center", zorder=2)
        fig.text(left + 0.1315, 0.152, f"{v:+,.1f}", fontsize=21,
                 color=UP if v >= 0 else DOWN, ha="center", va="center",
                 fontweight="bold", zorder=2)
    fig.text(0.5, 0.068, f"資料來源：{source}｜僅供參考，不構成投資建議",
             fontsize=12.5, color=MUTED, ha="center", va="center")
    fig.savefig("chart.png", facecolor=BG)
    plt.close(fig)

    def word(v):
        return "買超" if v >= 0 else "賣超"

    def icon(v):
        return "🔴" if v > 0 else ("🟢" if v < 0 else "⚪")

    caption = (
        f"📊 【台股籌碼速報】{date_text} 三大法人買賣超（{scope}）\n\n"
        f"{icon(foreign)} 外資{word(foreign)}：{abs(foreign):,.1f} 億元\n"
        f"{icon(trust)} 投信{word(trust)}：{abs(trust):,.1f} 億元\n"
        f"{icon(dealer)} 自營商{word(dealer)}：{abs(dealer):,.1f} 億元\n"
        f"{icon(total)} 三大法人合計{word(total)}：{abs(total):,.1f} 億元\n\n"
        f"資料來源：{source}\n僅供參考，不構成投資建議。\n"
        "#台股 #三大法人 #籌碼面 #每日盤後"
    )
    with open("caption_chart.txt", "w", encoding="utf-8") as f:
        f.write(caption)
    print("完成:chart.png")


main()
