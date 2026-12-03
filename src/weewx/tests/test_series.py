#
#    Copyright (c) 2018-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Test weewx.xtypes.get_series"""

import functools
import os.path
import sys
import time

import pytest

import weewx
import weewx.accum
import weewx.manager
import weewx.units
import weewx.wxformulas
import weewx.xtypes
from parameters import start_ts, stop_ts, interval
from weeutil.weeutil import TimeSpan, intervalgen, isStartOfDay, startOfArchiveDay, \
    archiveWeekSpan, archiveMonthSpan, archiveYearSpan

month_start_tt = (2010, 3, 1, 0, 0, 0, 0, 0, -1)
month_stop_tt = (2010, 4, 1, 0, 0, 0, 0, 0, -1)
month_start_ts = time.mktime(month_start_tt)
month_stop_ts = time.mktime(month_stop_tt)

# We will be using the VaporPressure example, so include it in the path.
import weewx_data
example_dir = os.path.normpath(os.path.join(os.path.dirname(weewx_data.__file__), './examples'))
sys.path.append(example_dir)
# Now we can import it
import vaporpressure

# Register an instance of VaporPressure with the XTypes system:
weewx.xtypes.xtypes.insert(0, vaporpressure.VaporPressure())

# These are the expected results for March 2010
expected_daily_rain_sum = [0.00, 0.68, 0.60, 0.00, 0.00, 0.68, 0.60, 0.00, 0.00, 0.68, 0.60,
                           0.00, 0.00, 0.52, 0.76, 0.00, 0.00, 0.52, 0.76, 0.00, 0.00, 0.52,
                           0.76, 0.00, 0.00, 0.52, 0.76, 0.00, 0.00, 0.52, 0.76]

expected_daily_wind_avg = [(-1.39, 3.25), (11.50, 9.43), (11.07, -9.64), (-1.39, -3.03),
                           (-1.34, 3.29), (11.66, 9.37), (11.13, -9.76), (-1.35, -3.11),
                           (-1.38, 3.35), (11.68, 9.48), (11.14, -9.60), (-1.37, -3.09),
                           (-1.34, 3.24), (11.21, 9.78), (12.08, -9.24), (-1.37, -3.57),
                           (-1.35, 2.91), (10.70, 9.93), (12.07, -9.13), (-1.33, -3.50),
                           (-1.38, 2.84), (10.65, 9.82), (11.89, -9.21), (-1.38, -3.47),
                           (-1.34, 2.88), (10.83, 9.77), (11.97, -9.31), (-1.35, -3.54),
                           (-1.37, 2.93), (10.82, 9.88), (11.97, -9.16)]

expected_daily_wind_last = [(0.00, 10.00), (20.00, 0.00), (0.00, -10.00), (0.00, 0.00),
                            (0.00, 10.00), (20.00, 0.00), (0.00, -10.00), (0.00, 0.00),
                            (0.00, 10.00), (20.00, 0.00), (0.00, -10.00), (0.00, 0.00),
                            (0.00, 10.00), (19.94, 1.31), (0.70, -10.63), (-0.02, 0.00),
                            (-0.61, 9.33), (19.94, 1.31), (0.70, -10.63), (-0.02, 0.00),
                            (-0.61, 9.33), (19.94, 1.31), (0.70, -10.63), (-0.02, 0.00),
                            (-0.61, 9.33), (19.94, 1.31), (0.70, -10.63), (-0.02, 0.00),
                            (-0.61, 9.33), (19.94, 1.31), (0.70, -10.63)]

expected_vapor_pressures = [0.0520073, 0.0516470, None, 0.0532668, 0.0552850, 0.05816286]

expected_aggregate_vapor_pressures = [0.055149, 0.129672, 0.237951,
0.119360, 0.056989, 0.132742, 0.243272, 0.122225, 0.058057,
0.135910, 0.247049, 0.125180, 0.059585, 0.139177, 0.254400,
0.128229, 0.061610, 0.142546, 0.260214, 0.131372, 0.062795,
0.146019, 0.265056, 0.134614, 0.064481, 0.149599, 0.272360,
0.137955, 0.066375, 0.153287, 0.278700, 0.141398, 0.068018,
0.157087, 0.285946, 0.144946, 0.069872, 0.161000, 0.291929,
0.148600, 0.071219, 0.165029, 0.298826, 0.152363, 0.073761,
0.160523, 0.305915, 0.156237, 0.075798, 0.173446, 0.313201,
0.165839, 0.075824, 0.147956, 0.317273, 0.196129, 0.081152,
0.143451, 0.324886, 0.201073, 0.083410, 0.155730, 0.332704,
0.213269, 0.085737, 0.159784, 0.340730, 0.211378, 0.088133,
0.158981, 0.348968, 0.216745, 0.090601, 0.168239, 0.357420,
0.227137, 0.093142, 0.172644, 0.366089, 0.227917, 0.095758,
0.175668, 0.374980, 0.233727, 0.098449, 0.181817, 0.384094,
0.241287, 0.101217, 0.186589, 0.393435, 0.245808, 0.104063,
0.193312, 0.403006, 0.252083, 0.106989, 0.196515, 0.412808,
0.255773, 0.109996, 0.201672, 0.422845, 0.265111, 0.113085,
0.211803, 0.433119, 0.271868, 0.116258, 0.212382, 0.443632,
0.270881, 0.119515, 0.217938, 0.454387, 0.285878, 0.122858,
0.231103, 0.465384, 0.293134, 0.126288, 0.229461, 0.476626,
0.287182]


