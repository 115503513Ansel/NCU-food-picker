"""在瀏覽器中用 Brython 處理會員功能，沿用首頁的轉盤和結果卡。"""
import json
from browser import document as doc, html, window, aio

menu = doc["menu"]
auth = doc["auth-dialog"]
form = auth.select_one("form")
notice = auth.select_one("[role=status]")
submit = form.select_one("[type=submit]")
toggle = doc["auth-toggle"]
panel = html.DIALOG(id="member-panel", **{"aria-labelledby": "member-title"})
doc <= panel
doc.head <= html.STYLE("""
#member-panel, #auth-dialog {width:min(440px,92vw);max-height:86vh;padding:24px;
  border-radius:24px;border:1px solid var(--line);background:var(--card);color:var(--text)}
dialog::backdrop {background:rgba(0,0,0,.36)}
dialog input {font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:12px;
  background:var(--bg);color:var(--text);width:100%;min-width:0}
#member-panel h2,#auth-dialog h2 {font-size:25px;margin:0}
#member-panel h3 {margin:22px 0 8px;font-size:17px}
#member-panel p {color:var(--sub);line-height:1.5;overflow-wrap:anywhere}
#member-panel .row {display:flex;align-items:center;justify-content:space-between;gap:12px}
#member-panel .entry {padding:12px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
#member-panel .lk {margin:0;flex-shrink:0}
#member-panel .choice {display:flex;gap:10px;flex-wrap:wrap;margin-top:20px}
#member-panel .alt {background:var(--soft);color:var(--text)}
#member-panel .bar-fill {background:var(--o);height:6px;border-radius:5px;margin-top:6px}
#member-panel small {color:var(--sub)}
#member-panel [role=status] {margin-top:10px}
#member-panel label {display:block;margin-bottom:8px}
#member-panel form .btn {margin-top:14px}
#card #save-spot {display:block;margin:12px auto 4px}
""")
state = {}
places = {}
registering = False
pending = None
guest_turn = False
manual_meal = False
spinning = False
current = ""
recent_guests = []


async def request(action="status", **fields):
    if action in ("draw", "save", "remove", "rename"):
        fields["owner"] = state.get("account", "")
    response = await aio.post("/api/auth", data=json.dumps(dict(action=action, **fields)),
                              headers={"Content-Type": "application/json"})
    if response.status == 409:
        set_state(await request())
        panel.close()
        raise ConnectionError("登入帳號已變更，請重新操作。")
    if response.status != 200:
        raise ConnectionError("服務暫時無法使用，請再試一次。")
    return json.loads(response.data)


def action_button(label, callback, style="btn sm"):
    b = html.BUTTON(label, type="button", Class=style)
    b.bind("click", lambda ev: callback())
    return b


def open_panel(title):
    menu.classList.remove("open")
    panel.clear()
    header = html.DIV(Class="row")
    header <= html.H2(title, id="member-title")
    header <= action_button("關閉", panel.close, "lk")
    panel <= header
    if not panel.open:
        panel.showModal()
    panel.scrollTop = 0


def report_error(text):
    if auth.open:
        notice.text = text
    elif panel.open:
        panel <= html.P(text)
    else:
        doc["msg"].text = text


def start(task):
    async def attempt():
        try:
            await task
        except ConnectionError as error:
            report_error(str(error))
    aio.run(attempt())


def signed_in():
    return bool(state.get("account"))


def set_state(data):
    global state
    state = data
    toggle.text = "登出" if signed_in() else "登入"
    render_recent()
    update_save()


def login_mode(register):
    global registering
    registering = register
    doc["auth-title"].text = "註冊帳號" if register else "登入"
    submit.text = "註冊" if register else "登入"
    doc["auth-switch"].text = "返回登入" if register else "建立帳號"
    doc["auth-password"].value = ""
    doc["auth-password"].autocomplete = "new-password" if register else "current-password"
    notice.text = ""


def login(after=None, note=""):
    global pending
    pending = after
    panel.close()
    menu.classList.remove("open")
    form.reset()
    login_mode(False)
    notice.text = note
    auth.showModal()


async def authenticate():
    submit.disabled = True
    try:
        data = await request("register" if registering else "login",
                             account=doc["auth-account"].value,
                             password=doc["auth-password"].value)
        result = data["result"]
        if result == "registered":
            login_mode(False)
            notice.text = "註冊成功！請輸入密碼登入。"
            doc["auth-password"].focus()
        elif result == "signed-in":
            set_state(data)
            form.reset()
            auth.close()
            if pending:
                pending()
        else:
            notice.text = {"duplicate": "此帳號已註冊。", "wrong": "帳號或密碼錯誤。",
                           "full": "註冊名額已滿。"}.get(result, "帳號和密碼限 1 到 30 個位元組，請勿包含空白。")
    finally:
        submit.disabled = False


