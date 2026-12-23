from typing import Annotated

from fastapi.responses import Response
from pydantic import Field

type DataOrResponse = Response | dict[str, int]
type GenericResult[T] = Response | list[T] | None
type NestedResult[T] = GenericResult[T]
type PairResult[A, B] = Response | dict[A, list[B]]
type ReversedResult[A, B] = PairResult[B, A]
type WrappedResult = GenericResult[int]
type Tree = int | list[Tree]
type DescribedResult = Annotated[
    Response | dict[str, int], Field(description="Result")
]
