"""Refreshes the auto-updated parts of the profile README.

Runs in GitHub Actions (see .github/workflows/update-readme.yml). It reads public data from the
GitHub API and rewrites only the text between <!-- NAME:START --> and <!-- NAME:END --> markers,
plus the generated cards in assets/auto/. Everything else in README.md is left alone.

Standard library only, so the workflow needs no installs.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USER = os.environ.get("GITHUB_USER", "SujanTheMagician")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
CARD_DIR = ROOT / "assets" / "auto"

LATEST_COUNT = 4
PR_COUNT = 12
ACTIVITY_COUNT = 8
# Repos that never appear in "Latest projects".
SKIP_REPOS = {USER.lower()}

GOLD = "#C8A032"
BLUE = "#64B4FF"
GREEN = "#34D399"
BG = "#10141B"
BORDER = "#232A36"
TEXT = "#E8ECF2"
MUTED = "#8B94A3"
SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"


# --------------------------------------------------------------------------- GitHub API

def api(path: str, params: dict | None = None):
    url = f"https://api.github.com{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "profile-readme-updater",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def nice_date(s: str) -> str:
    return parse_time(s).strftime("%d %b %Y")


# --------------------------------------------------------------------------- SVG cards

def wrap(text: str, width: int, lines: int) -> list[str]:
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}".strip()
        else:
            out.append(cur)
            cur = w
            if len(out) == lines:
                break
    if len(out) < lines and cur:
        out.append(cur)
    used = " ".join(out)
    if len(used) < len(" ".join(words)) and out:
        last = out[-1]
        out[-1] = (last[: width - 1].rstrip() if len(last) >= width else last).rstrip(".,;:") + "…"
    return out[:lines]


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def card_svg(index: int, repo: dict, chips: list[str]) -> str:
    name = repo["name"].replace("-", " ") if len(repo["name"]) > 22 else repo["name"]
    desc = repo.get("description") or "No description yet."
    desc = re.sub(r"\s+", " ", desc)
    lines = wrap(desc, 47, 2)
    stars = repo.get("stargazers_count", 0)
    forks = repo.get("forks_count", 0)
    label = f"{index:02d} · UPDATED {nice_date(repo['pushed_at']).upper()}"
    if stars:
        label += f" · ★ {stars}"
    if forks:
        label += f" · ⑂ {forks}"

    chip_svg, x = [], 24
    for chip in chips[:4]:
        w = round(len(chip) * 7.3 + 22)
        if x + w > 386:
            break
        chip_svg.append(
            f'<rect x="{x}" y="166" width="{w}" height="26" rx="6" fill="#FFFFFF" fill-opacity=".04" stroke="{BORDER}"/>'
            f'<text x="{x + 10.8}" y="183.32" font-family="{MONO}" font-size="12" fill="{MUTED}">{esc(chip)}</text>'
        )
        x += w + 8

    desc_svg = "".join(
        f'<text x="24" y="{108 + i * 21}" font-size="14.5" fill="{MUTED}">{esc(line)}</text>' for i, line in enumerate(lines)
    )
    aria = esc(f"{repo['name']}: {desc}")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="410" height="214" viewBox="0 0 410 214" role="img" aria-label="{aria}">
  <defs>
    <linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity="0"/><stop offset=".5" stop-color="{GOLD}"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient>
    <clipPath id="c"><rect width="410" height="214" rx="14"/></clipPath>
  </defs>
  <style>
  @keyframes fadeUp {{ from {{ opacity: 0; transform: translateY(14px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes sweep {{ from {{ transform: translateX(-100%); }} to {{ transform: translateX(100%); }} }}
  .fu {{ animation: fadeUp .8s cubic-bezier(.2,.7,.2,1) both; }}
  .sw {{ animation: sweep 3.5s 0.8s ease-in-out infinite; }}
  </style>
  <g class="fu" style="animation-delay:{0.08 * index:.2f}s">
    <rect x=".5" y=".5" width="409" height="213" rx="14" fill="{BG}" stroke="{BORDER}"/>
    <g clip-path="url(#c)">
      <rect width="410" height="3" fill="{GOLD}" opacity=".35"/>
      <rect class="sw" width="410" height="3" fill="url(#sh)"/>
    </g>
    <g font-family="{SANS}">
      <text x="24" y="40" font-family="{MONO}" font-size="11" letter-spacing="1.6" fill="{GOLD}">{esc(label)}</text>
      <text x="386" y="42" text-anchor="end" font-size="18" fill="{MUTED}">↗</text>
      <text x="24" y="78" font-size="23" font-weight="700" fill="{TEXT}">{esc(name[:30])}</text>
      {desc_svg}
      {''.join(chip_svg)}
    </g>
  </g>
</svg>
"""


