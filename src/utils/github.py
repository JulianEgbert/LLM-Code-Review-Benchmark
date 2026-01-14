import re
from github.PullRequestComment import PullRequestComment
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.types.benchmark_expected_datatypes import ExpectedReviewComment
    from src.types.benchmark_input_datatypes import BenchmarkInputReviewComment

SUGGESTION_PATTERN = r"```suggestion\n(.*?)\n?```"


def validate_pr_url(url: str) -> tuple[str, str, int, str | None]:
    """
    Validates and parses a GitHub PR URL.
    Supports both github.com and enterprise GitHub instances.
    Returns (owner, repo, pr_number, commit_id)
    """
    # We do not enforce the domain to allow enterprise GitHub URLs
    pattern = r"https://(?:[a-zA-Z0-9.-]+)/([^/]+)/([^/]+)/pull/(\d+)(?:/files/([a-f0-9]{40}))?"
    match = re.match(pattern, url)

    if not match:
        raise ValueError("Invalid GitHub PR URL format.")

    owner, repo, pr_number, commit_id = match.groups()
    return owner, repo, int(pr_number), commit_id


def extract_categories_from_body(body: str) -> list[str]:
    """
    Categories are encoded as a comma-separated list in the beginning
    of a comment body as a level 3 heading, e.g.,
    ### Bug, Spelling
    """
    category_pattern = r"^###\s*(.+)$"
    match = re.search(category_pattern, body, re.MULTILINE)
    if not match:
        return []
    categories_line = match.group(1)
    categories = [category.strip() for category in categories_line.split(",")]
    return categories


def extract_suggestion_from_body(body: str) -> str | None:
    """
    Extracts a code suggestion from the comment body if present.
    Assumes suggestions are formatted in markdown code blocks.
    """
    match = re.search(SUGGESTION_PATTERN, body, re.DOTALL)
    if match:
        return match.group(1)
    return None


def remove_suggestion_from_body(body: str) -> str:
    """
    Removes the suggestion code block from the comment body.
    """
    removed = re.sub(SUGGESTION_PATTERN, "", body, flags=re.DOTALL)
    return removed.strip()


def add_line_numbers_to_diff(diff: str) -> str:
    """
    Adds line numbers to a unified diff string for better readability.
    """
    lines = diff.splitlines()
    numbered_lines = []
    old_line_num = 0
    new_line_num = 0

    for line in lines:
        if line.startswith("@@"):
            # Extract line numbers from the hunk header
            match = re.match(r"@@ -(\d+),?\d* \+(\d+),?\d* @@", line)
            if match:
                old_line_num = int(match.group(1))
                new_line_num = int(match.group(2))
            numbered_lines.append(line)
        elif line.startswith("-"):
            numbered_lines.append(f"[{old_line_num}] {line}")
            old_line_num += 1
        elif line.startswith("+"):
            numbered_lines.append(f"[{new_line_num}] {line}")
            new_line_num += 1
        else:
            numbered_lines.append(f"[{new_line_num}] {line}")
            old_line_num += 1
            new_line_num += 1

    return "\n".join(numbered_lines)


def _comment_to_prompt(path: str, start_line: int | None, line: int | None, body: str, diff_hunk: str | None) -> str:
    """
    Converts comment details into a formatted prompt string.
    Includes path, line numbers, body, and diff hunk with added line numbers.
    """
    return f"""Original Path: `{path}`
Original Start Line: `{start_line or line}`
Original Line: `{line}`

Original comment body:
{body}

---

Original Diff Hunk:
```diff
{add_line_numbers_to_diff(diff_hunk) if diff_hunk else ""}
```
"""


def pull_request_comment_to_prompt(comment: PullRequestComment) -> str:
    """
    Converts a PullRequestComment into a formatted prompt string.
    Includes path, line numbers, body, and diff hunk with added line numbers.
    """
    return _comment_to_prompt(
        path=comment.path,
        start_line=comment.start_line,
        line=comment.line,
        body=comment.body or "",
        diff_hunk=comment.diff_hunk,
    )


def expected_review_comment_to_prompt(comment: "ExpectedReviewComment") -> str:
    """
    Converts an ExpectedReviewComment into a formatted prompt string.
    Includes path, line numbers, body, and diff hunk with added line numbers.
    """
    return _comment_to_prompt(
        path=comment.path,
        start_line=comment.start_line,
        line=comment.line,
        body=comment.body,
        diff_hunk=comment.diff_hunk,
    )


def benchmark_input_review_comment_to_prompt(comment: "BenchmarkInputReviewComment") -> str:
    """
    Converts a BenchmarkInputReviewComment into a formatted prompt string.
    Includes path, line numbers, body, and diff hunk with added line numbers.
    """
    return _comment_to_prompt(
        path=comment.path or "",
        start_line=comment.start_line,
        line=comment.line,
        body=comment.body or "",
        diff_hunk=comment.diff_hunk,
    )
