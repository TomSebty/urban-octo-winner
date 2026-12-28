#!/bin/sh
set -eu
# Local Docker only: login needs a JWT secret. An empty backend/.env value gets this default.
if [ -z "${JWT_SECRET:-}" ]; then
  export JWT_SECRET="local-dev-only-jwt-secret-32chars!!"
fi
exec "$@"
