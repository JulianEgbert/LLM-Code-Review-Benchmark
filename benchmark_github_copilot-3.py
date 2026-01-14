import logging
import os

from dotenv import load_dotenv

from src.benchmark_runner import BenchmarkRunner
from src.benchmark_evaluator import LineBasedBenchmarkEvaluator, SuggestionBenchmarkEvaluator, BodyBenchmarkEvaluator
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig
from src.trigger_reviews import ReviewRequestTrigger
from src.benchmark_runner import BenchmarkRunnerConfig


logging.basicConfig(level=logging.INFO, format="%(name)s - %(levelname)s - %(message)s")
load_dotenv()


GITHUB_COPILOT_REVIEW_TRIGGER = ReviewRequestTrigger(reviewer_username="copilot-pull-request-reviewer[bot]")

GITHUB_COPILOT_CONFIG = BenchmarkRunnerConfig(
    origin_organization_name=os.getenv("BENCHMARK_DATASET_ORGANIZATION"),
    target_organization_name="LLM-Code-Review-Benchmark-GH-Copilot-3",
    review_trigger=GITHUB_COPILOT_REVIEW_TRIGGER,
    pr_cloner_config=BenchmarkPRClonerConfig(num_pr_branches=4),
)


def main():
    config = GITHUB_COPILOT_CONFIG
    config.benchmark_evaluators = [
        LineBasedBenchmarkEvaluator(),
        SuggestionBenchmarkEvaluator(),
        BodyBenchmarkEvaluator(),
    ]
    runner = BenchmarkRunner(config)
    runner.execute()


if __name__ == "__main__":
    main()
