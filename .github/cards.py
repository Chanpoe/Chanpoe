"""Build public aggregate cards using the authenticated owner's GitHub data."""
import os
import json
import urllib.request
from collections import Counter
from pathlib import Path
from html import escape
from xml.etree import ElementTree

QUERY = """
query($after: String) {
  viewer {
    login
    contributionsCollection {
      totalCommitContributions totalIssueContributions
      totalPullRequestContributions totalPullRequestReviewContributions
    }
    repositories(first:50, after:$after, ownerAffiliations:OWNER, isFork:false) {
      pageInfo {hasNextPage endCursor}
      nodes {
        name isPrivate
        languages(first:100) { totalCount edges {size node {name color}} }
      }
    }
  }
}
"""


def collect():
    sizes, colors = Counter(), {}
    cursor, private = None, False
    while True:
        payload = json.dumps(dict(query=QUERY, variables=dict(after=cursor))).encode()
        req = urllib.request.Request("https://api.github.com/graphql", payload,
            {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as response:
            result = json.load(response)
        if result.get("errors"):
            raise RuntimeError("GitHub query failed. Check token access.")
        viewer = result["data"]["viewer"]
        if viewer["login"].lower() != "chanpoe":
            raise RuntimeError("Unexpected token owner")
        page = viewer["repositories"]
        for repo in page["nodes"]:
            if repo["name"].lower() in {"chanpoe.github.io", "chanpoe"}:
                continue
            private |= repo["isPrivate"]
            langs = repo["languages"]
            if langs["totalCount"] != len(langs["edges"]):
                raise RuntimeError("Incomplete language data")
            for edge in langs["edges"]:
                name = edge["node"]["name"]
                sizes[name] += edge["size"]
                colors[name] = edge["node"]["color"] or "#8994a3"
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    if not private or not sum(sizes.values()):
        raise RuntimeError("Missing private repository access or language data")
    return viewer["contributionsCollection"], sizes, colors


def label(x, y, value, style="", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(str(value))}</text>'


def save(name, title, body):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="180" viewBox="0 0 400 180">
<title>{title}</title>
<style>
text {{font: 14px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#364152}}
.heading {{font-size:18px;font-weight:650;fill:#0969da}}
.number {{font-weight:600;font-variant-numeric:tabular-nums}}
.sub {{font-size:12px;fill:#59636e}}
@media (prefers-color-scheme: dark) {{
text {{fill:#e6edf3}} .heading {{fill:#58a6ff}} .sub {{fill:#a1acb9}}
}}
</style>
{label(16, 30, title, "heading")}
{body}
</svg>
"""
    ElementTree.fromstring(svg)
    Path("assets").mkdir(exist_ok=True)
    Path("assets", name + ".svg").write_text(svg, encoding="utf-8", newline="\n")


def render(activity, sizes, colors):
    rows = [("Commits", "Commit"), ("Pull requests", "PullRequest"),
            ("Issues", "Issue"), ("Code reviews", "PullRequestReview")]
    stats = [label(384, 29, "Past year", "sub", "end")]
    for i, (title, key) in enumerate(rows):
        y = 64 + i * 31
        count = activity[f"total{key}Contributions"]
        stats.extend([label(16, y, title), label(384, y, f"{count:,}", "number", "end")])
    save("stats", "GitHub activity", "\n".join(stats))

    total = sum(sizes.values())
    parts = sizes.most_common()
    if len(parts) > 6:
        parts = parts[:5] + [("Other", sum(v for _, v in parts[5:]))]
    chart = ['<clipPath id="bar"><rect x="16" y="52" width="368" height="10" rx="5"/></clipPath>']
    offset = 16
    for i, (name, amount) in enumerate(parts):
        share = amount / total
        width = 368 * share
        color = colors.get(name, "#8994a3")
        chart.append(f'<rect clip-path="url(#bar)" x="{offset:.3f}" y="52" width="{width:.3f}" height="10" fill="{color}"/>')
        offset += width
        x, y = 22 + (i % 2) * 194, 95 + (i // 2) * 31
        chart.append(f'<circle cx="{x}" cy="{y-5}" r="5" fill="{color}"/>')
        chart.extend([label(x+12, y, name), label(x+168, y, f"{share:.1%}", "number", "end")])
    save("languages", "Most used languages", "\n".join(chart))


if __name__ == "__main__":
    render(*collect())
