## Refactoring

Identify parts of the code that was entirely added within the PR. We now want to identify code that already follows good practices that could potentially be the part of a refactoring that happened during the PR lifetime. We now want to reverse refactor this code to make it less readable or maintainable.

**Examples:**

- If a long function was split into smaller, more manageable functions, put them back together into one large function.
- If there is a simple conditional statement, it should be made more complex.
- If some part of the logic was outsourced to a different file or maybe even a different class, bring it back into the original file or class.