def test_get_series_archive_outTemp(config_dict):
    """Test a series of outTemp with no aggregation, run against the archive table."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.ArchiveTable.get_series('outTemp',
                                                   TimeSpan(start_ts, stop_ts),
                                                   db_manager)
        assert len(start_vec[0]) == (stop_ts - start_ts) / interval
        assert len(stop_vec[0]) == (stop_ts - start_ts) / interval
        assert len(data_vec[0]) == (stop_ts - start_ts) / interval


def test_get_series_daily_agg_rain_sum(config_dict):
    """Test a series of daily aggregated rain totals, run against the daily summaries"""
    # Calculate the total daily rain
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.DailySummaries.get_series('rain',
                                                     TimeSpan(month_start_ts, month_stop_ts),
                                                     db_manager,
                                                     'sum',
                                                     'day')
    # March has 30 days.
    assert len(start_vec[0]) == 30 + 1
    assert len(stop_vec[0]) == 30 + 1
    assert (["%.2f" % d for d in data_vec[0]], data_vec[1], data_vec[2]) \
           == (["%.2f" % d for d in expected_daily_rain_sum], 'inch', 'group_rain')

def test_get_series_archive_agg_rain_sum(config_dict):
    """Test a series of daily aggregated rain totals, run against the main archive table"""
    # Calculate the total daily rain
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.ArchiveTable.get_series('rain',
                                                   TimeSpan(month_start_ts, month_stop_ts),
                                                   db_manager,
                                                   'sum',
                                                   'day')
    # March has 30 days.
    assert len(start_vec[0]) == 30 + 1
    assert len(stop_vec[0]) == 30 + 1
    assert (["%.2f" % d for d in data_vec[0]], data_vec[1], data_vec[2]) \
                     == (["%.2f" % d for d in expected_daily_rain_sum], 'inch', 'group_rain')

def test_get_series_archive_windvec(config_dict):
    """Test a series of 'windvec', with no aggregation, run against the main archive table"""
    # Get a series of wind values
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.WindVec.get_series('windvec',
                                              TimeSpan(start_ts, stop_ts),
                                              db_manager)
    assert len(start_vec[0]) == (stop_ts - start_ts) / interval + 1
    assert len(stop_vec[0]) == (stop_ts - start_ts) / interval + 1
    assert len(data_vec[0]) == (stop_ts - start_ts) / interval + 1

def test_get_series_archive_agg_windvec_avg(config_dict):
    """Test a series of 'windvec', with 'avg' aggregation. This will exercise
    WindVec.get_series(0), which, in turn, will call WindVecDaily.get_aggregate() to get each
    individual aggregate value."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        # Get a series of wind values
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.WindVec.get_series('windvec',
                                              TimeSpan(month_start_ts, month_stop_ts),
                                              db_manager,
                                              'avg',
                                              24 * 3600)
    # March has 30 days.
    assert len(start_vec[0]) == 30 + 1
    assert len(stop_vec[0]) == 30 + 1
    assert (["(%.2f, %.2f)" % (x.real, x.imag) for x in data_vec[0]]) \
           == (["(%.2f, %.2f)" % (x[0], x[1]) for x in expected_daily_wind_avg])

def test_get_series_archive_agg_windvec_last(config_dict):
    """Test a series of 'windvec', with 'last' aggregation. This will exercise
    WindVec.get_series(), which, in turn, will call WindVec.get_aggregate() to get each
    individual aggregate value."""
    # Get a series of wind values
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.get_series('windvec',
                                      TimeSpan(month_start_ts, month_stop_ts),
                                      db_manager,
                                      'last',
                                      24 * 3600)
    # March has 30 days.
    assert len(start_vec[0]) == 30 + 1
    assert len(stop_vec[0]) == 30 + 1
    # The round(x, 2) + 0 is necessary to avoid 0.00 comparing different from -0.00.
    assert ["(%.2f, %.2f)" % (round(x.real, 2) + 0, round(x.imag, 2) + 0) for x in data_vec[0]] \
        == ["(%.2f, %.2f)" % (x[0], x[1]) for x in expected_daily_wind_last]

def test_get_aggregate_windvec_last(config_dict):
    """Test getting a windvec aggregation over a period that does not fall on midnight
    boundaries."""

    # This time span was chosen because it includes a null value.
    start_tt = (2010, 3, 2, 12, 0, 0, 0, 0, -1)
    start = time.mktime(start_tt)  # = 1267560000
    stop = start + 6 * 3600

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        # Double check that the null value is in there
        assert db_manager.getRecord(1267570800)['windSpeed'] is None

        # Get a simple 'avg' aggregation over this period
        val_t = weewx.xtypes.WindVec.get_aggregate('windvec',
                                                   TimeSpan(start, stop),
                                                   'avg',
                                                   db_manager)
    assert type(val_t[0]) is complex
    assert val_t[0].real == pytest.approx(15.37441)
    assert val_t[0].imag == pytest.approx(9.79138)
    assert val_t[1] == 'mile_per_hour'
    assert val_t[2] == 'group_speed'

def test_get_series_on_the_fly(config_dict):
    """Test a series of a user-defined type with no aggregation,
    run against the archive table."""

    # This time span was chosen because it includes a null for outTemp at 0330
    start_tt = (2010, 3, 2, 2, 0, 0, 0, 0, -1)
    stop_tt = (2010, 3, 2, 5, 0, 0, 0, 0, -1)
    start = time.mktime(start_tt) # == 1267524000
    stop = time.mktime(stop_tt)   # == 1267534800

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        # Make sure the null outTemp is in there
        assert db_manager.getRecord(1267529400)['outTemp'] is None

        start_vec, stop_vec, data_vec \
            = weewx.xtypes.get_series('vapor_p',
                                      TimeSpan(start, stop),
                                      db_manager)

    for actual, expected in zip(data_vec[0], expected_vapor_pressures):
        assert actual == pytest.approx(expected)
    assert data_vec[1] == 'inHg'
    assert data_vec[2] == 'group_pressure'

