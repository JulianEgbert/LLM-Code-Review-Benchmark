from src.types.benchmark_expected_datatypes import ExpectedReviewComment
from src.types.benchmark_input_datatypes import BenchmarkInputReviewComment
from src.utils.llm_client import LLMClient
from src.utils.github import expected_review_comment_to_prompt, benchmark_input_review_comment_to_prompt
import concurrent.futures

from .abstract_benchmark_evaluator import AbstractBenchmarkEvaluator


DEFAULT_TEMPERATURE = 0.0


class BodyBenchmarkEvaluator(AbstractBenchmarkEvaluator):
    """
    A benchmark evaluator that uses an LLM to semantically compare the bodies of review comments.
    """
    RETRY_COUNT = 10
    fallback_all_comments_on_file_when_no_overlap: bool = True
    excluded_repositories: set[str] = {"A1-large-pr-spelling"}

    def __init__(self, models: list[str] = None, temperature: float = DEFAULT_TEMPERATURE):
        """
        Initialize with a list of three LLM model names.
        """
        super().__init__()
        if models is None:
            models = ["gpt-4o-mini", "claude-sonnet-4-20250514", "gemini-2.5-flash"]
        if len(models) != 3:
            raise ValueError("Exactly three models must be provided.")
        self._models = models
        self._temperature = temperature

    # def display_name(self) -> str:
    #     return super().display_name() + f"_ensemble_{'_'.join(self._models)}_T{self._temperature}"

    def evaluation_configuration(self) -> dict[str, str] | None:
        return {
            "evaluation_models": ','.join(self._models),
            "temperature": str(self._temperature),
        }

    @property
    def llm_client(self) -> LLMClient:
        if not hasattr(self, "_llm_client"):
            self._llm_client = LLMClient()
        return self._llm_client

    def _evaluate_comment(
        self,
        expected_comment: ExpectedReviewComment,
        actual_comment: BenchmarkInputReviewComment,
    ) -> tuple[bool, dict[str, str] | None]:
        """
        Uses three LLMs to compare the bodies of two review comments and returns the majority decision.
        Also returns a feedback dict mapping each model to its raw response.
        """
        system_prompt = (
            "You are an expert code review analyst. Determine if the actual review comment covers the same code issue "
            "that the expected review comment is pointing out."
            "In your response, respond with only 'true' or 'false' and NO ADDITIONAL TEXT."
        )

        prompt = (
            f"Expected Review Comment:\n{expected_review_comment_to_prompt(expected_comment)}\n\n---"
            f"Actual Review Comment:\n{benchmark_input_review_comment_to_prompt(actual_comment)}\n\n---"
            "Respond with only 'true' if they address the same underlying issue, or 'false' if they are not."
        )

        def query_model(model) -> tuple[str, str | None]:
            """
            Queries a single model and returns its response.
            Retries up to RETRY_COUNT times if the response is not valid.
            """
            bad_responses = []
            for _ in range(self.RETRY_COUNT):
                response = self.llm_client.simple_completion(
                    prompt=prompt,
                    model=model,
                    temperature=self._temperature,
                    system_message=system_prompt,
                )
                if response is not None:
                    # This was changed as Claude sometimes returns additional text beyond 'true' or 'false'
                    verdict = response.strip().lower()[:5]
                    if "true" in verdict or "false" in verdict:
                        return model, response
                bad_responses.append(response)
                
            self.logger.critical(f"Model '{model}' failed to provide a valid response after {self.RETRY_COUNT} attempts. Responses: {bad_responses}")
            return model, None

        decisions = []
        feedback = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(query_model, model) for model in self._models]
            for future in concurrent.futures.as_completed(futures):
                model, response = future.result()
                feedback[model] = str(response) if response is not None else "None"
                if response and response.strip().lower() == "true":
                    decisions.append(True)
                else:
                    decisions.append(False)

        # Majority vote
        majority = decisions.count(True) >= 2
        return majority, feedback
