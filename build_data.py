"""餐廳資料轉換工具（資料組使用）

用法：  python build_data.py [Excel 檔名]      （沒給檔名就用 NCU_Food_Picker_filled.xlsx）

它會讀取 Excel 的「餐廳」「菜單」兩張工作表，先檢查資料，沒有錯誤才會產生：
  1. restaurants.json  給前端使用／備份
  2. food.db           SQLite 資料庫，給後端 Flask 使用（用店名更新，id 不會亂跳）
  3. 自動更新 home.html 裡 DATA_START ~ DATA_END 之間的餐廳資料
"""
import json
import os
import re
import sqlite3
import sys

import openpyxl

XLSX = sys.argv[1] if len(sys.argv) > 1 else "NCU_Food_Picker_filled.xlsx"
HTML = "home.html"
DAYS = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]
HOURS_OK = re.compile(r"^\d{1,2}:\d{2}-\d{1,2}:\d{2}(,\d{1,2}:\d{2}-\d{1,2}:\d{2})*$")
PRICED = ("主餐", "套餐")        # 只有這兩種分類會計入價格區間


def s(v):
    return "" if v is None else str(v).strip()


def table(ws):
    """以第一列表頭當欄位名稱（去掉「(自動)」），一列回傳一個 dict；店名空白的列略過。"""
    head = [re.sub(r"\(自動\)", "", s(c.value)).strip() for c in ws[1]]
    for row in ws.iter_rows(min_row=2, values_only=True):
        if s(row[0]):
            yield dict(zip(head, row))


wb = openpyxl.load_workbook(XLSX)   # 不依賴 Excel 算出來的值：價格區間在這裡自己計算
errors, warns = [], []
types = {s(c.value) for c in wb["清單"]["A"][1:] if s(c.value)}

# ---------- 菜單 ----------
menu = {}
for r in table(wb["菜單"]):
    name, dish = s(r["店名"]), s(r["品項"])
    try:
        price = int(float(r["價格"]))
    except (TypeError, ValueError):
        errors.append(f"菜單：{name} 的「{dish}」價格不是數字")
        continue
    menu.setdefault(name, []).append([dish, price, 1 if s(r["招牌"]) == "是" else 0, s(r["分類"])])

# ---------- 餐廳 ----------
spots, names = [], set()
for r in table(wb["餐廳"]):
    n = s(r["店名"])
    if n in names:
        errors.append(f"店名重複：{n}")
    names.add(n)
    if s(r["類型"]) not in types:
        errors.append(f"{n}：類型「{s(r['類型'])}」不在清單裡")
    hours = [s(r[d]) for d in DAYS]
    for d, h in zip(DAYS, hours):
        if not h:
            warns.append(f"{n}：{d} 營業時間沒填（網頁會當作休息）")
        elif h != "公休" and not HOURS_OK.match(h):
            errors.append(f"{n}：{d} 營業時間格式不對「{h}」")
    links = {k: s(r[k]) for k in ("Google Maps 連結", "Apple Maps 連結", "線上點餐連結")}
    for k, v in links.items():
        if v and not v.startswith("http"):
            errors.append(f"{n}：{k} 要以 http 開頭")
    items = menu.get(n, [])
    if not items:
        warns.append(f"{n}：還沒有菜單（不會顯示價格，預算篩選時一律通過）")
    prices = [i[1] for i in items if i[3] in PRICED]
    spots.append({
        "name": n, "emoji": s(r["Emoji"]), "type": s(r["類型"]), "note": s(r["一句話介紹"]),
        "hours": hours,
        "gmap": links["Google Maps 連結"], "amap": links["Apple Maps 連結"],
        "tel": s(r["電話"]), "order": links["線上點餐連結"],
        "menu": items, "min": min(prices) if prices else 0, "max": max(prices) if prices else 0,
    })
for n in set(menu) - names:
    errors.append(f"菜單裡的店名「{n}」不在餐廳清單（店名要完全一致）")

print(f"讀到 {len(spots)} 間餐廳、{sum(len(v) for v in menu.values())} 個菜單品項")
for w in warns[:40]:
    print("  ⚠", w)
if len(warns) > 40:
    print(f"  ⚠ …還有 {len(warns) - 40} 則提醒")
if errors:
    print("\n發現錯誤，請修正 Excel 後再執行：")
    for e in errors:
        print("  ✗", e)
    sys.exit(1)

# ---------- 1. JSON ----------
with open("restaurants.json", "w", encoding="utf-8") as f:
    json.dump(spots, f, ensure_ascii=False, indent=1)

# ---------- 2. SQLite（用店名更新；店家被移除只會標記 active=0，收藏紀錄才不會壞掉）----------
con = sqlite3.connect("food.db")
con.executescript("""
CREATE TABLE IF NOT EXISTS restaurants(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, type TEXT, emoji TEXT, note TEXT,
  gmap TEXT, amap TEXT, tel TEXT, order_url TEXT, price_min INTEGER, price_max INTEGER, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS hours(restaurant_id INTEGER, weekday INTEGER, text TEXT, PRIMARY KEY(restaurant_id, weekday));
CREATE TABLE IF NOT EXISTS menu_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, restaurant_id INTEGER, name TEXT, price INTEGER, category TEXT, signature INTEGER);
""")
con.execute("UPDATE restaurants SET active = 0")
for x in spots:
    con.execute("""INSERT INTO restaurants(name,type,emoji,note,gmap,amap,tel,order_url,price_min,price_max,active)
                   VALUES(?,?,?,?,?,?,?,?,?,?,1)
                   ON CONFLICT(name) DO UPDATE SET type=excluded.type, emoji=excluded.emoji, note=excluded.note,
                     gmap=excluded.gmap, amap=excluded.amap, tel=excluded.tel, order_url=excluded.order_url,
                     price_min=excluded.price_min, price_max=excluded.price_max, active=1""",
                (x["name"], x["type"], x["emoji"], x["note"], x["gmap"], x["amap"], x["tel"], x["order"], x["min"], x["max"]))
    rid = con.execute("SELECT id FROM restaurants WHERE name = ?", (x["name"],)).fetchone()[0]
    con.execute("DELETE FROM hours WHERE restaurant_id = ?", (rid,))
    con.executemany("INSERT INTO hours VALUES(?,?,?)", [(rid, i, h) for i, h in enumerate(x["hours"])])
    con.execute("DELETE FROM menu_items WHERE restaurant_id = ?", (rid,))
    con.executemany("INSERT INTO menu_items(restaurant_id,name,price,category,signature) VALUES(?,?,?,?,?)",
                    [(rid, *m) for m in x["menu"]])
con.commit()
con.close()

# ---------- 3. 同步到 home.html ----------
if os.path.exists(HTML):
    html = open(HTML, encoding="utf-8").read()
    body = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in spots).replace("</", "<\\/")
    block = "// DATA_START（由 build_data.py 自動產生，請勿手動修改）\nconst spots = [\n" + body + "\n];\n// DATA_END"
    html, n = re.subn(r"// DATA_START.*?// DATA_END", lambda m: block, html, flags=re.S)
    if n:
        open(HTML, "w", encoding="utf-8").write(html)
        print("已更新 home.html 的餐廳資料")
    else:
        print("找不到 home.html 裡的 DATA_START／DATA_END 標記，沒有更新網頁")
print("完成：restaurants.json、food.db")
