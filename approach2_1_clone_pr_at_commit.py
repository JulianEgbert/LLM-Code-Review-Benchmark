"""
Script to copy a pull request (PR) with a specific commit to the benchmark dataset organization on GitHub.

Requires environment variables:
- BENCHMARK_DATASET_ORGANIZATION: The target organization name.
- BENCHMARK_DATASET_TOKEN: The GitHub token for authentication.
"""

import logging
import os

from dotenv import load_dotenv

from src.pr_cloner import PRCloner, PRClonerConfig
# from src.pr_cloner.clone_review_comments import clone_review_comments

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
load_dotenv()

BENCHMARK_DATASET_ORGANIZATION = os.getenv("BENCHMARK_DATASET_ORGANIZATION")
GITHUB_TOKEN = os.getenv("BENCHMARK_DATASET_TOKEN")

CLONE_CONFIG = PRClonerConfig(
    repository_name_template="A2.1-{owner}-{repo}-pr-{pr_number}",
    allow_unmerged_pr=True,
    clone_directory="repos/approach2_1/"
)


def main():
    if not GITHUB_TOKEN or not BENCHMARK_DATASET_ORGANIZATION:
        logging.error("No GitHub token or benchmark dataset organization specified in environment variables.")
        exit(1)
    pr_url = input("Enter the GitHub PR URL including the commit SHA (e.g., https://github.com/organization/repositoryName/pull/1/files/<commitSHA>): ").strip()
    cloner = PRCloner(GITHUB_TOKEN, BENCHMARK_DATASET_ORGANIZATION, config=CLONE_CONFIG)

    # Due to the technical limitations of this approach, we have to manually revert to the commit after cloning the PR.
    # The same thing applies to cloning review comments, hence it is commented out by default.
    cloner.clone_pr(pr_url)
    # cloner.clone_pr(pr_url, on_success=clone_review_comments)  # Uncomment to clone review comments as well


if __name__ == "__main__":
    main()
