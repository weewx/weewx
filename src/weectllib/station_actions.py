#
#    Copyright (c) 2009-2024 Tom Keffer <tkeffer@gmail.com>
#
#    See the file LICENSE.txt for your rights.
#
"""Install or reconfigure a configuration file"""

import getpass
import grp
import logging
import os
import os.path
import re
import shutil
import stat
import sys
import urllib.parse

# importlib.resources is 3.7 or later, importlib_resources is the backport
try:
    import importlib.resources as importlib_resources
except:
    import importlib_resources

import configobj

import weecfg.update_config
import weeutil.config
import weeutil.weeutil
import weewx
from weeutil.weeutil import to_float, to_bool, bcolors

log = logging.getLogger('weectl-station')


def station_create(weewx_root=None,
                   rel_config_path=None,
                   driver=None,
                   location=None,
                   altitude=None,
                   latitude=None, longitude=None,
                   register=None, station_url=None,
                   unit_system=None,
                   skin_root=None,
                   sqlite_root=None,
                   html_root=None,
                   examples_root=None,
                   user_root=None,
                   dist_config_path=None,
                   no_prompt=False,
                   dry_run=False):
    """Create a brand-new station data area at weewx_root, then equip it with a
    configuration file.

    Args:
        weewx_root (str|None): Path to the station data area to be created. Default is
            None, which uses a default location.
        rel_config_path (str|None): Path to the configuration file, relative to
            weewx_root. Default is None, which uses "weewx.conf".
        driver (str|None): The driver to use. Default is None, which uses the simulator.
        location (str|None): A description of the station. Default is None.
        altitude (str|None): The station altitude, with units, separated by a comma.
            Default is None.
        latitude (str|None): The station latitude, in decimal degrees. Default is None.
        longitude (str|None): The station longitude, in decimal degrees. Default is None.
        register (str|None): 'y' to register this station in the weewx registry, 'n'
            otherwise. Default is None.
        station_url (str|None): Unique URL to be used if registering the station.
            Default is None.
        unit_system (str|None): The unit system to use ('us', 'metricwx', or 'metric').
            Default is None.
        skin_root (str|None): Where to put the skins, relative to WEEWX_ROOT. Default
            is None.
        sqlite_root (str|None): Where to put the SQLite database, relative to
            WEEWX_ROOT. Default is None.
        html_root (str|None): Where to put the generated HTML and images, relative to
            WEEWX_ROOT. Default is None.
        examples_root (str|None): Where to put the examples, relative to WEEWX_ROOT.
            Default is None.
        user_root (str|None): Where to put the user extensions, relative to WEEWX_ROOT.
            Default is None.
        dist_config_path (str|None): Use this configuration file as the new
            configuration file, instead of the one from package resources. Default is
            None.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
        dry_run (bool): True to print what would happen, but not actually do it.
            Default is False.

    Returns:
        configobj.ConfigObj: The newly created configuration dictionary.
    """

    if dry_run:
        print("This is a dry run. Nothing will actually be done.")

    # Invert the relationship between weewx_root and the relative path to the config file.
    # When done, weewx_root will be relative to the directory the config file will be in.
    config_path, rel_weewx_root = _calc_paths(weewx_root, rel_config_path)

    # Make sure there is not a configuration file at the designated location.
    if os.path.exists(config_path):
        raise weewx.ViolatedPrecondition(f"Config file {config_path} already exists")

    print(f"Creating configuration file {bcolors.BOLD}{config_path}{bcolors.ENDC}")

    # If a distribution configuration was specified, use the contents from that
    # for the new configuration. Otherwise, extract the contents from the
    # configuration file in the python package resources.
    if dist_config_path:
        dist_config_dict = configobj.ConfigObj(dist_config_path, encoding='utf-8', file_error=True)
    else:
        # Retrieve the new configuration file from package resources:
        with weeutil.weeutil.get_resource_fd('weewx_data', 'weewx.conf') as fd:
            dist_config_dict = configobj.ConfigObj(fd, encoding='utf-8', file_error=True)

    dist_config_dict['WEEWX_ROOT_CONFIG'] = rel_weewx_root
    config_dir = os.path.dirname(config_path)
    dist_config_dict['WEEWX_ROOT'] = os.path.abspath(os.path.join(config_dir, rel_weewx_root))

    # Modify the configuration dictionary config_dict, prompting if necessary.
    config_config(config_dict=dist_config_dict,
                  config_path=config_path,
                  driver=driver,
                  location=location,
                  altitude=altitude,
                  latitude=latitude, longitude=longitude,
                  register=register, station_url=station_url,
                  unit_system=unit_system,
                  skin_root=skin_root,
                  sqlite_root=sqlite_root,
                  html_root=html_root,
                  user_root=user_root,
                  no_prompt=no_prompt)
    copy_skins(dist_config_dict, dry_run=dry_run)
    copy_examples(dist_config_dict, examples_root=examples_root, dry_run=dry_run)
    copy_user(dist_config_dict, user_root=user_root, dry_run=dry_run)
    copy_util(config_path, dist_config_dict, dry_run=dry_run)

    print(f"Saving configuration file {config_path}")
    if dry_run:
        print("This was a dry run. Nothing was actually done.")
    else:
        # Save the results. No backup.
        weecfg.save(dist_config_dict, config_path)
    return dist_config_dict


