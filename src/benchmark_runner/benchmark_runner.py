import logging
import os

from github import Github
from github.Auth import Token

from src.comment_retriever.review_comment_retriever import ReviewCommentRetriever
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRCloner
from src.types.benchmark_results import BenchmarkResult, BenchmarkEvaluatorResult
from src.utils.timing import time_it
from github.GithubException import GithubException
from src.expected_review_extractor.expected_review_extractor import ExpectedReviewExtractor
from src.types.benchmark_expected_datatypes import ExpectedBenchmarkData
from pydantic import BaseModel

from .benchmark_runner_config import BenchmarkRunnerConfig


class BenchmarkRunner:
    def __init__(self, config: BenchmarkRunnerConfig):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.config = config
        try:
            self.target_organization = self.target_github.get_organization(self.config.target_organization_name)
        except GithubException as e:
            if e.status == 404:
                self.logger.error(f"Target organization '{self.config.target_organization_name}' not found.")
                self.logger.error("Please ensure that the organization exists and the provided token has access.")
                raise ValueError(f"Target organization '{self.config.target_organization_name}' not found.") from e
            elif e.status == 401:
                self.logger.error("Authentication failed for target organization.")
                self.logger.error("Please check that the provided token is valid and has the necessary permissions.")
                raise ValueError("Authentication failed for target organization.") from e
            raise
        self.logger.info(f"Initialized BenchmarkRunner for organization '{self.config.target_organization_name}'")

    @property
    def origin_github(self) -> Github:
        """
        Lazy initialization of the Github client.
        Can be overridden in subclasses to configure different authentication methods or base URLs.
        """
        if not hasattr(self, "_origin_github"):
            auth = Token(self.config.origin_github_token)
            self._origin_github = Github(auth=auth, seconds_between_requests=0)
        return self._origin_github

    @property
    def target_github(self) -> Github:
        """
        Lazy initialization of the Github client.
        Can be overridden in subclasses to configure different authentication methods or base URLs.
        """
        if not hasattr(self, "_target_github"):
            auth = Token(self.config.target_github_token)
            self._target_github = Github(auth=auth, seconds_between_requests=0)
        return self._target_github
    
    @property
    def output_directory(self) -> str:
        return f"out/{self.target_organization.login}"
    
    @property
    def dataset_ground_truth_path(self) -> str:
        return f"out/expected_review_comments-{self.config.origin_organization_name}.json"
    
    @property
    def collected_review_prefix(self) -> str:
        return f"{self.output_directory}/collected_review_comments-"
    
    @property
    def benchmark_results_prefix(self) -> str:
        return f"{self.output_directory}/benchmark_results-"

    def collected_review_path(self, pr_number: int) -> str:
        return f"{self.collected_review_prefix}{pr_number}.json"
    
    def benchmark_results_path(self, pr_number: int) -> str:
        return f"{self.benchmark_results_prefix}{pr_number}.json"
    
    def number_of_collected_review_paths(self) -> int:
        """
        Counts the number of collected review files for the given repository by listing files in the output directory
        and matching those that fit the collected review file pattern.
        """
        import os
        import re
        dir_path = self.output_directory
        prefix = os.path.basename(self.collected_review_prefix)
        pattern = re.compile(rf'^{re.escape(prefix)}(\d+)\.json$')
        try:
            files = os.listdir(dir_path)
        except FileNotFoundError:
            return 0
        count = 0
        for fname in files:
            if pattern.match(fname):
                count += 1
        return count

    def write_to_file(self, path: str, data_object: BaseModel):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(data_object.model_dump_json(indent=4))
            self.logger.info(f"Data written to '{path}'")

    @time_it()
    def setup_repositories(self):
        """
        Sets up repositories for benchmarking in the configured organization.
        """
        origin_organization = self.origin_github.get_organization(self.config.origin_organization_name)
        cloner = BenchmarkPRCloner(
            origin_github=self.origin_github,
            target_organization=self.target_organization,
            config=self.config.pr_cloner_config,
        )
        cloner.clone_prs_from_organization(origin_organization)
        created_repos = self.target_organization.get_repos().totalCount
        self.logger.info(f"Created {created_repos} repositories in organization '{self.target_organization.login}'")

    @time_it()
    def collect_expected_review_comments(self) -> ExpectedBenchmarkData:
        """
        Collects expected review comments from all pull requests in the origin organization.

        Based on configuration, writes the expected review comments to a file.
        """
        expected_review_extractor = ExpectedReviewExtractor(repository_filter=self.config.pr_cloner_config.repository_filter)
        origin_organization = self.origin_github.get_organization(self.config.origin_organization_name)
        expected_reviews = expected_review_extractor.extract_expected_reviews_for_organization(origin_organization)
        self.write_to_file(self.dataset_ground_truth_path, expected_reviews)
        return expected_reviews

    @time_it()
    def trigger_reviews(self) -> None:
        """
        Triggers reviews on all pull requests in the organization based on the configured review trigger.
        """
        review_trigger = self.config.review_trigger
        if review_trigger is None:
            self.logger.info("No review trigger configured, skipping review triggering step.")
            return
        review_trigger.trigger_organization_reviews(self.target_organization, self.config)

    @time_it()
    def collect_review_comments(self) -> None:
        """
        Collects review comments from all pull requests in the organization.

        Based on configuration, writes the collected review comments to a file.
        """
        comment_retriever = ReviewCommentRetriever()
        generated_review_runs = comment_retriever.get_benchmark_runs_from_organization(self.target_organization)
        for run in generated_review_runs:
            self.write_to_file(self.collected_review_path(run.pr_number), run)

    @time_it()
    def evaluate_reviews(self):
        # Find the number of benchmark runs using a regular expression based on the collected review path files
        number_of_runs = self.number_of_collected_review_paths()
        self.logger.info(f"Evaluating {number_of_runs} benchmark runs")
        for run in range(number_of_runs):
            self.evaluate_benchmark_run(run+1)

    def evaluate_benchmark_run(self, pr_number: int) -> None:
        """
        Evaluates the collected review comments and writes benchmark results to a file based on configuration.
        """
        try:
            results_path = self.benchmark_results_path(pr_number)
            if os.path.exists(results_path):
                self.logger.info(f"Benchmark results for PR #{pr_number} already exist at '{results_path}', skipping evaluation.")
                return
            evaluator_results: dict[str, BenchmarkEvaluatorResult] = {}
            for evaluator in self.config.benchmark_evaluators:
                evaluator_result = evaluator.evaluate_files(
                    expected_comments_path=self.dataset_ground_truth_path,
                    actual_data_path=self.collected_review_path(pr_number),
                )
                evaluator_results[evaluator.display_name()] = evaluator_result
                self.logger.info(f"Evaluation completed using '{evaluator.display_name()}'")
            
            result=BenchmarkResult(
                evaluator_results=evaluator_results,
            )
            os.makedirs(os.path.dirname(results_path), exist_ok=True)
            with open(results_path, "w", encoding="utf-8") as f:
                f.write(result.model_dump_json(indent=4, exclude_none=True))
                self.logger.info(f"Benchmark results written to '{results_path}'")
        except Exception as e:
            self.logger.critical(f"Error during benchmark evaluation for run data at '{results_path}': {e}")

    def _await_user_confirmation(self, message: str) -> bool:
        if not self.config.require_user_confirmation:
            return True
        response = input(f"{message} (y/n): ")
        confirmed = response.lower() in {"y", "yes"}
        if not confirmed:
            self.logger.info("Skipping step")
        return confirmed

    @time_it()
    def execute(self):
        """
        Executes the full benchmarking process:
        1. Setup repositories
        2. Trigger reviews
        3. Collect review comments
        4. Evaluate reviews
        """
        if self._await_user_confirmation("Setup repositories?"):
            self.setup_repositories()
        # if self._await_user_confirmation("Continue with expected review comment collection?"):
        #     self.collect_expected_review_comments()
        if self.config.review_trigger is not None and self._await_user_confirmation("Continue with review triggering?"):
            self.trigger_reviews()
        if self._await_user_confirmation("Continue with review collection?"):
            self.collect_review_comments()
        if self._await_user_confirmation("Continue with review evaluation?"):
            self.evaluate_reviews()
