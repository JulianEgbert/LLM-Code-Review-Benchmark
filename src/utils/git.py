import logging
import subprocess

logger = logging.getLogger(__name__)


def run_git_command(command: list[str], dir: str) -> str | None:
    """
    Runs a git command and returns the output.
    """
    try:
        command = ["git"] + command
        logger.debug(f"Running command: {' '.join(command)} in '{dir}'")
        result = subprocess.run(command, cwd=dir, capture_output=True, text=True, check=True)
        return result.stdout
    except subprocess.CalledProcessError as e:
        logger.error(f"Git command failed: {' '.join(command)}")
        logger.error(f"Error: {e.stderr}")
        raise


def commit_and_push(commit_message: str, dir: str, branch_name: str):
    logger.debug(run_git_command(["status"], dir))
    run_git_command(["add", "."], dir)
    run_git_command(["commit", "-m", commit_message], dir)
    run_git_command(["push", "-u", "origin", branch_name], dir)


def set_git_user(username: str, email: str, repo_dir: str):
    """
    Configures the git username and email for commits in the given repository directory.
    """
    run_git_command(["config", "user.name", username], repo_dir)
    run_git_command(["config", "user.email", email], repo_dir)


def disable_commit_signing(dir: str):
    """
    Disables GPG signing for commits and tags in the given repository directory.
    """
    run_git_command(["config", "commit.gpgsign", "false"], dir)
    run_git_command(["config", "tag.gpgsign", "false"], dir)
