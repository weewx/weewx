#
#    Copyright (c) 2009-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test the configuration utilities."""
import io
import os.path
import shutil
import stat
import sys
import tempfile

import configobj
import pytest

import weecfg.extension
import weecfg.update_config
import weeutil.config
import weeutil.testing
import weeutil.weeutil
from weeutil.printer import Printer

# Redirect the import of setup:
sys.modules['setup'] = weecfg.extension

# Change directory so we can find things dependent on the location of
# this file, such as config files and expected values:
this_file = os.path.join(os.getcwd(), __file__)
this_dir = os.path.abspath(os.path.dirname(this_file))
os.chdir(this_dir)

X_STR = """
        [section_a]
          a = 1
        [section_b]
          b = 2
        [section_c]
          c = 3
        [section_d]
          d = 4"""

Y_STR = """
        [section_a]
          a = 11
        [section_b]
          b = 12
        [section_e]
          c = 15"""

import weewx_data

RESOURCE_DIR = os.path.dirname(weewx_data.__file__)
current_config_dict_path = os.path.join(RESOURCE_DIR, 'weewx.conf')


class TestConfig:

    def test_find_file(self):
        # Test the utility function weecfg.find_file()

        with tempfile.NamedTemporaryFile() as test_fd:
            # Get info about the temp file:
            full_path = test_fd.name
            dir_path = os.path.dirname(full_path)
            filename = os.path.basename(full_path)
            # Find the file with an explicit path:
            result = weecfg.find_file(full_path)
            assert result == full_path
            # Find the file with an explicit, but wrong, path:
            with pytest.raises(IOError):
                weecfg.find_file(full_path + "foo")
            # Find the file using the "args" optional list:
            result = weecfg.find_file(None, [full_path])
            assert result == full_path
            # Find the file using the "args" optional list, but with a wrong name:
            with pytest.raises(IOError):
                weecfg.find_file(None, [full_path + "foo"])
            # Now search a list of directory locations given a file name:
            result = weecfg.find_file(None, file_name=filename, locations=['/usr/bin', dir_path])
            assert result == full_path
            # Do the same, but with a non-existent file name:
            with pytest.raises(IOError):
                weecfg.find_file(None, file_name=filename + "foo",
                                 locations=['/usr/bin', dir_path])

    def test_reorder_before(self):
        global X_STR

        xio = io.StringIO(X_STR)
        x_dict = configobj.ConfigObj(xio, encoding='utf-8')
        weecfg.reorder_sections(x_dict, 'section_c', 'section_b')
        x_dict_str = convert_to_str(x_dict)
        assert x_dict_str == u"""
[section_a]
        a = 1
[section_c]
        c = 3
[section_b]
        b = 2
[section_d]
        d = 4
"""

    def test_reorder_after(self):
        global X_STR

        xio = io.StringIO(X_STR)
        x_dict = configobj.ConfigObj(xio, encoding='utf-8')
        weecfg.reorder_sections(x_dict, 'section_c', 'section_b', after=True)
        x_dict_str = convert_to_str(x_dict)
        assert x_dict_str == u"""
[section_a]
        a = 1
[section_b]
        b = 2
[section_c]
        c = 3
[section_d]
        d = 4
"""

    def test_conditional_merge(self):
        global X_STR, Y_STR

        xio = io.StringIO(X_STR)
        yio = io.StringIO(Y_STR)
        x_dict = configobj.ConfigObj(xio, encoding='utf-8')
        y_dict = configobj.ConfigObj(yio, encoding='utf-8')
        weeutil.config.conditional_merge(x_dict, y_dict)
        x_dict_str = convert_to_str(x_dict)
        assert x_dict_str == u"""
[section_a]
        a = 1
[section_b]
        b = 2
[section_c]
        c = 3
[section_d]
        d = 4
[section_e]
        c = 15
"""

    def test_remove_and_prune(self):
        global X_STR, Y_STR

        xio = io.StringIO(X_STR)
        yio = io.StringIO(Y_STR)
        x_dict = configobj.ConfigObj(xio, encoding='utf-8')
        y_dict = configobj.ConfigObj(yio, encoding='utf-8')
        weecfg.remove_and_prune(x_dict, y_dict)
        x_dict_str = convert_to_str(x_dict)
        assert x_dict_str == u"""
[section_c]
        c = 3
[section_d]
        d = 4
"""

    def test_remove_and_prune_keeps_a_section_that_is_still_used(self):
        """An extension that adds one option to a section the user already had must
        not take the rest of that section with it. A driver adds 'station_type' to
        [Station]; uninstalling it used to remove the location and the coordinates
        as well."""

        config_dict = configobj.ConfigObj(io.StringIO("""
[Station]
    location = somewhere
    latitude = 45.0
    station_type = FileParse
"""), encoding='utf-8')

        # This is what the fileparse example driver contributes.
        weecfg.remove_and_prune(config_dict, {'Station': {'station_type': 'FileParse'}})

        assert 'Station' in config_dict
        assert 'station_type' not in config_dict['Station']
        assert config_dict['Station']['location'] == 'somewhere'
        assert config_dict['Station']['latitude'] == '45.0'

    def test_remove_and_prune_removes_a_section_that_is_now_empty(self):
        """The other half: a section the extension contributed in full does go."""

        config_dict = configobj.ConfigObj(io.StringIO("""
[Station]
    location = somewhere
[FileParse]
    poll_interval = 10
    path = /var/tmp/datafile
"""), encoding='utf-8')

        weecfg.remove_and_prune(config_dict,
                                {'FileParse': {'poll_interval': '10',
                                               'path': '/var/tmp/datafile'}})

        assert 'FileParse' not in config_dict
        assert 'Station' in config_dict

    def test_reorder_scalars(self):
        test_list = ['a', 'b', 'd', 'c']
        weecfg.reorder_scalars(test_list, 'c', 'd')
        assert test_list == ['a', 'b', 'c', 'd']

        test_list = ['a', 'b', 'c', 'd']
        weecfg.reorder_scalars(test_list, 'c', 'e')
        assert test_list == ['a', 'b', 'd', 'c']

        test_list = ['a', 'b', 'd']
        weecfg.reorder_scalars(test_list, 'x', 'd')
        assert test_list == ['a', 'b', 'd']

    def test_prompt_with_options(self, capsys, monkeypatch):
        monkeypatch.setattr('builtins.input', lambda _: "yes")
        response = weecfg.prompt_with_options("Say yes or no", "yes", ["yes", "no"])
        assert response == "yes"

        monkeypatch.setattr('builtins.input', lambda _: "no")
        response = weecfg.prompt_with_options("Say yes or no", "yes", ["yes", "no"])
        assert response == "no"

        monkeypatch.setattr('builtins.input', lambda _: "")
        response = weecfg.prompt_with_options("Say yes or no", "yes", ["yes", "no"])
        assert response == "yes"

        inputs = iter(["make me", "no"])
        monkeypatch.setattr('builtins.input', lambda _: next(inputs))
        response = weecfg.prompt_with_options("Say yes or no", "yes", ["yes", "no"])
        assert response == "no"

    def test_prompt_with_limits(self, capsys, monkeypatch):
        monkeypatch.setattr('builtins.input', lambda _: "45")
        response = weecfg.prompt_with_limits("latitude", "0.0", -90, 90)
        assert response == "45"

        monkeypatch.setattr('builtins.input', lambda _: "")
        response = weecfg.prompt_with_limits("latitude", "0.0", -90, 90)
        assert response == "0.0"

        inputs = iter(["-120", "-45"])
        monkeypatch.setattr('builtins.input', lambda _: next(inputs))
        response = weecfg.prompt_with_limits("latitude", "0.0", -90, 90)
        assert response == "-45"

    def test_driver_info(self):
        """Test the discovery and listing of drivers."""
        driver_info_dict = weecfg.get_driver_infos()
        assert driver_info_dict['weewx.drivers.ws1']['module_name'] == 'weewx.drivers.ws1'
        # Test for the driver name
        assert driver_info_dict['weewx.drivers.ws1']['driver_name'] == 'WS1'
        # Cannot really test for version numbers of all drivers. Pick one. Import it...
        import weewx.drivers.ws1
        # ... and see if the version number matches
        assert driver_info_dict['weewx.drivers.ws1']['version'] == \
               weewx.drivers.ws1.DRIVER_VERSION
        del weewx.drivers.ws1


