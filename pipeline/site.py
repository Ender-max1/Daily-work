"""Regenerate library.json entries (optional add), index.html and README.md from library.json + queue.json.

Usage: python pipeline/site.py [--add <story.json>]
"""
import json, os, sys, subprocess, html, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GH = "https://github.com/Ender-max1/Daily-work/blob/claude/itt-studio"


def load(p, default):
    p = os.path.join(ROOT, p)
    return json.load(open(p)) if os.path.exists(p) else default


def add(story_path):
    S = json.load(open(story_path))
    sid = S["id"]
    mp4 = os.path.join(ROOT, "videos", sid, "final.mp4")
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4]))
    lib = load("library.json", [])
    lib = [e for e in lib if e["id"] != sid]
    lib.append({"id": sid, "title": S["title"], "logline": S["logline"], "tone": S.get("tone", ""),
                "duration_s": round(dur, 1), "size_mb": round(os.path.getsize(mp4) / 1e6, 2),
                "path": f"videos/{sid}/final.mp4", "thumb": f"videos/{sid}/thumb.jpg",
                "date": datetime.date.today().isoformat()})
    json.dump(lib, open(os.path.join(ROOT, "library.json"), "w"), indent=1)


def build():
    lib = load("library.json", [])
    q = load("queue.json", [])
    cards = []
    for e in sorted(lib, key=lambda e: e["id"]):
        cards.append(f"""<article class="card">
<video controls preload="metadata" playsinline poster="{e['thumb']}" src="{e['path']}"></video>
<h2>{html.escape(e['title'])}</h2>
<p class="tone">{html.escape(e.get('tone', ''))} · {e['duration_s']} s · {e['size_mb']} MB · {e['date']}</p>
<p>{html.escape(e['logline'])}</p>
<p><a href="{e['path']}" download>Download MP4</a> · <a href="videos/{e['id']}/report.md">Report</a> · <a href="stories/{e['id']}.json">Screenplay</a></p>
</article>""")
    rows = "\n".join(f"<tr><td>{html.escape(x['id'])}</td><td>{html.escape(x['title'])}</td><td><span class='st {x['status']}'>{x['status']}</span></td><td>{html.escape(x.get('logline', ''))}</td><td>{html.escape(x.get('notes', ''))}</td></tr>" for x in q)
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>In This Town Studio</title>
<style>
:root{{--bg:#f6f5f2;--fg:#1d1c1a;--card:#ffffff;--muted:#6b6860;--line:#e2dfd8;--accent:#c2410c}}
@media (prefers-color-scheme: dark){{:root{{--bg:#14140f;--fg:#ecebe6;--card:#1f1f1a;--muted:#a3a097;--line:#34332c;--accent:#fb923c}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:24px 16px}}h1{{margin:0 0 4px}}.sub{{color:var(--muted);margin:0 0 24px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px}}
.card video{{width:100%;aspect-ratio:9/16;background:#000;border-radius:8px}}
.card h2{{font-size:1.05rem;margin:10px 0 4px}}.tone{{color:var(--muted);font-size:.85rem;margin:0}}
a{{color:var(--accent)}}table{{width:100%;border-collapse:collapse;margin-top:12px;font-size:.92rem}}
td,th{{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}}
.tablewrap{{overflow-x:auto}}.st{{padding:2px 8px;border-radius:99px;border:1px solid var(--line);font-size:.8rem}}
.st.done{{color:#15803d}}.st.failed{{color:#b91c1c}}.st.rendering{{color:#a16207}}
</style></head><body><main>
<h1>In This Town Studio</h1>
<p class="sub">Original blocky-avatar vertical shorts, made end-to-end by an automated pipeline. {len(lib)} finished · updated {datetime.date.today().isoformat()}</p>
<section class="grid">
{chr(10).join(cards) if cards else '<p>No finished videos yet.</p>'}
</section>
<h2 style="margin-top:36px">Production queue</h2>
<div class="tablewrap"><table><thead><tr><th>ID</th><th>Title</th><th>Status</th><th>Logline</th><th>Notes</th></tr></thead><tbody>
{rows}
</tbody></table></div>
</main></body></html>
"""
    open(os.path.join(ROOT, "index.html"), "w").write(page)
    # README
    tbl = "\n".join(f"| [{e['title']}]({e['path']}) | {e.get('tone', '')} | {e['duration_s']} s | {e['size_mb']} MB | {e['logline']} | [report](videos/{e['id']}/report.md) |" for e in sorted(lib, key=lambda e: e["id"]))
    qtbl = "\n".join(f"| {x['id']} | {x['title']} | {x['status']} |" for x in q)
    readme = open(os.path.join(ROOT, "pipeline", "README_template.md")).read()
    readme = readme.replace("{{LIBRARY}}", tbl or "| (none yet) | | | | | |").replace("{{QUEUE}}", qtbl).replace("{{N}}", str(len(lib)))
    open(os.path.join(ROOT, "README.md"), "w").write(readme)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--add":
        add(sys.argv[2])
    build()
