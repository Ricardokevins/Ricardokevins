#!/usr/bin/env python3
"""Generate a self-contained GitHub Stats SVG card using only stdlib."""

from __future__ import annotations

import argparse
import datetime
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ICONS = {
    "star": (
        '<path fill-rule="evenodd" d="M8 .25a.75.75 0 01.673.418l1.882 3.815 '
        '4.21.612a.75.75 0 01.416 1.279l-3.046 2.97.719 4.192a.75.75 0 01-1.088.791L8 '
        '12.347l-3.766 1.98a.75.75 0 01-1.088-.79l.72-4.194L.818 6.374a.75.75 0 '
        '01.416-1.28l4.21-.611L7.327.668A.75.75 0 018 .25zm0 2.445L6.615 5.5a.75.75 0 '
        '01-.564.41l-3.097.45 2.24 2.184a.75.75 0 01.216.664l-.528 3.084 2.769-1.456a.75.75 '
        '0 01.698 0l2.77 1.456-.53-3.084a.75.75 0 01.216-.664l2.24-2.183-3.096-.45a.75.75 '
        '0 01-.564-.41L8 2.694v.001z"/>'
    ),
    "commits": (
        '<path fill-rule="evenodd" d="M1.643 3.143L.427 1.927A.25.25 0 000 2.104V5.75c0 '
        '.138.112.25.25.25h3.646a.25.25 0 00.177-.427L2.715 4.215a6.5 6.5 0 11-1.18 '
        '4.458.75.75 0 10-1.493.154 8.001 8.001 0 101.6-5.684zM7.75 4a.75.75 0 01.75.75v2.992l2.028.812a.75.75 '
        '0 01-.557 1.392l-2.5-1A.75.75 0 017 8.25v-3.5A.75.75 0 017.75 4z"/>'
    ),
    "prs": (
        '<path fill-rule="evenodd" d="M7.177 3.073L9.573.677A.25.25 0 0110 .854v4.792a.25.25 '
        '0 01-.427.177L7.177 3.427a.25.25 0 010-.354zM3.75 2.5a.75.75 0 100 1.5.75.75 0 000-1.5zm-2.25.75a2.25 '
        '2.25 0 113 2.122v5.256a2.251 2.251 0 11-1.5 0V5.372A2.25 2.25 0 011.5 3.25zM11 2.5h-1V4h1a1 1 0 '
        '011 1v5.628a2.251 2.251 0 101.5 0V5A2.5 2.5 0 0011 2.5zm1 10.25a.75.75 0 111.5 0 .75.75 0 '
        '01-1.5 0zM3.75 12a.75.75 0 100 1.5.75.75 0 000-1.5z"/>'
    ),
    "issues": (
        '<path fill-rule="evenodd" d="M8 1.5a6.5 6.5 0 100 13 6.5 6.5 0 000-13zM0 8a8 8 0 '
        '1116 0A8 8 0 010 8zm9 3a1 1 0 11-2 0 1 1 0 012 0zm-.25-6.25a.75.75 0 00-1.5 0v3.5a.75.75 '
        '0 001.5 0v-3.5z"/>'
    ),
    "contribs": (
        '<path fill-rule="evenodd" d="M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 '
        '0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 '
        '2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8zM5 12.25v3.25a.25.25 '
        '0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 '
        '0 00-.25.25z"/>'
    ),
}

GRAPHQL_QUERY = """
query userInfo($login: String!) {
  user(login: $login) {
    name
    login
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestReviewContributions
    }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
    pullRequests(first: 1) {
      totalCount
    }
    openIssues: issues(states: OPEN) {
      totalCount
    }
    closedIssues: issues(states: CLOSED) {
      totalCount
    }
    followers {
      totalCount
    }
  }
}
"""


