"""Offline tests for dependency pins and safe source upgrades."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, PROJECT / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


updater = load('update_combine')
requirements = load('root_requirement')


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.upstream = self.base / 'upstream'
        self.upstream.mkdir()
        updater.git(self.upstream, 'init', '-q')
        updater.git(self.upstream, 'config', 'user.name', 'Test')
        updater.git(self.upstream, 'config', 'user.email', 'test@example.com')
        (self.upstream / 'src').mkdir()
        (self.upstream / 'src/code.cc').write_text('old\n')
        (self.upstream / 'CMakeLists.txt').write_text('upstream packaging\n')
        (self.upstream / 'data').mkdir()
        (self.upstream / 'data/model.txt').write_text('runtime data\n')
        (self.upstream / 'data/large.root').write_bytes(b'excluded')
        updater.git(self.upstream, 'add', '.')
        updater.git(self.upstream, 'commit', '-qm', 'base')
        updater.git(self.upstream, 'tag', 'v1.0.0')
        self.commit = updater.git(self.upstream, 'rev-parse', 'HEAD')
        self.project = self.base / 'project'
        self.vendor = self.project / 'vendor/CombinedLimit'
        self.vendor.mkdir(parents=True)
        updater.copy_sources(self.upstream, self.vendor)
        (self.vendor / 'CMakeLists.txt').write_text('wheel packaging\n')
        (self.vendor / 'UPSTREAM_COMMIT').write_text(f'tag: v1.0.0\ncommit: {self.commit}\nsource: {self.upstream}\n')
        (self.project / 'pyproject.toml').write_text('[project]\nversion = "1.0.0.post1"\n')
        (self.project / 'VENDORED.md').write_text(f'tag `v1.0.0`, commit\n`{self.commit}`.\n')

    def release(self, conflict=False):
        (self.upstream / 'src/code.cc').write_text('new\n')
        if conflict:
            (self.upstream / 'CMakeLists.txt').write_text('conflicting upstream packaging\n')
        updater.git(self.upstream, 'add', '.')
        updater.git(self.upstream, 'commit', '-qm', 'release')
        updater.git(self.upstream, 'tag', 'v1.1.0')

    def snapshot(self):
        return {str(p.relative_to(self.project)): p.read_bytes() for p in self.project.rglob('*') if p.is_file()}

    def test_upgrade_preserves_packaging_and_filters_data(self):
        self.release()
        updater.update(self.project, 'v1.1.0', str(self.upstream))
        self.assertEqual((self.vendor / 'CMakeLists.txt').read_text(), 'wheel packaging\n')
        self.assertEqual((self.vendor / 'src/code.cc').read_text(), 'new\n')
        self.assertFalse((self.vendor / 'data/large.root').exists())
        self.assertIn('version = "1.1.0"', (self.project / 'pyproject.toml').read_text())
        self.assertIn('tag: v1.1.0', (self.vendor / 'UPSTREAM_COMMIT').read_text())
        before = self.snapshot()
        updater.update(self.project, 'v1.1.0', str(self.upstream))
        self.assertEqual(before, self.snapshot())

    def test_conflict_leaves_project_untouched(self):
        self.release(conflict=True)
        before = self.snapshot()
        with self.assertRaises(subprocess.CalledProcessError):
            updater.update(self.project, 'v1.1.0', str(self.upstream))
        self.assertEqual(before, self.snapshot())

    def test_invalid_tag(self):
        with self.assertRaises(ValueError):
            updater.update(self.project, '--bad', str(self.upstream))

    def test_root_pin_consistency(self):
        path = self.project / 'pins.toml'
        path.write_text('"root==0.1a12"\n"root==0.1a13"')
        with self.assertRaises(RuntimeError):
            requirements.root_requirement(path)
        path.write_text('"root==0.1a13"\n"root==0.1a13"')
        self.assertEqual(requirements.root_requirement(path), 'root==0.1a13')


if __name__ == '__main__':
    unittest.main()