def _calc_paths(weewx_root=None, rel_config_path=None):
    """When creating a station, the config path is specified relative to WEEWX_ROOT.
    However, within the configuration file, WEEWX_ROOT is relative to the location
    of the config file. So, we need to invert their relationships.

    Args:
        weewx_root (str): A path to the station data area.
        rel_config_path (str): A path relative to weewx_root where the configuration
            file will be located.

    Returns:
        tuple[str, str]: A 2-way tuple containing the absolute path to the config file, and
            the path to the station data area, relative to the config file
    """
    # Apply defaults if necessary:
    if not weewx_root:
        weewx_root = weecfg.default_weewx_root
    if not rel_config_path:
        rel_config_path = 'weewx.conf'

    # Convert to absolute paths
    abs_weewx_root = os.path.abspath(weewx_root)
    abs_config_path = os.path.abspath(os.path.join(abs_weewx_root, rel_config_path))

    # Get WEEWX_ROOT relative to the directory the configuration file is sitting in:
    final_weewx_root = os.path.relpath(weewx_root, os.path.dirname(abs_config_path))
    # Don't let the relative path get out of hand. If we have to ascend more than two levels,
    # use the absolute path:
    if '../..' in final_weewx_root:
        final_weewx_root = abs_weewx_root
    return abs_config_path, final_weewx_root


def station_reconfigure(config_dict,
                        driver=None,
                        location=None,
                        altitude=None,
                        latitude=None, longitude=None,
                        register=None, station_url=None,
                        unit_system=None,
                        weewx_root=None,
                        skin_root=None,
                        sqlite_root=None,
                        html_root=None,
                        user_root=None,
                        no_prompt=False,
                        no_backup=False,
                        dry_run=False):
    """Reconfigure an existing station

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        driver (str|None): The new driver to use. Default is None, which uses the old
            driver.
        location (str|None): A new description for the station. Default is None, which
            uses the old description.
        altitude (str|None): The new station altitude, with units, separated by a
            comma. Default is None, which uses the old altitude.
        latitude (str|None): The new station latitude, in decimal degrees. Default is
            None, which uses the old latitude.
        longitude (str|None): The new station longitude, in decimal degrees. Default is
            None, which uses the old longitude.
        register (str|None): 'y' to register this station in the weewx registry, 'n'
            otherwise. Default is None, which uses the old value.
        station_url (str|None): A new unique URL to be used if registering the station.
            Default is None, which uses the old URL.
        unit_system (str|None): The new unit system to use ('us', 'metricwx', or
            'metric'). Default is None, which uses the old unit system.
        weewx_root (str|None): A new path to the WeeWX station data area. Default is
            None, which uses the old path.
        skin_root (str|None): New location where to find the skins, relative to
            WEEWX_ROOT. Default is None, which uses the old location.
        sqlite_root (str|None): New location where to find the SQLite database,
            relative to WEEWX_ROOT. Default is None, which uses the old location.
        html_root (str|None): New location where to put the generated HTML and images,
            relative to WEEWX_ROOT. Default is None, which uses the old location.
        user_root (str|None): New location where to find the user extensions, relative
            to WEEWX_ROOT. Default is None, which uses the old location.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
        no_backup (bool): True to not backup the old configuration file. Default is
            False.
        dry_run (bool): True to print what would happen, but not actually do it.
            Default is False.
    """

    if weewx_root:
        config_dict['WEEWX_ROOT_CONFIG'] = weewx_root
        config_dict['WEEWX_ROOT'] = os.path.abspath(
            os.path.join(os.path.dirname(config_dict['config_path']), weewx_root))
    config_config(config_dict,
                  config_path=config_dict['config_path'],
                  driver=driver,
                  location=location,
                  altitude=altitude,
                  latitude=latitude, longitude=longitude,
                  register=register, station_url=station_url,
                  unit_system=unit_system,
                  skin_root=skin_root,
                  sqlite_root=sqlite_root,
                  html_root=html_root,
                  user_root=user_root,
                  no_prompt=no_prompt)

    print(f"Saving configuration file {config_dict['config_path']}")
    if dry_run:
        print("This was a dry run. Nothing was actually done.")
    else:
        # Save the results, possibly with a backup.
        backup_path = weecfg.save(config_dict, config_dict['config_path'], not no_backup)
        if backup_path:
            print(f"Saved old configuration file as {backup_path}")


