"""One-off: lines of code with generated files left out. Prints totals only.

Temporary. Logs on a public repo are public, so this never prints repo or file names.
"""
import json
import os
import re
import urllib.request

import update_profile as up

SKIP = {
    "lockfiles": re.compile(r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|"
                            r"poetry\.lock|Pipfile\.lock|uv\.lock|Cargo\.lock|Gemfile\.lock|composer\.lock|go\.sum)$"),
    "build output": re.compile(r"(^|/)(dist|build|out|\.next|\.nuxt|\.svelte-kit|coverage|__pycache__)/"),
    "vendored": re.compile(r"(^|/)(node_modules|vendor|third_party)/"),
    "minified/maps": re.compile(r"\.(min\.(js|css)|map)$"),
}


def rest(path, token):
    req = urllib.request.Request(f"https://api.github.com/{path}", headers={
        "Authorization": f"bearer {token}", "User-Agent": "profile-stats", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    token = os.environ["ACCESS_TOKEN"]
    me = up.gql("""query($l:String!){user(login:$l){id}}""", {"l": up.USER}, token)["user"]["id"]
    tot = {"add": 0, "del": 0, "commits": 0, "truncated": 0}
    skipped = {k: [0, 0] for k in SKIP}
    after = None
    while True:
        page = up.gql("""query($l:String!,$a:String){user(login:$l){repositories(ownerAffiliations:OWNER,first:50,after:$a){
            pageInfo{hasNextPage endCursor} nodes{owner{login} name isFork}}}}""", {"l": up.USER, "a": after}, token)
        repos = page["user"]["repositories"]
        for r in repos["nodes"]:
            if r["isFork"]:
                continue
            o, n = r["owner"]["login"], r["name"]
            cur = None
            while True:
                h = up.gql("""query($o:String!,$n:String!,$id:ID!,$a:String){repository(owner:$o,name:$n){
                    defaultBranchRef{target{... on Commit{history(first:100,after:$a,author:{id:$id}){
                    pageInfo{hasNextPage endCursor} nodes{oid}}}}}}}""", {"o": o, "n": n, "id": me, "a": cur}, token)
                ref = h["repository"] and h["repository"]["defaultBranchRef"]
                if not ref:
                    break
                hist = ref["target"]["history"]
                for c in hist["nodes"]:
                    tot["commits"] += 1
                    p = 1
                    while True:
                        files = rest(f"repos/{o}/{n}/commits/{c['oid']}?per_page=300&page={p}", token).get("files", [])
                        for f in files:
                            hit = next((k for k, rx in SKIP.items() if rx.search(f["filename"])), None)
                            if hit:
                                skipped[hit][0] += f.get("additions", 0)
                                skipped[hit][1] += f.get("deletions", 0)
                            else:
                                tot["add"] += f.get("additions", 0)
                                tot["del"] += f.get("deletions", 0)
                        if len(files) < 300:
                            break
                        p += 1
                        if p > 10:
                            tot["truncated"] += 1
                            break
                if not hist["pageInfo"]["hasNextPage"]:
                    break
                cur = hist["pageInfo"]["endCursor"]
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]

    print("RESULT commits:", tot["commits"])
    print(f"RESULT filtered: lines of code {tot['add'] - tot['del']:,} ( {tot['add']:,}++, {tot['del']:,}-- )")
    for k, (a, d) in skipped.items():
        print(f"RESULT skipped {k}: {a:,}++, {d:,}--")
    print("RESULT commits with >3000 files (partly counted):", tot["truncated"])


if __name__ == "__main__":
    main()
