import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { LANGUAGES, detectLanguage, setLanguage, t, type Key } from "./i18n";
import { Monster } from "./monster";
import "./styles.css";

type Config = { watch: string; outbox: string; obsidian_inbox: string; lang: string; model: string; summarize: boolean };
type Item = { input: string; kind: string; name: string };
type Result = {
  title: string;
  pack_dir: string;
  overview: string;
  problem: string;
  detail: string;
  reused: boolean;
  full_tokens: number;
  entry_tokens: number;
};
type Component = { id: string; installed: boolean; required: boolean; supported: boolean; size_gb: number; disk_ok: boolean };
type ModelOption = { name: string; size_gb: number; fit: "good" | "tight" | "too_big"; disk_ok: boolean };
type Environment = {
  hardware: { chip: string; memory_gb: number; free_disk_gb: number };
  components: Component[];
  models: { recommended: string; options: ModelOption[] };
  installed_models: string[];
  ready: boolean;
};
type Progress = { message: string; percent: number | null };
type Job = { item: Item; row: HTMLLIElement };

const app = document.querySelector<HTMLDivElement>("#app")!;
// 瀏覽器預覽時沒有這些欄位，先給安全的預設值
let config: Config = { watch: "", outbox: "", obsidian_inbox: "", lang: "", model: "", summarize: true };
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
const notice = el("div", { className: "notice", hidden: true });
notice.setAttribute("role", "status");

function renderMain() {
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
      list,
    ),
  );
}

function showNotice(text: string, ...actions: HTMLButtonElement[]) {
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
      drawRow(row, item.name, String(error), "bad");
      monster.set("sad");
    }
    onProgress = null;
  }
  running = false;
}

function drawRow(row: HTMLLIElement, title: string, status: string, state: string, ...actions: HTMLButtonElement[]) {
  row.className = `job ${state}`;
  row.replaceChildren(
    el("div", { className: "job-text" }, el("strong", { textContent: title, title }), el("span", { textContent: status })),
    el("div", { className: "actions" }, ...actions),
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
  const copy = button(t("copy"), async () => {
    await navigator.clipboard.writeText(result.overview);
    copy.textContent = t("copied");
    window.setTimeout(() => (copy.textContent = t("copy")), 1500);
  });
  drawRow(row, result.title, status, "ok", copy, open);
  if (queue.length === 0 && !notice.classList.contains("warn")) showNotice(t("askAi"));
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
  try {
    const result = await invoke<{ claude_code: string; codex: string; json: string; stable_path: boolean }>("mcp_config");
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
    dialog(
      t("connect"),
      el("p", { textContent: t("connectBody") }),
      ...(result.stable_path ? [] : [el("p", { className: "bad-text", textContent: t("moveApp") })]),
      block("Claude Code", t("connectTerminal"), result.claude_code),
      block("Codex", t("connectTerminal"), result.codex),
      block("Claude Desktop, Cursor", t("connectJson"), result.json),
      el("p", { textContent: t("connectOther") }),
    );
  } catch (error) {
    if (String(error).includes("PYTHON_MISSING")) return openSetup();
    showNotice(String(error));
  }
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

  const result = el("p", { className: "hint" });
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
    folder("outbox"),
    folder("obsidian_inbox"),
    actions,
    result,
  );
}

async function openSetup() {
  await refreshEnvironment();
  const env = environment;
  // 連 Python 都沒有時還問不到硬體資料：先裝基本工具，裝完會自動帶出其他選項
  const components: Component[] = env?.components ?? [
    { id: "base", installed: false, required: true, supported: true, size_gb: 0.7, disk_ok: true },
  ];
  const picks = new Map<string, HTMLInputElement>();
  const rows = components.map((component) => {
    const usable = component.supported && component.disk_ok;
    const box = el("input", { type: "checkbox" });
    box.checked = component.installed || (usable && (component.required || component.id === "ocr"));
    box.disabled = component.installed || component.required || !usable;
    if (!component.installed) picks.set(component.id, box);
    const state = component.installed
      ? t("installed")
      : !component.supported
        ? t("notSupported")
        : !component.disk_ok
          ? t("noDisk")
          : `${component.size_gb} GB`;
    return el(
      "label",
      { className: "option" },
      box,
      el("div", {}, el("strong", { textContent: t(`comp_${component.id}` as Key) }), el("span", { textContent: t(`comp_${component.id}_desc` as Key) })),
      el("em", { textContent: state }),
    );
  });

  const modelName = { value: "" };
  const modelRows: HTMLElement[] = [];
  if (env) {
    modelRows.push(el("h3", { textContent: t("model") }));
    const hasModel = env.installed_models.length > 0;
    for (const option of env.models.options) {
      const installed = env.installed_models.includes(option.name);
      const recommended = option.name === env.models.recommended;
      const radio = el("input", { type: "radio", name: "model" });
      radio.disabled = installed || option.fit === "too_big" || !option.disk_ok;
      radio.onchange = () => {
        modelName.value = option.name;
        const ollama = picks.get("ollama");
        if (ollama && !ollama.disabled) ollama.checked = true; // 模型要靠 Ollama 才能跑
      };
      const notes = [installed ? t("installed") : "", recommended && !hasModel ? t("recommended") : "", t(`fit_${option.fit}` as Key)];
      if (!installed && !option.disk_ok && option.fit !== "too_big") notes.push(t("noDisk"));
      modelRows.push(
        el(
          "label",
          { className: `option${recommended ? " recommended" : ""}` },
          radio,
          el("div", {}, el("strong", { textContent: option.name }), el("span", { textContent: notes.filter(Boolean).join(" · ") })),
          el("em", { textContent: `${option.size_gb} GB` }),
        ),
      );
    }
  }

  const status = el("p", { className: "hint" });
  status.setAttribute("role", "status");
  const start = button(
    t("install"),
    async () => {
      const wanted = [...picks].filter(([, box]) => box.checked).map(([id]) => id);
      if (wanted.length === 0 && !modelName.value) return box.close();
      installing = true;
      box.querySelectorAll<HTMLInputElement | HTMLButtonElement>("input, button").forEach((control) => (control.disabled = true));
      try {
        for (const id of wanted) await installStep(status, t(`comp_${id}` as Key), "install_component", { component: id });
        if (modelName.value) {
          await installStep(status, modelName.value, "install_model", { model: modelName.value });
          await updateConfig({ model: modelName.value });
        }
        installing = false;
        await openSetup();
        showNotice(t("installDone"));
      } catch (error) {
        installing = false;
        await openSetup();
        document.querySelector(".setup-status")!.textContent = t("installFailed", { error: String(error) });
      }
    },
    "primary",
  );
  status.classList.add("setup-status");
  const box = dialog(
    env?.ready ? t("tools") : t("setupTitle"),
    el("p", { textContent: t("setupBody") }),
    ...(env ? [el("p", { className: "hint", textContent: t("hardware", { chip: env.hardware.chip, memory: env.hardware.memory_gb, disk: env.hardware.free_disk_gb }) })] : []),
    ...rows,
    ...modelRows,
    status,
    el("div", { className: "actions" }, start, button(t("later"), () => box.close())),
  );
}

async function installStep(status: HTMLElement, name: string, command: string, args: Record<string, string>) {
  const label = t("installing", { name });
  status.textContent = label;
  onProgress = ({ percent }) => (status.textContent = percent === null ? label : `${label} ${Math.round(percent)}%`);
  try {
    await invoke(command, args);
  } finally {
    onProgress = null;
  }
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
  if (!environment?.ready) await openSetup();
}

void start();
