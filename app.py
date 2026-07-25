import os
import re
import markdown
import yaml
from flask import Flask, session, redirect, url_for, render_template_string

app = Flask(__name__)
app.secret_key = "demo-key"

CONTENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "content")


def parse_frontmatter(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()

    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            _, meta_raw, body = parts
            meta = yaml.safe_load(meta_raw) or {}
            return meta, body.lstrip("\n")

    return {}, text


def author_from_filename(filename: str) -> str:
    base = os.path.splitext(filename)[0]
    base = re.sub(r"^[0-9]+[-_]*", "", base)
    base = base.replace("-", " ").replace("_", " ").strip()
    return base.title() if base else "Unknown"


def load_debates():
    debates = {}
    if not os.path.isdir(CONTENT_DIR):
        return debates

    for slug in sorted(os.listdir(CONTENT_DIR)):
        debate_dir = os.path.join(CONTENT_DIR, slug)
        if not os.path.isdir(debate_dir):
            continue

        meta = {}
        meta_path = os.path.join(debate_dir, "_debate.md")
        if os.path.isfile(meta_path):
            meta, _ = parse_frontmatter(meta_path)

        title = meta.get("title", slug.replace("-", " ").title())
        participants = meta.get("participants", [])
        price = meta.get("price", "$5/mo")

        rounds = []
        for fname in sorted(os.listdir(debate_dir)):
            if fname == "_debate.md" or not fname.endswith(".md"):
                continue
            meta, body = parse_frontmatter(os.path.join(debate_dir, fname))
            author = meta.get("author") or author_from_filename(fname)
            html = markdown.markdown(body.strip())
            rounds.append({"author": author, "content": html})

        debates[slug] = {
            "title": title,
            "participants": participants,
            "price": price,
            "rounds": rounds,
        }

    return debates


def is_subscribed(debate_id: str) -> bool:
    return debate_id in session.get("subscribed", [])


PAGE = """
<!doctype html>
<html>
<head>
<title>DebateStack</title>
<style>
  body { font-family: -apple-system, sans-serif; max-width: 640px; margin: 40px auto; padding: 0 20px; color: #222; }
  a { color: #b5482a; text-decoration: none; }
  h1 { font-size: 1.6em; }
  .debate-card { border: 1px solid #e3e3e3; border-radius: 10px; padding: 16px 20px; margin-bottom: 14px; }
  .participants { color: #666; font-size: 0.9em; margin-bottom: 6px; }
  .round { border-left: 3px solid #ddd; padding-left: 14px; margin: 18px 0; }
  .round .author { font-weight: 600; margin-bottom: 4px; }
  .round p { margin: 0.4em 0; }
  .locked { position: relative; filter: blur(3.5px); user-select: none; pointer-events: none; }
  .paywall { border: 2px dashed #b5482a; border-radius: 10px; padding: 18px; text-align: center; margin-top: 10px; }
  .paywall button { background: #b5482a; color: white; border: none; padding: 10px 18px; border-radius: 6px; font-size: 1em; cursor: pointer; }
  .badge { display: inline-block; background: #eaf7ea; color: #1e7d1e; padding: 2px 8px; border-radius: 20px; font-size: 0.8em; }
  form { display: inline; }
</style>
</head>
<body>
{{ body|safe }}
</body>
</html>
"""


@app.route("/")
def index():
    debates = load_debates()
    cards = ""
    for slug, d in debates.items():
        status = (
            '<span class="badge">Subscribed</span>'
            if is_subscribed(slug)
            else f'<span style="color:#888">{d["price"]}</span>'
        )
        cards += f"""
        <div class="debate-card">
          <h2><a href="{url_for('debate', debate_id=slug)}">{d['title']}</a></h2>
          <div class="participants">{' vs '.join(d['participants'])}</div>
          {status}
        </div>
        """
    if not debates:
        cards = "<p>No debates found. Add a folder under <code>content/</code>.</p>"
    body = f"<h1>Debate Stack</h1><p>Subscribe to the debate, not the writer.</p>{cards}"
    return render_template_string(PAGE, body=body)


@app.route("/debate/<debate_id>")
def debate(debate_id):
    debates = load_debates()
    d = debates.get(debate_id)
    if not d:
        return "Debate not found", 404

    subscribed = is_subscribed(debate_id)
    rounds_html = ""
    for i, r in enumerate(d["rounds"]):
        free = i == 0  # first round always free
        css_class = "" if (free or subscribed) else ' class="locked"'
        rounds_html += f"""
        <div class="round">
          <div class="author">{r['author']}</div>
          <div{css_class}>{r['content']}</div>
        </div>
        """

    if not subscribed:
        paywall = f"""
        <div class="paywall">
          <p>Subscribe to unlock every round of this debate - {d['price']}</p>
          <form method="post" action="{url_for('subscribe', debate_id=debate_id)}">
            <button type="submit">Subscribe ({d['price']}) - mock payment</button>
          </form>
        </div>
        """
    else:
        paywall = f"""
        <form method="post" action="{url_for('unsubscribe', debate_id=debate_id)}">
          <button type="submit">Unsubscribe (for demo purposes)</button>
        </form>
        """

    body = f"""
    <p><a href="{url_for('index')}">&larr; all debates</a></p>
    <h1>{d['title']}</h1>
    <div class="participants">{' vs '.join(d['participants'])}</div>
    {rounds_html}
    {paywall}
    """
    return render_template_string(PAGE, body=body)


@app.route("/subscribe/<debate_id>", methods=["POST"])
def subscribe(debate_id):
    if debate_id not in load_debates():
        return "Debate not found", 404
    subscribed = set(session.get("subscribed", []))
    subscribed.add(debate_id)
    session["subscribed"] = list(subscribed)
    return redirect(url_for("debate", debate_id=debate_id))


@app.route("/unsubscribe/<debate_id>", methods=["POST"])
def unsubscribe(debate_id):
    subscribed = set(session.get("subscribed", []))
    subscribed.discard(debate_id)
    session["subscribed"] = list(subscribed)
    return redirect(url_for("debate", debate_id=debate_id))


if __name__ == "__main__":
    app.run(debug=True)