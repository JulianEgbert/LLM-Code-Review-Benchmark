from pathlib import Path

from pydantic import BaseModel, Field
from github.Consts import DEFAULT_BASE_URL


class PRClonerConfig(BaseModel):
    created_repository_private: bool = True
    commit_author_name: str = "PR Cloner"
    commit_author_email: str = "pr.cloner@example.com"
    main_branch_name: str = "main"
    pr_branch_name: str = "pr"
    repository_name_template: str = Field(
        default="{owner}-{repo}-pr-{pr_number}",
        description="Template for naming the cloned repository. Use {owner}, {repo}, and {pr_number} as placeholders.",
    )
    allow_unmerged_pr: bool = True
    skip_if_target_repository_exists: bool = True
    clone_directory: Path | None = Field(
        default=None,
        description="Directory to clone the PR into. If None, a temporary directory will be used.",
    )
    original_org_token: str | None = Field(
        default=None,
        description="GitHub token for the original organization, if different from the target organization. This is required if the original repository is private.",
    )
    original_api_base_url: str = Field(
        default=DEFAULT_BASE_URL,
        description="API base URL for the original organization, if different from Github.com",
    )
    target_api_base_url: str = Field(
        default=DEFAULT_BASE_URL,
        description="API base URL for the target organization, if different from Github.com",
    )
