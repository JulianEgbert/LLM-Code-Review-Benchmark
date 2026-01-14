def suggestions_match(
    expected_suggestion: str,
    expected_start_line: int,
    actual_suggestion: str,
    actual_start_line: int,
) -> bool:
    """
    Check if the expected suggestion is fully contained within the actual suggestion,
    allowing for additional lines before or after the expected suggestion in the actual suggestion.
    """
    if expected_start_line is None or actual_start_line is None:
        return False

    if expected_start_line < actual_start_line:
        # If we expect a change before the actual suggestion, the suggestion is incomplete
        return False

    # Expected start line >= actual start line
    skip_actual_lines = expected_start_line - actual_start_line

    expected_lines = expected_suggestion.splitlines()
    actual_lines = actual_suggestion.splitlines()[skip_actual_lines:]

    if len(expected_lines) > len(actual_lines):
        return False

    for i in range(len(expected_lines)):
        if expected_lines[i] != actual_lines[i]:
            return False

    return True