def http_get_text(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> str:
    req_headers = {"User-Agent": "ricardokevins-profile-stats/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def github_rest_get(path: str, token: str | None = None) -> object:
    url = f"https://api.github.com{path}"
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    raw = http_get_text(url, headers=headers)
    return json.loads(raw)


def github_graphql(query: str, variables: dict[str, object], token: str) -> dict[str, object]:
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "ricardokevins-profile-stats/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_stars(login: str, token: str | None) -> int:
    total_stars = 0
    page = 1
    while True:
        encoded = urllib.parse.quote(login)
        repos = github_rest_get(
            f"/users/{encoded}/repos?type=owner&per_page=100&page={page}",
            token=token,
        )
        if not isinstance(repos, list):
            break
        for repo in repos:
            if isinstance(repo, dict):
                total_stars += int(repo.get("stargazers_count") or 0)
        if len(repos) < 100:
            break
        page += 1
    return total_stars


def fetch_commits_fallback(login: str, year: int, token: str | None) -> int:
    candidates = [0]
    try:
        query = urllib.parse.quote(f"author:{login} committer-date:>={year}-01-01")
        data = github_rest_get(f"/search/commits?q={query}&per_page=1", token=token)
        if isinstance(data, dict) and isinstance(data.get("total_count"), int):
            candidates.append(data["total_count"])
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"warning: commit search fallback failed: {exc}", file=sys.stderr)

    try:
        encoded = urllib.parse.quote(login)
        contrib_html = http_get_text(
            f"https://github.com/users/{encoded}/contributions?from={year}-01-01&to={year}-12-31",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        match = re.search(r"([\d,]+)\s+contributions?", contrib_html)
        if match:
            candidates.append(int(match.group(1).replace(",", "")))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f"warning: contributions HTML fallback failed: {exc}", file=sys.stderr)

    return max(candidates)


def fetch_stats(login: str, tokens: list[str], force_rest: bool = False) -> dict[str, object]:
    year = datetime.datetime.now(datetime.timezone.utc).year
    primary_token = tokens[0] if tokens else None

    user_info = github_rest_get(f"/users/{urllib.parse.quote(login)}", token=primary_token)
    if not isinstance(user_info, dict):
        raise RuntimeError(f"Unexpected /users/{login} response")

    display_name = str(user_info.get("name") or user_info.get("login") or login)
    followers = int(user_info.get("followers") or 0)
    total_stars = fetch_stars(login, primary_token)

    commits: int | None = None
    prs: int | None = None
    issues: int | None = None
    contributed_to: int | None = None
    reviews = 0

    if not force_rest:
        for tok in tokens:
            try:
                gql = github_graphql(GRAPHQL_QUERY, {"login": login}, tok)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                print(f"warning: GraphQL attempt failed: {exc}", file=sys.stderr)
                continue

            if not isinstance(gql, dict) or gql.get("errors"):
                print(f"warning: GraphQL returned errors: {gql.get('errors')}", file=sys.stderr)
                continue

            user = (gql.get("data") or {}).get("user") if isinstance(gql.get("data"), dict) else None
            if not isinstance(user, dict):
                continue

            contrib = user.get("contributionsCollection") or {}
            if isinstance(contrib, dict):
                c_pub = contrib.get("totalCommitContributions")
                c_res = contrib.get("restrictedContributionsCount")
                if c_pub is not None:
                    commits = int(c_pub) + int(c_res or 0)
                if contrib.get("totalPullRequestReviewContributions") is not None:
                    reviews = int(contrib.get("totalPullRequestReviewContributions") or 0)

            pr_obj = user.get("pullRequests")
            if isinstance(pr_obj, dict) and pr_obj.get("totalCount") is not None:
                prs = int(pr_obj["totalCount"])

            open_i = user.get("openIssues")
            closed_i = user.get("closedIssues")
            if (
                isinstance(open_i, dict)
                and isinstance(closed_i, dict)
                and open_i.get("totalCount") is not None
                and closed_i.get("totalCount") is not None
            ):
                issues = int(open_i["totalCount"]) + int(closed_i["totalCount"])

            ct_obj = user.get("repositoriesContributedTo")
            if isinstance(ct_obj, dict) and ct_obj.get("totalCount") is not None:
                contributed_to = int(ct_obj["totalCount"])

            if all(v is not None for v in (commits, prs, issues, contributed_to)):
                break

    if commits is None:
        commits = fetch_commits_fallback(login, year, primary_token)

    if prs is None:
        query = urllib.parse.quote(f"author:{login} type:pr")
        data = github_rest_get(f"/search/issues?q={query}&per_page=1", token=primary_token)
        prs = int(data.get("total_count") or 0) if isinstance(data, dict) else 0

    if issues is None:
        query = urllib.parse.quote(f"author:{login} type:issue")
        data = github_rest_get(f"/search/issues?q={query}&per_page=1", token=primary_token)
        issues = int(data.get("total_count") or 0) if isinstance(data, dict) else 0

    if contributed_to is None:
        since = (
            datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=365)
        ).strftime("%Y-%m-%d")
        query = urllib.parse.quote(f"author:{login} -user:{login} created:>={since}")
        data = github_rest_get(f"/search/issues?q={query}&per_page=100", token=primary_token)
        items = data.get("items") if isinstance(data, dict) else []
        repo_urls = {
            item.get("repository_url")
            for item in (items or [])
            if isinstance(item, dict) and item.get("repository_url")
        }
        contributed_to = len(repo_urls)

    return {
        "name": display_name,
        "login": login,
        "year": year,
        "stars": total_stars,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "reviews": reviews,
        "contributed_to": contributed_to,
        "followers": followers,
    }


