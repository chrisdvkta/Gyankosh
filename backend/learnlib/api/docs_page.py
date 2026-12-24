"""A small API reference that needs no internet: it lists what is in /api/openapi.json."""

DOCS_PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>API reference</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#222;background:#fff}
summary{cursor:pointer;padding:.4rem 0}code{font-family:ui-monospace,monospace}
b{display:inline-block;min-width:5rem;font-family:ui-monospace,monospace}
pre{background:#f4f4f4;padding:1rem;overflow:auto}
@media(prefers-color-scheme:dark){body{color:#ddd;background:#181818}pre{background:#242424}a{color:#9cf}}
</style>
<h1>API reference</h1>
<p>The full description is in <code>docs/API.md</code>. Machine-readable: <a href="openapi.json">openapi.json</a></p>
<main></main>
<script>
fetch("openapi.json").then(r => r.json()).then(spec => {
  const main = document.querySelector("main");
  const add = (parent, tag, text) => {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    return parent.appendChild(e);
  };
  const resolve = s => {
    const name = s && s.$ref && s.$ref.split("/").pop();
    return name ? spec.components.schemas[name] : s;
  };
  for (const [path, methods] of Object.entries(spec.paths)) for (const [method, op] of Object.entries(methods)) {
    const box = add(main, "details"), head = add(box, "summary");
    add(head, "b", method.toUpperCase());
    add(head, "code", path);
    if (op.description) add(box, "p", op.description);
    for (const p of op.parameters || []) add(box, "p", `${p.in}: ${p.name}${p.required ? " (required)" : ""}`);
    const body = op.requestBody && op.requestBody.content["application/json"];
    if (body) add(box, "pre", JSON.stringify(resolve(body.schema), null, 2));
  }
});
</script>
</html>
"""
