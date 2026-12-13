"""One HTML document that can be read, printed and passed on without ACO."""
import html
import re

from ..pkg import times

STYLE = """body{font:15px/1.5 "Segoe UI","Microsoft YaHei UI",sans-serif;color:#12202a;max-width:860px;margin:40px auto;padding:0 24px}
h1{font-size:26px;line-height:1.25;margin:0 0 12px}h2{font-size:18px;margin:28px 0 8px;border-bottom:1px solid #d6dde1;padding-bottom:4px}
ul{margin:0;padding-left:20px}li{margin:3px 0;overflow-wrap:anywhere}.facts{background:#f5f7f8;border-radius:6px;padding:12px 16px;margin:0 0 20px}
.facts p{margin:2px 0}.facts .simulated{font-weight:600}@media print{body{margin:0;max-width:none}h2{break-after:avoid}li{break-inside:avoid}}"""


def file_name(arguments):
    return re.sub("[^a-z0-9-]+", "-", "-".join(["aco", *map(str, arguments)]).lower()).strip("-") + ".html"


def document(t, lines, arguments, person):
    """lines: (level, text); the first line is the title, level 0 a heading and everything else an entry."""
    (_, title), parts, is_open = lines[0], [], False
    for level, text in lines[1:]:
        if level and not is_open or is_open and not level:
            parts.append("</ul>" if is_open else "<ul>")
            is_open = not is_open
        text = html.escape(text.rstrip(":：") if not level else text)
        parts.append(f"<li style=\"margin-left:{(level - 1) * 20}px\">{text}</li>" if level else f"<h2>{text}</h2>")
    facts = [t("web.export_simulated"), t("web.export_time", time=times.utc_now(), person=person),
             t("web.export_source", command=" ".join(map(str, arguments)))]
    return f"""<!DOCTYPE html>
<html lang="{t.tag}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="facts"><p class="simulated">{html.escape(facts[0])}</p><p>{html.escape(facts[1])}</p><p>{html.escape(facts[2])}</p></div>
{"".join(parts)}{"</ul>" if is_open else ""}
</body></html>
"""
