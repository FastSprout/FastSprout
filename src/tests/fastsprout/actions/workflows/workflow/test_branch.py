from typing import assert_type

import pytest

from fastsprout.actions import Workflow, action
from fastsprout.core import BaseSchema
from fastsprout.core.exceptions import FastSproutError
from fastsprout.testing.core import given, then, when


class DecisionSchema(BaseSchema):
    approved: bool


class ApprovedSchema(BaseSchema):
    value: str


class RejectedSchema(BaseSchema):
    code: int


@action
async def decide(decision: DecisionSchema) -> ApprovedSchema | RejectedSchema:
    return (
        ApprovedSchema(value="paid")
        if decision.approved
        else RejectedSchema(code=409)
    )


@action
async def approve(result: ApprovedSchema) -> ApprovedSchema:
    return result


@action
async def reject(result: RejectedSchema) -> RejectedSchema:
    return result


class TestBranchExtension:
    @given("a workflow routing approved decisions")
    def approvals(
        self,
    ) -> Workflow[
        DecisionSchema, ApprovedSchema, ApprovedSchema | RejectedSchema
    ]:
        return Workflow(decide).branch(ApprovedSchema, approve)

    @when("the workflow is extended with a rejection branch")
    async def outcomes(
        self,
        approvals: Workflow[
            DecisionSchema, ApprovedSchema, ApprovedSchema | RejectedSchema
        ],
        accepted: bool,
    ) -> list[ApprovedSchema | RejectedSchema]:
        extended = approvals.branch(RejectedSchema, reject)
        return [
            item async for item in extended(DecisionSchema(approved=accepted))
        ]

    @pytest.mark.parametrize("accepted", [False, True])
    @then("both the original and added branches remain reachable")
    def test_extension(
        self, outcomes: list[ApprovedSchema | RejectedSchema], accepted: bool
    ) -> None:
        assert_type(outcomes, list[ApprovedSchema | RejectedSchema])
        assert outcomes == (
            [ApprovedSchema(value="paid")]
            if accepted
            else [RejectedSchema(code=409)]
        )

    @when("the original workflow is continued and nested")
    async def continued(
        self,
        approvals: Workflow[
            DecisionSchema, ApprovedSchema, ApprovedSchema | RejectedSchema
        ],
    ) -> tuple[list[ApprovedSchema], list[ApprovedSchema]]:
        nested = approvals.then(approve)
        assert_type(nested, Workflow[DecisionSchema, ApprovedSchema])
        payload = DecisionSchema(approved=True)
        return (
            [item async for item in approvals(payload)],
            [item async for item in Workflow(nested)(payload)],
        )

    @then("continuation preserves the original output contract")
    def test_continuation(
        self, continued: tuple[list[ApprovedSchema], list[ApprovedSchema]]
    ) -> None:
        original, nested = continued
        assert original == nested == [ApprovedSchema(value="paid")]

    @when("a rejected decision reaches the original workflow")
    async def unmatched(
        self,
        approvals: Workflow[
            DecisionSchema, ApprovedSchema, ApprovedSchema | RejectedSchema
        ],
    ) -> LookupError | None:
        try:
            async for _ in approvals(DecisionSchema(approved=False)):
                pass
        except LookupError as error:
            return error
        return None

    @then("the original workflow still rejects unmatched decisions")
    def test_unmatched(self, unmatched: LookupError | None) -> None:
        assert isinstance(unmatched, LookupError)
        assert isinstance(unmatched, FastSproutError)
        assert str(unmatched) == "No workflow branch for RejectedSchema"
