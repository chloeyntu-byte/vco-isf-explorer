"""Personal settings: neutral without a file, strict with one."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from isf_tool.core import site_settings
from isf_tool.core.command_template import ENVIRONMENT_VARIABLE, wrap_command
from isf_tool.core.errors import ValidationError


class SiteSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        environment = mock.patch.dict(os.environ, {site_settings.ROOT_VARIABLE: str(self.root)})
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop(ENVIRONMENT_VARIABLE, None)

    def settings(self, **values):
        (self.root / 'config').mkdir(exist_ok=True)
        (self.root / 'config/site.json').write_text(json.dumps({'schema': site_settings.SCHEMA, **values}))

    def test_neutral_without_settings(self):
        self.assertEqual(site_settings.load(), {})
        self.assertEqual(wrap_command(['worker'], 'lib:x', 'sim:slots', purpose='optimizer'), ['worker'])
        self.settings(command_templates={'default': 'guard {resource} -- {command}'})
        with mock.patch.dict(os.environ, {site_settings.ROOT_VARIABLE: ''}):
            self.assertEqual(site_settings.load(), {})

    def test_source_checkout_uses_its_private_folder(self):
        del os.environ[site_settings.ROOT_VARIABLE]
        self.settings(command_templates={})
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(site_settings, 'SOURCE_ROOT', Path(folder)):
            self.assertIsNone(site_settings.private_root())
            (Path(folder) / 'private').mkdir()
            self.assertIsNone(site_settings.private_root())      # an installed package
            (Path(folder) / 'run.py').write_text('')
            self.assertEqual(site_settings.private_root(), Path(folder) / 'private')

    def test_templates_per_purpose_and_environment_precedence(self):
        self.settings(command_templates={'default': 'guard {resource} -- {command}',
                                         'optimizer': 'guard {resource} --wait 5 -- {command}'})
        self.assertEqual(wrap_command(['worker'], 'lib:x', 'sim:slots'),
                         ['guard', 'lib:x', '--', 'guard', 'sim:slots', '--', 'worker'])
        self.assertEqual(wrap_command(['worker'], 'sim:slots', purpose='optimizer'),
                         ['guard', 'sim:slots', '--wait', '5', '--', 'worker'])
        with mock.patch.dict(os.environ, {ENVIRONMENT_VARIABLE: 'other {resource} {command}'}):
            self.assertEqual(wrap_command(['worker'], 'sim:slots', purpose='optimizer'),
                             ['other', 'sim:slots', 'worker'])
        with mock.patch.dict(os.environ, {ENVIRONMENT_VARIABLE: ''}):
            self.assertEqual(wrap_command(['worker'], 'sim:slots'), ['worker'])
        self.settings(command_templates={'default': 'guard {resource} -- {command}'})
        self.assertEqual(wrap_command(['worker'], 'sim:slots', purpose='optimizer'),
                         ['guard', 'sim:slots', '--', 'worker'])

    def test_damaged_settings_stop_the_launch(self):
        (self.root / 'config').mkdir()
        path = self.root / 'config/site.json'
        good = {'schema': site_settings.SCHEMA}
        for text in ('{', '[]', '{}', json.dumps(dict(good, command_template='x')),
                     json.dumps(dict(good, command_templates={'optimiser': 'x'})),
                     json.dumps(dict(good, command_templates={'default': 1}))):
            path.write_text(text)
            with self.subTest(text=text), self.assertRaises(ValidationError):
                wrap_command(['worker'], 'sim:slots')
        self.settings(command_templates={'default': 'guard {command}'})
        with self.assertRaisesRegex(ValidationError, 'command_templates.default'):
            wrap_command(['worker'], 'sim:slots')
        with mock.patch.dict(os.environ, {site_settings.ROOT_VARIABLE: str(self.root / 'missing')}):
            with self.assertRaises(ValidationError):
                wrap_command(['worker'], 'sim:slots')


if __name__ == '__main__':
    unittest.main()
