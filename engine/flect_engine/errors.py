"""Exception types shared across the engine."""


class ToolMissingError(RuntimeError):
    """A required external tool is not installed (environment missing).

    Subclass of RuntimeError so existing callers that catch RuntimeError keep
    working, but distinct enough for the CLI to return exit code 3 (environment
    missing) instead of 1 (conversion failure), per CLI_SPEC.md §2.2.
    """