def config_config(config_dict,
                  config_path,
                  driver=None,
                  location=None,
                  altitude=None,
                  latitude=None, longitude=None,
                  register=None, station_url=None,
                  unit_system=None,
                  skin_root=None,
                  sqlite_root=None,
                  html_root=None,
                  user_root=None,
                  no_prompt=False):
    """Set the various options in a configuration file

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        config_path (str): Path to the configuration file.
        driver (str|None): The driver to use. Default is None.
        location (str|None): A description of the station. Default is None.
        altitude (str|None): The station altitude, with units. Default is None.
        latitude (str|None): The station latitude, in decimal degrees. Default is None.
        longitude (str|None): The station longitude, in decimal degrees. Default is
            None.
        register (str|None): 'y' to register this station in the weewx registry, 'n'
            otherwise. Default is None.
        station_url (str|None): Unique URL to be used if registering the station.
            Default is None.
        unit_system (str|None): The unit system to use ('us', 'metricwx', or 'metric').
            Default is None.
        skin_root (str|None): Where to put the skins, relative to WEEWX_ROOT. Default
            is None.
        sqlite_root (str|None): Where to put the SQLite database, relative to
            WEEWX_ROOT. Default is None.
        html_root (str|None): Where to put the generated HTML and images, relative to
            WEEWX_ROOT. Default is None.
        user_root (str|None): Where to put the user extensions, relative to WEEWX_ROOT.
            Default is None.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
    """
    print(f"Processing configuration file {config_path}")
    config_location(config_dict, location=location, no_prompt=no_prompt)
    config_altitude(config_dict, altitude=altitude, no_prompt=no_prompt)
    config_latlon(config_dict, latitude=latitude, longitude=longitude, no_prompt=no_prompt)
    config_units(config_dict, unit_system=unit_system, no_prompt=no_prompt)
    config_driver(config_dict, driver=driver, no_prompt=no_prompt)
    config_registry(config_dict, register=register, station_url=station_url, no_prompt=no_prompt)
    config_roots(config_dict, skin_root, html_root, sqlite_root, user_root)


def config_location(config_dict, location=None, no_prompt=False):
    """Set the location option.

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        location (str|None): A description of the station. Default is None.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
    """
    if 'Station' not in config_dict:
        return

    default_location = config_dict['Station'].get('location', "WeeWX station")

    if location is not None:
        final_location = location
    elif not no_prompt:
        print("\nGive a description of the station. This will be used for the title "
              "of reports.")
        ans = input(f"description [{default_location}]: ").strip()
        final_location = ans if ans else default_location
    else:
        final_location = default_location
    config_dict['Station']['location'] = final_location


def config_altitude(config_dict, altitude=None, no_prompt=False):
    """Set a (possibly new) value and unit for altitude.

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        altitude (str): A string with value and unit, separated with a comma.
            For example, "50, meter". Optional.
        no_prompt(bool):  Do not prompt the user for a value.
    """
    if 'Station' not in config_dict:
        return

    # Start with assuming the existing value:
    default_altitude = config_dict['Station'].get('altitude', ["0", 'foot'])
    # Was a new value provided as an argument?
    if altitude is not None:
        # Yes. Extract and validate it.
        value, unit = altitude.split(',')
        # Fail hard if the value cannot be converted to a float
        float(value)
        # Fail hard if the unit is unknown:
        unit = unit.strip().lower()
        if unit not in ['foot', 'meter']:
            raise ValueError(f"Unknown altitude unit {unit}")
        # All is good. Use it.
        final_altitude = [value, unit]
    elif not no_prompt:
        print("\nSpecify altitude, with units 'foot' or 'meter'.  For example:")
        print("  35, foot")
        print("  12, meter")
        msg = "altitude [%s]: " % weeutil.weeutil.list_as_string(default_altitude)
        final_altitude = None

        while final_altitude is None:
            ans = input(msg).strip()
            if ans:
                try:
                    value, unit = ans.split(',')
                except ValueError:
                    print("You must specify a value and unit. For example: 200, meter")
                    continue
                try:
                    # Test whether the first token can be converted into a
                    # number. If not, an exception will be raised.
                    float(value)
                except ValueError:
                    print(f"Unable to convert '{value}' to an altitude.")
                    continue
                unit = unit.strip().lower()
                if unit == 'feet':
                    unit = 'foot'
                elif unit == 'meters':
                    unit = 'meter'
                if unit not in ['foot', 'meter']:
                    print(f"Unknown unit '{unit}'. Must be 'foot' or 'meter'.")
                    continue
                final_altitude = [value.strip(), unit]
            else:
                # The user gave the null string. We're done
                final_altitude = default_altitude
    else:
        # If we got here, there was no value in the args and we cannot prompt. Use the default.
        final_altitude = default_altitude

    config_dict['Station']['altitude'] = final_altitude


