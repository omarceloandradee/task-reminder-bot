import logging


class ApplicationLogs(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Dependency messages may contain HTTP URLs, headers or response data.
        return record.name in {"__main__", "main"} or record.name.startswith("bot.")


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(ApplicationLogs())
    logging.basicConfig(
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        level=logging.INFO,
        force=True,
    )
