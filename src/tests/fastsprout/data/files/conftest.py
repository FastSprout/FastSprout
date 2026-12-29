"""S3 clients with real SDK exception classes and no network traffic."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from aiobotocore.session import get_session


@pytest.fixture
async def sdk() -> AsyncIterator[AsyncMock]:
    async with get_session().create_client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    ) as client:
        fake = AsyncMock()
        fake.meta = client.meta
        fake.exceptions = client.exceptions
        fake.head_object.return_value = {"ContentLength": 9, "ETag": "tag"}
        fake.create_multipart_upload.return_value = {"UploadId": "upload"}
        fake.upload_part_copy.return_value = {
            "CopyPartResult": {"ETag": "part"}
        }
        fake.upload_part.return_value = {"ETag": "etag"}
        yield fake
