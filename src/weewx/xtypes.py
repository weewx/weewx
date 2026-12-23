#
#    Copyright (c) 2019-2026 Tom Keffer <tkeffer@gmail.com>
#    Copyright (c) 2026 Manuel Hilgert <hilman2@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""User-defined extensions to the WeeWX type system"""

import datetime
import logging
import time
import math

import weedb
import weeutil.weeutil
import weewx
import weewx.accum
import weewx.units
import weewx.wxformulas
from weeutil.weeutil import isStartOfDay, to_float, to_int, TimeSpan
from weewx.units import ValueTuple

log = logging.getLogger(__name__)

# A list holding the type extensions. Each entry should be a subclass of XType, defined below.
xtypes = []


class XType:
    """Base class for extensions to the WeeWX type system."""

    def get_scalar(self, obs_type, record, db_manager=None, **option_dict):
        """Calculate a scalar.

        Args:
            obs_type (str): The name of the XType
            record (dict): The current record.
            db_manager(weewx.manager.Manager|None): An open database manager
            option_dict(dict): A dictionary containing optional values

        Returns:
            ValueTuple: The value of the xtype as a ValueTuple

        Raises:
            weewx.UnknownType: If the type `obs_type` is unknown to the function.
            weewx.CannotCalculate: If the type is known to the function, but all the information
                necessary to calculate the type is not there.
        """
        raise weewx.UnknownType

    def get_series(self, obs_type, timespan, db_manager, aggregate_type=None,
                   aggregate_interval=None, **option_dict):
        """Calculate a series, possibly with aggregation. Specializing versions should raise...

        - an exception of type `weewx.UnknownType`, if the type `obs_type` is unknown to the
          function.
        - an exception of type `weewx.CannotCalculate` if the type is known to the function, but
          all the information necessary to calculate the series is not there.

        Args:
            obs_type (str): The name of the XType
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the series
                is to be calculated.
            db_manager (weewx.manager.Manager): An open database manager
            aggregate_type (str|None): The type of aggregation to be used, if any
            aggregate_interval (float|int|str): The aggregation interval, if aggregation is used
            option_dict(dict): A dictionary containing optional values

        Returns:
            tuple[ValueTuple, ValueTuple, ValueTuple]: A 3-way tuple of
                (start times, stop times, data values), all as ValueTuples.

                - The start and stop times are lists of `int|float` with unit 'unix_epoch'
                  and unit group 'group_time'.
                - The data values are a list of `int|float|bool|None` in the unit and
                  unit group of the observation type.

        Raises:
            weewx.UnknownType: If `obs_type` is not in the archive table.
            weewx.UnknownAggregation: If the requested aggregation is not supported.
            weewx.UnsupportedFeature: If the unit system changes within the series.
        """
        raise weewx.UnknownType

    def get_aggregate(self, obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Calculate an aggregation. Specializing versions should raise...
        
        - an exception of type `weewx.UnknownType`, if the type `obs_type` is unknown to the
          function.
        - an exception of type `weewx.UnknownAggregation` if the aggregation type `aggregate_type` 
          is unknown to the function.
        - an exception of type `weewx.CannotCalculate` if the type is known to the function, but
          all the information necessary to calculate the type is not there.

        Args:
            obs_type (str): The name of the XType
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the
                aggregation is to be calculated.
            aggregate_type (str): The type of aggregation to be done.
            db_manager (weewx.manager.Manager): An open database manager
            option_dict(dict): A dictionary containing optional values
          """
        raise weewx.UnknownAggregation

    def shut_down(self):
        """Opportunity to do any clean up."""
        pass


# ##################### Retrieval functions ###########################

def get_scalar(obs_type, record, db_manager=None, **option_dict):
    """Return a scalar value

    Args:
        obs_type (str): The name of the XType
        record (dict): The current record.
        db_manager (weewx.manager.Manager|None): An open database manager
        option_dict (dict): A dictionary containing optional values

    Returns:
        ValueTuple: The value of the xtype as a ValueTuple

    Raises:
        weewx.UnknownType: If none of the registered XTypes recognizes `obs_type`.
    """

    # Search the list, looking for a get_scalar() method that does not raise an UnknownType
    # exception
    for xtype in xtypes:
        try:
            # Try this function. Be prepared to catch the TypeError exception if it is a legacy
            # style XType that does not accept kwargs.
            try:
                return xtype.get_scalar(obs_type, record, db_manager, **option_dict)
            except TypeError:
                # We likely have a legacy style XType, so try calling it again, but this time
                # without the kwargs.
                return xtype.get_scalar(obs_type, record, db_manager)
        except weewx.UnknownType:
            # This function does not know about the type. Move on to the next one.
            pass
    # None of the functions worked.
    raise weewx.UnknownType(obs_type)


def get_series(obs_type, timespan, db_manager, aggregate_type=None, aggregate_interval=None,
               **option_dict):
    """Return a series (aka vector) of, possibly aggregated, values.

    Args:
        obs_type (str): The name of the XType
        timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the series is
            to be calculated.
        db_manager (weewx.manager.Manager): An open database manager
        aggregate_type (str|None): The type of aggregation to be used, if any
        aggregate_interval (float|int|str): The aggregation interval, if aggregation is used
        option_dict (dict): A dictionary containing optional values

    Returns:
        tuple(ValueTuple, ValueTuple, ValueTuple): A 3-way tuple containing the start times,
            the stop times, and the data values, all as ValueTuples.
    """

    # Search the list, looking for a get_series() method that does not raise an UnknownType or
    # UnknownAggregation exception
    for xtype in xtypes:
        try:
            # Try this function. Be prepared to catch the TypeError exception if it is a legacy
            # style XType that does not accept kwargs.
            try:
                return xtype.get_series(obs_type, timespan, db_manager, aggregate_type,
                                        aggregate_interval, **option_dict)
            except TypeError:
                # We likely have a legacy style XType, so try calling it again, but this time
                # without the kwargs.
                return xtype.get_series(obs_type, timespan, db_manager, aggregate_type,
                                        aggregate_interval)
        except (weewx.UnknownType, weewx.UnknownAggregation):
            # This function does not know about the type and/or aggregation.
            # Move on to the next one.
            pass
    # None of the functions worked. Raise an exception with a hopefully helpful error message.
    if aggregate_type:
        msg = "'%s' or '%s'" % (obs_type, aggregate_type)
    else:
        msg = obs_type
    raise weewx.UnknownType(msg)


def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
    """Calculate an aggregation over a timespan

    Args:
        obs_type (str): The name of the XType
        timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the aggregation
            is to be calculated.
        aggregate_type (str): The type of aggregation to be done.
        db_manager (weewx.manager.Manager): An open database manager
        option_dict (dict): A dictionary containing optional values

    Returns:
        ValueTuple: The result of the aggregation.
    """
    # Search the list, looking for a get_aggregate() method that does not raise an
    # UnknownAggregation exception
    for xtype in xtypes:
        try:
            # Try this function. It will raise an exception if it doesn't know about the type of
            # aggregation.
            return xtype.get_aggregate(obs_type, timespan, aggregate_type, db_manager,
                                       **option_dict)
        except (weewx.UnknownType, weewx.UnknownAggregation):
            pass
    raise weewx.UnknownAggregation("%s('%s')" % (aggregate_type, obs_type))


def has_data(obs_type, timespan, db_manager):
    """Search the list, looking for a version that has data.
    Args:
        obs_type(str): The name of a potential xtype
        timespan(weeutil.weeutil.TimeSpan|tuple[float|int, float|int]): A two-way tuple (start time, stop time)
        db_manager(weewx.manager.Manager|None): An open database manager
    Returns:
        bool: True if there is non-null xtype data in the timespan. False otherwise.
    """
    for xtype in xtypes:
        try:
            # Try this function. It will raise an exception if it doesn't know about the type of
            # aggregation.
            vt = xtype.get_aggregate(obs_type, timespan, 'not_null', db_manager)
            # Check to see if we found a non-null value. Otherwise, keep going.
            return bool(vt[0])
        except (weewx.UnknownType, weewx.UnknownAggregation):
            pass
        except weewx.CannotCalculate:
            # Function get_aggregate() should not raise CannotCalculate.
            # But, catch it just in case.
            return False
    # Tried all the  get_aggregates() and didn't find a non-null value. Either it doesn't exist,
    # or doesn't have any data
    return False


#
# ######################## Class ArchiveTable ##############################
#

class ArchiveTable(XType):
    """Calculate types and aggregates directly from the archive table"""

    @staticmethod
    def get_series(obs_type, timespan, db_manager, aggregate_type=None, aggregate_interval=None,
                   **option_dict):
        """Get a series from the main archive database.

        For series without aggregation, return it straight from the database.

        For series with aggregation, the requested time span is split into aggregation buckets,
        each aggregate_interval long. The buckets are then calculated in one of three ways. The
        first two are paged "fast paths", and the third is the fallback.

        1. Paged, database-side aggregation (_gen_grouped_aggregates)
            - Used when the aggregation interval is shorter than a day and the aggregate type is
            simple, such as 'sum' or 'max'. It can also be used by 'vecdir' and 'vecavg', provided
            that the database supports math functions.
            - Consecutive aggregation buckets are grouped into pages of about `series_page_span`
            (7 days) each.
            - The aggregation for each page is then done by the database in one query.
        2. Paged, in-memory aggregation (_gen_scalar_aggregates)
            - Used when the bucket is shorter than a day and the type is in _fast_aggregate_types
            but not handled by method 1. That is aggregation types 'first', 'last', 'maxtime',
            'mintime' and 'not_null'.
            - Pages are formed the same way, at about 7 days each.
            - Each page fetches the raw archive rows in one query, ordered by dateTime.
            - The aggregation value is then computed in memory.
        3. Fallback: one get_aggregate() call per bucket
            - Used when:
                o the bucket is a day or longer. This allows get_aggregate() to use the daily
                summaries if possible;
                o the aggregate type isn't supported by the fast paths (e.g. diff, tderiv, gustdir);
                o the type isn't a real database column (e.g. windvec, or a type calculated by
                XType).
            - In these cases, the aggregation goes through the generic xtypes.get_aggregate()
            algorithm. It is the slowest approach, but the most general.

        Args:
            obs_type (str): The type to be calculated.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over
                which the series is to be calculated.
            db_manager (weewx.manager.Manager): An open database manager.
            aggregate_type (str|None): The type of aggregation to be used, if any.
            aggregate_interval (float|int|str): The aggregation interval, if aggregation is used.
            option_dict (dict): A dictionary containing optional values.

        Returns:
            tuple(ValueTuple, ValueTuple, ValueTuple): A 3-way tuple containing the start times,
                the stop times, and the data values, all as ValueTuples.
        """

        startstamp, stopstamp = timespan
        start_vec = list()
        stop_vec = list()
        data_vec = list()

        if aggregate_type:
            # Return a series with aggregation
            unit, unit_group = None, None

            # Precompute the time span of each aggregation bucket, applying the same
            # first_timestamp/last_timestamp skip logic used by the (possible) fallback, per-bucket
            # loop below.
            buckets = []
            for stamp in weeutil.weeutil.intervalgen(startstamp, stopstamp, aggregate_interval):
                if db_manager.first_timestamp is None or stamp[1] <= db_manager.first_timestamp:
                    continue
                if db_manager.last_timestamp is None or stamp[0] >= db_manager.last_timestamp:
                    break
                buckets.append(stamp)

            use_fast_path = False
            # Find an appropriate fast path algorithm for this aggregation, or None if it cannot
            # be done. Variable `gen_aggregates` will be a generator function
            gen_aggregates = ArchiveTable._get_fast_path(obs_type, aggregate_type,
                                                         aggregate_interval, db_manager)
            if gen_aggregates:
                # Fast path possible: calculate the series in pages (each page being a run of
                # consecutive aggregation buckets spanning about ArchiveTable.series_page_span
                # seconds), one query per page. The database either aggregates the page itself, or
                # returns its rows to be aggregated in memory. Either strategy uses only a handful
                # of queries, while keeping memory use bounded. The call returns an appropriate
                # generator object.
                agg_gen = gen_aggregates(obs_type, aggregate_type, buckets, db_manager,
                                         ArchiveTable.series_page_span)
                std_unit_system = None
                # Consume the generator object. If obs_type is not a literal column in the archive
                # table (for example, it's a vector type such as 'windvec', or a type calculated
                # on-the-fly by another XType), a weewx.UnknownType exception will be raised. Be
                # ready to catch it, then fall back to the per-bucket loop below, which uses the
                # generic get_aggregate() dispatcher to find an XType that can calculate it.
                try:
                    for stamp, value, std_unit_system in agg_gen:
                        start_vec.append(stamp[0])
                        stop_vec.append(stamp[1])
                        data_vec.append(value)
                    # We succeeded.
                    use_fast_path = True
                    unit, unit_group = weewx.units.getStandardUnitType(std_unit_system, obs_type,
                                                                       aggregate_type)
                except weewx.UnknownType:
                    # The type does not exist in the database. We can't use the page algorithm.
                    pass

            if not use_fast_path:
                # Fall back to an algorithm that does a query for each aggregation bucket.
                # Slow, but reliable.
                for stamp in buckets:
                    try:
                        # Get the aggregate as a ValueTuple
                        agg_vt = get_aggregate(obs_type, stamp, aggregate_type, db_manager,
                                               **option_dict)
                    except weewx.CannotCalculate:
                        # Function get_aggregate() should not raise CannotCalculate. But, just
                        # in case, catch it and convert to None.
                        agg_vt = ValueTuple(None, unit, unit_group)
                    if unit:
                        # Make sure units are consistent so far.
                        if agg_vt[1] is not None and (unit != agg_vt[1] or unit_group != agg_vt[2]):
                            raise weewx.UnsupportedFeature("Cannot change units within a series.")
                    else:
                        unit, unit_group = agg_vt[1], agg_vt[2]
                    start_vec.append(stamp[0])
                    stop_vec.append(stamp[1])
                    data_vec.append(agg_vt[0])

        else:

            # No aggregation
            sql_str = "SELECT dateTime, %s, usUnits, interval FROM %s " \
                      "WHERE dateTime > ? AND dateTime <= ?" % (obs_type, db_manager.table_name)

            std_unit_system = None

            # Hit the database. It's possible the type is not in the database, so be prepared
            # to catch a NoColumnError:
            try:
                for record in db_manager.genSql(sql_str, (startstamp, stopstamp)):

                    # Unpack the record
                    timestamp, value, unit_system, interval = record

                    if std_unit_system:
                        if std_unit_system != unit_system:
                            raise weewx.UnsupportedFeature("Unit type cannot change "
                                                           "within an aggregation interval.")
                    else:
                        std_unit_system = unit_system
                    start_vec.append(timestamp - interval * 60)
                    stop_vec.append(timestamp)
                    data_vec.append(value)
            except weedb.NoColumnError:
                # The sql type doesn't exist. Convert to an UnknownType error
                raise weewx.UnknownType(obs_type)

            unit, unit_group = weewx.units.getStandardUnitType(std_unit_system, obs_type,
                                                               aggregate_type)

        return (ValueTuple(start_vec, 'unix_epoch', 'group_time'),
                ValueTuple(stop_vec, 'unix_epoch', 'group_time'),
                ValueTuple(data_vec, unit, unit_group))

    # Set of SQL statements to be used for calculating aggregates from the main archive table.
    agg_sql_dict = {
        'diff': "SELECT (b.%(sql_type)s - a.%(sql_type)s) FROM %(table_name)s a, %(table_name)s b "
                "WHERE b.dateTime = (SELECT MAX(dateTime) FROM %(table_name)s "
                "WHERE dateTime >= %(start)s AND dateTime <= %(stop)s "
                "AND %(sql_type)s IS NOT NULL) "
                "AND a.dateTime = (SELECT MIN(dateTime) FROM %(table_name)s "
                "WHERE dateTime >= %(start)s AND dateTime <= %(stop)s "
                "AND %(sql_type)s IS NOT NULL);",
        'first': "SELECT %(sql_type)s FROM %(table_name)s "
                 "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                 "AND %(sql_type)s IS NOT NULL ORDER BY dateTime ASC LIMIT 1",
        'firsttime': "SELECT MIN(dateTime) FROM %(table_name)s "
                     "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                     "AND %(sql_type)s IS NOT NULL",
        'last': "SELECT %(sql_type)s FROM %(table_name)s "
                "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                "AND %(sql_type)s IS NOT NULL ORDER BY dateTime DESC LIMIT 1",
        'lasttime': "SELECT MAX(dateTime) FROM %(table_name)s "
                    "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                    "AND %(sql_type)s IS NOT NULL",
        'maxtime': "SELECT dateTime FROM %(table_name)s "
                   "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                   "AND %(sql_type)s IS NOT NULL "
                   "ORDER BY %(sql_type)s DESC, dateTime ASC LIMIT 1",
        'mintime': "SELECT dateTime FROM %(table_name)s "
                   "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                   "AND %(sql_type)s IS NOT NULL "
                   "ORDER BY %(sql_type)s ASC, dateTime ASC LIMIT 1",
        'not_null': "SELECT 1 FROM %(table_name)s "
                    "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                    "AND %(sql_type)s IS NOT NULL LIMIT 1",
        'tderiv': "SELECT (b.%(sql_type)s - a.%(sql_type)s) / NULLIF(b.dateTime-a.dateTime, 0) "
                  "FROM %(table_name)s a, %(table_name)s b "
                  "WHERE b.dateTime = (SELECT MAX(dateTime) FROM %(table_name)s "
                  "WHERE dateTime >= %(start)s AND dateTime <= %(stop)s "
                  "AND %(sql_type)s IS NOT NULL) "
                  "AND a.dateTime = (SELECT MIN(dateTime) FROM %(table_name)s "
                  "WHERE dateTime >= %(start)s AND dateTime <= %(stop)s "
                  "AND %(sql_type)s IS NOT NULL);",
        'gustdir': "SELECT windGustDir FROM %(table_name)s "
                   "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                   "ORDER BY windGust DESC limit 1",
        # Aggregations 'vecdir' and 'vecavg' require built-in math functions,
        # which were introduced in sqlite v3.35.0, 12-Mar-2021. If they don't exist, then
        # weewx will raise an exception of type "weedb.OperationalError".
        'vecdir': "SELECT SUM(interval * windSpeed * COS(RADIANS(90 - windDir))), "
                  "       SUM(interval * windSpeed * SIN(RADIANS(90 - windDir))) "
                  "FROM %(table_name)s "
                  "WHERE dateTime > %(start)s AND dateTime <= %(stop)s ",
        'vecavg': "SELECT SUM(interval * windSpeed * COS(RADIANS(90 - windDir))), "
                  "       SUM(interval * windSpeed * SIN(RADIANS(90 - windDir))), "
                  "       SUM(interval) "
                  "FROM %(table_name)s "
                  "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                  "AND windSpeed is not null"
    }

    # A derivative changes the physical dimension, so retaining the observation's
    # unit would give incorrect report conversions and labels. SQL divides by
    # seconds; hourly result units therefore require a factor of 3600.
    tderiv_dict = {
        'group_energy': ('group_power', {
            'watt_second': ('watt', 1),
            'watt_hour': ('watt', 3600),
            'kilowatt_hour': ('kilowatt', 3600),
            'mega_joule': ('watt', 1000000),
        }),
        'group_distance': ('group_speed', {
            'meter': ('meter_per_second', 1),
            'km': ('km_per_hour', 3600),
            'mile': ('mile_per_hour', 3600),
            'astronomical_unit': ('meter_per_second', 149597870700),
        }),
        'group_rain': ('group_rainrate', {
            'mm': ('mm_per_hour', 3600),
            'cm': ('cm_per_hour', 3600),
            'inch': ('inch_per_hour', 3600),
        }),
        'group_pressure': ('group_pressurerate', {
            'mbar': ('mbar_per_hour', 3600),
            'hPa': ('hPa_per_hour', 3600),
            'kPa': ('kPa_per_hour', 3600),
            'mmHg': ('mmHg_per_hour', 3600),
            'inHg': ('inHg_per_hour', 3600),
        }),
    }

    valid_aggregate_types = {'sum', 'count', 'avg', 'max', 'min'}.union(agg_sql_dict.keys())

    # noinspection Annotator
    simple_agg_sql = "SELECT %(aggregate_type)s(%(sql_type)s) FROM %(table_name)s " \
                     "WHERE dateTime > %(start)s AND dateTime <= %(stop)s " \
                     "AND %(sql_type)s IS NOT NULL"

    # The following aggregate types can be calculated with a few paged queries followed by in-memory
    # aggregation (instead of one query per aggregation bucket). Types 'diff' and 'tderiv' are
    # deliberately excluded because they are inclusive on the left, while all other aggregation
    # types are exclusive, thus breaking the model. This simplifies the code, at the cost of
    # slower queries for these seldom-used aggregation types.

    _fast_aggregate_types = {
        'sum', 'count', 'avg', 'min', 'max', 'first', 'last',
        'firsttime', 'lasttime', 'maxtime', 'mintime', 'not_null',
    }

    # The following aggregate types can be calculated by the database itself, one page at a time,
    # using the SQL of get_aggregate() plus a GROUP BY. Then the database returns a row per
    # bucket, instead of every archive row in the page.
    _grouped_aggregate_types = {
        'sum', 'count', 'avg', 'min', 'max', 'firsttime', 'lasttime', 'vecdir', 'vecavg',
    }

    # When calculating an aggregated series using the fast path, archive rows are fetched in
    # pages, each covering about this many seconds. This bounds the memory used.
    series_page_span = 7 * 24 * 3600

    @staticmethod
    def _get_fast_path(obs_type, aggregate_type, aggregate_interval, db_manager):
        """Choose which strategy to use to calculate an aggregated series a page at a time.

        Args:
            obs_type (str): The type to be aggregated.
            aggregate_type (str): The type of aggregation.
            aggregate_interval (int|float|str): The length of an aggregation bucket.
            db_manager (weewx.manager.Manager): An open database manager.

        Returns:
            Callable|None: Either `_gen_grouped_aggregates` or `_gen_scalar_aggregates`, or None
                if each bucket must be calculated separately using get_aggregate().
        """
        # Buckets of a day or more are left to get_aggregate(), which can (possibly) take advantage
        # of the daily summaries.
        if weeutil.weeutil.nominal_spans(aggregate_interval) >= 24 * 3600:
            return None
        if aggregate_type in ArchiveTable._grouped_aggregate_types:
            # For simple aggregation types such as 'avg', or 'max', we can use "GROUP BY"
            # semantics. Vector aggregations 'vecdir' and 'vecavg' can as well, but only if the
            # database supports math functions.
            if aggregate_type not in ('vecdir', 'vecavg') or db_manager.connection.has_math:
                return ArchiveTable._gen_grouped_aggregates
        if aggregate_type in ArchiveTable._fast_aggregate_types:
            return ArchiveTable._gen_scalar_aggregates
        return None

    @staticmethod
    def _gen_pages(buckets, page_span):
        """Group consecutive aggregation buckets into pages.

        Buckets are accumulated into a page. Each page is a run of buckets that can be queried from
        the database in one go. Each page spans at least `page_span` seconds, or until the next
        bucket differs in length, or until it does not start where the last bucket stopped.
        Each page holds at least one bucket, so a bucket is never split across pages.

        Args:
            buckets (list[weeutil.weeutil.TimeSpan]): The bucket time spans, sorted ascending.
                Neighbors can overlap.
            page_span (int|float): The target length of a page, in seconds.

        Yields:
            list[weeutil.weeutil.TimeSpan]: A list of consecutive buckets of the same length.
        """
        page = []
        for bucket in buckets:
            # _gen_grouped_aggregates() has the database group a page's rows with
            # GROUP BY (dateTime - start - 1) / step, where start and step come from the first
            # bucket. Therefore, bucket i of the page is assumed to be (start + i*step, start +
            # (i+1)*step]. For this to work, every bucket on a page must have the same length and begin
            # where the previous one ended.
            # For this to all work, we need to start a new page when:
            #   - the length changes. This happens at DST transitions, and for a shorter final
            #     bucket (harmless on a page, but split off anyway for simplicity), or
            #   - a bucket does not begin where the last one ended. At the start of DST,
            #     intervalgen() can yield two equal-length buckets that overlap.
            if page and (bucket[1] - bucket[0] != page[0][1] - page[0][0]
                         or bucket[0] != page[-1][1]):
                yield page
                page = []
            page.append(bucket)
            if page[-1][1] - page[0][0] >= page_span:
                yield page
                page = []
        if page:
            yield page

    @staticmethod
    def _gen_scalar_aggregates(obs_type, aggregate_type, buckets, db_manager, page_span):
        """Calculate a series of scalar aggregates, fetching the archive rows one page at a
        time.

        For each bucket, a weewx.accum.ScalarStats instance is accumulated, reduced to its final
        value, then discarded.

        While internally the data is fetched in pages, this is transparent to the caller. All it
        sees is a sequence of aggregation buckets.

        Args:
            obs_type (str): The observation type to be aggregated.
            aggregate_type (str): The type of aggregation. Must be in `_fast_aggregate_types`.
            buckets (list[weeutil.weeutil.TimeSpan]): The time spans of the aggregation buckets,
                sorted ascending. See `_gen_pages()` about buckets that overlap.
            db_manager (weewx.manager.Manager): An open database manager.
            page_span (int|float): The target length of a page, in seconds.

        Yields:
            tuple(weeutil.weeutil.TimeSpan, int|float|bool|None, int|None): A 3-way tuple
                containing the time span of the aggregation bucket, the aggregate value for the
                bucket, and the unit system seen so far (None if no rows have been seen yet).

        Raises:
            weewx.UnknownType: If `obs_type` does not exist in the archive table. This is raised
                when the first page is fetched, before anything is yielded.
            weewx.UnsupportedFeature: If the unit system changes within the series.
        """
        std_unit_system = None
        for page in ArchiveTable._gen_pages(buckets, page_span):
            rows = ArchiveTable._get_page_rows(obs_type, aggregate_type, page[0][0], page[-1][1],
                                               db_manager)
            n = len(rows)
            idx = 0
            for bucket in page:
                stop = bucket[1]
                stats = weewx.accum.ScalarStats()
                while idx < n and rows[idx][0] <= stop:
                    # Unpack the row tuple.
                    timestamp, value, unit_system, interval = rows[idx]
                    if std_unit_system is not None:
                        if std_unit_system != unit_system:
                            raise weewx.UnsupportedFeature("Unit type cannot change "
                                                           "within an aggregation interval.")
                    else:
                        std_unit_system = unit_system
                    if value is not None:
                        stats.addHiLo(value, timestamp)
                        stats.addSum(value)
                    idx += 1
                yield (bucket,
                       ArchiveTable._extract_scalar_aggregate(aggregate_type, stats),
                       std_unit_system)

    @staticmethod
    def _get_page_rows(obs_type, aggregate_type, page_start, page_stop, db_manager):
        """Fetch, in a single query, the archive rows in a page.
        That is, page_start < dateTime <= page_stop.

        Args:
            obs_type (str): The observation type to be retrieved.
            aggregate_type (str): The type of aggregation. Used only to pick between 'windGust'
                and 'windSpeed' when `obs_type` is 'wind'. Otherwise, ignored.
            page_start (int|float): The start of the page (exclusive).
            page_stop (int|float): The end of the page (inclusive).
            db_manager (weewx.manager.Manager): An open database manager.

        Returns:
            list[tuple]: A list of (dateTime, value, usUnits, interval) tuples, sorted by
                dateTime in ascending order.

        Raises:
            weewx.UnknownType: If `obs_type` does not exist in the archive table.
        """
        sql_str = "SELECT dateTime, %s, usUnits, interval FROM %s " \
                 "WHERE dateTime > ? AND dateTime <= ? ORDER BY dateTime ASC" \
                 % (ArchiveTable._sql_type(obs_type, aggregate_type), db_manager.table_name)

        try:
            return list(db_manager.genSql(sql_str, (page_start, page_stop)))
        except weedb.NoColumnError:
            raise weewx.UnknownType(obs_type)

    @staticmethod
    def _extract_scalar_aggregate(aggregate_type, stats):
        """Extract the final value of an aggregate type from a (finalized) ScalarStats
        instance, replicating the semantics of ArchiveTable.agg_sql_dict / simple_agg_sql
        exactly.

        Args:
            aggregate_type (str): The type of aggregation to extract. Must be one of 'sum',
                'count', 'avg', 'min', 'max', 'first', 'last', 'firsttime', 'lasttime',
                'maxtime', 'mintime', or 'not_null'.
            stats (weewx.accum.ScalarStats): The accumulated statistics for the bucket.

        Returns:
            int|float|bool|None: The extracted value.
        """
        if aggregate_type in {'count', 'avg', 'min', 'max', 'first', 'last',
                               'firsttime', 'lasttime', 'maxtime', 'mintime'}:
            return getattr(stats, aggregate_type)
        elif aggregate_type == 'sum':
            return stats.sum if stats.count else None
        elif aggregate_type == 'not_null':
            return stats.count > 0
        else:
            raise weewx.UnknownAggregation(aggregate_type)

    @staticmethod
    def _gen_grouped_aggregates(obs_type, aggregate_type, buckets, db_manager, page_span):
        """Calculate a series of aggregates, letting the database aggregate a page of buckets
        at a time.

        The query for a page is the one ArchiveTable.get_aggregate() uses for a single bucket, plus
        a GROUP BY that splits the page into its buckets. So the values are those of
        ArchiveTable.get_aggregate(). They can differ from those of weewx.xtypes.get_aggregate(),
        which first offers a bucket to every XType earlier in the list, such as DailySummaries.

        Args:
            obs_type (str): The observation type to be aggregated.
            aggregate_type (str): The type of aggregation. Must be in `_grouped_aggregate_types`.
            buckets (list[weeutil.weeutil.TimeSpan]): The time spans of the aggregation buckets,
                sorted ascending. See `_gen_pages()` about buckets that overlap.
            db_manager (weewx.manager.Manager): An open database manager.
            page_span (int|float): The target length of a page, in seconds.

        Yields:
            tuple(weeutil.weeutil.TimeSpan, int|float|None, int): A 3-way tuple containing the
                time span of the aggregation bucket, the aggregate value for the bucket, and the
                unit system of the database.

        Raises:
            weewx.UnknownType: If `obs_type` does not exist in the archive table. This is raised
                when the first page is fetched, before anything is yielded.
        """
        # The GROUP BY returns no row for a bucket without archive rows, so each row has to say
        # which bucket it is for. Its MIN(dateTime) does.
        sql_str =ArchiveTable.agg_sql_dict.get(aggregate_type, ArchiveTable.simple_agg_sql) \
            .replace('SELECT', 'SELECT MIN(dateTime),', 1) \
            + ' ' + db_manager.connection.get_group_by('time_bucket')

        for page in ArchiveTable._gen_pages(buckets, page_span):
            start = page[0][0]
            step = page[0][1] - start
            interpolate_dict = {
                'aggregate_type': aggregate_type,
                'sql_type': ArchiveTable._sql_type(obs_type, aggregate_type),
                'table_name': db_manager.table_name,
                'start': start,
                'stop': page[-1][1],
                'step': step,
            }
            try:
                # Key each row by the position of its bucket in the page.
                rows = {(row[0] - start - 1) // step: row[1:]
                        for row in db_manager.genSql(sql_str % interpolate_dict)}
            except weedb.NoColumnError:
                raise weewx.UnknownType(obs_type)

            for i, bucket in enumerate(page):
                if i in rows:
                    value = ArchiveTable._extract_sql_aggregate(aggregate_type, rows[i])
                else:
                    # Without the GROUP BY, the SQL would have returned a count of zero, and
                    # nulls for anything else.
                    value = 0 if aggregate_type == 'count' else None
                yield bucket, value, db_manager.std_unit_system

    @staticmethod
    def _extract_sql_aggregate(aggregate_type, row):
        """Extract the final value of an aggregate type from the row returned by its SQL in
        `agg_sql_dict` or `simple_agg_sql`.

        Args:
            aggregate_type (str): The type of aggregation to extract.
            row (tuple|list|None): The row, or None if the SQL returned none.

        Returns:
            int|float|bool|None: The extracted value.
        """
        if aggregate_type == 'not_null':
            return row is not None
        elif aggregate_type == 'vecdir':
            if None in row or row == (0.0, 0.0):
                return None
            deg = 90.0 - math.degrees(math.atan2(row[1], row[0]))
            return deg if deg >= 0 else deg + 360.0
        elif aggregate_type == 'vecavg':
            if None in row or not row[2]:
                # The x- or y-component of the vector averaged wind is null. This can happen if
                # the wind speed or direction is null.
                return None
            else:
                return math.sqrt((row[0] ** 2 + row[1] ** 2) / row[2] ** 2)
        else:
            return row[0] if row else None

    @staticmethod
    def _sql_type(obs_type, aggregate_type):
        """Return the archive column to aggregate for an observation type."""
        if obs_type == 'wind':
            return 'windGust' if aggregate_type in ('max', 'maxtime') else 'windSpeed'
        return obs_type

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Returns an aggregation of an observation type over a given time period, using the
        main archive table.
    
        Args:
            obs_type (str): The type over which aggregation is to be done (e.g., 'barometer',
                'outTemp', 'rain', ...)
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the
                aggregation is to be calculated.
            aggregate_type (str): The type of aggregation to be done.
            db_manager (weewx.manager.Manager): An instance of weewx.manager.Manager or subclass.
            option_dict (dict): Not used in this version.

        Returns:
            ValueTuple: A ValueTuple containing the result.
        """

        if aggregate_type not in ArchiveTable.valid_aggregate_types:
            raise weewx.UnknownAggregation(aggregate_type)

        # For older versions of sqlite, we need to do these calculations the hard way:
        if obs_type == 'wind' \
                and aggregate_type in ('vecdir', 'vecavg') \
                and not db_manager.connection.has_math:
            return ArchiveTable.get_wind_aggregate_long(obs_type,
                                                        timespan,
                                                        aggregate_type,
                                                        db_manager)

        interpolate_dict = {
            'aggregate_type': aggregate_type,
            'sql_type': ArchiveTable._sql_type(obs_type, aggregate_type),
            'table_name': db_manager.table_name,
            'start': timespan[0],
            'stop': timespan[1]
        }

        select_stmt = ArchiveTable.agg_sql_dict.get(aggregate_type,
                                                    ArchiveTable.simple_agg_sql) % interpolate_dict

        try:
            row = db_manager.getSql(select_stmt)
        except weedb.NoColumnError:
            raise weewx.UnknownType(aggregate_type)

        value = ArchiveTable._extract_sql_aggregate(aggregate_type, row)

        # Look up the unit type and group of this combination of observation type and aggregation:
        u, g = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                               aggregate_type)

        # An unused database has no known unit system, so its result units remain
        # indeterminate. Otherwise, reject derivatives without a corresponding
        # rate unit instead of returning a value labeled with the original unit.
        if aggregate_type == 'tderiv' and db_manager.std_unit_system is not None:
            source_group = 'group_energy' if g == 'group_energy2' else g
            try:
                g, unit_dict = ArchiveTable.tderiv_dict[source_group]
                u, scale = unit_dict[u]
            except KeyError:
                raise weewx.UnknownAggregation(aggregate_type)
            if value is not None:
                value *= scale

        # Form the ValueTuple and return it:
        return weewx.units.ValueTuple(value, u, g)

    @staticmethod
    def get_wind_aggregate_long(obs_type, timespan, aggregate_type, db_manager):
        """Calculate the math algorithm for vecdir and vecavg in Python. Suitable for
        versions of sqlite that do not have math functions.

        Args:
            obs_type (str): The type of aggregation. Must be 'wind'.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the
                aggretation is to be calculated.
            aggregate_type (str): The type of aggregation to be done. Must be 'vecdir' or
                'vecavg'.
            db_manager (weewx.manager.Manager): An open database manager.

        Returns:
            ValueTuple: A ValueTuple containing the result.
        """

        # This should never happen:
        if aggregate_type not in ['vecdir', 'vecavg']:
            raise weewx.UnknownAggregation(aggregate_type)

        # Nor this:
        if obs_type != 'wind':
            raise weewx.UnknownType(obs_type)

        sql_stmt = "SELECT interval, windSpeed, windDir " \
                   "FROM %(table_name)s " \
                   "WHERE dateTime > %(start)s AND dateTime <= %(stop)s;" \
                   % {
                       'table_name': db_manager.table_name,
                       'start': timespan[0],
                       'stop': timespan[1]
                   }
        xsum = 0.0
        ysum = 0.0
        sumtime = 0.0
        for row in db_manager.genSql(sql_stmt):
            if row[1] is not None:
                sumtime += row[0]
                if row[2] is not None:
                    xsum += row[0] * row[1] * math.cos(math.radians(90.0 - row[2]))
                    ysum += row[0] * row[1] * math.sin(math.radians(90.0 - row[2]))

        if not sumtime or (xsum == 0.0 and ysum == 0.0):
            value = None
        elif aggregate_type == 'vecdir':
            deg = 90.0 - math.degrees((math.atan2(ysum, xsum)))
            value = deg if deg >= 0 else deg + 360.0
        else:
            assert aggregate_type == 'vecavg'
            value = math.sqrt((xsum ** 2 + ysum ** 2) / sumtime ** 2)

        # Look up the unit type and group of this combination of observation type and aggregation:
        u, g = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                               aggregate_type)

        # Form the ValueTuple and return it:
        return weewx.units.ValueTuple(value, u, g)


