// All three views use the same parser and media resolver. Never interpret note HTML.
const escapeText = (text) =>
  text.replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const failure = (message, raw) =>
  '<span class="problem">' +
  escapeText(message) +
  "<code>" +
  escapeText(raw) +
  "</code></span>";
const imageCache = new Map();
const graphCache = new Map();
let graphId = 0;
async function media(key) {
  if (!imageCache.has(key)) {
    imageCache.set(
      key,
      fetch("/image/" + key, { headers: auth }).then(async (response) => {
        if (!response.ok) throw Error("图片不可用, 请重新核对路径");
        return URL.createObjectURL(await response.blob());
      }),
    );
  }
  return imageCache.get(key);
}
async function graph(text) {
  if (!graphCache.has(text)) {
    if (
      /%%\{|^\s*---|<\s*(img|script|foreignObject)|(?:https?:|data:|javascript:|url\s*\()/im.test(
        text,
      )
    )
      throw Error("图中包含不支持的配置或外部资源");
    if (!window.mermaid) {
      if (!window.loadingGraph)
        window.loadingGraph = new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = "/vendor-v1/mermaid.js";
          script.onload = () => {
            mermaid.initialize({
              startOnLoad: false,
              securityLevel: "strict",
              suppressErrorRendering: true,
              theme: "neutral",
              flowchart: { htmlLabels: false },
              fontFamily: "Microsoft YaHei, sans-serif",
            });
            resolve();
          };
          script.onerror = () => reject(Error("Mermaid 未能加载"));
          document.head.append(script);
        });
      await window.loadingGraph;
    }
    if (!graphCache.has(text)) {
      graphCache.set(
        text,
        mermaid
          .render("diagram" + ++graphId, text)
          .then(({ svg }) =>
            URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" })),
          ),
      );
    }
  }
  return graphCache.get(text);
}
function inline(name, start, regex, render) {
  return {
    name,
    level: "inline",
    start: (src) => src.indexOf(start),
    tokenizer(src) {
      const m = regex.exec(src);
      if (m) return { type: name, raw: m[0], m };
    },
    renderer: render,
  };
}

