"""Show the filename used by each published REST example."""


def on_page_markdown(
    markdown: str, *, page: object, config: object, files: object
) -> str:
    prefix = "<!-- example-source: examples/interfaces/rest/"
    for line in markdown.splitlines():
        if line.startswith(prefix) and line.endswith(".py -->"):
            name = line[len(prefix) : -len(" -->")].rsplit("/", 1)[-1]
            return markdown.replace(
                "## Source\n", f"## Source\n\n`{name}`\n", 1
            )
    return markdown
