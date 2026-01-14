import logging

from github.Organization import Organization
from github.PullRequest import PullRequest
from github.PullRequestReview import PullRequestReview
from github.Repository import Repository

from src.types.benchmark_input_datatypes import (
    BenchmarkRun,
    BenchmarkInputPullRequest,
    BenchmarkInputRepository,
    BenchmarkInputReview,
    BenchmarkInputReviewComment,
)


class ReviewCommentRetriever:
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)

    def get_benchmark_runs_from_organization(self, organization: Organization) -> list[BenchmarkRun]:
        """
        Retrieves all review comments for all repositories and pull requests in the organization.
        """
        repos = organization.get_repos()
        self.logger.info(f"Found {repos.totalCount} repositories in organization '{organization.login}'")
        benchmark_repositories: dict[str, BenchmarkInputRepository] = {}

        pr_count = 0
        for repo in repos:
            repo_results = self.get_benchmark_from_repository(repo)
            benchmark_repositories[repo.name] = repo_results
            pr_count = max(pr_count, len(repo_results.pull_requests))

        runs = []
        for i in range(pr_count):
            run_repos: dict[str, BenchmarkInputPullRequest] = {}
            for repo_name, repository_result in benchmark_repositories.items():
                if i < len(repository_result.pull_requests):
                    run_repos[repo_name] = repository_result.pull_requests[i]
            runs.append(BenchmarkRun(
                organization_name=organization.login,
                repositories=run_repos,
                pr_number=i+1,
            ))
        return runs

    def get_benchmark_from_repository(self, repository: Repository) -> BenchmarkInputRepository:
        benchmark_pull_requests = []
        pulls = repository.get_pulls(state="all")

        self.logger.info(f"Processing repository '{repository.name}' with {pulls.totalCount} pull requests")

        for pr in pulls:
            benchmark_pull_requests.append(self.get_benchmark_from_pull_request(pr))

        return BenchmarkInputRepository(
            repository_name=repository.name,
            html_url=repository.html_url,
            pull_requests=benchmark_pull_requests,
        )

    def get_benchmark_from_pull_request(self, pull_request: PullRequest) -> BenchmarkInputPullRequest:
        benchmark_reviews = []
        benchmark_comments = []

        reviews = pull_request.get_reviews()
        comments = pull_request.get_review_comments()

        self.logger.debug(f"Processing PR #{pull_request.number} with {reviews.totalCount} reviews and {comments.totalCount} comments")

        for review in reviews:
            if self._review_applicable(review):
                benchmark_reviews.append(BenchmarkInputReview.from_pull_request_review(review))

        for comment in comments:
            benchmark_comments.append(BenchmarkInputReviewComment.from_pull_request_comment(comment))

        return BenchmarkInputPullRequest(
            number=pull_request.number,
            head_ref=pull_request.head.ref,
            html_url=pull_request.html_url,
            reviews=benchmark_reviews,
            comments=benchmark_comments,
        )

    def _review_applicable(self, review: PullRequestReview) -> bool:
        """
        Determines if a review is applicable for inclusion in the benchmark.

        Skips reviews that have no body content.
        """
        if review.body is None or review.body.strip() == "":
            return False
        return True
