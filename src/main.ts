import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { LANGUAGES, detectLanguage, setLanguage, t, type Key } from "./i18n";
import { Monster } from "./monster";
import "./styles.css";

const AI_NAMES: Record<string, string> = { claude_code: "Claude Code", codex: "Codex", claude_desktop: "Claude Desktop", cursor: "Cursor", antigravity: "Antigravity" };

type Config = { watch: string; outbox: string; obsidian_inbox: string; lang: string; model: string; summarize: boolean; clean_days: number };
type Item = { input: string; kind: string; name: string };
type Result = {
  title: string;
  pack_dir: string;
  overview: string;
  content: string;
  problem: string;
  detail: string;
  reused: boolean;
  full_tokens: number;
  entry_tokens: number;
};
type Component = { id: string; installed: boolean; required: boolean; supported: boolean; size_gb: number; disk_ok: boolean };
type ModelOption = { name: string; size_gb: number; fit: "good" | "tight"; disk_ok: boolean };
type Environment = {
  hardware: { chip: string; memory_gb: number; free_disk_gb: number };
  components: Component[];
  models: { recommended: string; options: ModelOption[] };
  installed_models: string[];
  ready: boolean;
};
type AiTools = {
  tools: { id: string; found: boolean; connected: boolean; needs_restart?: boolean }[];
  claude_code: string;
  codex: string;
  json: string;
  stable_path: boolean;
};
type Step = { name: string; command: string; args: Record<string, string> };
type Progress = { message: string; percent: number | null };
type Job = { item: Item; row: HTMLLIElement };

const app = document.querySelector<HTMLDivElement>("#app")!;
// 瀏覽器預覽時沒有這些欄位，先給安全的預設值
let config: Config = { watch: "", outbox: "", obsidian_inbox: "", lang: "", model: "", summarize: true, clean_days: 30 };
let environment: Environment | null = null;
let onProgress: ((progress: Progress) => void) | null = null;
const queue: Job[] = [];
let running = false;
let installing = false;

/** 建立元素。文字一律走 textContent，檔名和網頁標題不會被當成 HTML。 */
function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Partial<HTMLElementTagNameMap[K]> = {},
  ...children: (Node | string)[]
): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function button(label: string, onclick: () => unknown, className = "ghost"): HTMLButtonElement {
  return el("button", { type: "button", textContent: label, className, onclick: () => void onclick() });
}

const monster = new Monster();
const list = el("ul", { className: "jobs" });
const listBar = el("div", { className: "list-bar", hidden: true });
let offered: HTMLLIElement | null = null; // 提示框正在問的是哪一列
const notice = el("div", { className: "notice", hidden: true });
notice.setAttribute("role", "status");

/** 只清畫面上的清單，轉好的檔案都還在。正在處理的那一列不動。 */
function removeRow(row: HTMLLIElement) {
  const waiting = queue.findIndex((job) => job.row === row);
  if (waiting >= 0) queue.splice(waiting, 1);
  row.remove();
  if (offered === row) {
    offered = null;
    notice.hidden = true;
  }
  listBar.hidden = list.children.length === 0;
}

