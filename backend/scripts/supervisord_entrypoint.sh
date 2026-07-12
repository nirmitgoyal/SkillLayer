#!/bin/sh
# Entrypoint script for supervisord

# Launch supervisord with environment variables available
exec /usr/bin/supervisord -c "${SUPERVISORD_CONF_PATH:-/etc/supervisor/conf.d/supervisord.conf}"
