
import io
import json
import os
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
    "external",
    "bower_components",
    ".next",
    ".nuxt",
    ".cache",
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
    "python2": ".py",
    "python3": ".py",
    "ipython": ".py",
    "r": ".r",
    "ir": ".r",
    "julia": ".jl",
    "javascript": ".js",
    "typescript": ".ts",
    "scala": ".scala",
    "java": ".java",
    "bash": ".sh",
    "shell": ".sh",
    "matlab": ".m",
    "octave": ".m",
    "c++": ".cpp",
    "c": ".c",
    "rust": ".rs",
    "go": ".go",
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
    "Bourne Again Shell": "#89e051",
    "MATLAB": "#e16737",
    "Scala": "#c22d40",
    "SCSS": "#c6538c",
    "Sass": "#a53b70",
    "TeX": "#3D6117",
    "LaTeX": "#3D6117",
    "Vuejs Component": "#41b883",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
    "Dart": "#00B4AB",
    "Perl": "#0298c3",
    "Lua": "#000080",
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

LANGUAGE_ALIASES = {
    "Bourne Again Shell": "Bourne Shell",
    "Vuejs Component": "Vue",
    "TeX": "LaTeX",
}

LANGUAGE_COLORS["Vue"] = "#41b883"

MAX_ARCHIVE_SIZE = 500 * 1024 * 1024
MAX_FILE_SIZE = 20 * 1024 * 1024

DOWNLOAD_TIMEOUT = 300
CLOC_TIMEOUT = 300


def notebook_to_source(raw):

    notebook = json.loads(raw.decode("utf-8-sig"))

    metadata = notebook.get("metadata", {})

    language = (
        metadata.get("language_info", {}).get("name")
        or metadata.get("kernelspec", {}).get("language")
        or metadata.get("kernelspec", {}).get("name")
        or ""
    ).lower().strip()

    extension = NOTEBOOK_EXTENSIONS.get(language)

    if extension is None:

        if language.startswith("python"):
            extension = ".py"

        elif language.startswith("julia"):
            extension = ".jl"

    if extension is None:
        return None, None

    code_cells = []

    for cell in notebook.get("cells", []):

        if cell.get("cell_type") != "code":
            continue

        source = cell.get("source", "")

        if isinstance(source, list):
            source = "".join(source)

        if not isinstance(source, str):
            continue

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
        (
            ".min.js",
            ".min.css",
            ".map",
            ".lock",
            ".bundle.js",
            ".generated.js",
            ".generated.ts",
        )
    ):
        return True

    return False


def analyze_archive(content):

    counts = defaultdict(int)

    skipped_files = 0

    with tempfile.TemporaryDirectory() as temp_dir:

        root = Path(temp_dir)

        with zipfile.ZipFile(content) as archive:

            total_size = sum(
                item.file_size
                for item in archive.infolist()
            )

            if total_size > MAX_ARCHIVE_SIZE:
                raise RuntimeError("archive_size_limit")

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
                    skipped_files += 1
                    continue

                if should_ignore(relative):
                    continue

                if item.file_size > MAX_FILE_SIZE:
                    skipped_files += 1
                    continue

                raw = archive.read(item)

                if relative.suffix.lower() == ".ipynb":

                    try:

                        extension, source = notebook_to_source(
                            raw
                        )

                    except (ValueError, UnicodeError, TypeError):

                        skipped_files += 1
                        continue

                    if extension is None:
                        skipped_files += 1
                        continue

                    if not source:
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
            timeout=CLOC_TIMEOUT
        )

        if not process.stdout.strip():
            return counts, skipped_files

        result = json.loads(process.stdout)

        for language, values in result.items():

            if language in (
                {"header", "SUM"} | NON_CODE_LANGUAGES
            ):
                continue

            if isinstance(values, dict):

                normalized = LANGUAGE_ALIASES.get(
                    language,
                    language
                )

                counts[normalized] += values.get("code", 0)

    return counts, skipped_files