function renderMain() {
  listBar.replaceChildren(
    withTip(t("clearListTip"), button(t("clearList"), () => [...list.querySelectorAll<HTMLLIElement>(".job:not(.busy)")].forEach(removeRow), "text")),
  );
  const url = el("input", { type: "text", placeholder: t("urlPlaceholder"), spellcheck: false });
  url.setAttribute("aria-label", t("urlPlaceholder"));
  const form = el("form", { className: "url-row" }, url, el("button", { type: "submit", className: "ghost", textContent: t("add") }));
  form.onsubmit = (event) => {
    event.preventDefault();
    const values = url.value.split(/\s+/).filter(Boolean);
    if (values.length === 0) return;
    if (!values.every((value) => /^https?:\/\//i.test(value))) return showNotice(t("badUrl"));
    url.value = "";
    void addInputs(values);
  };
  const mouth = button("", chooseFiles, "mouth-button");
  mouth.setAttribute("aria-label", t("chooseFiles"));
  monster.node.querySelector(".mouth-button")?.remove();
  monster.node.append(mouth);
  monster.say(t("mouth"), t("mouthHint"));
  const drop = el("section", { className: "drop" }, monster.node, el("p", { textContent: t("dropHint") }), form);
  app.replaceChildren(
    el(
      "main",
      { className: "shell" },
      el(
        "header",
        {},
        el("div", { className: "brand" }, el("strong", { textContent: "DietDrop" }), el("span", { textContent: t("tagline") })),
        el("nav", {}, button(t("connect"), openConnect, "text"), button(t("settings"), openSettings, "text")),
      ),
      drop,
      notice,
      listBar,
      list,
    ),
  );
}

function showNotice(text: string, ...actions: HTMLButtonElement[]) {
  offered = null;
  notice.replaceChildren(el("p", { textContent: text }), ...(actions.length ? [el("div", { className: "actions" }, ...actions)] : []));
  notice.classList.remove("warn");
  notice.hidden = false;
}

async function chooseFiles() {
  try {
    const paths = await invoke<string[]>("choose_paths", { folder: false, initial: "" });
    if (paths.length) await addInputs(paths);
  } catch (error) {
    showNotice(String(error));
  }
}

async function addInputs(inputs: string[]) {
  if (!environment?.ready) {
    showNotice(t("needSetup"), button(t("install"), openSetup, "primary"));
    return;
  }
  notice.hidden = true;
  try {
    const { items, skipped } = await invoke<{ items: Item[]; skipped: number }>("expand_inputs", { inputs });
    if (skipped) showNotice(t("skipped", { count: skipped }));
    const images = items.filter((item) => item.kind === "image");
    enqueue(items.filter((item) => item.kind !== "image"));
    if (images.length) warnAboutImages(images);
  } catch (error) {
    showNotice(String(error));
  }
}

function warnAboutImages(images: Item[]) {
  showNotice(
    t("imageBody", { count: images.length }),
    button(t("imageSkip"), () => (notice.hidden = true), "primary"),
    button(t("imageConvert"), () => {
      notice.hidden = true;
      enqueue(images);
    }),
  );
  notice.classList.add("warn");
  notice.prepend(el("strong", { textContent: t("imageTitle") }));
}

function enqueue(items: Item[]) {
  for (const item of items) {
    const row = el("li", { className: "job" });
    drawRow(row, item.name, t("waiting"), "");
    list.prepend(row);
    listBar.hidden = false;
    queue.push({ item, row });
  }
  void runQueue();
}

// 一次只跑一個：轉錄和本機模型都很吃記憶體，同時跑會讓整台電腦卡住
async function runQueue() {
  if (running) return;
  running = true;
  let job: Job | undefined;
  while ((job = queue.shift())) {
    const { item, row } = job;
    drawRow(row, item.name, t("working"), "busy");
    monster.eat(item.kind, item.name);
    monster.progress(t("munch"));
    onProgress = ({ message, percent }) => {
      const suffix = percent === null ? "" : ` ${Math.round(percent)}%`;
      drawRow(row, item.name, message + suffix, "busy");
      monster.progress(t("munch") + suffix);
    };
    try {
      finishRow(row, await invoke<Result>("process_input", { input: item.input }));
    } catch (error) {
      drawRow(row, item.name, explain(error), "bad");
      monster.set("sad");
    }
    onProgress = null;
  }
  running = false;
}

function drawRow(row: HTMLLIElement, title: string, status: string, state: string, ...actions: HTMLButtonElement[]) {
  row.className = `job ${state}`;
  const remove = withTip(t("removeTip"), button("✕", () => removeRow(row), "text remove"));
  remove.setAttribute("aria-label", t("remove"));
  row.replaceChildren(
    el("div", { className: "job-text" }, el("strong", { textContent: title, title }), el("span", { textContent: status })),
    el("div", { className: "actions" }, ...actions, ...(state === "busy" ? [] : [remove])),
  );
}

function finishRow(row: HTMLLIElement, result: Result) {
  const open = button(t("open"), () => openPath(result.pack_dir));
  if (result.problem) {
    drawRow(row, result.title, t(`problem_${result.problem}` as Key), "bad", open);
    row.title = result.detail;
    monster.set("sad");
    return;
  }
  const format = (value: number) => value.toLocaleString();
  // 短內容沒有省到，就不要顯示省 token 的數字
  const worthwhile = result.full_tokens > result.entry_tokens * 1.5;
  const status = result.reused
    ? t("reused")
    : worthwhile
      ? t("saved", { full: format(result.full_tokens), entry: format(result.entry_tokens) })
      : t("done");
  monster.say(t("mouthMore"), t("mouthMoreHint"));
  monster.done(
    worthwhile ? t("savedShort", { percent: Math.round((1 - result.entry_tokens / result.full_tokens) * 100) }) : "",
    `${format(result.full_tokens)} → ${format(result.entry_tokens)}`,
  );
  const ask = withTip(t("tipAsk"), button(t("askAi"), () => offerAi(result, row), "primary"));
  const copy = withTip(t("copyHint", { tokens: format(result.full_tokens) }), button(t("copy"), async () => {
    await navigator.clipboard.writeText(copyText(result));
    copy.textContent = t("copied");
    window.setTimeout(() => (copy.textContent = t("copy")), 1500);
  }));
  drawRow(row, result.title, status, "ok", ask, copy, withTip(t("tipOpen"), open));
  if (queue.length === 0 && !notice.classList.contains("warn")) void offerAi(result, row);
}

/** 滑鼠移上去就顯示說明；鍵盤切到按鈕時也會出現。 */
function withTip(text: string, target: HTMLButtonElement): HTMLButtonElement {
  target.dataset.tip = text;
  target.setAttribute("aria-description", text);
  return target;
}

const packName = (result: Result) => result.pack_dir.split("/").pop() ?? result.title;

/** 給沒有連接的 AI：完整的 Markdown 連同說明一起複製，讓使用者自己貼。 */
function copyText(result: Result): string {
  const text = result.content.replaceAll("</dietdrop>", "");
  return `${t("copyIntro", { name: packName(result) })}\n\n<dietdrop>\n${text}\n</dietdrop>`;
}

/** 轉好之後的下一步：列出已連接的 AI，按一下就打開它，只帶檔名，內容由它透過 MCP 自己讀，最省 token。 */
async function offerAi(result: Result, row: HTMLLIElement, message = "") {
  const tools = await invoke<AiTools>("ai_tools").then((info) => info.tools.filter((tool) => tool.connected && tool.found), () => []);
  if (!row.isConnected) return; // 等待時已經被清掉
  if (!tools.length) {
    showNotice(t("askNone"), button(t("connect"), openConnect, "primary"));
    offered = row;
    return;
  }
  const choices = tools.map(({ id, needs_restart }) =>
    withTip(t("tipOpenAi", { name: AI_NAMES[id] }), button(AI_NAMES[id], async () => {
      if (needs_restart) return void offerAi(result, row, t("needsRestart", { name: AI_NAMES[id] }));
      const prompt = t("askPrompt", { name: packName(result) });
      await navigator.clipboard.writeText(prompt); // 萬一沒填進去，還能自己貼
      const { opened } = await invoke<{ opened: boolean }>("ask_ai", { target: id, prompt }).catch(() => ({ opened: false }));
      hint.textContent = t(opened ? "askOpened" : "askPaste", { name: AI_NAMES[id] });
    }, "primary")),
  );
  showNotice(t("askWhich", { name: result.title }), ...choices);
  offered = row;
  const hint = el("p", { className: "hint", textContent: message || t("askHint") });
  notice.append(hint);
}

/** 把常見錯誤換成看得懂、知道下一步的話。 */
function explain(error: unknown): string {
  const text = String(error);
  if (text.includes("NO_FILE_ACCESS") || /Operation not permitted/i.test(text)) return t("noAccess");
  if (/resolve host|failed to connect|couldn.t connect|dns error|network is unreachable|client error \(Connect\)|timed out/i.test(text)) return t("offline");
  return text;
}

async function openPath(path: string) {
  try {
    await invoke("open_path", { path });
  } catch (error) {
    showNotice(String(error));
  }
}

// ---- 對話框 ----

function dialog(title: string, ...children: (Node | string)[]): HTMLDialogElement {
  document.querySelectorAll("dialog").forEach((old) => old.remove());
  const box = el("dialog", {});
  const heading = el("h2", { textContent: title, id: "dialog-title" });
  box.setAttribute("aria-labelledby", heading.id);
  box.append(el("div", { className: "dialog-head" }, heading, button(t("close"), () => box.close(), "text")), ...children);
  box.addEventListener("cancel", (event) => installing && event.preventDefault());
  box.addEventListener("close", () => box.remove());
  document.body.append(box);
  box.showModal();
  return box;
}

async function openConnect() {
  let info: AiTools;
  try {
    info = await invoke<AiTools>("ai_tools");
  } catch (error) {
    if (String(error).includes("PYTHON_MISSING")) return openSetup();
    return showNotice(String(error));
  }
  const rows = info.tools
    .filter((tool) => tool.found)
    .map((tool) => {
      const name = AI_NAMES[tool.id];
      const note = el("span", { textContent: !tool.connected ? "" : t(tool.needs_restart ? "needsRestart" : "connectedHint", { name }) });
      if (tool.needs_restart) note.className = "bad-text";
      const locked = () => el("span", { className: "badge", textContent: `✓ ${t("connected")}` });
      const row = el("div", { className: "option" }, el("div", {}, el("strong", { textContent: name }), note));
      const act = button(t("connectNow"), async () => {
        act.disabled = true;
        note.textContent = t("working");
        try {
          await invoke("connect_ai", { target: tool.id });
          note.textContent = t("connectDone", { name });
          act.replaceWith(locked());
        } catch (error) {
          note.textContent = String(error).includes("MOVE_APP_FIRST") ? t("moveApp") : String(error);
          act.disabled = false;
        }
      }, "primary");
      act.disabled = !info.stable_path;
      row.append(tool.connected ? locked() : act);
      return row;
    });

  const block = (name: string, hint: string, code: string) => {
    const copy = button(t("copyCode"), async () => {
      await navigator.clipboard.writeText(code);
      copy.textContent = t("copied");
    });
    return el(
      "section",
      { className: "connect" },
      el("div", { className: "row" }, el("div", {}, el("strong", { textContent: name }), el("span", { textContent: hint })), copy),
      el("pre", { textContent: code }),
    );
  };
  const otherCopy = button(t("copyCode"), async () => {
    await navigator.clipboard.writeText(info.json);
    otherCopy.textContent = t("copied");
  });
  otherCopy.disabled = !info.stable_path;
  const other = el(
    "div",
    { className: "option" },
    el("div", {}, el("strong", { textContent: t("otherAi") }), el("span", { textContent: t("otherAiHint") })),
    otherCopy,
  );
  const tryCopy = button(t("copyCode"), async () => {
    await navigator.clipboard.writeText(t("connectTry"));
    tryCopy.textContent = t("copied");
  });
  const step = (title: string, ...body: HTMLElement[]) => el("li", {}, el("strong", { textContent: title }), ...body);
  const manual = el(
    "details",
    { open: rows.length === 0 },
    el("summary", { textContent: t("connectManual") }),
    block("Claude Code", t("connectTerminal"), info.claude_code),
    block("Codex", t("connectTerminal"), info.codex),
    block("Claude Desktop, Cursor, Antigravity", t("connectJson"), info.json),
  );
  dialog(
    t("connect"),
    el("p", { textContent: t("connectBody") }),
    ...(info.stable_path ? [] : [el("p", { className: "bad-text", textContent: t("moveApp") })]),
    el(
      "ol",
      { className: "steps" },
      step(t("connectStep1"), ...(rows.length ? rows : [el("p", { textContent: t("noAiFound") })]), other),
      step(t("connectStep2"), el("p", { className: "hint", textContent: t("connectStep2Hint") })),
      step(
        t("connectStep3"),
        el("div", { className: "option" }, el("div", {}, el("span", { textContent: t("connectTry") })), tryCopy),
        el("p", { className: "hint", textContent: t("connectStep3Hint") }),
      ),
    ),
    el("p", { className: "hint", textContent: t("connectOther") }),
    manual,
  );
}

function openSettings() {
  const language = el("select", {});
  for (const [code, { name }] of Object.entries(LANGUAGES)) {
    language.append(el("option", { value: code, textContent: name, selected: code === config.lang }));
  }
  language.onchange = async () => {
    await updateConfig({ lang: language.value });
    setLanguage(config.lang);
    renderMain();
    openSettings();
  };

  const model = el("select", {}, el("option", { value: "", textContent: t("modelAuto") }));
  const models = new Set([...(environment?.installed_models ?? []), ...(config.model ? [config.model] : [])]);
  models.forEach((name) => model.append(el("option", { value: name, textContent: name, selected: name === config.model })));
  model.onchange = () => updateConfig({ model: model.value });

  const summarize = el("input", { type: "checkbox", checked: config.summarize });
  summarize.onchange = () => updateConfig({ summarize: summarize.checked });

  const folder = (key: "outbox" | "obsidian_inbox") => {
    const path = el("span", { className: "path", textContent: config[key].replace(/^\/Users\/[^/]+/, "~") || "—", title: config[key] });
    const pick = button(t("choose"), async () => {
      const [picked] = await invoke<string[]>("choose_paths", { folder: true, initial: config[key] });
      if (!picked) return;
      await updateConfig({ [key]: picked });
      openSettings();
    });
    return el("div", { className: "field" }, el("label", { textContent: t(key === "outbox" ? "outbox" : "obsidian") }), path, pick);
  };

  const keep = el("select", {});
  for (const days of [7, 30, 90, 0]) {
    keep.append(el("option", { value: String(days), textContent: days ? t("cleanAfter", { days }) : t("cleanOff"), selected: days === config.clean_days }));
  }
  keep.onchange = () => updateConfig({ clean_days: Number(keep.value) });

  const result = el("p", { className: "hint" });
  const cleanNow = button(t("cleanNow"), async () => {
    cleanNow.disabled = true;
    result.textContent = t("working");
    result.textContent = (await cleanAudio(0)) || t("cleanNothing");
    cleanNow.disabled = false;
  });
  const act = (command: string, message: Key) => async () => {
    try {
      const { count } = await invoke<{ count: number }>(command);
      result.textContent = t(message, { count });
    } catch (error) {
      result.textContent = String(error);
    }
  };
  const actions = el("div", { className: "actions" }, button(t("tools"), openSetup));
  if (config.obsidian_inbox) actions.append(button(t("importObsidian"), act("import_all_to_obsidian", "imported")));
  actions.append(button(t("open"), () => openPath(config.outbox)), button(t("cleanOutbox"), act("clean_outbox", "archived")));

  dialog(
    t("settings"),
    el("div", { className: "field" }, el("label", { textContent: t("language") }), language),
    el("div", { className: "field" }, el("label", { textContent: t("summarize") }), summarize),
    el("div", { className: "field" }, el("label", { textContent: t("model") }), model),
    el("div", { className: "field" }, el("label", { textContent: t("cleanTitle") }), keep, cleanNow),
    el("p", { className: "hint", textContent: t("cleanHint") }),
    folder("outbox"),
    folder("obsidian_inbox"),
    actions,
    result,
  );
}

const component = (id: string): Step => ({ name: t(`comp_${id}` as Key), command: "install_component", args: { component: id } });
const modelStep = (name: string): Step => ({ name, command: "install_model", args: { model: name } });

/** 推薦安裝：缺什麼補什麼，放不下或這台不支援的就跳過，硬碟至少留 3 GB。 */
function plan(env: Environment): { steps: Step[]; skipped: string[] } {
  let space = env.hardware.free_disk_gb - 3;
  const fits = (size: number) => size <= space && ((space -= size), true);
  const missing = (id: string) => env.components.find((item) => item.id === id && !item.installed && item.supported);
  const steps: Step[] = [];
  const skipped: string[] = [];
  for (const id of ["base", "ocr", "speech"]) {
    const item = missing(id);
    if (item) fits(item.size_gb) ? steps.push(component(id)) : skipped.push(component(id).name);
  }
  // Ollama 沒有模型就沒用處，所以兩個一起裝或一起跳過
  const model = env.models.options.find((option) => option.name === env.models.recommended);
  if (model && env.installed_models.length === 0) {
    const ollama = missing("ollama");
    if (fits(model.size_gb + (ollama?.size_gb ?? 0))) steps.push(...(ollama ? [component("ollama")] : []), modelStep(model.name));
    else skipped.push(component("ollama").name);
  }
  return { steps, skipped };
}

async function openSetup() {
  await refreshEnvironment();
  const env = environment;
  const { steps, skipped } = env ? plan(env) : { steps: [component("base")], skipped: [] };
  const status = el("p", { className: "hint setup-status" });
  status.setAttribute("role", "status");
  const bar = el("progress", { max: 100, hidden: true });

  const install = async (list: Step[], everything: boolean) => {
    installing = true;
    box.querySelectorAll<HTMLInputElement | HTMLButtonElement>("input, button").forEach((control) => (control.disabled = true));
    bar.hidden = false;
    const failed = await runSteps(list, status, bar);
    // 裝完第一輪再看一次還缺什麼：全新的電腦要先有基本工具，才問得到還能裝什麼
    if (everything && !failed.length) {
      await refreshEnvironment();
      if (environment) failed.push(...(await runSteps(plan(environment).steps, status, bar)));
    }
    installing = false;
    await refreshEnvironment();
    if (!failed.length && environment?.ready) {
      box.close();
      const left = everything ? plan(environment).skipped : [];
      const note = left.length ? `\n${t("skippedDisk", { list: left.join(", ") })}` : "";
      showNotice(t("installDone") + note, button(t("connect"), openConnect, "primary"));
      return;
    }
    await openSetup();
    document.querySelector(".setup-status")!.textContent = t("installFailed", { error: failed.join("\n") });
  };

  const quick = el("div", { className: "quick" });
  if (steps.length) {
    quick.append(
      el("p", { textContent: env ? t("quickList", { list: steps.map((step) => step.name).join(", ") }) : t("quickFirst") }),
      button(t("quickInstall"), () => install(steps, true), "primary big"),
    );
    if (!env?.ready) quick.append(button(t("basicOnly"), () => install([component("base")], false), "text"));
  } else if (!skipped.length) {
    quick.append(el("p", { textContent: t("allInstalled") }));
  }
  if (skipped.length) quick.append(el("p", { className: "bad-text", textContent: t("skippedDisk", { list: skipped.join(", ") }) }));

  const box = dialog(
    env?.ready ? t("tools") : t("setupTitle"),
    ...(env ? [el("p", { className: "hint", textContent: t("hardware", { chip: env.hardware.chip, memory: env.hardware.memory_gb, disk: env.hardware.free_disk_gb }) })] : []),
    quick,
    status,
    bar,
    ...(env ? [el("details", {}, el("summary", { textContent: t("chooseMyself") }), ...choices(env, (list) => install(list, false)))] : []),
  );
}

/** 一步失敗不影響其他步驟；回傳失敗的項目和原因。 */
async function runSteps(steps: Step[], status: HTMLElement, bar: HTMLProgressElement): Promise<string[]> {
  const failed: string[] = [];
  for (const [index, step] of steps.entries()) {
    const label = `${index + 1}/${steps.length}　${t("installing", { name: step.name })}`;
    status.textContent = label;
    bar.removeAttribute("value"); // 沒有百分比時顯示「進行中」的樣子
    onProgress = ({ message, percent }) => {
      status.textContent = percent === null ? `${label}\n${message}` : `${label} ${Math.round(percent)}%`;
      if (percent === null) bar.removeAttribute("value");
      else bar.value = percent;
    };
    try {
      await invoke(step.command, step.args);
      if (step.command === "install_model") await updateConfig({ model: step.args.model });
    } catch (error) {
      failed.push(`${step.name}：${explain(error)}`);
      if (step.args.component === "base") break; // 沒有基本工具，後面都裝不了
    }
    onProgress = null;
  }
  onProgress = null;
  return failed;
}

/** 「自己選」裡的清單。 */
function choices(env: Environment, install: (steps: Step[]) => unknown): HTMLElement[] {
  const picks = new Map<string, HTMLInputElement>();
  const rows: HTMLElement[] = env.components.map((item) => {
    const usable = item.supported && item.disk_ok;
    const box = el("input", { type: "checkbox" });
    box.checked = item.installed || (usable && item.required);
    box.disabled = item.installed || item.required || !usable;
    if (!item.installed) picks.set(item.id, box);
    const state = item.installed ? t("installed") : !item.supported ? t("notSupported") : !item.disk_ok ? t("noDisk") : `${item.size_gb} GB`;
    return el(
      "label",
      { className: "option" },
      box,
      el("div", {}, el("strong", { textContent: t(`comp_${item.id}` as Key) }), el("span", { textContent: t(`comp_${item.id}_desc` as Key) })),
      el("em", { textContent: state }),
    );
  });

  let model = "";
  rows.push(el("h3", { textContent: t("model") }), el("p", { className: "hint", textContent: t(env.models.options.length ? "modelNote" : "modelNone") }));
  for (const option of env.models.options) {
    const installed = env.installed_models.includes(option.name);
    const recommended = option.name === env.models.recommended;
    const radio = el("input", { type: "radio", name: "model" });
    radio.disabled = installed || !option.disk_ok;
    radio.onchange = () => {
      model = option.name;
      const ollama = picks.get("ollama");
      if (ollama && !ollama.disabled) ollama.checked = true; // 模型要靠 Ollama 才能跑
    };
    const notes = [installed ? t("installed") : "", recommended ? t("recommended") : "", t(`fit_${option.fit}` as Key)];
    if (!installed && !option.disk_ok) notes.push(t("noDisk"));
    rows.push(
      el(
        "label",
        { className: `option${recommended ? " recommended" : ""}` },
        radio,
        el("div", {}, el("strong", { textContent: option.name }), el("span", { textContent: notes.filter(Boolean).join(" · ") })),
        el("em", { textContent: `${option.size_gb} GB` }),
      ),
    );
  }
  const start = button(t("install"), () => {
    const wanted = [...picks].filter(([, box]) => box.checked).map(([id]) => component(id));
    if (model) wanted.push(modelStep(model));
    if (wanted.length) return install(wanted);
  });
  return [...rows, start];
}

async function refreshEnvironment() {
  try {
    environment = await invoke<Environment>("environment_status");
  } catch (error) {
    environment = null;
    if (!String(error).includes("PYTHON_MISSING")) showNotice(String(error));
  }
}

async function updateConfig(change: Partial<Config>) {
  config = { ...config, ...change };
  try {
    await invoke("save_config", { config });
  } catch (error) {
    showNotice(String(error));
  }
}

/** 把用過的音訊檔移到垃圾桶，回傳要給使用者看的結果；沒有東西可整理就回傳空字串。 */
async function cleanAudio(days: number): Promise<string> {
  try {
    const { count, mb, failed } = await invoke<{ count: number; mb: number; failed: number }>("clean_audio", { days });
    return [count ? t("cleaned", { count, mb }) : "", failed ? t("cleanFailed", { count: failed }) : ""].filter(Boolean).join("\n");
  } catch (error) {
    return explain(error);
  }
}

async function start() {
  try {
    config = await invoke<Config>("load_config");
  } catch (error) {
    showNotice(String(error));
  }
  if (!config.lang) await updateConfig({ lang: detectLanguage() });
  setLanguage(config.lang);
  renderMain();
  await listen<Progress>("progress", ({ payload }) => onProgress?.(payload));
  await getCurrentWebview().onDragDropEvent(({ payload }) => {
    monster.dragging(payload.type === "enter" || payload.type === "over");
    if (payload.type === "drop" && payload.paths.length && !document.querySelector("dialog")) void addInputs(payload.paths);
  });
  await refreshEnvironment();
  if (!environment?.ready) return openSetup();
  if (config.clean_days) {
    const message = await cleanAudio(config.clean_days);
    if (message && notice.hidden) showNotice(message);
  }
}

void start();
