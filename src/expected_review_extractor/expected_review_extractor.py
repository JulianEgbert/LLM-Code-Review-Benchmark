import logging
from typing import Callable

from github.Organization import Organization
from github.Repository import Repository
from github.PullRequest import PullRequest

from src.types.benchmark_expected_datatypes import ExpectedReviewComment, ExpectedBenchmarkData


class ExpectedReviewExtractor:
    def __init__(self, repository_filter: Callable[[Repository], bool] | None = None):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.repository_filter = repository_filter

    def extract_expected_reviews_for_organization(self, organization: Organization) -> ExpectedBenchmarkData:
        expected_comments: dict[str, list[ExpectedReviewComment]] = {}
        repositories = organization.get_repos()
        filtered_repositories = [repo for repo in repositories if not self.repository_filter or self.repository_filter(repo)]
        self.logger.info(
            f"Extracting expected review comments from {len(filtered_repositories)} repositories in organization '{organization.login}'."
        )
        for repository in filtered_repositories:
            expected_comments[repository.name] = self.extract_expected_reviews_for_repository(repository)
        return ExpectedBenchmarkData(repositories=expected_comments)

    def extract_expected_reviews_for_repository(self, repository: Repository) -> list[ExpectedReviewComment]:
        pull_requests = repository.get_pulls(state="all")
        assert pull_requests.totalCount == 1, (
            f"Expected exactly one pull request in repository {repository.full_name}, found {pull_requests.totalCount}"
        )
        return self.extract_expected_reviews_for_pull_request(pull_requests[0])

    def extract_expected_reviews_for_pull_request(self, pr: PullRequest) -> list[ExpectedReviewComment]:
        expected_comments: list[ExpectedReviewComment] = []
        review_comments = pr.get_review_comments()
        expected_comments = [ExpectedReviewComment.from_github_comment(comment) for comment in review_comments]
        self.logger.info(
            f"Extracted {len(expected_comments)} expected review comments from PR #{pr.number} in repository '{pr.base.repo.full_name}'."
        )
        return expected_comments
