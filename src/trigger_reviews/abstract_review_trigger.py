import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, final

from github.Organization import Organization
from github.PullRequest import PullRequest
from github.Repository import Repository

if TYPE_CHECKING:
    from src.benchmark_runner.benchmark_runner_config import BenchmarkRunnerConfig


class AbstractReviewTrigger(ABC):
    benchmark_runner_config: "BenchmarkRunnerConfig"

    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)

    @final
    def trigger_organization_reviews(self, organization: Organization, benchmark_runner_config: "BenchmarkRunnerConfig"):
        self.benchmark_runner_config = benchmark_runner_config
        repos = organization.get_repos()
        self.logger.info(f"Found {repos.totalCount} repositories in organization {organization.login}")
        for repo in repos:
            self.trigger_repository_review(repo)

    @final
    def trigger_repository_review(self, repository: Repository):
        pull_requests = repository.get_pulls(state="all")
        self.logger.info(f"Triggering review for {pull_requests.totalCount} pull requests in repository {repository.full_name}")
        for pr in pull_requests:
            if self.pr_is_already_reviewed(pr):
                self.logger.info(f"Pull request #{pr.number} is already reviewed, skipping.")
                continue
            self.trigger_pull_request_review(pull_request=pr, repository=repository)
    
    @final
    def pr_is_already_reviewed(self, pull_request: PullRequest) -> bool:
        review_comments = pull_request.get_review_comments()
        if review_comments.totalCount > 0:
            return True
        reviews = pull_request.get_reviews()
        if reviews.totalCount == 0:
            return False
        for review in reviews:
            if "try again" not in review.body.lower():  # Account for failed copilot reviews
                return True
        return False

    @abstractmethod
    def trigger_pull_request_review(self, pull_request: PullRequest, repository: Repository):
        pass
