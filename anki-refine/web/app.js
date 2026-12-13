"use strict";
const $ = (sel) => document.querySelector(sel);
const session =
  location.hash.slice(1) || sessionStorage.getItem("review") || "";
sessionStorage.setItem("review", session);
history.replaceState(null, "", location.pathname);
const [batch, token] = session.split(".");
const auth = { "X-Review": token };
const labels = {
  all: "全部",
  original: "原卡",
  review: "待审阅",
  request: "待修改",
  busy: "修改中",
  approved: "已通过",
  keep: "保留原卡",
};
const rows = new Map();
let state,
  filter = "all",
  timer;
function el(tag, css = "", text = "") {
  const node = document.createElement(tag);
  node.className = css;
  node.textContent = text;
  return node;
}
function button(label, fn, css = "", disabled = false) {
  const b = el("button", css, label);
  b.type = "button";
  b.disabled = disabled;
  b.onclick = () =>
    Promise.resolve()
      .then(fn)
      .catch((e) => toast(e.message));
  return b;
}
function toast(text) {
  $("#toast").hidden = false;
  $("#toast").textContent = text;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").hidden = true), 5500);
}
function modal(...children) {
  $("#modal").replaceChildren(...children);
  if (!$("dialog").open) $("dialog").showModal();
  $("dialog").scrollTop = 0;
}
function zoom(src, name) {
  const img = el("img", "zoom");
  img.src = src;
  img.alt = name;
  img.onclick = () => img.classList.toggle("full");
  modal(img);
}
async function api(action, params = {}) {
  const response = await fetch("/api", {
    method: "POST",
    headers: { ...auth, "Content-Type": "application/json" },
    body: JSON.stringify({ action, batch, ...params }),
    signal: AbortSignal.timeout(12000),
  });
  if (response.status === 403) throw Error("连接已失效, 请使用服务新地址");
  if (response.status === 413) throw Error("请求过长");
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "服务不可用");
  return data;
}
const current = (c) => c.draft ?? c.versions.at(-1)?.text ?? c.original;
const hasDraft = (c) => c.draft !== null || c.versions.length > 0;
const category = (c) =>
  c.state === "review" && !hasDraft(c) ? "original" : c.state;
const byId = (id) => state.cards.find((c) => c.id === id);
const op = () => crypto.randomUUID();
const lock = (c) =>
  c.frozen
    ? "写回已锁定, 无法撤销或编辑"
    : c.published
      ? "已写回, 请从源卡另建批次"
      : "";
