def remove_windows_linebreaks(text: str) -> str:
    """Remove Windows-style line breaks from the text."""
    return text.replace("\r\n", "\n")
