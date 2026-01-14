import os
from src.pr_cloner.benchmark_pr_cloner import BenchmarkPRClonerConfig, ReviewToolFile
from src.benchmark_runner import BenchmarkRunnerConfig

from dotenv import load_dotenv

load_dotenv()


QODO_MERGE_WORKFLOW_CONFIG = ReviewToolFile(
    path=".github/workflows/pr_agent.yml",
    content="""on:
  pull_request:
    types: [opened, reopened, ready_for_review]
  issue_comment:
jobs:
  pr_agent_job:
    if: ${{ github.event.sender.type != 'Bot' }}
    runs-on: ubuntu-latest
    permissions:
      issues: write
      pull-requests: write
      contents: write
    name: Run pr agent on every pull request, respond to user comments
    steps:
      - name: PR Agent action step
        id: pragent
        uses: qodo-ai/pr-agent@main
        env:
          OPENAI_KEY: ${{ secrets.OPENAI_KEY }}
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          github_action_config.auto_review: "false"
          github_action_config.auto_describe: "false"
          github_action_config.auto_improve: "true"
          github_action_config.pr_actions: '["opened"]'
          
""",
)

QODO_MERGE_CONFIG_FILE = ReviewToolFile(
    path=".pr_agent.toml",
    content="""[pr_code_suggestions]
commitable_code_suggestions = true
""",
)


QODO_MERGE_PR_CLONER_CONFIG = BenchmarkPRClonerConfig(
    additional_review_tool_files=[QODO_MERGE_WORKFLOW_CONFIG, QODO_MERGE_CONFIG_FILE], num_pr_branches=9
)


QODO_MERGE_CONFIG = BenchmarkRunnerConfig(
    origin_organization_name=os.getenv("BENCHMARK_DATASET_ORGANIZATION"),
    target_organization_name="LLM-Code-Review-Benchmark-QodoMerge",
    pr_cloner_config=QODO_MERGE_PR_CLONER_CONFIG,
)