function saved(row, label, error = false, ...actions) {
  row.save.classList.toggle("error", error);
  row.save.replaceChildren(label, ...actions);
}
// Each buffer has its own revision, in-flight request and unsent keystrokes.
// Polling must never advance a revision underneath a pending save or approval.
const common = { save: $("#common .save"), input: $("#common textarea") };
function changes(row) {
  return row.dirty || row.flight || row.retry;
}
function localEdit(row, field, text) {
  row.dirty = { ...row.dirty, [field]: text };
  saved(row, "等待保存...");
  clearTimeout(row.timer);
  if (!row.retry) row.timer = setTimeout(() => flush(row).catch(() => {}), 420);
  else failed(row);
}
function failed(row) {
  saved(
    row,
    "未保存 · " + row.error,
    true,
    button("重试", () => flush(row)),
    button("对比", async () => {
      await refresh();
      const theirs = row.id ? byId(row.id) : state;
      const fields = { ...row.retry.fields, ...row.dirty };
      const compare = Object.keys(fields).flatMap((k) => [
        el("b", "", "工作区 · " + (k === "draft" ? "正文" : "意见")),
        el(
          "pre",
          "",
          k === "draft"
            ? current(theirs)
            : row.id
              ? theirs.comment
              : theirs.common,
        ),
        el("b", "", "此标签页未保存"),
        el("pre", "", fields[k]),
      ]);
      modal(
        el("h2", "", "核对冲突"),
        ...compare,
        button("采用工作区内容", () => {
          row.retry = row.dirty = null;
          row.rev = -1;
          row.contentKey = null;
          $("dialog").close();
          sync();
        }),
        button("用本页输入更新此稿", async () => {
          row.rev = row.id ? theirs.rev : theirs.commonRev;
          row.dirty = fields;
          row.retry = null;
          $("dialog").close();
          await flush(row);
        }),
      );
    }),
  );
}
async function flush(row) {
  clearTimeout(row.timer);
  if (row.flight) await row.flight;
  if (!row.dirty && !row.retry) return;
  const req = row.retry || { fields: row.dirty, op: op(), rev: row.rev };
  if (!row.retry) row.dirty = null;
  row.retry = null;
  saved(row, "保存中...");
  row.flight = (async () => {
    try {
      const { fields, ...meta } = req;
      await api(row.id ? "save" : "common", { id: row.id, ...fields, ...meta });
      row.rev = req.rev + 1;
      row.last = null;
      saved(row, row.dirty ? "等待保存..." : "已保存");
    } catch (e) {
      row.retry = req;
      row.error = e.message;
      failed(row);
      throw e;
    } finally {
      row.flight = null;
    }
  })();
  await row.flight;
  if (row.dirty) return flush(row);
  await refresh();
  sync();
}
function track(row, node, field) {
  node.oninput = () => localEdit(row, field, node.value);
  node.onblur = () => {
    if (!row.retry) flush(row).catch(() => {});
  };
}
track(common, common.input, "text");
window.onbeforeunload = (e) => {
  if ([common, ...rows.values()].some(changes)) {
    e.preventDefault();
    e.returnValue = "";
  }
};
async function act(row, action, fields = {}) {
  const seen = row.rev;
  const pendingRev =
    seen +
    Number(Boolean(row.flight || row.retry)) +
    Number(Boolean(row.dirty));
  await flush(row);
  if (row.rev !== pendingRev) throw Error("卡片已更新, 请重新核对");
  if (changes(row) || row.working) throw Error("请等待保存");
  row.working = true;
  try {
    await api(action, { op: op(), id: row.id, rev: row.rev, ...fields });
    if (["finish", "approve", "adopt", "keep"].includes(action))
      row.edit = false;
  } finally {
    row.working = false;
    await refresh();
    sync();
  }
}
function historyView(row, c) {
  const children = [el("h2", "", "版本与意见")];
  for (const candidate of c.candidates) {
    children.push(
      el("b", "", "另一份提案 · 第 " + candidate.round + " 轮"),
      el("pre", "", candidate.text),
      el("b", "", "与当前稿对比"),
      el("pre", "", candidate.diff),
      ...["dismiss", "adopt"].map((action) =>
        button(
          action === "dismiss" ? "保留我的版本" : "采用此稿并重新审阅",
          async () => {
            $("dialog").close();
            if (row.rev !== c.rev || changes(row))
              throw Error("稿件已更新, 请重新对比");
            await act(row, action, { round: candidate.round });
          },
          "",
          Boolean(lock(c)) || (action === "adopt" && c.keep),
        ),
      ),
    );
  }
  for (const v of [...c.versions].reverse()) {
    const summary = el(
      "summary",
      "",
      author(v) + " · " + new Date(v.time).toLocaleString(),
    );
    const details = el("details");
    details.append(
      summary,
      el("pre", "", v.diff || "正文未变化"),
      el("pre", "", v.text),
    );
    children.push(details);
  }
  for (const h of c.history)
    children.push(
      el("pre", "", String(h.reason) + " · " + (h.comment || h.text)),
    );
  modal(...children);
}
function author(v) {
  return v
    ? "v" + v.version + " · " + (v.author === "user" ? "手改" : "Agent")
    : "原卡";
}
function makeRow(c) {
  const row = {
    id: c.id,
    root: el("section"),
    left: el("div", "side left"),
    right: el("div", "side right"),
    save: el("div", "save"),
    comment: el("textarea"),
    editor: el("textarea", "editor"),
    nav: el("div", "tools"),
    info: el("div"),
    actions: el("div", "tools"),
    warning: el("div", "error"),
  };
  row.root.dataset.id = c.id;
  row.comment.placeholder = "想改哪里? 不用改的卡直接略过.";
  row.comment.setAttribute("aria-label", "逐卡意见");
  row.editor.setAttribute("aria-label", "编辑完整 Markdown");
  track(row, row.comment, "comment");
  track(row, row.editor, "draft");
  const columns = el("div", "columns"),
    controls = el("div", "controls"),
    review = el("div", "review");
  const source = el("div", "sourceLine");
  source.append(
    el("b", "", "#" + c.id.padStart(2, "0")),
    c.file + " · " + c.topics.join(" / ").replace(/#+ /g, ""),
    el("span", "grow"),
    c.anchor || "无 ID",
    el("span", "", c.kind),
  );
  controls.append(
    button(
      "切换原卡 / 提案",
      () => columns.classList.toggle("original"),
      "mobile",
    ),
    row.info,
    row.actions,
    row.comment,
    row.save,
    row.warning,
    row.nav,
  );
  review.append(controls);
  columns.append(row.left, review, row.right);
  row.root.append(source, columns);
  $("main").append(row.root);
  rows.set(c.id, row);
  return row;
}
function side(row, c, left) {
  const container = left ? row.left : row.right;
  const previous = c.versions.at(c.draft !== null ? -1 : -2);
  const version = c.versions.at(-1);
  const compare = left && row.previous && previous;
  const label = left
    ? compare
      ? "上一稿 · " + author(previous)
      : "原卡"
    : c.draft !== null
      ? "手改草稿"
      : author(version);
  const head = el("div", "sidehead"),
    body = el("div");
  head.append(el("b", "", label), el("div", "grow"));
  if (left && previous)
    head.append(
      button(compare ? "原卡" : "上一稿", () => {
        row.previous = !row.previous;
        side(row, byId(row.id), true);
      }),
    );
  const raw = left ? "rawL" : "rawR";
  const editing = !left && row.edit && !c.keep && !lock(c);
  if (editing) {
    head.append(
      button(row.preview ? "继续编辑" : "预览", async () => {
        await flush(row);
        row.preview = !row.preview;
        side(row, byId(row.id), false);
      }),
      button("完成编辑", () => act(row, "finish"), "primary"),
    );
  } else {
    head.append(
      button(row[raw] ? "渲染" : "Markdown", () => {
        row[raw] = !row[raw];
        side(row, byId(row.id), left);
      }),
    );
    if (!left && !c.keep && !lock(c))
      head.append(
        button("编辑", () => {
          row.edit = true;
          row.preview = false;
          row.last = null;
          paint(row, byId(row.id));
          row.editor.focus();
        }),
      );
  }
  if (editing && !row.preview) {
    row.editor.value = current(c);
    body.append(row.editor);
  } else
    renderCard(
      body,
      c,
      left ? (compare ? previous.text : c.original) : current(c),
      row[raw] && !editing,
    );
  container.replaceChildren(head, body);
}
function paint(row, c) {
  if (
    changes(row) ||
    row.working ||
    (row.last === c.rev && row.task === c.task && row.frozen === c.frozen)
  )
    return;
  const changed = row.rev !== c.rev;
  const editing = row.edit && !row.preview && row.editor.isConnected;
  if (
    changed &&
    editing &&
    document.activeElement === row.editor &&
    row.editor.value !== current(c) &&
    !lock(c)
  ) {
    saved(
      row,
      "工作区有新稿, 当前编辑仍保留",
      true,
      button("载入新稿", () => {
        row.edit = false;
        row.last = null;
        sync();
      }),
    );
    return;
  }
  const contentKey = JSON.stringify([
    c.draft,
    c.versions.length,
    c.keep,
    c.frozen,
    c.published,
    !!row.edit,
  ]);
  const redraw = row.contentKey !== contentKey;
  row.contentKey = contentKey;
  row.rev = row.last = c.rev;
  row.task = c.task;
  row.frozen = c.frozen;
  row.info.className = "status " + (c.state === "review" ? "" : c.state);
  row.info.textContent =
    labels[category(c)] + (c.task === "ready" ? " · 待领取" : "");
  row.warning.textContent =
    lock(c) ||
    c.error ||
    (c.task === "stale" ? "领取前已变化, 请重新准备" : "");
  row.actions.replaceChildren();
  if (!lock(c)) {
    if (c.keep || c.approved)
      row.actions.append(
        button(c.keep ? "撤销保留" : "撤销通过", () => act(row, "undo")),
      );
    else {
      if (hasDraft(c) || row.edit)
        row.actions.append(
          button(
            "✓ 通过",
            () => act(row, "approve"),
            "primary",
            !hasDraft(c) || Boolean(c.error),
          ),
        );
      row.actions.append(button("保留原卡", () => act(row, "keep")));
    }
  }
  row.comment.disabled = Boolean(c.keep || lock(c));
  if (row.comment.value !== c.comment) row.comment.value = c.comment;
  row.nav.hidden = !(
    c.versions.length ||
    c.history.length ||
    c.candidates.length
  );
  row.nav.replaceChildren(
    button(
      c.candidates.length ? "查看新提案" : "历史与差异",
      () => historyView(row, c),
      c.candidates.length ? "primary" : "",
    ),
  );
  saved(row, "已保存");
  if (redraw) {
    const single = !hasDraft(c) && !row.edit;
    const columns = row.root.querySelector(".columns");
    columns.classList.toggle("single", single);
    if (single) {
      columns.classList.remove("original");
      row.left.replaceChildren();
    } else side(row, c, true);
    if (!editing || changed || lock(c) || c.keep) side(row, c, false);
  }
}
function filterRows() {
  if (!state) return;
  let count = 0;
  for (const c of state.cards) {
    const row = rows.get(c.id);
    const show =
      (filter === "all" || filter === category(c)) &&
      (!$("#changed").checked || c.changed);
    row.root.hidden =
      !show && !changes(row) && !row.root.contains(document.activeElement);
    if (!row.root.hidden) count++;
  }
  $("#empty").hidden = Boolean(count);
}
function sync() {
  const s = state;
  $("h1").textContent = document.title = s.name;
  $("h1").title = s.goal;
  for (const c of s.cards) paint(rows.get(c.id) || makeRow(c), c);
  if (!changes(common) && s.commonRev !== common.rev) {
    common.rev = s.commonRev;
    common.input.value = s.common;
    saved(common, "已保存");
  }
  const counts = { all: s.cards.length };
  for (const c of s.cards) {
    const key = category(c);
    counts[key] = (counts[key] || 0) + 1;
  }
  $("#progress").textContent =
    (s.number ? "第 " + s.number + " 轮" : "浏览原卡") +
    " · 只给想改的卡留意见, 其余可略过";
  $("#changed").parentElement.hidden = !s.number;
  $("#filters").replaceChildren(
    ...Object.entries(labels).map(([key, name]) =>
      button(
        name + " " + (counts[key] || 0),
        () => {
          filter = key;
          sync();
        },
        key === filter ? "active" : "",
      ),
    ),
  );
  $("#shared").textContent = s.common.trim() ? "公共意见 · 已填" : "公共意见";
  $("#prepare").textContent = s.pending
    ? "本轮待办 (" + s.pending + ")"
    : "准备下一轮 (" + (counts.request || 0) + ")";
  filterRows();
}
async function refresh() {
  const data = await api("view", { rev: state?.rev });
  if (data.batch && (!state || data.rev >= state.rev)) {
    state = data;
    sync();
  }
  $("#network").textContent = "已连接";
}
$("#changed").onchange = filterRows;
$("#shared").onclick = () => {
  $("#common").hidden = !$("#common").hidden;
  common.input.focus();
};
async function prepare(expand = false) {
  await Promise.all([common, ...rows.values()].map(flush));
  await refresh();
  if (state.pending) {
    const rev = state.rev;
    const nodes = [
      el("h2", "", "本轮还有 " + state.pending + " 张"),
      el("p", "", '请回到 Codex 说 "下一轮". 这里会自动显示新稿.'),
    ];
    if (state.cancel)
      nodes.push(
        button("取消准备", async () => {
          await api("cancel", { rev, op: op() });
          $("dialog").close();
          await refresh();
        }),
      );
    return modal(...nodes);
  }
  const preview = await api("scope", { expand });
  const nodes = [
    el("h2", "", "核对下一轮 · " + preview.cards.length + " 张"),
    el(
      "p",
      "",
      expand
        ? "含未留意见的原卡和待审阅稿, 跳过已通过和保留的卡."
        : "仅处理已留逐卡意见的卡片.",
    ),
  ];
  if (state.common.trim())
    nodes.push(
      el("pre", "", state.common),
      button(expand ? "恢复默认范围" : "扩大至所有未通过且未保留的卡", () =>
        prepare(!expand),
      ),
    );
  const list = el("ol");
  for (const c of preview.cards)
    list.append(
      el(
        "li",
        c.error ? "error" : "",
        "#" + c.id + " " + c.title + " " + c.error,
      ),
    );
  nodes.push(
    list,
    button(
      "确认准备",
      async () => {
        try {
          await api("prepare", { expand, token: preview.token, op: op() });
          $("dialog").close();
          toast('已准备. 请回到 Codex 说 "下一轮".');
          await refresh();
        } catch (e) {
          $("dialog").close();
          throw e;
        }
      },
      "primary",
      !preview.cards.length || preview.cards.some((c) => c.error),
    ),
  );
  modal(...nodes);
}
$("#prepare").onclick = () => prepare().catch((e) => toast(e.message));
new ResizeObserver(() =>
  document.documentElement.style.setProperty(
    "--offset",
    $("header").offsetHeight + 10 + "px",
  ),
).observe($("header"));
async function poll() {
  try {
    await refresh();
  } catch (e) {
    $("#network").textContent = "连接中断 · " + e.message;
  }
  setTimeout(poll, 1500);
}
poll();