def submit_login(ev):
    ev.preventDefault()
    if not submit.disabled:
        start(authenticate())


async def logout():
    recent_guests.clear()
    set_state(await request("logout"))
    login(note="已登出。")


def profile():
    open_panel("個人資訊")
    panel <= html.P("登入帳號　" + state["account"])
    box = html.FORM()
    box <= html.LABEL("顯示名稱", For="display-name")
    field = html.INPUT(id="display-name", maxlength="30", required=True)
    field.value = state["name"]
    box <= field
    box <= html.BUTTON("儲存名稱", type="submit", Class="btn sm")
    status = html.DIV(role="status")
    box <= status
    panel <= box

    async def rename():
        data = await request("rename", name=field.value)
        if data["result"] == "bad-name":
            status.text = "請輸入 1 到 30 個可顯示的字元。"
        elif data["result"] == "signed-out":
            login(profile)
        else:
            set_state(data)
            field.value = data["name"]
            status.text = "名稱已儲存。"

    def save(ev):
        ev.preventDefault()
        start(rename())
    box.bind("submit", save)


def favorite_label(name):
    return "♥ 取消收藏" if name in state.get("saved", []) else "♡ 加入收藏"


async def change_saved(name, refresh=False):
    if not signed_in():
        login(lambda: start(change_saved(name, refresh)), "登入後就能收藏餐廳。")
        return
    action = "remove" if name in state["saved"] else "save"
    data = await request(action, restaurant=name)
    set_state(data)
    if not signed_in():
        login()
    elif refresh and panel.open:
        favorites()


def favorites():
    open_panel("我的收藏")
    if not state["saved"]:
        panel <= html.P("還沒有收藏。抽到喜歡的餐廳時，按「加入收藏」即可。")
    for name in state["saved"]:
        spot = places.get(name, {})
        row = html.DIV(Class="row entry")
        info = html.DIV()
        info <= html.B(spot.get("emoji", "") + " " + name)
        if spot.get("gmap"):
            info <= html.BR()
            info <= html.A("地圖導航", href=spot["gmap"], target="_blank", rel="noopener", Class="lk")
        row <= info
        row <= action_button("取消收藏", lambda n=name: start(change_saved(n, True)), "lk")
        panel <= row


def stats():
    open_panel("個人統計")
    counts = state["counts"]
    total = sum(counts.values())
    panel <= html.P(f'{state["name"]} · 抽籤 {total} 次 · 收藏 {len(state["saved"])} 間')
    if not total:
        panel <= html.P("登入後完成第一次抽籤，就會在這裡看到紀錄。")
        return
    panel <= html.H3("抽到的餐廳")
    for name, count in counts.items():
        line = html.DIV(Class="entry")
        line <= html.DIV(f"{name}　{count} 次")
        line <= html.DIV(Class="bar-fill", style={"width": f"{count / total * 100}%"})
        panel <= line
    panel <= html.H3("最近 20 筆抽籤紀錄")
    for name, stamp in state["history"]:
        row = html.DIV(Class="entry")
        row <= html.B(name)
        row <= html.BR()
        row <= html.SMALL(stamp)
        panel <= row


def protected(view):
    if signed_in():
        view()
    else:
        login(view, "請先登入以查看個人資料。")


def render_recent():
    box = doc["recent"]
    box.clear()
    records = [row[0] for row in state.get("history", [])] if signed_in() else recent_guests
    if not records:
        box <= html.SPAN("完成抽籤後，最近的結果會顯示在這裡。")
    for name in list(dict.fromkeys(records))[:3]:
        spot = places.get(name)
        if not spot:
            continue
        item = html.DIV(Class="r")
        item <= html.DIV(spot["emoji"], Class="ph")
        info = html.DIV(Class="in")
        info <= html.B(name)
        info <= html.BR()
        info <= html.SMALL(f'＄{spot["min"]} – ＄{spot["max"]}' if spot["max"] else spot["type"])
        info <= action_button(favorite_label(name), lambda n=name: start(change_saved(n)), "lk")
        info <= action_button("📍 導航", lambda s=spot: navigate(s), "lk")
        item <= info
        box <= item


def navigate(spot):
    options = [{"label": "Google 地圖", "href": spot["gmap"]},
               {"label": "Apple 地圖", "href": spot["amap"]}]
    window.openSheet("選擇導航程式", window.JSON.parse(json.dumps(options)))


