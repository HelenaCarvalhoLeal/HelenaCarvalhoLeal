
import os
import requests
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime, timedelta, timezone

USERNAME = "HelenaCarvalhoLeal"
TOKEN = os.environ["GITHUB_TOKEN"]

end = datetime.now(timezone.utc)
start = end - timedelta(days=30)

query = """
query($username: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $username) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

response = requests.post(
    "https://api.github.com/graphql",
    headers={"Authorization": f"Bearer {TOKEN}"},
    json={
        "query": query,
        "variables": {
            "username": USERNAME,
            "from": start.isoformat(),
            "to": end.isoformat()
        }
    },
    timeout=30
)

response.raise_for_status()
result = response.json()

if result.get("errors"):
    raise RuntimeError(result["errors"])

calendar = result["data"]["user"][
    "contributionsCollection"
]["contributionCalendar"]

days = sorted(
    [
        day
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ],
    key=lambda day: day["date"]
)

dates = [
    datetime.fromisoformat(day["date"])
    for day in days
]

counts = [
    day["contributionCount"]
    for day in days
]

# Graph configuration
fig, ax = plt.subplots(figsize=(12, 3.8))

fig.patch.set_facecolor("#2c2c34")
ax.set_facecolor("#2c2c34")

# Activity line
ax.plot(
    dates,
    counts,
    color="#b13583",
    linewidth=2.5,
    marker="o",
    markersize=4,
    markerfacecolor="#ff9494",
    markeredgecolor="#ff9494"
)

# Filled area
ax.fill_between(
    dates,
    counts,
    color="#b13583",
    alpha=0.25
)

# Title
ax.set_title(
    "Helena's GitHub Activity Graph",
    color="#ff91a4",
    fontsize=16,
    pad=15
)

# Axis configuration
ax.set_ylabel("Contributions", color="#ff91a4")
ax.tick_params(colors="#ff91a4")

ax.xaxis.set_major_formatter(
    mdates.DateFormatter("%b %d")
)

ax.xaxis.set_major_locator(
    mdates.DayLocator(interval=3)
)

ax.yaxis.get_major_locator().set_params(integer=True)
ax.set_ylim(bottom=0)

# Grid
ax.grid(alpha=0.12, color="white")

# Remove borders
for spine in ax.spines.values():
    spine.set_visible(False)

plt.tight_layout()

# Save SVG in the repository root
plt.savefig(
    "github-activity.svg",
    format="svg",
    bbox_inches="tight",
    metadata={"Date": None}
)

plt.close()

print("GitHub activity graph generated successfully!")
