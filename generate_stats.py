
import os
import requests

from pathlib import Path
from html import escape
from count_languages import get_language_stats


USERNAME = "HelenaCarvalhoLeal"
TOKEN = os.environ["GITHUB_TOKEN"]

API_URL = "https://api.github.com/graphql"

# Dracula theme
BACKGROUND = "#282a36"
TITLE = "#ff79c6"
TEXT = "#f8f8f2"
ICON = "#bd93f9"
BORDER = "#44475a"
MUTED = "#a9a9b8"
WARNING = "#f1fa8c"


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
        timeout=60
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
      contributionTypes: [
        COMMIT,
        ISSUE,
        PULL_REQUEST,
        REPOSITORY
      ]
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


# Fetch accessible repositories
repos_query = """
query($username: String!, $cursor: String) {
  user(login: $username) {
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        stargazerCount
      }
    }
  }
}
"""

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

    if not repositories["pageInfo"]["hasNextPage"]:
        break

    cursor = repositories["pageInfo"]["endCursor"]


# Analyze source code using cloc
print(
    "Starting source code analysis...",
    flush=True
)

languages, language_colors, analysis_info = get_language_stats(
    USERNAME,
    TOKEN
)

total_lines = sum(languages.values())

print(
    f"Total source code lines: {total_lines:,}",
    flush=True
)

print(
    f"Languages detected: {len(languages)}",
    flush=True
)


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

total_contributions = contributions[
    "contributionCalendar"
]["totalContributions"]

stats = [
    (
        "Total Stars Earned",
        total_stars
    ),
    (
        "Contributions (Last 12 Months)",
        total_contributions
    ),
    (
        "Total Pull Requests",
        total_prs
    ),
    (
        "Total Issues",
        user["issues"]["totalCount"]
    ),
    (
        "PR Reviews (Last 12 Months)",
        contributions["totalPullRequestReviewContributions"]
    ),
    (
        "Merged Pull Requests",
        merged_prs
    ),
    (
        "PR Merge Rate",
        f"{merge_rate:.1f}%"
    ),
    (
        "Contributed Repositories",
        user["repositoriesContributedTo"]["totalCount"]
    ),
    (
        "Accessible Non-Fork Repositories",
        total_repositories
    ),
    (
        "Followers",
        user["followers"]["totalCount"]
    )
]

stats_content = ""

for i, (label, value) in enumerate(stats):

    y = 68 + i * 23

    formatted_value = (
        f"{value:,}"
        if isinstance(value, int)
        else str(value)
    )

    stats_content += f"""
    <circle cx="29"
            cy="{y - 5}"
            r="4"
            fill="{ICON}"/>

    <text x="43"
          y="{y}"
          font-size="13"
          fill="{TEXT}">
      {escape(label)}
    </text>

    <text x="390"
          y="{y}"
          font-size="13"
          font-weight="600"
          text-anchor="end"
          fill="{TEXT}">
      {escape(formatted_value)}
    </text>
    """

scope_label = (
    "Authorized public and private data"
    if analysis_info["includes_private"]
    else "Public data only"
)

stats_content += f"""
<text x="25"
      y="318"
      font-size="11"
      fill="{MUTED}">
  {escape(scope_label)}
</text>
"""

stats_svg = create_svg(
    420,
    355,
    "Helena's GitHub Stats",
    stats_content
)


# Generate languages card
top_languages = sorted(
    languages.items(),
    key=lambda item: item[1],
    reverse=True
)[:8]

langs_content = ""

bar_x = 25
bar_y = 60
bar_width = 370
bar_height = 12

current_x = bar_x

if total_lines > 0:

    # Background represents remaining languages
    langs_content += f"""
    <rect x="{bar_x}"
          y="{bar_y}"
          width="{bar_width}"
          height="{bar_height}"
          rx="5"
          fill="{BORDER}"/>
    """

    # Stacked language bar
    for name, lines in top_languages:

        width = lines / total_lines * bar_width

        color = language_colors.get(
            name,
            "#858585"
        )

        langs_content += f"""
        <rect x="{current_x:.2f}"
              y="{bar_y}"
              width="{width:.2f}"
              height="{bar_height}"
              fill="{color}"/>
        """

        current_x += width

    # Language legend
    for i, (name, lines) in enumerate(top_languages):

        percentage = lines / total_lines * 100

        color = language_colors.get(
            name,
            "#858585"
        )

        y = 100 + i * 23

        langs_content += f"""
        <circle cx="32"
                cy="{y - 5}"
                r="5"
                fill="{color}"/>

        <text x="47"
              y="{y}"
              font-size="13"
              fill="{TEXT}">
          {escape(name)}
        </text>

        <text x="390"
              y="{y}"
              font-size="13"
              text-anchor="end"
              fill="{TEXT}">
          {percentage:.2f}%
        </text>
        """

    others = 100 * (
        total_lines - sum(
            lines for _, lines in top_languages
        )
    ) / total_lines

    if others > 0.005:

        langs_content += f"""
        <text x="25"
              y="282"
              font-size="11"
              fill="{MUTED}">
          Other languages: {others:.2f}%
        </text>
        """

    langs_content += f"""
    <text x="25"
          y="300"
          font-size="11"
          fill="{TEXT}">
      Total source lines: {total_lines:,}
    </text>
    """

    analyzed = analysis_info["analyzed"]
    skipped = analysis_info["skipped"]

    total_eligible = analyzed + skipped

    coverage_label = (
        f"Repositories analyzed: "
        f"{analyzed}/{total_eligible}"
    )

    langs_content += f"""
    <text x="25"
          y="317"
          font-size="11"
          fill="{MUTED}">
      {escape(coverage_label)}
    </text>
    """

    if analysis_info["partial"]:

        footer = "Partial analysis - some data excluded"
        footer_color = WARNING

    elif analysis_info["includes_private"]:

        footer = "Includes authorized private data"
        footer_color = MUTED

    else:

        footer = "Public repositories only"
        footer_color = MUTED

    langs_content += f"""
    <text x="25"
          y="335"
          font-size="11"
          fill="{footer_color}">
      {escape(footer)}
    </text>
    """

else:

    langs_content = f"""
    <text x="25"
          y="100"
          font-size="14"
          fill="{TEXT}">
      No language data available.
    </text>
    """

langs_svg = create_svg(
    420,
    355,
    "Languages by Lines of Code",
    langs_content
)


# Save SVG files
Path("github-stats.svg").write_text(
    stats_svg,
    encoding="utf-8"
)

Path("github-top-langs.svg").write_text(
    langs_svg,
    encoding="utf-8"
)

print(
    "GitHub stats generated successfully!",
    flush=True
)

print(
    "GitHub top languages generated successfully!",
    flush=True
)
