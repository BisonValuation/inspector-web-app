# Deploy to a DigitalOcean Droplet

This stack runs both React apps and Django on one Linux Droplet. Caddy serves the
admin and inspector apps on separate HTTPS hostnames and proxies each app's
`/api/` requests to Django. SQLite and private uploads persist in `data/`.
The backend port is internal to Docker.

## Prepare the Droplet

1. Provision a Droplet with Docker Engine and the Docker Compose plugin. Confirm
   `docker compose version` works for your deploy user.
2. In the DigitalOcean Cloud Firewall, allow inbound TCP 80 and 443 from the
   internet and TCP 22 from your administration IP. Point both hostnames' DNS A
   records to the Droplet. If using AAAA records, point them to its IPv6 address.
   Caddy uses the public DNS and inbound HTTP(S) access to issue and renew TLS
   certificates. [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)
3. Check out the release in a private directory on the Droplet, then run:

   ```sh
   cd deployment/droplet
   install -m 600 .env.example .env
   openssl rand -hex 32
   sudo install -d -m 0700 -o 10001 -g 10001 data
   ```

   Edit `.env` with the two bare hostnames and paste the generated value into
   `DJANGO_SECRET_KEY`. Keep the same secret across later deployments. The
   backend derives invitation and password reset URLs from these hostnames.
4. Set the SMTP relay credentials and a verified sender in `.env`. DigitalOcean
   blocks outbound SMTP ports 25, 465, and 587 on Droplets. The example uses
   Brevo with STARTTLS on 2525. In Brevo, authenticate your sending domain and
   configure a sender. Under **Settings → SMTP & API → SMTP**, copy the SMTP
   login into `EMAIL_HOST_USER` and generate an SMTP key for
   `EMAIL_HOST_PASSWORD`. Set `DEFAULT_FROM_EMAIL` to the verified sender.
   Keep the key in the Droplet's private `.env`.
   For an existing deployment, apply the updated environment with
   `docker compose up -d --wait backend`, then send an inspector invite to a
   test mailbox and confirm it arrives.
   [DigitalOcean SMTP restrictions](https://docs.digitalocean.com/support/why-is-smtp-blocked/)
   [Brevo SMTP configuration](https://help.brevo.com/hc/en-us/articles/7924908994450-Send-transactional-emails-using-Brevo-SMTP)

## Start the release

For an existing PythonAnywhere installation, rehearse with a copy of the live
database and media files first. For the final copy, stop writes on PythonAnywhere
(including background tasks), take a consistent SQLite backup with SQLite's
`.backup` command and copy the matching media directory over SSH. On the Droplet,
place those files at `data/db.sqlite3` and `data/media/`, then run
`sudo chown -R 10001:10001 data`. Keep the source backup and keep writes frozen
until cutover succeeds. Plan for users to sign in again and resend any pending
invitations or resets that still point to the old hostnames.

For a fresh install, leave `data/` empty. From `deployment/droplet` run:

```sh
docker compose config --quiet
docker compose build
docker compose run --rm --no-deps backend python manage.py check --deploy --fail-level WARNING
docker compose run --rm --no-deps backend python manage.py migrate --noinput
docker compose up -d --wait
docker compose ps
```

For a fresh install, create the app's admin account with
`docker compose exec backend python manage.py createsuperuser --email colin@bisonvaluation.com`.
The admin app requires an active Django superuser. Review existing superusers before rollout.

For the existing installation, back up the database and build the new backend.
Run this once before restarting the service. It requires the original active
superuser (admin@email.com) and an unused target address. Enter the new
password twice at the prompts. The account ID and owned records stay unchanged.

```sh
docker compose build backend
docker compose run --rm --no-deps backend python manage.py transfer_admin
docker compose up -d --wait backend
```

## Verify before cutover

Substitute the actual hostnames:

```sh
curl -fsS https://admin.example.com/api/auth/csrf/
curl -fsS https://inspector.example.com/api/auth/inspector-csrf/
curl -fsS -o /dev/null https://admin.example.com/admin/login/
curl -fsS -o /dev/null https://admin.example.com/static/admin/css/base.css
curl -sS -o /dev/null -w '%{http_code}\n' https://admin.example.com/media/example.pdf
```

Expect 404 for the last request. In a browser, sign in to both apps and reload
a deep link in each. With migrated data, open an existing job and download an
agreement or photo through the authenticated UI. Confirm live updates in two
sessions, and verify that an inspector invite and a password reset reach a test
mailbox and open the intended HTTPS app.

## Back up and update

### Daily database snapshots

The backup script uses SQLite's online backup API, so Django can stay running.
It keeps the five most recent successful daily snapshots in
`/var/backups/inspector-db`. A second successful run on the same UTC day replaces
that day's snapshot. A failed copy leaves the previous snapshots in place.

From `deployment/droplet`, install the script and run a first backup. It prints
the snapshot path on success.

```sh
sudo install -o root -g root -m 0755 backup_database.py /usr/local/sbin/inspector-db-backup
sudo /usr/local/sbin/inspector-db-backup "$PWD/data/db.sqlite3"
```

Run `sudo crontab -e` and add the following entry, replacing
`/absolute/path/to/inspector-web-app` with the Droplet checkout path. This starts
the backup at 2:15 a.m. in the Droplet's time zone.

```cron
15 2 * * * /usr/local/sbin/inspector-db-backup "/absolute/path/to/inspector-web-app/deployment/droplet/data/db.sqlite3" >> /var/log/inspector-db-backup.log 2>&1
```

Check the schedule with `sudo crontab -l` and the snapshots with
`sudo ls -lh /var/backups/inspector-db`. Check
`sudo tail -30 /var/log/inspector-db-backup.log` after the first scheduled run.

### Release backups

Keep encrypted off-Droplet copies of `data/` and `.env`. For a consistent
filesystem backup, stop the services during a maintenance window, then archive
the data directory:

```sh
docker compose stop
backup_file="/var/backups/inspector-data-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
sudo sh -c 'umask 077; tar -czf "$1" data' sh "$backup_file"
```

For a backup-only window, restart with `docker compose up -d --wait`. For a
release, record the current revision, check out the new revision and repeat the
build, deploy check, migrations and startup above. Review logs with
`docker compose logs --tail=100 backend proxy`.

If startup or migration fails, keep the services stopped. Rebuild the previous
revision and restore its matching pre-upgrade archive into a clean data directory
before restarting. Keep the failed data directory for diagnosis. If users have
already written data after cutover, reconcile those writes before restoring an
older snapshot or reopening the previous host.
