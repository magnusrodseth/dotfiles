#!/usr/bin/env python3
"""Star GitHub repos and file them in star lists. See ../SKILL.md."""
import argparse
import json
import re
import subprocess
import sys


def gql(query, **variables):
    body = json.dumps({"query": query, "variables": variables})
    run = subprocess.run(["gh", "api", "graphql", "--input", "-"],
                         input=body, capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"error: {run.stderr.strip() or run.stdout.strip()}")
    return json.loads(run.stdout)["data"]


def get_repo(ref):
    match = re.fullmatch(
        r"(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)?"
        r"([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/?#].*)?", ref.strip())
    if not match:
        sys.exit(f"error: not a GitHub repo: {ref}")
    return gql("""query($owner:String!,$name:String!){repository(owner:$owner,name:$name){
        id nameWithOwner url description viewerHasStarred isArchived stargazerCount
        primaryLanguage{name} repositoryTopics(first:20){nodes{topic{name}}}}}""",
               owner=match[1], name=match[2])["repository"]


ITEMS = "pageInfo{hasNextPage endCursor} nodes{... on Repository{id nameWithOwner description}}"


def get_lists():
    lists, cursor = [], None
    while True:
        viewer = gql("""query($after:String){viewer{login lists(first:20,after:$after){
            pageInfo{hasNextPage endCursor}
            nodes{id name slug description items(first:100){%s}}}}}""" % ITEMS,
                     after=cursor)["viewer"]
        for item in viewer["lists"]["nodes"]:
            page = item["items"]
            item["repos"] = [r for r in page["nodes"] if r]
            while page["pageInfo"]["hasNextPage"]:
                page = gql("""query($id:ID!,$after:String){node(id:$id){
                    ... on UserList{items(first:100,after:$after){%s}}}}""" % ITEMS,
                           id=item["id"], after=page["pageInfo"]["endCursor"])["node"]["items"]
                item["repos"] += [r for r in page["nodes"] if r]
            item["url"] = f"https://github.com/stars/{viewer['login']}/lists/{item['slug']}"
            lists.append(item)
        if not viewer["lists"]["pageInfo"]["hasNextPage"]:
            return lists
        cursor = viewer["lists"]["pageInfo"]["endCursor"]


def key(name):
    return re.sub(r"[\W_]+", "", name).casefold()


def find(lists, name):
    hits = [i for i in lists if key(name) in (key(i["name"]), key(i["slug"]))]
    if len(hits) != 1:
        sys.exit(f"error: {len(hits)} lists match '{name}'. Lists: "
                 + ", ".join(i["name"] for i in lists))
    return hits[0]


def show(args):
    repo, lists = get_repo(args.repo), get_lists()
    selected = [find(lists, name) for name in args.list]
    language = (repo["primaryLanguage"] or {}).get("name", "-")
    topics = ", ".join(t["topic"]["name"] for t in repo["repositoryTopics"]["nodes"])
    current = [i["name"] for i in lists if any(r["id"] == repo["id"] for r in i["repos"])]
    print(f"repo: {repo['nameWithOwner']} ({repo['url']})")
    print(f"description: {repo['description'] or '-'}")
    print(f"language: {language} | topics: {topics or '-'} | stars: {repo['stargazerCount']}"
          + (" | archived" if repo["isArchived"] else ""))
    print(f"starred: {'yes' if repo['viewerHasStarred'] else 'no'}")
    print(f"in lists: {', '.join(current) or 'none'}")
    print("\nall lists:")
    for item in lists:
        print(f"  {item['name']} ({len(item['repos'])}): {item['description'] or '-'}")
    for item in selected:
        print(f"\nrepos in {item['name']}:")
        for member in item["repos"]:
            print(f"  {member['nameWithOwner']}: {member['description'] or '-'}")


def add(args):
    repo, lists = get_repo(args.repo), get_lists()
    targets = [find(lists, name)["id"] for name in args.list]
    current = [i["id"] for i in lists if any(r["id"] == repo["id"] for r in i["repos"])]
    wanted = list(dict.fromkeys(current + targets))
    starred = gql("mutation($id:ID!){addStar(input:{starrableId:$id}){starrable{viewerHasStarred}}}",
                  id=repo["id"])["addStar"]["starrable"]["viewerHasStarred"]
    result = gql("""mutation($id:ID!,$lists:[ID!]!){
        updateUserListsForItem(input:{itemId:$id,listIds:$lists}){lists{id}}}""",
                 id=repo["id"], lists=wanted)["updateUserListsForItem"]["lists"]
    saved = {i["id"] for i in result}
    print(f"repo: {repo['nameWithOwner']} ({repo['url']})")
    print(f"starred: {'yes' if starred else 'no'}")
    for item in lists:
        if item["id"] in saved:
            print(f"in list: {item['name']} ({item['url']})")
    if not starred or saved != set(wanted):
        sys.exit("error: GitHub did not save the requested state")


def create(args):
    if any(key(i["name"]) == key(args.name) for i in get_lists()):
        sys.exit(f"error: a list named '{args.name}' already exists")
    item = gql("""mutation($name:String!,$description:String){
        createUserList(input:{name:$name,description:$description,isPrivate:false}){
        list{name slug description}}}""",
               name=args.name, description=args.description)["createUserList"]["list"]
    print(f"created: {item['name']} (slug: {item['slug']}): {item['description']}")


parser = argparse.ArgumentParser(description=__doc__)
commands = parser.add_subparsers(required=True)
p = commands.add_parser("show")
p.add_argument("repo")
p.add_argument("--list", action="append", default=[])
p.set_defaults(run=show)
p = commands.add_parser("add")
p.add_argument("repo")
p.add_argument("--list", action="append", required=True)
p.set_defaults(run=add)
p = commands.add_parser("create")
p.add_argument("name")
p.add_argument("--description", required=True)
p.set_defaults(run=create)
args = parser.parse_args()
args.run(args)
