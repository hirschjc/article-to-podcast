"""Netlify CLI wrapper for deploying the podcast output directory."""
import logging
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

    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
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