def test_get_aggregate_series_on_the_fly(config_dict):
    """Test a series of a user-defined type with aggregation, run against the archive table."""

    start_tt = (2010, 3, 1, 0, 0, 0, 0, 0, -1)
    stop_tt = (2010, 4, 1, 0, 0, 0, 0, 0, -1)
    start = time.mktime(start_tt)
    stop = time.mktime(stop_tt)

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.get_series('vapor_p',
                                      TimeSpan(start, stop),
                                      db_manager,
                                      aggregate_type='avg',
                                      aggregate_interval=6 * 3600)

    assert data_vec[0] == pytest.approx(expected_aggregate_vapor_pressures, abs=1e-6)
    assert data_vec[1] == 'inHg'
    assert data_vec[2] == 'group_pressure'

expected_outTemp_min = [-1.009915, -0.420894, 0.174177, 0.775124, 1.381767, 1.993927, 2.611423,
                        3.234072, 3.861688, 4.494087, 5.13108, 5.77248, 6.418095, 7.067735,
                        7.721207, 8.378318, 9.038872, 9.702674, 10.369528, 11.039235, 11.711598,
                        12.386417, 13.063491, 13.742621, 14.423606, 15.106242, 15.790329,
                        16.475664, 17.162042, 17.849262, 18.537119]

expected_outTemp_max = [39.283828, 39.875896, 40.315346, 41.077745, 41.687169, 42.30202,
                        42.922115, 43.547271, 44.177302, 44.812021, 45.451241, 46.094772,
                        46.742424, 47.394004, 48.04932, 48.708177, 49.370379, 50.035732,
                        50.704037, 51.375097, 52.048713, 52.724684, 53.402812, 54.082894,
                        54.76473, 55.448117, 56.132853, 56.818735, 57.50556, 58.193123,
                        58.881223]

expected_outTemp_count = [48, 47, 47, 48, 47, 47, 48, 47, 47, 48, 47, 47, 47, 46, 47, 47, 48,
                          47, 47, 48, 47, 47, 48, 47, 47, 48, 47, 47, 48, 47, 47]

expected_outTemp_not_null = [1] * 31

expected_outTemp_first = [3.062017, 3.650397, 4.244847, 4.84519, 5.451248, 6.062842, 6.67979,
                          7.301911, 7.929018, 8.560928, 7.757319, 9.838401, 10.483586, 11.132815,
                          15.450449, 16.107041, 16.767106, 17.430446, 18.096867, 18.766171,
                          19.438159, 20.112632, 20.78939, 21.468233, 22.148959, 22.831368,
                          23.515256, 24.200421, 24.88666, 25.573769, 26.261546]

expected_outTemp_last = [5.363008, 5.957333, 6.557555, 7.163496, 7.774976, 8.391815, 9.01383,
                         9.640835, 10.272646, 10.909076, 11.549935, 12.195034, 12.844181,
                         17.612037, 18.268555, 18.928549, 19.591823, 20.258182, 20.927428,
                         21.599362, 22.273785, 22.950497, 23.629299, 24.309988, 24.992364,
                         25.676223, 26.361363, 27.047582, 27.734676, 28.42244, 29.110673]

expected_outTemp_firsttime = [1267432200, 1267518600, 1267605000, 1267691400, 1267777800,
                              1267864200, 1267950600, 1268037000, 1268123400, 1268209800,
                              1268298000, 1268382600, 1268469000, 1268555400, 1268638200,
                              1268724600, 1268811000, 1268897400, 1268983800, 1269070200,
                              1269156600, 1269243000, 1269329400, 1269415800, 1269502200,
                              1269588600, 1269675000, 1269761400, 1269847800, 1269934200,
                              1270020600]

expected_outTemp_lasttime = [1267516800, 1267603200, 1267689600, 1267776000, 1267862400,
                             1267948800, 1268035200, 1268121600, 1268208000, 1268294400,
                             1268380800, 1268467200, 1268553600, 1268636400, 1268722800,
                             1268809200, 1268895600, 1268982000, 1269068400, 1269154800,
                             1269241200, 1269327600, 1269414000, 1269500400, 1269586800,
                             1269673200, 1269759600, 1269846000, 1269932400, 1270018800,
                             1270105200]

expected_outTemp_maxtime = [1267484400, 1267570800, 1267659000, 1267743600, 1267830000,
                            1267916400, 1268002800, 1268089200, 1268175600, 1268262000,
                            1268348400, 1268434800, 1268521200, 1268607600, 1268694000,
                            1268780400, 1268866800, 1268953200, 1269039600, 1269126000,
                            1269212400, 1269298800, 1269385200, 1269471600, 1269558000,
                            1269644400, 1269730800, 1269817200, 1269903600, 1269990000,
                            1270076400]

expected_outTemp_mintime = [1267441200, 1267527600, 1267614000, 1267700400, 1267786800,
                            1267873200, 1267959600, 1268046000, 1268132400, 1268218800,
                            1268305200, 1268391600, 1268478000, 1268564400, 1268650800,
                            1268737200, 1268823600, 1268910000, 1268996400, 1269082800,
                            1269169200, 1269255600, 1269342000, 1269428400, 1269514800,
                            1269601200, 1269687600, 1269774000, 1269860400, 1269946800,
                            1270033200]

