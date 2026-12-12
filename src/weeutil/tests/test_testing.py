#
#    Copyright (c) 2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test the test-support module weeutil.testing"""

from weeutil.testing import get_test_dbs, get_test_dir


def test_default(monkeypatch):
    monkeypatch.delenv('WEEWX_TEST_DBS', raising=False)
    assert get_test_dbs() == ['sqlite', 'mysql']


def test_empty(monkeypatch):
    monkeypatch.setenv('WEEWX_TEST_DBS', '')
    assert get_test_dbs() == ['sqlite', 'mysql']
    monkeypatch.setenv('WEEWX_TEST_DBS', ' , ')
    assert get_test_dbs() == ['sqlite', 'mysql']


def test_single(monkeypatch):
    monkeypatch.setenv('WEEWX_TEST_DBS', 'sqlite')
    assert get_test_dbs() == ['sqlite']


def test_whitespace_and_case(monkeypatch):
    monkeypatch.setenv('WEEWX_TEST_DBS', ' SQLite , ')
    assert get_test_dbs() == ['sqlite']
    monkeypatch.setenv('WEEWX_TEST_DBS', 'MySQL, sqlite')
    assert get_test_dbs() == ['mysql', 'sqlite']


def test_get_test_dir(monkeypatch, tmp_path):
    target = tmp_path / 'sub' / 'weewx-test'
    monkeypatch.setenv('WEEWX_TEST_DIR', str(target))
    assert get_test_dir() == str(target)
    assert target.is_dir()
