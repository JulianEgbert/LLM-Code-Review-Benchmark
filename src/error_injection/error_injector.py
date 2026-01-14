import json
import logging
import os
import subprocess

from github.PullRequest import PullRequest
from github.PullRequestComment import PullRequestComment
from pydantic import BaseModel

from src.types.benchmark_expected_datatypes import ExpectedReviewComment
from src.utils.github import pull_request_comment_to_prompt

from .error_injection_utils import add_commit, changes_exist, run_claude_cli


class ErrorInjectorConfig(BaseModel):
    directory: str
    make_commit: bool = True
    skip_bot_comments: bool = True
    create_comments_for_injected_errors: bool = False
    save_expected_errors_as_file: bool = False
    introduce_and_identify_errors_in_single_run: bool = False  # Setting this to True is not recommended as review comments created for injected errors will shift due to subsequent commits and be marked as outdated.


class ErrorInjector:
    identified_error_file_name = "injected_error.json"
    injected_error_json_prompt_template = f"""For the injected error, create a JSON file called `{identified_error_file_name}` in the root directory with the following fields:
* "path": The file path where the error was injected.
* "start_line": The line number where the error starts. For single-line errors, this is the same as "line".
* "line": The line number where the error ends. For single-line errors, this is the same as "start_line".
* "categories": A list of generic categories (strings) for the injected error, preferably one or more of the following: "Spelling and Grammar", "Naming Conventions", "Naming Clarity", "Code Duplication", "Code Complexity", "Magic Numbers", "Missing or Incorrect Code Comments", "Error and Exception Handling", "Business Logic Errors", "Indexing/Boundary Condition Errors".
"""

    injection_prompt_template = """You are an assistant for a code review study. Your task is to re-inject errors into the codebase based on review comments made by a human reviewer previously.
For this study, we need to reintroduce the errors that were pointed out in the review comments and are already fixed. Modify the code to include these errors again so they can be found in a review.

Given this review comment (and potential replies), first determine whether the comment indicates an actual error that is objective, location-specific and actionable. If the comment is subjective, vague, or not directly related to a specific code change, do not do anything.
Otherwise, modify the code to reintroduce the error that was pointed out in the comment. Make sure to re-inject the error at the exact location that was originally pointed out in the review comment.
When re-injecting the error, ensure that:
* The error is reintroduced in a way that closely resembles the original issue
* The code remains syntactically correct and runnable
* Only the specific error mentioned in the comment is reintroduced, without adding a comment or explanation of the error
"""

    identify_injected_error_prompt_template = f"You are an assistant for a code review study. Your task is to identify the errors that were re-injected into the codebase based on review comments made by a human reviewer previously. Those errors might be at different positions than originally pointed out.\n\n{injected_error_json_prompt_template}"

    def __init__(self, config: ErrorInjectorConfig) -> None:
        self.logger = logging.getLogger(__name__)
        self.config = config

    def _review_comment_can_be_reverted(self, comment: PullRequestComment) -> bool:
        if comment.in_reply_to_id is not None:
            self.logger.debug(f"Comment {comment.id} is a reply, cannot be reverted.")
            return False
        return True

    def _build_comment_reply_dict(self, comments: list[PullRequestComment]) -> dict[int, list[PullRequestComment]]:
        replies: dict[int, list[PullRequestComment]] = {}
        for comment in comments:
            if self.config.skip_bot_comments and comment.user.type == "Bot":
                self.logger.debug(f"Skipping comment {comment.id} by non-user {comment.user.type}")
                continue
            if comment.in_reply_to_id is None:
                continue
            if comment.in_reply_to_id not in replies:
                replies[comment.in_reply_to_id] = []
            replies[comment.in_reply_to_id].append(comment)
        return replies

    def inject_errors(self, original_pull_request: PullRequest, cloned_pull_request: PullRequest) -> list[ExpectedReviewComment]:
        if self.config.introduce_and_identify_errors_in_single_run:
            return self.inject_and_identify_errors(original_pull_request, cloned_pull_request)
        self.logger.info("Injecting errors into pull request")
        review_comments = original_pull_request.get_review_comments()
        revertable_comments = [review_comment for review_comment in review_comments if self._review_comment_can_be_reverted(review_comment)]
        replies = self._build_comment_reply_dict(review_comments)

        self.logger.info(f"Found {len(revertable_comments)} revertable comments to inject errors from")
        injected_error_comments: list[PullRequestComment] = []
        for review_comment in revertable_comments:
            injected = self.inject_error(
                original_comment=review_comment,
                replies=replies.get(review_comment.id, []),
            )
            if injected:
                injected_error_comments.append(review_comment)
        self.logger.info(f"Injected errors for {len(injected_error_comments)} comments")

        subprocess.run(["git", "push"], cwd=self.config.directory)
        self.logger.info("Pushed changes to remote repository")
        injected_errors = self.identify_injected_errors(injected_error_comments)
        if self.config.create_comments_for_injected_errors:
            self._create_comments_for_injected_errors(injected_errors, cloned_pull_request)
        return injected_errors

    def inject_error(self, original_comment: PullRequestComment, replies: list[PullRequestComment]) -> bool:
        """
        Inject error based on a single review comment and its replies.

        Returns True if an error was injected, False otherwise.
        """
        self.logger.debug(f"Processing comment: {original_comment.id}")
        prompt = self._comment_to_injection_prompt(original_comment, replies)

        run_claude_cli(prompt=prompt, repo_path=self.config.directory)
        if not changes_exist(self.config.directory):
            self.logger.info(f"No changes detected after attempting to inject error for comment {original_comment.id}")
            return False

        if self.config.make_commit:
            add_commit(
                repo_path=self.config.directory,
                commit_message=f"Inject errors from review comment {original_comment.id}",
            )
        return True

    def inject_and_identify_errors(self, original_pull_request: PullRequest, cloned_pull_request: PullRequest) -> list[ExpectedReviewComment]:
        self.logger.info("Injecting errors into pull request")
        review_comments = original_pull_request.get_review_comments()
        revertable_comments = [review_comment for review_comment in review_comments if self._review_comment_can_be_reverted(review_comment)]
        replies = self._build_comment_reply_dict(review_comments)

        self.logger.info(f"Found {len(revertable_comments)} revertable comments to inject errors from")
        injected_error_comments: list[ExpectedReviewComment] = []
        for review_comment in revertable_comments:
            expected_comment = self.inject_and_identify_error(
                original_comment=review_comment,
                replies=replies.get(review_comment.id, []),
                cloned_pull_request=cloned_pull_request,
            )
            if expected_comment:
                injected_error_comments.append(expected_comment)
        self.logger.info(f"Injected errors for {len(injected_error_comments)} comments")
        return injected_error_comments

    def inject_and_identify_error(
        self, original_comment: PullRequestComment, replies: list[PullRequestComment], cloned_pull_request: PullRequest
    ) -> ExpectedReviewComment | None:
        """
        Inject error based on a single review comment and its replies.

        Returns True if an error was injected, False otherwise.
        """
        self.logger.debug(f"Processing comment: {original_comment.id}")
        prompt = self._comment_to_injection_prompt(original_comment, replies)

        run_claude_cli(prompt=prompt, repo_path=self.config.directory)
        if not changes_exist(self.config.directory):
            self.logger.info(f"No changes detected after attempting to inject error for comment {original_comment.id}")
            return None

        try:
            expected_comment = self.read_injected_error_from_file(original_comment)
        except Exception as e:
            self.logger.error(f"Failed to read injected error from file for comment {original_comment.id}: {e}")
            return None

        if self.config.make_commit:
            add_commit(
                repo_path=self.config.directory,
                commit_message=f"Inject errors from review comment {original_comment.id}",
            )
            subprocess.run(["git", "push"], cwd=self.config.directory)

        if self.config.create_comments_for_injected_errors:
            self._create_comments_for_injected_errors([expected_comment], cloned_pull_request)
        return expected_comment

    def identify_injected_errors(self, injected_errors: list[PullRequestComment]) -> list[ExpectedReviewComment]:
        self.logger.info("Identifying injected errors")
        found_injected_errors: list[ExpectedReviewComment] = []
        for comment in injected_errors:
            injected_error = self.find_injected_error(comment)
            if injected_error is None:
                self.logger.warning(f"Could not find injected error for comment {comment.id}")
            found_injected_errors.append(injected_error)

        if self.config.save_expected_errors_as_file:
            with open(f"{self.config.directory}/error_injection_expected.json", "w") as f:
                json.dump([comment.model_dump() for comment in found_injected_errors], f, indent=2)
            add_commit(self.config.directory, "Add expected injected errors from error injection process")

        return found_injected_errors

    def find_injected_error(self, comment: PullRequestComment) -> ExpectedReviewComment:
        self.logger.info(f"Finding injected error for comment {comment.id}")
        prompt = self._find_injected_error_prompt(comment)
        run_claude_cli(prompt=prompt, repo_path=self.config.directory)
        return self.read_injected_error_from_file(comment)

    def read_injected_error_from_file(self, comment: PullRequestComment) -> ExpectedReviewComment:
        found_error_path = f"{self.config.directory}/{self.identified_error_file_name}"
        if os.path.exists(found_error_path):
            with open(found_error_path, "r") as f:
                data: dict = json.load(f)
                self.logger.debug(f"Loaded injected error data: {data}")
                expected_comment = ExpectedReviewComment(
                    path=data["path"],
                    start_line=data["start_line"],
                    line=data["line"],
                    body=comment.body,
                    categories=data.get("categories", ["injected_error"]),
                    benchmark_comment=f"Injected error for original comment from '{comment.html_url}'",
                )
            os.remove(found_error_path)
            self.logger.info(f"Found injected error: {expected_comment}")
            return expected_comment
        return ExpectedReviewComment(
            path=comment.path,
            start_line=comment.start_line,
            line=comment.line,
            body=comment.body,
            categories=["injected_error", "failed_to_identify"],
            benchmark_comment=f"Couldn't find injected error for original comment from '{comment.html_url}'",
        )

    def _create_comments_for_injected_errors(self, injected_errors: list[ExpectedReviewComment], cloned_pull_request: PullRequest) -> None:
        cloned_pull_request.update()
        for error in injected_errors:
            try:
                post_arguments = {
                    "body": f"### {', '.join(error.categories)}\n\n{error.body}",
                    "path": error.path,
                    "commit": cloned_pull_request.head.sha,
                }
                if error.line is not None:
                    post_arguments["line"] = error.line
                    if error.start_line is not None:
                        post_arguments["start_line"] = error.start_line
                else:
                    post_arguments["subject_type"] = "file"

                created_comment = cloned_pull_request.create_review_comment(**post_arguments)
                self.logger.info(f"Created review comment for injected error at {created_comment.html_url}")
            except Exception as e:
                self.logger.error(f"Failed to create review comment for error {error}: {e}")
                try:
                    cloned_pull_request.create_issue_comment(
                        body=f"Failed to create review comment for injected error at {error.path}:{error.line}. Error: {e}",
                    )
                except Exception as ie:
                    self.logger.critical(f"Failed to create issue comment for error {error}: {ie}")

    def _comment_to_injection_prompt(self, comment: PullRequestComment, replies: list[PullRequestComment]) -> str:
        prompt = f"{self.injection_prompt_template}\n"
        if self.config.introduce_and_identify_errors_in_single_run:
            prompt += f"{self.injected_error_json_prompt_template}\n"
        prompt += f"\n{pull_request_comment_to_prompt(comment)}"
        if replies:
            prompt += "\n---\nThe following replies were made to the original comment:\n"
            for reply in replies:
                prompt += f"\n{reply.body}\n\n---"
        return prompt

    def _find_injected_error_prompt(self, comment: PullRequestComment) -> str:
        prompt = (
            f"{self.identify_injected_error_prompt_template}\n\n"
            "Find the error that was injected based on the following review comment from the original pull request:\n\n"
            f"{pull_request_comment_to_prompt(comment)}"
        )
        return prompt
