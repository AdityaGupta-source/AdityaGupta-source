"""Build the themed stats cards (assets/stats.svg, assets/langs.svg) from the GitHub API.

Run by .github/workflows/stats.yml every day. Needs GITHUB_TOKEN and GH_USER in the environment.
Only public repositories are counted.
"""
import html
import json
import os
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "AdityaGupta-source")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    contributionsCollection { totalCommitContributions totalPullRequestContributions
      totalIssueContributions contributionCalendar { totalContributions } }
    followers { totalCount }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } } } }
    }
  }
}
"""

SKIP_LANGS = {"Jupyter Notebook"}  # notebook output inflates byte counts


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def collect():
    after, repos, user = None, [], None
    while True:
        user = gql({"login": USER, "after": after})
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    langs = {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name in SKIP_LANGS:
                continue
            size, color = langs.get(name, (0, e["node"]["color"] or "#888"))
            langs[name] = (size + e["size"], color)
    cc = user["contributionsCollection"]
    return {
        "repos": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "followers": user["followers"]["totalCount"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "contribs": cc["contributionCalendar"]["totalContributions"],
    }, sorted(langs.items(), key=lambda kv: -kv[1][0])[:8]


HEAD = """<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{label}">
  <style>
    text {{ font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; }}
    .row {{ animation: rise .6s ease-out both; }}
    @keyframes rise {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
  </style>
  <rect x="1" y="1" width="{iw}" height="{ih}" rx="14" fill="#120709" stroke="#e63946" stroke-opacity=".7" stroke-width="1.5"/>
  <rect x="0" y="22" width="5" height="26" fill="#e63946"/>
  <text x="26" y="42" font-size="19" font-weight="800" fill="#e63946">{title}</text>
"""


def head(w, h, title, label):
    return HEAD.format(w=w, h=h, iw=w - 2, ih=h - 2, title=title, label=label)


def stats_card(s):
    year = datetime.now(timezone.utc).year
    rows = [
        ("⚔", f"Contributions ({year})", s["contribs"]),
        ("✦", f"Commits ({year})", s["commits"]),
        ("⛩", "Pull requests", s["prs"]),
        ("✎", "Issues", s["issues"]),
        ("🏯", "Public repos", s["repos"]),
        ("★", "Followers", s["followers"]),
    ]
    w, h = 420, 230
    out = [head(w, h, "Training Log", "GitHub stats")]
    for i, (icon, label, val) in enumerate(rows):
        y = 80 + i * 25
        out.append(
            f'  <g class="row" style="animation-delay:{i * 0.12:.2f}s">'
            f'<text x="28" y="{y}" font-size="14" fill="#e9c46a">{icon}</text>'
            f'<text x="52" y="{y}" font-size="14" fill="#cbbcae">{html.escape(label)}</text>'
            f'<text x="{w - 28}" y="{y}" font-size="15" font-weight="700" fill="#f5ebe0" text-anchor="end">{val:,}</text></g>'
        )
    out.append("</svg>\n")
    return "\n".join(out)


def langs_card(langs):
    w, h = 420, 230
    total = sum(v[0] for _, v in langs) or 1
    out = [head(w, h, "Weapons of Choice", "Top languages")]
    x, bar_w = 28, w - 56
    out.append(f'  <clipPath id="bar"><rect x="28" y="64" width="{bar_w}" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">')
    for name, (size, color) in langs:
        seg = bar_w * size / total
        out.append(f'<rect x="{x:.1f}" y="64" width="{seg + 0.5:.1f}" height="10" fill="{color}"/>')
        x += seg
    out.append("</g>")
    for i, (name, (size, color)) in enumerate(langs):
        col, row = i % 2, i // 2
        cx, cy = 34 + col * 190, 104 + row * 30
        out.append(
            f'  <g class="row" style="animation-delay:{i * 0.08:.2f}s">'
            f'<circle cx="{cx}" cy="{cy - 5}" r="5" fill="{color}"/>'
            f'<text x="{cx + 14}" y="{cy}" font-size="14" fill="#f5ebe0">{html.escape(name)}</text>'
            f'<text x="{cx + 170}" y="{cy}" font-size="13" fill="#cbbcae" text-anchor="end">{100 * size / total:.1f}%</text></g>'
        )
    out.append("</svg>\n")
    return "\n".join(out)


if __name__ == "__main__":
    stats, langs = collect()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_card(stats))
    with open(os.path.join(OUT, "langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_card(langs))
    print(json.dumps(stats), [l[0] for l in langs])
