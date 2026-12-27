import datetime as dt
import os
import requests
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK TC", "Noto Sans CJK JP", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False

TWSE_URL = "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# 乾淨白底卡片風配色
BG = "#F8FAFC"
CARD = "#FFFFFF"
BORDER = "#E2E8F0"
INK = "#0F172A"
MUTED = "#64748B"
PANEL = "#F1F5F9"
UP, UP_BG = "#DC2626", "#FEE2E2"      # 紅增
DOWN, DOWN_BG = "#16A34A", "#DCFCE7"  # 綠減
FLAT, FLAT_BG = "#64748B", "#F1F5F9"  # 平盤


def trend_style(change):
    if change > 0:
        return UP, UP_BG, "▲", "🔴"
    if change < 0:
        return DOWN, DOWN_BG, "▼", "🟢"
    return FLAT, FLAT_BG, "—", "⚪"


def fetch(day):
    """回傳該日上市信用交易統計;休市或未公布回傳 None"""
    r = requests.get(
        TWSE_URL,
        params={"date": day.strftime("%Y%m%d"), "selectType": "MS", "response": "json"},
        headers=HEADERS,
        timeout=30,
    )
    j = r.json()
    if j.get("stat") != "OK":
        return None
    rows = {row[0]: row for row in j["tables"][0]["data"]}

    def num(name, idx):
        return int(rows[name][idx].replace(",", ""))

    return {
        "date": day,
        # 融資金額單位:仟元 -> 億元
        "margin_amount": num("融資金額(仟元)", 5) / 1e5,
        "margin_amount_prev": num("融資金額(仟元)", 4) / 1e5,
        "margin_lots": num("融資(交易單位)", 5),
        "short_lots": num("融券(交易單位)", 5),
        "short_lots_prev": num("融券(交易單位)", 4),
    }


def streak(history):
    """融資餘額連增/連減天數(以最新一日往回數,含最新一日)"""
    diffs = [history[i]["margin_amount"] - history[i - 1]["margin_amount"]
             for i in range(1, len(history))]
    if not diffs or diffs[-1] == 0:
        return 0
    sign = 1 if diffs[-1] > 0 else -1
    count = 0
    for d in reversed(diffs):
        if (d > 0) == (sign > 0) and d != 0:
            count += 1
        else:
            break
    return sign * count


def observation(history, latest, short_change):
    parts = []
    s = streak(history)
    if s >= 2:
        parts.append(f"融資餘額連續 {s} 個交易日增加")
    elif s <= -2:
        parts.append(f"融資餘額連續 {abs(s)} 個交易日減少")
    amounts = [d["margin_amount"] for d in history]
    hi, lo = max(amounts), min(amounts)
    pos = (latest["margin_amount"] - lo) / (hi - lo) if hi > lo else 0.5
    if pos >= 0.8:
        parts.append("目前處於近 20 日高檔區")
    elif pos <= 0.2:
        parts.append("目前處於近 20 日低檔區")
    else:
        parts.append("目前處於近 20 日區間整理")
    if abs(short_change) >= 10000:
        if short_change > 0:
            parts.append(f"融券單日大增 {abs(short_change):,} 張，空方力道升溫")
        else:
            parts.append(f"融券單日大幅回補 {abs(short_change):,} 張，空單退場明顯")
    return "，".join(parts) + "。"