def config_latlon(config_dict, latitude=None, longitude=None, no_prompt=False):
    """Set a (possibly new) value for latitude and longitude

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        latitude (str|None): The latitude. If specified, no prompting will happen.
        longitude (str|None): The longitude. If specified no prompting will happen.
        no_prompt(bool):  Do not prompt the user for a value.
    """

    if "Station" not in config_dict:
        return

    # Use the existing value, if any, as the default:
    default_latitude = to_float(config_dict['Station'].get('latitude', 0.0))
    # Was a new value provided as an argument?
    if latitude is not None:
        # Yes. Use it
        final_latitude = latitude
    elif not no_prompt:
        # No value provided as an argument. Prompt for a new value
        print("\nSpecify latitude in decimal degrees, negative for south.")
        final_latitude = weecfg.prompt_with_limits("latitude", default_latitude, -90, 90)
    else:
        # If we got here, there was no value provided as an argument, yet we cannot prompt.
        # Use the default.
        final_latitude = default_latitude

    # Set the value in the config file
    config_dict['Station']['latitude'] = float(final_latitude)

    # Similar, except for longitude
    default_longitude = to_float(config_dict['Station'].get('longitude', 0.0))
    # Was a new value provided on the command line?
    if longitude is not None:
        # Yes. Use it
        final_longitude = longitude
    elif not no_prompt:
        # No command line value. Prompt for a new value
        print("Specify longitude in decimal degrees, negative for west.")
        final_longitude = weecfg.prompt_with_limits("longitude", default_longitude, -180, 180)
    else:
        # If we got here, there was no value provided as an argument, yet we cannot prompt.
        # Use the default.
        final_longitude = default_longitude

    # Set the value in the config file
    config_dict['Station']['longitude'] = float(final_longitude)


def config_units(config_dict, unit_system=None, no_prompt=False):
    """Determine the unit system to use

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        unit_system (str|None): The unit system to use ('us', 'metricwx', or 'metric').
            Default is None.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
    """

    default_unit_system = None
    try:
        # Look for option 'unit_system' in [StdReport]
        default_unit_system = config_dict['StdReport']['unit_system']
    except KeyError:
        try:
            default_unit_system = config_dict['StdReport']['Defaults']['unit_system']
        except KeyError:
            # there is no default unit system specified
            pass

    if unit_system:
        final_unit_system = unit_system
    elif not no_prompt:
        print("\nChoose a unit system for the reports. Later, you can modify")
        print("your choice, or choose a combination of units. Unit systems")
        print("include:")
        print(f"  {bcolors.BOLD}us{bcolors.ENDC}         (ºF, inHg, in, mph)")
        print(f"  {bcolors.BOLD}metricwx{bcolors.ENDC}   (ºC, mbar, mm, m/s)")
        print(f"  {bcolors.BOLD}metric{bcolors.ENDC}     (ºC, mbar, cm, km/h)")

        # prompt for a unit system
        options = ['us', 'metricwx', 'metric']
        final_unit_system = weecfg.prompt_with_options(f"unit system",
                                                       default_unit_system,
                                                       options)
    else:
        final_unit_system = default_unit_system

    if final_unit_system and 'StdReport' in config_dict:
        if 'Defaults' in config_dict['StdReport']:
            # If there is a Defaults section, insert the unit_system there
            # First, get rid of anything under [StdReport]
            config_dict['StdReport'].pop('unit_system', None)
            # Then add it under [[Defaults]]
            config_dict['StdReport']['Defaults']['unit_system'] = final_unit_system
        elif 'unit_system' in config_dict['StdReport']:
            # otherwise, respect the old configuration
            config_dict['StdReport']['unit_system'] = final_unit_system


def config_driver(config_dict, driver=None, no_prompt=False):
    """Do what's necessary to create or reconfigure a driver in the configuration file.

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary
        driver (str): The driver to use. Something like 'weewx.drivers.fousb'.
            Usually this comes from the command line. Default is None, which means prompt the user.
            If no_prompt has been specified, then use the simulator.
        no_prompt (bool): False to prompt the user. True to not allow prompts. Default is False.
    """
    # The existing driver is the default. If there is no existing driver, use the simulator.
    try:
        station_type = config_dict['Station']['station_type']
        default_driver = config_dict[station_type]['driver']
    except KeyError:
        default_driver = 'weewx.drivers.simulator'

    # Was a driver specified in the args?
    if driver is not None:
        # Yes. Use it
        final_driver = driver
    elif not no_prompt:
        # Prompt for a suitable driver
        final_driver = weecfg.prompt_for_driver(default_driver)
    else:
        # If we got here, a driver was not specified in the args, and we can't prompt the user.
        # So, use the default.
        final_driver = default_driver

    # We've selected a driver. Now we need to get a stanza to go along with it.
    # Look up driver info, and get the driver editor. The editor provides a default stanza,
    # and allows prompt-based editing of the stanza. Fail hard if the driver fails to load.
    driver_editor, driver_name, driver_version = weecfg.load_driver_editor(final_driver)
    # If the user has supplied a name for the driver stanza, then use it. Otherwise, use the one
    # supplied by the driver.
    log.info(f'Using {driver_name} version {driver_version} ({driver})')

    # Get a driver stanza, if possible
    stanza = None
    if driver_name:
        if driver_editor:
            # if a previous stanza exists for this driver, grab it
            if driver_name in config_dict:
                # We must get the original stanza as a long string with embedded newlines.
                orig_stanza = configobj.ConfigObj(interpolation=False)
                orig_stanza[driver_name] = config_dict[driver_name]
                orig_stanza_text = '\n'.join(orig_stanza.write())
            else:
                orig_stanza_text = None

            # let the driver process the stanza or give us a new one
            stanza_text = driver_editor.get_conf(orig_stanza_text)
            stanza = configobj.ConfigObj(stanza_text.splitlines())
        else:
            # No editor. If the original config_dict has the stanza use that. Otherwise, a blank
            # stanza.
            stanza = configobj.ConfigObj(interpolation=False)
            stanza[driver_name] = config_dict.get(driver_name, {})

    # If we have a stanza, inject it into the configuration dictionary
    if stanza and driver_name:
        # Ensure that the driver field matches the path to the actual driver
        stanza[driver_name]['driver'] = final_driver
        # Insert the stanza in the configuration dictionary:
        config_dict[driver_name] = stanza[driver_name]
        # Add a major comment deliminator:
        config_dict.comments[driver_name] = weecfg.major_comment_block
        # If we have a [Station] section, move the new stanza to just after it
        if 'Station' in config_dict:
            weecfg.reorder_sections(config_dict, driver_name, 'Station', after=True)
            # make the stanza the station type
            config_dict['Station']['station_type'] = driver_name
        # Give the user a chance to modify the stanza:
        if not no_prompt:
            settings = weecfg.prompt_for_driver_settings(final_driver,
                                                         config_dict.get(driver_name, {}))
            config_dict[driver_name].merge(settings)

    if driver_editor:
        # One final chance for the driver to modify other parts of the configuration
        driver_editor.modify_config(config_dict)


