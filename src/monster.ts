// 主畫面的小怪獸。圖是固定的 SVG，會變的文字都用 textContent 填；動作全部在 monster.css。
import "./monster.css";

export type MonsterState = "idle" | "hungry" | "eat" | "done" | "sad";

const TILES: Record<string, [color: string, icon: string]> = {
  pdf: ["#e5483d", `<path d="M-15-22h20l11 11v33h-31z" fill="#fff"/><path d="M5-22l11 11H5z" fill="#ffc9c4"/><text y="13" text-anchor="middle" font-size="13" font-weight="800" fill="#d93025">PDF</text>`],
  video: ["#e0457b", `<rect x="-22" y="-18" width="44" height="36" rx="5" fill="none" stroke="#fff" stroke-width="4"/><path d="M-6-9v18l15-9z" fill="#fff"/>`],
  audio: ["#8b5cf6", [[-20, 7], [-10, 16], [0, 22], [10, 13], [20, 8]].map(([x, h]) => `<rect x="${x - 3}" y="${-h}" width="6" height="${h * 2}" rx="3" fill="#fff"/>`).join("")],
  web: ["#0b9bb8", `<g fill="none" stroke="#fff" stroke-width="3.5"><circle r="20"/><ellipse rx="8.5" ry="20"/><path d="M-20 0h40"/></g>`],
  sheet: ["#1f9d61", `<g fill="none" stroke="#fff" stroke-width="3.5"><rect x="-19" y="-19" width="38" height="38" rx="4"/><path d="M-19-6h38M-19 7h38M-5-19v38"/></g>`],
  folder: ["#c98a1b", `<path d="M-22-14h16l6 6h22v26h-44z" fill="#fff"/>`],
  doc: ["#3b7cff", `<path d="M-17-22h34v44h-34z" fill="#fff"/><path d="M-10-11h20M-10-2h20M-10 7h12" stroke="#3b7cff" stroke-width="4"/>`],
};

// 圖示名稱、位置、角度、頭髮長在頭上的哪裡
const HAIR: [string, number, number, number, number, number][] = [
  ["folder", 120, 262, -58, 210, 312],
  ["web", 158, 150, -36, 232, 258],
  ["pdf", 252, 72, -13, 280, 222],
  ["video", 372, 58, 10, 348, 216],
  ["audio", 482, 112, 32, 402, 242],
  ["sheet", 540, 214, 56, 436, 292],
];

const MOUTH = "M206 350Q330 318 454 350Q470 500 330 506Q190 500 206 350Z";
const RIBBON = "M512 500C560 470 566 420 610 424S660 480 706 452";

const symbols = Object.entries(TILES)
  .map(([name, [color, icon]]) => `<g id="tile-${name}"><rect x="-32" y="-36" width="64" height="72" rx="13" fill="${color}"/><rect x="-32" y="-36" width="64" height="72" rx="13" fill="url(#m-shine)"/>${icon}</g>`)
  .join("");

const hair = HAIR.map(([name, x, y, angle, rootX, rootY], index) => {
  const endX = x + (rootX - x) * 0.28;
  const endY = y + (rootY - y) * 0.28;
  const bend = x < 330 ? -14 : 14;
  return `<g class="m-hair" style="transform-origin:${rootX}px ${rootY}px;animation-delay:${-index * 0.55}s">
    <path d="M${rootX} ${rootY}Q${(rootX + x) / 2 + bend} ${(rootY + y) / 2} ${endX} ${endY}" stroke="#5a4fe0" stroke-width="11" stroke-linecap="round" fill="none"/>
    <use href="#tile-${name}" transform="translate(${x} ${y}) rotate(${angle})"/></g>`;
}).join("");

const pins = [-16, 0, 16].map((v) => `<path d="M${v}-32v-9M${v} 32v9M-32 ${v}h-9M32 ${v}h9" stroke="#4d8dff" stroke-width="3"/>`).join("");