#
# ######################## Class DailySummaries ##############################
#

class DailySummaries(XType):
    """Calculate from the daily summaries."""

    # Set of SQL statements to be used for calculating simple aggregates from the daily summaries.
    agg_sql_dict = {
        'avg': "SELECT SUM(wsum),SUM(sumtime) FROM %(table_name)s_day_%(obs_key)s "
               "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'avg_ge': "SELECT SUM(CASE WHEN (wsum/sumtime) >= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s and sumtime <> 0",
        'avg_le': "SELECT SUM(CASE WHEN (wsum/sumtime) <= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s and sumtime <> 0",
        'count': "SELECT SUM(count) FROM %(table_name)s_day_%(obs_key)s "
                 "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'gustdir': "SELECT max_dir FROM %(table_name)s_day_%(obs_key)s  "
                   "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                   "ORDER BY max DESC, maxtime ASC LIMIT 1",
        'max': "SELECT MAX(max) FROM %(table_name)s_day_%(obs_key)s "
               "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'max_ge': "SELECT SUM(CASE WHEN max >= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'max_le': "SELECT SUM(CASE WHEN max <= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'maxmin': "SELECT MAX(min) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'maxmintime': "SELECT mintime FROM %(table_name)s_day_%(obs_key)s  "
                      "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                      "AND mintime IS NOT NULL "
                      "ORDER BY min DESC, mintime ASC LIMIT 1",
        'maxsum': "SELECT MAX(sum) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'maxsumtime': "SELECT dateTime FROM %(table_name)s_day_%(obs_key)s  "
                      "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                      "ORDER BY sum DESC, dateTime ASC LIMIT 1",
        'maxtime': "SELECT maxtime FROM %(table_name)s_day_%(obs_key)s  "
                   "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                   "AND maxtime IS NOT NULL "
                   "ORDER BY max DESC, maxtime ASC LIMIT 1",
        'meanmax': "SELECT AVG(max) FROM %(table_name)s_day_%(obs_key)s "
                   "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'meanmin': "SELECT AVG(min) FROM %(table_name)s_day_%(obs_key)s "
                   "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'min': "SELECT MIN(min) FROM %(table_name)s_day_%(obs_key)s "
               "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'min_ge': "SELECT SUM(CASE WHEN min >= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'min_le': "SELECT SUM(CASE WHEN min <= %(val)s THEN 1 ELSE 0 END) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'minmax': "SELECT MIN(max) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'minmaxtime': "SELECT maxtime FROM %(table_name)s_day_%(obs_key)s  "
                      "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                      "AND maxtime IS NOT NULL "
                      "ORDER BY max ASC, maxtime ASC ",
        'minsum': "SELECT MIN(sum) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'minsumtime': "SELECT dateTime FROM %(table_name)s_day_%(obs_key)s  "
                      "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                      "ORDER BY sum ASC, dateTime ASC LIMIT 1",
        'mintime': "SELECT mintime FROM %(table_name)s_day_%(obs_key)s  "
                   "WHERE dateTime >= %(start)s AND dateTime < %(stop)s "
                   "AND mintime IS NOT NULL "
                   "ORDER BY min ASC, mintime ASC LIMIT 1",
        'not_null': "SELECT count>0 as c FROM %(table_name)s_day_%(obs_key)s "
                    "WHERE dateTime >= %(start)s AND dateTime < %(stop)s ORDER BY c DESC LIMIT 1",
        'rms': "SELECT SUM(wsquaresum),SUM(sumtime) FROM %(table_name)s_day_%(obs_key)s "
               "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'sum': "SELECT SUM(sum) FROM %(table_name)s_day_%(obs_key)s "
               "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'sum_ge': "SELECT SUM(CASE WHEN sum >= %(val)s THEN 1 ELSE 0 END) "
                  "FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'sum_le': "SELECT SUM(CASE WHEN sum <= %(val)s THEN 1 ELSE 0 END) "
                  "FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'vecavg': "SELECT SUM(xsum),SUM(ysum),SUM(sumtime)  FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
        'vecdir': "SELECT SUM(xsum),SUM(ysum) FROM %(table_name)s_day_%(obs_key)s "
                  "WHERE dateTime >= %(start)s AND dateTime < %(stop)s",
    }

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Returns an aggregation of a statistical type for a given time period,
        by using the daily summaries.

        Args:
            obs_type (str): The type over which aggregation is to be done (e.g., 'barometer',
            'outTemp', 'rain', ...)
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the
                aggregation is to be calculated.
            aggregate_type (str): The type of aggregation to be done.
            db_manager (weewx.manager.Manager): An instance of weewx.manager.Manager or subclass.
            option_dict (dict): Not used in this version.

        Returns:
            ValueTuple: A ValueTuple containing the result."""

        # We cannot use the daily summaries if there is no aggregation
        if not aggregate_type:
            raise weewx.UnknownAggregation(aggregate_type)

        aggregate_type = aggregate_type.lower()

        # Raise exception if we don't know about this type of aggregation
        if aggregate_type not in DailySummaries.agg_sql_dict:
            raise weewx.UnknownAggregation(aggregate_type)

        # Check to see whether we can use the daily summaries:
        DailySummaries.check_eligibility(obs_type, timespan, db_manager, aggregate_type)

        val = option_dict.get('val')
        if val is None:
            target_val = None
        else:
            # The following is for backwards compatibility when ValueTuples had
            # just two members. This hack avoids breaking old skins.
            if len(val) == 2:
                if val[1] in ['degree_F', 'degree_C']:
                    val += ("group_temperature",)
                elif val[1] in ['inch', 'mm', 'cm']:
                    val += ("group_rain",)
            # Make sure the first element is a float (and not a string).
            val = ValueTuple(to_float(val[0]), val[1], val[2])
            target_val = weewx.units.convertStd(val, db_manager.std_unit_system)[0]

        # Form the interpolation dictionary
        inter_dict = {
            'start': weeutil.weeutil.startOfDay(timespan[0]),
            'stop': timespan[1],
            'obs_key': obs_type,
            'aggregate_type': aggregate_type,
            'val': target_val,
            'table_name': db_manager.table_name
        }

        # Run the query against the database:
        row = db_manager.getSql(DailySummaries.agg_sql_dict[aggregate_type] % inter_dict)

        # Each aggregation type requires a slightly different calculation.
        if not row or None in row:
            # If no row was returned, or if it contains any nulls (meaning that not
            # all required data was available to calculate the requested aggregate),
            # then set the resulting value to None.
            value = None

        elif aggregate_type in {'min', 'maxmin', 'max', 'minmax', 'meanmin', 'meanmax',
                                'maxsum', 'minsum', 'sum', 'gustdir'}:
            # These aggregates are passed through 'as is'.
            value = row[0]

        elif aggregate_type in {'mintime', 'maxmintime', 'maxtime', 'minmaxtime', 'maxsumtime',
                                'minsumtime', 'count', 'max_ge', 'max_le', 'min_ge', 'min_le',
                                'not_null', 'sum_ge', 'sum_le', 'avg_ge', 'avg_le'}:
            # These aggregates are always integers:
            value = int(row[0])

        elif aggregate_type == 'avg':
            value = row[0] / row[1] if row[1] else None

        elif aggregate_type == 'rms':
            value = math.sqrt(row[0] / row[1]) if row[1] else None

        elif aggregate_type == 'vecavg':
            value = math.sqrt((row[0] ** 2 + row[1] ** 2) / row[2] ** 2) if row[2] else None

        elif aggregate_type == 'vecdir':
            if row == (0.0, 0.0):
                value = None
            else:
                deg = 90.0 - math.degrees(math.atan2(row[1], row[0]))
                value = deg if deg >= 0 else deg + 360.0
        else:
            # Unknown aggregation. Should not have gotten this far...
            raise ValueError("Unexpected error. Aggregate type '%s'" % aggregate_type)

        # Look up the unit type and group of this combination of observation type and aggregation:
        t, g = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                               aggregate_type)
        # Form the ValueTuple and return it:
        return weewx.units.ValueTuple(value, t, g)

    # These are SQL statements used for calculating series from the daily summaries.
    # They include "group_def", which will be replaced with a database-specific GROUP BY clause
    # noinspection Annotator
    common = {
        'min': "SELECT MIN(dateTime), MAX(dateTime), MIN(min) "
               "FROM %(day_table)s "
               "WHERE dateTime>=%(start)s AND dateTime<%(stop)s %(group_def)s",
        'max': "SELECT MIN(dateTime), MAX(dateTime), MAX(max) "
               "FROM %(day_table)s "
               "WHERE dateTime>=%(start)s AND dateTime<%(stop)s %(group_def)s",
        'avg': "SELECT MIN(dateTime), MAX(dateTime), SUM(wsum), SUM(sumtime) "
               "FROM %(day_table)s "
               "WHERE dateTime>=%(start)s AND dateTime<%(stop)s %(group_def)s",
        'sum': "SELECT MIN(dateTime), MAX(dateTime), SUM(sum) "
               "FROM %(day_table)s "
               "WHERE dateTime>=%(start)s AND dateTime<%(stop)s %(group_def)s",
        'count': "SELECT MIN(dateTime), MAX(dateTime), SUM(count) "
                 "FROM %(day_table)s "
                 "WHERE dateTime>=%(start)s AND dateTime<%(stop)s %(group_def)s",
    }

    @staticmethod
    def get_series(obs_type, timespan, db_manager, aggregate_type=None, aggregate_interval=None,
                   **option_dict):
        """Get a series from the daily summaries"""

        # We cannot use the daily summaries if there is no aggregation
        if not aggregate_type:
            raise weewx.UnknownAggregation(aggregate_type)

        aggregate_type = aggregate_type.lower()

        # Raise exception if we don't know about this type of aggregation
        if aggregate_type not in DailySummaries.common:
            raise weewx.UnknownAggregation(aggregate_type)

        # Check to see whether we can use the daily summaries. An exception of
        # type weewx.UnknownAggregation will be raised if we cannot.
        DailySummaries.check_eligibility(obs_type, timespan, db_manager, aggregate_type)

        # We also have to make sure the aggregation interval is either the length of a nominal
        # month or year, or some multiple of a calendar day.
        aggregate_interval = weeutil.weeutil.nominal_spans(aggregate_interval)
        if aggregate_interval != weeutil.weeutil.nominal_intervals['year'] \
                and aggregate_interval != weeutil.weeutil.nominal_intervals['month'] \
                and aggregate_interval % 86400:
            raise weewx.UnknownAggregation(aggregate_interval)

        # We're good. Proceed.
        interp_dict = {
            'agg_days': aggregate_interval / 86400,
            'day_table': "%s_day_%s" % (db_manager.table_name, obs_type),
            'obs_type': obs_type,
            'sod': weeutil.weeutil.startOfDay(timespan[0]),
            'start': timespan[0],
            'stop': timespan[1],
        }
        if aggregate_interval == weeutil.weeutil.nominal_intervals['year']:
            group_by_group = 'year'
        elif aggregate_interval == weeutil.weeutil.nominal_intervals['month']:
            group_by_group = 'month'
        else:
            group_by_group = 'day'
        # Add the database-specific GROUP_BY clause to the interpolation dictionary
        interp_dict['group_def'] = db_manager.connection.get_group_by(group_by_group) % interp_dict
        # This is the final SELECT statement.
        sql_stmt = DailySummaries.common[aggregate_type] % interp_dict

        start_list = list()
        stop_list = list()
        data_list = list()

        for row in db_manager.genSql(sql_stmt):
            # Find the start of this aggregation interval. That's easy: it's the minimum value.
            start_time = row[0]
            # The stop is a little trickier. It's the maximum dateTime in the interval, plus one
            # day. The extra day is needed because the timestamp marks the beginning of a day in a
            # daily summary.
            stop_date = datetime.date.fromtimestamp(row[1]) + datetime.timedelta(days=1)
            stop_time = int(time.mktime(stop_date.timetuple()))

            if aggregate_type in {'min', 'max', 'sum', 'count'}:
                data = row[2]
            elif aggregate_type == 'avg':
                data = row[2] / row[3] if row[3] else None
            else:
                # Shouldn't really have made it here. Fail hard
                raise ValueError("Unknown aggregation type %s" % aggregate_type)

            start_list.append(start_time)
            stop_list.append(stop_time)
            data_list.append(data)

        # Look up the unit type and group of this combination of observation type and aggregation:
        unit, unit_group = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                                           aggregate_type)
        return (ValueTuple(start_list, 'unix_epoch', 'group_time'),
                ValueTuple(stop_list, 'unix_epoch', 'group_time'),
                ValueTuple(data_list, unit, unit_group))

    @staticmethod
    def check_eligibility(obs_type, timespan, db_manager, aggregate_type):
        """
        Determines if the given parameters meet the eligibility criteria for performing
        an aggregation operation. The method evaluates whether the observation type is
        supported by the database manager and whether the aggregation interval aligns
        with acceptable boundaries, such as midnight or database endpoints.

        Args:
            obs_type (str): The observation type to be evaluated for eligibility.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): A tuple containing the start and end
                timestamps of the aggregation interval.
            db_manager (manager.Manager): The database manager object responsible for interacting
                with the weather database.
            aggregate_type (str|None): The type of aggregation operation intended to be performed.

        Raises:
            weewx.UnknownType:
                Raised if the provided observation type is not recognized.
            weewx.UnknownAggregation:
                Raised if the aggregation interval does not align with the required
                time boundaries.
        """

        # It has to be a type we know about
        if not hasattr(db_manager, 'daykeys') or obs_type not in db_manager.daykeys:
            raise weewx.UnknownType(obs_type)

        # We can use the day summaries only if the starting time is on a midnight boundary, or is
        # the first record in the datbase, and if the ending time is also on a midnight boundary or
        # is the last time in the database.
        if db_manager.first_timestamp is None or db_manager.last_timestamp is None:
            raise weewx.UnknownAggregation(aggregate_type)
        if not (isStartOfDay(timespan[0]) or timespan[0] == db_manager.first_timestamp) \
                or not (isStartOfDay(timespan[1]) or timespan[1] == db_manager.last_timestamp):
            raise weewx.UnknownAggregation(aggregate_type)


#
# ######################## Class AggregateHeatCool ##############################
#

class AggregateHeatCool(XType):
    """Calculate heating and cooling degree-days."""

    # Default base temperature and unit type for heating and cooling degree days,
    # as a value tuple
    default_heatbase = (65.0, "degree_F", "group_temperature")
    default_coolbase = (65.0, "degree_F", "group_temperature")
    default_growbase = (50.0, "degree_F", "group_temperature")

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Returns heating and cooling degree days over a time period.

        Args:
            obs_type (str): The type over which aggregation is to be done.  Must be one of 'heatdeg',
                'cooldeg', or 'growdeg'.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]) A tuple containing the start and end
                timestamps of the aggregation interval.
            aggregate_type (str): The type of aggregation to be done. Must be 'avg', 'sum',
                or 'not_null'.
            db_manager (weewx.manager.Manager): An instance of weewx.manager.Manager or subclass.
            option_dict (dict): Report options, including the degree-day bases in skin_dict.

        Returns:
             ValueTuple: A ValueTuple containing the result.
        """

        # Check to see whether heating or cooling degree days are being asked for:
        if obs_type not in ['heatdeg', 'cooldeg', 'growdeg']:
            raise weewx.UnknownType(obs_type)

        # Only summation (total) or average heating or cooling degree days is supported:
        if aggregate_type not in {'sum', 'avg', 'not_null'}:
            raise weewx.UnknownAggregation(aggregate_type)

        # Get the base for heating and cooling degree-days
        units_dict = option_dict.get('skin_dict', {}).get('Units', {})
        dd_dict = units_dict.get('DegreeDays', {})
        heatbase = dd_dict.get('heating_base', AggregateHeatCool.default_heatbase)
        coolbase = dd_dict.get('cooling_base', AggregateHeatCool.default_coolbase)
        growbase = dd_dict.get('growing_base', AggregateHeatCool.default_growbase)
        # Convert to a ValueTuple in the same unit system as the database
        heatbase_t = weewx.units.convertStd((float(heatbase[0]), heatbase[1], "group_temperature"),
                                            db_manager.std_unit_system)
        coolbase_t = weewx.units.convertStd((float(coolbase[0]), coolbase[1], "group_temperature"),
                                            db_manager.std_unit_system)
        growbase_t = weewx.units.convertStd((float(growbase[0]), growbase[1], "group_temperature"),
                                            db_manager.std_unit_system)

        total = 0.0
        count = 0
        start = weeutil.weeutil.startOfDay(timespan[0])
        # genDaySpans excludes the stop day throughout midnight's first second.
        stop = weeutil.weeutil.archiveDaySpan(math.floor(timespan[1])).stop
        if start < stop:
            # Degree days include the whole first and last calendar days, even
            # when the requested span ends partway through a day. Read those
            # summaries together, preserving their interval-weighted means.
            summary_span = weeutil.weeutil.TimeSpan(start, stop)
            DailySummaries.check_eligibility('outTemp', summary_span, db_manager, 'avg')
            rows = db_manager.genSql(
                'SELECT wsum, sumtime FROM %s_day_outTemp '
                'WHERE dateTime >= ? AND dateTime < ? ORDER BY dateTime' % db_manager.table_name,
                summary_span)
        else:
            rows = ()
        for weighted_sum, sumtime in rows:
            if weighted_sum is not None and sumtime:
                average = weighted_sum / sumtime
                if aggregate_type == 'not_null':
                    return ValueTuple(True, 'boolean', 'group_boolean')
                if obs_type == 'heatdeg':
                    total += weewx.wxformulas.heating_degrees(average, heatbase_t[0])
                elif obs_type == 'cooldeg':
                    total += weewx.wxformulas.cooling_degrees(average, coolbase_t[0])
                else:
                    total += weewx.wxformulas.cooling_degrees(average, growbase_t[0])

                count += 1

        if aggregate_type == 'not_null':
            value = False
        elif aggregate_type == 'sum':
            value = total
        else:
            value = total / count if count else None

        # Look up the unit type and group of the result:
        t, g = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                               aggregate_type)
        # Return as a value tuple
        return weewx.units.ValueTuple(value, t, g)


class XTypeTable(XType):
    """Calculate a series for an xtype. An xtype may not necessarily be in the database, so
    this version calculates it on the fly. Note: this version only works if no aggregation has
    been requested."""

    @staticmethod
    def get_series(obs_type, timespan, db_manager, aggregate_type=None, aggregate_interval=None,
                   **option_dict):
        """Get a series of an xtype, which can be calculated directly from the main archive table.
        Works only for no aggregation.

        Args:
            obs_type (str): The type to be calculated.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over
                which the series is to be calculated.
            db_manager (weewx.manager.Manager): An open database manager.
            aggregate_type (str|None): The type of aggregation to be used. This version does not
                support aggregation, so it must be None.
            aggregate_interval (float|int|str): The aggregation interval, if aggregation is used.
            option_dict (dict): A dictionary containing optional values.

        Returns:
            tuple(ValueTuple, ValueTuple, ValueTuple): A 3-way tuple containing the start times,
                the stop times, and the data values, all as ValueTuples.
        """

        start_vec = list()
        stop_vec = list()
        data_vec = list()

        if aggregate_type:
            # This version does not know how to do aggregations, although this could be
            # added in the future.
            raise weewx.UnknownAggregation(aggregate_type)

        # No aggregation. Proceed.
        std_unit_system = None

        # Hit the database.
        for record in db_manager.genBatchRecords(timespan[0], timespan[1]):

            if std_unit_system:
                if std_unit_system != record['usUnits']:
                    raise weewx.UnsupportedFeature("Unit system cannot change "
                                                   "within a series.")
            else:
                std_unit_system = record['usUnits']

            # Given a record, use the xtypes system to calculate a value:
            try:
                value = get_scalar(obs_type, record, db_manager)
                data_vec.append(weewx.units.convertStd(value, std_unit_system)[0])
            except weewx.CannotCalculate:
                data_vec.append(None)
            start_vec.append(record['dateTime'] - record['interval'] * 60)
            stop_vec.append(record['dateTime'])

        unit, unit_group = weewx.units.getStandardUnitType(std_unit_system, obs_type)

        return (ValueTuple(start_vec, 'unix_epoch', 'group_time'),
                ValueTuple(stop_vec, 'unix_epoch', 'group_time'),
                ValueTuple(data_vec, unit, unit_group))

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Calculate an aggregate value for an xtype. Addresses issue #864.

        Args:
            obs_type (str): The type to be calculated.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]) A tuple containing the start and end
                timestamps of the aggregation interval.
            aggregate_type (str): The type of aggregation to be done. Must be one of 'sum',
                'count', 'avg', 'max', 'min', 'mintime', 'maxtime', or 'not_null'.
            db_manager (weewx.manager.Manager): An open database manager.
            option_dict (dict): A dictionary containing optional values.

        Returns:
            ValueTuple: A ValueTuple containing the result.
        """

        # This version offers a limited set of aggregation types
        if aggregate_type not in {'sum', 'count', 'avg', 'max', 'min',
                                  'mintime', 'maxtime', 'not_null'}:
            raise weewx.UnknownAggregation(aggregate_type)

        std_unit_system = None
        total = 0.0
        count = 0
        minimum = None
        maximum = None
        mintime = None
        maxtime = None

        # Hit the database.
        for record in db_manager.genBatchRecords(timespan[0], timespan[1]):
            if std_unit_system:
                if std_unit_system != record['usUnits']:
                    raise weewx.UnsupportedFeature("Unit system cannot change within the database")
            else:
                std_unit_system = record['usUnits']

            # Given a record, use the xtypes system to calculate a value. If the value cannot be
            # calculated a CannotCalculate exception will be raised. Be prepared to catch it.
            try:
                value_tuple = get_scalar(obs_type, record, db_manager)
                value = weewx.units.convertStd(value_tuple, std_unit_system)[0]
            except weewx.CannotCalculate:
                value = None

            if value is not None:
                if aggregate_type == 'not_null':
                    return ValueTuple(True, 'boolean', 'group_boolean')
                total += value
                count += 1
                if minimum is None or value < minimum:
                    minimum = value
                    mintime = record['dateTime']
                if maximum is None or value > maximum:
                    maximum = value
                    maxtime = record['dateTime']

        if aggregate_type == 'sum':
            result = total
        elif aggregate_type == 'count':
            result = count
        elif aggregate_type == 'avg':
            result = total / count if count else None
        elif aggregate_type == 'mintime':
            result = mintime
        elif aggregate_type == 'maxtime':
            result = maxtime
        elif aggregate_type == 'min':
            result = minimum
        elif aggregate_type == 'max':
            result = maximum
        elif aggregate_type == 'not_null':
            return ValueTuple(False, 'boolean', 'group_boolean')
        else:
            # We should never get here.
            raise ValueError(f"Unexpected aggregation type {aggregate_type}")

        u, g = weewx.units.getStandardUnitType(std_unit_system, obs_type, aggregate_type)

        return weewx.units.ValueTuple(result, u, g)


# ############################# WindVec extensions #########################################

class WindVec(XType):
    """Extensions for calculating special observation types 'windvec' and 'windgustvec' from the
    main archive table. It provides functions for calculating series, and for calculating
    aggregates.
    """

    windvec_types = {
        'windvec': ('windSpeed', 'windDir'),
        'windgustvec': ('windGust', 'windGustDir')
    }

    agg_sql_dict = {
        'count': "SELECT COUNT(dateTime), MAX(usUnits) FROM %(table_name)s "
                 "WHERE dateTime > %(start)s AND dateTime <= %(stop)s  AND %(mag)s IS NOT NULL",
        'first': "SELECT %(mag)s, %(dir)s, usUnits FROM %(table_name)s "
                 "WHERE dateTime > %(start)s AND dateTime <= %(stop)s  AND %(mag)s IS NOT NULL "
                 "ORDER BY dateTime ASC LIMIT 1",
        'last': "SELECT %(mag)s, %(dir)s, usUnits FROM %(table_name)s "
                "WHERE dateTime > %(start)s AND dateTime <= %(stop)s  AND %(mag)s IS NOT NULL "
                "ORDER BY dateTime DESC LIMIT 1",
        'min': "SELECT %(mag)s, %(dir)s, usUnits FROM %(table_name)s "
               "WHERE dateTime > %(start)s AND dateTime <= %(stop)s  AND %(mag)s IS NOT NULL "
               "ORDER BY %(mag)s ASC LIMIT 1;",
        'max': "SELECT %(mag)s, %(dir)s, usUnits FROM %(table_name)s "
               "WHERE dateTime > %(start)s AND dateTime <= %(stop)s  AND %(mag)s IS NOT NULL "
               "ORDER BY %(mag)s DESC LIMIT 1;",
        'not_null': "SELECT 1, usUnits FROM %(table_name)s "
                    "WHERE dateTime > %(start)s AND dateTime <= %(stop)s "
                    "AND %(mag)s IS NOT NULL LIMIT 1;"
    }
    # for types 'avg', 'sum'
    complex_sql_wind = 'SELECT %(mag)s, %(dir)s, usUnits FROM %(table_name)s WHERE dateTime > ? ' \
                       'AND dateTime <= ?'

    @staticmethod
    def get_series(obs_type, timespan, db_manager, aggregate_type=None, aggregate_interval=None,
                   **option_dict):
        """Get a series, possibly with aggregation, for special 'wind vector' types. These are
        typically used for the wind vector plots.

        Args:
            obs_type (str): The type to be calculated. Must be 'windvec' or 'windgustvec'.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the series
                is to be calculated.
            db_manager (weewx.manager.Manager): An open database manager.
            aggregate_type (str|None): The type of aggregation to be used, if any.
            aggregate_interval (float|int|str): The aggregation interval, if aggregation is used.
            option_dict (dict): A dictionary containing optional values.

        Returns:
            tuple(ValueTuple, ValueTuple, ValueTuple): A 3-way tuple containing the start times,
                the stop times, and the data values (as complex numbers), all as ValueTuples.
        """

        # Check to see if the requested type is not 'windvec' or 'windgustvec'
        if obs_type not in WindVec.windvec_types:
            # The type is not one of the extended wind types. We can't handle it.
            raise weewx.UnknownType(obs_type)

        # It is an extended wind type. Prepare the lists that will hold the
        # final results.
        start_vec = list()
        stop_vec = list()
        data_vec = list()

        # Is aggregation requested?
        if aggregate_type:
            # Yes. Just use the regular series function. When it comes time to do the aggregation,
            # the specialized function WindVec.get_aggregate() (defined below), will be used.
            return ArchiveTable.get_series(obs_type, timespan, db_manager, aggregate_type,
                                           aggregate_interval, **option_dict)

        # No aggregation requested. However, we have will have to assemble the wind vector from
        # its flattened types. This SQL select string will select the proper wind types
        sql_str = 'SELECT dateTime, %s, %s, usUnits, interval FROM %s ' \
                  'WHERE dateTime >= ? AND dateTime <= ?' \
                  % (WindVec.windvec_types[obs_type][0], WindVec.windvec_types[obs_type][1],
                     db_manager.table_name)
        std_unit_system = None

        for record in db_manager.genSql(sql_str, timespan):
            ts, magnitude, direction, unit_system, interval = record
            if std_unit_system:
                if std_unit_system != unit_system:
                    raise weewx.UnsupportedFeature(
                        "Unit type cannot change within a time interval.")
            else:
                std_unit_system = unit_system

            value = weeutil.weeutil.to_complex(magnitude, direction)

            start_vec.append(ts - interval * 60)
            stop_vec.append(ts)
            data_vec.append(value)

        unit, unit_group = weewx.units.getStandardUnitType(std_unit_system, obs_type,
                                                           aggregate_type)

        return (ValueTuple(start_vec, 'unix_epoch', 'group_time'),
                ValueTuple(stop_vec, 'unix_epoch', 'group_time'),
                ValueTuple(data_vec, unit, unit_group))

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Returns an aggregation of a wind vector type over a timespan by using the main archive
        table.

        Args:
            obs_type (str): The type over which aggregation is to be done. For this function, it
                must be 'windvec' or 'windgustvec'. Anything else will cause an exception of
                type weewx.UnknownType to be raised.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]) A tuple containing the start and end
                timestamps of the aggregation interval.
            aggregate_type (str): The type of aggregation to be done. For this function, must be
                'avg', 'sum', 'count', 'first', 'last', 'min', or 'max'. Anything else will cause
                weewx.UnknownAggregation to be raised.
            db_manager (weewx.manager.Manager): An instance of Manager or subclass.
            option_dict (dict): Not used in this version.

        Returns:
            ValueTuple: A ValueTuple containing the result. Note that the value contained
                in the ValueTuple will be a complex number.
        """
        if obs_type not in WindVec.windvec_types:
            raise weewx.UnknownType(obs_type)

        aggregate_type = aggregate_type.lower()

        # Raise exception if we don't know about this type of aggregation
        if aggregate_type not in ['avg', 'sum'] + list(WindVec.agg_sql_dict.keys()):
            raise weewx.UnknownAggregation(aggregate_type)

        # Form the interpolation dictionary
        interpolation_dict = {
            'dir': WindVec.windvec_types[obs_type][1],
            'mag': WindVec.windvec_types[obs_type][0],
            'start': timespan[0],
            'stop': timespan[1],
            'table_name': db_manager.table_name
        }

        if aggregate_type in WindVec.agg_sql_dict:
            # For these types (e.g., first, last, etc.), we can do the aggregation in a SELECT
            # statement.
            select_stmt = WindVec.agg_sql_dict[aggregate_type] % interpolation_dict
            try:
                row = db_manager.getSql(select_stmt)
            except weedb.NoColumnError as e:
                raise weewx.UnknownType(e)

            if aggregate_type == 'not_null':
                value = row is not None
                std_unit_system = db_manager.std_unit_system
            else:
                if row:
                    if aggregate_type == 'count':
                        value, std_unit_system = row
                        if std_unit_system is None:
                            std_unit_system = db_manager.std_unit_system
                    else:
                        magnitude, direction, std_unit_system = row
                        value = weeutil.weeutil.to_complex(magnitude, direction)
                else:
                    std_unit_system = db_manager.std_unit_system
                    value = None
        else:
            # The requested aggregation must be either 'sum' or 'avg', which will require some
            # arithmetic in Python, so it cannot be done by a simple query.
            std_unit_system = None
            xsum = ysum = 0.0
            count = 0
            select_stmt = WindVec.complex_sql_wind % interpolation_dict

            for rec in db_manager.genSql(select_stmt, timespan):

                # Unpack the record
                mag, direction, unit_system = rec

                # Ignore rows where magnitude is NULL
                if mag is None:
                    continue

                # A good direction is necessary unless the mag is zero:
                if mag == 0.0 or direction is not None:
                    if std_unit_system:
                        if std_unit_system != unit_system:
                            raise weewx.UnsupportedFeature(
                                "Unit type cannot change within a time interval.")
                    else:
                        std_unit_system = unit_system

                    # An undefined direction is OK (and expected) if the magnitude
                    # is zero. But, in that case, it doesn't contribute to the sums either.
                    if direction is None:
                        # Sanity check
                        if weewx.debug:
                            assert (mag == 0.0)
                    else:
                        xsum += mag * math.cos(math.radians(90.0 - direction))
                        ysum += mag * math.sin(math.radians(90.0 - direction))
                    count += 1

            # We've gone through the whole interval. Were there any good data?
            if count:
                # Form the requested aggregation:
                if aggregate_type == 'sum':
                    value = complex(xsum, ysum)
                else:
                    # Must be 'avg'
                    value = complex(xsum, ysum) / count
            else:
                value = None

        # Look up the unit type and group of this combination of observation type and aggregation:
        t, g = weewx.units.getStandardUnitType(std_unit_system, obs_type, aggregate_type)
        # Form the ValueTuple and return it:
        return weewx.units.ValueTuple(value, t, g)


