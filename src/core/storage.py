# ---------------------------------------------------------------------------
# Seeing what a file store holds, the same way whichever backend config.settings put behind it.
# ---------------------------------------------------------------------------
import posixpath


def walk(storage, path=""):
    try:
        dirs, files = storage.listdir(path)
    except FileNotFoundError:
        return
    for name in files:
        yield posixpath.join(path, name)
    for name in dirs:
        yield from walk(storage, posixpath.join(path, name))


# FileSystemStorage.delete removes an empty folder as readily as a file; an object store has none.
def prune_dirs(storage, path=""):
    try:
        dirs, files = storage.listdir(path)
    except FileNotFoundError:
        return True
    empty = not files
    for name in dirs:
        sub = posixpath.join(path, name)
        if prune_dirs(storage, sub):
            try:
                storage.delete(sub)
                continue
            except OSError:
                pass      # something was written into it meanwhile
        empty = False
    return empty
