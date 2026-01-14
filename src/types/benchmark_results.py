from pydantic import BaseModel, computed_field, Field
from datetime import datetime

from src.types.benchmark_expected_datatypes import ExpectedReviewComment
from src.types.benchmark_input_datatypes import BenchmarkInputReviewComment, BenchmarkInputReview


class IdentifiedResult(BaseModel):
    expected_comment: ExpectedReviewComment
    actual_comment: BenchmarkInputReviewComment
    feedback: dict[str, str] | None = None


class BenchmarkPRResult(BaseModel):
    general_review_feedback: list[BenchmarkInputReview]
    unidentified_comments: list[ExpectedReviewComment]
    identified_comments: list[IdentifiedResult]
    false_positives: list[BenchmarkInputReviewComment]

    @computed_field
    @property
    def total_expected(self) -> int:
        """Total number of expected comments."""
        return len(self.identified_comments) + len(self.unidentified_comments)

    @computed_field
    @property
    def total_generated(self) -> int:
        """Total number of actual comments generated."""
        unique_actual_ids = {result.actual_comment.id for result in self.identified_comments}
        return len(unique_actual_ids) + len(self.false_positives)

    @computed_field
    @property
    def true_positives_count(self) -> int:
        """Number of expected comments that were found (for recall calculation)."""
        return len(self.identified_comments)

    @computed_field
    @property
    def unique_true_positives_count(self) -> int:
        """Number of unique actual comments that matched at least one expected comment (for precision calculation)."""
        unique_actual_ids = {result.actual_comment.id for result in self.identified_comments}
        return len(unique_actual_ids)

    @computed_field
    @property
    def false_positives_count(self) -> int:
        """Number of actual comments that matched no expected comments."""
        return len(self.false_positives)

    @computed_field
    @property
    def false_negatives_count(self) -> int:
        """Number of expected comments that were not found."""
        return len(self.unidentified_comments)

    @computed_field
    @property
    def precision(self) -> float:
        """
        Precision = TP / (TP + FP)
        Measures what proportion of generated comments were correct (matched at least one expected).

        TP = number of unique actual comments that matched at least one expected comment
        FP = number of actual comments that matched no expected comments
        """
        if self.total_generated == 0:
            return 0.0

        return self.unique_true_positives_count / self.total_generated

    @computed_field
    @property
    def recall(self) -> float:
        """
        Recall = TP / (TP + FN)
        Measures what proportion of expected comments were found.
        """
        if self.total_expected == 0:
            return 0.0

        return self.true_positives_count / self.total_expected

    @computed_field
    @property
    def f1_score(self) -> float:
        """
        F1 Score = 2 * (Precision * Recall) / (Precision + Recall)
        Harmonic mean of precision and recall.
        """
        p = self.precision
        r = self.recall

        if p + r == 0:
            return 0.0

        return 2 * (p * r) / (p + r)

    @computed_field
    @property
    def accuracy(self) -> float:
        """
        Accuracy = (TP + TN) / (TP + FP + FN + TN)
        For this context, TN (true negatives) is not directly available, so we define accuracy as:
        Accuracy = TP / (TP + FP + FN)
        Where:
            TP = true_positives_count
            FP = false_positives_count
            FN = false_negatives_count
        """
        tp = self.true_positives_count
        fp = self.false_positives_count
        fn = self.false_negatives_count
        denom = tp + fp + fn
        if denom == 0:
            return 0.0
        return tp / denom


class BenchmarkEvaluatorResult(BaseModel):
    """
    Overall benchmark results containing per-repository results and aggregate metrics.
    """

    results: dict[str, BenchmarkPRResult]
    evaluation_configuration: dict[str, str] | None = None

    @property
    def pr_results(self) -> list[BenchmarkPRResult]:
        """Flatten all PR results into a single list."""
        return [pr_result for pr_result in self.results.values()]

    @computed_field
    @property
    def total_expected(self) -> int:
        """Total number of expected comments across all PRs in this run."""
        return sum(pr.total_expected for pr in self.pr_results)

    @computed_field
    @property
    def total_generated(self) -> int:
        """Total number of actual comments generated across all PRs in this run."""
        return sum(pr.total_generated for pr in self.pr_results)

    @computed_field
    @property
    def total_true_positives(self) -> int:
        """Total number of expected comments that were found across all PRs in this run."""
        return sum(pr.true_positives_count for pr in self.pr_results)

    @computed_field
    @property
    def total_unique_true_positives(self) -> int:
        """Total number of unique actual comments that matched at least one expected comment across all PRs in this run."""
        return sum(pr.unique_true_positives_count for pr in self.pr_results)

    @computed_field
    @property
    def total_false_positives(self) -> int:
        """Total number of actual comments that matched no expected comments across all PRs in this run."""
        return sum(pr.false_positives_count for pr in self.pr_results)

    @computed_field
    @property
    def total_false_negatives(self) -> int:
        """Total number of expected comments that were not found across all PRs in this run."""
        return sum(pr.false_negatives_count for pr in self.pr_results)

    @computed_field
    @property
    def precision(self) -> float:
        """
        Precision = Total Unique TP / (Total Unique TP + Total FP)
        Measures what proportion of all generated comments in this run were correct.
        """
        if self.total_generated == 0:
            return 0.0

        return self.total_unique_true_positives / self.total_generated

    @computed_field
    @property
    def recall(self) -> float:
        """
        Recall = Total TP / (Total TP + Total FN)
        Measures what proportion of all expected comments were found in this run.
        """
        if self.total_expected == 0:
            return 0.0

        return self.total_true_positives / self.total_expected

    @computed_field
    @property
    def f1_score(self) -> float:
        """
        F1 Score = 2 * (Precision * Recall) / (Precision + Recall)
        Harmonic mean of precision and recall for this run.
        """
        p = self.precision
        r = self.recall

        if p + r == 0:
            return 0.0

        return 2 * (p * r) / (p + r)

    @computed_field
    @property
    def accuracy(self) -> float:
        """
        Accuracy = TP / (TP + FP + FN) for all PRs in this run.
        """
        tp = self.total_true_positives
        fp = self.total_false_positives
        fn = self.total_false_negatives
        denom = tp + fp + fn
        if denom == 0:
            return 0.0
        return tp / denom

    @computed_field
    @property
    def total_repositories(self) -> int:
        """Total number of repositories in the benchmark."""
        return len(self.results)


class BenchmarkResult(BaseModel):
    evaluator_results: dict[str, BenchmarkEvaluatorResult]
    timestamp: datetime = Field(default_factory=datetime.now)
