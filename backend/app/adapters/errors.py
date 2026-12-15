class ProviderError(RuntimeError):
    def __init__(self, provider: str, code: str, retryable: bool, message: str) -> None:
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.code = code
        self.retryable = retryable


def to_provider_error(provider: str, cause: object) -> ProviderError:
    if isinstance(cause, dict):
        if "status" in cause:
            status = int(cause["status"])
            return ProviderError(
                provider,
                str(status),
                status == 429 or status >= 500,
                str(cause.get("message", status)),
            )
        if "code" in cause:
            return ProviderError(
                provider,
                str(cause["code"]),
                False,
                str(cause.get("message", cause["code"])),
            )
    return ProviderError(provider, "unknown", False, str(cause))
