"""Build handshape-showcase.html: index.html with styles, scripts and images inlined, so it opens by double-click."""
import base64
s = open("index.html").read()
R = "node_modules/reveal.js/dist/"
for name in ("reset.css", "reveal.css", "theme/black.css"):
    s = s.replace(f'<link rel="stylesheet" href="{R}{name}">', "<style>\n" + open(R + name).read() + "\n</style>")
s = s.replace(f'<script src="{R}reveal.js"></script>', "<script>\n" + open(R + "reveal.js").read().replace("</script>", "<\\/script>") + "\n</script>")
s = s.replace('<script src="node_modules/reveal.js/dist/plugin/notes.js"></script>\n', "").replace(", plugins: [RevealNotes]", "")
for img in ("logo.png", "how-to-sign.png", "app-screenshot.png"):
    s = s.replace(f'src="{img}"', 'src="data:image/png;base64,' + base64.b64encode(open(img, "rb").read()).decode() + '"')
assert "node_modules" not in s
open("handshape-showcase.html", "w").write(s)