# --------------------------------------------------------------------------- sections

def latest_projects() -> str:
    repos = api(f"/users/{USER}/repos", {"sort": "pushed", "per_page": 30, "type": "owner"})
    picked = [
        r for r in repos
        if not r["fork"] and not r["archived"] and not r["private"] and r["name"].lower() not in SKIP_REPOS
    ][:LATEST_COUNT]

    CARD_DIR.mkdir(parents=True, exist_ok=True)
    for old in CARD_DIR.glob("latest-*.svg"):
        old.unlink()

    cells = []
    for i, r in enumerate(picked, start=1):
        topics = [t.replace("-", " ").title() if t.islower() and len(t) > 3 else t for t in r.get("topics", [])]
        lang = r.get("language")
        chips = ([lang] if lang else []) + [t for t in topics if not lang or t.lower() != lang.lower()]
        (CARD_DIR / f"latest-{i}.svg").write_text(card_svg(i, r, chips), encoding="utf-8")
        cells.append(
            f'  <a href="{r["html_url"]}"><img src="assets/auto/latest-{i}.svg" width="380" alt="{esc(r["name"])}" /></a>'
        )
    # Render as a crisp 2x2 aligned grid
    rows = []
    for i in range(0, len(cells), 2):
        rows.append("<p align=\"center\">\n" + "\n".join(cells[i : i + 2]) + "\n</p>")
    return "\n".join(rows)


def recent_prs() -> str:
    # "is:public" matters: with a personal token the search would also return PRs from private
    # (e.g. company) repositories, and their titles must never be published on a public profile.
    data = api("/search/issues", {"q": f"author:{USER} type:pr is:public", "sort": "updated", "order": "desc", "per_page": 30})
    items = [pr for pr in data.get("items", []) if not pr.get("repository", {}).get("private")]
    if not items:
        return "_No public pull requests yet._"

    # Sort properly: Open PRs first (external OSS first, then newest),
    # then Merged PRs (by merged_at desc), then Closed PRs (by closed_at desc).
    def pr_sort_key(pr: dict):
        repo_owner = pr["repository_url"].split("/repos/")[1].split("/")[0].lower()
        is_external = 0 if repo_owner != USER.lower() else 1
        pr_meta = pr.get("pull_request") or {}
        if pr["state"] == "open":
            ts = parse_time(pr["updated_at"]).timestamp()
            return (0, is_external, -ts)
        if pr_meta.get("merged_at"):
            ts = parse_time(pr_meta["merged_at"]).timestamp()
            return (1, is_external, -ts)
        ts = parse_time(pr.get("closed_at") or pr["updated_at"]).timestamp()
        return (2, is_external, -ts)

    ordered = sorted(items, key=pr_sort_key)[:PR_COUNT]
    open_count = sum(1 for pr in items if pr["state"] == "open")
    merged_count = sum(1 for pr in items if (pr.get("pull_request") or {}).get("merged_at"))
    external_repos = len({
        pr["repository_url"].split("/repos/")[1]
        for pr in items
        if pr["repository_url"].split("/repos/")[1].split("/")[0].lower() != USER.lower()
    })

    summary = (
        f'<p align="center">'
        f'<sub><b>🟢 {open_count} Open</b> &nbsp;·&nbsp; '
        f'<b>🟣 {merged_count} Merged</b> (recent {len(items)}) &nbsp;·&nbsp; '
        f'<b>🌐 {external_repos} External Repo{"s" if external_repos != 1 else ""}</b> &nbsp;·&nbsp; '
        f'Ordered: Open → Merged (newest first)</sub>'
        f'</p>'
    )
    rows = [
        summary,
        "",
        "| Status | Pull Request | Repository | Date |",
        "|:---:|---|---|:---:|",
    ]
    for pr in ordered:
        repo = pr["repository_url"].split("/repos/")[1]
        repo_owner = repo.split("/")[0].lower()
        badge = " `OSS`" if repo_owner != USER.lower() else ""
        pr_meta = pr.get("pull_request") or {}
        merged_at = pr_meta.get("merged_at")
        if merged_at:
            state = "🟣 Merged"
            date_str = nice_date(merged_at)
        elif pr["state"] == "open":
            state = "🟢 Open"
            date_str = nice_date(pr["created_at"])
        else:
            state = "🔴 Closed"
            date_str = nice_date(pr.get("closed_at") or pr["updated_at"])
        title = pr["title"].replace("|", "\\|")
        if len(title) > 68:
            title = title[:67] + "…"
        rows.append(
            f"| {state} | [{title}]({pr['html_url']}) | [{repo}](https://github.com/{repo}){badge} | {date_str} |"
        )
    return "\n".join(rows)