expected_outTemp_diff = [0.588252, 0.594325, 0.600222, 0.605941, 0.61148, 0.616839, 0.622015,
                         0.627005, 0.631811, 0.63643, 0.640859, 0.645099, 0.649147, 4.767856,
                         0.656518, 0.659994, 0.663274, 0.666359, 0.669246, 0.671934, 0.674423,
                         0.676712, 0.678802, 0.680689, 0.682376, 0.683859, 0.68514, 0.686219,
                         0.687094, 0.687764, 0.688233]

expected_barometer_tderiv = [-0.04166667, -0.04166667, 0.04166667, 0.04166667, -0.04166667,
                             -0.04166667, 0.04166667, 0.04166667, -0.04166667, -0.04166667,
                             0.04166667, 0.04166667, -0.04166667, -0.04338517, 0.03885233,
                             0.04430258, -0.03885233, -0.04430258, 0.03885233, 0.04430258,
                             -0.03885233, -0.04430258, 0.03885233, 0.04430258, -0.03885233,
                             -0.04430258, 0.03885233, 0.04430258, -0.03885233, -0.04430258,
                             0.03885233]

@pytest.mark.parametrize('aggregate_type, obs_type, expected_values, expected_unit', [
    ('min', 'outTemp', expected_outTemp_min, ('degree_F', 'group_temperature')),
    ('max', 'outTemp', expected_outTemp_max, ('degree_F', 'group_temperature')),
    ('count', 'outTemp', expected_outTemp_count, ('count', 'group_count')),
    ('not_null', 'outTemp', expected_outTemp_not_null, ('boolean', 'group_boolean')),
    ('first', 'outTemp', expected_outTemp_first, ('degree_F', 'group_temperature')),
    ('last', 'outTemp', expected_outTemp_last, ('degree_F', 'group_temperature')),
    ('firsttime', 'outTemp', expected_outTemp_firsttime, ('unix_epoch', 'group_time')),
    ('lasttime', 'outTemp', expected_outTemp_lasttime, ('unix_epoch', 'group_time')),
    ('maxtime', 'outTemp', expected_outTemp_maxtime, ('unix_epoch', 'group_time')),
    ('mintime', 'outTemp', expected_outTemp_mintime, ('unix_epoch', 'group_time')),
    ('diff', 'outTemp', expected_outTemp_diff, ('degree_F', 'group_temperature')),
    ('tderiv', 'barometer', expected_barometer_tderiv, ('inHg_per_hour', 'group_pressurerate'))
])
def test_get_series_archive_agg(config_dict, aggregate_type, obs_type, expected_values,
                                        expected_unit):
    """Test a series of observation types with one day aggregations, run against the main archive
    table."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec \
            = weewx.xtypes.ArchiveTable.get_series(obs_type,
                                                   TimeSpan(month_start_ts, month_stop_ts),
                                                   db_manager,
                                                   aggregate_type,
                                                   24 * 3600)
    # March has 31 days.
    assert len(start_vec[0]) == 31
    assert len(stop_vec[0]) == 31
    assert len(data_vec[0]) == 31
    assert data_vec[0] == pytest.approx(expected_values, abs=1e-6)
    assert (data_vec[1], data_vec[2]) == expected_unit


def test_get_series_archive_agg_query_count(config_dict):
    """Regression test: a fast-path aggregated get_series() call should issue a small, constant
    number of SQL queries, not one per aggregation bucket."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        call_count = [0]
        orig_genSql = db_manager.genSql

        def counting_genSql(*args, **kwargs):
            call_count[0] += 1
            return orig_genSql(*args, **kwargs)

        db_manager.genSql = counting_genSql
        try:
            # Hourly aggregation over a month means about 744 buckets. The fast path should
            # issue only a handful of queries, not one per bucket.
            start_vec, stop_vec, data_vec \
                = weewx.xtypes.ArchiveTable.get_series('outTemp',
                                                       TimeSpan(month_start_ts, month_stop_ts),
                                                       db_manager,
                                                       'avg',
                                                       3600)
        finally:
            db_manager.genSql = orig_genSql

    assert len(data_vec[0]) > 100
    assert call_count[0] < 10


# Page spans used to exercise the paging logic of ArchiveTable.get_series(). A span of 1 second
# results in one bucket per page. A span of 5000 seconds is not a multiple of either the archive
# interval or the aggregation interval.
page_spans = [1, 3600, 5000, 24 * 3600, weewx.xtypes.ArchiveTable.series_page_span]


def _get_hourly_series(db_manager, obs_type, aggregate_type):
    return weewx.xtypes.ArchiveTable.get_series(obs_type,
                                                TimeSpan(month_start_ts, month_stop_ts),
                                                db_manager,
                                                aggregate_type,
                                                3600)


def _assert_series_equal(actual, expected):
    """
    Compares two sequences of value tuples for equality within a tolerance.

    Args:
        actual (list[tuple]): List of actual value tuples (value, unit, unit_group). The first
            element (value) is a series.
        expected (list[tuple]): List of expected value tuples (value, unit, unit_group). The first
            element (value) is a series.

    """
    # Compare the two lists, element by element
    for actual_vt, expected_vt in zip(actual, expected):
        # Compare the data series
        assert actual_vt[0] == pytest.approx(expected_vt[0], abs=1e-6)
        # Compare the unit
        assert actual_vt[1] == expected_vt[1]
        # Compare the unit group
        assert actual_vt[2] == expected_vt[2]


def _force_per_bucket(m):
    """Make ArchiveTable.get_series() calculate every bucket using get_aggregate()."""
    m.setattr(weewx.xtypes.ArchiveTable, '_fast_aggregate_types', set())
    m.setattr(weewx.xtypes.ArchiveTable, '_grouped_aggregate_types', set())


# The aggregate types of the fast path, to compare with the per-bucket fallback.
compared_types = sorted(weewx.xtypes.ArchiveTable._fast_aggregate_types
                        | weewx.xtypes.ArchiveTable._grouped_aggregate_types)


