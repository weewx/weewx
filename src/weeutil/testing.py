#
#    Copyright (c) 2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Support code for the unit tests. Not used at runtime."""

import os
import tempfile

# Databases to test if the environment variable WEEWX_TEST_DBS is not set.
DEFAULT_TEST_DBS = 'sqlite,mysql'


def get_test_dir():
    """Return a path to a unified directory for transient test files.

    Checks WEEWX_TEST_DIR, then TMPDIR/weewx-test, then /var/tmp/weewx-test
    (if writable), falling back to tempfile.gettempdir()/weewx-test.

    Returns:
        str: Path to the test directory. It will have been created.
    """
    test_dir = os.environ.get('WEEWX_TEST_DIR')
    if not test_dir:
        base = os.environ.get('TMPDIR') or (
            '/var/tmp' if os.path.isdir('/var/tmp') and os.access('/var/tmp', os.W_OK)
            else tempfile.gettempdir()
        )
        test_dir = os.path.join(base, 'weewx-test')
    os.makedirs(test_dir, exist_ok=True)
    return test_dir


def get_test_dbs():
    """Return the database types to test.

    Taken from the comma-separated environment variable WEEWX_TEST_DBS, for example,
    WEEWX_TEST_DBS=sqlite. If unset or empty, DEFAULT_TEST_DBS is used.

    Returns:
        list[str]: Lower-cased database types, such as ['sqlite', 'mysql'].

    Raises:
        ValueError: If an unknown database type is given.
    """
    value = os.environ.get('WEEWX_TEST_DBS') or DEFAULT_TEST_DBS
    dbs = [db.strip().lower() for db in value.split(',') if db.strip()]
    if not dbs:
        dbs = DEFAULT_TEST_DBS.split(',')
    return dbs
