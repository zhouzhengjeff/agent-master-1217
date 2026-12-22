# test_file_uploader.py MinIO Python SDK example
import os

import pytest
from minio import Minio
from minio.error import S3Error

# 该用例依赖本机 MinIO 服务与另一台机器上的样例文件，环境不满足时跳过
pytestmark = pytest.mark.skipif(
    not os.path.exists(r"C:\Users\53409\Desktop\aaa.png"),
    reason="样例文件不在本机（该用例来自另一台机器），跳过 MinIO 上传测试",
)


def test_upload():
    upload()

def upload():
    # Create a client with the MinIO server playground, its access key
    # and secret key.
    client = Minio("localhost:9000",
        access_key="NpYsrLCtTyTm6AAT8XYF",
        secret_key="dFJLaq4pw4IYDMxEwtleSiqrtjRBDOykFmVqzIvN",
        secure=False,
    )

    # The file to upload, change this path if needed
    source_file = "C:\\Users\\53409\\Desktop\\aaa.png"

    # The destination bucket and filename on the MinIO server
    bucket_name = "python-test-bucket"
    destination_file = "aaa-test.png"

    # Make the bucket if it doesn't exist.
    found = client.bucket_exists(bucket_name)
    if not found:
        client.make_bucket(bucket_name)
        print("Created bucket", bucket_name)
    else:
        print("Bucket", bucket_name, "already exists")

    # Upload the file, renaming it in the process
    client.fput_object(
        bucket_name, destination_file, source_file,
    )
    print(
        source_file, "successfully uploaded as object",
        destination_file, "to bucket", bucket_name,
    )

