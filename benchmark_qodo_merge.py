import logging
import os

from dotenv import load_dotenv

from src.benchmark_runner import BenchmarkRunner
from src.common_configs import QODO_MERGE_CONFIG
from src.benchmark_evaluator import LineBasedBenchmarkEvaluator, SuggestionBenchmarkEvaluator, BodyBenchmarkEvaluator

logging.basicConfig(level=logging.INFO, format="%(name)s - %(levelname)s - %(message)s")
load_dotenv()


def main():
    config = QODO_MERGE_CONFIG
    config.pr_cloner_config.add_repository_secrets = {
        "OPENAI_KEY": os.getenv("OPENAI_KEY"),
    }
    config.target_organization_name="LLM-Code-Review-Benchmark-QodoMerge"
    config.benchmark_evaluators = [
        LineBasedBenchmarkEvaluator(),
        SuggestionBenchmarkEvaluator(),
        BodyBenchmarkEvaluator()
    ]
    runner = BenchmarkRunner(config)
    runner.execute()


if __name__ == "__main__":
    main()
