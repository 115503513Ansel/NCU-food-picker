"""把 NCU Food Picker 餐廳資料庫 (.xlsx) 匯入 SQLite。

安裝：pip install openpyxl
用法：python import_restaurants.py 餐廳資料庫.xlsx [food_picker.db]
重複執行會以 Excel 內容重建資料表。
"""
import re
import sqlite3
import sys

from openpyxl import load_workbook

DAYS = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]

SCHEMA = """
DROP VIEW  IF EXISTS restaurant_prices;
DROP TABLE IF EXISTS menu_items;
DROP TABLE IF EXISTS opening_hours;
DROP TABLE IF EXISTS restaurants;

CREATE TABLE restaurants (
    id               INTEGER PRIMARY KEY,
    name             TEXT NOT NULL UNIQUE,
    category         TEXT,
    emoji            TEXT,
    description      TEXT,
    google_maps_url  TEXT,
    apple_maps_url   TEXT,
    phone            TEXT,
    order_url        TEXT,
    source           TEXT,
    updated_on       TEXT
);

-- weekday: 1=週一 ... 7=週日。公休或未填的日子沒有資料列。
-- close_time <= open_time 代表跨夜營業。
CREATE TABLE opening_hours (
    restaurant_id  INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    weekday        INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),
    open_time      TEXT NOT NULL,
    close_time     TEXT NOT NULL,
    PRIMARY KEY (restaurant_id, weekday, open_time)
);

CREATE TABLE menu_items (
    id             INTEGER PRIMARY KEY,
    restaurant_id  INTEGER NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    price          INTEGER,
    category       TEXT,
    is_signature   INTEGER NOT NULL DEFAULT 0,
    note           TEXT
);

-- 價格區間只計主餐與套餐
CREATE VIEW restaurant_prices AS
SELECT r.id, r.name, MIN(m.price) AS price_min, MAX(m.price) AS price_max
FROM restaurants r
LEFT JOIN menu_items m
       ON m.restaurant_id = r.id AND m.category IN ('主餐', '套餐')
GROUP BY r.id;
"""


def text(value):
    """空白儲存格轉成 None，其他轉成去頭尾空白的字串。"""
    if value is None:
        return None
    return str(value).strip() or None


def rows(sheet):
    """每列回傳 (列號, {表頭: 值})。"""
    values = sheet.iter_rows(values_only=True)
    header = [text(h) for h in next(values)]
    for number, row in enumerate(values, start=2):
        yield number, dict(zip(header, row))


def parse_hours(value, where):
    """'11:00-14:00,17:00-21:00' -> [('11:00','14:00'), ('17:00','21:00')]"""
    value = text(value)
    if value is None:
        print(f"警告：{where} 營業時間空白")
        return []
    if value == "公休":
        return []
    slots = []
    for part in value.split(","):
        match = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", part)
        if not match:
            print(f"警告：{where} 格式無法解析：{part!r}")
            continue
        slots.append(tuple(t.zfill(5) for t in match.groups()))
    return slots


def import_workbook(xlsx_path, db_path):
    book = load_workbook(xlsx_path, data_only=True)
    db = sqlite3.connect(db_path)
    db.execute("PRAGMA foreign_keys = ON")
    try:
        # 整個匯入包在同一個交易裡，中途出錯就全部復原
        script = "BEGIN;" + SCHEMA
        db.executescript(script)
        ids = {}
        for number, row in rows(book["餐廳"]):
            name = text(row.get("店名"))
            if not name:
                continue
            if name in ids:
                print(f"警告：第 {number} 列店名重複，略過：{name}")
                continue
            updated = row.get("更新日期")
            if hasattr(updated, "date"):
                updated = updated.date().isoformat()
            cursor = db.execute(
                "INSERT INTO restaurants (name, category, emoji, description,"
                " google_maps_url, apple_maps_url, phone, order_url, source,"
                " updated_on) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (name, *(text(row.get(k)) for k in (
                    "類型", "Emoji", "一句話介紹", "Google Maps 連結",
                    "Apple Maps 連結", "電話", "線上點餐連結", "資料來源")),
                 text(updated)),
            )
            ids[name] = cursor.lastrowid
            for weekday, day in enumerate(DAYS, start=1):
                for start, end in parse_hours(row.get(day), f"{name} {day}"):
                    db.execute("INSERT INTO opening_hours VALUES (?,?,?,?)",
                               (ids[name], weekday, start, end))

        for number, row in rows(book["菜單"]):
            shop, item = text(row.get("店名")), text(row.get("品項"))
            if not shop and not item:
                continue
            if shop not in ids or not item:
                print(f"警告：菜單第 {number} 列缺品項或店名不在餐廳清單，略過")
                continue
            db.execute(
                "INSERT INTO menu_items (restaurant_id, name, price, category,"
                " is_signature, note) VALUES (?,?,?,?,?,?)",
                (ids[shop], item, row.get("價格"), text(row.get("分類")),
                 int(text(row.get("招牌")) == "是"), text(row.get("備註"))),
            )
        db.commit()
        for table in ("restaurants", "opening_hours", "menu_items"):
            count = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table}: {count} 筆")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    import_workbook(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "food_picker.db")