def config_registry(config_dict, register=None, station_url=None, no_prompt=False):
    """Configure whether to include the station in the weewx.com registry.

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        register (str|None): 'y' to register this station in the weewx registry, 'n'
            otherwise. Default is None.
        station_url (str|None): Unique URL to be used if registering the station.
            Default is None.
        no_prompt (bool): True to not prompt. Use default values. Default is False.
    """

    try:
        config_dict['Station']
        config_dict['StdRESTful']['StationRegistry']
    except KeyError:
        print('No [[StationRegistry]] section found.')
        return

    default_register = to_bool(
        config_dict['StdRESTful']['StationRegistry'].get('register_this_station', False))
    default_station_url = config_dict['Station'].get('station_url')

    if register is not None:
        final_register = to_bool(register)
        final_station_url = station_url or default_station_url
    elif not no_prompt:
        print("\nYou can register the station on weewx.com, where it will be included in a")
        print("map. If you choose to register, you will also need a unique URL to identify ")
        print("the station (such as a website, or a WeatherUnderground link).")
        default_prompt = 'y' if default_register else 'n'
        ans = weeutil.weeutil.y_or_n(f"register this station (y/n)? "
                                     f"[{default_prompt}] ",
                                     default=default_register)
        final_register = to_bool(ans)
        if final_register:
            print("\nNow give a unique URL for the station. A Weather Underground ")
            print("URL such as https://www.wunderground.com/dashboard/pws/KORPORT12 will do.")
            while True:
                url = weecfg.prompt_with_options("Unique URL", default_station_url)
                parts = urllib.parse.urlparse(url)
                if 'example.com' in url or 'acme.com' in url:
                    print("The domain is not acceptable")
                # Rudimentary validation of the station URL.
                # 1. It must have a valid scheme (http or https);
                # 2. The address cannot be empty; and
                # 3. The address has to have at least one dot in it.
                elif parts.scheme not in ['http', 'https'] \
                        or not parts.netloc \
                        or '.' not in parts.netloc:
                    print("Not a valid URL")
                else:
                    final_station_url = url
                    break
    else:
        # --no-prompt is active. Just use the defaults.
        final_register = default_register
        final_station_url = default_station_url

    if final_register and not final_station_url:
        raise weewx.ViolatedPrecondition("Registering the station requires "
                                         "option 'station_url'.")

    config_dict['StdRESTful']['StationRegistry']['register_this_station'] = final_register
    if final_register and final_station_url:
        weecfg.inject_station_url(config_dict, final_station_url)


def config_roots(config_dict, skin_root=None, html_root=None, sqlite_root=None, user_root=None):
    """Set the location of various root directories in the configuration dictionary.

    Args:
        config_dict (configobj.ConfigObj): The configuration dictionary.
        skin_root (str|None): Where to put the skins, relative to WEEWX_ROOT. Default
            is None.
        html_root (str|None): Where to put the generated HTML and images, relative to
            WEEWX_ROOT. Default is None.
        sqlite_root (str|None): Where to put the SQLite database, relative to
            WEEWX_ROOT. Default is None.
        user_root (str|None): Where to put the user extensions, relative to WEEWX_ROOT.
            Default is None.
    """

    if user_root:
        config_dict['USER_ROOT'] = user_root

    if 'StdReport' in config_dict:
        if skin_root:
            config_dict['StdReport']['SKIN_ROOT'] = skin_root
        elif 'SKIN_ROOT' not in config_dict['StdReport']:
            config_dict['StdReport']['SKIN_ROOT'] = 'skins'
        if html_root:
            config_dict['StdReport']['HTML_ROOT'] = html_root
        elif 'HTML_ROOT' not in config_dict['StdReport']:
            config_dict['StdReport']['HTML_ROOT'] = 'public_html'

    if 'DatabaseTypes' in config_dict and 'SQLite' in config_dict['DatabaseTypes']:
        # Temporarily turn off interpolation
        hold, config_dict.interpolation = config_dict.interpolation, False
        if sqlite_root:
            config_dict['DatabaseTypes']['SQLite']['SQLITE_ROOT'] = sqlite_root
        elif 'SQLITE_ROOT' not in config_dict['DatabaseTypes']['SQLite']:
            config_dict['DatabaseTypes']['SQLite']['SQLITE_ROOT'] = 'archive'
        # Turn interpolation back on.
        config_dict.interpolation = hold


