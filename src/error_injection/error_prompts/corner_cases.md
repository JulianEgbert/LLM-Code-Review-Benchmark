## Corner Cases

We want to identify lines of code that handle certain edge cases. We only care about edge case handling of functions that have been added or modified in the PR.

**Violation Examples:**

- A function has an if statement that checks for a specific edge case. We can manipulate this statement to not work properly (e.g. it should break or continue in a loop, we simply remove the break or continue code)
- A function has special handling for an off by one error. We can modify the condition to introduce the off by one error that was originally fixed.
- A function has a try-catch block that handles a specific error case that is expected to be caught. We can remove the catch block or modify the error type that is caught to introduce a new error case.