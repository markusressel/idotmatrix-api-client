import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Dict

from watchdog.events import FileSystemEventHandler, EVENT_TYPE_MODIFIED, EVENT_TYPE_MOVED, EVENT_TYPE_CREATED, \
    EVENT_TYPE_DELETED, FileSystemEvent


class ImageFileEventHandler(FileSystemEventHandler):

    def __init__(
        self,
        file_filter: re.Pattern | None,
        on_created: Callable[[Path], None] = None,
        on_modified: Callable[[Path], None] = None,
        on_moved: Callable[[Path, Path], None] = None,
        on_deleted: Callable[[Path], None] = None,
    ):
        super().__init__()
        self._file_filter = file_filter
        self._on_created_callback = on_created if on_created else lambda _: None
        self._on_modified_callback = on_modified if on_modified else lambda _: None
        self._on_moved_callback = on_moved if on_moved else lambda _, __: None
        self._on_deleted_callback = on_deleted if on_deleted else lambda _: None

    def on_any_event(self, event: FileSystemEvent):
        if not self._event_matches_filter(event):
            return

        _actions: Dict[str, Callable[[FileSystemEvent], None]] = {
            EVENT_TYPE_CREATED: self.created,
            EVENT_TYPE_MODIFIED: self.modified,
            EVENT_TYPE_MOVED: self.moved,
            EVENT_TYPE_DELETED: self.deleted,
        }
        _actions.get(event.event_type, lambda x: None)(event)

    def created(self, event: FileSystemEvent):
        self._on_created_callback(Path(event.src_path))

    def modified(self, event: FileSystemEvent):
        self._on_modified_callback(Path(event.src_path))

    def moved(self, event: FileSystemEvent):
        self._on_moved_callback(Path(event.src_path), Path(event.dest_path))

    def deleted(self, event: FileSystemEvent):
        self._on_deleted_callback(Path(event.src_path))

    def _event_matches_filter(self, event: FileSystemEvent) -> bool:
        if event.is_directory:
            return False
        if self._file_filter is None:
            return True
        # a moved event matters when either name matches: a file renamed away is gone, one renamed to it is new
        # (dest_path is only set for moved events)
        paths = [event.src_path, event.dest_path] if event.event_type == EVENT_TYPE_MOVED else [event.src_path]
        return any(self._file_filter.match(str(path)) for path in paths)


MOUNTINFO_PATH = "/proc/self/mountinfo"

# file systems whose files can be changed by other machines: inotify only reports the changes made through this
# machine's kernel, so it misses those (FUSE file systems are matched by their "fuse." prefix as well)
NETWORK_FILE_SYSTEMS = frozenset({
    "nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "virtiofs", "ceph", "glusterfs", "afs", "ncpfs", "coda", "lustre",
    "gpfs", "fuse", "sshfs",
})


def inotify_misses_changes(fs_type: str) -> bool:
    """
    Whether inotify misses changes on a file system of this type: network and FUSE file systems, whose files can be
    changed elsewhere (another machine, the FUSE process) without this kernel noticing.

    Args:
        fs_type (str): The file system type as /proc/self/mountinfo writes it, e.g. "nfs4" or "fuse.sshfs".
    """
    return fs_type in NETWORK_FILE_SYSTEMS or fs_type.startswith("fuse.")


def _read_mountinfo() -> str | None:
    try:
        with open(MOUNTINFO_PATH, encoding="utf-8", errors="surrogateescape") as file:
            return file.read()
    except OSError:
        # not Linux, or /proc is not mounted
        return None


def _unescape_mountinfo(field: str) -> str:
    # the kernel writes space, tab, newline and backslash in paths as octal escapes, f.e. "\040" for a space
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), field)


def file_system_type(path: os.PathLike | str, mountinfo: str | None = None) -> str | None:
    """
    The type of the file system a path is on, from the mount table of /proc/self/mountinfo (Linux only).

    Symlinks in the path are resolved first. The mount point that holds the path and is the longest wins; of several
    mounts on the same mount point, the last one, which hides the others.

    Args:
        path (os.PathLike | str): The file or folder, which does not have to exist.
        mountinfo (str | None): The content of the mount table; read from /proc/self/mountinfo when None.
    Returns:
        The file system type, e.g. "ext4", "nfs4" or "fuse.sshfs", or None when it cannot be found out.
    """
    if mountinfo is None:
        mountinfo = _read_mountinfo()
        if mountinfo is None:
            return None

    resolved = str(Path(path).resolve())
    best_mount_point = None
    best_type = None
    for line in mountinfo.splitlines():
        fields = line.split(" ")
        # "id parent major:minor root mount_point options [optional fields...] - type source super_options"
        try:
            separator = fields.index("-", 6)
            mount_point = _unescape_mountinfo(fields[4])
            fs_type = fields[separator + 1]
        except (ValueError, IndexError):
            continue
        if mount_point != "/" and resolved != mount_point and not resolved.startswith(mount_point + "/"):
            continue
        if best_mount_point is None or len(mount_point) >= len(best_mount_point):
            best_mount_point = mount_point
            best_type = fs_type
    return best_type