def get_language_stats(username, token):

    session = requests.Session()

    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    })

    has_pat = (
        os.environ.get("HAS_PROFILE_TOKEN", "false")
        .lower() == "true"
    )

    if has_pat:

        print(
            "Mode: authorized public and private repositories",
            flush=True
        )

        url = "https://api.github.com/user/repos"

        params = {
            "per_page": 100,
            "visibility": "all",
            "affiliation": "owner",
        }

        listing_session = session

    else:

        print(
            "Mode: public repositories only",
            flush=True
        )

        url = (
            "https://api.github.com/users/"
            f"{username}/repos"
        )

        params = {
            "per_page": 100,
            "type": "owner",
        }

        listing_session = requests.Session()

        listing_session.headers.update({
            "Accept": "application/vnd.github+json",
        })

    repositories = []

    while url:

        response = listing_session.get(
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

    eligible = []

    for repo in repositories:

        if repo["owner"]["login"].lower() != username.lower():
            continue

        if repo["fork"]:
            continue

        if repo["size"] == 0:
            continue

        if repo["name"].lower() == username.lower():
            continue

        eligible.append(repo)

    totals = defaultdict(int)

    analyzed = 0
    skipped = 0
    total_skipped_files = 0

    print(
        f"Eligible repositories: {len(eligible)}",
        flush=True
    )

    for index, repo in enumerate(eligible, start=1):

        repo_label = (
            "[Private repository]"
            if repo.get("private")
            else repo["name"]
        )

        print(
            f"[{index}/{len(eligible)}] "
            f"Analyzing {repo_label}",
            flush=True
        )

        archive_url = (
            "https://api.github.com/repos/"
            f"{repo['full_name']}/zipball"
        )

        try:

            download_session = (
                session
                if repo.get("private")
                else listing_session
            )

            with tempfile.TemporaryFile() as archive_file:

                with download_session.get(
                    archive_url,
                    timeout=DOWNLOAD_TIMEOUT,
                    stream=True
                ) as response:

                    response.raise_for_status()

                    downloaded = 0

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):

                        if not chunk:
                            continue

                        downloaded += len(chunk)

                        if downloaded > MAX_ARCHIVE_SIZE:
                            raise RuntimeError(
                                "archive_size_limit"
                            )

                        archive_file.write(chunk)

                archive_file.seek(0)

                counts, skipped_files = analyze_archive(
                    archive_file
                )

            for language, lines in counts.items():
                totals[language] += lines

            analyzed += 1

            total_skipped_files += skipped_files

            print(
                "Repository analyzed successfully.",
                flush=True
            )

        except (
            requests.RequestException,
            RuntimeError,
            ValueError,
            zipfile.BadZipFile,
            subprocess.SubprocessError,
            OSError,
        ) as exc:

            skipped += 1

            print(
                f"WARNING: Could not analyze {repo_label}",
                flush=True
            )

            print(
                f"Error type: {type(exc).__name__}",
                flush=True
            )

            if isinstance(exc, requests.HTTPError):

                if exc.response is not None:

                    print(
                        f"HTTP status: {exc.response.status_code}",
                        flush=True
                    )

            elif isinstance(exc, subprocess.TimeoutExpired):

                print(
                    "Reason: cloc execution timeout",
                    flush=True
                )

            elif isinstance(exc, requests.Timeout):

                print(
                    "Reason: download timeout",
                    flush=True
                )

            elif (
                isinstance(exc, RuntimeError)
                and str(exc) == "archive_size_limit"
            ):

                print(
                    "Reason: archive exceeds size limit",
                    flush=True
                )

            elif isinstance(exc, subprocess.CalledProcessError):

                print(
                    f"cloc exit code: {exc.returncode}",
                    flush=True
                )

    print("-" * 40, flush=True)

    print(
        f"Repositories analyzed: {analyzed}",
        flush=True
    )

    print(
        f"Repositories skipped: {skipped}",
        flush=True
    )

    print(
        f"Files skipped: {total_skipped_files}",
        flush=True
    )

    totals = {
        language: lines
        for language, lines in totals.items()
        if lines > 0
    }

    if not totals:

        raise RuntimeError(
            "No source code could be analyzed."
        )

    if skipped or total_skipped_files:

        print(
            "WARNING: Language statistics are partial.",
            flush=True
        )

    colors = {
        language: LANGUAGE_COLORS.get(
            language,
            "#858585"
        )
        for language in totals
    }

    analysis_info = {
        "analyzed": analyzed,
        "skipped": skipped,
        "skipped_files": total_skipped_files,
        "includes_private": has_pat,
        "partial": bool(skipped or total_skipped_files),
    }

    return totals, colors, analysis_info
