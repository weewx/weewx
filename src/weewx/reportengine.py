#
#    Copyright (c) 2009-2026 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your full rights.
#
"""Engine for generating reports"""

# System imports:
import datetime
import ftplib
import locale
import logging
import os
import threading
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

# 3rd party imports
import configobj

# WeeWX imports:
import weeutil.config
import weeutil.logger
import weeutil.weeutil
import weewx.defaults
import weewx.manager
import weewx.units
from weeutil.weeutil import getFileName, to_bool, to_int, dict_search, set_cwd

log = logging.getLogger(__name__)

# spans of valid values for each CRON like field
MINUTES = (0, 59)
HOURS = (0, 23)
DOM = (1, 31)
MONTHS = (1, 12)
DOW = (0, 6)
# valid day names for DOW field
DAY_NAMES = ('sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat')
# valid month names for month field
MONTH_NAMES = ('jan', 'feb', 'mar', 'apr', 'may', 'jun',
               'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
# map month names to month number
MONTH_NAME_MAP = list(zip(('jan', 'feb', 'mar', 'apr',
                           'may', 'jun', 'jul', 'aug',
                           'sep', 'oct', 'nov', 'dec'), list(range(1, 13))))
# map day names to day number
DAY_NAME_MAP = list(zip(('sun', 'mon', 'tue', 'wed',
                         'thu', 'fri', 'sat'), list(range(7))))
# map CRON like nicknames to equivalent CRON like line, incorrectly spelt
# '@anually' retained for backwards compatibility due to earlier typo
NICKNAME_MAP = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@anually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@hourly": "0 * * * *"
}
# list of valid spans for CRON like fields
SPANS = (MINUTES, HOURS, DOM, MONTHS, DOW)
# list of valid names for CRON lik efields
NAMES = ((), (), (), MONTH_NAMES, DAY_NAMES)
# list of name maps for CRON like fields
MAPS = ((), (), (), MONTH_NAME_MAP, DAY_NAME_MAP)


# Setting a locale is not thread safe, so we need a lock
LOCALE_LOCK = threading.Lock()


@contextmanager
def set_locale(name):
    """Set the locale within a context manager

    Args:
        name (str): The name of the locale to set.

    Yields:
        str: The name of the locale that was actually set.
    """
    with LOCALE_LOCK:
        # Save the old locale
        saved_locale = locale.setlocale(locale.LC_ALL)
        # Set a new one. Be prepared for an exception if the locale is invalid.
        try:
            yield locale.setlocale(locale.LC_ALL, name)
        except locale.Error as e:
            # That didn't work. Set to the default locale.
            loc = locale.setlocale(locale.LC_ALL, '')
            log.debug("Unable to set locale '%s': %s. Using default locale instead ('%s').",
                      name, e, loc)
            yield loc
        finally:
            locale.setlocale(locale.LC_ALL, saved_locale)


# =============================================================================
#                    Class StdReportEngine
# =============================================================================

