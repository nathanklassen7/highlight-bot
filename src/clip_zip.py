"""Stream clips as one zip file, without a temporary file or keeping it in memory."""

import os
import zipfile

CHUNK_SIZE = 256 * 1024

# Sizes of the parts of a zip file around the clips and their names.
LOCAL_HEADER, DATA_DESCRIPTOR, DIRECTORY_ENTRY, END_RECORD = 30, 16, 46, 22
ZIP64_OFFSET, ZIP64_END_RECORDS = 12, 76


def open_clips(clips, folder):
    """Open every clip before anything is sent, as a list of (ZipInfo, file).

    An open file keeps its contents when the clip is deleted or trimmed, so the
    zip stays complete and its size is known. Clips already gone are left out.
    """
    files = []
    names = set()
    try:
        for clip in clips:
            try:
                file = open(os.path.join(folder, clip["filename"]), "rb")
            except FileNotFoundError:
                continue
            base = name = clip["created_at"].strftime("%Y-%m-%d_%H-%M-%S")
            copy = 1
            while name in names:  # the Pi's clock can jump back
                copy += 1
                name = f"{base}_{copy}"
            names.add(name)
            # Zip files can't hold dates before 1980.
            date = max(clip["created_at"].timetuple()[:6], (1980, 1, 1, 0, 0, 0))
            info = zipfile.ZipInfo(f"{name}.mp4", date)
            info.file_size = os.fstat(file.fileno()).st_size
            files.append((info, file))
    except Exception:
        close_clips(files)
        raise
    return files


def close_clips(files):
    for _, file in files:
        file.close()


def zip_size(files):
    """Exact size of what stream_zip sends. Assumes that each clip is below 2 GB."""
    offset = directory = 0
    for info, _ in files:
        directory += DIRECTORY_ENTRY + len(info.filename)
        if offset > zipfile.ZIP64_LIMIT:
            directory += ZIP64_OFFSET
        offset += LOCAL_HEADER + len(info.filename) + info.file_size + DATA_DESCRIPTOR
    end = END_RECORD + (ZIP64_END_RECORDS if offset > zipfile.ZIP64_LIMIT else 0)
    return offset + directory + end


class _Output:
    """Collects what zipfile writes until it is sent."""

    def __init__(self):
        self._parts = []

    def write(self, data):
        self._parts.append(data)
        return len(data)

    def flush(self):
        pass

    def take(self):
        parts, self._parts = self._parts, []
        return parts


def stream_zip(files):
    output = _Output()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
        for info, file in files:
            size = info.file_size
            with archive.open(info, "w") as entry:
                while chunk := file.read(CHUNK_SIZE):
                    entry.write(chunk)
                    yield from output.take()
            if info.file_size != size:
                raise OSError(f"{info.filename} changed while it was being sent")
    yield from output.take()
