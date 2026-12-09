
import os
import math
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
RANK_COLOR = "#ff79c6"


# GitHub API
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


# GitHub Readme Stats rank algorithm
# Adapted from:
# https://github.com/anuraghazra/github-readme-stats
# src/calculateRank.js


def exponential_cdf(x):
    return 1 - 2 ** (-x)


def log_normal_cdf(x):
    return x / (1 + x)


def calculate_rank(
    commits,
    prs,
    issues,
    reviews,
    stars,
    followers,
    all_commits=False
):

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

    weighted_score = (
        commits_weight
        * exponential_cdf(commits / commits_median)

        + prs_weight
        * exponential_cdf(prs / prs_median)

        + issues_weight
        * exponential_cdf(issues / issues_median)

        + reviews_weight
        * exponential_cdf(reviews / reviews_median)

        + stars_weight
        * log_normal_cdf(stars / stars_median)

        + followers_weight
        * log_normal_cdf(followers / followers_median)
    )

    percentile = 100 * (
        1 - weighted_score / total_weight
    )

    thresholds = [
        1,
        12.5,
        25,
        37.5,
        50,
        62.5,
        75,
        87.5,
        100
    ]

    levels = [
        "S",
        "A+",
        "A",
        "A-",
        "B+",
        "B",
        "B-",
        "C+",
        "C"
    ]

    level = "C"

    for threshold, candidate in zip(
        thresholds,
        levels
    ):

        if percentile <= threshold:

            level = candidate
            break

    return level, percentile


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


# Extract statistics
total_prs = user["pullRequests"]["totalCount"]

merged_prs = user["mergedPRs"]["totalCount"]

total_issues = user["issues"]["totalCount"]

total_followers = user["followers"]["totalCount"]

contributions = user["contributionsCollection"]

total_commits = contributions[
    "totalCommitContributions"
]

total_reviews = contributions[
    "totalPullRequestReviewContributions"
]

total_contributions = contributions[
    "contributionCalendar"
]["totalContributions"]

merge_rate = (
    merged_prs / total_prs * 100
    if total_prs else 0
)


# Calculate GitHub Rank
rank_level, rank_percentile = calculate_rank(
    commits=total_commits,
    prs=total_prs,
    issues=total_issues,
    reviews=total_reviews,
    stars=total_stars,
    followers=total_followers,
    all_commits=False
)

print(
    f"GitHub Rank: {rank_level}",
    flush=True
)

print(
    f"Estimated rank percentile: "
    f"{rank_percentile:.2f}",
    flush=True
)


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
     width="{width}"
     height="{height}"
     viewBox="0 0 {width} {height}">

  <rect x="0.5"
        y="0.5"
        width="{width - 1}"
        height="{height - 1}"
        rx="8"
        fill="{BACKGROUND}"
        stroke="{BORDER}"/>

  <g font-family="Segoe UI, Arial, sans-serif">

    <text x="25"
          y="36"
          font-size="19"
          font-weight="600"
          fill="{TITLE}">
      {escape(title)}
    </text>

    {content}

  </g>

</svg>
"""


# Generate rank circle
def create_rank_circle(
    level,
    percentile,
    cx=422,
    cy=173,
    radius=57
):

    circumference = 2 * math.pi * radius

    progress = max(
        0,
        min(1, (100 - percentile) / 100)
    )

    dash_offset = circumference * (
        1 - progress
    )

    return f"""

    <!-- Rank circle background -->
    <circle
        cx="{cx}"
        cy="{cy}"
        r="{radius}"
        fill="none"
        stroke="{RANK_COLOR}"
        stroke-opacity="0.17"
        stroke-width="8"
    />

    <!-- Rank circle progress -->
    <circle
        cx="{cx}"
        cy="{cy}"
        r="{radius}"
        fill="none"
        stroke="{RANK_COLOR}"
        stroke-width="8"
        stroke-linecap="round"
        stroke-dasharray="{circumference:.4f}"
        stroke-dashoffset="{dash_offset:.4f}"
        transform="rotate(-90 {cx} {cy})"
    />

    <!-- Rank letter -->
    <text
        x="{cx}"
        y="{cy + 12}"
        font-size="39"
        font-weight="700"
        text-anchor="middle"
        fill="{TEXT}">
        {escape(level)}
    </text>

    <!-- Rank label -->
    <text
        x="{cx}"
        y="{cy + radius + 27}"
        font-size="12"
        font-weight="600"
        text-anchor="middle"
        fill="{MUTED}">
        Activity Rank
    </text>

    <!-- Methodology label -->
    <text
        x="{cx}"
        y="{cy + radius + 44}"
        font-size="9"
        text-anchor="middle"
        fill="{MUTED}">
        Readme Stats model
    </text>

    """


# Generate statistics card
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
        total_issues
    ),
    (
        "PR Reviews (Last 12 Months)",
        total_reviews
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
        total_followers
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

    <text x="320"
          y="{y}"
          font-size="13"
          font-weight="600"
          text-anchor="end"
          fill="{TEXT}">
      {escape(formatted_value)}
    </text>

    """


# Add rank circle to stats card
stats_content += create_rank_circle(
    rank_level,
    rank_percentile
)


# Stats card footer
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


# Wider card to accommodate the rank circle
stats_svg = create_svg(
    520,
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
bar_width = 470
bar_height = 12

current_x = bar_x

if total_lines > 0:

    # Background for remaining languages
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

        <text x="495"
              y="{y}"
              font-size="13"
              text-anchor="end"
              fill="{TEXT}">
          {percentage:.2f}%
        </text>

        """

    # Calculate remaining languages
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

    # Total source lines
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

    # Analysis scope and warnings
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


# Match statistics card dimensions
langs_svg = create_svg(
    520,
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

print(
    f"Final rank: {rank_level}",
    flush=True
)
