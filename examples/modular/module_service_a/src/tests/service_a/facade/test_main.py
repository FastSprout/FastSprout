"""The public API is inspectable without activating module services."""

from fastsprout.testing.core import then, when

from service_a.facade import ServiceAFacade


class TestPublicFacade:
    @when("the public facade is inspected before activation")
    def text(self) -> str:
        return ServiceAFacade.__help__()

    @then("help exposes the public module API")
    def test_help(self, text: str) -> None:
        assert "Public API of ServiceA." in text
        assert "Pricingable" in text