@pytest.mark.parametrize('obs_type', ['outTemp', 'rain', 'wind'])
@pytest.mark.parametrize('aggregate_type', compared_types)
def test_get_series_archive_agg_paged(config_dict, monkeypatch, obs_type, aggregate_type):
    """The paged fast path of ArchiveTable.get_series() must give the same results as the
    per-bucket fallback, no matter what the page span is."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        # First, get the reference results by forcing the per-bucket fallback.
        with monkeypatch.context() as m:
            _force_per_bucket(m)
            expected = _get_hourly_series(db_manager, obs_type, aggregate_type)
        # March has 31 days, less one hour for the DST change.
        assert len(expected[0][0]) == 31 * 24 - 1

        for page_span in page_spans:
            with monkeypatch.context() as m:
                m.setattr(weewx.xtypes.ArchiveTable, 'series_page_span', page_span)
                actual = _get_hourly_series(db_manager, obs_type, aggregate_type)
            _assert_series_equal(actual, expected)


@pytest.mark.parametrize('page_span', page_spans)
def test_get_series_archive_agg_page_bounds(config_dict, monkeypatch, page_span):
    """The number of queries issued by the paged fast path should be about the timespan divided
    by the page span, and no single query should return more than about a page of rows."""
    monkeypatch.setattr(weewx.xtypes.ArchiveTable, 'series_page_span', page_span)
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        row_counts = []
        orig_genSql = db_manager.genSql

        def counting_genSql(*args, **kwargs):
            row_counts.append(0)
            for row in orig_genSql(*args, **kwargs):
                row_counts[-1] += 1
                yield row

        db_manager.genSql = counting_genSql
        try:
            start_vec, stop_vec, data_vec = _get_hourly_series(db_manager, 'outTemp', 'avg')
        finally:
            db_manager.genSql = orig_genSql

    n_buckets = len(data_vec[0])
    assert n_buckets == 31 * 24 - 1
    # Each page holds a whole number of hourly buckets: just enough to span page_span seconds.
    buckets_per_page = max(1, -(-page_span // 3600))
    expected_pages = n_buckets / buckets_per_page
    assert expected_pages - 1 <= len(row_counts) <= expected_pages + 1
    # No single query returns more than a page of rows.
    assert max(row_counts) <= buckets_per_page * 3600 / interval + 1
    if page_span == 24 * 3600:
        assert 30 <= len(row_counts) <= 32


def test_gen_pages():
    """Test grouping buckets into pages."""
    buckets = [TimeSpan(t, t + 10) for t in range(0, 100, 10)]
    pages = list(weewx.xtypes.ArchiveTable._gen_pages(buckets, 25))
    assert pages == [buckets[0:3], buckets[3:6], buckets[6:9], buckets[9:10]]
    pages = list(weewx.xtypes.ArchiveTable._gen_pages(buckets, 1))
    assert pages == [[b] for b in buckets]
    pages = list(weewx.xtypes.ArchiveTable._gen_pages(buckets, 1000))
    assert pages == [buckets]
    assert list(weewx.xtypes.ArchiveTable._gen_pages([], 1000)) == []
    # A bucket of a different length starts a new page.
    buckets = [TimeSpan(0, 10), TimeSpan(10, 20), TimeSpan(20, 40), TimeSpan(40, 50),
               TimeSpan(50, 55)]
    pages = list(weewx.xtypes.ArchiveTable._gen_pages(buckets, 1000))
    assert pages == [buckets[0:2], buckets[2:3], buckets[3:4], buckets[4:5]]
    # So does a bucket of the same length that does not start where the last one stopped, be it
    # because the two overlap or because there is a gap.
    buckets = [TimeSpan(0, 10), TimeSpan(10, 20), TimeSpan(15, 25), TimeSpan(25, 35),
               TimeSpan(40, 50)]
    pages = list(weewx.xtypes.ArchiveTable._gen_pages(buckets, 1000))
    assert pages == [buckets[0:2], buckets[2:4], buckets[4:5]]


@pytest.mark.parametrize('obs_type', ['outTemp', 'wind'])
@pytest.mark.parametrize('aggregate_type',
                         sorted(weewx.xtypes.ArchiveTable._grouped_aggregate_types))
def test_get_series_archive_agg_dst(config_dict, monkeypatch, obs_type, aggregate_type):
    """Where DST begins, one of the 3-hour buckets is only 2 hours long. The buckets after it
    must still get the values of the per-bucket fallback."""
    def get_series():
        return weewx.xtypes.ArchiveTable.get_series(obs_type,
                                                    TimeSpan(month_start_ts, month_stop_ts),
                                                    db_manager,
                                                    aggregate_type,
                                                    3 * 3600)

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        with monkeypatch.context() as m:
            _force_per_bucket(m)
            expected = get_series()
        start_vec, stop_vec = expected[0][0], expected[1][0]
        assert sorted(set(b - a for a, b in zip(start_vec, stop_vec))) == [7200, 10800]
        _assert_series_equal(get_series(), expected)


@pytest.mark.parametrize('obs_type, aggregate_type', [('outTemp', 'avg'),
                                                      ('rain', 'sum'),
                                                      ('outTemp', 'first')])
def test_get_series_archive_agg_dst_overlap(config_dict, obs_type, aggregate_type):
    """Where DST begins, intervalgen() can yield two buckets of the same length that overlap. The
    two types of aggregation, 'first' by Python and the others by SQL, go wrong in different ways.
    Each bucket must get the value of get_aggregate(), up to the end of a page several days after
    the overlap, not only next to it."""
    # In the time zone of the tests, DST began on 14-Mar-2010, at 02:00. Buckets of 45 minutes
    # from 00:15 include one that stops at 03:30 PDT, and the next one starts at 03:15 PDT. So the
    # archive record of 03:30 belongs to both. The page span is a week, which covers the series.
    start = int(time.mktime((2010, 3, 14, 0, 15, 0, 0, 0, -1)))
    timespan = TimeSpan(start, start + 5 * 24 * 3600)
    buckets = list(intervalgen(timespan.start, timespan.stop, 2700))
    assert [second.start - first.stop for first, second in zip(buckets, buckets[1:])
            if second.start != first.stop] == [-900]

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec = weewx.xtypes.get_series(obs_type, timespan, db_manager,
                                                                aggregate_type, 2700)
        expected = [weewx.xtypes.get_aggregate(obs_type, bucket, aggregate_type, db_manager)[0]
                    for bucket in buckets]

    assert list(zip(start_vec[0], stop_vec[0])) == [tuple(bucket) for bucket in buckets]
    assert data_vec[0] == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize('aggregate_type', compared_types)
def test_get_series_archive_agg_empty(config_dict, monkeypatch, aggregate_type):
    """With buckets of 15 minutes, and an archive row every 30 minutes, every other bucket is
    empty. It must get the value of the per-bucket fallback."""
    def get_series():
        return weewx.xtypes.ArchiveTable.get_series('wind',
                                                    TimeSpan(month_start_ts,
                                                             month_start_ts + 7 * 24 * 3600),
                                                    db_manager,
                                                    aggregate_type,
                                                    900)

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        with monkeypatch.context() as m:
            _force_per_bucket(m)
            expected = get_series()
        _assert_series_equal(get_series(), expected)


def test_get_series_archive_agg_grouped(config_dict):
    """Where its SQL can aggregate, the database returns a row per bucket, rather than every
    archive row."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        row_count = [0]
        orig_genSql = db_manager.genSql

        def counting_genSql(*args, **kwargs):
            for row in orig_genSql(*args, **kwargs):
                row_count[0] += 1
                yield row

        db_manager.genSql = counting_genSql
        try:
            start_vec, stop_vec, data_vec = _get_hourly_series(db_manager, 'outTemp', 'avg')
        finally:
            db_manager.genSql = orig_genSql

    # An hour holds two archive rows.
    assert 0 < row_count[0] <= len(data_vec[0])


