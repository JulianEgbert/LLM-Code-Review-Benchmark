from src.types.benchmark_expected_datatypes import EvaluationResult, ExpectedReviewComment
from src.types.benchmark_input_datatypes import BenchmarkInputReviewComment

from .abstract_benchmark_evaluator import AbstractBenchmarkEvaluator


class LineBasedBenchmarkEvaluator(AbstractBenchmarkEvaluator):
    def _evaluate_comment(
        self,
        expected_comment: ExpectedReviewComment,
        actual_comment: BenchmarkInputReviewComment,
    ) -> tuple[bool, dict[str, str] | None]:
        if not actual_comment.path == expected_comment.path:
            return False, None
        expected_comment.evaluation = EvaluationResult(
            found=True,
            actual_body=actual_comment.body_without_suggestion,
            actual_suggestion=actual_comment.suggestion,
        )
        return True, None
