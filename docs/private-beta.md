# Running an invite-only trial

Use the hosted Flask factory for a small group of trusted adults. The local
`tri-plan web` command shares one athlete's files and has no sign-in. Keep that
command on your own machine.

## Operator setup

1. Install Python 3.12 and run `pip install -e ".[hosted]"` from the repo.
2. Set `TRI_DATA` to an absolute directory on a private, persistent volume outside
   the web root. Restrict access to the service user. Keep this volume and the
   service's environment separate from any local athlete config and Garmin keys.
3. Generate a separate random value for the signing secret and each athlete with
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Store the signing
   secret as `TRI_SECRET` and the space-separated invite codes as `TRI_INVITES` in
   your host's secret manager. Keep these out of Git, URLs and logs.
4. Run the following behind an HTTPS reverse proxy with request throttling on
   login and planner operations, allowed hostnames and request body limits.
   Use one synchronous worker and one replica. The planner writes multiple files
   per change and concurrent writes can lose data.

   ```sh
   gunicorn --bind 127.0.0.1:3000 --workers 1 --threads 1 --timeout 120 'planner.hosted:create_hosted()'
   ```

5. Check that HTTP redirects to HTTPS at the proxy, anonymous requests go to
   sign-in, and two test invites see separate profiles, plans and downloads.
   Use separate browser profiles. The secure session cookie requires HTTPS.
   A long solve can delay other requests.

## Access and privacy

Each code is a reusable password. Send it privately to one athlete. Anyone
with it can read and edit their training history. Signing in creates a signed
browser session with a seven-day lifetime refreshed on use. Sign out on shared
devices. To revoke a code remove it from the allowlist and restart. Changing
the signing secret invalidates all sessions.

The SHA-256 digest of the exact invite code is the athlete's directory name.
Replacing a code creates a new workspace. To preserve history during rotation,
stop the service, back up the volume, move the old directory to the new digest
and revoke the old code before restarting. Losing the codes and the directory
mapping can make recovery impossible.

Profiles, places, times, fitness numbers, injury pauses, logs and downloads
are ordinary files readable by the operator. Explain this to testers before
collecting data. Agree retention and deletion terms, encrypt storage and
backups, and test restores. For deletion revoke access and remove the
athlete's directory and retained backups according to the agreed policy.
Avoid recording request bodies, cookies and health information in logs.

## Garmin and public launch

The hosted app supports calendar and workout downloads. Personal Garmin keys,
auto-sync, server watch folders, activity uploads and the YAML editor are
disabled. Local mode still supports them. The Garmin developer integration
has not been implemented.

Before connecting the proposed Garmin developer plan, confirm approval,
permitted uses, available activity and training endpoints, and applicable
terms with Garmin. Move to stable athlete IDs and per-athlete consent first.
Keep provider authorisation and encrypted credentials separate from training
files. Bind incoming data to a verified provider account, handle duplicate
deliveries, support disconnect and deletion, and reuse the existing activity
matching logic with the `garmin_api` source. Never share an operator's personal
key between athletes.

Before public registration, add managed identity with recovery and revocation,
transactional storage, quotas, audit and privacy controls, and operational
monitoring. Review security, accessibility and applicable health-data obligations
before launch.
