import datetime as dt
import os
import requests
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Noto Sans CJK TC", "Noto Sans CJK JP", "Noto Sans CJK SC"]
plt.rcParams["axes.unicode_minus"] = False

TWSE_URL = "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN"
HEADERS = {"User-Agent": "Mozilla/5.0"}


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


def main():
    tw = dt.timezone(dt.timedelta(hours=8))
    today = dt.datetime.now(tw).date()
    use_latest = os.environ.get("USE_LATEST", "").lower() == "true"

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
    if latest["date"] != today and not use_latest:
        print("今天沒有新資料(休市或尚未公布),不發文")
        raise SystemExit(0)

    history.reverse()
    dates = [d["date"].strftime("%m/%d") for d in history]
    amounts = [d["margin_amount"] for d in history]

    change = latest["margin_amount"] - latest["margin_amount_prev"]
    short_change = latest["short_lots"] - latest["short_lots_prev"]
    date_text = latest["date"].strftime("%Y/%m/%d")

    fig, ax = plt.subplots(figsize=(8, 8), dpi=150)
    color = "#e53935" if change >= 0 else "#2e7d32"  # 台股習慣:紅增綠減
    ax.plot(dates, amounts, color=color, linewidth=2.5, marker="o", markersize=4)
    ax.fill_between(range(len(dates)), amounts, min(amounts), color=color, alpha=0.12)
    ax.set_title(f"{date_text} 上市融資餘額(億元)", fontsize=20, pad=20)
    ax.tick_params(axis="x", labelsize=11, rotation=45)
    ax.tick_params(axis="y", labelsize=12)
    ax.annotate(
        f"{latest['margin_amount']:,.1f} 億\n({change:+,.1f} 億)",
        (len(dates) - 1, amounts[-1]),
        ha="right",
        va="bottom" if change >= 0 else "top",
        fontsize=16,
        xytext=(-6, 8 if change >= 0 else -8),
        textcoords="offset points",
    )
    ax.margins(y=0.15)
    ax.grid(axis="y", alpha=0.3)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.text(0.5, 0.01, "資料來源:臺灣證券交易所 · 僅供參考,不構成投資建議",
             ha="center", fontsize=10, color="#666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig("margin.png")

    def word(v):
        return "增加" if v >= 0 else "減少"

    caption = (
        f"{date_text} 上市融資餘額更新\n"
        f"融資餘額 {latest['margin_amount']:,.1f} 億元,"
        f"較前一交易日{word(change)} {abs(change):,.1f} 億元;"
        f"融資張數 {latest['margin_lots']:,} 張。\n"
        f"融券餘額 {latest['short_lots']:,} 張,"
        f"較前一交易日{word(short_change)} {abs(short_change):,} 張。\n\n"
        "資料來源:臺灣證券交易所\n僅供參考,不構成投資建議。"
    )
    with open("caption_margin.txt", "w", encoding="utf-8") as f:
        f.write(caption)
    print("完成:margin.png")
    print(caption)


main()