test_dir = weeutil.testing.get_test_dir()


class TestExtensionUtility:
    """Tests of utility functions used by the extension installer."""

    @property
    def installed_names(self):
        return [
            os.path.join(test_dir, 'pmon', p)
            for p in [
                'bin/user/pmon.py',
                'changelog',
                'install.py',
                'readme.txt',
                'skins/pmon/index.html.tmpl',
                'skins/pmon/skin.conf'
            ]
        ]

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        os.makedirs(test_dir, exist_ok=True)
        pmon_dir = os.path.join(test_dir, 'pmon')
        shutil.rmtree(pmon_dir, ignore_errors=True)
        yield
        shutil.rmtree(pmon_dir, ignore_errors=True)

    def test_tar_extract(self):
        pmon_dir = os.path.join(test_dir, 'pmon')
        member_names = sorted(weecfg.extract_tar('./pmon.tar', test_dir))
        assert member_names == ['pmon',
                                'pmon/bin',
                                'pmon/bin/user',
                                'pmon/bin/user/pmon.py',
                                'pmon/changelog',
                                'pmon/install.py',
                                'pmon/readme.txt',
                                'pmon/skins',
                                'pmon/skins/pmon',
                                'pmon/skins/pmon/index.html.tmpl',
                                'pmon/skins/pmon/skin.conf']
        actual_files = []
        for direc in os.walk(pmon_dir):
            for filename in direc[2]:
                actual_files.append(os.path.join(direc[0], filename))
        assert sorted(actual_files) == sorted(self.installed_names)

    def test_tgz_extract(self):
        pmon_dir = os.path.join(test_dir, 'pmon')
        member_names = sorted(weecfg.extract_tar('./pmon.tgz', test_dir))
        assert member_names == ['pmon',
                                'pmon/bin',
                                'pmon/bin/user',
                                'pmon/bin/user/pmon.py',
                                'pmon/changelog',
                                'pmon/install.py',
                                'pmon/readme.txt',
                                'pmon/skins',
                                'pmon/skins/pmon',
                                'pmon/skins/pmon/index.html.tmpl',
                                'pmon/skins/pmon/skin.conf']
        actual_files = []
        for direc in os.walk(pmon_dir):
            for filename in direc[2]:
                actual_files.append(os.path.join(direc[0], filename))
        assert sorted(actual_files) == sorted(self.installed_names)

    def test_zip_extract(self):
        pmon_dir = os.path.join(test_dir, 'pmon')
        member_names = sorted(weecfg.extract_zip('./pmon.zip', test_dir))
        assert member_names == ['pmon/',
                                'pmon/bin/',
                                'pmon/bin/user/',
                                'pmon/bin/user/pmon.py',
                                'pmon/changelog',
                                'pmon/install.py',
                                'pmon/readme.txt',
                                'pmon/skins/',
                                'pmon/skins/pmon/',
                                'pmon/skins/pmon/index.html.tmpl',
                                'pmon/skins/pmon/skin.conf']
        actual_files = []
        for direc in os.walk(pmon_dir):
            for filename in direc[2]:
                actual_files.append(os.path.join(direc[0], filename))
        assert sorted(actual_files) == sorted(self.installed_names)

    def test_gen_file_paths_common(self):
        file_list = [
            ('skins/Basic',
             ['skins/Basic/index.html.tmpl',
              'skins/Basic/skin.conf',
              'skins/Basic/lang/en.conf',
              'skins/Basic/lang/fr.conf',
              ])]
        out_list = [x for x in weecfg.extension.ExtensionEngine._gen_file_paths('/etc/weewx',
                                                                                '/bar/baz',
                                                                                file_list)]
        assert out_list == [('/bar/baz/skins/Basic/index.html.tmpl',
                             '/etc/weewx/skins/Basic/index.html.tmpl'),
                            ('/bar/baz/skins/Basic/skin.conf',
                             '/etc/weewx/skins/Basic/skin.conf'),
                            ('/bar/baz/skins/Basic/lang/en.conf',
                             '/etc/weewx/skins/Basic/lang/en.conf'),
                            ('/bar/baz/skins/Basic/lang/fr.conf',
                             '/etc/weewx/skins/Basic/lang/fr.conf')]

    def test_gen_file_paths_user(self):
        file_list = [
            ('bin/user',
             ['bin/user/foo.py',
              'bin/user/bar.py'])]
        out_list = [x for x in weecfg.extension.ExtensionEngine._gen_file_paths('/etc/weewx',
                                                                                '/bar/baz',
                                                                                file_list)]
        assert out_list == [('/bar/baz/bin/user/foo.py', '/etc/weewx/bin/user/foo.py'),
                            ('/bar/baz/bin/user/bar.py', '/etc/weewx/bin/user/bar.py')]


