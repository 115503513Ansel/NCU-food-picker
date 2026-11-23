const http = require("node:http");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { createInterface } = require("node:readline");
const { readFile } = require("node:fs/promises");
const path = require("node:path");

const port = Number(process.env.PORT || 8080);
const host = "127.0.0.1";
const executable = process.platform === "win32" ? "auth-aligned.exe" : "auth";
const worker = spawn(path.join(__dirname, executable), { stdio: ["pipe", "pipe", "inherit"] });
const pending = [];
const replies = createInterface({ input: worker.stdout });
let failure;

function stopWorker(error) {
  failure = error;
  for (const request of pending.splice(0)) request.reject(error);
}

worker.on("error", stopWorker);
worker.stdin.on("error", stopWorker);
worker.on("exit", () => stopWorker(new Error("C authentication process closed")));
replies.on("line", result => pending.shift()?.resolve(result));

function askC(action, account, password, token) {
  if (failure) return Promise.reject(failure);
  return new Promise((resolve, reject) => {
    pending.push({ resolve, reject });
    worker.stdin.write([action, account, password, token, ""].join("\n"));
  });
}

function json(response, status, result) {
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(JSON.stringify({ result }));
}

async function readForm(request) {
  let size = 0;
  const chunks = [];
  for await (const chunk of request) {
    size += chunk.length;
    if (size > 4096) throw new Error("Request too large");
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

// 限制送進 C 的單行資料長度，並阻止插入額外的指令行。
function validField(value) {
  return typeof value === "string" && !/[\r\n\0]/.test(value) &&
    Buffer.byteLength(value, "utf8") < 100;
}

const server = http.createServer(async (request, response) => {
  const url = request.url.split("?")[0];
  if (request.method === "GET" && ["/", "/home.html", "/auth.js"].includes(url)) {
    try {
      const file = url === "/auth.js" ? "auth.js" : "home.html";
      const type = file === "auth.js" ? "text/javascript" : "text/html";
      const contents = await readFile(path.join(__dirname, file));
      response.writeHead(200, { "Content-Type": type + "; charset=utf-8" });
      response.end(contents);
    } catch {
      response.writeHead(404);
      response.end();
    }
    return;
  }

  if (url !== "/api/auth") {
    json(response, 404, "not-found");
    return;
  }

  let cookie = /(?:^|;\s*)ncu_session=([a-f0-9]{64})(?=;|$)/.exec(request.headers.cookie || "")?.[1] || "";
  if (request.method === "GET") {
    try {
      json(response, 200, await askC("status", "", "", cookie));
    } catch {
      json(response, 503, "unavailable");
    }
    return;
  }
  if (request.method !== "POST" ||
      request.headers["content-type"] !== "application/json" ||
      (request.headers.origin && request.headers.origin !== "http://" + host + ":" + port)) {
    json(response, 403, "invalid");
    return;
  }

  let form;
  try {
    form = await readForm(request);
  } catch {
    json(response, 400, "invalid");
    return;
  }
  const { action, account = "", password = "" } = form || {};
  if (!["register", "login", "logout"].includes(action) ||
      !validField(account) || !validField(password)) {
    json(response, 400, "invalid");
    return;
  }

  try {
    if (action === "login") cookie = randomBytes(32).toString("hex");
    const result = await askC(action, account, password, cookie);
    const attributes = "; HttpOnly; SameSite=Strict; Path=/";
    if (action === "login" && result === "signed-in") {
      response.setHeader("Set-Cookie", "ncu_session=" + cookie + attributes);
    }
    if (action === "logout") {
      response.setHeader("Set-Cookie", "ncu_session=" + attributes + "; Max-Age=0");
    }
    json(response, 200, result);
  } catch {
    json(response, 503, "unavailable");
  }
});

worker.once("spawn", () => {
  server.listen(port, host, () => console.log("http://" + host + ":" + port + "/"));
});
worker.once("error", () => {
  console.error("Could not start " + executable + ". Compile auth.c first.");
  process.exitCode = 1;
});