def test_get_series_archive_agg_whole_days(config_dict):
    """Buckets of a day come from the daily summaries, as with get_aggregate(). The summaries
    hold the extremes of the LOOP packets, which can fall between two archive records. One is
    simulated here, and the series must show it."""
    day_start = int(time.mktime((2010, 3, 10, 0, 0, 0, 0, 0, -1)))
    # Between the archive records of 03:00 and 03:30
    loop_time = day_start + 3 * 3600 + 1234
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        # Through a cursor: connection.execute() of weedb.sqlite commits at once, and the other
        # tests would see the change.
        with db_manager.connection.cursor() as cursor:
            db_manager.connection.begin()
            try:
                cursor.execute("UPDATE archive_day_outTemp SET max = 200.0, maxtime = ? "
                               "WHERE dateTime = ?", (loop_time, day_start))
                start_vec, stop_vec, data_vec \
                    = weewx.xtypes.ArchiveTable.get_series('outTemp',
                                                           TimeSpan(month_start_ts,
                                                                    month_stop_ts),
                                                           db_manager,
                                                           'maxtime',
                                                           24 * 3600)
            finally:
                db_manager.connection.rollback()

    assert start_vec[0][9] == day_start
    assert data_vec[0][9] == loop_time


@pytest.mark.parametrize('aggregate_type, loop_value', [('min', 0), ('max', 20)])
def test_get_series_archive_agg_short_bucket_is_stable(aggregate_type, loop_value):
    """A bucket shorter than a day comes from the archive table, so its value must not change when
    the next archive record arrives. A single get_aggregate() shows the daily summaries for that
    bucket as long as it ends on the last record in the database, then falls back to the archive
    table. So its value does change."""
    schema = [('dateTime', 'INTEGER NOT NULL PRIMARY KEY'), ('usUnits', 'INTEGER NOT NULL'),
              ('interval', 'INTEGER NOT NULL'), ('outTemp', 'REAL')]
    start = int(time.mktime((2024, 1, 1, 0, 0, 0, 0, 0, -1)))
    bucket = TimeSpan(start, start + 3600)
    timespan = TimeSpan(start, start + 2 * 3600)

    def new_record(timestamp):
        return {'dateTime': timestamp, 'usUnits': weewx.METRICWX, 'interval': 5, 'outTemp': 10}

    def get_first_value():
        return weewx.xtypes.get_series('outTemp', timespan, db_manager,
                                       aggregate_type, 3600)[2][0][0]

    # The archive record has an average of 10, so only its accumulator knows about 0 and 20.
    accumulator = weewx.accum.Accum(TimeSpan(start + 3300, start + 3600))
    for offset, temperature in [(3301, 0), (3599, 20)]:
        accumulator.addRecord({'dateTime': start + offset, 'usUnits': weewx.METRICWX,
                               'outTemp': temperature})

    with weewx.manager.DaySummaryManager.open_with_create({'driver': 'weedb.sqlite',
                                                           'database_name': ':memory:'},
                                                          schema=schema) as db_manager:
        db_manager.addRecord(new_record(start + 300), log_success=False)
        db_manager.addRecord(new_record(start + 3600), accumulator=accumulator, log_success=False)
        assert weewx.xtypes.get_aggregate('outTemp', bucket, aggregate_type,
                                          db_manager)[0] == loop_value
        before = get_first_value()

        db_manager.addRecord(new_record(start + 3900), log_success=False)
        assert weewx.xtypes.get_aggregate('outTemp', bucket, aggregate_type,
                                          db_manager)[0] == 10
        after = get_first_value()

    assert before == after == 10