def copy_skins(config_dict, dry_run=False):
    """Copy any missing skins from the resource package to the skins directory

    Args:
        config_dict (dict): A configuration dictionary.
        dry_run (bool): True to not actually do anything. Just show what would happen.
            Default is False.
    """
    if 'StdReport' not in config_dict:
        return

    # SKIN_ROOT is the location of the skins relative to WEEWX_ROOT. Find it's absolute location
    skin_dir = os.path.join(config_dict['WEEWX_ROOT'], config_dict['StdReport']['SKIN_ROOT'])
    # Make it if it doesn't already exist
    if not dry_run and not os.path.exists(skin_dir):
        print(f"Creating directory {skin_dir}")
        os.makedirs(skin_dir)

    # Find the skins we already have
    existing_skins = _get_existing_skins(skin_dir)
    # Find the skins that are available in the resource package
    available_skins = _get_core_skins()

    # The difference is what's missing
    missing_skins = available_skins - existing_skins

    with weeutil.weeutil.get_resource_path('weewx_data', 'skins') as skin_resources:
        # Copy over any missing skins
        for skin in missing_skins:
            src = os.path.join(skin_resources, skin)
            dest = os.path.join(skin_dir, skin)
            print(f"Copying new skin {skin} into {dest}")
            if not dry_run:
                shutil.copytree(src, dest)


def copy_examples(config_dict, examples_root=None, dry_run=False, force=False):
    """Copy the examples to the EXAMPLES_ROOT directory.

    Args:
        config_dict (dict): A configuration dictionary.
        examples_root (str): Path to where the examples will be put, relative to WEEWX_ROOT.
        dry_run (bool): True to not actually do anything. Just show what would happen.
        force (bool): True to overwrite existing examples. Otherwise, do nothing if they exist.

    Returns:
        str|None: Path to the freshly written examples, or None if they already exist and `force`
            was False.
    """

    # If the user didn't specify a value, use a default
    if not examples_root:
        examples_root = 'examples'

    # examples_root is relative to WEEWX_PATH. Join them to get the absolute path.
    examples_dir = os.path.join(config_dict['WEEWX_ROOT'], examples_root)

    if os.path.isdir(examples_dir):
        if not force:
            print(f"Example directory exists at {examples_dir}")
            return None
        else:
            print(f"Removing example directory {examples_dir}")
            if not dry_run:
                shutil.rmtree(examples_dir, ignore_errors=True)
    with weeutil.weeutil.get_resource_path('weewx_data', 'examples') as examples_resources:
        print(f"Copying examples into {examples_dir}")
        if not dry_run:
            shutil.copytree(examples_resources, examples_dir)
    return examples_dir


def copy_user(config_dict, user_root=None, dry_run=False):
    """Copy the user directory to USER_ROOT

    Args:
        config_dict (dict): A configuration dictionary.
        user_root (str|None): Where to put the user extensions, relative to
            WEEWX_ROOT. Default is None, which uses USER_ROOT from config_dict, or
            'bin/user'.
        dry_run (bool): True to not actually do anything. Just show what would happen.
            Default is False.
    """

    # If the user didn't specify a value, use a default
    if not user_root:
        user_root = config_dict.get('USER_ROOT', 'bin/user')

    # USER_ROOT is relative to WEEWX_PATH. Join them to get the absolute path.
    user_dir = os.path.join(config_dict['WEEWX_ROOT'], user_root)

    # Don't clobber an existing user subdirectory
    if not os.path.isdir(user_dir):
        with weeutil.weeutil.get_resource_path('weewx_data', 'bin') as lib_resources:
            print(f"Creating a new 'user' directory at {user_dir}")
            if not dry_run:
                shutil.copytree(os.path.join(lib_resources, 'user'),
                                user_dir,
                                ignore=shutil.ignore_patterns('*.pyc', '__pycache__', ))