def exponential_cdf(x: float) -> float:
    return 1.0 - (2.0 ** (-x))


def log_normal_cdf(x: float) -> float:
    return x / (1.0 + x)


def calculate_rank(
    *,
    commits: int,
    prs: int,
    issues: int,
    reviews: int,
    stars: int,
    followers: int,
    all_commits: bool = False,
) -> tuple[str, float]:
    commits_median = 1000 if all_commits else 250
    commits_weight = 2
    prs_median = 50
    prs_weight = 3
    issues_median = 25
    issues_weight = 1
    reviews_median = 2
    reviews_weight = 1
    stars_median = 50
    stars_weight = 4
    followers_median = 10
    followers_weight = 1

    total_weight = (
        commits_weight
        + prs_weight
        + issues_weight
        + reviews_weight
        + stars_weight
        + followers_weight
    )

    thresholds = [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    levels = ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]

    weighted_sum = (
        commits_weight * exponential_cdf(commits / commits_median)
        + prs_weight * exponential_cdf(prs / prs_median)
        + issues_weight * exponential_cdf(issues / issues_median)
        + reviews_weight * exponential_cdf(reviews / reviews_median)
        + stars_weight * log_normal_cdf(stars / stars_median)
        + followers_weight * log_normal_cdf(followers / followers_median)
    )

    percentile = (1.0 - weighted_sum / total_weight) * 100.0
    level = levels[-1]
    for threshold, lvl in zip(thresholds, levels):
        if percentile <= threshold:
            level = lvl
            break
    return level, percentile


def k_formatter(num: int) -> str:
    if abs(num) > 999:
        val = round(num / 1000.0, 1)
        sign = "-" if num < 0 else ""
        return f"{sign}{abs(val):g}k"
    return str(num)


