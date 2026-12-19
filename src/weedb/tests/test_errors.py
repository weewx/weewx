#
#    Copyright (c) 2009-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test the weedb exception hierarchy"""
import os.path
import sys

import pytest

import weedb
import weeutil.testing

#
# For these tests to work, the database for sqdb1 must in a place where you have write permissions,
# and the database for sqdb2 must be in a place where you do NOT have write permissions
test_dir = weeutil.testing.get_test_dir()

sqlite_full_dict = {'database_name': os.path.join(test_dir, 'test_scratch.sdb'), 'driver': 'weedb.sqlite', 'timeout': '2'}
sqlite_partial_dict = {'database_name': '/usr/local/test_scratch.sdb', 'driver': 'weedb.sqlite', 'timeout': '2'}
mysql_full_dict = {'database_name': 'weewx_test_full', 'user': 'weewx_full', 'password': 'weewx_full', 'driver': 'weedb.mysql'}
mysql_partial_dict = {'database_name': 'weewx_test_full', 'user': 'weewx_partial', 'password': 'weewx_partial', 'driver': 'weedb.mysql'}
postgres_full_dict = {'database_name': 'weewx_test_full', 'user': 'weewx_full', 'password': 'weewx_full', 'driver': 'user.postgresql'}
postgres_partial_dict = {'database_name': 'weewx_test_full', 'user': 'weewx_partial', 'password': 'weewx_partial', 'driver': 'user.postgresql'}

# Double check that we have the necessary permissions (or lack thereof):
try:
    file_directory = os.path.dirname(sqlite_full_dict['database_name'])
    if not os.path.exists(file_directory):
        os.makedirs(file_directory)
    fd = open(sqlite_full_dict['database_name'], 'w')
    fd.close()
# Python 2 raises IOError; Python 3 raises PermissionError, a subclass of OSError:
except (IOError, OSError):
    sys.exit("For tests to work properly, you must have permission to write to '%s'.\n"
             "Change the permissions and try again." % sqlite_full_dict['database_name'])

try:
    fd = open(sqlite_partial_dict['database_name'], 'w')
    fd.close()
# Python 2 raises IOError; Python 3 raises PermissionError, a subclass of OSError:
except (IOError, OSError):
    pass
else:
    sys.exit("For tests to work properly, you must NOT have permission to write to '%s'.\n"
             "Change the permissions and try again." % sqlite_partial_dict['database_name'])


TEST_MYSQL = 'mysql' in weeutil.testing.get_test_dbs()

# For each database type: the dictionary for a fully privileged user, the dictionary for a
# user without privileges, and the exception expected when dropping with the latter.
DB_CONFIGS = {
    'sqlite': (sqlite_full_dict, sqlite_partial_dict, weedb.NoDatabaseError),
    'mysql': (mysql_full_dict, mysql_partial_dict, weedb.PermissionError),
    'postgres': (postgres_full_dict, postgres_partial_dict, weedb.PermissionError)
}


