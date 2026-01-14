import logging
import os

from dotenv import load_dotenv

from src.benchmark_runner import BenchmarkRunner, BenchmarkRunnerConfig
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig, ReviewToolFile
from src.common_configs.qodo_merge import QODO_MERGE_WORKFLOW_CONFIG
from src.benchmark_evaluator import LineBasedBenchmarkEvaluator, SuggestionBenchmarkEvaluator, BodyBenchmarkEvaluator

logging.basicConfig(level=logging.INFO, format="%(name)s - %(levelname)s - %(message)s")
load_dotenv()

QODO_MERGE_CONFIG_FILE_V3 = ReviewToolFile(
    path=".pr_agent.toml",
    content="""[pr_code_suggestions]
commitable_code_suggestions = true
num_code_suggestions_per_chunk = 100
num_best_practice_suggestions = 100

[config]
model = "gpt-3.5-turbo"
""",
)


QODO_MERGE_PR_CLONER_CONFIG = BenchmarkPRClonerConfig(
    additional_review_tool_files=[QODO_MERGE_WORKFLOW_CONFIG, QODO_MERGE_CONFIG_FILE_V3],
    add_repository_secrets={
        "OPENAI_KEY": os.getenv("OPENAI_KEY"),
    },
    num_pr_branches=10,
)

QODO_MERGE_CONFIG = BenchmarkRunnerConfig(
    origin_organization_name=os.getenv("BENCHMARK_DATASET_ORGANIZATION"),
    target_organization_name="LLM-Code-Review-Benchmark-QodoMerge-v3",
    pr_cloner_config=QODO_MERGE_PR_CLONER_CONFIG,
    benchmark_evaluators=[
        LineBasedBenchmarkEvaluator(),
        SuggestionBenchmarkEvaluator(),
        BodyBenchmarkEvaluator()
    ],
)


def main():
    runner = BenchmarkRunner(config=QODO_MERGE_CONFIG)
    runner.execute()


if __name__ == "__main__":
    main()
