#!/usr/bin/env bash
#
# Shell script to set up the MySQL database for testing
#
# It creates three users:
#
# 1. Data aquisition user:
#    User: weewx
#    Password: weewx
#
# 2. For testing. Full access:
#    User: weewx_full
#    Password: weewx_full
#
# 3. For testing. More restrictive access:
#    User: weewx_partial
#    Password: weewx_partial
#
# NB: user weewx_partial has more restrictive permissions than user weewx_full
#
if [ "${MYSQL_NO_OPTS:-0}" = "1" ]; then
  CMD=mysql
else
  echo "Give the root password when prompted->"
  # Use the TCP protocol so we can connect to a Docker container running MySQL.
  CMD="mysql --force --protocol=tcp -u root -p"
fi
$CMD << EOF
drop user if exists 'weewx';
drop user if exists 'weewx_full';
drop user if exists 'weewx_partial';
create user 'weewx' identified by 'weewx';
create user 'weewx_full' identified by 'weewx_full';
create user 'weewx_partial' identified by 'weewx_partial';
grant select, update, create, delete, drop, insert on test.*           to 'weewx';
grant select, update, create, delete, drop, insert on test_alt_weewx.* to 'weewx';
grant select, update, create, delete, drop, insert on test_alt_weewx.* to 'weewx_full';
grant select, update, create, delete, drop, insert on test_scratch.*   to 'weewx';
grant select, update, create, delete, drop, insert on test_sim.*       to 'weewx';
grant select, update, create, delete, drop, insert on test_sim.*       to 'weewx_full';
grant select, update, create, delete, drop, insert on test_weedb.*     to 'weewx';
grant select, update, create, delete, drop, insert on test_weedb.*     to 'weewx_full';
grant select, update, create, delete, drop, insert on test_weewx.*     to 'weewx';
grant select, update, create, delete, drop, insert on test_weewx.*     to 'weewx_full';
grant select, update, create, delete, drop, insert on test_weewx_full.*       to 'weewx';
grant select, update, create, delete, drop, insert on test_weewx_partial.*    to 'weewx';
grant select, update, create, delete, drop, insert on test_weewx_full.*       to 'weewx_full';
grant select, update, create, delete, drop, insert on test_weewx_partial.*    to 'weewx_full';
grant select, update, create, delete, drop, insert on test_weewx_partial.*    to 'weewx_partial';
grant select, update, create, delete, drop, insert on weewx.*          to 'weewx';
EOF
if [ $? -eq 0 ]; then
    echo "Finished setting up MySQL."
else
    echo "Problems setting up MySQL"
    exit 1
fi
