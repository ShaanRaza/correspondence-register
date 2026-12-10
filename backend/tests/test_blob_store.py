"""S3-compatible blob store: same contract as LocalBlobStore. Uses moto's mock S3."""

import boto3
import pytest
from moto import mock_aws

from app.pipeline.storage import S3BlobStore, original_key, sha256_hex


@pytest.fixture
def s3_bucket(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        boto3.client("s3", region_name="ap-south-1").create_bucket(
            Bucket="cr-test", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        yield "cr-test"


def test_put_then_get_round_trip(s3_bucket):
    store = S3BlobStore(bucket=s3_bucket, endpoint_url=None, region="ap-south-1")
    data = b"%PDF-1.4 test"
    key = original_key(sha256_hex(data))
    store.put(key, data)
    assert store.get(key) == data
    assert store.exists(key)


def test_immutable_put_refuses_overwrite(s3_bucket):
    store = S3BlobStore(bucket=s3_bucket, endpoint_url=None, region="ap-south-1")
    store.put("documents/aa/aa00", b"one")
    with pytest.raises(FileExistsError):
        store.put("documents/aa/aa00", b"two")
    assert store.get("documents/aa/aa00") == b"one"


def test_read_blob_follows_the_uri_scheme(s3_bucket, tmp_path):
    """Rows written under local storage must stay readable after the switch to S3,
    and the reverse. read_blob picks the reader from the stored URI."""
    from types import SimpleNamespace

    from app.pipeline.storage import read_blob

    settings = SimpleNamespace(s3_endpoint_url=None, s3_region="ap-south-1")
    store = S3BlobStore(bucket=s3_bucket, endpoint_url=None, region="ap-south-1")
    data = b"%PDF-1.4 scheme"
    key = original_key(sha256_hex(data))
    uri = store.put(key, data)
    assert uri == f"s3://{s3_bucket}/{key}"
    assert read_blob(settings, uri) == data

    local = tmp_path / "legacy.pdf"
    local.write_bytes(b"%PDF-1.4 legacy")
    assert read_blob(settings, f"file://{local}") == b"%PDF-1.4 legacy"
