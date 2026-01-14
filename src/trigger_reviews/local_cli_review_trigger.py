import os

from github.PullRequest import PullRequest
from github.Repository import Repository

from src.error_injection.error_injection_utils import run_claude_cli

from .abstract_review_trigger import AbstractReviewTrigger


class LocalCLIReviewTrigger(AbstractReviewTrigger):
    TIMEOUT = 600  # 10 minutes

    def local_directory(self, repository: Repository) -> str | None:
        path = self.benchmark_runner_config.pr_cloner_config.clone_directory
        if not path:
            raise ValueError("Clone directory is not set in the PR cloner configuration but is required for this trigger type.")
        return os.path.join(path, repository.name, "target")

    def get_prompt(self, pull_request: PullRequest) -> str:
        return (
            f"You are an AI code reviewer. Review the changes made in the following pull request `{pull_request.html_url}` and provide constructive feedback. "
            "Use the GitHub MCP Server to access the pull request details and create review comments on the pull request. "
            "Do not make any changes to the code, only provide review comments."
        )

    def trigger_pull_request_review(self, pull_request: PullRequest, repository: Repository):
        """
        Triggers a review on the given pull request using a local CLI tool.
        """
        local_directory = self.local_directory(repository)

        if not os.path.exists(local_directory):
            self.logger.critical(f"Local directory {local_directory} does not exist. Cannot run CLI review trigger.")
            return

        prompt = self.get_prompt(pull_request)
        run_claude_cli(prompt=prompt, repo_path=local_directory, timeout=self.TIMEOUT)