class TestErrors:

    @pytest.fixture(params=weeutil.testing.get_test_dbs())
    def dbs(self, request):
        """Iterate over the database types to be tested. Yields a tuple
        (full_dict, partial_dict, drop_nopermission_exception). The database is dropped
        beforehand, in preparation for running a test."""
        full_dict, partial_dict, drop_exc = DB_CONFIGS[request.param]
        try:
            weedb.drop(full_dict)
        except weedb.NoDatabase:
            pass
        return full_dict, partial_dict, drop_exc

    @pytest.mark.skipif(not TEST_MYSQL, reason="MySQL testing not enabled in WEEWX_TEST_DBS")
    def test_bad_host(self):
        mysql_dict = dict(mysql_full_dict)
        mysql_dict['host'] = 'foohost'
        with pytest.raises(weedb.CannotConnectError):
            weedb.connect(mysql_dict)

    @pytest.mark.skipif(not TEST_MYSQL, reason="MySQL testing not enabled in WEEWX_TEST_DBS")
    def test_bad_password(self):
        mysql_dict = dict(mysql_full_dict)
        mysql_dict['password'] = 'badpw'
        with pytest.raises(weedb.BadPasswordError):
            weedb.connect(mysql_dict)

    def test_drop_nonexistent_database(self, dbs):
        db_dict, _, _ = dbs
        with pytest.raises(weedb.NoDatabase):
            weedb.drop(db_dict)

    def test_drop_nopermission(self, dbs):
        db_dict, partial_dict, drop_exc = dbs
        weedb.create(db_dict)
        # For sqlite, we can't really test this without setting up a file where
        # we have no write permission, so the "partial" database simply does not exist.
        with pytest.raises(drop_exc):
            weedb.drop(partial_dict)

    def test_create_nopermission(self, dbs):
        _, partial_dict, _ = dbs
        with pytest.raises(weedb.PermissionError):
            weedb.create(partial_dict)

    def test_double_db_create(self, dbs):
        db_dict, _, _ = dbs
        weedb.create(db_dict)
        with pytest.raises(weedb.DatabaseExists):
            weedb.create(db_dict)

    def test_open_nonexistent_database(self, dbs):
        db_dict, _, _ = dbs
        with pytest.raises(weedb.OperationalError):
            weedb.connect(db_dict)

    @pytest.mark.skipif(not TEST_MYSQL, reason="MySQL testing not enabled in WEEWX_TEST_DBS")
    def test_select_nonexistent_database(self):
        # There's no analogous operation with sqlite. You
        # must create the database in order to open it.
        mysql_dict = dict(mysql_full_dict)
        mysql_dict.pop('database_name')
        with weedb.connect(mysql_dict) as connect:
            with connect.cursor() as cursor:
                # Earlier versions of MySQL would raise error number 1146, "Table doesn't exist".
                with pytest.raises((weedb.NoDatabaseError, weedb.NoTableError)):
                    cursor.execute("SELECT foo from weewx_test_full.bar")

    def test_select_nonexistent_table(self, dbs):
        db_dict, _, _ = dbs
        weedb.create(db_dict)
        with weedb.connect(db_dict) as connect:
            with connect.cursor() as cursor:
                cursor.execute("CREATE TABLE bar (col1 int, col2 int)")
                with pytest.raises(weedb.NoTableError):
                    cursor.execute("SELECT foo from fubar")

    def test_double_table_create(self, dbs):
        db_dict, _, _ = dbs
        weedb.create(db_dict)
        with weedb.connect(db_dict) as connect:
            with connect.cursor() as cursor:
                cursor.execute("CREATE TABLE bar (col1 int, col2 int)")
                with pytest.raises(weedb.TableExistsError):
                    cursor.execute("CREATE TABLE bar (col1 int, col2 int)")

    def test_select_nonexistent_column(self, dbs):
        db_dict, _, _ = dbs
        weedb.create(db_dict)
        with weedb.connect(db_dict) as connect:
            with connect.cursor() as cursor:
                cursor.execute("CREATE TABLE bar (col1 int, col2 int)")
                with pytest.raises(weedb.NoColumnError):
                    cursor.execute("SELECT foo from bar")

    def test_duplicate_key(self, dbs):
        db_dict, _, _ = dbs
        weedb.create(db_dict)
        with weedb.connect(db_dict) as connect:
            with connect.cursor() as cursor:
                cursor.execute("CREATE TABLE test1 ( dateTime INTEGER NOT NULL PRIMARY KEY, col1 int, col2 int)")
                cursor.execute("INSERT INTO test1 (dateTime, col1, col2) VALUES (1, 10, 20)")
                with pytest.raises(weedb.IntegrityError):
                    cursor.execute("INSERT INTO test1 (dateTime, col1, col2) VALUES (1, 30, 40)")