class StdReportEngine(threading.Thread):
    """Reporting engine for weewx.

    This engine runs zero or more reports. Each report uses a skin. A skin
    has its own configuration file specifying things such as which 'generators'
    should be run, which templates are to be used, what units are to be used,
    etc.
    A 'generator' is a class inheriting from class ReportGenerator, that
    produces the parts of the report, such as image plots, HTML files.

    StdReportEngine inherits from threading.Thread, so it will be run in a
    separate thread.

    See below for examples of generators.
    """

    def __init__(self,
                 config_dict,
                 stn_info,
                 record=None,
                 gen_ts=None,
                 first_run=True,
                 stop_event = None):
        """Initializer for the report engine.

        Args:
            config_dict(dict): The configuration dictionary.
            stn_info(StationInfo): An instance of weewx.station.StationInfo, with static
                  station information.
            record(dict|None): The current archive record [Optional; default is None]
            gen_ts(float|int|None): The timestamp for which the output is to be current
                [Optional; default is the last time in the database]
            first_run(bool): True if this is the first time the report engine has been
                run.  If this is the case, then any 'one time' events should be done.
            stop_event(threading.Event): When set, stop the reporting thread.
        """
        threading.Thread.__init__(self, name="ReportThread")

        self.config_dict = config_dict
        self.stn_info = stn_info
        self.record = record
        self.gen_ts = gen_ts
        self.first_run = first_run
        self.stop_event = stop_event

    def run(self, reports=None):
        """This is where the actual work gets done.

        Args:
            reports(list[str]|None): If None, run all enabled reports. If a list, run only the
                reports in the list, whether they are enabled or not.
        """

        if self.gen_ts:
            log.debug("Running reports for time %s",
                      weeutil.weeutil.timestamp_to_string(self.gen_ts))
        else:
            log.debug("Running reports for latest time in the database.")

        # If we have not been given a list of reports to run, then run all reports (although not
        # all of them may be enabled).
        run_reports = reports or self.config_dict['StdReport'].sections

        # Iterate over each requested report
        for report in run_reports:

            # Ignore the [[Defaults]] section
            if report == 'Defaults':
                continue

            # If reports is None, then we need to check whether this particular report has
            # been enabled.
            if reports is None:
                enabled = to_bool(self.config_dict['StdReport'][report].get('enable', True))
                if not enabled:
                    log.debug("Report '%s' not enabled. Skipping.", report)
                    continue

            log.debug("Running report '%s'", report)

            # Fetch and build the skin_dict:
            try:
                skin_dict = build_skin_dict(self.config_dict, report)
            except SyntaxError as e:
                log.error("Syntax error: %s", e)
                log.error("   ****       Report ignored")
                continue

            # Default action is to run the report. Only reason to not run it is
            # if we have a valid report report_timing, and it did not trigger.
            if self.record:
                # StdReport called us not "weectl report run" so look for a report_timing
                # entry if we have one.
                timing_line = skin_dict.get('report_timing')
                if timing_line:
                    # Get a ReportTiming object.
                    timing = ReportTiming(timing_line, skin_dict, self.record['dateTime'],
                                          weewx_root=self.config_dict.get('WEEWX_ROOT', ''))
                    if timing.is_valid:
                        # Get timestamp and interval, so we can check if the
                        # report timing is triggered.
                        _ts = self.record['dateTime']
                        _interval = self.record['interval'] * 60
                        # Is our report timing triggered? timing.is_triggered
                        # returns True if triggered, False if not triggered
                        # and None if an invalid report timing line.
                        if timing.is_triggered(_ts, _ts - _interval) is False:
                            # report timing was valid but not triggered so do
                            # not run the report.
                            log.debug("Report '%s' skipped due to report_timing setting", report)
                            continue
                    else:
                        log.debug("Invalid report_timing setting for report '%s', "
                                  "running report anyway", report)
                        log.debug("       ****  %s", timing.validation_error)

            skin_dir = Path(self.config_dict['WEEWX_ROOT'],
                            skin_dict['SKIN_ROOT'],
                            skin_dict['skin'])

            # Both locale and working directory are process-wide. Acquire the locale lock
            # before changing directory, and restore the directory before releasing it.
            with set_locale(skin_dict.get('lang', '')) as loc, set_cwd(skin_dir) as cwd:
                log.debug("Running generators for report '%s' in directory '%s' with locale '%s'",
                          report, cwd, loc)

                if 'Generators' in skin_dict and 'generator_list' in skin_dict['Generators']:
                    for generator in weeutil.weeutil.option_as_list(
                            skin_dict['Generators']['generator_list']):
                        # Return if we have been told to stop the thread.
                        if self.stop_event and self.stop_event.is_set():
                            log.debug("Stop event is set. Stopping generator '%s'", generator)
                            return
                        try:
                            # Instantiate an instance of the class.
                            obj = weeutil.weeutil.get_object(generator)(
                                self.config_dict,
                                skin_dict,
                                self.gen_ts,
                                self.first_run,
                                self.stn_info,
                                self.record,
                                self.stop_event)
                        except Exception as e:
                            log.error("Unable to instantiate generator '%s'", generator)
                            log.error("        ****  %s", e)
                            weeutil.logger.log_traceback(log.error, "        ****  ")
                            log.error("        ****  Generator ignored")
                            traceback.print_exc()
                            continue

                        try:
                            # Call its start() method
                            obj.start()

                        except Exception as e:
                            # Caught unrecoverable error. Log it, continue on to the
                            # next generator.
                            log.error("Caught unrecoverable exception in generator '%s'",
                                      generator)
                            log.error("        ****  %s", e)
                            weeutil.logger.log_traceback(log.error, "        ****  ")
                            log.error("        ****  Generator terminated")
                            traceback.print_exc()
                            continue

                        finally:
                            obj.finalize()

                else:
                    log.debug("No generators specified for report '%s'", report)


