## Forgotten Updates

When existing code gets updated it is important to update all occurrences of the updated code in all files. This is also important if a function or class is removed. We want to find instances where a function, variable, or class was modified. Then we look at each part of the change that was related to this change. For some of these changes, we revert them to their previous state.

**Violation Examples:**

- A function was modified to include an additional parameter. Find where this function is used and for some of these cases where the function was called prior to the change, revert the code to the state it was in before to introduce an error.
- A variable was renamed in one part of the codebase. All files that import this variable should be changed accordingly. Select a few of these occurrences and revert the renaming in that file.
- All files from a folder should be deleted but. Pick a file that was deleted and restore it in its original state prior to the deletion.
- The order of arguments has changed for a function. From the updated function calls, revert find some and restore the original order of arguments.