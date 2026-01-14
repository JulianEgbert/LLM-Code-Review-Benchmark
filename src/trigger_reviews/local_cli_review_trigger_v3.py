from github.PullRequest import PullRequest

from .local_cli_review_trigger_v2 import LocalCLIReviewTriggerV2


class LocalCLIReviewTriggerV3(LocalCLIReviewTriggerV2):
    def get_prompt(self, pull_request: PullRequest) -> str:
        return f"""## Role

You're a senior software engineer conducting a thorough code review on this pull request: `{pull_request.html_url}`. Provide review comments using the GitHub MCP Server.

## Review Task

Your task is to examine the provided pull request, focusing on the changes, and offer concise, actionable suggestions to fix possible bugs and problems, and enhance code quality and performance.

You are currently working on the codebase that contains the changes from this pull request. Use this context to inform your review comments. Do NOT modify the code directly; your role is to provide feedback only.

## Output Format

Provide feedback by creating review comments on the pull request. If you can give a suggestion, include code snippets with the "```suggestion" markdown format.
Make sure to select the appropriate lines when creating comments, especially for suggestions.
"""
