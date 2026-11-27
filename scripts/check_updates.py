import os
import requests
import yaml
from dotenv import load_dotenv

load_dotenv()

GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
ENDC = "\033[0m"


def get_github_releases(repo_owner, repo_name):
    """Fetches release data from the GitHub API."""
    url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases"
    headers = {}
    if "GITHUB_TOKEN" in os.environ:
        headers["Authorization"] = f"token {os.environ['GITHUB_TOKEN']}"
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"{RED}Error fetching releases for {repo_owner}/{repo_name}: {e}{ENDC}")
        return None


def get_latest_releases(releases):
    """Finds the latest stable and newer pre-release from a list of releases."""
    latest_release = None
    latest_prerelease = None

    for release in releases:
        if release.get("draft"):
            continue

        if release.get("prerelease"):
            if not latest_prerelease and not latest_release:
                latest_prerelease = release
        else:
            if not latest_release:
                latest_release = release
                break

    return latest_release, latest_prerelease


def check_updates(packages_file="packages.yaml"):
    """Check updates based on the provided packages.yaml file."""
    if not os.path.exists(packages_file):
        print(f"{RED}Error: '{packages_file}' not found.{ENDC}")
        return

    with open(packages_file, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)

    print(f"{GREEN}Info: Checking for package updates...{ENDC}")
    update_summary = []

    for package, data in config_data["packages"].items():
        if data.get("is_clone", False):
            continue

        repo_owner, repo_name = package.split("/")
        current_version = str(data.get("version", ""))

        releases = get_github_releases(repo_owner, repo_name)
        if releases is None:
            update_summary.append(
                {"package": package, "status": "error", "current": current_version}
            )
            continue

        latest_release, latest_prerelease = get_latest_releases(releases)
        info = {"package": package, "current": current_version}

        if latest_release:
            latest_version = latest_release["tag_name"]
            if latest_version != current_version:
                info["status"] = "update_available"
                info["latest"] = latest_version
            else:
                info["status"] = "up_to_date"
        else:
            info["status"] = "no_release"

        if latest_prerelease:
            prerelease_version = latest_prerelease["tag_name"]
            if prerelease_version != current_version and (
                not latest_release or prerelease_version != latest_release["tag_name"]
            ):
                info["prerelease"] = prerelease_version

        update_summary.append(info)

    print(f"\n{GREEN}Info: Update Summary:{ENDC}")
    for info in update_summary:
        package_name = info["package"]
        current_ver = info["current"]
        prerelease_note = (
            f" (Pre-release: {info['prerelease']})" if "prerelease" in info else ""
        )

        if info.get("status") == "update_available":
            print(
                f"{YELLOW}{package_name}: {current_ver} ->"
                f" {info['latest']}{prerelease_note}{ENDC}"
            )
        elif info.get("status") == "up_to_date":
            print(
                f"{GREEN}{package_name}: {current_ver} (Up to"
                f" date){prerelease_note}{ENDC}"
            )
        elif info.get("status") == "no_release":
            print(
                f"{RED}{package_name}: {current_ver} (No stable release"
                f" found){prerelease_note}{ENDC}"
            )
        elif info.get("status") == "error":
            print(f"{RED}{package_name}: Error checking for updates{ENDC}")


if __name__ == "__main__":
    check_updates("packages.yaml")
