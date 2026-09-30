"""Netlify CLI wrapper for deploying the podcast output directory."""
import logging
import os
import subprocess
from dataclasses import dataclass

from config import Config


@dataclass
class DeployResult:
    success: bool
    stdout: str
    stderr: str
    exit_code: int


def deploy(config: Config) -> DeployResult:
    """Run netlify deploy --dir={output_directory} --prod.

    Returns a DeployResult indicating success or failure.
    Local files are never modified or deleted on failure.
    """
    cmd = ["netlify", "deploy", f"--dir={config.output_directory}", "--prod"]
    # Without an explicit site id, the CLI looks for a linked .netlify/state.json
    # relative to the current directory.  When the pipeline is launched from the
    # dashboard (or any cwd other than the linked project), that lookup fails and
    # the CLI tries to create a brand new site instead.
    if config.netlify_site_id:
        cmd.append(f"--site={config.netlify_site_id}")

    # The dashboard spawns the pipeline without HOME in some cases, which makes
    # the CLI resolve its config dir to '/.netlify' and fail with ENOENT.
    env = dict(os.environ)
    env.setdefault("HOME", os.path.expanduser("~"))

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=config.output_directory,
            env=env,
        )
    except FileNotFoundError:
        logging.error("netlify CLI not found — run setup.py to install")
        return DeployResult(
            success=False,
            stdout="",
            stderr="netlify CLI not found",
            exit_code=-1,
        )

    if result.returncode == 0:
        logging.info("Netlify deploy successful")
        return DeployResult(
            success=True,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
    else:
        logging.error("Netlify deploy failed: %s", result.stderr)
        return DeployResult(
            success=False,
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
