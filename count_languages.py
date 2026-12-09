
import io
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from collections import defaultdict

import requests


EXCLUDED_DIRS = {
    ".git",
    ".github",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "target",
    "coverage",
    "__pycache__",
    ".ipynb_checkpoints",
    ".idea",
    ".vscode",
    "site-packages",
    "third_party",
}

EXCLUDED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "composer.lock",
    "poetry.lock",
    "github-activity.svg",
    "github-stats.svg",
    "github-top-langs.svg",
    "generate_activity.py",
    "generate_stats.py",
    "count_languages.py",
}

NOTEBOOK_EXTENSIONS = {
    "python": ".py",
    "python3": ".py",
    "r": ".r",
    "julia": ".jl",
    "javascript": ".js",
    "typescript": ".ts",
    "scala": ".scala",
    "java": ".java",
    "bash": ".sh",
    "shell": ".sh",
    "matlab": ".m",
    "c++": ".cpp",
    "c": ".c",
}

LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Java": "#b07219",
    "C": "#555555",
    "C++": "#f34b7d",
    "C#": "#178600",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "PHP": "#4F5D95",
    "R": "#198CE7",
    "Julia": "#a270ba",
    "SQL": "#e38c00",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "Ruby": "#701516",
    "Bourne Shell": "#89e051",
    "MATLAB": "#e16737",
    "Scala": "#c22d40",
    "SCSS": "#c6538c",
    "TeX": "#3D6117",
}

NON_CODE_LANGUAGES = {
    "Markdown",
    "Text",
    "JSON",
    "YAML",
    "XML",
    "SVG",
    "CSV",
    "TOML",
    "INI",
    "Jupyter Notebook",
}


def notebook_to_source(raw):
    notebook = json.loads(raw.decode("utf-8-sig"))

    metadata = notebook.get("metadata", {})

    language = (
        metadata.get("language_info", {}).get("name")
        or metadata.get("kernelspec", {}).get("language")
        or metadata.get("kernelspec", {}).get("name")
        or ""
    ).lower()

    extension = NOTEBOOK_EXTENSIONS.get(language)

    if extension is None:
        return None, None

    code_cells = []

    for cell in notebook.get("cells", []):

        if cell.get("cell_type") != "code":
            continue

        source = cell.get("source", "")

        if isinstance(source, list):
            source = "".join(source)

        if source.strip():
            code_cells.append(source)

    return extension, "\n\n".join(code_cells)


def should_ignore(path):

    if any(
        part.lower() in EXCLUDED_DIRS
        for part in path.parts[:-1]
    ):
        return True

    if path.name.lower() in EXCLUDED_FILES:
        return True

    if path.name.lower().endswith(
        (".min.js", ".min.css", ".map", ".lock")
    ):
        return True

    return False


def analyze_archive(content):

    counts = defaultdict(int)

    with tempfile.TemporaryDirectory() as temp_dir:

        root = Path(temp_dir)

        with zipfile.ZipFile(io.BytesIO(content)) as archive:

            # Prevent excessively large archives.
            total_size = sum(
                item.file_size
                for item in archive.infolist()
            )

            if total_size > 500 * 1024 * 1024:
                raise RuntimeError("Archive exceeds size limit.")

            for item in archive.infolist():

                if item.is_dir():
                    continue

                parts = Path(item.filename).parts[1:]

                if not parts:
                    continue

                relative = Path(*parts)

                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                ):
                    continue

                if should_ignore(relative):
                    continue

                if item.file_size > 20 * 1024 * 1024:
                    continue

                raw = archive.read(item)

                if relative.suffix.lower() == ".ipynb":

                    try:
                        extension, source = notebook_to_source(raw)
                    except (ValueError, UnicodeError):
                        continue

                    if not extension or not source:
                        continue

                    destination = root / relative.with_name(
                        relative.name + extension
                    )

                    destination.parent.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    destination.write_text(
                        source,
                        encoding="utf-8"
                    )

                else:

                    destination = root / relative

                    destination.parent.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    destination.write_bytes(raw)

        process = subprocess.run(
            [
                "cloc",
                str(root),
                "--json",
                "--quiet",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=180
        )

        if not process.stdout.strip():
            return counts

        result = json.loads(process.stdout)

        for language, values in result.items():

            if language in {
                "header",
                "SUM"
            } | NON_CODE_LANGUAGES:
                continue

            if isinstance(values, dict):
                counts[language] += values.get("code", 0)

    return counts


def get_language_stats(username, token):

    session = requests.Session()

    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    })

    repositories = []

    if token.startswith("ghs_"):
        url = f"https://api.github.com/users/{username}/repos"
    
        params = {
            "per_page": 100,
            "type": "owner",
        }
    else:
        url = "https://api.github.com/user/repos"
    
        params = {
            "per_page": 100,
            "visibility": "all",
            "affiliation": "owner",
        }

    while url:

        response = session.get(
            url,
            params=params,
            timeout=60
        )

        response.raise_for_status()

        repositories.extend(response.json())

        url = response.links.get(
            "next", {}
        ).get("url")

        params = None

    totals = defaultdict(int)
    analyzed = 0
    skipped = 0

    for repo in repositories:

        if repo["owner"]["login"].lower() != username.lower():
            continue

        if repo["fork"]:
            continue

        if repo["size"] == 0:
            continue

        # Avoid counting the profile automation itself.
        if repo["name"].lower() == username.lower():
            continue

        archive_url = (
            "https://api.github.com/repos/"
            f"{repo['full_name']}/zipball"
        )

        try:

            response = session.get(
                archive_url,
                timeout=180
            )

            response.raise_for_status()

            counts = analyze_archive(response.content)

            for language, lines in counts.items():
                totals[language] += lines

            analyzed += 1

        except (
            requests.RequestException,
            RuntimeError,
            ValueError,
            zipfile.BadZipFile,
            subprocess.SubprocessError,
        ):
            skipped += 1

    # Do not expose private repository names in logs.
    print(f"Repositories analyzed: {analyzed}")
    print(f"Repositories skipped: {skipped}")

    if not totals or skipped:
        raise RuntimeError(
            "Language analysis incomplete. "
            "Check repository access and size limits."
        )

    colors = {
        language: LANGUAGE_COLORS.get(
            language,
            "#858585"
        )
        for language in totals
    }

    return dict(totals), colors