class TestSavePermissions:
    """Tests that saving a config file does not change how it is protected."""

    def test_backup_save_keeps_mode(self):
        """A save with a backup must leave the mode alone.

        The backup path moves the old file aside and copies a new one into
        place, and a fresh file takes its mode from the caller's umask. On a
        package installation /etc/weewx/weewx.conf is 0660 so that the 'weewx'
        user can edit it and nobody else can read the passwords in it; 0644
        loses both of those.
        """
        with tempfile.TemporaryDirectory() as dir_name:
            config_path = os.path.join(dir_name, 'test.conf')
            config_dict = configobj.ConfigObj({'WEEWX_ROOT': '/tmp', 'foo': 'bar'},
                                              encoding='utf-8')
            weecfg.save(config_dict, config_path)
            os.chmod(config_path, 0o660)

            weecfg.save(config_dict, config_path, backup=True)

            assert stat.S_IMODE(os.stat(config_path).st_mode) == 0o660

    def test_backup_keeps_mode_too(self):
        """The file that is moved aside keeps its mode as well."""
        with tempfile.TemporaryDirectory() as dir_name:
            config_path = os.path.join(dir_name, 'test.conf')
            config_dict = configobj.ConfigObj({'WEEWX_ROOT': '/tmp', 'foo': 'bar'},
                                              encoding='utf-8')
            weecfg.save(config_dict, config_path)
            os.chmod(config_path, 0o660)

            backup_path = weecfg.save(config_dict, config_path, backup=True)

            assert stat.S_IMODE(os.stat(backup_path).st_mode) == 0o660


