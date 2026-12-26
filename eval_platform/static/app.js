"use strict";

const $ = id => document.getElementById(id);
const STATES = {
  regressed: "新增失败", improved: "已修复",
  unresolved: "持续失败", stable: "持续通过"
};
const PAGE_SIZE = 20;
let runs = [], report = null, state = "", page = 0, requestId = 0;

function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function options(id, values, selected) {
  const select = $(id);
  select.replaceChildren(...values.map(v => new Option(v, v)));
  if (values.includes(selected)) select.value = selected;
  select.disabled = values.length < 2;
}

function notify(message, error = false) {
  $("notify").hidden = !message;
  $("notify").textContent = message;
  $("notify").classList.toggle("error", error);
}

async function api(url, init) {
  const res = await fetch(url, init);
  const value = await res.json();
  if (!res.ok) throw new Error(value.error || "请求未成功");
  return value;
}

function download(content, file) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(content, null, 2)], {type:"application/json"}));
  link.download = file;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

function pct(n, total) {
  return Number((100 * n / total).toFixed(1)) + "%";
}

function renderLibrary() {
  const list = document.createDocumentFragment();
  for (const run of [...runs].reverse()) {
    const item = element("div", undefined, "run");
    const info = element("b", run.suite + " / " + run.version);
    info.title = "SHA-256 " + run.sha256;
    const score = element("span", (run.grader === "keywords" ? "关键词评分" : "外部结果") +
      " · 通过 " + run.passed + "/" + run.count);
    const button = element("button", "下载输入");
    button.onclick = async () => {
      try {
        const data = await api("/api/run?" + new URLSearchParams({suite:run.suite, version:run.version}));
        download(data, "input-" + run.sha256.slice(0,10) + ".json");
      } catch (err) { notify(err.message, true); }
    };
    item.append(info, score, button);
    list.append(item);
  }
  $("runs").replaceChildren(list);
  $("library").hidden = !runs.length;
}

async function load(imported = []) {
  runs = (await api("/api/runs")).runs;
  renderLibrary();
  const suites = [...new Set(runs.map(r => r.suite))];
  $("counts").textContent = suites.length + " 个数据集 · " + runs.length + " 个版本";
  $("settings").hidden = !runs.length;
  options("suite", suites, imported.at(-1)?.suite || suites.at(-1));
  chooseVersions(imported.filter(r => r.suite === $("suite").value).map(r => r.version));
}

function chooseVersions(preferred = []) {
  const names = runs.filter(r => r.suite === $("suite").value).map(r => r.version);
  const base = preferred.includes("baseline") ? "baseline" :
    preferred.length > 1 ? preferred[0] : names.includes("baseline") ? "baseline" :
      names.find(v => !preferred.includes(v)) || names[0];
  const choices = preferred.filter(v => v !== base);
  const next = choices.includes("candidate") ? "candidate" :
    choices.at(-1) || (names.includes("candidate") && base !== "candidate" ?
      "candidate" : names.filter(v => v !== base).at(-1));
  options("baseline", names, base);
  options("candidate", names, next);
  $("swap").disabled = names.length < 2;
  $("budget").value = 0;
  compare();
}

function message(text) {
  $("empty").textContent = text;
  $("empty").hidden = false;
}

async function compare(reset = true) {
  const sequence = ++requestId;
  $("results").hidden = true;
  $("empty").hidden = true;
  $("export").disabled = true;
  report = null;
  if (!runs.length) return message("导入同一数据集的两份 JSON 文件，开始对比。每批最多 32 个文件、8 MiB。");
  if ($("candidate").options.length < 2) return message("已保存一个版本。请导入同一数据集的另一版本。");
  if (!$("budget").checkValidity()) return message("新增失败上限需要 0 至 5000 的整数。");
  const params = new URLSearchParams();
  for (const key of ["suite","baseline","candidate","budget"]) params.set(key, $(key).value);
  try {
    const result = await api("/api/compare?" + params);
    if (sequence !== requestId) return;
    report = result;
    if (reset) {
      state = "";
      page = 0;
      $("search").value = "";
      options("group", result.groups.map(g => g.group));
      $("group").add(new Option("全部分组",""), 0);
      $("group").value = "";
    }
    renderStats();
    renderCases();
    $("export").disabled = false;
    $("results").hidden = false;
  } catch (err) {
    if (sequence === requestId) message(err.message);
  }
}