def build_skin_dict(config_dict, report):
    """Find and build the skin_dict for the given report

    Args:
        config_dict (dict): The weewx configuration dictionary.
        report (str): The name of the report.

    Returns:
        dict: The skin dictionary for the given report.
    """

    #######################################################################
    # Start with the defaults in the defaults module. Because we will be modifying it, we need
    # to make a deep copy.
    skin_dict = weeutil.config.deep_copy(weewx.defaults.defaults)

    # Turn off interpolation for the copy. It will interfere with interpretation of delta
    # time fields
    skin_dict.interpolation = False
    # Add the report name:
    skin_dict['REPORT_NAME'] = report

    #######################################################################
    # Add in the global values for log_success and log_failure:
    if 'log_success' in config_dict:
        skin_dict['log_success'] = to_bool(config_dict['log_success'])
    if 'log_failure' in config_dict:
        skin_dict['log_failure'] = to_bool(config_dict['log_failure'])

    #######################################################################
    # Now add the options in the report's skin.conf file.
    # Start by figuring out where it is located.
    skin_config_path = Path(config_dict['WEEWX_ROOT'],
                            config_dict['StdReport']['SKIN_ROOT'],
                            config_dict['StdReport'][report].get('skin', ''),
                            'skin.conf')

    # Retrieve the configuration dictionary for the skin. Wrap it in a try block in case we
    # fail.  It is ok if there is no file - everything for a skin might be defined in the weewx
    # configuration.
    try:
        merge_dict = configobj.ConfigObj(str(skin_config_path),
                                         encoding='utf-8',
                                         interpolation=False,
                                         file_error=True)
    except IOError as e:
        log.debug("Cannot read skin configuration file %s for report '%s': %s",
                  skin_config_path, report, e)
    except SyntaxError as e:
        log.error("Failed to read skin configuration file %s for report '%s': %s",
                  skin_config_path, report, e)
        raise
    else:
        log.debug("Found configuration file %s for report '%s'", skin_config_path, report)
        # If a language is specified, honor it.
        if 'lang' in merge_dict:
            merge_lang(merge_dict['lang'], config_dict, report, skin_dict)
        # If the file has a unit_system specified, honor it.
        if 'unit_system' in merge_dict:
            merge_unit_system(merge_dict['unit_system'], skin_dict)
        # Merge the rest of the config file in:
        weeutil.config.merge_config(skin_dict, merge_dict)

    #######################################################################
    # Merge in the [[Defaults]] section
    if 'Defaults' in config_dict['StdReport']:
        # Because we will be modifying the results, make a deep copy of the section.
        merge_dict = weeutil.config.deep_copy(config_dict)['StdReport']['Defaults']
        # If a language is specified, honor it
        if 'lang' in merge_dict:
            merge_lang(merge_dict['lang'], config_dict, report, skin_dict)
        # If a unit_system is specified, honor it
        if 'unit_system' in merge_dict:
            merge_unit_system(merge_dict['unit_system'], skin_dict)
        weeutil.config.merge_config(skin_dict, merge_dict)

    # Any scalar overrides have lower-precedence than report-specific options, so do them now.
    for scalar in config_dict['StdReport'].scalars:
        skin_dict[scalar] = config_dict['StdReport'][scalar]

    # Finally the report-specific section.
    if report in config_dict['StdReport']:
        # Because we will be modifying the results, make a deep copy of the section.
        merge_dict = weeutil.config.deep_copy(config_dict)['StdReport'][report]
        # If a language is specified, honor it
        if 'lang' in merge_dict:
            merge_lang(merge_dict['lang'], config_dict, report, skin_dict)
        # If a unit_system is specified, honor it
        if 'unit_system' in merge_dict:
            merge_unit_system(merge_dict['unit_system'], skin_dict)
        weeutil.config.merge_config(skin_dict, merge_dict)

    return skin_dict


def merge_unit_system(report_units_base, skin_dict):
    """
    Given a unit system, merge its unit groups into a configuration dictionary
    Args:
        report_units_base (str): A unit base (such as 'us', or 'metricwx')
        skin_dict (dict): A configuration dictionary

    Returns:
        None
    """
    report_units_base = report_units_base.upper()
    # Get the chosen unit system out of units.py, then merge it into skin_dict.
    units_dict = weewx.units.std_groups[
        weewx.units.unit_constants[report_units_base]]
    skin_dict['Units']['Groups'].update(units_dict)


