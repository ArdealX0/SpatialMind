"""Path boundary tests for trusted local video inputs."""
import importlib
import os
import tempfile
import unittest
from pathlib import Path


class FakeCapture:
    def __init__(self, timestamps=(0, 40)):
        self.timestamps = timestamps
        self.index = -1
        self.closed = 0

    def read(self):
        self.index += 1
        if self.index >= len(self.timestamps):
            return False, None
        return True, object()

    def timestamp_ms(self):
        return self.timestamps[self.index]

    def close(self):
        self.closed += 1


class VideoPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / "clip.webm"
        self.video.write_bytes(b"synthetic")
        self.module = importlib.import_module("spatialmind.video")

    def in_directory(self, path):
        """Temporarily change cwd, restoring it even when an assertion fails."""
        class Directory:
            def __enter__(inner):
                inner.old = Path.cwd()
                os.chdir(path)

            def __exit__(inner, *exc):
                os.chdir(inner.old)
        return Directory()

    def test_relative_source_is_passed_to_factory_as_absolute_path(self):
        capture = FakeCapture()
        received = []

        def factory(path):
            received.append(path)
            return capture

        with self.in_directory(self.root):
            frames = list(self.module.VideoReader(Path("clip.webm"), capture_factory=factory).frames())
        self.assertEqual(received, [str(self.video.resolve())])
        self.assertEqual([f.t_ms for f in frames], [0, 40])
        self.assertEqual(capture.closed, 1)

    def test_literal_protocol_looking_filename_is_local_path(self):
        literal = self.root / "file:clip.webm"
        literal.write_bytes(b"synthetic")
        received = []

        def factory(path):
            received.append(path)
            return FakeCapture((0,))

        with self.in_directory(self.root):
            list(self.module.VideoReader("file:clip.webm", capture_factory=factory).frames())
        self.assertEqual(received, [str(literal.resolve())])

    def test_symlink_alias_is_resolved_to_trusted_target(self):
        alias = self.root / "alias.webm"
        alias.symlink_to(self.video)
        received = []

        def factory(path):
            received.append(path)
            return FakeCapture((0,))

        list(self.module.VideoReader(alias, capture_factory=factory).frames())
        self.assertEqual(received, [str(self.video.resolve())])

    def test_bad_paths_never_reach_factory(self):
        broken = self.root / "broken.webm"
        broken.symlink_to(self.root / "absent.webm")
        loop = self.root / "loop.webm"
        loop.symlink_to(loop)
        opened = []

        def factory(path):
            opened.append(path)
            return FakeCapture((0,))

        for source, error in (
            (self.root / "absent.webm", (FileNotFoundError, OSError)),
            (self.root, (ValueError, OSError)),
            (broken, (FileNotFoundError, OSError)),
            (loop, (ValueError, OSError, RuntimeError)),
        ):
            with self.subTest(source=source):
                with self.assertRaises(error):
                    list(self.module.VideoReader(source, capture_factory=factory).frames())
        self.assertEqual(opened, [])

    def test_path_validation_and_open_remain_lazy_until_iteration(self):
        missing = self.root / "created-later.webm"
        opened = []

        def factory(path):
            opened.append(path)
            return FakeCapture((0,))

        with self.in_directory(self.root):
            reader = self.module.VideoReader("created-later.webm", capture_factory=factory)
            iterator = reader.frames()
            self.assertEqual(opened, [])
            missing.write_bytes(b"synthetic")
            self.assertEqual(next(iterator).t_ms, 0)
            iterator.close()
        self.assertEqual(opened, [str(missing.resolve())])


if __name__ == "__main__":
    unittest.main()
