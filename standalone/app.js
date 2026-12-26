"use strict";
const $ = id => document.getElementById(id);
const make = (tag, text = "", css = "") => {
  const el = document.createElement(tag);
  el.className = css;
  el.textContent = text;
  return el;
};
const pct = (n, total) => Number((100 * n / total).toFixed(1)) + "%";
const delta = n => (n > 0 ? "+" : "") + Number(n.toFixed(2)) + " pp";
const result = passed => make("span", passed ? "✓ 通过" : "× 未通过", passed ? "ok" : "bad");
const labels = {all:"全部", loss:"回退", gain:"改善", both_fail:"均未通过", both_pass:"均通过"};
const catalog = JSON.parse($("data").textContent);
let report, selected = "all", max = 0, min = 0, limit = 50;

function save(data, name) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {type:"application/json"});
  const a = make("a");
  a.href = URL.createObjectURL(blob);
  a.download = name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

function button(title, fn) {
  const b = make("button", title);
  b.onclick = fn;
  return b;
}

function navigate(toDashboard) {
  $("results").setAttribute("aria-pressed", String(toDashboard));
  $("records").setAttribute("aria-pressed", String(!toDashboard));
  $("dashboard").hidden = !toDashboard;
  $("library").hidden = toDashboard;
}

function initialize() {
  for (const {suite, title, description, versions, size} of catalog) {
    $("suite").append(new Option(title, suite));
    const box = make("section", "", "card");
    const line = make("div", "", "line");
    line.append(make("h2", title), make("small", size + " 条 · " + versions.join(" → ")));
    const link = make("a", "查看实验来源 ↗");
    link.href = catalog.find(item => item.suite === suite).source.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    box.append(line, make("p", description), button("对比版本 →", () => {
      $("suite").value = suite;
      selectSuite();
      navigate(true);
      window.scrollTo(0, 0);
    }), link);
    $("sets").append(box);
  }
  selectSuite();
}

function selectSuite() {
  const info = catalog[$("suite").selectedIndex];
  for (const key of ["baseline", "candidate"]) {
    $(key).replaceChildren(...info.versions.map(v => new Option(v, v)));
  }
  $("candidate").selectedIndex = 1;
  $("source").textContent = info.size + " 条 · " + info.note;
  $("attribution").hidden = info.suite !== "mtbench";
  refresh();
}

function renderOverview() {
  const {summary:s, gate, groups, usage} = report;
  $("rate").textContent = pct(s.candidate_passed, s.total);
  $("reference").textContent = "基线 " + pct(s.baseline_passed, s.total);
  $("fraction").textContent = s.candidate_passed + "/" + s.total;
  $("arc").setAttribute("stroke-dasharray", (100 * s.candidate_passed / s.total) + " 100");
  $("diff").textContent = delta(s.delta_pp);
  $("diff").className = s.delta_pp < 0 ? "down" : "";
  $("status").textContent = gate.passed ? "门禁通过" : "门禁拦截";
  $("status").className = gate.passed ? "pass" : "";
  $("reason").textContent = "回退 " + s.loss + " 条 · 上限 " + max + " 条 · 最低通过率 " + min + "%";
  $("status").title = gate.reasons.join("，") || "两项条件均通过";
  $("inspect").hidden = !s.loss;
  $("groups").replaceChildren();
  for (const row of groups) {
    const line = make("div", "", "group");
    const bars = make("div");
    for (const count of [row.baseline_passed, row.candidate_passed]) {
      const progress = make("progress");
      progress.max = row.total;
      progress.value = count;
      progress.setAttribute("aria-label", row.group + " " + count + "/" + row.total);
      bars.append(progress);
    }
    const values = pct(row.baseline_passed, row.total) + " → " + pct(row.candidate_passed, row.total);
    const label = make("span", row.group + " · " + row.total);
    label.title = row.group;
    line.append(label, bars, make("span", values), make("b", delta(row.delta_pp),
      row.delta_pp > 0 ? "ok" : row.delta_pp < 0 ? "bad" : "muted"));
    $("groups").append(line);
  }
  const measures = [];
  for (const [key, label] of [["p95_ms","P95 延迟 (ms)"], ["cost_usd","总成本 (USD)"]]) {
    const a = usage.baseline[key], b = usage.candidate[key];
    if (a != null && b != null) measures.push(label + "　" + Number(a.toPrecision(6)) + " → " + Number(b.toPrecision(6)));
  }
  $("usage").hidden = !measures.length;
  $("usage").textContent = measures.join("　 /　 ");
}

