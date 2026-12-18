import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from watchdog.events import FileCreatedEvent, FileDeletedEvent, FileModifiedEvent, FileMovedEvent, DirCreatedEvent

from tests import TestBase


class TestImageFileEventHandler(TestBase):

    def _handler(self, **callbacks):
        # importing here so a broken import shows up as a test failure, not a collection error
        from idotmatrix.util.file_watch import ImageFileEventHandler
        pattern = re.compile(r".*\.(png|gif)$")
        return ImageFileEventHandler(file_filter=pattern, **callbacks)

    def test_module_is_importable(self):
        import idotmatrix.util.file_watch  # noqa: F401

    def test_created_event_calls_callback(self):
        on_created = MagicMock()
        self._handler(on_created=on_created).on_any_event(FileCreatedEvent("/x/a.png"))
        on_created.assert_called_once_with(Path("/x/a.png"))

    def test_modified_event_calls_callback(self):
        on_modified = MagicMock()
        self._handler(on_modified=on_modified).on_any_event(FileModifiedEvent("/x/a.png"))
        on_modified.assert_called_once_with(Path("/x/a.png"))

    def test_deleted_event_calls_callback(self):
        on_deleted = MagicMock()
        self._handler(on_deleted=on_deleted).on_any_event(FileDeletedEvent("/x/a.png"))
        on_deleted.assert_called_once_with(Path("/x/a.png"))

    def test_moved_event_calls_callback(self):
        on_moved = MagicMock()
        self._handler(on_moved=on_moved).on_any_event(FileMovedEvent("/x/a.png", "/x/b.png"))
        on_moved.assert_called_once_with(Path("/x/a.png"), Path("/x/b.png"))

    def test_file_moved_to_a_non_matching_name_calls_callback(self):
        # GIVEN a handler for pictures
        on_moved = MagicMock()
        handler = self._handler(on_moved=on_moved)

        # WHEN a picture is renamed to a name that does not match
        handler.on_any_event(FileMovedEvent("/x/a.png", "/x/a.png.bak"))

        # THEN the callback learns that the picture is gone
        on_moved.assert_called_once_with(Path("/x/a.png"), Path("/x/a.png.bak"))

    def test_moving_a_non_matching_file_to_a_non_matching_name_is_ignored(self):
        # GIVEN a handler for pictures
        on_moved = MagicMock()
        handler = self._handler(on_moved=on_moved)

        # WHEN a file that is no picture is renamed to a name that is no picture either
        handler.on_any_event(FileMovedEvent("/x/a.txt", "/x/b.txt"))

        # THEN the callback is not called
        on_moved.assert_not_called()

    def test_non_matching_file_is_ignored(self):
        on_created = MagicMock()
        self._handler(on_created=on_created).on_any_event(FileCreatedEvent("/x/a.txt"))
        on_created.assert_not_called()

    def test_directories_are_ignored(self):
        on_created = MagicMock()
        self._handler(on_created=on_created).on_any_event(DirCreatedEvent("/x/dir.png"))
        on_created.assert_not_called()

    def test_missing_callbacks_are_noops(self):
        self._handler().on_any_event(FileCreatedEvent("/x/a.png"))


MOUNTINFO = (
    "22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw\n"
    "25 22 0:23 / /proc rw,nosuid,nodev,noexec,relatime shared:12 - proc proc rw\n"
    "40 22 0:35 / /mnt/nas rw,relatime shared:20 - nfs4 nas:/export rw,vers=4.2\n"
    "41 40 259:3 / /mnt/nas/local rw,relatime shared:21 - ext4 /dev/sdb1 rw\n"
    "42 22 0:36 / /mnt/my\\040photos rw,relatime shared:22 - fuse.sshfs me@host:/photos rw,user_id=1000\n"
    "43 22 0:37 / /mnt/shadowed rw,relatime shared:23 - ext4 /dev/sdc1 rw\n"
    "44 22 0:38 / /mnt/shadowed rw,relatime shared:24 - cifs //server/share rw\n"
)


class TestFileSystemType(TestBase):

    def _type(self, path, mountinfo=MOUNTINFO):
        from idotmatrix.util.file_watch import file_system_type
        return file_system_type(path, mountinfo=mountinfo)

    def test_root_file_system(self):
        # GIVEN a folder that is on no mount but the root
        # WHEN its file system type is looked up
        # THEN it is that of the root
        self.assertEqual("ext4", self._type("/srv/pictures"))

    def test_longest_mount_point_wins(self):
        # GIVEN a local file system mounted inside a network share
        # WHEN the types of folders in both are looked up
        # THEN each folder gets the type of the mount point closest to it
        self.assertEqual("nfs4", self._type("/mnt/nas/pictures"))
        self.assertEqual("ext4", self._type("/mnt/nas/local/pictures"))
        self.assertEqual("nfs4", self._type("/mnt/nas"))

    def test_a_name_that_only_starts_like_a_mount_point_is_not_in_it(self):
        self.assertEqual("ext4", self._type("/mnt/nasty"))

    def test_escaped_space_in_mount_point(self):
        # GIVEN a mount point with a space, which mountinfo writes as \040
        # WHEN the type of a folder in it is looked up
        # THEN the escaped name matches
        self.assertEqual("fuse.sshfs", self._type("/mnt/my photos/2024"))

    def test_the_last_mount_on_a_mount_point_wins(self):
        # GIVEN two file systems mounted on the same mount point
        # WHEN the type of a folder in it is looked up
        # THEN it is the one mounted last, which hides the other
        self.assertEqual("cifs", self._type("/mnt/shadowed/a"))

    def test_symlinks_are_resolved(self):
        # GIVEN a symlink to a folder on a network share
        with TemporaryDirectory() as tmp:
            target = Path(tmp, "share").resolve()
            target.mkdir()
            link = Path(tmp, "link")
            link.symlink_to(target)
            mountinfo = MOUNTINFO + f"50 22 0:40 / {target} rw - nfs server:/share rw\n"

            # WHEN the type of the symlink is looked up
            # THEN it is that of the folder it points to
            self.assertEqual("nfs", self._type(link, mountinfo))

    def test_unreadable_mountinfo_gives_none(self):
        # GIVEN a system without /proc/self/mountinfo
        with patch("idotmatrix.util.file_watch._read_mountinfo", return_value=None):
            from idotmatrix.util.file_watch import file_system_type
            # WHEN a type is looked up
            # THEN it is unknown
            self.assertIsNone(file_system_type("/srv/pictures"))

    def test_broken_lines_are_skipped(self):
        self.assertIsNone(self._type("/srv", "garbage\n\n1 2 3\n"))

    def test_real_mountinfo_is_read(self):
        from idotmatrix.util.file_watch import file_system_type
        if not Path("/proc/self/mountinfo").exists():
            self.skipTest("no /proc/self/mountinfo on this system")
        self.assertIsNotNone(file_system_type("/"))


class TestInotifyMissesChanges(TestBase):

    def test_network_and_fuse_file_systems(self):
        from idotmatrix.util.file_watch import inotify_misses_changes
        for fs_type in ("nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "fuse.sshfs", "fuse.rclone", "fuse", "virtiofs",
                        "ceph", "glusterfs", "afs"):
            with self.subTest(fs_type):
                self.assertTrue(inotify_misses_changes(fs_type))

    def test_local_file_systems(self):
        from idotmatrix.util.file_watch import inotify_misses_changes
        for fs_type in ("ext4", "btrfs", "xfs", "tmpfs", "vfat", "zfs", "overlay", "fuseblk"):
            with self.subTest(fs_type):
                self.assertFalse(inotify_misses_changes(fs_type))
