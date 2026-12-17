"""Analyze and summarize one document concurrently, then join the results.
The join action receives a typed ForkResult and returns a DocumentReport."""

import asyncio

from fastsprout.actions import ForkResult, Workflow, action
from fastsprout.core import BaseSchema


class DocumentSchema(BaseSchema):
    content: str


class AnalysisSchema(BaseSchema):
    words: int


class SummarySchema(BaseSchema):
    content: str


class DocumentReportSchema(BaseSchema):
    analysis: AnalysisSchema
    summary: SummarySchema


@action
async def load(document: DocumentSchema) -> DocumentSchema:
    return document


@action
async def analyze(document: DocumentSchema) -> AnalysisSchema:
    return AnalysisSchema(
        words=len(document.content.split()),
    )


@action
async def summarize(document: DocumentSchema) -> SummarySchema:
    return SummarySchema(
        content=document.content[:20],
    )


@action
async def build_report(
    results: ForkResult[AnalysisSchema, SummarySchema],
) -> DocumentReportSchema:
    return DocumentReportSchema(
        analysis=results.left,
        summary=results.right,
    )


workflow = (
    Workflow(load)
    .fork(
        analyze,
        summarize,
    )
    .join(build_report)
)


async def main() -> None:
    async for report in workflow(
        DocumentSchema(content="FastSprout makes backend development simple")
    ):
        print(report)


if __name__ == "__main__":
    asyncio.run(main())
