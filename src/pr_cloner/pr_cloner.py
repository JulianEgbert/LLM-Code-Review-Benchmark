import logging
import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from typing import Callable

from github import Github
from github.Auth import Token
from github.GithubException import GithubException
from github.PullRequest import PullRequest
from github.Repository import Repository
from pydantic import BaseModel

from src.utils.github import validate_pr_url

from .pr_cloner_config import PRClonerConfig


class CommitInfo(BaseModel):
    base_commit_sha: str
    head_commit_sha: str


class PRCloner:
    def __init__(
        self,
        github_token: str,
        target_organization: str,
        config: PRClonerConfig = PRClonerConfig(),
    ):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.logger.info(f"Initializing PRCloner for organization: {target_organization}")
        self.config = config
        self.github = Github(auth=Token(github_token), base_url=self.config.target_api_base_url)
        self.organization_name = target_organization
        self.organization = self.github.get_organization(target_organization)
        if self.config.original_org_token:
            self.github_original = Github(auth=Token(self.config.original_org_token), base_url=self.config.original_api_base_url)
        else:
            self.github_original = self.github

    def _get_working_directory(self, repo_folder_name: str, pr_number: int):
        """
        Returns a context manager for either a temporary directory or a configured directory based on the config.
        For configured directories, appends the repository folder name and PR number to create a unique subdirectory.
        """

        @contextmanager
        def directory_context():
            if self.config.clone_directory is None:
                with tempfile.TemporaryDirectory() as temp_dir:
                    yield temp_dir
            else:
                base_path = self.config.clone_directory.resolve()
                full_path = base_path / repo_folder_name
                full_path.mkdir(parents=True, exist_ok=True)
                yield str(full_path)

        return directory_context()

    def get_pr_changed_files(self, owner: str, repo: str, pr_number: int) -> list[str]:
        """
        Gets the list of files changed in a PR.
        Returns a list of file paths.
        """
        try:
            repo_obj = self.github.get_repo(f"{owner}/{repo}")
            pr = repo_obj.get_pull(pr_number)
            files = pr.get_files()
            changed_files = [file.filename for file in files]
            self.logger.info(f"Found {len(changed_files)} files changed in PR #{pr_number}")
            for file_path in changed_files:
                self.logger.debug(f"  Changed file: {file_path}")

            return changed_files

        except GithubException as e:
            self.logger.error(f"GitHub API error while getting PR files: {e}")
            raise

    def _get_pr_commit_info(self, pull_request: PullRequest, commit_id: str | None = None) -> CommitInfo:
        """
        Gets the commit information for the pull request based on the PR.

        If commit_id is provided, uses that as the head commit SHA.
        """
        head_commit_sha = commit_id or pull_request.head.sha
        base_commit_sha = pull_request.base.sha

        return CommitInfo(
            head_commit_sha=head_commit_sha,
            base_commit_sha=base_commit_sha,
        )

    def _get_pr_merge_commit_info(
        self,
        repository: Repository,
        pull_request: PullRequest,
        commit_id: str | None = None,
    ) -> CommitInfo:
        """
        Gets the commit information for the pull request
        """
        if not pull_request.merged:
            if self.config.allow_unmerged_pr:
                return self._get_pr_commit_info(pull_request=pull_request, commit_id=commit_id)
            else:
                raise ValueError(f"PR #{pull_request.number} is not merged")
        merge_commit_sha = pull_request.merge_commit_sha
        if not merge_commit_sha:
            raise ValueError(f"PR #{pull_request.number} does not have a merge commit")

        merge_commit = repository.get_commit(merge_commit_sha)
        parents = merge_commit.parents

        if len(parents) != 1:
            raise ValueError(f"Merge commit has {len(parents)} parents, expected exactly 1")

        parent_commit_sha = parents[0].sha

        return CommitInfo(
            head_commit_sha=commit_id or merge_commit_sha,
            base_commit_sha=parent_commit_sha,
        )

    def _get_or_create_repository(self, repo_name: str, commit_info: CommitInfo) -> Repository:
        """
        Creates a new private repository in the target organization or gets existing one.
        Returns the repository clone URL.
        """
        try:
            # Try to get existing repository
            repo = self.organization.get_repo(repo_name)
            self.logger.info(f"Repository {self.organization_name}/{repo_name} already exists")
            return repo
        except GithubException:
            try:
                self.logger.info(f"Creating new repository {self.organization_name}/{repo_name}")
                repo = self.organization.create_repo(
                    name=repo_name,
                    private=self.config.created_repository_private,
                    description=f"Cloned repository for PR analysis with base commit {commit_info.base_commit_sha} and head commit {commit_info.head_commit_sha}",
                )
                return repo
            except GithubException as e:
                self.logger.error(f"Failed to create repository: {e}")
                raise

    def _repository_exists(self, repo_name: str) -> bool:
        """
        Checks if a repository exists in the target organization.
        """
        try:
            self.organization.get_repo(repo_name)
            return True
        except GithubException:
            return False

    def run_git_command(self, command: list[str], dir: str) -> str | None:
        """
        Runs a git command and returns the output.
        """
        try:
            command = ["git"] + command
            self.logger.debug(f"Running command: {' '.join(command)} in '{dir}'")
            result = subprocess.run(command, cwd=dir, capture_output=True, text=True, check=True)
            return result.stdout
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Git command failed: {' '.join(command)}")
            self.logger.error(f"Error: {e.stderr}")
            raise

    def commit_and_push(self, commit_message: str, dir: str, branch_name: str | None):
        # self.logger.debug(self.run_git_command(["status"], dir))
        self.run_git_command(["add", "."], dir)
        self.run_git_command(["commit", "-m", commit_message], dir)
        self.run_git_command(["push", "-u", "origin", branch_name], dir)

    def _copy_files(self, old_dir: str, new_dir: str):
        """
        Copies files from old_dir to new_dir, excluding .git directory.
        """
        for item in os.listdir(old_dir):
            if item != ".git":
                src = os.path.join(old_dir, item)
                dst = os.path.join(new_dir, item)
                if os.path.isdir(src):
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)

    def _delete_files(self, dir: str):
        for item in os.listdir(dir):
            if item != ".git":
                item_path = os.path.join(dir, item)
                if os.path.isdir(item_path):
                    shutil.rmtree(item_path)
                else:
                    os.remove(item_path)

    def _delete_dot_github_folder(self, dir: str):
        """
        Deletes the .github folder and its contents.
        """
        github_dir = os.path.join(dir, ".github")
        if os.path.exists(github_dir):
            shutil.rmtree(github_dir)
            self.logger.debug("Deleted .github directory")
        else:
            self.logger.debug(".github directory does not exist, skipping deletion")

    def _setup_git_config(self, repo_dir: str):
        """
        Sets up custom git configuration for the repository.
        """
        self.logger.info("Setting up custom git configuration")

        # Set custom author for commits
        self.run_git_command(["config", "user.name", self.config.commit_author_name], repo_dir)
        self.run_git_command(["config", "user.email", self.config.commit_author_email], repo_dir)

        # Disable commit signing
        self.run_git_command(["config", "commit.gpgsign", "false"], repo_dir)
        self.run_git_command(["config", "tag.gpgsign", "false"], repo_dir)

    def _check_if_branches_exist(self, repository: Repository, main_branch_name: str, pr_branch_name: str) -> tuple[bool, bool]:
        """
        Checks if the main and PR branches already exist in the target repository.
        Returns (main_exists, pr_exists)
        """

        def branch_exists(branch_name: str) -> bool:
            try:
                repository.get_branch(branch_name)
                self.logger.warning(f"Branch '{branch_name}' already exists")
                return True
            except GithubException:
                return False

        main_exists = branch_exists(main_branch_name)
        pr_exists = branch_exists(pr_branch_name)
        return main_exists, pr_exists

    def _setup_repository_with_pr(
        self,
        commit_info: CommitInfo,
        repo_obj: Repository,
        pr: PullRequest,
        target_repo: Repository,
        dir: str,
    ) -> tuple[str, str]:
        """
        Sets up the target repository with PR branches and commits.
        """
        base_commit_sha = commit_info.base_commit_sha
        head_commit_sha = commit_info.head_commit_sha

        main_branch_name = self.config.main_branch_name
        pr_branch_name = self.config.pr_branch_name

        main_exists, pr_exists = self._check_if_branches_exist(
            repository=target_repo,
            main_branch_name=main_branch_name,
            pr_branch_name=pr_branch_name,
        )

        if main_exists and pr_exists:
            self.logger.info("Both main and PR branches already exist. Skipping cloning process.")
            return main_branch_name, pr_branch_name

        # Clone the original repository
        original_repo_url = repo_obj.clone_url
        original_dir = os.path.join(dir, "original")
        target_dir = os.path.join(dir, "target")

        self.logger.info(f"Cloning original repository from {original_repo_url}")
        self.run_git_command(["clone", original_repo_url, original_dir], dir)

        # Create target repository directory
        os.makedirs(target_dir)
        self.run_git_command(["init"], target_dir)
        self.run_git_command(["remote", "add", "origin", target_repo.clone_url], target_dir)

        # Setup custom git configuration
        self._setup_git_config(target_dir)

        # Only create main branch if it doesn't exist
        if not main_exists:
            self.logger.info(f"Getting state at parent commit: {base_commit_sha}")
            self.run_git_command(["checkout", base_commit_sha], original_dir)
            self._copy_files(original_dir, target_dir)
            self._delete_dot_github_folder(target_dir)
            self.logger.info(f"Creating orphan branch {main_branch_name} with parent commit state")
            self.run_git_command(["checkout", "--orphan", main_branch_name], target_dir)
            self.commit_and_push(
                f"Main branch for PR #{pr.number} at commit `{base_commit_sha}`",
                target_dir,
                main_branch_name,
            )
        else:
            self.logger.warning(f"Main branch {main_branch_name} already exists, skipping creation")
            # Still need to fetch the branch for PR branch creation
            self.run_git_command(
                ["fetch", "origin", f"{main_branch_name}:{main_branch_name}"],
                target_dir,
            )
            self.run_git_command(["checkout", main_branch_name], target_dir)

        # Only create PR branch if it doesn't exist
        if not pr_exists:
            self.logger.info(f"Creating branch {pr_branch_name} with PR final state at commit: {head_commit_sha}")
            self.run_git_command(["checkout", head_commit_sha], original_dir)
            self.run_git_command(["checkout", "-b", pr_branch_name], target_dir)
            self._delete_files(target_dir)
            self._copy_files(original_dir, target_dir)
            self._delete_dot_github_folder(target_dir)
            self.commit_and_push(
                f"Changes from PR #{pr.number}: {pr.title} at commit `{head_commit_sha}`",
                target_dir,
                pr_branch_name,
            )
        else:
            self.logger.warning(f"PR branch {pr_branch_name} already exists, skipping creation")

        return main_branch_name, pr_branch_name

    def create_pull_request(
        self,
        repo_name: str,
        original_pr: PullRequest,
        main_branch: str,
        pr_branch: str,
    ):
        """
        Creates a pull request in the target repository.
        """
        try:
            self.logger.info(f"Creating pull request from {pr_branch} to {main_branch}")
            target_repo = self.organization.get_repo(repo_name)

            new_pr = target_repo.create_pull(
                title=original_pr.title,
                body=original_pr.body or f"Original PR: {original_pr.html_url}",
                head=pr_branch,
                base=main_branch,
            )

            self.logger.info(f"Created pull request: {new_pr.html_url}")
            return new_pr

        except GithubException as e:
            self.logger.error(f"Failed to create pull request: {e}")
            raise

    def clone_pr(
        self,
        pr_url: str,
        on_success: Callable[[str, PullRequest, PullRequest], None] | None = None,
    ):
        """
        Clones a GitHub pull request into a new repository.

        Accepts a callback function that is called after the cloning was successful.
        This function receives the path to the temporary directory and a list of changed files.
        """
        try:
            owner, repo, pr_number, commit_id = validate_pr_url(pr_url)
            self.logger.info(f"Processing PR #{pr_number} from {owner}/{repo}")

            repository = self.github_original.get_repo(f"{owner}/{repo}")
            original_pull_request = repository.get_pull(pr_number)

            commit_info = self._get_pr_merge_commit_info(
                repository=repository,
                pull_request=original_pull_request,
                commit_id=commit_id,
            )
            self.logger.debug(f"Found merge commit with parent: {commit_info.base_commit_sha}, merge: {commit_info.head_commit_sha}")

            # The name of the newly cloned repository in the target organization
            target_repo_name = self.config.repository_name_template.format(
                owner=owner,
                repo=repo,
                pr_number=pr_number,
                commit_id=commit_info.head_commit_sha,
            )

            if self.config.skip_if_target_repository_exists and self._repository_exists(target_repo_name):
                self.logger.info(f"Repository {self.organization_name}/{target_repo_name} already exists. Skipping cloning process.")
                return

            target_repo = self._get_or_create_repository(target_repo_name, commit_info=commit_info)

            # Create working directory for git operations (temporary or configured)
            with self._get_working_directory(target_repo_name, pr_number) as work_dir:
                self.logger.info(f"Setting up local directory at '{work_dir}'")

                # Setup repository with branches
                main_branch, pr_branch = self._setup_repository_with_pr(
                    commit_info=commit_info,
                    repo_obj=repository,
                    pr=original_pull_request,
                    target_repo=target_repo,
                    dir=work_dir,
                )

                # Create pull request
                cloned_pull_request = self.create_pull_request(target_repo_name, original_pull_request, main_branch, pr_branch)

                self.logger.info("Clone process completed successfully!")

                if on_success:
                    self.logger.info("Executing on_success callback")
                    target_repo_path = os.path.join(work_dir, "target")
                    try:
                        on_success(
                            target_repo_path,
                            original_pull_request,
                            cloned_pull_request,
                        )
                    except Exception as e:
                        self.logger.error(f"Error in on_success callback: {e}")
                    finally:
                        subprocess.run(["git", "push"], cwd=target_repo_path)
                        self.logger.info("Pushed changes from on_success callback")

                self.logger.info(f"PR cloning and setup complete. You can find the new PR at: {cloned_pull_request.html_url}")

        except GithubException as e:
            self.logger.error(f"Github Exception: {e}")
        except Exception as e:
            self.logger.error(f"Unexpected error: {e}")
            raise