def describe_event(e: dict) -> str | None:
    repo = e["repo"]["name"]
    link = f"[{repo}](https://github.com/{repo})"
    p = e.get("payload", {})
    t = e["type"]
    if t == "PushEvent":
        n = p.get("size") or len(p.get("commits", [])) or 1
        return f"⬆️ Pushed {n} commit{'s' if n != 1 else ''} to {link}"
    if t == "CreateEvent" and p.get("ref_type") == "repository":
        return f"✨ Created a new project {link}"
    if t == "CreateEvent" and p.get("ref_type") == "tag":
        return f"🏷️ Tagged `{p.get('ref')}` in {link}"
    if t == "ReleaseEvent" and p.get("action") == "published":
        rel = p.get("release", {})
        return f"🚀 Released [{rel.get('tag_name')}]({rel.get('html_url')}) of {link}"
    if t == "PullRequestEvent":
        pr = p.get("pull_request", {})
        num = pr.get("number") or p.get("number")
        url = pr.get("html_url") or f"https://github.com/{repo}/pull/{num}"
        action = "Merged" if p.get("action") == "closed" and pr.get("merged") else p.get("action", "").capitalize()
        if action in ("Opened", "Merged", "Reopened"):
            return f"🔀 {action} PR [#{num}]({url}) in {link}"
    if t == "IssuesEvent" and p.get("action") in ("opened", "closed"):
        issue = p.get("issue", {})
        num = issue.get("number")
        return f"📌 {p['action'].capitalize()} issue [#{num}](https://github.com/{repo}/issues/{num}) in {link}"
    if t == "WatchEvent":
        return f"⭐ Starred {link}"
    if t == "ForkEvent":
        return f"🍴 Forked {link}"
    if t == "PublicEvent":
        return f"🌍 Made {link} public"
    return None


