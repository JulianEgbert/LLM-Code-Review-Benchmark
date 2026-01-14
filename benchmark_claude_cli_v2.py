import logging
import os

from dotenv import load_dotenv

from src.benchmark_runner import BenchmarkRunner
from src.benchmark_evaluator import LineBasedBenchmarkEvaluator, SuggestionBenchmarkEvaluator, BodyBenchmarkEvaluator
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig
from src.trigger_reviews.local_cli_review_trigger_v2 import LocalCLIReviewTriggerV2
from src.benchmark_runner import BenchmarkRunnerConfig
from github.Repository import Repository


logging.basicConfig(level=logging.INFO, format="%(name)s - %(levelname)s - %(message)s")
load_dotenv()


def repository_filter(repo: Repository) -> bool:
    return repo.name in {"A1-code-style"}


CLAUDE_CLI_CONFIG = BenchmarkRunnerConfig(
    origin_organization_name=os.getenv("BENCHMARK_DATASET_ORGANIZATION"),
    target_organization_name="LLM-Code-Review-Benchmark-Claude-CLI-v2",
    review_trigger=LocalCLIReviewTriggerV2(),
    pr_cloner_config=BenchmarkPRClonerConfig(
        num_pr_branches=10,
        clone_directory="repos/claude_cli_v2",
    ),
)


def main():
    config = CLAUDE_CLI_CONFIG
    config.benchmark_evaluators = [
        LineBasedBenchmarkEvaluator(),
        SuggestionBenchmarkEvaluator(),
        BodyBenchmarkEvaluator(),
    ]
    runner = BenchmarkRunner(config)
    runner.execute()


if __name__ == "__main__":
    main()