def get_lang_dict(lang_spec, lang_spec_dir, report):
    """Given a language specification, and a directory with language files, return the
     corresponding locale dictionary.

    Args:
        lang_spec (str|None): Language specification string.
            Can be of the form 'en', 'en_AU', or 'en_AU.utf8.
        lang_spec_dir (Path): Path to the directory containing language spec files.
        report (str): The name of the report for which the locale dicationary will be returned.
    Returns:
        dict: The locale dictionary as a ConfigObj
    Raises:
        configobj.SyntaxError: If the language text file contains a syntax error.
    """
    # The results will be merged into this empty dictionary:
    lang_dict = configobj.ConfigObj({}, encoding='utf-8', interpolation=False)

    # Make sure we have a valid directory. If not, return the default.
    if not lang_spec or not lang_spec_dir.is_dir():
        # If no language spec has been specified, or, if this is not a valid language directory,
        # return the empty dictionary
        return lang_dict

    # We allow specs such as 'en_AU'. First look for 'en.conf', then
    # 'en_AU.conf'. The latter adds any specialized Australian spellings.
    # First strip off any coding. For example, 'en_AU.utf8' becomes 'en_AU'.
    lang_country = lang_spec.split('.')[0]
    # Then split the language from the country
    codes = lang_country.split('_')
    if len(codes) == 1:
        # Just a language spec. This results in something like ['en'].
        code_list = [codes[0]]
    else:
        # A language spec and a country code. This results in ['en', 'en_AU'].
        code_list = [codes[0], lang_country]

    # now read them in order.
    for code in code_list:
        # Path to the file
        lang_config_path = lang_spec_dir / (code + '.conf')

        # Retrieve the language dictionary for the requested language. Wrap it in a
        # try block in case we fail.  It is ok if there is no file - everything for a skin
        # might be defined in the weewx configuration.
        try:
            merge_dict = configobj.ConfigObj(str(lang_config_path),
                                             encoding='utf-8',
                                             interpolation=False,
                                             file_error=True)
        except IOError as e:
            log.debug("Cannot read localization file %s for report '%s': %s",
                      lang_config_path, report, e)
            log.debug("**** Using defaults instead.")
            merge_dict = configobj.ConfigObj({}, encoding='utf-8', interpolation=False)
        except SyntaxError as e:
            log.error("Syntax error while reading localization text file %s for report '%s': %s",
                      lang_config_path, report, e)
            raise

        if 'Texts' not in merge_dict:
            merge_dict['Texts'] = {}

        lang_dict.merge(merge_dict)

    # We allow additional specs to be added by extensions. They sit in subdirectories below this one.
    # Recursively search for them:
    for entry in lang_spec_dir.iterdir():
        if entry.is_dir() and entry.name.startswith('lang'):
            # Found a directory with a name that starts with 'lang'. This is a language extension.
            lang_dict.merge(get_lang_dict(lang_spec, entry, report))

    return lang_dict


def merge_lang(lang_spec, config_dict, report, skin_dict):
    # Path to the directory holding the language spec files.
    lang_spec_dir = Path(config_dict['WEEWX_ROOT'],
                         config_dict['StdReport']['SKIN_ROOT'],
                         config_dict['StdReport'][report].get('skin', ''),
                         'lang')
    # Search it for the given language spec.
    lang_dict = get_lang_dict(lang_spec, lang_spec_dir, report)
    # There may or may not be a unit system specified. If so, honor it.
    if 'unit_system' in lang_dict:
        merge_unit_system(lang_dict['unit_system'], skin_dict)
    weeutil.config.merge_config(skin_dict, lang_dict)
    return skin_dict


# =============================================================================
#                    Class ReportGenerator
# =============================================================================

class ReportGenerator:
    """Base class for all report generators."""

    def __init__(self, config_dict,
                 skin_dict,
                 gen_ts,
                 first_run,
                 stn_info,
                 record=None,
                 stop_event=None):
        """
        Parameters:
            config_dict(dict): The configuration dictionary.
            skin_dict (ConfigObj): The skin dictionary with detailed information about
                skins to be applied.
            gen_ts (int): The generation timestamp in seconds since the epoch.
            first_run (bool): Indicates whether this is the first run of the instance.
            stn_info(StationInfo): An instance of weewx.station.StationInfo, with static
                  station information.
            record(dict|None): The current archive record [Optional; default is None]
            stop_event (threading.Event|None): An optional threading event. If set, the
             report generator should exit as soon as possible. Default is None.
        """
        self.config_dict = config_dict
        self.skin_dict = skin_dict
        self.gen_ts = gen_ts
        self.first_run = first_run
        self.stn_info = stn_info
        self.record = record
        self.stop_event = stop_event
        self.db_binder = weewx.manager.DBBinder(self.config_dict)

    def start(self):
        self.run()

    def run(self):
        pass

    def finalize(self):
        self.db_binder.close()


# =============================================================================
#                    Class FtpGenerator
# =============================================================================

