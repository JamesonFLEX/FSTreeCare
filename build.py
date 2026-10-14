#!/usr/bin/env python3
"""Build the shipped index.html from src.html.

1. Inject the client logo.
2. Strip comments from the CSS and JS.
3. Add the domain lock to the script.
4. Pack <style>, <body> markup and the module script into one XOR + base64
   payload, unpacked at runtime by a tiny loader. Head metadata, the import
   map and preload hints stay plain so the page still loads fast and keeps
   its link preview.
"""
import base64, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "src.html"), encoding="utf-8").read()
logo = open(os.path.join(HERE, "logo.svg"), encoding="utf-8").read()
logo = re.sub(r"<\?xml[^>]*\?>", "", logo)
logo = re.sub(r"<!DOCTYPE[^>]*>", "", logo, flags=re.S).strip()
src = src.replace("<!--LOGO-->", logo)

# Hosts the page is licensed to run on ('' covers a file opened locally).
ALLOWED = ["jamesonflex.github.io", "fstreecare.com", "www.fstreecare.com", "localhost", "127.0.0.1", ""]

style = re.search(r"<style>(.*?)</style>", src, re.S).group(1)
body = re.search(r"<body>(.*?)</body>", src, re.S).group(1)
script = re.search(r'<script type="module">(.*?)</script>', body, re.S).group(1)
markup = body.replace(re.search(r'<script type="module">.*?</script>', body, re.S).group(0), "")

# --- light minification: comments and indentation only (safe on this source) ---
style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
style = re.sub(r"\s*\n\s*", "", style)
script = re.sub(r"/\*[\s\S]*?\*/", "", script)             # block comments (none sit inside strings here)
script = re.sub(r"(?m)^\s*//[^\n]*\n", "", script)           # whole-line // comments only
script = re.sub(r"(?m)^[ \t]+", "", script)
markup = re.sub(r"<!--(?!LOGO).*?-->", "", markup, flags=re.S)
markup = re.sub(r">\s+<", "><", markup)

lock = (
    "{const OK=%s;if(/^https?:$/.test(location.protocol)&&!OK.includes(location.hostname)){const d=document.createElement('div');"
    "d.style.cssText='position:fixed;inset:0;z-index:2147483647;background:#0a0f0b;color:#fff;display:flex;"
    "flex-direction:column;align-items:center;justify-content:center;gap:14px;text-align:center;padding:24px;"
    "font:500 15px/1.5 \"Space Grotesk\",system-ui,sans-serif';"
    "d.innerHTML='<span>This preview is not available on this site.</span>';"
    "document.body.appendChild(d);document.documentElement.style.overflow='hidden';throw new Error('unlicensed host')}}\n"
) % repr(ALLOWED).replace("'", '"')
script = lock + script

payload = ("<style>" + style + "</style>" + markup).encode("utf-8")
code = script.encode("utf-8")
rnd = random.Random(20261013)
key = bytes(rnd.randrange(1, 256) for _ in range(61))
xor = lambda b: bytes(c ^ key[i % len(key)] for i, c in enumerate(b))
p64 = base64.b64encode(xor(payload)).decode()
c64 = base64.b64encode(xor(code)).decode()
k64 = base64.b64encode(key).decode()

loader = (
    "<script>(()=>{const k=Uint8Array.from(atob('%s'),c=>c.charCodeAt(0)),"
    "u=s=>{const b=Uint8Array.from(atob(s),c=>c.charCodeAt(0));for(let i=0;i<b.length;i++)b[i]^=k[i%%k.length];"
    "return new TextDecoder().decode(b)};"
    "document.body.insertAdjacentHTML('afterbegin',u('%s'));"
    "const s=document.createElement('script');s.type='module';s.textContent=u('%s');document.body.appendChild(s)"
    "})()</script>"
) % (k64, p64, c64)

head = src[: src.index("<style>")] + src[src.index("</style>") + len("</style>"): src.index("<body>")]
out = head + "<body>" + loader + "</body>\n</html>\n"
open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(out)

# Self-check: payload round-trips and nothing readable leaked into the shipped file.
assert xor(base64.b64decode(p64)) == payload and xor(base64.b64decode(c64)) == code
for needle in ("Spring", "Flying Squirrel Tree Care, Inc.", "fstc1129", "ExtrudeGeometry"):
    assert needle not in out.split("<body>", 1)[1], needle
open(os.path.join(sys.argv[1] if len(sys.argv) > 1 else HERE, "unpacked-check.mjs"), "w").write(script)
print(f"index.html: {len(out)/1024:.0f} KB (payload {len(payload)/1024:.0f} KB markup, {len(code)/1024:.0f} KB script)")