const SVG = `<svg viewBox="0 0 720 590" aria-hidden="true"><defs>
  <linearGradient id="m-body" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#8a6bff"/><stop offset="1" stop-color="#2f6dff"/></linearGradient>
  <linearGradient id="m-shine" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fff" stop-opacity=".25"/><stop offset=".6" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <filter id="m-glow" x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="9"/></filter>
  <clipPath id="m-clip"><path d="${MOUTH}"/></clipPath>${symbols}</defs>
<g transform="translate(-40 -20)">
  <ellipse cx="330" cy="594" rx="170" ry="14" fill="#000" opacity=".55"/>
  <g class="m-breathe">${hair}
    <g class="m-belly">
      <path class="m-tail" d="M452 505Q490 560 520 500" stroke="#3b6cff" stroke-width="26" stroke-linecap="round" fill="none"/>
      <rect x="238" y="540" width="52" height="48" rx="20" fill="#2a5be0"/><rect x="370" y="540" width="52" height="48" rx="20" fill="#2a5be0"/>
      <path d="M166 408Q150 262 262 220Q340 192 412 226Q512 272 496 418Q488 566 330 566Q176 562 166 408Z" fill="url(#m-body)"/>
      <path d="M196 330Q206 262 268 240" stroke="#fff" stroke-width="9" stroke-linecap="round" opacity=".28" fill="none"/>
      <g class="m-eyes-open"><g class="m-blink"><ellipse cx="262" cy="284" rx="21" ry="25" fill="#fff"/><ellipse cx="400" cy="284" rx="21" ry="25" fill="#fff"/>
        <g class="m-pupils"><circle cx="267" cy="289" r="11" fill="#14103a"/><circle cx="395" cy="289" r="11" fill="#14103a"/><circle cx="271" cy="283" r="4" fill="#fff"/><circle cx="399" cy="283" r="4" fill="#fff"/></g></g></g>
      <path class="m-eyes-happy" d="M244 292q17-20 34 0M384 292q17-20 34 0" stroke="#14103a" stroke-width="8" stroke-linecap="round" fill="none"/>
      <path class="m-brows" d="M234 262l40-16M428 262l-40-16" stroke="#14103a" stroke-width="8" stroke-linecap="round"/>
      <g class="m-mouth"><path d="${MOUTH}" fill="#120d33"/>
        <g clip-path="url(#m-clip)"><ellipse cx="330" cy="512" rx="86" ry="42" fill="#ff6fae"/><path d="M236 322l16 42 18-42zM390 322l18 42 16-42z" fill="#fff"/></g>
        <path class="m-dash" d="M224 362Q330 336 436 362Q446 486 330 490Q214 486 224 362Z" fill="none" stroke="#0cf" stroke-width="3" stroke-dasharray="9 9"/>
        <text class="m-title" x="330" y="418" text-anchor="middle" font-weight="800" fill="#fff"></text>
        <text class="m-hint" x="330" y="447" text-anchor="middle" font-size="15" fill="#c8c4ff"></text></g>
      <g class="m-chew"><path d="M240 392q22 24 45 0t45 0 45 0 45 0" stroke="#14103a" stroke-width="10" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g>
      <g class="m-cheeks" fill="#ff8fc7" opacity=".55"><ellipse cx="208" cy="384" rx="22" ry="16"/><ellipse cx="452" cy="384" rx="22" ry="16"/></g>
      <path class="m-frown" d="M262 420Q330 366 398 420" stroke="#14103a" stroke-width="10" stroke-linecap="round" fill="none"/>
      <text class="m-progress" x="330" y="478" text-anchor="middle" font-size="22" font-weight="800" fill="#fff"></text>
    </g>
  </g>
  <use class="m-bite" href="#tile-doc"/>
  <g class="m-out">
    <path d="${RIBBON}" stroke="#0cf" stroke-width="30" opacity=".2" fill="none" stroke-linecap="round" filter="url(#m-glow)"/>
    <path id="m-ribbon" class="m-ribbon" pathLength="100" d="${RIBBON}" stroke="#0bd0ff" stroke-width="20" fill="none" stroke-linecap="round"/>
    <text class="m-ribbon-text" font-size="13" font-weight="800" fill="#04222e" dy="5"><textPath href="#m-ribbon" startOffset="8"># Markdown - ** key ** - [x] 01 #</textPath></text>
    <g transform="translate(690 372)"><g class="m-chip"><rect x="-32" y="-32" width="64" height="64" rx="16" fill="#101a33" stroke="#4d8dff" stroke-width="2.5"/>${pins}<text y="8" text-anchor="middle" font-size="23" font-weight="800" fill="#9cc2ff">AI</text></g></g>
    <g class="m-badge"><rect x="552" y="524" width="196" height="62" rx="14" fill="#0e2a1d" stroke="#35d07f"/>
      <text class="m-saved" x="650" y="551" text-anchor="middle" font-size="18" font-weight="800" fill="#5df0a0"></text>
      <text class="m-counts" x="650" y="573" text-anchor="middle" font-size="13" fill="#a9d9be"></text></g>
  </g>
</g></svg>`;

// 先看副檔名，看不出來再看種類
const BITES_BY_NAME: [RegExp, string][] = [
  [/\.pdf$/i, "pdf"],
  [/\.(xlsx?|csv)$/i, "sheet"],
  [/\.(mp4|mov|m4v|mkv|webm|avi)$/i, "video"],
];
const BITES: Record<string, string> = { youtube: "video", video: "video", media: "audio", webpage: "web", image: "doc" };

export class Monster {
  readonly node = document.createElement("div");
  private state: MonsterState = "idle";
  private beforeDrag: MonsterState = "idle";

  constructor() {
    this.node.className = "monster";
    this.node.innerHTML = SVG;
    this.set("idle");
  }

  /** 嘴巴裡的字。字串長短隨語言差很多，太長就縮小。 */
  say(title: string, hint: string) {
    const text = this.text("m-title", title);
    text.setAttribute("font-size", title.length > 8 ? "25" : "34");
    this.text("m-hint", hint);
  }

  /** 檔案拖到視窗上時張大嘴；正在嚼就不打斷。 */
  dragging(over: boolean) {
    if (over && this.state !== "hungry" && this.state !== "eat") {
      this.beforeDrag = this.state;
      this.set("hungry");
    } else if (!over && this.state === "hungry") {
      this.set(this.beforeDrag);
    }
  }

  eat(kind: string, name: string) {
    const tile = BITES_BY_NAME.find(([pattern]) => pattern.test(name))?.[1] ?? BITES[kind] ?? "doc";
    this.node.querySelector(".m-bite")!.setAttribute("href", `#tile-${tile}`);
    this.progress("");
    this.node.dataset.state = "idle";
    void this.node.offsetWidth; // 強制重排，連續吃兩個檔案時吞嚥動畫才會重播
    this.set("eat");
  }

  progress(text: string) {
    this.text("m-progress", text);
  }

  /** saved 是空字串時不顯示標籤：短內容沒省到，就不講省了多少。 */
  done(saved: string, counts: string) {
    this.text("m-saved", saved);
    this.text("m-counts", counts);
    this.node.querySelector(".m-badge")!.classList.toggle("empty", !saved);
    this.set("done");
  }

  set(state: MonsterState) {
    this.state = state;
    this.node.dataset.state = state;
  }

  private text(name: string, value: string): Element {
    const target = this.node.querySelector(`.${name}`)!;
    target.textContent = value;
    return target;
  }
}