class TestGetExtensionInstaller:
    """Tests of loading an extension's 'install' module."""

    # A minimal extension installer. Its name is what tells one apart from another.
    INSTALL_PY = """from setup import ExtensionInstaller


def loader():
    return MiniInstaller()


class MiniInstaller(ExtensionInstaller):
    def __init__(self):
        super().__init__(version='1.0', name='%s')
"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        saved_path = list(sys.path)
        yield
        sys.path = saved_path
        sys.modules.pop('install', None)

    @classmethod
    def _write_installer(cls, directory, name):
        """Write an 'install.py' for an extension called 'name'. Returns its path."""
        os.makedirs(directory, exist_ok=True)
        install_path = os.path.join(directory, 'install.py')
        with open(install_path, 'w') as fd:
            fd.write(cls.INSTALL_PY % name)
        return install_path

    def test_get_installer(self):
        with tempfile.TemporaryDirectory() as installer_dir:
            expected_path = self._write_installer(installer_dir, 'alpha')
            before = list(sys.path)
            installer_path, installer = weecfg.get_extension_installer(installer_dir)
            assert os.path.samefile(installer_path, expected_path)
            assert installer['name'] == 'alpha'
            # The installer directory must not be left on the path.
            assert sys.path == before
            # Nor the module in the cache. See test_get_installer_two_extensions.
            assert 'install' not in sys.modules

    def test_get_installer_missing(self):
        """A directory with no 'install.py' in it raises ExtensionError."""
        with tempfile.TemporaryDirectory() as empty_dir:
            before = list(sys.path)
            with pytest.raises(weecfg.ExtensionError):
                weecfg.get_extension_installer(empty_dir)
            assert sys.path == before

    def test_get_installer_two_extensions(self):
        """Every extension calls its installer module 'install'. If the module were
        left in sys.modules, the second extension loaded by a process would get the
        first one's installer back instead of its own."""
        with tempfile.TemporaryDirectory() as parent:
            alpha_dir = os.path.join(parent, 'alpha')
            beta_dir = os.path.join(parent, 'beta')
            alpha_expected = self._write_installer(alpha_dir, 'alpha')
            beta_expected = self._write_installer(beta_dir, 'beta')

            alpha_path, alpha = weecfg.get_extension_installer(alpha_dir)
            beta_path, beta = weecfg.get_extension_installer(beta_dir)

            assert alpha['name'] == 'alpha'
            assert beta['name'] == 'beta'
            assert os.path.samefile(alpha_path, alpha_expected)
            assert os.path.samefile(beta_path, beta_expected)


