"""Server-side transfers within an S3 endpoint."""

from contextlib import suppress
from typing import TYPE_CHECKING

from anyio import CancelScope
from botocore.exceptions import BotoCoreError, ClientError

from fastsprout.core.exceptions import FastSproutRuntimeError

from ..consts import COPY_LIMIT, MAX_PARTS, S3_PART_SIZE

if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client
    from types_aiobotocore_s3.type_defs import (
        CompletedPartTypeDef,
        CopySourceTypeDef,
    )

__all__ = ["copy_object"]


async def copy_object(
    client: "S3Client",
    bucket: str,
    target: str,
    source: "CopySourceTypeDef",
    size: int,
    etag: str,
) -> None:
    if size <= COPY_LIMIT:
        await client.copy_object(
            Bucket=bucket,
            Key=target,
            CopySource=source,
            CopySourceIfMatch=etag,
        )
        return

    part_size = max(S3_PART_SIZE, (size + MAX_PARTS - 1) // MAX_PARTS)
    upload = await client.create_multipart_upload(Bucket=bucket, Key=target)
    upload_id = upload["UploadId"]
    parts: list[CompletedPartTypeDef] = []
    try:
        for number, start in enumerate(range(0, size, part_size), 1):
            end = min(start + part_size, size) - 1
            reply = await client.upload_part_copy(
                Bucket=bucket,
                Key=target,
                UploadId=upload_id,
                PartNumber=number,
                CopySource=source,
                CopySourceIfMatch=etag,
                CopySourceRange=f"bytes={start}-{end}",
            )
            part_tag = reply["CopyPartResult"].get("ETag")
            if not part_tag:
                raise FastSproutRuntimeError(
                    "S3 returned no ETag for a copied part"
                )
            parts.append({"PartNumber": number, "ETag": part_tag})
        await client.complete_multipart_upload(
            Bucket=bucket,
            Key=target,
            UploadId=upload_id,
            MultipartUpload={"Parts": parts},
        )
    except BaseException:
        with CancelScope(shield=True), suppress(BotoCoreError, ClientError):
            await client.abort_multipart_upload(
                Bucket=bucket, Key=target, UploadId=upload_id
            )
        raise
