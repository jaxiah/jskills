// Run with node tests/test_anki_render.cjs. Uses the shipped Markdown and math engines.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const page = vm.createContext({ IntersectionObserver: class {} });
page.window = page;
for (const file of [
  "vendor-v1/marked.js",
  "vendor-v1/katex.js",
  "vendor-v1/highlight.js",
  "render.js",
]) {
  vm.runInContext(
    fs.readFileSync(__dirname + "/../anki-refine/web/" + file, "utf8"),
    page,
  );
}
function render(group, reveal) {
  const article = { querySelectorAll: () => [] };
  const front = [
    "$1 + {{c1::2}} = 3$",
    "$$\\frac{ {{c1::12::pair}} }{ {{c2::4}} } = 3$$",
    "$\\sqrt{ {{c1::\\frac{9}{16}}} }$",
    "$x^2$",
    "$\\frac{{{c1::51}}}{3}$",
    "`$1 + {{c1::2}}$`",
    "```text\n$1 + {{c1::2}}$\n```",
  ].join("\n\n");
  page.markdown(article, { title: "Formula", front, back: "" }, group, reveal);
  assert(!article.innerHTML.includes('class="problem"'));
  assert(article.innerHTML.includes("<code>$1 + {{c1::2}}$</code>"));
  assert(article.innerHTML.includes('class="hljs">$1 + {{c1::2}}$'));
  return Array.from(
    article.innerHTML.matchAll(
      /<annotation encoding="application\/x-tex">([^<]*)<\/annotation>/g,
    ),
    (m) => m[1],
  );
}
const first = render(1, false);
assert.equal(first.length, 5);
assert.doesNotMatch(first[0], /2|c1::/);
assert.doesNotMatch(first[1], /12|c1::|c2::/);
assert.match(first[1], /pair/);
assert.match(first[1], /4/);
assert.doesNotMatch(first[2], /9|16/);
assert.equal(first[3], "x^2");
assert.doesNotMatch(first[4], /51/);
assert.equal(render(1, true)[4], "\\frac{51}{3}");
assert.equal(render(1, true)[0], "1 + 2 = 3");
const second = render(2, false);
assert.equal(second[0], "1 + 2 = 3");
assert.match(second[1], /12/);
assert.doesNotMatch(second[1], /4|c2::/);
assert.match(render(2, true)[1], /4/);
console.log(
  "Formula Cloze, hints, groups, ordinary math and literal code passed",
);
