#!/usr/bin/env python3
"""Build a public GitHub profile snapshot for the portfolio."""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

LOGIN = "Harshithpatali"
API = "https://api.github.com"
TOKEN = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def get(url: str, **kwargs):
    response = requests.get(url, headers=HEADERS, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()


def graphql(query: str, variables: dict):
    response = requests.post(
        "https://api.github.com/graphql",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"query": query, "variables": variables},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {payload['errors']}")
    return payload["data"]


def streaks(days: list[dict]) -> tuple[int, int]:
    ordered = sorted(days, key=lambda item: item["date"])
    longest = current = run = 0
    for item in ordered:
        if item["count"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    today = date.today()
    by_date = {date.fromisoformat(item["date"]): item["count"] for item in ordered}
    cursor = today if by_date.get(today, 0) else today - timedelta(days=1)
    while by_date.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)
    return current, longest


def main():
    profile = get(f"{API}/users/{LOGIN}")
    repos = []
    page = 1
    while True:
        batch = get(
            f"{API}/users/{LOGIN}/repos",
            params={"per_page": 100, "page": page, "type": "owner", "sort": "updated"},
        )
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    public_repos = [repo for repo in repos if not repo.get("private")]
    languages = Counter()
    for repo in public_repos:
        if repo.get("language"):
            languages[repo["language"]] += 1

    today = date.today()
    start = today - timedelta(days=364)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount contributionLevel }
            }
          }
        }
      }
    }
    """
    data = graphql(query, {
        "login": LOGIN,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    })
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    days = [
        {
            "date": day["date"],
            "count": day["contributionCount"],
            "level": {"NONE": "0", "FIRST_QUARTILE": "1", "SECOND_QUARTILE": "2", "THIRD_QUARTILE": "3", "FOURTH_QUARTILE": "4"}.get(day["contributionLevel"], "0"),
        }
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]
    current_streak, longest_streak = streaks(days)

    created = datetime.fromisoformat(profile["created_at"].replace("Z", "+00:00"))
    account_age = max(0, today.year - created.year - ((today.month, today.day) < (created.month, created.day)))
    ranked_repos = sorted(
        public_repos,
        key=lambda repo: (repo.get("stargazers_count", 0), repo.get("pushed_at") or ""),
        reverse=True,
    )
    recent_repos = sorted(
        public_repos,
        key=lambda repo: repo.get("pushed_at") or "",
        reverse=True,
    )[:6]

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "login": LOGIN,
            "url": profile["html_url"],
            "created_at": profile["created_at"],
            "followers": profile.get("followers", 0),
        },
        "metrics": {
            "public_repositories": len(public_repos),
            "original_repositories": sum(not repo.get("fork", False) for repo in public_repos),
            "stars": sum(repo.get("stargazers_count", 0) for repo in public_repos),
            "forks": sum(repo.get("forks_count", 0) for repo in public_repos),
            "account_age_years": account_age,
            "contributions_365d": calendar["totalContributions"],
            "current_streak_days": current_streak,
            "longest_streak_days_365d": longest_streak,
        },
        "languages": [{"name": name, "repositories": count} for name, count in languages.most_common(8)],
        "contribution_days": days,
        "top_repositories": [
            {
                "name": repo["name"],
                "description": repo.get("description"),
                "url": repo["html_url"],
                "stars": repo.get("stargazers_count", 0),
                "language": repo.get("language"),
                "updated_at": repo.get("pushed_at"),
            }
            for repo in ranked_repos[:6]
        ],
        "recent_repositories": [
            {
                "name": repo["name"],
                "description": repo.get("description"),
                "url": repo["html_url"],
                "stars": repo.get("stargazers_count", 0),
                "language": repo.get("language"),
                "updated_at": repo.get("pushed_at"),
            }
            for repo in recent_repos
        ],
    }
    target = Path("stats.json")
    target.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {target}: {len(public_repos)} public repos, "
        f"{calendar['totalContributions']} contributions in the last 365 days."
    )


if __name__ == "__main__":
    main()
