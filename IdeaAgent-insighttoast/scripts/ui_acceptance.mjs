import { mkdir, writeFile, stat } from "node:fs/promises";
import path from "node:path";

const baseUrl = process.env.UI_ACCEPTANCE_URL ?? "http://127.0.0.1:4355";
const password = process.env.UI_ACCEPTANCE_PASSWORD;
const audioPath = process.env.UI_ACCEPTANCE_AUDIO;
const outputDir = process.env.UI_ACCEPTANCE_OUTPUT;
const fixtureTitle = process.env.UI_ACCEPTANCE_FIXTURE_TITLE;
if (!password || !audioPath || !outputDir) throw new Error("UI acceptance environment is incomplete");

await mkdir(outputDir, { recursive: true });

const targets = await fetch("http://127.0.0.1:9222/json/list").then((response) => response.json());
const target = targets.find((item) => item.type === "page");
if (!target?.webSocketDebuggerUrl) throw new Error("Edge debugging target is unavailable");

let nextId = 0;
const pending = new Map();
const browserErrors = [];
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  socket.addEventListener("open", resolve, { once: true });
  socket.addEventListener("error", reject, { once: true });
});
socket.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.id) {
    const waiter = pending.get(message.id);
    if (!waiter) return;
    pending.delete(message.id);
    if (message.error) waiter.reject(new Error(JSON.stringify(message.error)));
    else waiter.resolve(message.result);
    return;
  }
  if (message.method === "Runtime.exceptionThrown") {
    browserErrors.push(message.params.exceptionDetails?.text ?? "Runtime exception");
  }
  if (message.method === "Runtime.consoleAPICalled" && message.params.type === "error") {
    browserErrors.push(message.params.args.map((arg) => arg.value ?? arg.description).join(" "));
  }
  if (message.method === "Log.entryAdded" && message.params.entry.level === "error") {
    browserErrors.push(message.params.entry.text);
  }
  if (message.method === "Network.loadingFailed" && !message.params.canceled) {
    browserErrors.push(`Network failed: ${message.params.errorText}`);
  }
});

function call(method, params = {}) {
  const id = ++nextId;
  socket.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}

async function evaluate(expression) {
  const result = await call("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
    userGesture: true,
  });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text);
  return result.result.value;
}

