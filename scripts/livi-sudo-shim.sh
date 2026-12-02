#!/bin/sh
# LIVI 10.6 uses `sudo -n -E helper` unconditionally. Strip -E only for
# the exact root-owned helper and no arguments. Real sudo then applies
# its explicit env_keep whitelist and NOSETENV policy. Every other command
# goes through normal sudo authorization unchanged. Installed root-owned.
if [ "$#" -eq 3 ] && [ "$1" = -n ] && [ "$2" = -E ] && [ "$3" = /usr/local/sbin/livi-helperd ]; then
    exec /usr/bin/sudo -n /usr/local/sbin/livi-helperd
fi
exec /usr/bin/sudo "$@"