class FtpGenerator(ReportGenerator):
    """Class for managing the "FTP generator".

    This will ftp everything in the public_html subdirectory to a webserver."""

    def run(self):
        import weeutil.ftpupload

        # determine how much logging is desired
        log_success = to_bool(weeutil.config.search_up(self.skin_dict, 'log_success', True))
        log_failure = to_bool(weeutil.config.search_up(self.skin_dict, 'log_failure', True))

        t1 = time.time()
        try:
            html_root = self.skin_dict.get('HTML_ROOT')
            if not html_root:
                html_root = self.config_dict['StdReport']['HTML_ROOT']
            local_root = Path(self.config_dict['WEEWX_ROOT'], html_root)
            ftp_data = weeutil.ftpupload.FtpUpload(
                server=self.skin_dict['server'],
                user=self.skin_dict['user'],
                password=self.skin_dict['password'],
                local_root=local_root,
                remote_root=self.skin_dict['path'],
                port=int(self.skin_dict.get('port', 21)),
                name=self.skin_dict['REPORT_NAME'],
                passive=to_bool(self.skin_dict.get('passive', True)),
                secure=to_bool(self.skin_dict.get('secure_ftp', False)),
                debug=weewx.debug,
                secure_data=to_bool(self.skin_dict.get('secure_data', True)),
                reuse_ssl=to_bool(self.skin_dict.get('reuse_ssl', False)),
                encoding=self.skin_dict.get('ftp_encoding', 'utf-8'),
                ciphers=self.skin_dict.get('ciphers')
            )
        except (KeyError, AttributeError):
            log.debug("ftpgenerator: FTP upload not requested. Skipped.")
            return

        max_tries = int(self.skin_dict.get('max_tries', 3))
        for count in range(max_tries):
            try:
                n = ftp_data.run()
            except ftplib.all_errors as e:
                log.error("ftpgenerator: (%d): caught exception '%s': %s", count, type(e), e)
                weeutil.logger.log_traceback(log.error, "        ****  ")
            else:
                if log_success:
                    t2 = time.time()
                    log.info("ftpgenerator: Ftp'd %d files in %0.2f seconds", n, (t2 - t1))
                break
        else:
            # The loop completed normally, meaning the upload failed.
            if log_failure:
                log.error("ftpgenerator: Upload failed")


# =============================================================================
#                    Class RsyncGenerator
# =============================================================================

class RsyncGenerator(ReportGenerator):
    """Class for managing the "rsync generator".

    This will rsync everything in the public_html subdirectory to a server."""

    def run(self):
        import weeutil.rsyncupload
        log_success = to_bool(weeutil.config.search_up(self.skin_dict, 'log_success', True))
        log_failure = to_bool(weeutil.config.search_up(self.skin_dict, 'log_failure', True))

        # We don't try to collect performance statistics about rsync, because
        # rsync will report them for us.  Check the debug log messages.
        try:
            local_root = Path(self.config_dict['WEEWX_ROOT'],
                              self.skin_dict.get('HTML_ROOT',
                                                 self.config_dict['StdReport']['HTML_ROOT']))
            rsync_data = weeutil.rsyncupload.RsyncUpload(
                local_root=local_root,
                remote_root=self.skin_dict['path'],
                server=self.skin_dict['server'],
                user=self.skin_dict.get('user'),
                port=to_int(self.skin_dict.get('port')),
                ssh_options=self.skin_dict.get('ssh_options'),
                rsync_options=self.skin_dict.get('rsync_options'),
                compress=to_bool(self.skin_dict.get('compress', False)),
                delete=to_bool(self.skin_dict.get('delete', False)),
                log_success=log_success,
                log_failure=log_failure
            )
        except KeyError:
            log.debug("rsyncgenerator: Rsync upload not requested. Skipped.")
            return

        try:
            rsync_data.run()
        except IOError as e:
            log.error("rsyncgenerator: Caught exception '%s': %s", type(e), e)


# =============================================================================
#                    Class CopyGenerator
# =============================================================================

class CopyGenerator(ReportGenerator):
    """Class for managing the 'copy generator.'

    This will copy files from the skin subdirectory to the public_html
    subdirectory."""

    def run(self):
        copy_dict = self.skin_dict['CopyGenerator']
        # determine how much logging is desired
        log_success = to_bool(weeutil.config.search_up(copy_dict, 'log_success', True))

        copy_list = []

        if self.first_run:
            # Get the list of files to be copied only at the first
            # invocation of the generator.
            copy_list += weeutil.weeutil.option_as_list(copy_dict.get('copy_once', []))

        # Get the list of files to be copied everytime.
        copy_list += weeutil.weeutil.option_as_list(copy_dict.get('copy_always', []))

        # Figure out the destination of the files
        html_dest_dir = Path(self.config_dict['WEEWX_ROOT'], self.skin_dict['HTML_ROOT'])

        # The copy list can contain wildcard characters. Go through the
        # list globbing any character expansions
        ncopy = 0
        for pattern in copy_list:
            # Guard against an empty pattern
            if not pattern:
                continue
            # Glob this pattern; then go through each resultant path:
            for path in Path().glob(pattern):
                ncopy += weeutil.weeutil.deep_copy_path(path, html_dest_dir)
        if log_success and ncopy:
            log.debug("Copied %d files to %s", ncopy, html_dest_dir)


# ===============================================================================
#                    Class ReportTiming
# ===============================================================================