function renderStats() {
  const {summary:s, groups, gate, resources} = report;
  $("gate").textContent = gate.passed ? "门禁通过" : "门禁未通过";
  $("gate").classList.toggle("ok", gate.passed);
  $("rate").textContent = pct(s.after, s.total);
  $("delta").textContent = (s.delta_pp > 0 ? "+" : "") + Number(s.delta_pp.toFixed(2)) + " 个百分点";
  $("delta").classList.toggle("negative", s.delta_pp < 0);
  $("comparison").textContent = "基线 " + s.before + "/" + s.total + " (" + pct(s.before, s.total) +
    ")　→　候选 " + s.after + "/" + s.total;
  $("breakdown").replaceChildren();
  for (const [key, name] of Object.entries(STATES)) {
    const stat = element("span", name);
    stat.prepend(element("b", s[key]));
    $("breakdown").append(stat);
  }
  const bars = document.createDocumentFragment();
  for (const g of [...groups].sort((a,b) => a.delta_pp - b.delta_pp)) {
    const row = element("button", undefined, "bar" + (g.delta_pp < 0 ? " down" : ""));
    row.title = g.group + " · " + g.before + "/" + g.total + " → " + g.after +
      "/" + g.total + " · 点击筛选";
    const tracks = element("span");
    for (const key of ["before","after"]) {
      const bar = element("progress");
      bar.max = g.total;
      bar.value = g[key];
      bar.setAttribute("aria-hidden","true");
      tracks.append(bar);
    }
    const label = element("span");
    label.append(element("em",pct(g.before,g.total) + " → "),element("b",pct(g.after,g.total)));
    row.append(element("span", g.group), tracks, label);
    row.onclick = () => {
      $("group").value = g.group;
      $("search").value = "";
      state = "";
      filter();
      $("group").focus();
    };
    bars.append(row);
  }
  $("bars").replaceChildren(bars);
  $("usage").replaceChildren();
  for (const [key, desc] of [["latency_ms","平均延迟 (ms)"],["cost_usd","合计成本 (USD)"]]) {
    const metric = resources[key];
    if (metric.count) {
      const fmt = n => Number(n.toPrecision(6));
      $("usage").append(element("span", desc + "　" + fmt(metric.before) + " → " + fmt(metric.after) +
        "　·　配对 " + metric.count + "/" + s.total));
    }
  }
  $("usage").hidden = !$("usage").childElementCount;
}

function caseRow(pair) {
  const row = element("details");
  const head = element("summary",undefined,"grid");
  head.append(element("span", pair.id), element("span", pair.group));
  const body = element("div",undefined,"explain");
  for (const [key, name] of [["base","基线"],["next","候选"]]) {
    const side = pair[key];
    const passed = side.passed ? "通过" : "失败";
    const label = element("span", passed, side.passed ? "pass" : "fail");
    label.setAttribute("aria-label", name + passed);
    head.append(label);
    const info = element("div");
    const stats = [name + " · " + passed];
    if ("latency_ms" in side) stats.push(side.latency_ms + " ms");
    if ("cost_usd" in side) stats.push("$" + side.cost_usd);
    info.append(element("b", stats.join(" · ")), element("p", side.detail || "未提供详情"));
    body.append(info);
  }
  head.append(element("span",STATES[pair.outcome],"tag " + pair.outcome));
  row.append(head,body);
  return row;
}

function renderCases() {
  if (!report) return;
  const needle = $("search").value.trim().toLowerCase();
  const group = $("group").value;
  const visible = report.pairs.filter(p => (!group || p.group === group) && (!needle ||
    [p.id,p.base.detail,p.next.detail].some(value => value.toLowerCase().includes(needle))));
  const rank = Object.keys(STATES);
  const filtered = visible.filter(p => !state || p.outcome === state)
    .sort((a,b) => rank.indexOf(a.outcome) - rank.indexOf(b.outcome));
  const counts = { "":visible.length };
  for (const p of visible) counts[p.outcome] = (counts[p.outcome] || 0) + 1;
  $("tabs").replaceChildren();
  for (const [key, name] of Object.entries({"":"全部",...STATES})) {
    const tab = element("button", name + " " + (counts[key] || 0));
    tab.setAttribute("aria-pressed",String(state === key));
    tab.onclick = () => {
      state = key;
      filter();
      $("tabs").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    };
    $("tabs").append(tab);
  }
  const start = page * PAGE_SIZE;
  const rows = filtered.slice(start,start + PAGE_SIZE);
  $("pairs").replaceChildren(...rows.map(caseRow));
  $("nrows").textContent = filtered.length ?
    (start + 1) + "–" + (start + rows.length) + " / " + filtered.length + " 条" :
    "无匹配用例";
  $("prev").disabled = !page;
  $("next").disabled = start + PAGE_SIZE >= filtered.length;
}

function filter() {
  page = 0;
  renderCases();
}

$("files").onchange = async event => {
  const files = [...event.target.files];
  if (!files.length) return;
  $("upload").disabled = true;
  notify("");
  try {
    if (files.length > 32 || files.reduce((total, f) => total + f.size, 0) > 8*1024*1024) {
      throw new Error("每批最多 32 个文件、8 MiB");
    }
    const docs = await Promise.all(files.map(async file => {
      const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
      // Check each file separately; keep its raw text for duplicate-key checks on the server.
      try { JSON.parse(text); } catch { throw new Error(file.name + " 不是有效 JSON"); }
      return text;
    }));
    const {imported} = await api("/api/import", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:"[" + docs.join(",") + "]"
    });
    await load(imported);
    notify("已校验 " + imported.length + " 份记录。重复版本保留原数据，可在数据集列表切换查看。");
  } catch (err) { notify(err.message, true); }
  finally {
    $("upload").disabled = false;
    event.target.value = "";
  }
};

$("suite").onchange = () => { notify(""); chooseVersions(); };
$("swap").onclick = () => {
  [$("candidate").value, $("baseline").value] = [$("baseline").value, $("candidate").value];
  compare();
};
for (const id of ["baseline","candidate"]) $(id).onchange = () => compare();
$("budget").oninput = () => compare(false);
$("group").onchange = filter;
$("search").oninput = filter;
$("prev").onclick = () => { page--; renderCases(); };
$("next").onclick = () => { page++; renderCases(); };
$("upload").onclick = () => $("files").click();
$("export").onclick = () => download(report,"evaluation-report.json");
load().catch(err => notify(err.message,true));
