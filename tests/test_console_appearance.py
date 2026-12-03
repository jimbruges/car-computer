"""Persistence and packaging contracts for independent app themes and updates."""
import importlib.util
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/vehicle-console/python'))
from vehicle_console.appearance import THEMES
from vehicle_console.console import Console

spec = importlib.util.spec_from_file_location('update_vehicle_app', ROOT / 'scripts/update-vehicle-app.py')
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class AppearanceTests(unittest.TestCase):
    def test_theme_survives_restart_and_mounting_changes_without_losing_can_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            path.write_text(json.dumps({'can_enabled': True, 'axes': [1,2,3]}))
            console = Console(directory)
            try:
                self.assertEqual(console.snapshot()['appearance']['theme'], 'renault-lcd')
                for theme in THEMES:
                    console.action('appearance', {'theme': theme})
                    self.assertEqual(console.snapshot()['appearance']['theme'], theme)
                console.action('appearance', {'theme': 'renault-night'})
                console.action('axes', {'axes': [2,-1,3]})
            finally: console.close()
            reopened = Console(directory)
            try:
                self.assertEqual(reopened.snapshot()['appearance'], {'theme':'renault-night','saved':True})
                self.assertEqual(reopened.motion.axes, [2,-1,3])
                self.assertTrue(reopened.can_enabled)
            finally: reopened.close()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_invalid_theme_never_mutates_saved_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            console = Console(directory)
            try:
                for payload in [{'theme':'../../file'}, {'theme':'renault-lcd','command':'anything'}, {'theme':False}, {}]:
                    with self.assertRaises(ValueError):console.action('appearance', payload)
                self.assertFalse(console.config_path.exists())
            finally:console.close()

    def test_catalog_and_css_cover_each_server_theme(self):
        assets = ROOT / 'apps/vehicle-console/assets'
        catalog = (assets / 'themes.js').read_text()
        self.assertEqual(set(re.findall(r"id:'([^']+)'", catalog)), set(THEMES))
        css = (assets / 'style.css').read_text()
        for theme in THEMES - {'dark'}:
            self.assertIn(f'[data-theme="{theme}"]', css)
        for font in ['vehicle-lcd-matrix.ttf','vehicle-lcd-segments.ttf']:
            self.assertGreater((assets / 'fonts' / font).stat().st_size, 1000)


class UpdateTests(unittest.TestCase):
    def test_code_update_preserves_app_data_and_runtime_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app, source = root / 'imported', root / 'source'
            for folder in ['python','assets','data']:(app / folder).mkdir(parents=True)
            (app / 'app.yaml').write_text('name: UNO Q Vehicle Console\nports: []\n')
            (app / 'python/main.py').write_text('old app')
            (app / 'assets/old.css').write_text('old style')
            (app / 'data/settings.json').write_text('{"theme":"ice"}')
            (app / 'data/motion.sqlite').write_bytes(b'recording')
            for folder in ['python','assets/fonts']:(source / folder).mkdir(parents=True)
            (source / 'python/main.py').write_text('new app')
            (source / 'assets/fonts/font.ttf').write_bytes(b'font')
            updater.copy_app(app,source,root/'backup.tar.gz')
            self.assertEqual((app / 'python/main.py').read_text(),'new app')
            self.assertEqual((app / 'data/settings.json').read_text(),'{"theme":"ice"}')
            self.assertEqual((app / 'data/motion.sqlite').read_bytes(),b'recording')
            self.assertIn('ports: []', (app / 'app.yaml').read_text())
            with tarfile.open(root/'backup.tar.gz') as archive:
                self.assertEqual(archive.extractfile('python/main.py').read(),b'old app')
                self.assertFalse(any(name.startswith('data') for name in archive.getnames()))
            (app / 'sketch').mkdir()
            with self.assertRaises(ValueError):updater.validate_app(app,source)
