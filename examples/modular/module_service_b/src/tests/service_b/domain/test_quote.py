"""Budget and policy limits are independent business boundaries."""

from fastsprout.core import Decimal
from fastsprout.testing.core import pytest

from service_b.domain.quote import (
    QuoteRejected,
    QuoteRejectionReason,
    validate_budget,
)


class TestQuotePolicy:
    @pytest.mark.parametrize(
        ("total", "budget", "limit", "message", "reason"),
        [
            ("10", "0", "100", "positive", QuoteRejectionReason.INVALID_BUDGET),
            ("10", "9", "100", "budget", QuoteRejectionReason.BUDGET_EXCEEDED),
            (
                "10",
                "100",
                "9",
                "module limit",
                QuoteRejectionReason.MODULE_LIMIT_EXCEEDED,
            ),
        ],
    )
    def test_rejection(
        self,
        total: str,
        budget: str,
        limit: str,
        message: str,
        reason: QuoteRejectionReason,
    ) -> None:
        # given
        values = (Decimal(total), Decimal(budget), Decimal(limit))

        # when
        with pytest.raises(QuoteRejected) as caught:
            validate_budget(*values)

        # then
        assert message in str(caught.value)
        assert caught.value.reason is reason

    def test_exact_limit_is_accepted(self) -> None:
        # given
        total = Decimal("10.00")

        # when
        result = validate_budget(total, budget=total, limit=total)

        # then
        assert result is None