class TestExtensionInstall:
    """Tests of the extension installer."""

    @staticmethod
    def _build_mini_weewx(weewx_root):
        """Build a "mini-WeeWX" in the given root directory.

        This function makes a simple version of weewx that looks like
            weewx_root
            ├── skins
            ├── user
            │   ├── __init__.py
            │   └── extensions.py
            └── weewx.conf
        """

        # First remove anything there
        shutil.rmtree(weewx_root, ignore_errors=True)
        os.makedirs(os.path.join(weewx_root, 'skins'))
        # Copy over the current version of the 'user' package
        shutil.copytree(os.path.join(RESOURCE_DIR, 'bin/user'),
                        os.path.join(weewx_root, 'user'))
        # Copy over the current version of weewx.conf
        shutil.copy(current_config_dict_path, weewx_root)

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        os.makedirs(test_dir, exist_ok=True)
        self.weewx_root = os.path.join(test_dir, 'wee_test')

        # Install the "mini-weewx"
        self._build_mini_weewx(self.weewx_root)

        # Retrieve the configuration file from the mini-weewx
        config_path = os.path.join(self.weewx_root, 'weewx.conf')
        self.config_path, self.config_dict = weecfg.read_config(config_path)

        # Initialize the install engine.
        self.engine = weecfg.extension.ExtensionEngine(self.config_path,
                                                       self.config_dict,
                                                       printer=Printer(verbosity=-1))
        yield
        # Remove any installed test configuration
        shutil.rmtree(self.weewx_root, ignore_errors=True)

    def test_file_install(self):
        # Make sure the root dictionary got calculated correctly:
        assert self.engine.root_dict['WEEWX_ROOT'] == self.weewx_root
        assert self.engine.root_dict['USER_DIR'] == os.path.join(self.weewx_root, 'bin/user')
        assert self.engine.root_dict['EXT_DIR'] == os.path.join(self.weewx_root, 'bin/user/installer')
        assert self.engine.root_dict['SKIN_DIR'] == os.path.join(self.weewx_root, 'skins')

        # Now install the extension...
        self.engine.install_extension('./pmon.tgz', no_confirm=True, extra_args=['--foo', 'bar'])

        # ... and assert that it got installed correctly
        assert os.path.isfile(os.path.join(self.engine.root_dict['USER_DIR'],
                                           'pmon.py'))
        assert os.path.isfile(os.path.join(self.engine.root_dict['USER_DIR'],
                                           'installer',
                                           'pmon',
                                           'install.py'))
        assert os.path.isdir(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                          'pmon'))
        assert os.path.isfile(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                           'pmon',
                                           'index.html.tmpl'))
        assert os.path.isfile(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                           'pmon',
                                           'skin.conf'))

        # Get, then check the new config dict:
        test_dict = configobj.ConfigObj(self.config_path, encoding='utf-8')
        assert test_dict['StdReport']['pmon'] == \
               {'HTML_ROOT': 'public_html/pmon', 'skin': 'pmon'}
        assert test_dict['Databases']['pmon_sqlite'] == \
               {'database_name': 'pmon.sdb',
                'database_type': 'SQLite'}
        assert test_dict['DataBindings']['pmon_binding'] == \
               {'manager': 'weewx.manager.DaySummaryManager',
                'schema': 'user.pmon.schema',
                'table_name': 'archive',
                'database': 'pmon_sqlite'}
        assert test_dict['ProcessMonitor'] == \
               {'data_binding': 'pmon_binding',
                'process': 'weewxd',
                'foo': 'bar'}

        assert \
            'user.pmon.ProcessMonitor' in test_dict['Engine']['Services']['process_services']

    def test_http_install(self):
        self.engine.install_extension(
            'https://github.com/tkeffer/filepile/archive/refs/tags/v0.4.zip',
            no_confirm=True)
        # Test that it got installed correctly
        assert os.path.isfile(os.path.join(self.engine.root_dict['USER_DIR'],
                                           'filepile.py'))
        assert os.path.isfile(os.path.join(self.engine.root_dict['USER_DIR'],
                                           'installer',
                                           'filepile',
                                           'install.py'))

    def test_uninstall(self):
        # First install...
        self.engine.install_extension('./pmon.tgz', no_confirm=True)
        # ... then uninstall it:
        self.engine.uninstall_extension('pmon', no_confirm=True)

        # Assert that everything got removed correctly:
        assert not os.path.exists(os.path.join(self.engine.root_dict['USER_DIR'],
                                               'pmon.py'))
        assert not os.path.exists(os.path.join(self.engine.root_dict['USER_DIR'],
                                               'installer',
                                               'pmon',
                                               'install.py'))
        assert not os.path.exists(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                               'pmon'))
        assert not os.path.exists(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                               'pmon',
                                               'index.html.tmpl'))
        assert not os.path.exists(os.path.join(self.engine.root_dict['SKIN_DIR'],
                                               'pmon',
                                               'skin.conf'))

        # Get the modified config dict, which had the extension removed from it
        test_path, test_dict = weecfg.read_config(self.config_path)

        # It should be the same as our original:
        assert test_dict == self.config_dict

    @pytest.mark.skipif(sys.platform == 'win32',
                        reason="st_ino and rename-over-open-file semantics are POSIX")
    def test_reinstall_replaces_files_atomically(self):
        """Installing over an existing extension must replace each file by
        renaming a new file into place, never by overwriting it in place: a
        running weewxd may hold the old file open or memory-mapped (a mapped
        file, such as a .bsp ephemeris, kills the process with SIGBUS when
        truncated underneath it)."""
        self.engine.install_extension('./pmon.tgz', no_confirm=True)
        installed_path = os.path.join(self.engine.root_dict['USER_DIR'], 'pmon.py')
        with open(installed_path, 'rb') as held:
            original = held.read()
            ino_before = os.fstat(held.fileno()).st_ino
            # Install again while the file is held open, as a running
            # weewxd would hold it:
            self.engine.install_extension('./pmon.tgz', no_confirm=True)
            # The held file must be untouched -- same inode, full content...
            assert os.fstat(held.fileno()).st_ino == ino_before
            held.seek(0)
            assert held.read() == original
        # ... while the destination path is a new file, swapped in whole:
        assert os.stat(installed_path).st_ino != ino_before
        with open(installed_path, 'rb') as f:
            assert f.read() == original
        # No temporary files were left behind:
        leftovers = [f for f in os.listdir(os.path.dirname(installed_path))
                     if '.tmp' in f]
        assert leftovers == []


# ############# Utilities #################

def convert_to_str(x_dict):
    """Convert a ConfigObj to a unicode string, using its write function."""
    with io.BytesIO() as s:
        x_dict.write(s)
        s.seek(0)
        x = s.read().decode()
    return x
