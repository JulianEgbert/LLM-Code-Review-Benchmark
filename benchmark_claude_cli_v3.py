import logging
import os

from dotenv import load_dotenv

from src.benchmark_runner import BenchmarkRunner
from src.benchmark_evaluator import LineBasedBenchmarkEvaluator, SuggestionBenchmarkEvaluator, BodyBenchmarkEvaluator
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig
from src.trigger_reviews.local_cli_review_trigger_v3 import LocalCLIReviewTriggerV3
from src.benchmark_runner import BenchmarkRunnerConfig


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
load_dotenv()


CLAUDE_CLI_CONFIG = BenchmarkRunnerConfig(
    origin_organization_name=os.getenv("BENCHMARK_DATASET_ORGANIZATION"),
    target_organization_name="LLM-Code-Review-Benchmark-Claude-CLI-v3",
    review_trigger=LocalCLIReviewTriggerV3(),
    pr_cloner_config=BenchmarkPRClonerConfig(
        num_pr_branches=10,
        clone_directory="repos/claude_cli_v3",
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
