import logging
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from github import Github
from github.Auth import Token
from github.GithubException import GithubException
from github.Organization import Organization
from github.PullRequest import PullRequest
from github.Repository import Repository
from pydantic import BaseModel, Field

from src.utils.git import disable_commit_signing, run_git_command, set_git_user


class CommitInfo(BaseModel):
    base_commit_sha: str
    head_commit_sha: str


class ReviewToolFile(BaseModel):
    path: str = ".github/workflows/review.yml"
    content: str


class BenchmarkPRClonerConfig(BaseModel):
    original_org_token: str | None = None
    clone_directory: Path | None = Field(
        default=None,
        description="Directory to clone the PR into. If None, a temporary directory will be used.",
    )
    main_branch_name: str = "main"
    pr_branch_name: str = "pr"
    num_pr_branches: int = Field(
        default=1,
        description="Number of PR branches to create (pr-1, pr-2, etc.). Each branch will have a separate PR for multiple benchmark runs.",
        ge=1,
    )
    repository_name_template: str = Field(
        default="{repo}",
        description="Template for naming the cloned repository. Use {owner} and {repo} as placeholders. When cloning for benchmarking, all information should be contained in the repo name.",
    )
    created_repository_private: bool = True
    commit_author_name: str = "Code Review Benchmark"
    commit_author_email: str = "CodeReview@Benchmark.com"
    repository_filter: Callable[[Repository], bool] | None = None
    delete_existing_repositories: bool = False  # Requires 'delete-repo' permission for the token
    additional_review_tool_files: list[ReviewToolFile] | None = None
    delete_reviews_in_existing_repositories: bool = False
    add_repository_secrets: dict[str, str] | None = None