def copy_util(config_path, config_dict, dry_run=False, force=False):
    import weewxd
    weewxd_path = weewxd.__file__
    cfg_dir = os.path.dirname(config_path)
    username = getpass.getuser()
    groupname = grp.getgrgid(os.getgid()).gr_name
    weewx_root = config_dict['WEEWX_ROOT']
    util_dir = os.path.join(weewx_root, 'util')
    bin_dir = os.path.dirname(weewxd_path)

    # This is the set of substitutions to be performed, with a different set
    # for each type of files. The key is a regular expression. If a match is
    # found, the value will be substituted for the matched expression.  Beware
    # that the labels for user, group, config directory, and other parameters
    # are consistent throughout the utility files.  Be sure to test the
    # patterns by using them to grep all of the files in the util directory to
    # see what actually matches.

    re_patterns = {
        'scripts': { # daemon install scripts
                r"^UTIL_ROOT=.*": rf"UTIL_ROOT={util_dir}",
        },
        'systemd': { # systemd unit files
            r"User=WEEWX_USER": rf"User={username}",
            r"Group=WEEWX_GROUP": rf"Group={groupname}",
            r"ExecStart=WEEWX_PYTHON WEEWXD": rf"ExecStart={sys.executable} {weewxd_path}",
            r" WEEWX_CFGDIR/": rf" {cfg_dir}/",
        },
        'launchd': { # macos launchd files
            r"<string>/usr/bin/python3</string>": rf"<string>{sys.executable}</string>",
            r"<string>/Users/Shared/weewx/src/weewxd.py</string>": rf"<string>{weewxd_path}</string>",
            r"<string>/Users/Shared/weewx/weewx.conf</string>": rf"<string>{config_path}</string>",
        },
        'default': { # defaults file used by SysV init scripts
            r"^WEEWX_PYTHON=.*": rf"WEEWX_PYTHON={sys.executable}",
            r"^WEEWX_BINDIR=.*": rf"WEEWX_BINDIR={bin_dir}",
            r"^WEEWX_CFGDIR=.*": rf"WEEWX_CFGDIR={cfg_dir}",
            r"^WEEWX_RUNDIR=.*": rf"WEEWX_RUNDIR={cfg_dir}",
            r"^WEEWX_USER=.*": rf"WEEWX_USER={username}",
            r"^WEEWX_GROUP=.*": rf"WEEWX_GROUP={groupname}",
        },
    }

    # Convert the patterns to a list of two-way tuples
    for k in re_patterns:
        re_patterns[k] = [(re.compile(key), re_patterns[k][key]) for key in re_patterns[k]]

    def _patch_file(srcpath, dstpath):
        srcdir = os.path.basename(os.path.dirname(srcpath))
        if srcdir in re_patterns:
            # Copy an individual file from srcpath to dstpath, while making
            # substitutions using the list of regular expressions re_list
            re_list = re_patterns[srcdir]
            with open(srcpath, 'r') as rd, open(dstpath, 'w') as wd:
                for line in rd:
                    # Lines starting with "#&" are comment lines. Ignore them.
                    if line.startswith("#&"):
                        continue
                    # Go through all the regular expressions, substituting the
                    # value for the key
                    for key, value in re_list:
                        line = key.sub(value, line)
                    wd.write(line)
        else:
            # Just copy the file
            shutil.copyfile(srcpath, dstpath)

    # Create a callable using the shutil.ignore_patterns factory function.
    # The files/directories that match items in this list will *not* be copied.
    _ignore_function = shutil.ignore_patterns('*.pyc', '__pycache__')

    util_dir = os.path.join(weewx_root, 'util')
    if os.path.isdir(util_dir):
        if not force:
            print(f"Utility directory exists at {util_dir}")
            return None
        else:
            print(f"Removing utility directory {util_dir}")
            if not dry_run:
                shutil.rmtree(util_dir, ignore_errors=True)

    with weeutil.weeutil.get_resource_path('weewx_data', 'util') as util_resources:
        print(f"Copying utility files into {util_dir}")
        if not dry_run:
            # Copy the tree rooted in 'util_resources' to 'dstdir', while
            # ignoring files given by _ignore_function. While copying, use the
            # function _patch_file() to massage the files.
            shutil.copytree(util_resources, util_dir,
                            ignore=_ignore_function, copy_function=_patch_file)

    scripts_dir = os.path.join(weewx_root, 'scripts')

    # The 'scripts' subdirectory is a little different. We do not delete it
    # first, because it's a comman name and a user might have put things there.
    # Instead, just copy our files into it. First, make sure the subdirectory
    # exists:
    os.makedirs(scripts_dir, exist_ok=True)
    # Then do the copying.
    with weeutil.weeutil.get_resource_path('weewx_data', 'scripts') as scripts_resources:
        print(f"Copying script files into {scripts_dir}")
        if not dry_run:
            for file in os.listdir(scripts_resources):
                abs_src = os.path.join(scripts_resources, file)
                abs_dst = os.path.join(scripts_dir, file)
                _patch_file(abs_src, abs_dst)
                status = os.stat(abs_dst)
                # Because these files have been tailored to a particular user,
                # they hould only be executable by that user. So, use S_IXUSR
                # (instead of S_IXOTH):
                os.chmod(abs_dst, status.st_mode | stat.S_IXUSR)

    return util_dir


