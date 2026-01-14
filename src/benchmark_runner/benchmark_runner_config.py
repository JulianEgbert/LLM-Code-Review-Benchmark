import os
from dotenv import load_dotenv
from pydantic import BaseModel

from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig
from src.trigger_reviews import AbstractReviewTrigger
from src.benchmark_evaluator import AbstractBenchmarkEvaluator

load_dotenv()


class BenchmarkRunnerConfig(BaseModel):
    model_config = {
        "arbitrary_types_allowed": True,
    }
    origin_organization_name: str
    target_organization_name: str
    review_trigger: AbstractReviewTrigger | None = None
    origin_github_token: str = os.getenv("BENCHMARK_GITHUB_TOKEN")
    target_github_token: str = os.getenv("BENCHMARK_GITHUB_TOKEN")
    pr_cloner_config: BenchmarkPRClonerConfig = BenchmarkPRClonerConfig()
    require_user_confirmation: bool = True
    benchmark_evaluators: list[AbstractBenchmarkEvaluator] = []
