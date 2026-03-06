import os


def _int_env(name, default):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# machine state: switch URL between dev and prod
class Context:
    def __init__(self, host, port):
        self.host = host
        self.port = port

    def url(self):
        return f"ws://{self.host}:{self.port}"

    @staticmethod
    def dev():
        return Context(
            os.environ.get("WS_DEV_HOST", "127.0.0.1"),
            _int_env("WS_DEV_PORT", 8080),
        )

    @staticmethod
    def prod():
        return Context(
            os.environ.get("WS_PROD_HOST", "192.168.10.103"),
            _int_env("WS_PROD_PORT", 9000),
        )
