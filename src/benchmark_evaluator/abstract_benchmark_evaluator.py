import logging
from abc import ABC, abstractmethod
from typing import final

from src.types.benchmark_expected_datatypes import ExpectedBenchmarkData, ExpectedReviewComment
from src.types.benchmark_input_datatypes import (
    BenchmarkRun,
    BenchmarkInputPullRequest,
    BenchmarkInputReviewComment,
)
from src.types.benchmark_results import BenchmarkEvaluatorResult, BenchmarkPRResult, IdentifiedResult


class AbstractBenchmarkEvaluator(ABC):
    fallback_all_comments_on_file_when_no_overlap: bool = False  # Required for line-based and suggestion evaluator
    excluded_repositories: set[str] = set()

    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)

    def evaluation_configuration(self) -> dict[str, str] | None:
        return None

    def display_name(self) -> str:
        return self.__class__.__name__

    @final
    def evaluate_files(self, expected_comments_path: str, actual_data_path: str) -> BenchmarkEvaluatorResult:
        with open(expected_comments_path, "r") as f:
            expected_data = ExpectedBenchmarkData.model_validate_json(f.read())
        with open(actual_data_path, "r") as f:
            actual_data = BenchmarkRun.model_validate_json(f.read())
        return self.evaluate(expected_data, actual_data)

    @final
    def evaluate(
        self,
        expected_data: ExpectedBenchmarkData,
        actual_data: BenchmarkRun,
    ) -> BenchmarkEvaluatorResult:
        self.logger.info(f"Starting evaluation of benchmark run with {self.display_name()}")
        results_dict: dict[str, BenchmarkPRResult] = {}
        for repo_name, expected_comments in expected_data.repositories.items():
            if repo_name in self.excluded_repositories:
                self.logger.info(f"Skipping excluded repository '{repo_name}'")
                continue
            actual_repo = actual_data.repositories.get(repo_name)
            if actual_repo:
                try:
                    self.logger.info(f"Evaluating repository '{repo_name}'")
                    pr_results = self.evaluate_pull_request(expected_comments, actual_repo)
                    if pr_results is not None:
                        results_dict[repo_name] = pr_results
                except Exception as e:
                    self.logger.error(f"Error evaluating repository '{repo_name}': {e}")
            else:
                self.logger.warning(f"Repository '{repo_name}' not found in actual data.")
        return BenchmarkEvaluatorResult(results=results_dict, evaluation_configuration=self.evaluation_configuration())

    @final
    def evaluate_pull_request(
        self,
        expected_comments: list[ExpectedReviewComment],
        actual_pr: BenchmarkInputPullRequest,
    ) -> BenchmarkPRResult | None:
        self.logger.debug(
            f"Expected comments: {len(expected_comments)}, Actual comments: {len(actual_pr.comments)}, actual reviews: {len(actual_pr.reviews)}"
        )

        # Filter expected and actual comments based on evaluator-specific criteria
        filtered_expected_comments = [comment for comment in expected_comments if self._should_consider_expected_comment(comment)]
        filtered_actual_comments = [comment for comment in actual_pr.comments if self._should_consider_actual_comment(comment)]

        self.logger.debug(
            f"Filtered expected comments: {len(filtered_expected_comments)}/{len(expected_comments)}, "
            f"Filtered actual comments: {len(filtered_actual_comments)}/{len(actual_pr.comments)}"
        )

        # Skip PRs with no relevant expected or actual comments
        if len(filtered_expected_comments) == 0 and len(filtered_actual_comments) == 0:
            self.logger.info(f"Skipping PR #{actual_pr.number} - no relevant comments")
            return None

        identified_comments: list[IdentifiedResult] = []
        unidentified_comments: list[ExpectedReviewComment] = []
        matched_actual_comment_ids: set[int] = set()

        # Evaluate each expected comment
        for expected_comment in filtered_expected_comments:
            matched_comment, feedback = self._evaluate_expected_comment(expected_comment, actual_pr)
            if matched_comment:
                identified_comments.append(IdentifiedResult(expected_comment=expected_comment, actual_comment=matched_comment, feedback=feedback))
                matched_actual_comment_ids.add(matched_comment.id)
            else:
                unidentified_comments.append(expected_comment)

        # Identify false positives (actual comments that didn't match any expected comment)
        false_positives = [comment for comment in filtered_actual_comments if comment.id not in matched_actual_comment_ids]

        return BenchmarkPRResult(
            general_review_feedback=actual_pr.reviews,
            identified_comments=identified_comments,
            unidentified_comments=unidentified_comments,
            false_positives=false_positives,
        )

    @final
    def _evaluate_expected_comment(
        self,
        expected_comment: ExpectedReviewComment,
        actual_pr: BenchmarkInputPullRequest,
    ) -> tuple[BenchmarkInputReviewComment | None, dict[str, str] | None]:
        """
        Evaluate whether the expected comment is found in the actual PR comments.

        Returns the matched actual comment if found, None otherwise.
        """
        potentially_related_comments = self._identify_related_comments(expected_comment, actual_pr)
        if len(potentially_related_comments) == 0 and self.fallback_all_comments_on_file_when_no_overlap:
            self.logger.debug("No related comments found, falling back to all comments in the same file")
            potentially_related_comments = self._identify_comment_on_same_file(expected_comment, actual_pr)
        self.logger.debug(f"Identified {len(potentially_related_comments)} related comments")

        for actual_comment in potentially_related_comments:
            match, feedback = self._evaluate_comment(expected_comment, actual_comment)
            if match:
                return actual_comment, feedback
        return None, None

    @abstractmethod
    def _evaluate_comment(
        self,
        expected_comment: ExpectedReviewComment,
        actual_comment: BenchmarkInputReviewComment,
    ) -> tuple[bool, dict[str, str] | None]:
        """
        Evaluate whether the actual comment matches the expected comment.
        
        Returns a tuple of (match: bool, feedback: dict[str, str] | None).
        """
        pass

    def _should_consider_expected_comment(self, expected_comment: ExpectedReviewComment) -> bool:
        """
        Determine whether an expected comment should be considered for evaluation.

        Override this method in subclasses to filter expected comments based on specific criteria.
        By default, all expected comments are considered.

        Args:
            expected_comment: The expected comment to evaluate

        Returns:
            True if the comment should be considered, False otherwise
        """
        return True

    def _should_consider_actual_comment(self, actual_comment: BenchmarkInputReviewComment) -> bool:
        """
        Determine whether an actual comment should be considered for evaluation.

        Override this method in subclasses to filter actual comments based on specific criteria.
        By default, all actual comments are considered.

        Args:
            actual_comment: The actual comment to evaluate

        Returns:
            True if the comment should be considered, False otherwise
        """
        return True

    def _comments_could_overlap(
        self,
        expected_comment: ExpectedReviewComment,
        actual_comment: BenchmarkInputReviewComment,
    ) -> bool:
        if not expected_comment.path or not actual_comment.path:
            return True

        if expected_comment.path != actual_comment.path:
            return False

        if expected_comment.line is not None and actual_comment.get_start_line() is not None:
            if expected_comment.line < actual_comment.get_start_line():
                return False

        if actual_comment.line is not None and expected_comment.start_line is not None:
            if actual_comment.line < expected_comment.start_line:
                return False

        return True

    def _identify_related_comments(
        self,
        expected_comment: ExpectedReviewComment,
        actual_pr: BenchmarkInputPullRequest,
    ) -> list[BenchmarkInputReviewComment]:
        related_comments = []
        for actual_comment in actual_pr.comments:
            if self._comments_could_overlap(expected_comment, actual_comment):
                related_comments.append(actual_comment)
        return related_comments

    def _identify_comment_on_same_file(
        self,
        expected_comment: ExpectedReviewComment,
        actual_pr: BenchmarkInputPullRequest,
    ) -> list[BenchmarkInputReviewComment]:
        same_file_comments = []
        for actual_comment in actual_pr.comments:
            if expected_comment.path and actual_comment.path == expected_comment.path:
                same_file_comments.append(actual_comment)
        return same_file_comments
