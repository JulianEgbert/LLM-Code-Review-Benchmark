from github.PullRequestComment import PullRequestComment
from github.PullRequestReview import PullRequestReview
from pydantic import BaseModel

from src.utils.github import extract_suggestion_from_body, remove_suggestion_from_body
from src.utils.strings import remove_windows_linebreaks


class CommentUser(BaseModel):
    login: str
    type: str


class BenchmarkInputReviewComment(BaseModel):
    id: int
    body: str
    created_at: str | None = None
    updated_at: str | None = None
    path: str | None = None
    position: int | None = None
    original_position: int | None = None
    line: int | None = None
    original_line: int | None = None
    commit_id: str | None = None
    original_commit_id: str | None = None
    diff_hunk: str | None = None
    start_line: int | None = None
    original_start_line: int | None = None
    start_side: str | None = None
    side: str | None = None
    user: CommentUser | None = None
    html_url: str | None = None
    pull_request_review_id: int | None = None
    in_reply_to_id: int | None = None

    @property
    def suggestion(self) -> str | None:
        return extract_suggestion_from_body(self.body) if self.body else None

    @property
    def body_without_suggestion(self) -> str | None:
        return remove_suggestion_from_body(self.body) if self.body else None

    @staticmethod
    def from_pull_request_comment(comment: PullRequestComment):
        user_data = None
        if comment.user:
            user_data = CommentUser(login=comment.user.login, type=comment.user.type)

        return BenchmarkInputReviewComment(
            id=comment.id,
            body=comment.body,
            created_at=comment.created_at.isoformat() if comment.created_at else None,
            updated_at=comment.updated_at.isoformat() if comment.updated_at else None,
            path=comment.path,
            position=comment.position,
            original_position=comment.original_position,
            line=comment.line,
            original_line=comment.original_line,
            commit_id=comment.commit_id,
            original_commit_id=comment.original_commit_id,
            diff_hunk=comment.diff_hunk,
            start_line=comment.start_line,
            original_start_line=comment.original_start_line,
            start_side=comment.start_side,
            side=comment.side,
            user=user_data,
            html_url=comment.html_url,
            pull_request_review_id=comment.pull_request_review_id,
            in_reply_to_id=comment.in_reply_to_id,
        )

    def get_start_line(self) -> int | None:
        return self.start_line or self.line


class BenchmarkInputReview(BaseModel):
    body: str | None = None
    id: int | None = None

    @staticmethod
    def from_pull_request_review(review: PullRequestReview) -> "BenchmarkInputReview":
        return BenchmarkInputReview(
            body=remove_windows_linebreaks(review.body),
            id=review.id,
        )


class BenchmarkInputPullRequest(BaseModel):
    number: int
    head_ref: str
    html_url: str
    reviews: list[BenchmarkInputReview]
    comments: list[BenchmarkInputReviewComment]


class BenchmarkInputRepository(BaseModel):
    repository_name: str
    html_url: str
    pull_requests: list[BenchmarkInputPullRequest]


class BenchmarkRun(BaseModel):
    organization_name: str
    repositories: dict[str, BenchmarkInputPullRequest] = {}
    pr_number: int