def station_upgrade(config_dict, dist_config_path=None, examples_root=None,
                    skin_root=None, what=None, no_confirm=False, no_backup=False, dry_run=False):
    """Upgrade the user data for the configuration file found at config_path

    Args:
        config_dict (dict): A configuration dictionary.
        dist_config_path (str|None): Use this configuration file as the new
            configuration file, instead of the one from package resources. Default is
            None.
        examples_root (str|None): Where to put the examples, relative to WEEWX_ROOT.
            Default is None.
        skin_root (str|None): Where to put the skins, relative to WEEWX_ROOT. Default
            is None.
        what (tuple[str]|None): What to upgrade. Some combination of 'config',
            'examples', 'skins', and 'util'. Default is None, which upgrades
            'config', 'examples', and 'util'.
        no_confirm (bool): True to not ask for confirmation. Default is False.
        no_backup (bool): True to not backup the old configuration file. Default is
            False.
        dry_run (bool): True to print what would happen, but not actually do it.
            Default is False.
    """

    if what is None:
        what = ('config', 'examples', 'util')

    config_path = config_dict['config_path']
    abbrev = {'config': 'configuration file', 'util': 'utility files'}
    choices = ', '.join([abbrev.get(p, p) for p in what])
    msg = f"\nUpgrade {choices} in {config_dict['WEEWX_ROOT']} (Y/n)? "

    ans = weeutil.weeutil.y_or_n(msg, noprompt=no_confirm, default='y')

    if ans != 'y':
        print("Nothing done.")
        return

    if 'config' in what:
        # If a path to a distribution template has been provided, use that. Otherwise, retrieve
        # from package resources
        if dist_config_path:
            dist_config_dict = configobj.ConfigObj(dist_config_path,
                                                   encoding='utf-8',
                                                   interpolation=False,
                                                   file_error=True)
        else:
            # Retrieve the new configuration file from package resources:
            with importlib_resources.open_text('weewx_data', 'weewx.conf', encoding='utf-8') as fd:
                dist_config_dict = configobj.ConfigObj(fd,
                                                       encoding='utf-8',
                                                       interpolation=False,
                                                       file_error=True)

        weecfg.update_config.update_and_merge(config_dict, dist_config_dict)
        print(f"Finished upgrading configuration file {config_path}")
        if dry_run:
            print("This was a dry run. The new configuration file was not saved.")
        else:
            print(f"Saving configuration file {config_path}")
            # Save the updated config file with backup
            backup_path = weecfg.save(config_dict, config_path, not no_backup)
            if backup_path:
                print(f"Saved old configuration file as {backup_path}")

    if 'skins' in what:
        upgrade_skins(config_dict, skin_root=skin_root, dry_run=dry_run)

    if 'examples' in what:
        examples_dir = copy_examples(config_dict, examples_root=examples_root,
                                     dry_run=dry_run, force=True)
        print(f"Finished upgrading examples at {examples_dir}")

    if 'util' in what:
        util_dir = copy_util(config_path, config_dict, dry_run=dry_run, force=True)
        if util_dir:
            print(f"Finished upgrading utilities directory at {util_dir}")
        else:
            print("Could not upgrade the utilities directory.")


def upgrade_skins(config_dict, skin_root=None, dry_run=False):
    """Make a backup of the old skins, then copy over new skins.

    Args:
        config_dict (dict): A configuration dictionary.
        skin_root (str|None): Where to find the skins, relative to WEEWX_ROOT. Default
            is None, which uses the value of SKIN_ROOT from config_dict, or 'skins'.
        dry_run (bool): True to not actually do anything. Just show what would happen.
            Default is False.
    """

    if not skin_root:
        try:
            skin_root = config_dict['StdReport']['SKIN_ROOT']
        except KeyError:
            skin_root = 'skins'

    # SKIN_ROOT is the location of the skins relative to WEEWX_ROOT. Find the absolute
    # location of the skins
    skin_dir = os.path.join(config_dict['WEEWX_ROOT'], skin_root)

    available_skins = _get_core_skins()
    existing_skins = _get_existing_skins(skin_dir)
    upgradable_skins = available_skins.intersection(existing_skins)

    if os.path.exists(skin_dir):
        if not dry_run:
            for skin_name in upgradable_skins:
                skin_path = os.path.join(skin_dir, skin_name)
                backup = weeutil.weeutil.move_with_timestamp(skin_path)
                print(f"Skin {skin_name} saved to {backup}")
    else:
        print(f"No skin directory found at {skin_dir}")

    copy_skins(config_dict, dry_run)


def _get_core_skins():
    """ Get the set of skins that come with weewx

    Returns:
        set: A set containing the names of the core skins
    """
    with weeutil.weeutil.get_resource_path('weewx_data', 'skins') as skin_resources:
        # Find which skins are available in the resource package
        with os.scandir(skin_resources) as resource_contents:
            available_skins = {os.path.basename(d.path) for d in resource_contents if d.is_dir()}

    return available_skins


def _get_existing_skins(skin_dir):
    """ Get the set of skins that already exist in the user's data area.

    Args:
        skin_dir(str): Path to the skin directory

    Returns:
        set: A set containing the names of the skins in the user's data area
    """

    with os.scandir(skin_dir) as existing_contents:
        existing_skins = {os.path.basename(d.path) for d in existing_contents if d.is_dir()}

    return existing_skins


def station_list_drivers():
    """List the available drivers."""
    infos = weecfg.get_all_driver_infos()
    keys = sorted(infos)
    for i, d in enumerate(keys):
        print(" %s%2d%s) %-15s %-25s %s" % (bcolors.BOLD, i, bcolors.ENDC,
                                            infos[d].get('driver_name', '?'),
                                            "(%s)" % d, infos[d].get('status', '')))
