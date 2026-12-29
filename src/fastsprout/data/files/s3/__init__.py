"""Optional S3 backend for DataF."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from aiobotocore import session
from aiobotocore.config import AioConfig
from anyio import CancelScope
from botocore.exceptions import BotoCoreError, ClientError

from fastsprout.core.exceptions import FastSproutRuntimeError

from ..consts import S3_PART_SIZE
from ..exceptions import DataFileNotFoundError
from ..implementation.operations import FileReader, relative_path
from ..protocols import FileReadable, FileStoreable, FileWritable, S3Backendable
from .copy import copy_object
from .settings import S3Settings

if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client
    from types_aiobotocore_s3.type_defs import CompletedPartTypeDef

__all__ = ["S3Files", "S3Settings", "open_s3_files"]


class S3Writer:
    """Buffer one part and commit the object when the context exits."""

    def __init__(self, client: "S3Client", bucket: str, key: str) -> None:
        self.client = client
        self.bucket = bucket
        self.key = key
        self.buffer: bytearray = bytearray()
        self.upload_id: str | None = None
        self.parts: list[CompletedPartTypeDef] = []
        self.closed = False

    async def write(self, data: bytes) -> int:
        if self.closed:
            raise FastSproutRuntimeError("The file is closed")
        view = memoryview(data)
        while view:
            count = S3_PART_SIZE - len(self.buffer)
            self.buffer.extend(view[:count])
            view = view[count:]
            if len(self.buffer) == S3_PART_SIZE:
                await self.send()
        return len(data)

    async def send(self) -> None:
        upload_id = self.upload_id
        if upload_id is None:
            upload = await self.client.create_multipart_upload(
                Bucket=self.bucket, Key=self.key
            )
            upload_id = self.upload_id = upload["UploadId"]
        number = len(self.parts) + 1
        part = await self.client.upload_part(
            Bucket=self.bucket,
            Key=self.key,
            UploadId=upload_id,
            PartNumber=number,
            Body=bytes(self.buffer),
        )
        self.parts.append({"PartNumber": number, "ETag": part["ETag"]})
        self.buffer.clear()

    async def finish(self) -> None:
        if self.upload_id is None:
            await self.client.put_object(
                Bucket=self.bucket, Key=self.key, Body=bytes(self.buffer)
            )
            return
        if self.buffer:
            await self.send()
        await self.client.complete_multipart_upload(
            Bucket=self.bucket,
            Key=self.key,
            UploadId=self.upload_id,
            MultipartUpload={"Parts": self.parts},
        )

    async def abort(self) -> None:
        if self.upload_id is not None:
            with CancelScope(shield=True), suppress(BotoCoreError, ClientError):
                await self.client.abort_multipart_upload(
                    Bucket=self.bucket, Key=self.key, UploadId=self.upload_id
                )


class S3Files:
    """Store files as objects in one configured bucket."""

    def __init__(self, client: "S3Client", bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    @asynccontextmanager
    async def reader(self, path: str) -> AsyncIterator[FileReadable]:
        try:
            result = await self.client.get_object(Bucket=self.bucket, Key=path)
        except self.client.exceptions.NoSuchKey as error:
            raise DataFileNotFoundError(path) from error
        body = result["Body"]

        async def read(size: int) -> bytes:
            return await body.read(None if size < 0 else size)

        try:
            yield FileReader(
                read, result.get("ContentLength"), result.get("ContentType")
            )
        finally:
            body.close()

    @asynccontextmanager
    async def writer(self, path: str) -> AsyncIterator[FileWritable]:
        writer = S3Writer(self.client, self.bucket, path)
        try:
            yield writer
            await writer.finish()
        except BaseException:
            await writer.abort()
            raise
        finally:
            writer.closed = True
            writer.buffer.clear()

    async def presign(
        self, key: str, method: Literal["GET", "PUT"], expires_in: int
    ) -> str:
        return await self.client.generate_presigned_url(
            "get_object" if method == "GET" else "put_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    @property
    def identity(self) -> str:
        return f"s3:{self.client.meta.endpoint_url}/{self.bucket}"

    async def claim(self, path: str, token: bytes) -> None:
        try:
            await self.client.put_object(
                Bucket=self.bucket, Key=path, Body=token, IfNoneMatch="*"
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {
                "PreconditionFailed",
                "ConditionalRequestConflict",
                "412",
                "409",
            }:
                raise FastSproutRuntimeError(
                    "A file transaction is already publishing"
                ) from error
            raise

    async def rmdir(self, path: str) -> None:
        await self.remove(f"{path}/")

    async def copy_from(
        self, storage: FileStoreable, source: str, target: str
    ) -> bool:
        if (
            not isinstance(storage, S3Files)
            or self.client.meta.endpoint_url != storage.client.meta.endpoint_url
        ):
            return False
        try:
            info = await storage.client.head_object(
                Bucket=storage.bucket, Key=source
            )
            await copy_object(
                self.client,
                self.bucket,
                target,
                {"Bucket": storage.bucket, "Key": source},
                info["ContentLength"],
                info["ETag"],
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {
                "404",
                "NoSuchKey",
                "NotFound",
            }:
                raise DataFileNotFoundError(source) from error
            if (
                error.response.get("Error", {}).get("Code") == "AccessDenied"
                and storage is not self
            ):
                return False
            raise
        return True

    async def is_file(self, path: str) -> bool:
        return await self.revision(path) is not None

    async def revision(self, path: str) -> str | None:
        try:
            response = await self.client.head_object(
                Bucket=self.bucket, Key=path
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {
                "404",
                "NotFound",
                "NoSuchKey",
            }:
                return None
            raise
        return response["ETag"]

    async def same_file(self, source: str, destination: str) -> bool:
        return source == destination

    async def is_dir(self, path: str) -> bool:
        if path == ".":
            return True
        result = await self.client.list_objects_v2(
            Bucket=self.bucket, Prefix=f"{path}/", MaxKeys=1
        )
        return bool(result.get("Contents"))

    async def mkdir(self, path: str) -> None:
        await self.client.put_object(
            Bucket=self.bucket, Key=f"{path}/", Body=b""
        )

    async def remove(self, path: str) -> None:
        await self.client.delete_object(Bucket=self.bucket, Key=path)

    async def entries(self, path: str) -> AsyncIterator[tuple[str, bool]]:
        prefix = "" if path == "." else f"{path}/"
        pages = self.client.get_paginator("list_objects_v2")
        async for page in pages.paginate(
            Bucket=self.bucket, Prefix=prefix, Delimiter="/"
        ):
            if prefix and not (
                page.get("CommonPrefixes") or page.get("Contents")
            ):
                raise DataFileNotFoundError(path)
            for group in page.get("CommonPrefixes", []):
                name = group.get("Prefix", "").removeprefix(prefix)
                yield relative_path(name.removesuffix("/")), True
            names = (
                item.get("Key", "").removeprefix(prefix)
                for item in page.get("Contents", [])
            )
            for name in filter(None, names):
                yield relative_path(name), False

    @asynccontextmanager
    async def tempdir(self, parent: str = ".") -> AsyncIterator[str]:
        name = f"tmp-{uuid4().hex}"
        path = (PurePosixPath(parent) / name).as_posix()
        await self.mkdir(path)
        try:
            yield name
        finally:
            with CancelScope(shield=True):
                pages = self.client.get_paginator("list_objects_v2")
                async for page in pages.paginate(
                    Bucket=self.bucket, Prefix=f"{path}/"
                ):
                    for entry in page.get("Contents", []):
                        if "Key" in entry:
                            await self.remove(entry["Key"])


@asynccontextmanager
async def open_s3_files(
    bucket: str, *, region: str | None = None, endpoint: str | None = None
) -> AsyncIterator[S3Backendable]:
    """Open one bucket client using the SDK's standard credential chain."""
    async with session.get_session().create_client(
        "s3",
        region_name=region,
        endpoint_url=endpoint,
        config=AioConfig(
            signature_version="s3v4", ignore_configured_endpoint_urls=True
        ),
    ) as client:
        yield S3Files(client, bucket)
