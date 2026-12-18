#
#    Copyright (c) 2009-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test the MySQLdb interface."""

# This module does not test anything in weewx. Instead, it checks that
# the MySQLdb interface acts the way we think it should.
#
# It uses two MySQL users, weewx_full and weewx_partial. The companion
# script "setup_mysql.sh" will set them up with the necessary permissions.
#
import pytest

import weeutil.testing

try:
    import MySQLdb
    has_MySQLdb = True
except ImportError:
    # Some installs use 'pymysql' instead of 'MySQLdb'
    import pymysql as MySQLdb
    from pymysql import IntegrityError, ProgrammingError, OperationalError
    has_MySQLdb = False
else:
    try:
        from MySQLdb import IntegrityError, ProgrammingError, OperationalError
    except ImportError:
        from _mysql_exceptions import IntegrityError, ProgrammingError, OperationalError

if 'mysql' not in weeutil.testing.get_test_dbs():
    pytest.skip("MySQL testing not enabled in WEEWX_TEST_DBS", allow_module_level=True)


def get_error(e):
    return e.value.args[0]


class Cursor:
    """Class to be used to wrap a cursor in a 'with' clause."""

    def __init__(self, host='localhost', user='', password='', database=''):
        self.connection = MySQLdb.connect(host=host, user=user,
                                          password=password, database=database)
        self.cursor = self.connection.cursor()

    def __enter__(self):
        return self.cursor

    def __exit__(self, etyp, einst, etb):
        self.cursor.close()
        try:
            self.connection.close()
        except ProgrammingError:
            pass

try:
    connection = MySQLdb.connect(host='localhost', user='weewx_full', password='weewx_full')
    server_info = connection.get_server_info()
    using_maria_db = "MariaDB" in server_info
finally:
    connection.close()

class TestMySQL:

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        self.tear_down()
        yield
        self.tear_down()

    def tear_down(self):
        """Remove any databases we created."""
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            try:
                cursor.execute("DROP DATABASE weewx_test_full")
            except OperationalError:
                pass
            try:
                cursor.execute("DROP DATABASE weewx_test_partial")
            except OperationalError:
                pass

    def test_bad_host(self):
        with pytest.raises(OperationalError) as e:
            with Cursor(host='foohost', user='weewx_full', password='weewx_full'):
                pass
        if has_MySQLdb:
            assert get_error(e) == 2005
        else:
            assert get_error(e) == 2003

    def test_bad_password(self):
        with pytest.raises(OperationalError) as e:
            with Cursor(user='weewx_full', password='badpw'):
                pass
        assert get_error(e) == 1045

    def test_drop_nonexistent_database(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            with pytest.raises(OperationalError) as e:
                cursor.execute("DROP DATABASE weewx_test_full")
            assert get_error(e) == 1008

    def test_drop_nopermission(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor1:
            cursor1.execute("CREATE DATABASE weewx_test_full")
            with Cursor(user='weewx_partial', password='weewx_partial') as cursor2:
                with pytest.raises(OperationalError) as e:
                    cursor2.execute("DROP DATABASE weewx_test_full")
                assert get_error(e) == 1044

    def test_create_nopermission(self):
        with Cursor(user='weewx_partial', password='weewx_partial') as cursor:
            with pytest.raises(OperationalError) as e:
                cursor.execute("CREATE DATABASE weewx_test_full")
            assert get_error(e) == 1044

    def test_double_db_create(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            cursor.execute("CREATE DATABASE weewx_test_full")
            with pytest.raises(ProgrammingError) as e:
                cursor.execute("CREATE DATABASE weewx_test_full")
            assert get_error(e) == 1007

    def test_open_nonexistent_database(self):
        with pytest.raises(OperationalError) as e:
            with Cursor(user='weewx_full', password='weewx_full', database='weewx_test_full'):
                pass
        assert get_error(e) == 1049

    def test_select_nonexistent_database(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            # MariaDB reacts differently from MySQL when presented by a non-existent table
            # in a non-existent database.
            #   MariaDB: raises ProgrammigError and returns 1146
            #   MySQL: raises OperationalError and returns 1049
            if using_maria_db:
                with pytest.raises(ProgrammingError) as e:
                    cursor.execute("SELECT foo from weewx_test_full.bar")
                assert get_error(e) == 1146
            else:
                with pytest.raises(OperationalError) as e:
                    cursor.execute("SELECT foo from weewx_test_full.bar")
                assert get_error(e) == 1049

    def test_select_nonexistent_table(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            cursor.execute("CREATE DATABASE weewx_test_full")
            cursor.execute("CREATE TABLE weewx_test_full.bar (col1 int, col2 int)")
            with pytest.raises(ProgrammingError) as e:
                cursor.execute("SELECT foo from weewx_test_full.fubar")
            assert get_error(e) == 1146

    def test_double_table_create(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            cursor.execute("CREATE DATABASE weewx_test_full")
            cursor.execute("CREATE TABLE weewx_test_full.bar (col1 int, col2 int)")
            with pytest.raises(OperationalError) as e:
                cursor.execute("CREATE TABLE weewx_test_full.bar (col1 int, col2 int)")
            assert get_error(e) == 1050

    def test_select_nonexistent_column(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            cursor.execute("CREATE DATABASE weewx_test_full")
            cursor.execute("CREATE TABLE weewx_test_full.bar (col1 int, col2 int)")
            with pytest.raises(OperationalError) as e:
                cursor.execute("SELECT foo from weewx_test_full.bar")
            assert get_error(e) == 1054

    def test_duplicate_key(self):
        with Cursor(user='weewx_full', password='weewx_full') as cursor:
            cursor.execute("CREATE DATABASE weewx_test_full")
            cursor.execute("CREATE TABLE weewx_test_full.test1 "
                           "( dateTime INTEGER NOT NULL PRIMARY KEY, col1 int, col2 int)")
            cursor.execute("INSERT INTO weewx_test_full.test1 "
                           "(dateTime, col1, col2) VALUES (1, 10, 20)")
            with pytest.raises(IntegrityError) as e:
                cursor.execute("INSERT INTO weewx_test_full.test1 (dateTime, col1, col2) "
                               "VALUES (1, 30, 40)")
            assert get_error(e) == 1062