class WindVecDaily(XType):
    """Extension for calculating the average windvec, using the  daily summaries."""

    @staticmethod
    def get_aggregate(obs_type, timespan, aggregate_type, db_manager, **option_dict):
        """Optimization for calculating 'avg' aggregations for type 'windvec'. The
        timespan must be on a daily boundary.

        Args:
            obs_type (str): The type to be calculated. Must be 'windvec'.
            timespan (weeutil.weeutil.TimeSpan|tuple[int|float, int|float]): The time period over which the
                aggregation is to be calculated. Must be on a daily boundary.
            aggregate_type (str): The type of aggregation to be done. Must be 'avg' or 'not_null'.
            db_manager (weewx.manager.Manager): An open database manager.
            option_dict (dict): A dictionary containing optional values.

        Returns:
            ValueTuple: A ValueTuple containing the result.
        """

        # We can only do observation type 'windvec'
        if obs_type != 'windvec':
            # We can't handle it.
            raise weewx.UnknownType(obs_type)

        # We can only do 'avg' or 'not_null
        if aggregate_type not in ['avg', 'not_null']:
            raise weewx.UnknownAggregation(aggregate_type)

        # Check to see whether we can use the daily summaries:
        DailySummaries.check_eligibility('wind', timespan, db_manager, aggregate_type)

        if aggregate_type == 'not_null':
            # Aggregate type 'not_null' is actually run against 'wind'.
            return DailySummaries.get_aggregate('wind', timespan, 'not_null', db_manager,
                                                **option_dict)

        sql = 'SELECT SUM(xsum), SUM(ysum), SUM(dirsumtime) ' \
              'FROM %s_day_wind WHERE dateTime>=? AND dateTime<?;' % db_manager.table_name

        row = db_manager.getSql(sql, timespan)

        if not row or None in row or not row[2]:
            # If no row was returned, or if it contains any nulls (meaning that not
            # all required data was available to calculate the requested aggregate),
            # then set the resulting value to None.
            value = None
        else:
            value = complex(row[0], row[1]) / row[2]

        # Look up the unit type and group of the result:
        t, g = weewx.units.getStandardUnitType(db_manager.std_unit_system, obs_type,
                                               aggregate_type)
        # Return as a value tuple
        return weewx.units.ValueTuple(value, t, g)


