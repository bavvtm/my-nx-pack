import os
import re
from dotenv import load_dotenv
import requests
import yaml

load_dotenv()

GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
ENDC = "\033[0m"


def get_latest_tag(repo_owner, repo_name, include_prerelease=False):
    """Fetches the latest release tag name from GitHub API, optionally including pre-releases."""
    url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases"
    headers = {}
    if "GITHUB_TOKEN" in os.environ:
        headers["Authorization"] = f"token {os.environ['GITHUB_TOKEN']}"

    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        releases = response.json()
    except requests.exceptions.RequestException as e:
        print(f"{RED}Error fetching releases for {repo_owner}/{repo_name}: {e}{ENDC}")
        return None

    for release in releases:
        if release.get("draft"):
            continue
        if include_prerelease or not release.get("prerelease"):
            return release.get("tag_name")

    return None


def write_updates_md(updated_packages, output_file="UPDATES.md"):
    """Writes a simple Markdown bullet list of updated packages."""
    lines = [
        f"- {item['package']}: {item['old']} -> {item['new']}"
        for item in updated_packages
    ]

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"{GREEN}Info: Saved update list to '{output_file}'.{ENDC}")


def update_yaml_versions(packages_file="packages.yaml", updates_file="UPDATES.md"):
    """Checks for latest GitHub releases, rewrites packages.yaml, and generates UPDATES.md."""
    if not os.path.exists(packages_file):
        print(f"{RED}Error: '{packages_file}' not found.{ENDC}")
        return

    with open(packages_file, "r", encoding="utf-8") as f:
        raw_content = f.read()

    config_data = yaml.safe_load(raw_content)
    default_config = config_data.get("default", {})
    include_prerelease = bool(default_config.get("pre_release", False))
    packages = config_data.get("packages", {})

    mode_label = "including pre-releases" if include_prerelease else "stable only"
    print(
        f"{GREEN}Info: Checking and updating package versions ({mode_label})...{ENDC}\n"
    )
    updated_packages = []

    for package, data in packages.items():
        if data.get("is_clone", False):
            continue

        repo_owner, repo_name = package.split("/")
        current_version = str(data.get("version", ""))

        # Opsional: bisa juga override per-paket jika suatu saat ditambahkan di packages.yaml
        pkg_prerelease = bool(data.get("pre_release", include_prerelease))

        latest_version = get_latest_tag(repo_owner, repo_name, pkg_prerelease)
        if not latest_version:
            print(f"{RED}{package}: Failed to retrieve latest version{ENDC}")
            continue

        if latest_version == current_version:
            print(f"{GREEN}{package}: {current_version} (Already up to date){ENDC}")
            continue

        pkg_pattern = re.compile(
            rf'(["\']?{re.escape(package)}["\']?:\s*\n(?:[ \t]+.*\n)*?[ \t]+version:\s*["\']?){re.escape(current_version)}(["\']?)'
        )
        new_content, count = pkg_pattern.subn(
            rf"\g<1>{latest_version}\g<2>", raw_content, count=1
        )

        if count > 0:
            raw_content = new_content
            updated_packages.append(
                {"package": package, "old": current_version, "new": latest_version}
            )
            print(
                f"{YELLOW}{package}: Updated {current_version} ->"
                f" {latest_version}{ENDC}"
            )

            # hekate
            if package == "CTCaer/hekate":
                old_num = current_version.lstrip("v")
                new_num = latest_version.lstrip("v")
                raw_content = raw_content.replace(
                    f"hekate_ctcaer_{old_num}.bin", f"hekate_ctcaer_{new_num}.bin"
                )
        else:
            print(
                f"{RED}{package}: Could not locate version field to rewrite in"
                f" {packages_file}{ENDC}"
            )

    if updated_packages:
        with open(packages_file, "w", encoding="utf-8") as f:
            f.write(raw_content)
        print(
            f"\n{GREEN}Success: Rewrote {len(updated_packages)} package(s) in"
            f" '{packages_file}'.{ENDC}"
        )
        write_updates_md(updated_packages, updates_file)
    else:
        print(
            f"\n{GREEN}Info: All packages are already up to date. No changes"
            f" written.{ENDC}"
        )


if __name__ == "__main__":
    update_yaml_versions("packages.yaml", "UPDATES.md")
