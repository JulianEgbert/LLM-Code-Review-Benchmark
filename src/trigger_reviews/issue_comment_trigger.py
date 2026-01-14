from github.PullRequest import PullRequest
from github.Repository import Repository

from .abstract_review_trigger import AbstractReviewTrigger


class IssueCommentTrigger(AbstractReviewTrigger):
    def __init__(self, trigger_comment_keyword: str = "/review"):
        super().__init__()
        self.trigger_comment_keyword = trigger_comment_keyword

    def trigger_pull_request_review(self, pull_request: PullRequest, repository: Repository):
        pull_request.create_issue_comment(body=self.trigger_comment_keyword)
        self.logger.debug(
            f"Created issue comment with keyword '{self.trigger_comment_keyword}' on PR #{pull_request.number} in repository {pull_request.base.repo.full_name}"
        )
