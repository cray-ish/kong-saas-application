#!/bin/sh
# Writes each service's OpenAPI spec to /out/<service>.json. Runs inside python:3.13-slim (see `make specs`):
#   /src  = apps/backend (read-only)   /out = infra/api-gateway/kong/specs   OWNER = uid:gid to hand the files back to
# The apps only need settings to import; nothing connects to a database.
set -eu

# Copy only the sources: pip builds in place (/src is read-only), and a stale common/build/ would be installed instead.
mkdir -p /tmp/common && cp -r /src/common/pyproject.toml /src/common/tripnest_common /tmp/common/
pip install -q --root-user-action=ignore /tmp/common \
  -r /src/flights/requirements.txt -r /src/hotels/requirements.txt -r /src/bookings/requirements.txt

export PYTHONDONTWRITEBYTECODE=1
export DATABASE_URL=postgresql+psycopg://unused:unused@unused/unused
export PASSPORT_ENCRYPTION_KEY=OoN9uzh7iUiU-xpWVjmbyZB2ZEurxqYED9LaOK6W_jg=
export FLIGHTS_SERVICE_URL=http://unused HOTELS_SERVICE_URL=http://unused

for service in flights hotels bookings; do
  (cd "/src/$service" && python -c "
import json
from app.main import app
with open('/out/$service.json', 'w') as f:
    json.dump(app.openapi(), f, indent=2)
print('  $service:', ', '.join(sorted(app.openapi()['paths'])))
")
done

chown -R "${OWNER:-0:0}" /out
