// Run in a disposable npm project (see anki-cases.md), outside the skill.
const fs = require("node:fs"),
  path = require("node:path");
const { createHash } = require("node:crypto");
const modules = path.resolve("node_modules");
const dest = path.resolve(__dirname, "../anki-refine/web/vendor-v1");
fs.mkdirSync(path.join(dest, "fonts"), { recursive: true });
const manifest = { packages: {}, files: {} };
function asset(name, bytes) {
  fs.writeFileSync(path.join(dest, name), bytes);
  manifest.files[name] = createHash("sha256").update(bytes).digest("hex");
}
for (const [file, name] of Object.entries({
  "mermaid/dist/mermaid.min.js": "mermaid.js",
  "marked/marked.min.js": "marked.js",
  "katex/dist/katex.min.js": "katex.js",
  "katex/dist/katex.min.css": "katex.css",
  "highlight.js/styles/github-dark.min.css": "highlight.css",
}))
  asset(name, fs.readFileSync(path.join(modules, file)));
for (const name of fs
  .readdirSync(path.join(modules, "katex/dist/fonts"))
  .sort())
  if (name.endsWith(".woff2"))
    asset(
      "fonts/" + name,
      fs.readFileSync(path.join(modules, "katex/dist/fonts", name)),
    );
const source = ["verilog", "python", "javascript", "cpp", "bash", "json"].map(
  (lang) =>
    "hljs.registerLanguage('" +
    lang +
    "', require('highlight.js/lib/languages/" +
    lang +
    "'))",
);
asset(
  "highlight.js",
  require(path.join(modules, "esbuild")).buildSync({
    stdin: {
      contents: [
        "const hljs=require('highlight.js/lib/core')",
        ...source,
        "window.hljs=hljs",
      ].join(";\n"),
      resolveDir: process.cwd(),
    },
    write: false,
    bundle: true,
    minify: true,
  }).outputFiles[0].contents,
);
const notices = [];
for (const [dir, pkg] of Object.entries(
  require(path.resolve("package-lock.json")).packages,
)) {
  if (!dir || /node_modules\/(@esbuild|esbuild|playwright|fsevents)/.test(dir))
    continue;
  if (!pkg.resolved.startsWith("https://registry.npmjs.org/") || !pkg.integrity)
    throw Error(dir);
  if (!fs.existsSync(dir)) continue;
  const name = dir.replace(/^node_modules\//, "") + "@" + pkg.version;
  manifest.packages[name] = [pkg.license, pkg.integrity];
  for (const file of fs
    .readdirSync(dir)
    .filter((f) => /^(license|notice|copying)(\.|$)/i.test(f))) {
    const body = fs
      .readFileSync(path.join(dir, file), "utf8")
      .trim()
      .replace(/[ \t]+\r?\n/g, "\n")
      .replaceAll("\r\n", "\n");
    notices.push(name + " / " + file + "\n\n" + body);
  }
}
asset("NOTICES.txt", notices.join("\n\n----\n\n") + "\n");
fs.writeFileSync(
  path.join(dest, "manifest.json"),
  JSON.stringify(manifest, null, 2) + "\n",
);
