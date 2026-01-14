## Grammar

Grammatical issues or spelling mistakes should be introduced in the codebase. We only want to add them to lines that were added entirely or modified heavily. In case of modified lines, only introduce grammatical issues in the part of the line that was modified.

**Error Examples:**

- Spelling mistake in a function/variable name (only in new functions that are added in the PR)
- Spelling mistake in a file name (only for new files. Rename the file to include the spelling mistake and update its imports in the other files accordingly)
- Sometimes words are duplicated in a sentence and humans tend to miss this. Add this sort of mistake in added lines like function comments or documentation text
- For longer texts or sentences that were added, modify them to be grammatically incorrect
- For new functions, variables, etc. you can modify some occurrences of the capital letter I (i) with lower case letter l (L) or vice versa. Just make sure that you also update all occurrences of this function/variable so the code still works.