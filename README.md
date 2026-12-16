# 🍜 NCU Food Picker

「吃啥」是給中央大學附近用餐者的餐廳抽籤工具。選好用餐時段、預算與餐廳類型，就能從符合條件且在該時段營業的店家中隨機抽出一間，查看菜單、營業時間和導航資訊。

## 在自己的電腦上啟動

準備 **Python 3** 和 **C 編譯器**。Windows 的指令使用 GCC，macOS 和 Linux 使用 `cc`。專案已在 Windows、Python 3.11 和 Chrome 上測試。

第一次下載專案時，先在終端機執行以下指令。已有專案的組員可以直接在 VS Code 開啟包含 `server.py` 和 `auth.c` 的資料夾，再開啟終端機。

```sh
git clone https://github.com/115503513Ansel/NCU-food-picker.git
cd NCU-food-picker
```

### Windows（PowerShell）

```powershell
python -m pip install --target .packages -r requirements.txt
gcc auth.c -o auth-aligned.exe
python server.py
```

### macOS 或 Linux

```sh
python3 -m pip install --target .packages -r requirements.txt
cc auth.c -o auth
python3 server.py
```

終端機顯示網址後，保留這個視窗，在瀏覽器開啟 **[http://127.0.0.1:8081/](http://127.0.0.1:8081/)**。請透過這個網址使用新版會員功能。直接開啟 `home.html` 或使用 VS Code Live Server 會跳過 Python 伺服器。

按 `Ctrl+C` 可以停止伺服器。下次開啟時，只需執行最後一行啟動指令。修改 `auth.c` 後，請先停止伺服器並重新編譯，再啟動網站。

## 試玩流程

1. **訪客抽籤**　選擇早餐、午餐或晚餐，設定預算和餐廳類型。按「開始抽籤」，再選「直接抽籤」。如果沒有符合條件的店家，可以放寬預算、切換時段或將類型改成「全部」。
2. **註冊與登入**　按「登入」→「建立帳號」，輸入帳號和密碼。註冊成功後再輸入密碼登入。重複註冊同一帳號時，畫面會提示「此帳號已註冊」。
3. **修改名稱**　開啟「個人資訊」，修改顯示名稱並按「儲存名稱」。下次登入仍使用註冊時的帳號。
4. **收藏餐廳**　登入後，在抽籤結果或「最近抽到」按「加入收藏」。從導覽列的「收藏」或首頁「我的收藏」可查看店家、開啟地圖或取消收藏。
5. **查看統計**　在「個人統計」查看累計抽籤次數、各餐廳被抽中的比例和最近 20 筆紀錄。訪客抽籤不計入個人統計。

## 帳號與本機資料

- 帳號和密碼各限 1 至 30 個 UTF-8 位元組，不能包含空白。常用中文字通常佔 3 個位元組。顯示名稱可使用 1 至 30 個可顯示字元。
- 每台伺服器最多可註冊 100 個帳號。帳號、顯示名稱、收藏和抽籤紀錄保存在專案資料夾的 `.picker.sqlite3`，重新啟動後可再次登入查看。
- 每位組員在自己的電腦啟動網站時，使用各自的本機資料庫。`.gitignore` 已排除會員資料庫、編譯產物與本機套件。

## 程式分工

| 檔案 | 負責的功能 |
| --- | --- |
| `auth.c` | 用 C 陣列、`for` 迴圈和 `strcmp` 查找帳號、拒絕重複註冊、比對密碼驗證值，並處理登入狀態和登出。 |
| `server.py` | 啟動本機網站，使用加鹽的 PBKDF2 產生密碼驗證值，與 C 程式交換資料，並讀寫 SQLite。 |
| `member.py` | 透過 Brython 在瀏覽器執行 Python，處理會員表單、訪客選擇、收藏和統計。 |
| `home.html` | 包含頁面樣式、餐廳資料，以及原有的 JavaScript 篩選邏輯和抽籤動畫。 |
| `requirements.txt` | 指定 Brython 版本。 |

## 更新餐廳資料

如果只想試玩，首頁已包含餐廳資料。維護店家名單時，先編輯 `NCU_Food_Picker_filled.xlsx`，再在專案根目錄執行以下指令。macOS 或 Linux 請將 `python` 換成 `python3`。

```sh
python -m pip install openpyxl
python build_data.py
```

這會產生 `restaurants.json` 和 `food.db`，並更新 `home.html` 裡 `DATA_START` 到 `DATA_END` 之間的資料。重新啟動 `server.py` 並重新整理網頁，就能看到更新後的店家。