class ReportTiming:
    """Class for processing a CRON like line and determining whether it should
    be fired for a given time.

    The following CRON like capabilities are supported:
    - There are two ways to specify the day the line is fired, DOM and DOW. A
      match on either all other fields and either DOM or DOW will casue the
      line to be fired.
    - first-last, *. Matches all possible values for the field concerned.
    - step, /x. Matches every xth minute/hour/day etc. May be bounded by a list
      or range.
    - range, lo-hi. Matches all values from lo to hi inclusive. Ranges using
      month and day names are not supported.
    - lists, x,y,z. Matches those items in the list. List items may be a range.
      Lists using month and day names are not supported.
    - month names. Months may be specified by number 1..12 or first 3 (case-
      insensitive) letters of the English month name jan..dec.
    - weekday names. Weekday names may be specified by number 0..7
      (0,7 = Sunday) or first 3 (case-insensitive) letters of the English
      weekday names sun..sat.
    - nicknames. Following nicknames are supported:
        @yearly   : Run once a year,  ie "0 0 1 1 *"
        @annually : Run once a year,  ie "0 0 1 1 *"
        @monthly  : Run once a month, ie "0 0 1 * *"
        @weekly   : Run once a week,  ie "0 0 * * 0"
        @daily    : Run once a day,   ie "0 0 * * *"
        @hourly   : Run once an hour, ie "0 * * * *"
    - if the timing is given with @createIfMissing the report generation is
      allowed to occur if files that the report would generate doesn't exist
      or if the extension has been updated and the modified file times in the
      skin directory are newer even if the report_timing would normally fail

    Useful ReportTiming class attributes:

    is_valid:         Whether passed line is a valid line or not.
    validation_error: Error message if passed line is an invalid line.
    raw_line:         Raw line data passed to ReportTiming.
    line:             5 item list representing the 5 date/time fields after the
                      raw line has been processed and dom/dow named parameters
                      replaced with numeric equivalents.
    """

    def __init__(self, raw_line, skin_dict, dateTime, weewx_root=''):
        """Initialises a ReportTiming object.

        Processes raw line to produce 5 field line suitable for further
        processing.

        Args:
            raw_line (str|list): The raw line to be processed.
            skin_dict (dict): The skin dictionary.
            dateTime (int|float): The timestamp to be used for the report.
            weewx_root (str): WEEWX_ROOT, used to resolve a relative SKIN_ROOT and
                HTML_ROOT for @createIfMissing. [Optional; default is '']
        """

        # initialise some properties
        self.is_valid = None
        self.validation_error = None
        self.create_if_missing = False
        self.skin_dict = skin_dict
        self.dateTime = dateTime
        self.weewx_root = weewx_root

        # To simplify error reporting keep a copy of the raw line passed to us
        # as a string. The raw line could be a list if it included any commas.
        # Assume a string but catch the error if it is a list and join the list
        # elements to make a string
        try:
            line_str = raw_line.strip()
        except AttributeError:
            line_str = ','.join(raw_line).strip()
        self.raw_line = line_str
        # do some basic checking of the line for unsupported characters
        for unsupported_char in ('%', '#', 'L', 'W'):
            if unsupported_char in line_str:
                self.is_valid = False
                self.validation_error = "Unsupported character '%s' in '%s'." % (unsupported_char,
                                                                                 self.raw_line)
                return

        if "@createIfMissing" in line_str:
            self.create_if_missing = True
            # Allow whitespace around the comma, eg "@monthly, @createIfMissing" given as a
            # quoted string, which reaches us as is rather than as a list
            line_str = ",".join(part for part in line_str.split(",")
                                if part.strip() != "@createIfMissing").strip()
            self.raw_line = line_str

        # Six special time definition 'nicknames' are supported which replace
        # the line elements with pre-determined values. These nicknames start
        # with the @ character. Check for any of these nicknames and substitute
        # the corresponding line.
        for nickname, nn_line in NICKNAME_MAP.items():
            if line_str == nickname:
                line_str = nn_line
                break
        fields = line_str.split(None, 5)
        if len(fields) < 5:
            # Not enough fields
            self.is_valid = False
            self.validation_error = "Insufficient fields found in '%s'" % self.raw_line
            return
        elif len(fields) == 5:
            fields.append(None)
        # extract individual line elements
        minutes, hours, dom, months, dow, _extra = fields
        # save individual fields
        self.line = [minutes, hours, dom, months, dow]
        # is DOM restricted ie is DOM not '*'
        self.dom_restrict = self.line[2] != '*'
        # is DOW restricted ie is DOW not '*'
        self.dow_restrict = self.line[4] != '*'
        # decode the line and generate a set of possible values for each field
        (self.is_valid, self.validation_error) = self.decode_fields()

    def decode_fields(self):
        """Decode each field and store the sets of valid values.

        Set of valid values is stored in self.decode. Self.decode can only be
        considered valid if self.is_valid is True. Returns a 2-way tuple
        (True|False, ERROR MESSAGE). First item is True is the line is valid
        otherwise False. ERROR MESSAGE is None if the line is valid otherwise a
        string containing a short error message.

        Returns:
            tuple(bool, str|None): A 2-way tuple (is_valid, error_message).
        """

        # set a list to hold our decoded ranges
        self.decode = []
        try:
            # step through each field and its associated range, names and maps
            for field, span, names, mapp in zip(self.line, SPANS, NAMES, MAPS):
                field_set = self.parse_field(field, span, names, mapp)
                self.decode.append(field_set)
            # if we are this far then our line is valid so return True and no
            # error message
            return True, None
        except ValueError as e:
            # we picked up a ValueError in self.parse_field() so return False
            # and the error message
            return False, e

    def parse_field(self, field, span, names, mapp, is_rorl=False):
        """Return the set of valid values for a field.

        Parses and validates a field and if the field is valid returns a set
        containing all the possible field values. Called recursively to
        parse sub-fields (e.g., lists of ranges). If a field is invalid a
        ValueError is raised.

        Args:
            field (str):   String containing the raw field to be parsed.
            span (tuple):    Tuple representing the lower and upper numeric values the
                     field may take. Format is (lower, upper).
            names (tuple):   Tuple containing all valid named values for the field. For
                     numeric only fields the tuple is empty.
            mapp (tuple):    Tuple of 2 way tuples mapping named values to numeric
                     equivalents. Format is ((name1, numeric1), ...
                     (namex, numericx)). For numeric only fields the tuple is empty.
            is_rorl (bool): Is field part of a range or list. Either True or False.

        Returns:
            set: The set of valid values for the field.
        """

        field = field.strip()
        if field == '*':  # first-last
            # simply return a set of all poss values
            return set(range(span[0], span[1] + 1))
        elif field.isdigit():  # just a number
            # If it's a DOW then replace any 7s with 0
            _field = field.replace('7', '0') if span == DOW else field
            # its valid if it's within our span
            if span[0] <= int(_field) <= span[1]:
                # it's valid so return the field itself as a set
                return {int(_field)}
            else:
                # invalid field value so raise ValueError
                raise ValueError("Invalid field value '%s' in '%s'" % (field,
                                                                       self.raw_line))
        elif field.lower() in names:  # an abbreviated name
            # abbreviated names are only valid if not used in a range or list
            if not is_rorl:
                # replace all named values with numbers
                _field = field
                for _name, _ord in mapp:
                    _field = _field.replace(_name, str(_ord))
                # its valid if it's within our span
                if span[0] <= int(_field) <= span[1]:
                    # it's valid so return the field itself as a set
                    return {int(_field)}
                else:
                    # invalid field value so raise ValueError
                    raise ValueError("Invalid field value '%s' in '%s'" % (field,
                                                                           self.raw_line))
            else:
                # invalid use of abbreviated name so raise ValueError
                raise ValueError("Invalid use of abbreviated name '%s' in '%s'" % (field,
                                                                                   self.raw_line))
        elif ',' in field:  # we have a list
            # get the first list item and the rest of the list
            _first, _rest = field.split(',', 1)
            # get _first as a set using a recursive call
            _first_set = self.parse_field(_first, span, names, mapp, True)
            # get _rest as a set using a recursive call
            _rest_set = self.parse_field(_rest, span, names, mapp, True)
            # return the union of the _first and _rest sets
            return _first_set | _rest_set
        elif '/' in field:  # a step
            # get the value and the step
            _val, _step = field.split('/', 1)
            # step is valid if it is numeric
            if _step.isdigit():
                # get _val as a set using a recursive call
                _val_set = self.parse_field(_val, span, names, mapp, True)
                # get the set of all possible values using _step
                _lowest = min(_val_set)
                _step_set = set([x for x in _val_set if ((x - _lowest) % int(_step) == 0)])
                # return the intersection of the _val and _step sets
                return _val_set & _step_set
            else:
                # invalid step so raise ValueError
                raise ValueError("Invalid step value '%s' in '%s'" % (field,
                                                                      self.raw_line))
        elif '-' in field:  # we have a range
            # get the lo and hi values of the range
            lo, hi = field.split('-', 1)
            # if lo is numeric and in the span range then the range is valid if
            # hi is valid
            if lo.isdigit() and span[0] <= int(lo) <= span[1]:
                # if hi is numeric and in the span range and greater than or
                # equal to lo then the range is valid
                if hi.isdigit() and int(hi) >= int(lo) and span[0] <= int(hi) <= span[1]:
                    # valid range so return a set of the range
                    return set(range(int(lo), int(hi) + 1))
                else:
                    # something is wrong, we have an invalid field
                    raise ValueError("Invalid range specification '%s' in '%s'" % (field,
                                                                                   self.raw_line))
            else:
                # something is wrong with lo, we have an invalid field
                raise ValueError("Invalid range specification '%s' in '%s'" % (field,
                                                                               self.raw_line))
        else:
            # we have something I don't know how to parse so raise a ValueError
            raise ValueError("Invalid field '%s' in '%s'" % (field,
                                                             self.raw_line))

    def is_triggered(self, ts_hi, ts_lo=None):
        """Determine if CRON like line is to be triggered.

        Return True if line is triggered between timestamps ts_lo and ts_hi
        (exclusive on ts_lo inclusive on ts_hi), False if it is not
        triggered or None if the line is invalid or ts_hi is not valid.
        If ts_lo is not specified check for triggering on ts_hi only.

        Args:
            ts_hi (int|float):  Timestamp of latest time to be checked for triggering.
            ts_lo (int|float|None):  Timestamp used for earliest time in range of times to be
                    checked for triggering. May be omitted in which case only
                    ts_hi is checked.

        Returns:
            bool|None: True if triggered, False if not triggered, None if the line is
                invalid or ts_hi is not valid.
        """

        if self.is_valid and self.create_if_missing:
            # check for missing files

            # SKIN_ROOT and HTML_ROOT may be relative to WEEWX_ROOT, and weewxd doesn't run
            # with WEEWX_ROOT as its working directory
            skin_dir = os.path.join(self.weewx_root, self.skin_dict["SKIN_ROOT"],
                                    self.skin_dict["skin"])
            html_dest_dir = os.path.join(self.weewx_root, self.skin_dict["HTML_ROOT"])

            if os.path.exists(skin_dir):
                if os.path.exists(html_dest_dir):
                    templates = dict_search(self.skin_dict.get("CheetahGenerator", None), "template")
                    for template in templates:
                        if not template.endswith(".tmpl"):
                            continue

                        template_filename = os.path.join(skin_dir, template)
                        if os.path.exists(template_filename):
                            output_filename = os.path.join(html_dest_dir, getFileName(template, self.dateTime))
                            if not os.path.exists(output_filename):
                                log.debug(f"{output_filename} should exist but doesn't, allowing report generation")
                                return True

                            template_mtime = os.path.getmtime(template_filename)
                            output_mtime = os.path.getmtime(output_filename)

                            if template_mtime > output_mtime:
                                log.debug(f"{output_filename} exists but is older than {template_filename}, allowing report generation")
                                return True

                else:
                    log.debug(f"{html_dest_dir} should exist but doesn't, allowing report generation")
                    return True

        if self.is_valid and ts_hi is not None:
            # setup ts range to iterate over
            if ts_lo is None:
                _range = [int(ts_hi)]
            else:
                # CRON like line has a 1-minute resolution so step backwards every
                # 60 sec.
                _range = list(range(int(ts_hi), int(ts_lo), -60))
            # Iterate through each ts in our range. All we need is one ts that
            # triggers the line.
            for _ts in _range:
                # convert ts to timetuple and extract required data
                trigger_dt = datetime.datetime.fromtimestamp(_ts)
                trigger_tt = trigger_dt.timetuple()
                month, dow, day, hour, minute = (trigger_tt.tm_mon,
                                                 (trigger_tt.tm_wday + 1) % 7,
                                                 trigger_tt.tm_mday,
                                                 trigger_tt.tm_hour,
                                                 trigger_tt.tm_min)
                # construct a tuple so we can iterate over and process each
                # field
                element_tuple = list(zip((minute, hour, day, month, dow),
                                         self.line,
                                         SPANS,
                                         self.decode))
                # Iterate over each field and check if it will prevent
                # triggering. Remember, we only need a match on either DOM or
                # DOW but all other fields must match.
                dom_match = False
                dom_restricted_match = False
                for period, _field, field_span, decode in element_tuple:
                    if period in decode:
                        # we have a match
                        if field_span == DOM:
                            # we have a match on DOM, but we need to know if it
                            # was a match on a restricted DOM field
                            dom_match = True
                            dom_restricted_match = self.dom_restrict
                        elif field_span == DOW and not (
                                dom_restricted_match or self.dow_restrict or dom_match):
                            break
                        continue
                    elif field_span == DOW and dom_restricted_match or field_span == DOM:
                        # No match but consider it a match if this field is DOW,
                        # and we already have a DOM match. Also, if we didn't
                        # match on DOM then continue as we might match on DOW.
                        continue
                    else:
                        # The field will prevent the line from triggerring for
                        # this ts so we break and move to the next ts.
                        break
                else:
                    # If we arrived here then all fields match and the line
                    # would be triggered on this ts so return True.
                    return True
            # If we are here it is because we broke out of all inner for loops
            # and the line was not triggered so return False.
            return False
        else:
            # Our line is not valid, or we do not have a timestamp to use,
            # return None
            return None
