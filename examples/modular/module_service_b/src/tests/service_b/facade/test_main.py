"""The public API is inspectable without activating module services."""

from importlib.metadata import requires
from importlib.resources import files

from fastsprout.core import Decimal
from fastsprout.testing.core import then, when
from packaging.requirements import Requirement
from service_a.facade import MIN_QUANTITY, calculate_total

from service_b.facade import ServiceBFacade


class TestPublicFacade:
    @when("the public facade is inspected before activation")
    def text(self) -> str:
        return ServiceBFacade.__help__()

    @then("help exposes the public module API")
    def test_help(self, text: str) -> None:
        assert "Public API of ServiceB." in text
        assert "QuotePreparedEvent" in text
        assert "QuoteRejectionReason" in text


class TestProviderUtility:
    @when("the consumer calculates a total with explicit inputs")
    def total(self) -> Decimal:
        return calculate_total(
            quantity=MIN_QUANTITY, unit_price=Decimal("2.50"), maximum=5
        )

    @then("the public utility returns a total without module activation")
    def test_total(self, total: Decimal) -> None:
        assert total == Decimal("2.50")


def test_distribution_requires_the_base_provider() -> None:
    requirements = [
        Requirement(text)
        for text in requires("fastsprout-example-service-b") or ()
    ]
    [provider] = [
        requirement
        for requirement in requirements
        if requirement.name == "fastsprout-example-service-a"
    ]

    assert provider.specifier
    assert not provider.extras
    assert provider.marker is None
    assert provider.url is None
    assert files("service_b").joinpath("py.typed").is_file()
