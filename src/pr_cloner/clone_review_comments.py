import logging
import json

from github.PullRequest import PullRequest

from src.utils.timing import time_it


@time_it()
def clone_review_comments(dir: str, original_pull_request: PullRequest, cloned_pull_request: PullRequest):
    """
    Clones review comments from the original pull request to the cloned pull request.
    """
    logger = logging.getLogger(__name__)
    original_review_comments = original_pull_request.get_review_comments()
    logger.info(f"Cloning {original_review_comments.totalCount} review comments to cloned PR #{cloned_pull_request.html_url}")
    cloned_pull_request.update()
    for comment in original_review_comments:
        logger.debug(f"Cloning comment '{comment.html_url}'")
        body = comment.body
        commit = cloned_pull_request.head.sha
        path = comment.path
        try:
            if comment.subject_type == "file":
                cloned_pull_request.create_review_comment(
                    body=body,
                    commit=commit,
                    path=path,
                    subject_type="file",
                )
            else:
                if comment.start_line:
                    cloned_pull_request.create_review_comment(
                        body=body,
                        commit=commit,
                        path=path,
                        start_line=comment.start_line,
                        start_side=comment.start_side,
                        line=comment.line,
                        side=comment.side,
                    )
                else:
                    cloned_pull_request.create_review_comment(
                        body=body,
                        commit=commit,
                        path=path,
                        line=comment.line,
                        side=comment.side,
                    )
        except Exception as e:
            logger.error(f"Failed to clone comment '{comment.html_url}': {e}")
            try:
                cloned_pull_request.create_issue_comment(
                    body=f"### Failed to clone comment\n\n```json\n{json.dumps(comment.raw_data, indent=2)}\n```\n\nError: ```\n{e}\n```"
                )
            except Exception as ie:
                logger.critical(f"Backup comment creation also failed for '{comment}': {ie}")
