import logging
import os

from dotenv import load_dotenv
from github.PullRequest import PullRequest

from src.pr_cloner import PRCloner, PRClonerConfig

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
load_dotenv()

BENCHMARK_DATASET_ORGANIZATION = os.getenv("BENCHMARK_DATASET_ORGANIZATION")
GITHUB_TOKEN = os.getenv("BENCHMARK_DATASET_TOKEN")

CLONE_CONFIG = PRClonerConfig(
    repository_name_template="A2.3-{owner}-{repo}-pr-{pr_number}",
    clone_directory="repos/approach2_3/"
)

if not GITHUB_TOKEN or not BENCHMARK_DATASET_ORGANIZATION:
    logging.error("No GitHub token or target organization found.")
    exit(1)


def main():
    pr_url = input("Enter the GitHub PR URL: ").strip()
    cloner = PRCloner(GITHUB_TOKEN, BENCHMARK_DATASET_ORGANIZATION, config=CLONE_CONFIG)

    def callback(dir: str, original_pull_request: PullRequest, cloned_pull_request: PullRequest):
        # Optional: Customize error injection configuration here.
        # Leave empty to manually create errors later (ensure to set `clone_directory` in `CLONE_CONFIG`) to locally inject errors.
        logging.info(f"No error injection configured. You can manually inject errors in the cloned repository located at {dir}.")
        return

    cloner.clone_pr(pr_url, on_success=callback)


if __name__ == "__main__":
    main()
