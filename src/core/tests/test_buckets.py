# ---------------------------------------------------------------------------
# The S3 and Azure stores: every backup test again, plus what only a bucket does.
# They run against moto (S3) and Azurite (Azure), named by STORAGE_TEST_S3_ENDPOINT_URL and STORAGE_TEST_AZURE_CONNECTION_STRING.
# Without those variables they are skipped; CI sets both.
# The stores come from config.settings, from the same variables a deployment sets, and share one bucket.
# Security: each test makes its own bucket under a random name and removes it after, so no other bucket is touched.
# ---------------------------------------------------------------------------
import logging
import os
import urllib.error
import urllib.request
import uuid
from datetime import timedelta
from unittest import mock, skipUnless

import boto3
from azure.storage.blob import BlobServiceClient
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import ApiToken
from config import settings as config_settings
from core import backups, cleanup, media, storage
from core.models import SystemSettings
from core.tests import test_backups
from inventory.models import Category

S3_ENDPOINT = os.environ.get("STORAGE_TEST_S3_ENDPOINT_URL", "")
AZURE_CONNECTION = os.environ.get("STORAGE_TEST_AZURE_CONNECTION_STRING", "")

S3_REGION = "us-east-1"
S3_KEY = "test"


def _fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            return resp.status, resp.read(), resp.headers["Content-Disposition"], resp.headers["Cache-Control"]
    except urllib.error.HTTPError as exc:
        return exc.code, b"", None, None


def _stores(env):
    with mock.patch.dict(os.environ, env):
        return {**settings.STORAGES,
                "default": config_settings._store("media", "MEDIA"),
                "backups": config_settings._store("backups", "BACKUP")}


def _drop_bucket(client, bucket):
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            client.delete_object(Bucket=bucket, Key=obj["Key"])
    client.delete_bucket(Bucket=bucket)


class S3:
    def _settings(self):
        self.bucket = "jaitool-test-" + uuid.uuid4().hex[:12]
        client = boto3.client("s3", endpoint_url=S3_ENDPOINT, region_name=S3_REGION,
                              aws_access_key_id=S3_KEY, aws_secret_access_key=S3_KEY)
        client.create_bucket(Bucket=self.bucket)
        self.addCleanup(_drop_bucket, client, self.bucket)
        env = {}
        for var in ("MEDIA", "BACKUP"):
            env |= {f"{var}_STORAGE_BACKEND": "s3", f"{var}_S3_ENDPOINT_URL": S3_ENDPOINT,
                    f"{var}_S3_BUCKET": self.bucket, f"{var}_S3_REGION": S3_REGION,
                    f"{var}_S3_ACCESS_KEY": S3_KEY, f"{var}_S3_SECRET_KEY": S3_KEY}
        return {"STORAGES": _stores(env), "MEDIA_STORAGE_BACKEND": "s3"}

    def _check_stores(self):
        for alias in ("default", "backups"):
            if storages[alias].bucket_name != self.bucket:
                self.fail("The %s store is not the test bucket: %s" % (alias, storages[alias].bucket_name))


class Azure:
    def _settings(self):
        # The SDK logs every request at INFO, several lines each.
        logger = logging.getLogger("azure")
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.WARNING)

        self.bucket = "jaitool-test-" + uuid.uuid4().hex[:12]
        service = BlobServiceClient.from_connection_string(AZURE_CONNECTION)
        service.create_container(self.bucket)
        self.addCleanup(service.delete_container, self.bucket)
        env = {}
        for var in ("MEDIA", "BACKUP"):
            env |= {f"{var}_STORAGE_BACKEND": "azure", f"{var}_AZURE_CONNECTION_STRING": AZURE_CONNECTION,
                    f"{var}_AZURE_CONTAINER": self.bucket}
        return {"STORAGES": _stores(env), "MEDIA_STORAGE_BACKEND": "azure"}

    def _check_stores(self):
        for alias in ("default", "backups"):
            if storages[alias].azure_container != self.bucket:
                self.fail("The %s store is not the test container: %s" % (alias, storages[alias].azure_container))


class BucketChecks:
    # About the database alone, so once, in test_backups, is enough.
    test_an_older_backup_is_migrated_once_restored = None

    def test_the_media_store_never_sees_the_backups_beside_it(self):
        self._put("images/a.webp", b"one")
        self._put("files/manual.pdf", b"manual")
        made = backups.create(actor=self.admin)
        self.assertEqual(sorted(storage.walk(default_storage)), ["files/manual.pdf", "images/a.webp"])
        stored = self._stored()

        # Every media file counts as unused and old enough, so only the listing keeps the backups out of the sweep.
        with mock.patch.object(cleanup, "FILE_GRACE", timedelta(minutes=-1)):
            self.assertEqual(cleanup.sweep_files(), 2)
        self.assertEqual(self._media(), {})
        self.assertEqual(self._stored(), stored)

        backups.restore(backups.find(made.name))
        self.assertEqual(self._media(), {"images/a.webp": b"one", "files/manual.pdf": b"manual"})

    def test_a_picture_link_is_signed_and_shows_the_picture_inline(self):
        name = default_storage.save("images/návod.webp", ContentFile(b"picture"))
        with mock.patch("core.media.get_current_user", return_value=self.admin):
            url = media.url(name)
        self.client.force_login(self.admin)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(_fetch(resp["Location"]),
                         (200, b"picture", "inline; filename*=utf-8''n%C3%A1vod.webp", "private, max-age=3600"))

        # The bucket is private, so the 200 above came from the signature.
        self.assertEqual(_fetch(resp["Location"].split("?")[0])[0], 403)

    def test_a_download_link_names_the_file_as_it_was_uploaded(self):
        name = default_storage.save("files/manual.pdf", ContentFile(b"manual"))
        resp = media.serve_file(name, "Návod 1.pdf", attachment=True)
        self.assertEqual(_fetch(resp["Location"])[:3],
                         (200, b"manual", "attachment; filename*=utf-8''N%C3%A1vod%201.pdf"))

    def test_a_file_goes_in_and_out_through_the_api(self):
        SystemSettings.objects.update_or_create(pk=1, defaults={"api_enabled": True})
        headers = {"Authorization": "Bearer " + ApiToken(user=self.admin, name="Agent").issue()}
        path = f"/api/v1/categories/{Category.objects.create(name='Parts').pk}/files/"
        made = self.client.post(path, {"file": SimpleUploadedFile("manual.pdf", b"manual")}, headers=headers).json()
        resp = self.client.get(made["address"], headers=headers)
        self.assertEqual(_fetch(resp["Location"])[:3], (200, b"manual", 'attachment; filename="manual.pdf"'))
        self.assertEqual(self.client.delete(made["address"], headers=headers).status_code, 204)
        self.assertEqual(self._media(), {})

    def test_a_large_file_survives_a_backup_and_restore(self):
        # Over boto3's 8 MB threshold, so S3 takes it in parts, on the way in and on the way back.
        data = os.urandom(9 << 20)
        self._put("files/large.bin", data)
        made = backups.create(actor=self.admin)
        default_storage.delete("files/large.bin")
        backups.restore(backups.find(made.name))
        self.assertEqual(self._media(), {"files/large.bin": data})


@skipUnless(S3_ENDPOINT, "needs STORAGE_TEST_S3_ENDPOINT_URL, a moto server")
class S3Tests(S3, BucketChecks, test_backups.BackupTests):
    pass


@skipUnless(AZURE_CONNECTION, "needs STORAGE_TEST_AZURE_CONNECTION_STRING, an Azurite server")
class AzureTests(Azure, BucketChecks, test_backups.BackupTests):
    pass
