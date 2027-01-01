from pathlib import Path
import sys

src = Path(__file__).parent
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
html = (src / "index.html").read_text(encoding="utf8")
html = html.replace("<!-- THREE -->", "<!--\n"+(src/"Three-LICENSE.txt").read_text(encoding="utf8")+"\n-->")
for x in ("risk", "model", "data", "rig.min", "view", "app", "audit", "buyer", "plan", "workflow"):
    html = html.replace(
        f'<script src="{x}.js"></script>',
        "<script>\n" + (src / (x + ".js")).read_text(encoding="utf8") + "\n</script>",
    )
(out / "IL-GRIP.html").write_text(html, encoding="utf8")
