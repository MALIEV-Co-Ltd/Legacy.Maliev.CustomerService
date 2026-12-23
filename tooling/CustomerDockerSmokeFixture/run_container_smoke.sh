#!/usr/bin/env bash
# Actual Dockerfile entrypoint; synthetic isolated dependencies; never publish.
set -euo pipefail
umask 077
image=${1:?runner-local immutable image ID required}
fixture=${2:?absolute published fixture DLL path required}
proof=${3:?absolute safe proof output path required}
[[ "${CI:-}" == true && "${GITHUB_EVENT_NAME:-}" == pull_request ]]
[[ "${SOURCE_HEAD:-}" =~ ^[0-9a-f]{40}$ && "$(git rev-parse HEAD)" == "$SOURCE_HEAD" ]]
[[ "$image" =~ ^sha256:[0-9a-f]{64}$ && "$fixture" == /* && -f "$fixture" && "$proof" == /* ]]
[[ "$(docker image inspect --format '{{.Id}}' "$image")" == "$image" ]]
[[ "$(docker image inspect --format '{{.Config.User}}' "$image")" =~ ^[1-9][0-9]*$ ]]
[[ "$(docker image inspect --format '{{json .Config.Entrypoint}}' "$image")" == '["dotnet","Legacy.Maliev.CustomerService.Api.dll"]' ]]
[[ "$(docker image inspect --format '{{json .Config.Cmd}}' "$image")" =~ ^(null|\[\])$ ]]
script="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
jobdir="$(mktemp -d)"
prefix="customer-smoke-$(python3 -c 'import secrets;print(secrets.token_hex(8))')"
db="$prefix-db"
redis="$prefix-redis"
api="$prefix-api"
net="$prefix"
cleanup() {
 local status=$?
 if [[ "$status" != 0 ]]; then
   # Print only allowlisted structural diagnostics, never raw logs or credentials.
   if docker inspect "$api" >/dev/null 2>&1; then
     docker inspect --format 'Customer container state: {{.State.Status}}; exit: {{.State.ExitCode}}' "$api" || true
     docker logs "$api" >"$jobdir/api.stdout" 2>"$jobdir/api.stderr" || true
     python3 - "$jobdir" <<'PY' || true
import json,re,sys
from pathlib import Path
p=Path(sys.argv[1])
for name in ('api.stdout','api.stderr'):
 for line in (p/name).read_text(errors='replace').splitlines():
  try: obj=json.loads(line)
  except ValueError: continue
  if not isinstance(obj,dict): continue
  safe={k:v for k,v in obj.items() if k in ('eventId','severity','EventName','Operation','exceptionType') and
       (type(v) is int or isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_.+`-]{1,256}',v))}
  if safe: print(json.dumps(safe))
PY
   fi
 fi
 docker rm -fv "$api" "$redis" "$db" >/dev/null 2>&1 || true
 docker network rm "$net" >/dev/null 2>&1 || true
 rm -rf -- "$jobdir"
 exit "$status"
}
trap cleanup EXIT

pg_ref='postgres:18.1-bookworm@sha256:cc9f4143a8d2fa8cf3749d0cb4d26ecf2d53a77a2ac807e9ebd67ae22426221a'
redis_ref='redis:7.4-alpine@sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe'
docker pull "$pg_ref" >/dev/null
docker pull "$redis_ref" >/dev/null
pg_image="$(docker image inspect --format '{{.Id}}' "$pg_ref")"
redis_image="$(docker image inspect --format '{{.Id}}' "$redis_ref")"
[[ "$pg_image" =~ ^sha256:[a-f0-9]{64}$ && "$redis_image" =~ ^sha256:[a-f0-9]{64}$ ]]
admin_pw="$(openssl rand -hex 32)"
reader_pw="$(openssl rand -hex 32)"
cat >"$jobdir/pg.env" <<EOF
POSTGRES_DB=customer_smoke
POSTGRES_USER=customer_smoke_admin
POSTGRES_PASSWORD=$admin_pw
EOF

docker network create --internal "$net" >"$jobdir/network"
[[ "$(docker network inspect --format '{{.Internal}}' "$net")" == true ]]
docker run --detach --name "$db" --network "$net" --network-alias customer-db --env-file "$jobdir/pg.env" "$pg_image" >"$jobdir/db"
docker run --detach --name "$redis" --network "$net" --network-alias customer-redis "$redis_image" redis-server --save '' --appendonly no >"$jobdir/redis"
ready=0
for ((i=0;i<60;i++)); do
 if docker exec "$db" pg_isready -h 127.0.0.1 -p 5432 -d customer_smoke -U customer_smoke_admin >/dev/null 2>&1 &&
    [[ "$(docker exec "$redis" redis-cli ping)" == PONG ]]; then ready=1; break; fi
 sleep 1
done
[[ "$ready" == 1 ]]
printf "Disposable PostgreSQL and Redis containers ready.\n"

# The only migration execution is the separate disposable fixture utility.
PGPASSWORD="$admin_pw" CUSTOMER_SMOKE_ADMIN_CONNECTION='Host=customer-db;Port=5432;Database=customer_smoke;Username=customer_smoke_admin;Pooling=false' \
docker run --rm --network "$net" --cap-drop ALL --security-opt no-new-privileges \
 --mount "type=bind,src=$(dirname "$fixture"),dst=/fixture,readonly" \
 --env PGPASSWORD --env CUSTOMER_SMOKE_ADMIN_CONNECTION --entrypoint dotnet "$image" \
 "/fixture/$(basename "$fixture")" >"$jobdir/seed.log" 2>&1
grep -Fqx 'Disposable customer schema and seed ready.' "$jobdir/seed.log"
printf "Actual disposable Customer migrations and synthetic seed completed.\n"
CUSTOMER_SMOKE_READER_PASSWORD="$reader_pw" docker exec -i -e CUSTOMER_SMOKE_READER_PASSWORD "$db" \
 psql -XqAt -U customer_smoke_admin -d customer_smoke -v ON_ERROR_STOP=1 <"$script/setup_reader.sql" >"$jobdir/reader.setup" 2>&1
pg_reader() {
 PGPASSWORD="$reader_pw" docker exec -i -e PGPASSWORD "$db" \
   psql -XqAt -h 127.0.0.1 -U customer_smoke_reader -d customer_smoke -v ON_ERROR_STOP=1
}
[[ "$(pg_reader <"$script/verify_reader.sql")" == t ]]
printf "Read-only Customer database login verified.\n"
pg_reader <"$script/capture_fixture.sql" >"$jobdir/before.json"
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$jobdir/jwt-private.pem" 2>"$jobdir/openssl.log"
openssl pkey -in "$jobdir/jwt-private.pem" -pubout -out "$jobdir/jwt-public.pem"
jwt_public="$(base64 -w0 <"$jobdir/jwt-public.pem")"
python3 - "$jobdir" <<'PY'
import base64,json,sys,time
from pathlib import Path
p=Path(sys.argv[1])
enc=lambda data:base64.urlsafe_b64encode(data).rstrip(b'=')
header={'alg':'RS256','typ':'JWT'}
payload={'iss':'customer-docker-smoke','aud':'customer-docker-smoke','sub':'employee:customer-docker-smoke',
         'nbf':int(time.time())-60,'exp':int(time.time())+600,
         'permission':['legacy-customer.customers.list','legacy-customer.customers.read']}
(p/'jwt.input').write_bytes(enc(json.dumps(header,separators=(',',':')).encode())+b'.'+enc(json.dumps(payload,separators=(',',':')).encode()))
PY
openssl dgst -sha256 -sign "$jobdir/jwt-private.pem" -out "$jobdir/jwt.signature" "$jobdir/jwt.input"
rm "$jobdir/jwt-private.pem"
python3 - "$jobdir" <<'PY'
import base64,sys
from pathlib import Path
p=Path(sys.argv[1])
token=(p/'jwt.input').read_bytes()+b'.'+base64.urlsafe_b64encode((p/'jwt.signature').read_bytes()).rstrip(b'=')
(p/'request.headers').write_bytes(b'Authorization: Bearer '+token+b'\n')
PY
cat >"$jobdir/api.env" <<EOF
ASPNETCORE_ENVIRONMENT=Production
DOTNET_ENVIRONMENT=Production
ConnectionStrings__CustomerDbContext=Host=customer-db;Port=5432;Database=customer_smoke;Username=customer_smoke_reader;Pooling=false
ConnectionStrings__redis=customer-redis:6379
Cache__RedisEnabled=true
CORS__AllowedOrigins__0=https://example.test
Jwt__PublicKey=$jwt_public
Jwt__Issuer=customer-docker-smoke
Jwt__Audience=customer-docker-smoke
OTEL_EXPORTER_OTLP_ENDPOINT=
EOF
PGPASSWORD="$reader_pw" docker create --name "$api" --network "$net" --cap-drop ALL --security-opt no-new-privileges \
 --env-file "$jobdir/api.env" --env PGPASSWORD "$image" >"$jobdir/api"
[[ "$(docker inspect --format '{{.Image}}' "$api")" == "$image" ]]
[[ "$(docker inspect --format '{{json .HostConfig.PortBindings}}' "$api")" =~ ^(null|\{\})$ ]]
docker start "$api" >/dev/null
ready=0
for ((i=0;i<60;i++)); do
 addr="$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$api")"
 if [[ "$addr" =~ ^[0-9.]+$ ]]; then
   live_status="$(curl --noproxy '*' --max-time 2 -s -o "$jobdir/liveness.body" -w '%{http_code}' "http://$addr:8080/customer/liveness" || true)"
   ready_status="$(curl --noproxy '*' --max-time 4 -s -o "$jobdir/readiness.body" -w '%{http_code}' "http://$addr:8080/customer/readiness" || true)"
   if [[ "$live_status" == 200 && "$ready_status" == 200 ]]; then ready=1; break; fi
 fi
 if [[ "$(docker inspect --format '{{.State.Running}}' "$api")" != true ]]; then break; fi
 sleep 1
done
[[ "$ready" == 1 ]]
uid="$(docker exec "$api" id -u)"
[[ "$uid" =~ ^[1-9][0-9]*$ ]]
printf "Actual nonroot Customer container health endpoints responded.\n"
anonymous_status="$(curl --noproxy '*' --max-time 5 -s -o "$jobdir/anonymous.body" -w '%{http_code}' "http://$addr:8080/customers" || true)"
authorized_status="$(curl --noproxy '*' --max-time 10 -s --header @"$jobdir/request.headers" -o "$jobdir/customer.body" -w '%{http_code}' "http://$addr:8080/customers" || true)"
[[ "$anonymous_status" == 401 && "$authorized_status" == 200 ]]
printf '{"liveness":%s,"readiness":%s,"anonymous":%s,"authorized":%s}\n' \
 "$live_status" "$ready_status" "$anonymous_status" "$authorized_status" >"$jobdir/status.json"
printf "Protected Customer endpoint denied anonymous and accepted fixture JWT.\n"
pg_reader <"$script/capture_fixture.sql" >"$jobdir/after.json"
python3 "$script/verify_responses.py" "$jobdir" >"$jobdir/proof.json"
python3 - "$jobdir/proof.json" "$proof" "$SOURCE_HEAD" "$image" "$pg_image" "$redis_image" "$uid" <<'PY'
import json,sys
from pathlib import Path
src,dst,source,image,pg,redis,uid=sys.argv[1:]
report=json.loads(Path(src).read_text())
report.update(sourceHead=source, imageId=image, postgresImageId=pg, redisImageId=redis, uid=int(uid),
              sdk='11.0.101', runtime='11.0.1', noPortPublication=True, internalNetwork=True,
              noPublish=True, actualEntrypoint=True, readerRoleReadOnly=True)
out=json.dumps(report,sort_keys=True,indent=2)+'\n'
Path(dst).write_text(out)
print(out)
PY
