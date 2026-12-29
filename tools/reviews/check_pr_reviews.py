"""List unresolved GitHub review threads on a robo-cleaner pull request.

This is a read-only snapshot. A zero exit status does not imply review approval.
Exit 1 means unresolved threads, 2 an incomplete check, 3 a wait timeout.
"""

import argparse
import json
import re
import subprocess
import sys
import time

TIMEOUTS = (TimeoutError, subprocess.TimeoutExpired)
CHECK_ERRORS = (OSError, subprocess.SubprocessError, LookupError, ValueError, TypeError)

QUERY = """
query($number: Int!, $cursor: String) {
  repository(owner: "Kwangseok-Won", name: "robo-cleaner") {
    pullRequest(number: $number) {
      headRefOid
      reviews(last: 30) {
        nodes { author { login __typename } commit { oid } state body }
      }
      reviewThreads(first: 100, after: $cursor) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path line originalLine
          comments(first: 1) {
            nodes {
              author { login __typename }
              url
              pullRequestReview { author { login } commit { oid } body }
            }
          }
        }
      }
    }
  }
}
"""


def source(author, review, number):
    """Labels are hints only. Never exclude threads based on the author's identity."""
    actor = author or {}
    login = actor.get("login", "")
    if (
        actor.get("__typename") == "Bot"
        and login.removesuffix("[bot]") == "chatgpt-codex-connector"
    ):
        return "codex"
    if review and login == "Kwangseok-Won":
        oid = (review.get("commit") or {}).get("oid", "")
        if (
            (review.get("author") or {}).get("login") == login
            and re.fullmatch("[0-9a-f]{40}", oid)
            and f"<!-- robo-cleaner-ultra:{number}:{oid} -->" in review["body"]
        ):
            return "codex-ultra"
    return "other"


def recent_sources(pr, number):
    """Look for positive evidence only. Older reviews can fall outside this window."""
    found = set()
    for review in pr["reviews"]["nodes"]:
        if (
            review["state"] in {"COMMENTED", "APPROVED", "CHANGES_REQUESTED"}
            and (review["commit"] or {}).get("oid") == pr["headRefOid"]
        ):
            found.add(source(review["author"], review, number))
    return sorted(found - {"other"})


def summarize(thread, number):
    comment = thread["comments"]["nodes"][0]
    login = (comment["author"] or {}).get("login", "unknown")
    return {
        "author": login,
        "source": source(comment["author"], comment["pullRequestReview"], number),
        "path": thread["path"],
        "line": thread["line"] or thread["originalLine"],
        "outdated": thread["isOutdated"],
        "url": comment["url"],
    }


def scan(number, deadline):
    args = [
        "gh",
        "api",
        "--hostname",
        "github.com",
        "graphql",
        "-f",
        f"query={QUERY}",
        "-F",
        f"number={number}",
    ]
    cursor = None
    seen = set()
    unresolved = []
    while True:
        command = args + (["-f", f"cursor={cursor}"] if cursor else [])
        timeout = 45 if deadline is None else min(45, deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError
        response = json.loads(
            subprocess.check_output(command, stderr=subprocess.PIPE, timeout=timeout)
        )
        if not isinstance(response, dict) or response.get("errors"):
            raise ValueError
        pr = response["data"]["repository"]["pullRequest"]
        threads = pr["reviewThreads"]
        if cursor is None:
            head, total = pr["headRefOid"], threads["totalCount"]
            signals = recent_sources(pr, number)
        if (
            not re.fullmatch("[0-9a-f]{40}", head)
            or head != pr["headRefOid"]
            or total != threads["totalCount"]
        ):
            raise ValueError
        for thread in threads["nodes"]:
            if thread["id"] in seen or not isinstance(thread["isResolved"], bool):
                raise ValueError
            seen.add(thread["id"])
            if not thread["isResolved"]:
                unresolved.append(summarize(thread, number))
        info = threads["pageInfo"]
        if info["hasNextPage"] is False:
            break
        cursor = info["endCursor"]
        if not cursor or not threads["nodes"] or len(seen) >= total:
            raise ValueError
    if len(seen) != total:
        raise ValueError
    report = {
        "number": number,
        "head": head,
        "recent_sources": signals,
        "unresolved": unresolved,
    }
    return report, seen, cursor is not None


def read_reviews(number, deadline):
    report, ids, paged = scan(number, deadline)
    if paged and not report["unresolved"]:
        # A thread may reopen between pages without a push or count change.
        # A clean result requires two passes over exactly the same resolved IDs.
        again, current, _ = scan(number, deadline)
        if current != ids or again["head"] != report["head"] or again["unresolved"]:
            raise ValueError
        return again
    return report


def check(number, wait):
    deadline = time.monotonic() + wait if wait else None
    initial = None
    while True:
        try:
            report = read_reviews(number, deadline)
        except TIMEOUTS:
            if deadline is not None and time.monotonic() >= deadline:
                return None, 3
            raise
        if initial is not None and report["head"] != initial:
            raise ValueError
        if deadline is None:
            return report, int(bool(report["unresolved"]))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None, 3
        if report["unresolved"] or report["recent_sources"]:
            return report, int(bool(report["unresolved"]))
        initial = report["head"]
        # Leave room for another read even in the last 30 seconds.
        interval = max(min(2, wait / 2), remaining / 2)
        time.sleep(min(30, interval, remaining))
        if time.monotonic() >= deadline:
            return None, 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int, help="robo-cleaner pull request number")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument(
        "--wait",
        type=int,
        default=0,
        metavar="SECONDS",
        help="wait for open threads or a recent Codex review (max 900s)",
    )
    args = parser.parse_args(argv)
    if args.number <= 0 or not 0 <= args.wait <= 900:
        parser.error("Use a positive PR number and a wait between 0 and 900 seconds.")
    try:
        report, status = check(args.number, args.wait)
    except CHECK_ERRORS:
        print(
            "Incomplete lookup. Check the PR head and gh auth status, then retry.",
            file=sys.stderr,
        )
        return 2

    if report is None:
        print("Wait expired. Recheck before acting.", file=sys.stderr)
        return status

    rows = report["unresolved"]
    if args.json:
        print(json.dumps(report))
    else:
        print(f"PR #{args.number} head {report['head']} | {len(rows)} unresolved")
        sources = ", ".join(report["recent_sources"]) or "not seen"
        print(f"Codex on this head (last 30 reviews): {sources}")
        for row in rows:
            state = "outdated" if row["outdated"] else "current"
            print(
                f"@{row['author']} [{row['source']}, {state}] "
                f"{row['path']!r}:{row['line'] or '-'} {row['url']}"
            )
    return status


if __name__ == "__main__":
    sys.exit(main())