async function waitFor(expression, timeoutMs = 30000, label = expression) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await evaluate(expression)) return;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for ${label}`);
}

async function setInput(selector, value) {
  const result = await evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    setter.call(element, ${JSON.stringify(value)});
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  if (!result) throw new Error(`Input not found: ${selector}`);
}

async function clickText(text) {
  const clicked = await evaluate(`(() => {
    const element = [...document.querySelectorAll("button, a")]
      .find((item) => item.textContent.trim() === ${JSON.stringify(text)});
    if (!element) return false;
    element.click();
    return true;
  })()`);
  if (!clicked) throw new Error(`Clickable text not found: ${text}`);
}

async function navigate(url) {
  await call("Page.navigate", { url });
  await waitFor("document.readyState === 'complete'", 30000, `navigation to ${url}`);
}

async function screenshot(name) {
  const image = await call("Page.captureScreenshot", { format: "png", fromSurface: true, captureBeyondViewport: false });
  await writeFile(path.join(outputDir, name), Buffer.from(image.data, "base64"));
}

async function jsonFetch(url, options = {}) {
  const expression = `(async () => {
    const response = await fetch(${JSON.stringify(url)}, ${JSON.stringify(options)});
    let body = null;
    try { body = await response.json(); } catch {}
    return { status: response.status, body };
  })()`;
  return evaluate(expression);
}

await call("Page.enable");
await call("Runtime.enable");
await call("Log.enable");
await call("Network.enable");
await call("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

console.log("Opening organizer UI");
await navigate(`${baseUrl}/`);
if (await evaluate("Boolean(document.querySelector('input[type=password]'))")) {
  await setInput("input[type=password]", password);
  await evaluate("document.querySelector('form').requestSubmit(); true");
}
await waitFor("document.body.innerText.includes('上传并处理')", 30000, "organizer workspace");
await screenshot("01-organizer-home.png");

if (fixtureTitle) {
  const selected = await evaluate(`(() => {
    const title = [...document.querySelectorAll('.meeting-list strong')]
      .find((item) => item.textContent.trim() === ${JSON.stringify(fixtureTitle)});
    if (!title) return false;
    title.closest('button').click();
    return true;
  })()`);
  if (!selected) throw new Error(`Fixture meeting not found: ${fixtureTitle}`);
  await waitFor("Boolean(document.querySelector('.insight-card .citation'))", 30000, "fixture insight card");
  await clickText("定位原话");
  await waitFor("Boolean(document.querySelector('.transcript-chunk.is-selected'))", 30000, "selected quote transcript");
  const componentState = await evaluate(`({
    citationText: document.querySelector('.citation')?.textContent,
    selectedTranscript: document.querySelector('.transcript-chunk.is-selected')?.textContent,
    audioTime: document.querySelector('audio')?.currentTime,
  })`);
  if (componentState.citationText !== "1" || !componentState.selectedTranscript || componentState.audioTime < 1.5) {
    throw new Error(`Component state mismatch: ${JSON.stringify(componentState)}`);
  }
  await screenshot("07-card-citation-quote.png");
  await writeFile(path.join(outputDir, "component-result.json"), JSON.stringify(componentState, null, 2));
  console.log(JSON.stringify(componentState));
  socket.close();
  process.exit(0);
}

console.log("Uploading public recording through the browser form");
const documentNode = await call("DOM.getDocument", { depth: -1, pierce: true });
const fileNode = await call("DOM.querySelector", { nodeId: documentNode.root.nodeId, selector: "input[type=file]" });
if (!fileNode.nodeId) throw new Error("Upload input not found");
await call("DOM.setFileInputFiles", { files: [audioPath], nodeId: fileNode.nodeId });
await setInput(".upload-panel input:not([type=file])", "InsightToast 公开录音验收");
await clickText("上传并处理");

await waitFor("document.body.innerText.includes('正在转写并区分说话人')", 30000, "processing status");
await screenshot("02-processing.png");
let meetings = await jsonFetch("/api/organizer/meetings");
const meetingId = meetings.body[0].id;
console.log(`Processing meeting ${meetingId}`);
const deadline = Date.now() + 20 * 60 * 1000;
let meeting;
while (Date.now() < deadline) {
  const response = await jsonFetch(`/api/organizer/meetings/${meetingId}`);
  meeting = response.body;
  console.log(`${new Date().toISOString()} ${meeting.status}: ${meeting.message}`);
  if (meeting.status !== "processing") break;
  await new Promise((resolve) => setTimeout(resolve, 10000));
}
if (!meeting || meeting.status === "processing") throw new Error("Meeting processing timed out");
if (meeting.status === "error") throw new Error(meeting.message);

await waitFor("document.body.innerText.includes('发布简报')", 30000, "draft review UI");
await screenshot("03-organizer-draft.png");
console.log("Publishing report through the browser UI");
await clickText("发布简报");
await waitFor("document.body.innerText.includes('生成访问码')", 30000, "published grants UI");

await setInput("input[placeholder='参会者姓名']", "验收参会者");
await clickText("生成访问码");
await waitFor("Boolean(document.querySelector('.access-code code'))", 30000, "new access code");
const accessCode = await evaluate("document.querySelector('.access-code code').textContent.trim()");
await screenshot("04-organizer-published.png");

console.log("Opening participant UI with the issued access code");
await navigate(`${baseUrl}/participant`);
await waitFor("Boolean(document.querySelector('input'))", 30000, "participant access form");
await setInput("input", accessCode);
await evaluate("document.querySelector('form').requestSubmit(); true");
await waitFor("document.body.innerText.includes('已发布会后简报')", 30000, "participant report");
await screenshot("05-participant-report.png");

const downloadDir = path.join(outputDir, "downloads");
await mkdir(downloadDir, { recursive: true });
await call("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir, eventsEnabled: true });
await clickText("下载 Markdown");
const downloaded = path.join(downloadDir, "meeting-report.md");
await waitFor(`true`, 1000, "download click");
for (let attempt = 0; attempt < 40; attempt += 1) {
  try {
    if ((await stat(downloaded)).size > 0) break;
  } catch {}
  await new Promise((resolve) => setTimeout(resolve, 250));
  if (attempt === 39) throw new Error("Markdown download did not complete");
}

console.log("Revoking the participant through the organizer UI");
await navigate(`${baseUrl}/`);
await waitFor("document.body.innerText.includes('撤权')", 30000, "organizer grant list");
await clickText("撤权");
await waitFor("document.body.innerText.includes('已撤权')", 30000, "revoked grant state");
await navigate(`${baseUrl}/participant`);
await waitFor("document.body.innerText.includes('该访问授权已撤销')", 30000, "revoked participant denial");
const denied = await jsonFetch(`/api/participant/meetings/${meetingId}/report.md`);
if (denied.status !== 403) throw new Error(`Revoked direct download returned ${denied.status}`);
await screenshot("06-participant-revoked.png");

const uniqueErrors = [...new Set(browserErrors.filter(Boolean))];
const expectedDenials = uniqueErrors.filter((entry) => /status of (401|403)/.test(entry));
const unexpectedErrors = uniqueErrors.filter((entry) => !expectedDenials.includes(entry));
await writeFile(
  path.join(outputDir, "result.json"),
  JSON.stringify({
    meetingId,
    accessCodeIssued: Boolean(accessCode),
    directDownloadAfterRevoke: denied.status,
    expectedDenials,
    browserErrors: unexpectedErrors,
  }, null, 2),
);
if (unexpectedErrors.length) throw new Error(`Browser errors: ${unexpectedErrors.join(" | ")}`);

console.log(JSON.stringify({ meetingId, screenshots: 6, directDownloadAfterRevoke: denied.status }));
socket.close();
