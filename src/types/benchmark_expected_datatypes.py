import logging

from github.PullRequestComment import PullRequestComment
from pydantic import BaseModel, Field

from src.utils.github import extract_categories_from_body, extract_suggestion_from_body, remove_suggestion_from_body
from src.utils.strings import remove_windows_linebreaks


class EvaluationResult(BaseModel):
    found: bool = Field(description="Whether this comment was addressed in the review.")
    actual_body: str | None = None
    actual_suggestion: str | None = None


class ExpectedReviewComment(BaseModel):
    path: str = Field(description="The file path the comment is associated with.")
    body: str = Field(description="The body of the comment.")
    subject_type: str = Field(
        default="line",
        description="The type of the subject the comment is associated with. Either 'line' or 'file'.",
    )
    line: int | None = Field(
        default=None,
        description="The line number the comment is associated with. The last line for multi-line comments. For file comments, this value is 1.",
    )
    start_line: int | None = Field(
        default=None,
        description="The start line number the comment is associated with.",
    )
    categories: list[str] = Field(
        default_factory=list,
        description="A list of categories the comment belongs to. Used for evaluating the benchmark results.",
    )
    evaluation: EvaluationResult | None = Field(
        default=None,
        description="The evaluation result for this comment. This will be filled during benchmarking.",
    )
    benchmark_comment: str | None = Field(
        default=None,
        description="Informational comment for benchmark purposes, not part of the review. This can contain hints on what makes this comment special.",
    )
    diff_hunk: str | None = Field(
        default=None,
        description="The diff hunk the comment is associated with, if available.",
    )

    @property
    def body_without_suggestion(self) -> str:
        return remove_suggestion_from_body(self.body)

    @property
    def suggestion(self) -> str | None:
        return extract_suggestion_from_body(self.body)

    @staticmethod
    def from_github_comment(comment: PullRequestComment) -> "ExpectedReviewComment":
        body = comment.body or ""
        body = remove_windows_linebreaks(body)
        return ExpectedReviewComment(
            path=comment.path,
            body=body,
            subject_type=comment.subject_type,
            line=comment.line,
            start_line=comment.start_line or comment.line,
            categories=extract_categories_from_body(body),
            diff_hunk=comment.diff_hunk,
        )


class ExpectedBenchmarkData(BaseModel):
    repositories: dict[str, list[ExpectedReviewComment]]

    @staticmethod
    def from_directory(directory: str) -> "ExpectedBenchmarkData":
        import json
        import os

        data = {}
        for filename in os.listdir(directory):
            if filename.endswith(".json"):
                repo_name = filename[:-5]  # Remove .json extension
                with open(os.path.join(directory, filename), "r") as f:
                    comments_data = json.load(f)
                    comments = [ExpectedReviewComment(**comment) for comment in comments_data]
                    logging.info(f"Loaded {len(comments)} expected comments from '{filename}'.")
                    data[repo_name] = comments
        return ExpectedBenchmarkData(repositories=data)
