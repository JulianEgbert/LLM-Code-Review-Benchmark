from github.PullRequest import PullRequest
from github.Repository import Repository

from .abstract_review_trigger import AbstractReviewTrigger


class ReviewRequestTrigger(AbstractReviewTrigger):
    """
    Trigger that requests a review from a specified GitHub user on each pull request.

    By default, it requests a review from the GitHub Copilot.
    """

    def __init__(self, reviewer_username: str = "copilot-pull-request-reviewer[bot]"):
        super().__init__()
        self.reviewer_username = reviewer_username

    def trigger_pull_request_review(self, pull_request: PullRequest, repository: Repository):
        pull_request.create_review_request(reviewers=[self.reviewer_username])
        self.logger.debug(
            f"Requested review from {self.reviewer_username} on PR #{pull_request.number} in repository {pull_request.base.repo.full_name}"
        )