def recent_activity() -> str:
    events = api(f"/users/{USER}/events/public", {"per_page": 60})
    # Old events can outlive a repo being made private, so drop my own repos that are no longer public.
    my_public = {r["full_name"].lower() for r in api(f"/users/{USER}/repos", {"per_page": 100, "type": "owner"}) if not r["private"]}
    lines, seen = [], set()
    for e in events:
        repo = e["repo"]["name"].lower()
        if repo.startswith(f"{USER.lower()}/") and repo not in my_public:
            continue
        text = describe_event(e)
        if not text:
            continue
        key = (e["type"], e["repo"]["name"]) if e["type"] == "PushEvent" else (text, "")
        if key in seen:  # collapse repeated pushes to the same repo
            continue
        seen.add(key)
        lines.append(f"{len(lines) + 1}. {text} · <sub>{nice_date(e['created_at'])}</sub>")
        if len(lines) == ACTIVITY_COUNT:
            break
    return "\n".join(lines) if lines else "_No recent public activity._"


def stamp() -> str:
    now = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    return f'<p align="right"><sub>🤖 Auto-updated {now} · Refreshes every 2 hours</sub></p>'


# --------------------------------------------------------------------------- stats card

def contributions_last_year() -> int:
    query = "query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{totalContributions}}}}"
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"u": USER}}).encode(),
        headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": "profile-readme-updater"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]


def write_stats_card() -> None:
    """Draws the stats card here, so the profile does not depend on a third-party image server."""
    merged = api("/search/issues", {"q": f"author:{USER} type:pr is:public is:merged", "per_page": 1})["total_count"]
    open_prs = api("/search/issues", {"q": f"author:{USER} type:pr is:public is:open", "per_page": 1})["total_count"]
    public_repos = api(f"/users/{USER}")["public_repos"]
    rows = [
        ("Contributions (last year)", contributions_last_year(), TEXT),
        ("Merged public PRs", merged, "#A78BFA"),
        ("Open public PRs", open_prs, GREEN),
        ("Public repositories", public_repos, BLUE),
    ]
    body = "".join(
        f'<text x="24" y="{78 + i * 28}" font-size="14" fill="{MUTED}">{esc(label)}</text>'
        f'<text x="386" y="{78 + i * 28}" text-anchor="end" font-size="17" font-weight="700" fill="{color}">{value:,}</text>'
        for i, (label, value, color) in enumerate(rows)
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="410" height="195" viewBox="0 0 410 195" role="img" aria-label="GitHub stats">
  <defs>
    <clipPath id="sc"><rect width="410" height="195" rx="14"/></clipPath>
    <linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{BLUE}"/></linearGradient>
  </defs>
  <rect x=".5" y=".5" width="409" height="194" rx="14" fill="{BG}" stroke="{BORDER}"/>
  <g clip-path="url(#sc)">
    <rect width="410" height="3" fill="url(#sg)"/>
  </g>
  <g font-family="{SANS}">
    <text x="24" y="42" font-family="{MONO}" font-size="11" letter-spacing="2" fill="{GOLD}">GITHUB STATS · LIVE</text>
    {body}
  </g>
</svg>
"""
    CARD_DIR.mkdir(parents=True, exist_ok=True)
    (CARD_DIR / "stats.svg").write_text(svg, encoding="utf-8")


# --------------------------------------------------------------------------- main

def replace_section(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        print(f"warning: markers for {name} not found", file=sys.stderr)
        return text
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", text)


def main() -> int:
    text = README.read_text(encoding="utf-8")
    sections = {
        "LATEST_PROJECTS": latest_projects,
        "RECENT_PRS": recent_prs,
        "RECENT_ACTIVITY": recent_activity,
    }
    changed = False
    for name, build in sections.items():
        try:
            new = replace_section(text, name, build())
        except Exception as exc:  # keep the old content if one API call fails
            print(f"warning: {name} not updated: {exc}", file=sys.stderr)
            continue
        changed |= new != text
        text = new
    try:
        write_stats_card()
    except Exception as exc:  # keep the old card if the API fails
        print(f"warning: stats card not updated: {exc}", file=sys.stderr)
    # Only touch the timestamp when something real changed, so commits stay meaningful.
    if changed:
        text = replace_section(text, "LAST_UPDATED", stamp())
    README.write_text(text, encoding="utf-8")
    print("README updated" if changed else "No changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