def draw(history, latest, change, short_change):
    dates = [d["date"].strftime("%m/%d") for d in history]
    amounts = [d["margin_amount"] for d in history]
    color, color_bg, arrow, _ = trend_style(change)
    scolor, _, _, _ = trend_style(short_change)
    date_text = latest["date"].strftime("%Y/%m/%d")

    fig = plt.figure(figsize=(9, 9), dpi=120)
    fig.patch.set_facecolor(BG)
    # 主體白色圓角卡片
    card = FancyBboxPatch(
        (0.03, 0.03), 0.94, 0.94,
        boxstyle="round,pad=0,rounding_size=0.025",
        facecolor=CARD, edgecolor=BORDER, linewidth=1.2,
        transform=fig.transFigure, zorder=0,
    )
    fig.add_artist(card)

    # 【上方 KPI 區】
    fig.text(0.09, 0.925, "台股盤後籌碼速報", fontsize=15, color=MUTED, va="center")
    fig.text(0.91, 0.925, date_text, fontsize=15, color=MUTED, va="center", ha="right")
    fig.text(0.09, 0.878, "上市融資餘額", fontsize=30, color=INK, va="center",
             fontweight="bold")
    amount_text = fig.text(0.09, 0.812, f"{latest['margin_amount']:,.1f}",
                           fontsize=52, color=INK, va="center", fontweight="bold")
    # 量測大字實際寬度,讓「億元」緊貼數字右側、膠囊再接在其右邊
    fig.canvas.draw()
    bbox = amount_text.get_window_extent().transformed(fig.transFigure.inverted())
    unit_x = bbox.x1 + 0.012
    fig.text(unit_x, bbox.y0 + 0.012, "億元", fontsize=20, color=MUTED, va="bottom")
    capsule_x = unit_x + 0.085
    # 增減膠囊標籤
    capsule = FancyBboxPatch(
        (capsule_x, 0.782), 0.26, 0.052,
        boxstyle="round,pad=0,rounding_size=0.026",
        facecolor=color_bg, edgecolor="none",
        transform=fig.transFigure, zorder=1,
    )
    fig.add_artist(capsule)
    fig.text(capsule_x + 0.13, 0.808, f"{arrow} {change:+,.1f} 億",
             fontsize=19, color=color,
             va="center", ha="center", fontweight="bold", zorder=2)

    # 【中間折線圖區】
    ax = fig.add_axes([0.09, 0.30, 0.82, 0.40])
    ax.set_facecolor(CARD)
    x = list(range(len(dates)))
    lo, hi = min(amounts), max(amounts)
    span = (hi - lo) or 1
    ymin, ymax = lo - span * 0.18, hi + span * 0.18
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.4, len(dates) - 0.6)
    ax.plot(x, amounts, color=color, linewidth=3, zorder=3)
    ax.fill_between(x, amounts, ymin, color=color, alpha=0.10, zorder=2)
    ax.grid(axis="y", color=BORDER, linestyle="--", linewidth=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(BORDER)
    ax.set_yticks([])
    # X 軸水平顯示 6 個日期,包含最新交易日
    n = len(dates)
    idx = sorted({round(i * (n - 1) / 5) for i in range(6)})
    ax.set_xticks(idx)
    ax.set_xticklabels([dates[i] for i in idx], fontsize=13, color=MUTED)
    ax.tick_params(axis="x", length=0, pad=8)

    # 高點 / 低點 / 最新一天圓點與標註
    hi_i = amounts.index(hi)
    lo_i = amounts.index(lo)
    for i, va, dy in [(hi_i, "bottom", 10), (lo_i, "top", -10)]:
        if i == n - 1:
            continue
        ax.scatter([i], [amounts[i]], s=55, color=color, zorder=4)
        ax.annotate(f"{amounts[i]:,.1f}", (i, amounts[i]), ha="center", va=va,
                    fontsize=13, color=MUTED, xytext=(0, dy),
                    textcoords="offset points")
    # 最新一天只保留圓點(白色外框),數值已在上方 KPI 大字顯示,不再標註
    ax.scatter([n - 1], [amounts[-1]], s=170, color=color,
               edgecolors="white", linewidths=2.5, zorder=5)

    # 【下方 3 欄資訊卡】
    cols = [
        ("上市融資張數", f"{latest['margin_lots']:,}", INK),
        ("上市融券餘額(張)", f"{latest['short_lots']:,}", INK),
        ("融券較前日增減(張)", f"{short_change:+,}", scolor),
    ]
    for k, (label, value, vcolor) in enumerate(cols):
        left = 0.09 + k * 0.283
        panel = FancyBboxPatch(
            (left, 0.115), 0.263, 0.125,
            boxstyle="round,pad=0,rounding_size=0.018",
            facecolor=PANEL, edgecolor="none",
            transform=fig.transFigure, zorder=1,
        )
        fig.add_artist(panel)
        fig.text(left + 0.1315, 0.205, label, fontsize=13.5, color=MUTED,
                 ha="center", va="center", zorder=2)
        fig.text(left + 0.1315, 0.152, value, fontsize=21, color=vcolor,
                 ha="center", va="center", fontweight="bold", zorder=2)

    # 【最底層頁尾】
    fig.text(0.5, 0.068, "資料來源:臺灣證券交易所｜僅供參考,不構成投資建議",
             fontsize=12.5, color=MUTED, ha="center", va="center")
    fig.savefig("margin.png", facecolor=BG)
    plt.close(fig)


def main():
    tw = dt.timezone(dt.timedelta(hours=8))
    now = dt.datetime.now(tw)
    today = now.date()
    # 排程被延遲到半夜才跑時,改用最近一個交易日,不要因為跨日就跳過
    manual_latest = os.environ.get("USE_LATEST", "").lower() == "true"
    use_latest = manual_latest or now.hour < 12

    # 往前收集最近 20 個交易日,畫走勢圖用
    history = []
    for i in range(45):
        day = today - dt.timedelta(days=i)
        if day.weekday() >= 5:
            continue
        data = fetch(day)
        if data:
            history.append(data)
            if len(history) >= 20:
                break
    if not history:
        raise SystemExit("找不到融資餘額資料")

    latest = history[0]
    if (
        now.hour < 12
        and not manual_latest
        and latest["date"] not in (today, today - dt.timedelta(days=1))
    ):
        # 半夜補發只接受昨天的資料,避免休市日排程延遲到隔天早上重複發
        print("最近交易日不是昨天,避免重複發文,跳過")
        raise SystemExit(0)
    if latest["date"] != today and not use_latest:
        print("今天沒有新資料(休市或尚未公布),不發文")
        raise SystemExit(0)

    history.reverse()
    change = latest["margin_amount"] - latest["margin_amount_prev"]
    short_change = latest["short_lots"] - latest["short_lots_prev"]
    date_text = latest["date"].strftime("%Y/%m/%d")

    draw(history, latest, change, short_change)

    _, _, _, m_icon = trend_style(change)
    _, _, _, s_icon = trend_style(short_change)
    caption = (
        f"📊 【台股籌碼速報】{date_text} 上市融資融券\n\n"
        f"{m_icon} 融資餘額：{latest['margin_amount']:,.1f} 億元"
        f"（較前日 {change:+,.1f} 億元）\n"
        f"　融資張數：{latest['margin_lots']:,} 張\n\n"
        f"{s_icon} 融券餘額：{latest['short_lots']:,} 張"
        f"（較前日 {short_change:+,} 張）\n\n"
        f"💡 今日觀察：{observation(history, latest, short_change)}\n\n"
        "資料來源：臺灣證券交易所\n"
        "僅供參考，不構成投資建議。\n"
        "#台股 #融資餘額 #籌碼面 #每日盤後"
    )
    with open("caption_margin.txt", "w", encoding="utf-8") as f:
        f.write(caption)
    print("完成:margin.png")
    print(caption)


main()