def render_svg(stats: dict[str, object]) -> str:
    display_name = str(stats["name"])
    year = int(stats["year"])
    stars = int(stats["stars"])
    commits = int(stats["commits"])
    prs = int(stats["prs"])
    issues = int(stats["issues"])
    reviews = int(stats["reviews"])
    contributed_to = int(stats["contributed_to"])
    followers = int(stats["followers"])

    level, percentile = calculate_rank(
        commits=commits,
        prs=prs,
        issues=issues,
        reviews=reviews,
        stars=stars,
        followers=followers,
        all_commits=False,
    )

    circumference = 2.0 * math.pi * 40.0
    dashoffset_end = (percentile / 100.0) * circumference

    apostrophe = "'" if display_name.lower().endswith(("s", "x")) else "'s"
    title_text = html.escape(f"{display_name}{apostrophe} GitHub Stats")

    rows = [
        ("stars", "star", "Total Stars Earned", stars),
        ("commits", "commits", f"Total Commits ({year})", commits),
        ("prs", "prs", "Total PRs", prs),
        ("issues", "issues", "Total Issues", issues),
        ("contribs", "contribs", "Contributed to (last year)", contributed_to),
    ]

    desc_parts = [f"{label}: {value}" for _, _, label, value in rows]
    desc_text = html.escape(", ".join(desc_parts))
    a11y_title = html.escape(f"{display_name}{apostrophe} GitHub Stats, Rank: {level}")

    row_svgs: list[str] = []
    for idx, (stat_id, icon_key, label, value) in enumerate(rows):
        y_offset = idx * 25
        delay_ms = (idx + 3) * 150
        formatted_val = k_formatter(value)
        safe_label = html.escape(label)
        row_svgs.append(
            f'      <g transform="translate(0, {y_offset})">\n'
            f'        <g class="stagger" style="animation-delay: {delay_ms}ms" transform="translate(25, 0)">\n'
            f'          <svg data-testid="icon" class="icon" viewBox="0 0 16 16" version="1.1" width="16" height="16">\n'
            f"            {ICONS[icon_key]}\n"
            f"          </svg>\n"
            f'          <text class="stat bold" x="25" y="12.5">{safe_label}:</text>\n'
            f'          <text class="stat bold" x="240" y="12.5" data-testid="{stat_id}">{formatted_val}</text>\n'
            f"        </g>\n"
            f"      </g>"
        )

    rows_markup = "\n".join(row_svgs)

    return f"""<svg width="467" height="195" viewBox="0 0 467 195" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="descId">
  <title id="titleId">{a11y_title}</title>
  <desc id="descId">{desc_text}</desc>
  <style>
    .header {{
      font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: #2f80ed;
      animation: fadeInAnimation 0.8s ease-in-out forwards;
    }}
    @supports(-moz-appearance: auto) {{
      .header {{ font-size: 15.5px; }}
    }}
    .stat {{
      font: 600 14px 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif;
      fill: #434d58;
    }}
    @supports(-moz-appearance: auto) {{
      .stat {{ font-size: 12px; }}
    }}
    .stagger {{
      opacity: 0;
      animation: fadeInAnimation 0.3s ease-in-out forwards;
    }}
    .rank-text {{
      font: 800 24px 'Segoe UI', Ubuntu, Sans-Serif;
      fill: #434d58;
      animation: scaleInAnimation 0.3s ease-in-out forwards;
    }}
    .bold {{ font-weight: 700; }}
    .icon {{
      fill: #4c71f2;
      display: block;
    }}
    .rank-circle-rim {{
      stroke: #2f80ed;
      fill: none;
      stroke-width: 6;
      opacity: 0.2;
    }}
    .rank-circle {{
      stroke: #2f80ed;
      stroke-dasharray: 250;
      stroke-dashoffset: {dashoffset_end:.2f};
      fill: none;
      stroke-width: 6;
      stroke-linecap: round;
      opacity: 0.8;
      transform-origin: -10px 8px;
      transform: rotate(-90deg);
      animation: rankAnimation 1s forwards ease-in-out;
    }}
    @keyframes rankAnimation {{
      from {{
        stroke-dashoffset: {circumference:.2f};
      }}
      to {{
        stroke-dashoffset: {dashoffset_end:.2f};
      }}
    }}
    @keyframes scaleInAnimation {{
      from {{
        transform: translate(-5px, 5px) scale(0);
      }}
      to {{
        transform: translate(-5px, 5px) scale(1);
      }}
    }}
    @keyframes fadeInAnimation {{
      from {{
        opacity: 0;
      }}
      to {{
        opacity: 1;
      }}
    }}
  </style>

  <rect data-testid="card-bg" x="0.5" y="0.5" rx="4.5" height="99%" stroke="#e4e2e2" width="466" fill="#fffefe" stroke-opacity="1"/>

  <g data-testid="card-title" transform="translate(25, 35)">
    <g transform="translate(0, 0)">
      <text x="0" y="0" class="header" data-testid="header">{title_text}</text>
    </g>
  </g>

  <g data-testid="main-card-body" transform="translate(0, 55)">
    <g data-testid="rank-circle" transform="translate(390.5, 47.5)">
      <circle class="rank-circle-rim" cx="-10" cy="8" r="40"/>
      <circle class="rank-circle" cx="-10" cy="8" r="40"/>
      <g class="rank-text">
        <text x="-5" y="3" alignment-baseline="central" dominant-baseline="central" text-anchor="middle" data-testid="level-rank-icon">{html.escape(level)}</text>
      </g>
    </g>
    <svg x="0" y="0">
{rows_markup}
    </svg>
  </g>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate GitHub stats SVG card.")
    parser.add_argument("--output", default="charts/github-stats.svg", help="Output SVG path")
    parser.add_argument(
        "--user",
        default=os.environ.get("GITHUB_USER") or "Ricardokevins",
        help="GitHub username",
    )
    parser.add_argument(
        "--force-rest",
        action="store_true",
        help="Skip GraphQL and test REST/HTML fallback path",
    )
    args = parser.parse_args()

    tokens: list[str] = []
    for env_name in ("GH_PAT", "GITHUB_TOKEN"):
        val = os.environ.get(env_name, "").strip()
        if val and val not in tokens:
            tokens.append(val)

    stats = fetch_stats(args.user, tokens, force_rest=args.force_rest)
    svg = render_svg(stats)

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(svg)

    level, percentile = calculate_rank(
        commits=int(stats["commits"]),
        prs=int(stats["prs"]),
        issues=int(stats["issues"]),
        reviews=int(stats["reviews"]),
        stars=int(stats["stars"]),
        followers=int(stats["followers"]),
        all_commits=False,
    )
    print(
        f"Generated {args.output} for {args.user}: "
        f"stars={stats['stars']} commits={stats['commits']} prs={stats['prs']} "
        f"issues={stats['issues']} contribs={stats['contributed_to']} "
        f"followers={stats['followers']} rank={level} ({percentile:.2f}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
