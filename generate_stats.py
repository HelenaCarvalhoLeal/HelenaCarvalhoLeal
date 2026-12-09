
import os
import requests
from collections import defaultdict
from pathlib import Path
from html import escape

USERNAME = "HelenaCarvalhoLeal"
TOKEN = os.environ["GITHUB_TOKEN"]

API_URL = "https://api.github.com/graphql"

# Dracula theme
BACKGROUND = "#282a36"
TITLE = "#ff79c6"
TEXT = "#f8f8f2"
ICON = "#bd93f9"
BORDER = "#44475a"


def graphql(query, variables):
    response = requests.post(
        API_URL,
        headers={
            "Authorization": f"Bearer {TOKEN}"
        },
        json={
            "query": query,
            "variables": variables
        },
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    if result.get("errors"):
        raise RuntimeError(result["errors"])

    return result["data"]


# Fetch GitHub statistics
stats_query = """
query($username: String!) {
  user(login: $username) {
    name
    followers {
      totalCount
    }
    pullRequests {
      totalCount
    }
    mergedPRs: pullRequests(states: MERGED) {
      totalCount
    }
    issues {
      totalCount
    }
    repositoriesContributedTo(
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
    ) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestReviewContributions
      restrictedContributionsCount
      contributionCalendar {
          totalContributions
    }
}
  }
}
"""

user = graphql(
    stats_query,
    {"username": USERNAME}
)["user"]


# Fetch repositories and programming languages
repos_query = """
query($username: String!, $cursor: String) {
  user(login: $username) {
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      privacy: PUBLIC
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        stargazerCount
        languages(first: 100) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""

languages = defaultdict(int)
language_colors = {}
total_stars = 0
total_repositories = 0
cursor = None

while True:
    repositories = graphql(
        repos_query,
        {
            "username": USERNAME,
            "cursor": cursor
        }
    )["user"]["repositories"]

    for repo in repositories["nodes"]:
        total_repositories += 1
        total_stars += repo["stargazerCount"]

        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]

            languages[name] += edge["size"]
            language_colors[name] = (
                edge["node"]["color"] or "#858585"
            )

    if not repositories["pageInfo"]["hasNextPage"]:
        break

    cursor = repositories["pageInfo"]["endCursor"]


# Shared SVG structure
def create_svg(width, height, title, content):
    return f"""
<svg xmlns="http://www.w3.org/2000/svg"
     width="{width}" height="{height}"
     viewBox="0 0 {width} {height}">

  <rect x="0.5" y="0.5"
        width="{width - 1}" height="{height - 1}"
        rx="8"
        fill="{BACKGROUND}"
        stroke="{BORDER}"/>

  <g font-family="Segoe UI, Arial, sans-serif">
    <text x="25" y="36"
          font-size="19"
          font-weight="600"
          fill="{TITLE}">
      {escape(title)}
    </text>

    {content}
  </g>
</svg>
"""


# Generate statistics card
total_prs = user["pullRequests"]["totalCount"]
merged_prs = user["mergedPRs"]["totalCount"]

merge_rate = (
    merged_prs / total_prs * 100
    if total_prs else 0
)

contributions = user["contributionsCollection"]

stats = [
    ("Total Stars Earned", total_stars),
    ("Contributions (Last 12 Months)",
     contributions["contributionCalendar"]["totalContributions"]),
    ("Total Pull Requests", total_prs),
    ("Total Issues", user["issues"]["totalCount"]),
    ("PR Reviews (Last 12 Months)",
     contributions["totalPullRequestReviewContributions"]),
    ("Merged Pull Requests", merged_prs),
    ("PR Merge Rate", f"{merge_rate:.1f}%"),
    ("Contributed Repositories",
     user["repositoriesContributedTo"]["totalCount"]),
    ("Public Non-Fork Repositories", total_repositories),
    ("Followers", user["followers"]["totalCount"])
]

stats_content = ""

for i, (label, value) in enumerate(stats):
    y = 68 + i * 23

    formatted_value = (
        f"{value:,}" if isinstance(value, int)
        else str(value)
    )

    stats_content += f"""
    <circle cx="29" cy="{y - 5}"
            r="4" fill="{ICON}"/>

    <text x="43" y="{y}"
          font-size="13"
          fill="{TEXT}">
      {escape(label)}
    </text>

    <text x="390" y="{y}"
          font-size="13"
          font-weight="600"
          text-anchor="end"
          fill="{TEXT}">
      {escape(formatted_value)}
    </text>
    """

stats_svg = create_svg(
    420,
    310,
    "Helena's GitHub Stats",
    stats_content
)

Path("github-stats.svg").write_text(
    stats_svg,
    encoding="utf-8"
)


# Generate top languages card
top_languages = sorted(
    languages.items(),
    key=lambda item: item[1],
    reverse=True
)[:8]

total_bytes = sum(languages.values())

langs_content = ""
bar_x = 25
bar_y = 60
bar_width = 370
bar_height = 12

current_x = bar_x

if total_bytes > 0:

    # Background represents languages outside the top 8
    langs_content += f"""
    <rect x="{bar_x}" y="{bar_y}"
          width="{bar_width}" height="{bar_height}"
          rx="5" fill="{BORDER}"/>
    """

    # Stacked language bar
    for name, size in top_languages:
        width = size / total_bytes * bar_width
        color = language_colors[name]

        langs_content += f"""
        <rect x="{current_x:.2f}" y="{bar_y}"
              width="{width:.2f}" height="{bar_height}"
              fill="{color}"/>
        """

        current_x += width

    # Language legend
    for i, (name, size) in enumerate(top_languages):
        percentage = size / total_bytes * 100
        color = language_colors[name]
        y = 100 + i * 23

        langs_content += f"""
        <circle cx="32" cy="{y - 5}"
                r="5" fill="{color}"/>

        <text x="47" y="{y}"
              font-size="13"
              fill="{TEXT}">
          {escape(name)}
        </text>

        <text x="390" y="{y}"
              font-size="13"
              text-anchor="end"
              fill="{TEXT}">
          {percentage:.2f}%
        </text>
        """

    others = 100 * (
        total_bytes - sum(
            size for _, size in top_languages
        )
    ) / total_bytes

    if others > 0.005:
        langs_content += f"""
        <text x="25" y="292"
              font-size="11" fill="{TEXT}">
          Other languages: {others:.2f}%
        </text>
        """

else:
    langs_content = f"""
    <text x="25" y="100"
          font-size="14"
          fill="{TEXT}">
      No language data available.
    </text>
    """

langs_svg = create_svg(
    420,
    310,
    "Most Used Languages",
    langs_content
)

Path("github-top-langs.svg").write_text(
    langs_svg,
    encoding="utf-8"
)

print("GitHub stats generated successfully!")
print("GitHub top languages generated successfully!")
