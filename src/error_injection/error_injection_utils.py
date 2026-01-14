import logging
import subprocess

logger = logging.getLogger(__name__)


def run_claude_cli(prompt: str, repo_path: str, model: str | None = None, timeout=300) -> bool:
    """
    Run Claude CLI with the given prompt in the specified repository directory.
    Returns True if successful, False otherwise.
    """
    try:
        logger.debug(f"Running Claude CLI in {repo_path} with prompt:\n{prompt}")
        result = None

        try:
            args = ["claude", "--dangerously-skip-permissions"]
            if model:
                args += ["--model", model]
            result = subprocess.run(
                args,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                cwd=repo_path,
            )
            logger.debug("Executed Claude command successfully")
        except Exception as e:
            logger.error(f"Error with Claude command: {e}")

        if result is None:
            logger.error("Could not find working Claude CLI command")
            return False

        if result.returncode == 0:
            logger.debug("Claude CLI completed successfully")
            if result.stdout:
                logger.debug("Claude CLI output:")
                logger.debug(result.stdout.strip())
            return True
        else:
            logger.error(f"Claude CLI failed with return code {result.returncode}")
            if result.stderr:
                logger.error("Claude CLI error output:")
                for line in result.stderr.strip().split("\n"):
                    logger.error(f"  {line}")
            if result.stdout:
                logger.info("Claude CLI stdout (despite error):")
                for line in result.stdout.strip().split("\n"):
                    logger.info(f"  {line}")
            return False

    except subprocess.TimeoutExpired:
        logger.error("Claude CLI timed out after 5 minutes")
        return False
    except FileNotFoundError:
        logger.error("Claude CLI not found. Make sure 'claude' is installed and in PATH")
        return False
    except Exception as e:
        logger.error(f"Unexpected error running Claude CLI: {e}")
        return False


def changes_exist(repo_path: str) -> bool:
    """
    Check if there are any changes in the git repository at the given path.

    Args:
        repo_path: Path to the repository

    Returns:
        True if changes exist, False otherwise
    """
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        return result.returncode == 0 and bool(result.stdout.strip())
    except Exception as e:
        logger.error(f"Error checking for changes: {e}")
        return False


def add_commit(repo_path: str, commit_message: str) -> bool:
    """
    Make a git commit with changes made by a specific prompt.

    Args:
        repo_path: Path to the repository
        commit_message: Commit message to use

    Returns:
        True if commit was successful, False otherwise
    """
    try:
        # First, add all changes to staging
        add_result = subprocess.run(["git", "add", "."], cwd=repo_path, capture_output=True, text=True)

        if add_result.returncode != 0:
            logger.error(f"Failed to stage changes: {add_result.stderr}")
            return False

        # Check if there are changes to commit
        status_result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )

        if status_result.returncode == 0 and not status_result.stdout.strip():
            logger.info("No changes to commit")
            return True

        # Make the commit
        commit_result = subprocess.run(
            ["git", "commit", "-m", commit_message],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )

        if commit_result.returncode == 0:
            logger.info("Successfully committed changes")
            return True
        else:
            logger.error(f"Failed to commit changes: {commit_result.stderr}")
            return False

    except Exception as e:
        logger.error(f"Error making commit: {e}")
        return False


def push_changes(repo_path: str, branch_name: str | None = None) -> bool:
    """
    Push committed changes to the remote repository.
    """
    try:
        if branch_name is None:
            subprocess.run(["git", "push"], cwd=repo_path)
        else:
            subprocess.run(["git", "push", "-u", "origin", branch_name], cwd=repo_path)
        logger.info("Successfully pushed changes to remote")
        return True

    except Exception as e:
        logger.error(f"Error pushing changes: {e}")
        return False
