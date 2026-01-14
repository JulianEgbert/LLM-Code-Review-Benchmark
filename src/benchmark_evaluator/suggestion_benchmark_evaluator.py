from src.types.benchmark_expected_datatypes import EvaluationResult, ExpectedReviewComment
from src.types.benchmark_input_datatypes import BenchmarkInputReviewComment

from .abstract_benchmark_evaluator import AbstractBenchmarkEvaluator
from .utils import suggestions_match


class SuggestionBenchmarkEvaluator(AbstractBenchmarkEvaluator):
    """
    A benchmark evaluator that checks if suggestions in review comments match expected suggestions exactly.

    It allows actual suggestions to contain additional lines around the expected suggestion,
    as long as the expected suggestion is fully contained within the actual suggestion.
    """
    def _evaluate_comment(
        self,
        expected_comment: ExpectedReviewComment,
        actual_comment: BenchmarkInputReviewComment,
    ) -> tuple[bool, dict[str, str] | None]:
        if not actual_comment.path == expected_comment.path:
            return False, None
        if not actual_comment.suggestion:
            return False, None
        if not (expected_comment.suggestion and actual_comment.suggestion):
            return False, None

        if not suggestions_match(
            expected_comment.suggestion,
            expected_comment.start_line,
            actual_comment.suggestion,
            actual_comment.get_start_line(),
        ):
            return False, None

        expected_comment.evaluation = EvaluationResult(
            found=True,
            actual_body=actual_comment.body_without_suggestion,
            actual_suggestion=actual_comment.suggestion,
        )
        return True, None

    def _should_consider_expected_comment(self, expected_comment: ExpectedReviewComment) -> bool:
        """
        Only consider expected comments that contain a suggestion.
        """
        return expected_comment.suggestion is not None

    def _should_consider_actual_comment(self, actual_comment: BenchmarkInputReviewComment) -> bool:
        """
        Only consider actual comments that contain a suggestion.
        """
        return actual_comment.suggestion is not None
