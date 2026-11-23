(() => {
  const button = document.querySelector("#auth-toggle");
  const dialog = document.querySelector("#auth-dialog");
  const form = dialog.querySelector("form");
  const message = dialog.querySelector("[role=status]");
  const submit = form.querySelector("[type=submit]");
  const switchMode = dialog.querySelector("#auth-switch");
  const close = dialog.querySelector("#auth-close");
  let registering = false;
  let signedIn = false;

  function setSignedIn(value) {
    signedIn = value;
    button.textContent = value ? "登出" : "登入";
  }

  function setMode(register) {
    registering = register;
    dialog.querySelector("h2").textContent = register ? "註冊帳號" : "登入";
    submit.textContent = register ? "註冊" : "登入";
    switchMode.textContent = register ? "返回登入" : "建立帳號";
    form.elements.password.autocomplete = register ? "new-password" : "current-password";
    form.elements.password.value = "";
    message.textContent = "";
  }

  async function askServer(data) {
    const options = data ? {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data)
    } : { cache: "no-store" };
    const response = await fetch("/api/auth", options);
    if (!response.ok) throw new Error("Account service unavailable");
    return (await response.json()).result;
  }

  function showError() {
    message.textContent = "無法連線到 C 帳號服務。請啟動 auth-server.js，再開啟 http://127.0.0.1:8080/。";
  }

  let online = false;
  button.disabled = true;
  askServer().then(result => {
    setSignedIn(result === "signed-in");
    online = true;
  }).catch(() => {}).finally(() => { button.disabled = false; });

  button.addEventListener("click", async () => {
    form.reset();
    setMode(false);
    if (signedIn) {
      button.disabled = true;
      try {
        await askServer({ action: "logout" });
        setSignedIn(false);
        message.textContent = "已登出。";
      } catch {
        showError();
      } finally {
        button.disabled = false;
      }
    } else if (!online) {
      showError();
    }
    dialog.showModal();
  });

  switchMode.addEventListener("click", () => setMode(!registering));
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", event => {
    if (submit.disabled) event.preventDefault();
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;

    submit.disabled = switchMode.disabled = close.disabled = true;
    try {
      const result = await askServer({
        action: registering ? "register" : "login",
        account: form.elements.account.value.trim(),
        password: form.elements.password.value
      });
      online = true;
      if (result === "registered") {
        setMode(false);
        message.textContent = "註冊成功！請輸入密碼登入。";
        form.elements.password.focus();
      } else if (result === "signed-in") {
        setSignedIn(true);
        form.reset();
        dialog.close();
      } else {
        const messages = {
          duplicate: "此帳號已註冊。",
          full: "註冊名額已滿。",
          wrong: "帳號或密碼錯誤。",
          invalid: "帳號和密碼請勿包含空白，且各限 30 個 UTF-8 位元組。"
        };
        message.textContent = messages[result] || "帳號服務暫時無法使用。";
      }
    } catch {
      showError();
    } finally {
      submit.disabled = switchMode.disabled = close.disabled = false;
    }
  });
})();