class XFunction(XType):
    """Calculate an aggregated series, then apply a function to it. Right now, only 'cumulative' is
    supported, but others could be added.
    """

    def get_series(self, obs_type, timespan, db_manager, aggregate_type=None,
                   aggregate_interval=None, **option_dict):
        """Support a cumulative function, which calculate a running total of a type, which restarts
        at zero at a "reset" time (typically midnight, or the start of a week, month, or year).
        """
        # We only know how to do 'cumulative' functions. Ignore the rest.
        func = option_dict.get('function')
        if not func or func.lower() != 'cumulative':
            raise weewx.UnknownAggregation(func)

        if weewx.debug and aggregate_type and aggregate_type != 'sum':
            log.debug("Cumulative function is using an aggregate type other than 'sum'. "
                      "Are you sure this is what you want?")

        startstamp, stopstamp = timespan

        # Find an appropriate function to return the reset time.
        reset = option_dict.get('cumulative_reset', 'midnight')
        if reset == 'midnight':
            period_start = weeutil.weeutil.startOfArchiveDay
        elif reset == 'week':
            week_start = to_int(option_dict.get('week_start', 6))
            def period_start(ts):
                return weeutil.weeutil.archiveWeekSpan(ts, week_start).start
        elif reset == 'month':
            def period_start(ts):
                return weeutil.weeutil.archiveMonthSpan(ts).start
        elif reset == 'year':
            def period_start(ts):
                return weeutil.weeutil.archiveYearSpan(ts).start
        else:
            raise ValueError("Unknown value for reset: %s" % reset)

        # We may have to go back in time to calculate the cumulative value at the start of the
        # plot domain.
        fullspan = TimeSpan(period_start(startstamp), stopstamp)

        # Remove 'function' to avoid infinite recursion:
        new_options = {k: v for k, v in option_dict.items() if k != 'function'}

        # Time to get the data.
        start_vec, stop_vec, data_vec = get_series(obs_type, fullspan, db_manager,
                                                   aggregate_type, aggregate_interval,
                                                   **new_options)
        total = 0
        start_series = []
        stop_series = []
        total_series = []
        current = None

        # Now go through the data, resetting the cumulated value as necessary
        for start, stop, value in zip(start_vec[0], stop_vec[0], data_vec[0]):
            period = period_start(stop)
            if period != current:
                total = 0
                current = period
            if value is not None:
                total += value
            # Do not save any points before the start of the timespan
            if stop > startstamp:
                start_series.append(start)
                stop_series.append(stop)
                total_series.append(total)

        return (ValueTuple(start_series, start_vec[1], start_vec[2]),
                ValueTuple(stop_series, stop_vec[1], stop_vec[2]),
                ValueTuple(total_series, data_vec[1], data_vec[2]))

# Add instantiated versions to the extension list. Order matters. We want the highly-specialized
# versions first, because they might offer optimizations.
xtypes.append(XFunction())
xtypes.append(WindVecDaily())
xtypes.append(WindVec())
xtypes.append(AggregateHeatCool())
xtypes.append(DailySummaries())
xtypes.append(ArchiveTable())
xtypes.append(XTypeTable())
