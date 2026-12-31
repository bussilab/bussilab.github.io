# Website update automation

## Where the job runs

The daily website update runs on **mular.phys.sissa.it**, at **07:00 Europe/Rome**.
It is a step in the `cron:` section of `/u/b/bussi/.bussilabrc`, executed by
the existing `bussilab-cron` systemd user service.

The **running executable code lives on mular**, in:

```text
/u/b/bussi/cron/bussilab-web-update/
    run_scheduled_update.py
    update_posts.py
    update_publications.py
    README.md
    DEPLOYED_VERSION
```

GitHub contains source copies for review and version history. **Pushing a script
fix to GitHub does not update the scripts running on mular.** Deploy code changes
explicitly over SSH, as described below.

## Data updates and GitHub Pages

Each run fetches `bussilab/bussilab.github.io` master into a temporary checkout,
without checking out repository code. It materializes only these regular files:

- `_data/posts.yml`
- `_data/posts_preformatted_text.yml`
- `_data/publications.yml`
- `_data/publication_extras.yml`
- `_data/people.yml`
- `_data/grants.yml`
- `publications.csv`

The locally installed updater scripts process this data. Changed posts,
formatted posts, publications, and CSV data are committed and pushed to GitHub,
which triggers GitHub Pages rendering. Commit messages omit `[skip ci]`.
Unchanged data produces no commit. Failed updates produce no push.

The runner rejects symlink data and excludes the temporary checkout from Python's
import search path. It never refreshes or executes updater scripts from GitHub.
This prevents a GitHub repository compromise from directly replacing the code
executed by the workstation job. Parsing downloaded data still relies on the
installed parsers and dependencies.

The GitHub Actions workflow `Update Posts and Publications` has **no scheduled
trigger**. Manual runs remain available; the morning job runs on mular.

## Checking and testing

```bash
ssh mular.phys.sissa.it
cd ~/cron/bussilab-web-update
cat DEPLOYED_VERSION
tail -n 100 ~/cron/bussilab-web-update.log
systemctl --user status bussilab-cron
```

To run a full update without committing or pushing:

```bash
python3 -u ~/cron/bussilab-web-update/run_scheduled_update.py --dry-run
```

To update and push immediately:

```bash
python3 -u ~/cron/bussilab-web-update/run_scheduled_update.py
```

The runner locks against overlapping instances. Cron launches it in the
background because the scheduler limits the duration of a foreground step.
The existing service loads Python 3.14 and its dependencies. Use the same
environment when testing manually. Python dependencies are listed in
`requirements.txt`; `curl` and `git` are also required.

IRIS requests use curl with HTTP/1.1 and **exactly TLS 1.2**. Tests on mular found
Cloudflare challenged the default TLS 1.3 request but accepted the TLS 1.2
request. Certificate verification remains enabled.

## Applying a future script fix

1. Edit and review the source files in this repository.
2. Run `python3 -B -m unittest discover -s tests -v`.
3. Commit and push the reviewed change to GitHub.
4. **Deploy the reviewed local files to mular explicitly over SSH.** From this
   repository's root, run:

   ```bash
   scp run_scheduled_update.py update_posts.py update_publications.py \
     mular.phys.sissa.it:cron/bussilab-web-update/
   scp AUTOMATION.md mular.phys.sissa.it:cron/bussilab-web-update/README.md
   git rev-parse HEAD | ssh mular.phys.sissa.it \
     'cat > ~/cron/bussilab-web-update/DEPLOYED_VERSION'
   ```

5. Test the installed copy using `--dry-run` and inspect its output.

Deploy while no update is running. Existing running instances hold
`run_scheduled_update.lock`; `lslocks` or `fuser` on that file can identify one.
The next daily run uses the installed files; no scheduler restart is required.
Avoid adding an automatic `git pull` or clone-and-execute step for runtime code.

## Scheduler configuration

The `.bussilabrc` cron period is 600 seconds. The website step uses `skip: 144`
and `delay: 42`, giving one run at 07:00 local Italy time, including summer time.
Do not start a second scheduler in Screen. The existing systemd service reads
the configuration for each event.