function reversed(summary) {
  return {...summary, baseline_passed:summary.candidate_passed, candidate_passed:summary.baseline_passed,
          gain:summary.loss, loss:summary.gain, delta_pp:-summary.delta_pp};
}

function swapPair(pair) {
  return {...pair, baseline:pair.candidate, candidate:pair.baseline};
}

function refresh() {
  const study = catalog[$("suite").selectedIndex];
  const reverse = $("baseline").selectedIndex;
  if (reverse === $("candidate").selectedIndex) {
    $("candidate").selectedIndex = 1 - reverse;
  }
  const forward = study.comparison;
  const flip = {gain:"loss", loss:"gain", both_fail:"both_fail", both_pass:"both_pass"};
  report = reverse ? {
    ...swapPair(forward), usage:swapPair(forward.usage),
    summary:reversed(forward.summary), groups:forward.groups.map(reversed),
    cases:forward.cases.map(row => ({...swapPair(row), change:flip[row.change]}))
  } : {...forward};
  const s = report.summary;
  const reasons = [];
  if (s.loss > max) reasons.push("回退数超限");
  if (100 * s.candidate_passed / s.total < min) reasons.push("通过率不足");
  report.gate = {passed:!reasons.length, reasons, max_regressions:max, min_rate:min};
  renderOverview();
  $("group").replaceChildren(new Option("全部分组", ""), ...report.groups.map(g => new Option(g.group, g.group)));
  $("search").value = "";
  selected = "all";
  renderCases();
  $("panel").hidden = false;
}

function evidence(title, r) {
  const block = make("div");
  block.append(make("b", title), make("pre", r.detail));
  const extra = [];
  if (r.latency_ms != null) extra.push(r.latency_ms + " ms");
  if (r.cost_usd != null) extra.push(r.cost_usd + " USD");
  if (extra.length) block.append(make("small", extra.join(" · ")));
  return block;
}

function renderCases(append = false) {
  if (!append) limit = 50;
  const query = $("search").value.toLowerCase();
  const matches = report.cases.filter(r => (!$("group").value || $("group").value === r.group)
    && [r.id, r.group, r.baseline.detail, r.candidate.detail].some(t => t.toLowerCase().includes(query)));
  $("tabs").replaceChildren();
  for (const [key, title] of Object.entries(labels)) {
    const count = key === "all" ? matches.length : matches.filter(r => r.change === key).length;
    const tab = button(title + " " + count, () => {selected = key; renderCases();});
    tab.setAttribute("aria-pressed", String(selected === key));
    $("tabs").append(tab);
  }
  const order = Object.keys(labels);
  const rows = matches.filter(r => selected === "all" || selected === r.change)
    .sort((a, b) => order.indexOf(a.change) - order.indexOf(b.change));
  if (!append) $("cases").replaceChildren();
  if (!rows.length) $("cases").append(make("p", "没有符合筛选条件的用例"));
  $("more").hidden = rows.length <= limit;
  for (const r of rows.slice(append ? limit - 50 : 0, limit)) {
    const box = make("details"), summary = make("summary", "", "row");
    summary.append(make("code", r.id), make("span", r.group), result(r.baseline.passed),
      result(r.candidate.passed), make("b", labels[r.change], r.change), make("span", "⌄"));
    const body = make("div", "", "evidence");
    body.append(evidence(report.baseline, r.baseline), evidence(report.candidate, r.candidate));
    box.append(summary, body);
    $("cases").append(box);
  }
}

$("gate").onclick = () => {
  $("min").value = min; $("max").value = max;
  $("gateForm").returnValue = ""; $("gateForm").showModal();
};
$("gateForm").onclose = () => {
  if ($("gateForm").returnValue !== "save") return;
  min = Number($("min").value); max = Number($("max").value);
  refresh();
};
$("results").onclick = () => navigate(true);
$("records").onclick = () => navigate(false);
$("download").onclick = () => save({...report, source:catalog[$("suite").selectedIndex].source}, report.suite + "-comparison");
$("suite").onchange = selectSuite;
$("baseline").onchange = refresh;
$("candidate").onchange = () => {
  $("baseline").selectedIndex = 1 - $("candidate").selectedIndex;
  refresh();
};
$("swap").onclick = () => {
  [$("baseline").value, $("candidate").value] = [$("candidate").value, $("baseline").value];
  refresh();
};
$("group").onchange = $("search").oninput = () => renderCases();
$("more").onclick = () => {limit += 50; renderCases(true);};
$("inspect").onclick = () => {
  selected = "loss"; $("group").value = $("search").value = "";
  renderCases(); $("tabs").scrollIntoView();
};
initialize();