class BenchmarkPRCloner:
    def __init__(
        self,
        origin_github: Github,
        target_organization: Organization,
        config: BenchmarkPRClonerConfig = BenchmarkPRClonerConfig(),
    ):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.logger.info(f"Initializing PRCloner for organization: {target_organization.login}")
        self.config = config
        self.origin_github = origin_github
        self.target_organization = target_organization
        if self.config.original_org_token:
            self.github_original = Github(auth=Token(self.config.original_org_token))
        else:
            self.github_original = self.origin_github

    def clone_prs_from_organization(self, organization: Organization):
        """
        Clones all PRs from the given organization.
        """
        repos = organization.get_repos()
        filtered_repos = [repo for repo in repos if not self.config.repository_filter or self.config.repository_filter(repo)]
        self.logger.info(f"Found {len(filtered_repos)} repositories in organization '{organization.login}' to clone PRs from.")
        for repo in filtered_repos:
            self.clone_pr_from_repo(repo)

    def clone_pr_from_repo(self, repository: Repository):
        """
        Clones the PR from the given repository.
        """
        pulls = repository.get_pulls(state="all")
        for pr in pulls:
            self.clone_pr(original_repository=repository, original_pull_request=pr)

    def _cleanup_created_repository_on_failure(self, repo: Repository | None):
        if not repo:
            return
        try:
            self.logger.info(f"Deleting repository '{repo.full_name}' due to failure during PR cloning.")
            repo.delete()
        except Exception as e:
            self.logger.error(f"Failed to delete repository '{repo.full_name}': {e}")

    def cleanup_existing_reviews(self, repository: Repository):
        """
        Deletes all existing review comments in the given repository.
        """
        self.logger.info(f"Cleaning up existing review comments in repository '{repository.full_name}'")
        pulls = repository.get_pulls(state="all")
        for pr in pulls:
            review_comments = pr.get_review_comments()
            self.logger.info(f"Found {review_comments.totalCount} review comments in PR #{pr.number} to delete.")
            for comment in review_comments:
                try:
                    comment.delete()
                    self.logger.debug(f"Deleted review comment ID {comment.id} in PR #{pr.number} of repository '{repository.full_name}'")
                except Exception as e:
                    self.logger.error(
                        f"Failed to delete review comment ID {comment.id} in PR #{pr.number} of repository '{repository.full_name}': {e}"
                    )

    def clone_pr(self, original_repository: Repository, original_pull_request: PullRequest) -> PullRequest | None:
        """
        Clones a single PR from the given repository.
        1. Creates a new repository in the target organization.
        2. Sets up branches and commits to mirror the original PR.
        3. Creates a new PR in the new repository.
        Returns the cloned PullRequest object.
        """
        target_repo = None
        try:
            commit_info = self._get_pr_commit_info(pull_request=original_pull_request)

            target_repo, was_newly_created = self._create_repository(original_repository, original_pull_request)
            if not was_newly_created:  # Repository already existed, nothing to clone
                branches = target_repo.get_branches()
                expected_branches = 1 + self.config.num_pr_branches  # main + pr branches
                if not branches.totalCount == expected_branches:
                    self.logger.critical(
                        f"Existing Repository '{target_repo.html_url}' has {branches.totalCount} branches and not {expected_branches} as expected. Please verify this repository manually."
                    )
                self.logger.info(f"Repository '{target_repo.full_name}' already exists.")
                if self.config.delete_reviews_in_existing_repositories:
                    self.cleanup_existing_reviews(target_repo)
                return None

            with self._get_working_directory(target_repo.name) as work_dir:
                self.logger.info(f"Setting up local directory at '{work_dir}'")

                main_branch, pr_branches = self._copy_repository_commits(
                    commit_info=commit_info,
                    original_repository=original_repository,
                    target_repo=target_repo,
                    dir=work_dir,
                )

                if self.config.add_repository_secrets:
                    self._add_repository_secrets(target_repo)

                # Create a PR for each branch
                cloned_pull_requests = []
                for pr_branch in pr_branches:
                    cloned_pr = self._create_pull_request(
                        target_repo=target_repo,
                        original_pull_request=original_pull_request,
                        main_branch=main_branch,
                        pr_branch=pr_branch,
                    )
                    cloned_pull_requests.append(cloned_pr)

                # Return the first PR for backward compatibility
                return cloned_pull_requests[0] if cloned_pull_requests else None
        except GithubException as e:
            self.logger.error(f"Github Exception: {e}")
            self._cleanup_created_repository_on_failure(target_repo)
            raise
        except Exception as e:
            self.logger.error(f"Unexpected error: {e}")
            self._cleanup_created_repository_on_failure(target_repo)
            raise

    def _add_repository_secrets(self, repository: Repository):
        for secret_name, secret_value in self.config.add_repository_secrets.items():
            self.logger.debug(f"Adding secret '{secret_name}' to repository '{repository.full_name}'")
            repository.create_secret(secret_name, secret_value)

    def _get_working_directory(self, repo_folder_name: str):
        """
        Returns a context manager for either a temporary directory or a configured directory based on the config.
        For configured directories, appends the repository folder name and PR number to create a unique subdirectory.
        """

        @contextmanager
        def directory_context():
            clone_directory = self.config.clone_directory
            if clone_directory is None:
                with tempfile.TemporaryDirectory() as temp_dir:
                    yield temp_dir
            else:
                base_path = clone_directory.resolve()
                full_path = base_path / repo_folder_name
                full_path.mkdir(parents=True, exist_ok=True)
                yield str(full_path)

        return directory_context()

    def _copy_repository_commits(
        self,
        commit_info: CommitInfo,
        original_repository: Repository,
        target_repo: Repository,
        dir: str,
    ) -> tuple[str, list[str]]:
        """
        Sets up the target repository with PR branches and commits.
        Returns the name of the main branch and a list of PR branch names.
        """
        original_dir = os.path.join(dir, "original")
        os.mkdir(original_dir)
        target_dir = os.path.join(dir, "target")
        os.mkdir(target_dir)

        self.logger.info(f"Cloning original repository from {original_repository.clone_url}")
        # clone into the `original` subdirectory so later commands use that path
        run_git_command(["clone", original_repository.clone_url, original_dir], dir)

        run_git_command(["init"], target_dir)
        run_git_command(["remote", "add", "origin", target_repo.clone_url], target_dir)

        self._setup_git_config(target_dir)

        # Process the base branch by creating an orphan main branch from the base commit tree
        main_branch_name = self.config.main_branch_name
        self._create_main_branch_from_base(
            target_dir=target_dir,
            original_dir=original_dir,
            main_branch_name=main_branch_name,
            base_commit_sha=commit_info.base_commit_sha,
        )

        # Create the first PR branch with all file operations
        pr_branches = []
        run_git_command(["checkout", commit_info.head_commit_sha], original_dir)

        first_pr_branch_name = f"{self.config.pr_branch_name}-1"
        self._create_pr_branch_from_head(
            target_dir=target_dir,
            original_dir=original_dir,
            main_branch_name=main_branch_name,
            pr_branch_name=first_pr_branch_name,
            head_commit_sha=commit_info.head_commit_sha,
        )
        pr_branches.append(first_pr_branch_name)
        self.logger.debug(f"Created PR branch 1/{self.config.num_pr_branches}: {first_pr_branch_name}")

        # For additional branches, just create refs pointing to the same commit
        if self.config.num_pr_branches > 1:
            # Get the commit SHA of the PR branch we just created
            pr_commit_sha = run_git_command(["rev-parse", "HEAD"], target_dir).strip()

            for i in range(2, self.config.num_pr_branches + 1):
                pr_branch_name = f"{self.config.pr_branch_name}-{i}"
                # Create a new branch pointing to the same commit and push it
                run_git_command(["push", "origin", f"{pr_commit_sha}:refs/heads/{pr_branch_name}"], target_dir)
                pr_branches.append(pr_branch_name)
                self.logger.debug(f"Created PR branch {i}/{self.config.num_pr_branches}: {pr_branch_name} (ref to same commit)")

        return main_branch_name, pr_branches

    def _setup_additional_review_tool_files(self, target_dir: str, commit_changes: bool = True):
        """
        Sets up additional review tool files in the target directory based on the configuration.
        """
        for review_tool_file in self.config.additional_review_tool_files:
            workflow_file_path = os.path.join(target_dir, review_tool_file.path)
            os.makedirs(os.path.dirname(workflow_file_path), exist_ok=True)

            try:
                with open(workflow_file_path, "w") as dest_file:
                    dest_file.write(review_tool_file.content)
            except Exception as e:
                self.logger.error(f"Failed to create workflow file: {e}")
                raise

        self.logger.info(f"{len(self.config.additional_review_tool_files)} additional review tool files created.")

        if commit_changes:
            run_git_command(["add", "."], target_dir)
            run_git_command(["commit", "-m", "Configure review tool"], target_dir)

    def _get_pr_commit_info(self, pull_request: PullRequest) -> CommitInfo:
        """
        Gets the commit information for the pull request based on the PR.
        """
        return CommitInfo(
            head_commit_sha=pull_request.head.sha,
            base_commit_sha=pull_request.base.sha,
        )

    def repo_exists(self, repository_name: str) -> Repository | None:
        """Returns the repository if it exists in the target organization, else None."""
        try:
            return self.target_organization.get_repo(repository_name)
        except GithubException as e:
            if e.status == 404:
                return None
            else:
                raise

    def _delete_existing_repository(self, repository: Repository) -> None:
        try:
            self.logger.info(f"Deleting existing repository {repository.full_name}")
            repository.delete()
        except GithubException as e:
            if e.status == 404:
                pass  # Repository does not exist, nothing to delete
            elif e.status == 401:
                self.logger.error(
                    "Authentication failed while trying to delete repository. Make sure the token has 'Administration' write permissions for repositories."
                )
                raise
            else:
                raise

    def _create_repository(self, original_repository: Repository, original_pull_request: PullRequest) -> tuple[Repository, bool]:
        """
        Creates a new private repository in the target organization or returns the existing one.
        Returns the repository object and a boolean indicating if it was created (True) or already existed (False).
        """
        repository_name = self.config.repository_name_template.format(
            owner=original_repository.owner.login,
            repo=original_repository.name,
        )
        existing_repo = self.repo_exists(repository_name)
        if existing_repo:
            if self.config.delete_existing_repositories:
                self._delete_existing_repository(existing_repo)
            else:
                return existing_repo, False

        self.logger.info(f"Creating repository {repository_name}")
        repo = self.target_organization.create_repo(
            name=repository_name,
            private=self.config.created_repository_private,
            description="Cloned repository for benchmarking",
        )
        return repo, True

    def _copy_files(self, origin: str, destination: str):
        """
        Copies files from `origin` to `destination`, excluding the `.git` directory.
        """
        for item in os.listdir(origin):
            if item == ".git":
                continue
            src = os.path.join(origin, item)
            dst = os.path.join(destination, item)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)

    def _delete_files(self, dir: str):
        """
        Delete all files and folders in `dir` except the `.git` folder.

        If a `.github` folder exists and a workflow file config is provided,
        it will also be preserved.
        """
        for item in os.listdir(dir):
            if item == ".git":
                continue
            item_path = os.path.join(dir, item)
            if os.path.isdir(item_path):
                shutil.rmtree(item_path)
            else:
                os.remove(item_path)

    def _create_main_branch_from_base(
        self,
        target_dir: str,
        original_dir: str,
        main_branch_name: str,
        base_commit_sha: str,
    ):
        """
        Create an orphan `main_branch_name` in `target_dir` based on the tree at
        `base_commit_sha` from `original_dir`, commit and push it to `origin`.
        """
        self.logger.debug(f"Getting state at parent commit: {base_commit_sha}")
        run_git_command(["checkout", base_commit_sha], original_dir)
        self._copy_files(original_dir, target_dir)

        self.logger.debug(f"Creating orphan branch {main_branch_name} with parent commit state")
        run_git_command(["checkout", "--orphan", main_branch_name], target_dir)
        run_git_command(["add", "."], target_dir)
        run_git_command(["commit", "-m", f"Main branch for PR at commit `{base_commit_sha}`"], target_dir)
        if self.config.additional_review_tool_files:
            self._setup_additional_review_tool_files(target_dir, commit_changes=True)
        run_git_command(["push", "origin", f"HEAD:refs/heads/{main_branch_name}"], target_dir)

    def _create_pr_branch_from_head(
        self,
        target_dir: str,
        original_dir: str,
        main_branch_name: str,
        pr_branch_name: str,
        head_commit_sha: str,
    ):
        """
        Create `pr_branch_name` in `target_dir` based on `main_branch_name`, then
        replace files with the state at `head_commit_sha` from `original_dir`, commit and push.
        """
        self.logger.debug(f"Creating branch {pr_branch_name} with PR final state")
        run_git_command(["checkout", head_commit_sha], original_dir)

        # ensure we are on the main branch locally and switch to it
        run_git_command(["checkout", main_branch_name], target_dir)
        run_git_command(["checkout", "-b", pr_branch_name], target_dir)

        # replace files in target_dir with the PR head state
        self._delete_files(target_dir)
        self._copy_files(original_dir, target_dir)
        if self.config.additional_review_tool_files:
            self._setup_additional_review_tool_files(target_dir, commit_changes=False)

        run_git_command(["add", "."], target_dir)
        run_git_command(["commit", "-m", f"Changes from PR: {pr_branch_name} at commit `{head_commit_sha}`"], target_dir)
        run_git_command(["push", "origin", f"HEAD:refs/heads/{pr_branch_name}"], target_dir)

    def _setup_git_config(self, repo_dir: str):
        """
        Configures the git username and email for commits in the given repository directory.
        """
        set_git_user(
            username=self.config.commit_author_name,
            email=self.config.commit_author_email,
            repo_dir=repo_dir,
        )
        disable_commit_signing(repo_dir)

    def _create_pull_request(
        self,
        target_repo: Repository,
        original_pull_request: PullRequest,
        main_branch: str,
        pr_branch: str,
    ) -> PullRequest:
        """
        Creates a pull request in the newly created repository.
        """
        new_pr = target_repo.create_pull(
            title=original_pull_request.title,
            body=original_pull_request.body or "",
            head=pr_branch,
            base=main_branch,
        )
        self.logger.debug(f"Created pull request: {new_pr.html_url}")
        return new_pr
