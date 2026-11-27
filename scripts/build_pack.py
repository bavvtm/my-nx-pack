import argparse
import fnmatch
import os
import shutil
import zipfile
from dotenv import load_dotenv
import requests
import yaml

load_dotenv()

GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
ENDC = "\033[0m"


def ensure_directory_exists(path):
    """Ensure that the specified directory exists."""
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def extract_zip(zip_path, subfolder_pattern, dest_dir):
    """Extracts files matching a subfolder pattern from a ZIP archive to a destination directory."""
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        for member in zip_ref.namelist():
            if member.endswith("/"):
                continue

            clean_pattern_base = subfolder_pattern.split("*")[0].lower()
            member_lower = member.lower()
            if clean_pattern_base in member_lower:
                start_index = member_lower.find(clean_pattern_base)
                clean_rel_path = member[start_index:]

                if fnmatch.fnmatch(clean_rel_path.lower(), subfolder_pattern.lower()):
                    target_path = os.path.join(dest_dir, clean_rel_path)
                    ensure_directory_exists(os.path.dirname(target_path))

                    with (
                        zip_ref.open(member) as source,
                        open(target_path, "wb") as target,
                    ):
                        shutil.copyfileobj(source, target)


def download_github_repo(cache_dir, repo_owner, repo_name, version):
    """Downloads a source code ZIP archive from a GitHub repository branch or tag."""
    download_url = (
        f"https://github.com/{repo_owner}/{repo_name}/archive/refs/heads/{version}.zip"
    )
    downloaded = []
    headers = {}
    if "GITHUB_TOKEN" in os.environ:
        headers["Authorization"] = f"token {os.environ['GITHUB_TOKEN']}"

    local_filename = os.path.join(cache_dir, f"{repo_name}-{version}.zip")
    if os.path.exists(local_filename):
        print(
            f"{YELLOW}Info: {local_filename} already exists. Skipping download.{ENDC}"
        )
        downloaded.append(local_filename)
        return downloaded

    try:
        with requests.get(download_url, stream=True, headers=headers) as r:
            r.raise_for_status()
            with open(local_filename, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
            downloaded.append(local_filename)
    except requests.exceptions.RequestException as e:
        print(f"{RED}Error downloading for {repo_owner}/{repo_name}: {e}{ENDC}")

    return downloaded


def download_github_release(
    cache_dir, repo_owner, repo_name, version, asset_patterns=["*"]
):
    """Downloads release asset from a GitHub repository."""
    api_url = (
        f"https://api.github.com/repos/{repo_owner}/{repo_name}/releases/tags/{version}"
    )
    downloaded = []
    headers = {}
    if "GITHUB_TOKEN" in os.environ:
        headers["Authorization"] = f"token {os.environ['GITHUB_TOKEN']}"
    try:
        response = requests.get(api_url, headers=headers)
        response.raise_for_status()
        response_data = response.json()
    except requests.exceptions.RequestException as e:
        print(f"{RED}Error fetching releases for {repo_owner}/{repo_name}: {e}{ENDC}")
        return None

    assets = response_data.get("assets", [])
    if not assets:
        print(
            f"{YELLOW}Warning: No assets found for {repo_owner}/{repo_name} version"
            f" {version}.{ENDC}"
        )
        return None

    for pattern in asset_patterns:
        pattern_str = pattern if isinstance(pattern, str) else pattern.get("name")
        for asset in assets:
            if fnmatch.fnmatch(asset["name"], pattern_str):
                download_url = asset["browser_download_url"]
                local_filename = os.path.join(cache_dir, asset["name"])
                if os.path.exists(local_filename):
                    print(
                        f"{YELLOW}Info: {local_filename} already exists. Skipping"
                        f" download.{ENDC}"
                    )
                    if local_filename not in downloaded:
                        downloaded.append(local_filename)
                    continue

                try:
                    with requests.get(download_url, stream=True) as r:
                        r.raise_for_status()
                        with open(local_filename, "wb") as f:
                            for chunk in r.iter_content(chunk_size=8192):
                                f.write(chunk)
                    if local_filename not in downloaded:
                        downloaded.append(local_filename)
                except requests.exceptions.RequestException as e:
                    print(f"{RED}Error downloading {download_url}: {e}{ENDC}")

    return downloaded


def apply_replaces(build_dir, replaces_config, profile_name):
    """Replaces files inside build_dir according to the specified profile in packages.yaml."""
    if not profile_name or profile_name not in replaces_config:
        print(
            f"{RED}Error: Replace profile '{profile_name}' not found in"
            f" packages.yaml.{ENDC}"
        )
        return

    rules = replaces_config[profile_name].get("files", [])
    for rule in rules:
        src_rel = rule.get("from")
        dst_rel = rule.get("to")
        if not src_rel or not dst_rel:
            continue

        src_path = os.path.join(build_dir, src_rel)
        dst_path = os.path.join(build_dir, dst_rel)

        if os.path.exists(src_path):
            ensure_directory_exists(os.path.dirname(dst_path))
            shutil.move(src_path, dst_path)
            print(
                f"{GREEN}Info: Replaced '{dst_rel}' with '{src_rel}' ({profile_name}"
                f" profile).{ENDC}"
            )
        else:
            print(
                f"{YELLOW}Warning: Source file '{src_path}' not found for"
                f" replace.{ENDC}"
            )


def cleanup_unused_variants(build_dir, replaces_config):
    """Removes unused variant source files from build_dir."""
    for profile_data in replaces_config.values():
        for rule in profile_data.get("files", []):
            src_rel = rule.get("from")
            if src_rel:
                unused_path = os.path.join(build_dir, src_rel)
                if os.path.exists(unused_path):
                    os.remove(unused_path)


def build_pack(packages_file="packages.yaml", replace_profile=None):
    """Build AIO pack based on the provided packages.yaml file."""
    if not os.path.exists(packages_file):
        print(f"{RED}Error: '{packages_file}' not found.{ENDC}")
        return

    with open(packages_file, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f)
        default_config = config_data.get("default", {})

    print("Build CFW pack:", config_data.get("name", "Unnamed Pack"))

    build_dir = default_config.get("build_dir", "build")
    if os.path.exists(build_dir):
        shutil.rmtree(build_dir)
    ensure_directory_exists(build_dir)

    cache_dir = default_config.get("cache_dir", ".cache")
    ensure_directory_exists(cache_dir)

    base_dir = default_config.get("base_dir", "src")
    if os.path.exists(base_dir):
        shutil.copytree(base_dir, build_dir, dirs_exist_ok=True)

    for package, data in config_data["packages"].items():
        repo_owner, repo_name = package.split("/")
        is_clone = data.get("is_clone", False)
        version = str(data.get("version", ""))

        safe_version = version.replace("/", "-")
        pkg_cache_dir = os.path.join(cache_dir, repo_name, safe_version)
        ensure_directory_exists(pkg_cache_dir)

        files = (
            download_github_repo(pkg_cache_dir, repo_owner, repo_name, version)
            if is_clone
            else download_github_release(
                pkg_cache_dir,
                repo_owner,
                repo_name,
                version,
                data.get("assets", ["*"]),
            )
        )

        if not files:
            print(
                f"{YELLOW}Warning: No files found for {repo_owner}/{repo_name}"
                f" version {version}.{ENDC}"
            )
            continue

        for file in files:
            file_name = os.path.basename(file)

            custom_dest_path = None
            if "assets" in data:
                for asset in data["assets"]:
                    if isinstance(asset, dict) and fnmatch.fnmatch(
                        file_name.lower(), asset.get("name", "").lower()
                    ):
                        if "to" in asset:
                            custom_dest_path = os.path.join(build_dir, asset["to"])
                            break

            if file_name.endswith(".zip"):
                if "files" in data:
                    for pattern in data["files"]:
                        extract_zip(file, pattern, build_dir)
                else:
                    shutil.unpack_archive(file, build_dir, "zip")
            else:
                if file_name.endswith(".nro"):
                    clean_file_name, _ = os.path.splitext(file_name)
                    folder = f"switch/{clean_file_name}"
                elif file_name.endswith(".ovl"):
                    folder = "switch/.overlays"
                else:
                    folder = ""

                if custom_dest_path:
                    ensure_directory_exists(os.path.dirname(custom_dest_path))
                    shutil.copy(file, custom_dest_path)
                else:
                    dest_folder_path = os.path.join(build_dir, folder)
                    ensure_directory_exists(dest_folder_path)
                    shutil.copy(file, os.path.join(dest_folder_path, file_name))

        print(f"{GREEN}Info: {repo_owner}/{repo_name} processed.{ENDC}")

    replaces_config = config_data.get("replaces", {})
    if replace_profile:
        apply_replaces(build_dir, replaces_config, replace_profile)
    if replaces_config:
        cleanup_unused_variants(build_dir, replaces_config)


if __name__ == "__main__":
    packages_file = "packages.yaml"
    replaces_keys = []

    if os.path.exists(packages_file):
        with open(packages_file, "r", encoding="utf-8") as f:
            temp_config = yaml.safe_load(f) or {}
            replaces_keys = list((temp_config.get("replaces") or {}).keys())

    parser = argparse.ArgumentParser(description="Build NX Homebrew AIO Pack.")
    group = parser.add_mutually_exclusive_group()

    for key in replaces_keys:
        group.add_argument(
            f"--{key}",
            dest="replace_profile",
            action="store_const",
            const=key,
            help=f"Use '{key}' file replacements from {packages_file}.",
        )

    args = parser.parse_args()
    build_pack(packages_file, replace_profile=args.replace_profile)
