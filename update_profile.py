"""Builds dark_mode.svg and light_mode.svg for the profile README.

Stats come from GitHub's GraphQL API with ACCESS_TOKEN (a token that can read the
owner's private repos, so private work counts). Only totals are written; repo
names are never printed or saved.

  ACCESS_TOKEN=... python update_profile.py            # live stats
  python update_profile.py --offline                  # placeholder stats, for layout work
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("PROFILE_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "chefkofi"

# ---------------------------------------------------------------- content
ART = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "art.txt")).read().rstrip("\n").split("\n")

FIELDS = [  # (key, value); everything lowercase by design
    ("kernel", "founder, engineer"),
    ("ide", "claude code, cursor"),
    None,
    ("languages.programming", "typescript, python, javascript"),
    ("languages.human", "english, german"),
    None,
    ("hobbies", "music production"),
]
CONTACT = [("linkedin", "in/jkacquah")]
STARS_SHOWN_FROM = 25  # below this, show past-year contributions instead of stars

# ---------------------------------------------------------------- layout
W = 60            # info column width in characters
FS = 14           # font size, px
ART_LH = 17       # art line height (about 2x char width keeps the face in proportion)
INFO_LH = 20      # info line height
PAD = 30
INFO_X = 480      # wide enough for 50 art columns in any common monospace font
FONT = "Consolas, 'SF Mono', Menlo, 'DejaVu Sans Mono', 'Liberation Mono', monospace"

THEMES = {
    "light": dict(bg="#ffffff", border="#d0d7de", art="#24292f", text="#24292f", key="#953800",
                  head="#0550ae", dots="#8c959f", add="#1a7f37", dele="#cf222e"),
    "dark": dict(bg="#161b22", border="#30363d", art="#c9d1d9", text="#c9d1d9", key="#ffa657",
                 head="#79c0ff", dots="#6e7681", add="#3fb950", dele="#f85149"),
}


def kv(key, value, width):
    """[(text, role)] spans for 'key: ...... value', exactly `width` chars wide."""
    key, value = f"{key}:", str(value)
    n = max(1, width - len(key) - len(value) - 2)
    return [(key, "key"), (" " + "." * n + " ", "dots"), (value, "text")]


def rule(title, width=W):
    lead = "" if title.endswith("@github") else "- "
    t = f"{lead}{title} "
    return [(t, "head"), ("-" * (width - len(t)), "dots")]


def info_lines(s):
    out = [rule(f"{USER}@github"), []]
    for f in FIELDS:
        out.append(kv(*f, W) if f else [])
    out += [[], rule("contact")] + [kv(k, v, W) for k, v in CONTACT]
    out += [[], rule("github stats")]
    n = lambda k: f"{s[k]:,}" if isinstance(s[k], int) else str(s[k])
    # left: repos, plus contributed-to only when there is any
    left = kv("repos", n("repos"), 18)
    if s["contributed"]:
        left += [(" {", "dots"), ("contributed: ", "key"), (n("contributed"), "text"), ("}", "dots")]
    # right: stars once they mean something, otherwise contributions in the past year
    if isinstance(s["stars"], int) and s["stars"] >= STARS_SHOWN_FROM:
        right_k, right_v = "stars", n("stars")
    else:
        right_k, right_v = "contributions (1y)", n("year")
    used = sum(len(t) for t, _ in left) + 3
    out.append(left + [(" | ", "dots")] + kv(right_k, right_v, W - used))
    out.append(kv("commits", n("commits"), 30) + [(" | ", "dots")] + kv("followers", n("followers"), W - 33))
    tail = f" ( {n('add')}++, {n('del')}-- )"
    out.append(kv("lines of code", n("loc"), W - len(tail))
               + [(" ( ", "dots"), (f"{n('add')}++", "add"), (", ", "dots"), (f"{n('del')}--", "dele"), (" )", "dots")])
    return out


def svg(theme, stats):
    c = THEMES[theme]
    info = info_lines(stats)
    h = max(len(ART) * ART_LH, len(info) * INFO_LH) + 2 * PAD
    w = INFO_X + int(W * FS * 0.6) + PAD
    art_y0 = (h - len(ART) * ART_LH) // 2 + ART_LH - 4
    info_y0 = (h - len(info) * INFO_LH) // 2 + INFO_LH - 4
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
         f'font-family="{FONT}" font-size="{FS}px">',
         f'<style>text{{white-space:pre}} .key{{fill:{c["key"]}}} .text{{fill:{c["text"]}}} '
         f'.head{{fill:{c["head"]}}} .dots{{fill:{c["dots"]}}} .add{{fill:{c["add"]}}} .dele{{fill:{c["dele"]}}}</style>',
         f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{c["bg"]}" stroke="{c["border"]}"/>',
         f'<text x="{PAD}" y="{art_y0}" fill="{c["art"]}">']
    for i, line in enumerate(ART):
        p.append(f'<tspan x="{PAD}" y="{art_y0 + i * ART_LH}">{escape(line)}</tspan>')
    p.append("</text>")
    p.append(f'<text x="{INFO_X}" y="{info_y0}">')
    for i, spans in enumerate(info):
        if not spans:
            continue
        y = info_y0 + i * INFO_LH
        first = True
        for txt, role in spans:
            pos = f' x="{INFO_X}" y="{y}"' if first else ""
            p.append(f'<tspan{pos} class="{role}">{escape(txt)}</tspan>')
            first = False
    p.append("</text></svg>")
    # no whitespace between tags: with white-space:pre a newline inside <text> renders as a space
    return "".join(p) + "\n"


# ---------------------------------------------------------------- stats
def gql(query, variables, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors'][0].get('message')}")
    return body["data"]


def fetch_stats(token):
    u = gql("""query($login:String!){user(login:$login){id createdAt followers{totalCount}
        contributionsCollection{contributionCalendar{totalContributions}}
        repositoriesContributedTo(includeUserRepositories:false,
          contributionTypes:[COMMIT,PULL_REQUEST,REPOSITORY]){totalCount}}}""", {"login": USER}, token)["user"]
    s = dict(followers=u["followers"]["totalCount"], contributed=u["repositoriesContributedTo"]["totalCount"],
             repos=0, stars=0, commits=0, add=0, dele=0,
             year=u["contributionsCollection"]["contributionCalendar"]["totalContributions"])

    # commits: every year since the account was created, private ones included
    start = int(u["createdAt"][:4])
    for year in range(start, dt.date.today().year + 1):
        cc = gql("""query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
            contributionsCollection(from:$from,to:$to){totalCommitContributions restrictedContributionsCount}}}""",
                 {"login": USER, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
                 token)["user"]["contributionsCollection"]
        s["commits"] += cc["totalCommitContributions"] + cc["restrictedContributionsCount"]

    # repos, stars, and lines added/deleted by me on each owned repo's default branch
    after = None
    while True:
        page = gql("""query($login:String!,$after:String){user(login:$login){
            repositories(ownerAffiliations:OWNER,first:50,after:$after){totalCount
              pageInfo{hasNextPage endCursor} nodes{owner{login} name isFork stargazerCount}}}}""",
                   {"login": USER, "after": after}, token)["user"]["repositories"]
        s["repos"] = page["totalCount"]
        for repo in page["nodes"]:
            s["stars"] += repo["stargazerCount"]
            if not repo["isFork"]:
                a, d = loc(repo["owner"]["login"], repo["name"], u["id"], token)
                s["add"] += a
                s["dele"] += d
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    s["del"] = s.pop("dele")
    s["loc"] = s["add"] - s["del"]
    return s


def loc(owner, name, author_id, token):
    add = dele = 0
    after = None
    while True:
        r = gql("""query($o:String!,$n:String!,$id:ID!,$after:String){repository(owner:$o,name:$n){
            defaultBranchRef{target{... on Commit{history(first:100,after:$after,author:{id:$id}){
              pageInfo{hasNextPage endCursor} nodes{additions deletions}}}}}}}""",
                {"o": owner, "n": name, "id": author_id, "after": after}, token)["repository"]
        ref = r and r["defaultBranchRef"]
        if not ref:  # empty repo
            return add, dele
        h = ref["target"]["history"]
        for c in h["nodes"]:
            add += c["additions"]
            dele += c["deletions"]
        if not h["pageInfo"]["hasNextPage"]:
            return add, dele
        after = h["pageInfo"]["endCursor"]


if __name__ == "__main__":
    if "--offline" in sys.argv:
        # layout only: dashes, never made-up numbers
        stats = {k: "-" for k in ("repos", "stars", "year", "commits", "followers", "add", "del", "loc")}
        stats["contributed"] = 0
    else:
        token = os.environ.get("ACCESS_TOKEN")
        if not token:
            raise SystemExit("ACCESS_TOKEN is not set")
        stats = fetch_stats(token)
    here = os.path.dirname(os.path.abspath(__file__))
    for theme in THEMES:
        with open(os.path.join(here, f"{theme}_mode.svg"), "w") as f:
            f.write(svg(theme, stats))
    print({k: v for k, v in stats.items()})
