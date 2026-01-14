"""
Implementation of the 2nd approach: Cloning an existing PR and re-injecting the errors
that were pointed out by review comments in the original PR into the cloned PR.

Requires environment variables:
- BENCHMARK_DATASET_ORGANIZATION: The target organization name.
- BENCHMARK_DATASET_TOKEN: The GitHub token for authentication.
"""

import logging
import os

from dotenv import load_dotenv
from github.PullRequest import PullRequest

from src.error_injection.error_injector import ErrorInjector, ErrorInjectorConfig
from src.pr_cloner import PRCloner, PRClonerConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
load_dotenv()

BENCHMARK_DATASET_ORGANIZATION = os.getenv("BENCHMARK_DATASET_ORGANIZATION")
GITHUB_TOKEN = os.getenv("BENCHMARK_DATASET_TOKEN")

CLONE_CONFIG = PRClonerConfig(repository_name_template="A2.2-{owner}-{repo}-pr-{pr_number}", clone_directory="repos/approach2_2/")

if not GITHUB_TOKEN or not BENCHMARK_DATASET_ORGANIZATION:
    logging.error("No GitHub token or target organization provided.")
    exit(1)


def main():
    pr_url = input("Enter the GitHub PR URL of the pull request to clone: ").strip()
    cloner = PRCloner(GITHUB_TOKEN, BENCHMARK_DATASET_ORGANIZATION, config=CLONE_CONFIG)

    def error_injection_callback(dir: str, original_pull_request: PullRequest, cloned_pull_request: PullRequest):
        injector_config = ErrorInjectorConfig(
            directory=dir,
            make_commit=True,
            skip_bot_comments=True,
            create_comments_for_injected_errors=True,
        )
        error_injector = ErrorInjector(config=injector_config)
        error_injector.inject_errors(original_pull_request, cloned_pull_request)

    cloner.clone_pr(pr_url, on_success=error_injection_callback)


if __name__ == "__main__":
    main()
