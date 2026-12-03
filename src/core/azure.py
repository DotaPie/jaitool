# ---------------------------------------------------------------------------
# django-storages' Azure backend, with listdir brought back to Django's contract.
# Upstream lists recursively with location still on the front, and ignores location at the root.
# The media store would then list the backups as media files.
# ---------------------------------------------------------------------------
from storages.backends.azure_storage import AzureStorage as _AzureStorage
from storages.utils import safe_join


class AzureStorage(_AzureStorage):
    def listdir(self, path=""):
        prefix = safe_join(self.location, path)
        if prefix and not prefix.endswith("/"):
            prefix += "/"
        dirs, files = [], []
        for item in self.client.walk_blobs(name_starts_with=prefix or None, delimiter="/"):
            rel = item.name[len(prefix):]
            if rel.endswith("/"):
                dirs.append(rel[:-1])
            elif rel:
                files.append(rel)
        return dirs, files