def update_save():
    save_button.text = favorite_label(current)


def ask_guest():
    open_panel("要先登入嗎？")
    panel <= html.P("登入可儲存抽籤紀錄和收藏。直接抽籤則以訪客身分進行。")
    actions = html.DIV(Class="choice")
    actions <= action_button("登入帳號", lambda: login(begin_draw), "btn")
    actions <= action_button("直接抽籤", begin_draw, "btn alt")
    panel <= actions


def choose_meal(ev):
    global manual_meal
    manual_meal = True


def begin_draw():
    global spinning, guest_turn
    panel.close()
    if spinning or doc.body.classList.contains("busy"):
        return
    window.nudge()
    selected = doc.select_one(".seg .on").text
    now = window.Date.new()
    minute = now.getHours() * 60 + now.getMinutes()
    if manual_meal:
        minute = {"早餐": 480, "午餐": 720, "晚餐": 1080}[selected]
    category = doc["type"].value
    budget = int(doc["budget"].value)
    for spot in places.values():
        if category != "全部" and spot["type"] != category:
            continue
        if spot["min"] <= budget and window.isOpen(window.JSON.parse(json.dumps(spot)), minute):
            break
    else:
        doc["msg"].text = "目前沒有符合條件、且營業中的餐廳，請放寬預算或類型"
        return
    doc["msg"].text = ""
    spinning = True
    guest_turn = not signed_in()
    doc.select_one(".wrap").inert = True
    window.swing()


def draw_click(ev):
    ev.preventDefault()
    menu.classList.remove("open")
    if signed_in():
        begin_draw()
    else:
        ask_guest()


def before_drag(ev):
    if ev.target.classList.contains("hd") and not signed_in():
        ev.preventDefault()
        ev.stopImmediatePropagation()
        ask_guest()


async def record_draw(name):
    data = await request("draw", restaurant=name)
    set_state(data)


def result_changed(records, observer):
    global current, spinning, guest_turn
    if not doc["card"].classList.contains("show"):
        return
    doc.select_one(".wrap").inert = False
    spinning = False
    current = doc["cName"].text
    update_save()
    if signed_in() and not guest_turn:
        start(record_draw(current))
    else:
        recent_guests.insert(0, current)
        render_recent()
    guest_turn = False


def bind_tile(tile, handler):
    tile.setAttribute("role", "button")
    tile.tabIndex = 0
    tile.bind("click", handler)
    def on_key(ev):
        if ev.key in ("Enter", " "):
            handler(ev)
    tile.bind("keydown", on_key)


def visit(view, ev):
    ev.preventDefault()
    menu.classList.remove("open")
    protected(view)


save_button = action_button("♡ 加入收藏", lambda: start(change_saved(current)), "lk")
save_button.id = "save-spot"
doc["card"].insertBefore(save_button, doc.select_one("#card .acts"))
observer = window.MutationObserver.new(result_changed)
observer.observe(doc["card"], {"attributes": True, "attributeFilter": ["class"]})
nav = menu.select("a")
tiles = doc.select(".tiles .tile")
nav[1].bind("click", draw_click)
nav[2].bind("click", lambda ev: visit(favorites, ev))
nav[3].bind("click", lambda ev: visit(profile, ev))
doc["go"].onclick = draw_click
doc["f1"].onclick = None
bind_tile(tiles[0], draw_click)
bind_tile(tiles[1], lambda ev: visit(favorites, ev))
bind_tile(tiles[2], lambda ev: visit(stats, ev))
for option in doc.select(".seg button"):
    option.bind("click", choose_meal)
doc["spin"].addEventListener("pointerdown", before_drag, True)
toggle.bind("click", lambda ev: start(logout()) if signed_in() else login())
doc["auth-close"].bind("click", lambda ev: auth.close())
doc["auth-switch"].bind("click", lambda ev: login_mode(not registering))
form.bind("submit", submit_login)


async def initialize():
    response = await aio.get("/api/restaurants")
    for spot in json.loads(response.data):
        places[spot["name"]] = spot
    set_state(await request())
    doc.body.setAttribute("data-ready", "yes")


async def refresh():
    data = await request()
    if data.get("account") != state.get("account"):
        panel.close()
        auth.close()
    set_state(data)


def on_visibility(ev):
    if not doc.hidden and not spinning and not doc.body.classList.contains("busy"):
        start(refresh())


doc.bind("visibilitychange", on_visibility)
start(initialize())
