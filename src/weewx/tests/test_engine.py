#
#    Copyright (c) 2009-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test that the engine processes LOOP packets correctly.

This test runs the simulator, generating LOOP packets, then feeds them through the engine pipeline.
This tests how the packets are accumulated and turned into archive records."""

import logging
import os.path
import sys
import time

import configobj
import pytest

import weedb
import weeutil.logger
import weeutil.testing
import weeutil.weeutil
import weewx.drivers.simulator
import weewx.engine
import weewx.manager
from weeutil.weeutil import to_int

weewx.debug = 1

log = logging.getLogger(__name__)

os.environ['TZ'] = 'America/Los_Angeles'
time.tzset()

# The types to actually test:
TEST_TYPES = ['outTemp', 'inTemp', 'barometer', 'windSpeed']

# Find the configuration file. It's assumed to be in the same directory as me:
config_path = os.path.join(os.path.dirname(__file__), "simgen.conf")

# Read it in
try:
    config_dict = configobj.ConfigObj(config_path, file_error=True, encoding='utf-8')
except IOError:
    print("Unable to open configuration file %s" % config_path, file=sys.stderr)
    # Reraise the exception (this will eventually cause the program to exit)
    raise
except configobj.ConfigObjError:
    print("Error while parsing configuration file %s" % config_path, file=sys.stderr)
    raise

config_dict['Databases']['archive_sqlite']['root'] = weeutil.testing.get_test_dir()

weeutil.logger.setup('weetest_engine', config_dict)


@pytest.fixture(scope="module", autouse=True)
def set_up():
    first_ts, last_ts = _get_first_last(config_dict)

    try:
        with weewx.manager.open_manager_with_config(config_dict,
                                                    'wx_binding') as dbmanager:
            if dbmanager.firstGoodStamp() == first_ts and dbmanager.lastGoodStamp() == last_ts:
                print("\nDatabase does not need to be provisioned")
                return
    except weedb.OperationalError:
        pass

    engine = weewx.engine.StdEngine(config_dict)
    try:
        # This will generate the simulator data:
        engine.run()
    except weewx.StopNow:
        pass


def test_archive_data():
    global TEST_TYPES
    archive_interval = config_dict['StdArchive'].as_int('archive_interval')
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as archive:
        for record in archive.genBatchRecords():
            start_ts = record['dateTime'] - archive_interval
            # Calculate the average (throw away min and max):
            _, _, obs_avg = calc_stats(start_ts, record['dateTime'])
            for obs_type in TEST_TYPES:
                assert obs_avg[obs_type] == pytest.approx(record[obs_type])


def _get_first_last(config_dict):
    """Get the first and last archive record timestamps."""
    run_length = to_int(config_dict['Stopper']['run_length'])
    start_tt = time.strptime(config_dict['Simulator']['start'], "%Y-%m-%dT%H:%M")
    start_ts = time.mktime(start_tt)
    first_ts = start_ts + config_dict['StdArchive'].as_int('archive_interval')
    last_ts = start_ts + run_length * 3600.0
    return first_ts, last_ts


def calc_stats(start_ts, stop_ts):
    """Calculate the statistics directly from the simulator LOOP packet output."""
    global TEST_TYPES

    sim_start_tt = time.strptime(config_dict['Simulator']['start'], "%Y-%m-%dT%H:%M")
    sim_start_ts = time.mktime(sim_start_tt)

    simulator = weewx.drivers.simulator.Simulator(
        loop_interval=config_dict['Simulator'].as_int('loop_interval'),
        mode='generator',
        start_time=sim_start_ts,
        resume_time=start_ts)

    obs_sum = dict(zip(TEST_TYPES, len(TEST_TYPES) * (0,)))
    obs_min = dict(zip(TEST_TYPES, len(TEST_TYPES) * (None,)))
    obs_max = dict(zip(TEST_TYPES, len(TEST_TYPES) * (None,)))
    count = 0

    for packet in simulator.genLoopPackets():
        if packet['dateTime'] > stop_ts:
            break
        for obs_type in TEST_TYPES:
            obs_sum[obs_type] += packet[obs_type]
            obs_min[obs_type] = packet[obs_type] if obs_min[obs_type] is None \
                else min(obs_min[obs_type], packet[obs_type])
            obs_max[obs_type] = packet[obs_type] if obs_max[obs_type] is None \
                else max(obs_max[obs_type], packet[obs_type])
        count += 1

    obs_avg = {}
    for obs_type in obs_sum:
        obs_avg[obs_type] = obs_sum[obs_type] / count

    return obs_min, obs_max, obs_avg