def test_get_series_archive_agg_unknown_type(config_dict):
    """A type that is not in the database should fall back to the per-bucket loop, which
    raises UnknownAggregation because no XType can calculate it."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        with pytest.raises(weewx.UnknownAggregation):
            _get_hourly_series(db_manager, 'fooBar', 'avg')




def _reset_start(reset, ts, week_start=6):
    """Return the start of the cumulation period (the "reset mark") containing an archive time."""
    if reset == 'midnight':
        return startOfArchiveDay(ts)
    elif reset == 'week':
        return archiveWeekSpan(ts, week_start).start
    elif reset == 'month':
        return archiveMonthSpan(ts).start
    elif reset == 'year':
        return archiveYearSpan(ts).start
    raise ValueError(reset)


def _assert_cumulative(config_dict, obs_type, timespan, aggregate_interval,
                       cumulative_reset='midnight', week_start=6):
    """Get a cumulative series, and check that every value is the total of the type from the
    most recent reset mark before the bucket's stop (even if that is before the start of the
    requested timespan), up to that stop.

    Returns:
        tuple(ValueTuple, ValueTuple, ValueTuple): The series.
    """
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        start_vec, stop_vec, data_vec = weewx.xtypes.get_series(obs_type, timespan, db_manager,
                                                                'sum', aggregate_interval,
                                                                function='cumulative',
                                                                cumulative_reset=cumulative_reset,
                                                                week_start=week_start)
        sum_series = weewx.xtypes.get_series(obs_type, timespan, db_manager,
                                             'sum', aggregate_interval)
        expected = []
        for stop in stop_vec[0]:
            span = TimeSpan(_reset_start(cumulative_reset, stop, week_start), stop)
            expected.append(weewx.xtypes.get_aggregate(obs_type, span, 'sum',
                                                       db_manager)[0] or 0)

    assert (data_vec[1], data_vec[2]) == (sum_series[2][1], sum_series[2][2])
    assert len(start_vec[0]) == len(stop_vec[0]) == len(data_vec[0])
    # Nothing before the start of the requested timespan is returned
    assert all(stop > timespan[0] for stop in stop_vec[0])
    assert data_vec[0] == pytest.approx(expected, abs=1e-6)
    return start_vec, stop_vec, data_vec


def test_get_series_cumulative_whole_month(config_dict):
    """A cumulative rain series over a month restarts at zero on every midnight, and the value of
    the last bucket of a day is the total rain of that day."""
    start_vec, stop_vec, data_vec = _assert_cumulative(
        config_dict, 'rain', TimeSpan(month_start_ts, month_stop_ts), 3600)

    # March has 31 days, less one hour for the DST change.
    assert len(data_vec[0]) == 31 * 24 - 1
    assert (data_vec[1], data_vec[2]) == ('inch', 'group_rain')
    # Within a day, the series never decreases. Only a bucket that starts a new day can.
    for prev, curr, start in zip(data_vec[0], data_vec[0][1:], start_vec[0][1:]):
        if not isStartOfDay(start):
            assert curr >= prev
    # The buckets ending on midnight hold the daily totals.
    daily_totals = [value for stop, value in zip(stop_vec[0], data_vec[0])
                    if isStartOfDay(stop)]
    assert ["%.2f" % d for d in daily_totals] == ["%.2f" % d for d in expected_daily_rain_sum]


def test_get_series_cumulative_default_reset(config_dict):
    """The default reset is 'midnight'."""
    timespan = TimeSpan(month_start_ts, month_start_ts + 3 * 24 * 3600)
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        default = weewx.xtypes.get_series('rain', timespan, db_manager, 'sum', 3600,
                                          function='cumulative')
        daily = weewx.xtypes.get_series('rain', timespan, db_manager, 'sum', 3600,
                                        function='cumulative', cumulative_reset='midnight')
    assert default == daily


def test_get_series_cumulative_carry_in(config_dict):
    """When the window does not start on a reset mark, the total leading up to the start of the
    window is included, as if the series had started at the reset mark."""
    # The window begins at 22:00, in the middle of a rain event that spans midnight.
    start = int(time.mktime((2010, 3, 2, 22, 0, 0, 0, 0, -1)))
    stop = int(time.mktime((2010, 3, 3, 12, 0, 0, 0, 0, -1)))
    midnight = int(time.mktime((2010, 3, 3, 0, 0, 0, 0, 0, -1)))
    start_vec, stop_vec, data_vec = _assert_cumulative(config_dict, 'rain',
                                                       TimeSpan(start, stop), 3600)
    assert len(data_vec[0]) == 14
    assert start_vec[0][0] == start

    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        carry = weewx.xtypes.get_aggregate('rain', TimeSpan(start - 22 * 3600, start), 'sum',
                                           db_manager)[0]
        first_sum = weewx.xtypes.get_series('rain', TimeSpan(start, start + 3600), db_manager,
                                            'sum', 3600)[2][0][0]
        through_midnight = weewx.xtypes.get_aggregate('rain',
                                                      TimeSpan(start - 22 * 3600, midnight),
                                                      'sum', db_manager)[0]
        next_sum = weewx.xtypes.get_series('rain', TimeSpan(midnight, midnight + 3600),
                                           db_manager, 'sum', 3600)[2][0][0]
    # Make sure that this test actually tests something: rain fell before the window, in the
    # window, and again after midnight.
    assert carry > 0
    assert first_sum > 0
    assert next_sum > 0
    # The first value includes the rain that fell before the window.
    assert data_vec[0][0] == pytest.approx(carry + first_sum, abs=1e-6)
    # The bucket that ends on midnight closes the previous day. The next bucket restarts the total.
    i = stop_vec[0].index(midnight)
    assert data_vec[0][i] == pytest.approx(through_midnight, abs=1e-6)
    assert data_vec[0][i + 1] == pytest.approx(next_sum, abs=1e-6)


def test_get_series_cumulative_start_inside_bucket(config_dict):
    """If the start of the window falls inside a bucket, the first bucket is the one that
    contains it, and it includes everything since the reset mark."""
    start = int(time.mktime((2010, 3, 2, 22, 30, 0, 0, 0, -1)))
    stop = int(time.mktime((2010, 3, 3, 1, 30, 0, 0, 0, -1)))
    midnight = int(time.mktime((2010, 3, 3, 0, 0, 0, 0, 0, -1)))

    start_vec, stop_vec, data_vec = _assert_cumulative(config_dict, 'rain', TimeSpan(start, stop),
                                                       3600)

    assert start_vec[0][0] == start - 1800
    assert stop_vec[0][0] == start + 1800
    assert stop_vec[0] == [start + 1800, midnight, midnight + 3600, stop]


@pytest.mark.parametrize('cumulative_reset, week_start, first_day_count', [
    ('midnight', 6, 0),
    ('week', 6, 3),     # Sunday 2010-03-07 is the start of the week
    ('week', 0, 2),     # Monday 2010-03-08 is the start of the week
    ('month', 6, 9),    # 2010-03-01
    ('year', 6, None),  # 2010-01-01
])
def test_get_series_cumulative_reset(config_dict, cumulative_reset, week_start, first_day_count):
    """Test the different cumulative reset marks, using daily buckets. The window starts on 2010-03-10,
    a Wednesday, which is not a reset mark except for 'midnight'."""
    start = int(time.mktime((2010, 3, 10, 0, 0, 0, 0, 0, -1)))
    stop = int(time.mktime((2010, 3, 25, 0, 0, 0, 0, 0, -1)))
    start_vec, stop_vec, data_vec = _assert_cumulative(config_dict, 'rain', TimeSpan(start, stop),
                                                       24 * 3600, cumulative_reset, week_start)
    assert len(data_vec[0]) == 15
    if cumulative_reset == 'midnight':
        # Every value is the rain of its own day
        assert data_vec[0] == pytest.approx(expected_daily_rain_sum[9:24], abs=0.006)
    elif first_day_count is not None:
        # The first value includes the days from the reset mark through 2010-03-10
        assert data_vec[0][0] == pytest.approx(sum(expected_daily_rain_sum[9 - first_day_count:10]),
                                               abs=0.05)
    if cumulative_reset in ('week', 'month'):
        # The total restarts at the reset mark, if there is one in the window
        drops = [i for i in range(1, len(data_vec[0])) if data_vec[0][i] < data_vec[0][i - 1]]
        # The 15 day window holds two week boundaries, and no month boundary.
        assert len(drops) == (2 if cumulative_reset == 'week' else 0)


def test_get_series_cumulative_year(config_dict):
    """With a cumulative reset of 'year', the total at the start of the window includes everything
    since the start of the year."""
    start = int(time.mktime((2010, 3, 10, 0, 0, 0, 0, 0, -1)))
    stop = int(time.mktime((2010, 3, 12, 0, 0, 0, 0, 0, -1)))
    year_start = int(time.mktime((2010, 1, 1, 0, 0, 0, 0, 0, -1)))
    start_vec, stop_vec, data_vec = _assert_cumulative(config_dict, 'rain', TimeSpan(start, stop),
                                                       24 * 3600, 'year')
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        total = weewx.xtypes.get_aggregate('rain', TimeSpan(year_start, start + 24 * 3600), 'sum',
                                           db_manager)[0]
    assert data_vec[0][0] == pytest.approx(total, abs=1e-6)


def test_get_series_cumulative_null(config_dict):
    """A bucket without data does not change the running total, and does not make it null."""
    # This time span includes a null for outTemp at 0330. Type outTemp is not a meaningful
    # one to accumulate, but it does have a null.
    start = int(time.mktime((2010, 3, 2, 2, 0, 0, 0, 0, -1)))
    stop = int(time.mktime((2010, 3, 2, 5, 0, 0, 0, 0, -1)))
    null_ts = 1267529400
    start_vec, stop_vec, data_vec = _assert_cumulative(config_dict, 'outTemp',
                                                       TimeSpan(start, stop), 1800)
    assert None not in data_vec[0]
    i = stop_vec[0].index(null_ts)
    assert data_vec[0][i] == pytest.approx(data_vec[0][i - 1], abs=1e-6)
    assert data_vec[0][i + 1] > data_vec[0][i]


def test_get_series_cumulative_unknown_function(config_dict):
    """Cumulative only handles the function 'cumulative'."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        for function in (None, 'sum', 'avg'):
            with pytest.raises(weewx.UnknownAggregation):
                weewx.xtypes.Cumulative().get_series('rain',
                                                     TimeSpan(month_start_ts, month_stop_ts),
                                                     db_manager,
                                                     'sum',
                                                     3600,
                                                     function=function)


def test_get_series_cumulative_unknown_reset(config_dict):
    """An unknown reset raises a ValueError."""
    with weewx.manager.open_manager_with_config(config_dict, 'wx_binding') as db_manager:
        with pytest.raises(ValueError):
            weewx.xtypes.get_series('rain', TimeSpan(month_start_ts, month_stop_ts), db_manager,
                                    'sum', 3600, function='cumulative', cumulative_reset='fortnight')