// Resolve deletions before KaTeX builds either visible HTML or MathML.
// Count TeX braces so a closing argument after a deletion stays in the formula.
function formulaText(source, group, reveal) {
  if (!group) return source;
  const opening = /(?<!\\)\{\{c([1-9]\d*)::/g;
  let result = "",
    start = 0,
    match;
  while ((match = opening.exec(source))) {
    let depth = 0;
    for (let i = opening.lastIndex; i < source.length; i++) {
      if (source[i] === "\\") {
        i++;
        continue;
      }
      if (source[i] === "{") depth++;
      if (source[i] !== "}") continue;
      if (depth) {
        depth--;
        continue;
      }
      if (source[i + 1] !== "}") continue;
      const content = source.slice(opening.lastIndex, i);
      const separator = content.indexOf("::");
      const answer = separator < 0 ? content : content.slice(0, separator);
      const hint = separator < 0 ? "..." : content.slice(separator + 2);
      result += source.slice(start, match.index);
      result +=
        +match[1] === group && !reveal
          ? "\\text{[" + hint.replace(/[{}%&#_$]/g, "\\$&") + "]}"
          : answer;
      start = opening.lastIndex = i + 2;
      break;
    }
  }
  return result + source.slice(start);
}

function markdown(container, parts, group, reveal) {
  const jobs = [];
  function picture(raw, name, size, diagram = false) {
    const asset = parts.images[decodeURIQuiet(name)];
    if (!diagram && !asset?.key)
      return failure(asset?.error || "未找到图片", raw);
    const n = jobs.push(async (node) => {
      try {
        const src = await (diagram ? graph(name) : media(asset.key));
        if (!node.isConnected) return;
        const image = new Image();
        image.alt = diagram ? "Mermaid 图" : name;
        image.src = src;
        if (size || diagram) image.width = diagram ? 1050 : Number(size);
        await image.decode();
        if (!node.isConnected) return;
        node.replaceChildren(image);
        node.onclick = () => zoom(src, image.alt);
      } catch (e) {
        if (node.isConnected)
          node.outerHTML = failure(
            (diagram ? "Mermaid" : "图片") + " · " + e.message,
            raw,
          );
      }
    });
    return (
      '<button type="button" class="figure" data-index="' +
      (n - 1) +
      '" title="放大图片">载入图片...</button>'
    );
  }
  function decodeURIQuiet(value) {
    try {
      return decodeURIComponent(value);
    } catch {
      return value;
    }
  }
  const renderer = {
    html: ({ text }) => escapeText(text),
    link({ tokens }) {
      return this.parser.parseInline(tokens);
    },
    image: ({ raw, href }) => picture(raw, href),
    code({ raw, text, lang = "" }) {
      const name = lang.split(/\s/)[0];
      if (name === "mermaid") return picture(raw, text, 0, true);
      const code = hljs.getLanguage(name)
        ? hljs.highlight(text, { language: name }).value
        : escapeText(text);
      return '<pre><code class="hljs">' + code + "</code></pre>";
    },
  };
  const md = new marked.Marked({
    renderer,
    extensions: [
      inline(
        "wiki",
        "![[",
        /^!\[\[([^|\]\n]+)(?:\|(\d+)(?:x\d+)?)?\]\]/,
        ({ raw, m }) => picture(raw, m[1], m[2]),
      ),
      inline("formula", "$", /^(\${1,2})([\s\S]+?)\1/, ({ raw, m }) => {
        const source = formulaText(m[2], group, reveal);
        try {
          return katex.renderToString(source, {
            displayMode: m[1].length === 2,
            trust: false,
            strict: "ignore",
          });
        } catch (e) {
          return failure(e.message, m[1] + source + m[1]);
        }
      }),
      inline(
        "cloze",
        "{{c",
        /^\{\{c([1-9]\d*)::([\s\S]+?)(?:::(.*?))?\}\}(?!\})/,
        ({ raw, m }) => {
          if (!group) return escapeText(raw);
          if (+m[1] !== group) return md.parseInline(m[2]);
          return (
            "<mark>" +
            (reveal
              ? md.parseInline(m[2])
              : "[" + escapeText(m[3] || "...") + "]") +
            "</mark>"
          );
        },
      ),
    ],
  });
  try {
    const front =
      "<h3>" + md.parseInline(parts.title) + "</h3>" + md.parse(parts.front);
    const back = parts.back
      ? "<h5>" +
        (group ? "Back Extra" : "Back") +
        "</h5>" +
        md.parse(parts.back)
      : "";
    container.innerHTML = "<h5>Front</h5>" + front + back;
    container
      .querySelectorAll(".figure")
      .forEach((node) => jobs[node.dataset.index](node));
  } catch (e) {
    container.innerHTML = failure(
      e.message,
      [parts.title, parts.front, parts.back].join("\n"),
    );
  }
}

const visible = new IntersectionObserver(
  (entries) => {
    for (const { target, isIntersecting } of entries)
      if (isIntersecting) {
        visible.unobserve(target);
        target.load();
      }
  },
  { rootMargin: "450px" },
);
const partsCache = new Map();
function renderCard(parent, c, text, raw) {
  if (raw) return parent.replaceChildren(el("pre", "source", text));
  const box = el("div", "paper");
  parent.replaceChildren(box);
  box.load = async () => {
    try {
      const key = c.id + "\n" + text;
      if (!partsCache.has(key)) {
        const parts = await api("render", { id: c.id, text });
        if (partsCache.size > 250) partsCache.clear();
        partsCache.set(key, parts);
      }
      if (!box.isConnected) return;
      const parts = partsCache.get(key);
      const article = el("div", "markdown");
      let group = parts.groups[0],
        reveal = false;
      if (group) {
        const nav = el("div", "tools");
        function update() {
          nav.replaceChildren(
            ...parts.groups.map((n) =>
              button(
                "c" + n,
                () => {
                  group = n;
                  reveal = false;
                  update();
                },
                group === n ? "active" : "",
              ),
            ),
            button(reveal ? "遮挡答案" : "揭示答案", () => {
              reveal = !reveal;
              update();
            }),
          );
          markdown(article, parts, group, reveal);
        }
        box.append(nav, article);
        update();
      } else {
        box.append(article);
        markdown(article, parts);
      }
    } catch (e) {
      box.innerHTML = failure(e.message, text);
    }
  };
  visible.observe(box);
}
