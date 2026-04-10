#!/usr/bin/env python3
"""One-time setup script for article-to-podcast pipeline.

Run with: python3 ~/article-to-podcast/setup.py
"""

import subprocess
import sys
import os

KOKORO_SEARCH_PATHS = [
    os.path.expanduser("~/.kiro/skills/create-podcast/references/"),
    os.path.expanduser("~/skills-main/create-podcast/"),
]

REQUIRED_PACKAGES = [
    "trafilatura",
    "yaml",
    "mutagen",
    "pydub",
    "torch",
    "numpy",
    "soundfile",
]

PACKAGE_INSTALL_NAMES = {
    "yaml": "pyyaml",
}


def check_python_deps():
    print("\n-- 1. Python dependencies --")
    missing = []
    for pkg in REQUIRED_PACKAGES:
        try:
            __import__(pkg)
            print(f"  OK  {pkg}")
        except ImportError:
            install_name = PACKAGE_INSTALL_NAMES.get(pkg, pkg)
            print(f"  FAIL  {pkg}  (not found)")
            missing.append(install_name)

    if missing:
        print(f"\n  Install missing packages with:")
        print(f"    pip install {' '.join(missing)}")
    return len(missing) == 0


def check_kokoro():
    print("\n-- 2. Kokoro TTS --")
    for path in KOKORO_SEARCH_PATHS:
        if os.path.isdir(path):
            sys.path.insert(0, path)
            try:
                from kokoro import KPipeline  # noqa: F401
                print(f"  OK  KPipeline found at {path}")
                return True
            except ImportError:
                sys.path.pop(0)

    print("  FAIL  Kokoro not found")
    print("  Expected locations:")
    for p in KOKORO_SEARCH_PATHS:
        print(f"    {p}")
    print("  Install the create-podcast skill or clone kokoro into one of those paths.")
    return False


def check_netlify_installed():
    print("\n-- 3. Netlify CLI --")
    try:
        result = subprocess.run(
            ["netlify", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            version = (result.stdout.strip() or result.stderr.strip()).splitlines()[0]
            print(f"  OK  {version}")
            return True
        else:
            print("  FAIL  netlify CLI returned non-zero exit")
            print("  Install with: npm install -g netlify-cli")
            return False
    except FileNotFoundError:
        print("  FAIL  netlify CLI not found")
        print("  Install with: npm install -g netlify-cli")
        return False
    except subprocess.TimeoutExpired:
        print("  FAIL  netlify CLI timed out")
        return False


def check_netlify_auth():
    print("\n-- 4. Netlify authentication --")
    try:
        result = subprocess.run(
            ["netlify", "status"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        output = result.stdout + result.stderr
        if result.returncode == 0:
            for line in output.splitlines():
                if any(kw in line.lower() for kw in ("logged in", "email", "user")):
                    print(f"  OK  {line.strip()}")
                    break
            else:
                print("  OK  Authenticated")
            return True
        else:
            print("  FAIL  Not authenticated")
            print("  Run: netlify login")
            return False
    except FileNotFoundError:
        print("  SKIP  (netlify CLI not installed)")
        return False
    except subprocess.TimeoutExpired:
        print("  FAIL  netlify status timed out")
        return False


def check_config():
    """Load config (creates default if missing). Returns Config or None."""
    print("\n-- 5. Config file --")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from config import load_config, CONFIG_PATH

    config_path = os.path.expanduser(CONFIG_PATH)
    existed = os.path.exists(config_path)
    try:
        config = load_config()
        if existed:
            print(f"  OK  {config_path}")
        else:
            print(f"  OK  Created default config at {config_path}")
        return config
    except Exception as e:
        print(f"  FAIL  Config error: {e}")
        return None


def check_output_directory(config):
    print("\n-- 6. Output directory --")
    output_dir = config.output_directory
    if os.path.isdir(output_dir):
        print(f"  OK  {output_dir}")
        return True
    try:
        os.makedirs(output_dir, exist_ok=True)
        print(f"  OK  Created {output_dir}")
        return True
    except OSError as e:
        print(f"  FAIL  Could not create {output_dir}: {e}")
        return False


def check_inbox(config):
    print("\n-- 7. Inbox file --")
    inbox = config.inbox_file
    if os.path.exists(inbox):
        print(f"  OK  {inbox}")
        return True
    inbox_dir = os.path.dirname(inbox)
    if inbox_dir:
        try:
            os.makedirs(inbox_dir, exist_ok=True)
        except OSError as e:
            print(f"  FAIL  Could not create inbox directory {inbox_dir}: {e}")
            return False
    try:
        with open(inbox, "w") as f:
            f.write("# Article-to-Podcast Inbox\n\n")
            f.write("# Add article URLs or text below, one per line.\n")
        print(f"  OK  Created {inbox}")
        return True
    except OSError as e:
        print(f"  FAIL  Could not create inbox file {inbox}: {e}")
        return False


def main():
    print("article-to-podcast setup")
    print("=" * 40)

    issues = []

    # Steps 1-4: no config needed
    if not check_python_deps():
        issues.append("Python dependencies missing")

    if not check_kokoro():
        issues.append("Kokoro TTS not accessible")

    netlify_ok = check_netlify_installed()
    if not netlify_ok:
        issues.append("Netlify CLI not installed")

    if netlify_ok:
        if not check_netlify_auth():
            issues.append("Netlify not authenticated -- run: netlify login")
    else:
        print("\n-- 4. Netlify authentication --")
        print("  SKIP  (netlify CLI not installed)")

    # Steps 5-7: load config first, then use it for output dir and inbox
    # Note: load_config() already creates output_directory internally,
    # but we report it explicitly in step 5 after step 6 loads config.
    # We print step 6 header inside check_config(), then step 5 after.
    config = check_config()
    if config is None:
        issues.append("Config file invalid")
        print("\n-- 6. Output directory --")
        print("  SKIP  (config unavailable)")
        print("\n-- 7. Inbox file --")
        print("  SKIP  (config unavailable)")
    else:
        if not check_output_directory(config):
            issues.append("Output directory could not be created")
        if not check_inbox(config):
            issues.append("Inbox file could not be created")

    print("\n" + "=" * 40)
    if not issues:
        print("Setup complete -- ready to run pipeline.py")
    else:
        print("Setup incomplete. Fix the following:")
        for issue in issues:
            print(f"  - {issue}")
        sys.exit(1)


if __name__ == "__main__":
    main()
