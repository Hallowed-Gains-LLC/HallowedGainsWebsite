# HallowedGainsWebsite
Code for the website for HallowedGains.com

## Secret games (`/games`)

[hallowedgains.com/games](https://hallowedgains.com/games) is an unlisted menu
of little HTML games. Nothing links to it and it's marked `noindex`, so search
engines leave it alone, but anyone with the link can open it. It's unlisted,
not private.

The games themselves live in
**[Hallowed-Gains-LLC/web-games](https://github.com/Hallowed-Gains-LLC/web-games)**,
one folder per game, except Driftlight, which has its own repo
(**[Hallowed-Gains-LLC/DriftLight](https://github.com/Hallowed-Gains-LLC/DriftLight)**,
which also builds it as a phone app). The web-games README covers adding a
game and the rules games must follow. This repo only pulls them in:

- [`games/sources.json`](games/sources.json) lists the repos to pull games
  from, with the branch to use. A source is one of two kinds:
  - **A repo of games** (`web-games`): every top-level folder with a
    `game.json` is a game, served at `/games/<folder>/`. `"exclude"` lists
    folders to skip, such as a game that has moved to its own repo.
  - **A repo that is one game** (`DriftLight`): `"folder"` is the folder
    holding it (with its `game.json`) and `"slug"` the name it's served
    under, so DriftLight's `www/` is served at `/games/driftlight/`.
- [`scripts/fetch-games.sh`](scripts/fetch-games.sh) copies each game into
  `games/<folder>/`. It writes `games/games.json` (the menu's cards, built from
  the `game.json` files) and `games/versions.json` (the commit deployed from
  each source). All of these are gitignored.
- [`games/index.html`](games/index.html) is the menu. It renders
  `games.json`, so it never needs editing.
  A game whose `game.json` says `"locked": true` gets a padlock over its
  picture and "Locked: needs a password"; the game itself does the asking
  (Hearthstead, until it is out).

### How games go live

The deploy workflow (`.github/workflows/deploy.yml`) runs the fetch script
before every deploy. It also checks every 30 minutes whether any source repo
has new commits and redeploys if so. **Pushing to `web-games` or `DriftLight`
goes live here within about 30 minutes**, with no change needed in this repo. To ship it
sooner, run the workflow by hand from the Actions tab.

**Private game repos.** DriftLight and Hearthstead are private, so the deploy
needs a token to read them, in this repo's `GAMES_REPO_TOKEN` secret (Settings → Secrets and
variables → Actions). It's a fine-grained personal access token:

1. GitHub → your profile → Settings → Developer settings → Personal access
   tokens → Fine-grained tokens → Generate new token.
2. Resource owner: **Hallowed-Gains-LLC**. Repository access: **Only select
   repositories**, then DriftLight and hearthstead (and any other private game
   repo).
3. Permissions → Repository permissions → **Contents: Read-only**. Nothing
   else.
4. Pick the longest expiry you're comfortable with, and put a reminder in
   your calendar: when it expires, deploys fail with "can't reach
   Hallowed-Gains-LLC/DriftLight" (or whichever private repo it reads
   first) until you make a new one and update the
   secret. If the organization requires approval for tokens, an owner has
   to approve it before it works.

Public repos need no token. To change a token, generate a new one and paste
it over the old secret; nothing else changes.

GitHub pauses scheduled workflows in a repo with no commits for 60 days. If
game updates stop showing up, check the Actions tab and re-enable it.

Lily's games used to be served at unicorngame.hallowedgains.com. That address
now forwards to `/games/lily/` with a Cloudflare redirect rule (Rules →
Redirect Rules), which keeps the rest of the path, so `/unicorn/` lands on
`/games/lily/unicorn/`. Its DNS record is a proxied placeholder; nothing
serves that hostname any more.

### Trailing slashes (`firebase.json`)

Game folders need a trailing slash (`/games/lily/`), or their relative links
resolve one level up. With `cleanUrls` on, Firebase won't add that slash by
itself, and the old `"trailingSlash": false` actively stripped it. So that
setting is gone, replaced by two redirects:

- `^/games/…` paths whose last part has no `.` get a slash added.
- Top-level `/page/` loses its slash, the same as before (`/contact/` goes to
  `/contact`).

### Adding a game

Add a folder with a `game.json` to `web-games`, as its README describes. Nothing
changes here. To pull games from another repo too, add it to
`games/sources.json`. Slugs must be unique across all sources: the deploy
fails if two sources serve the same one, so when a game moves repos, exclude
it from the old source in the same change that adds the new one.

### Running it locally

```sh
scripts/fetch-games.sh        # needs git and jq
python3 -m http.server        # then open http://localhost:8000/games/
```

A plain static server doesn't apply `firebase.json` (redirects, headers). To
test those, use the Firebase CLI's hosting emulator
(`firebase emulators:start --only hosting`).

## Apps' privacy policies (`/privacy`)

Early Bloom's section of [hallowedgains.com/privacy](https://hallowedgains.com/privacy#early-bloom)
(the privacy policy URL the stores have) isn't written here. It's written once,
in Early Bloom's own repo (`lib/content/privacy_policy.dart`, the text the app
shows), which publishes it as a web page at
[early-bloom.hallowedgains.com/privacy](https://early-bloom.hallowedgains.com/privacy)
whenever its web app deploys. This site copies it in when it deploys:

- [`policies/sources.json`](policies/sources.json) lists each app's policy:
  its id, the page here it goes in, and the URL to copy it from.
- [`scripts/fetch-policies.py`](scripts/fetch-policies.py) copies what's
  between `<!-- <id>-policy:start -->` and `<!-- <id>-policy:end -->` on that
  page to between the same markers in the page here, so it's plain HTML
  styled like the rest of the page and reads without JavaScript. It only
  allows plain tags (headings, paragraphs, lists, links, bold), and fails the
  deploy if a policy can't be fetched or has anything else, rather than
  publish the page without it. It writes `policies/versions.json` (a hash of
  each), which is gitignored.
- The committed `privacy.html` holds a placeholder between the markers. To
  see the real thing locally, run `python3 scripts/fetch-policies.py` (and
  don't commit the result).

Like the games, the deploy workflow checks every 30 minutes and redeploys
when a policy has changed, so **a change merged in Early Bloom is live here
within about half an hour** of its web app deploying. The rest of the privacy
page (the general sections, Idle Bible, A Simple Way to Pray) is still edited
here, and so is its "Last updated" date; Early Bloom's section carries its
own.

To add another app: publish its policy with those markers, add it to
`sources.json`, and put the markers in its `<section>` here.

## Introit (`/introit`)

[Introit](https://introit.church) is websites for Lutheran parishes. Its own
site is introit.church and its code is in
**[Hallowed-Gains-LLC/church-websites](https://github.com/Hallowed-Gains-LLC/church-websites)**.
What is here is the short account of it for somebody who came to Hallowed
Gains first: [`introit.html`](introit.html), and a card on the home page that
leads to it.

- **The page says what introit.church says, shortened.** What Introit is,
  what a parish gets and what it will not do are in the words of Introit's own
  front page (`platform/src/home.ts` in that repo). If those change there,
  change them here.
- **The price is not on this page, on purpose.** It is on introit.church, and
  this page sends people there for it, so there is one place to change it.
- **The mark** is `introit-icon.svg` (and `introit-icon.png`, for the picture
  on a shared link's card, which will not take an SVG). It is the same shape
  and green as Introit's own tab icon (`MARK_PATH` in `src/layout/icons.ts`
  there).

**When Introit opens to parishes**, three things here are out of date. Each is
marked `WHEN INTROIT OPENS` in a comment, or is the "Coming Soon" badge:

1. `introit.html`: the "Coming soon" line in the hero and the line under the
   buttons ("Not yet open to parishes").
2. `introit.html`: the "Coming Soon" section at the foot, which says Introit
   is not taking parishes. Say how a parish starts instead.
3. `index.html`: Introit's entry under "For churches": its "Coming soon"
   status line, the sentence that says Introit is not taking parishes yet,
   and "(coming soon)" in the page's `<meta name="description">`.

The entry under it, "Church Web & App Development", is for custom work and
sends a parish that wants an ordinary website to Introit.

## Oratio (a card only)

[Oratio](https://www.oratioprayer.com/) is a Daily Office prayer app we are
building for Oratio Press LLC, the client and owner; its code is in
**[Oratio-Press/Oratio-Prayer-App](https://github.com/Oratio-Press/Oratio-Prayer-App)**.
It is not out yet, so it has no page here: just an entry on the home page,
under "Work for others", that links out to oratioprayer.com (which has its
launch list).

- **The words follow Oratio's own**: its site's home and About pages, and the
  client's Messaging Guide (digested in that repo's
  `docs/product/messaging-and-copy.md`). So it is "Prayer Forms", never
  "levels"; no "unlock", "streaks" or "content". Launch dates and platforms
  are the client's to announce, so the entry names neither until their site does.
- **The icon** is `oratio-icon.svg`, a copy of that repo's
  `design/brand/oratio_logo.svg` (the app icon: gold `#E0A74C` cross and book
  on burgundy `#620E1B`). If the icon changes there, copy it again.

**When Oratio launches**, update its entry in `index.html` (its status line
reads "In development, for Oratio Press"): that line, the sentence that says
it isn't out yet, and the link if it should go to the app stores or a page
here instead.

## Design notes

The pages share one look, set in each page's `tailwind.config` (there is no
build step, so every page carries its own copy: change all of them together).

- **Colors.** Dark brown `brand-900`, ivory `brand-50`, burgundy `brand-800`
  for buttons, gold for rules and accents. Secondary text is `brand-500`
  (`#715F4E`), which passes WCAG AA (4.5:1) on every light surface here. It
  was `#8A7866` until December 2026, which failed (3.8:1 on ivory). Gold
  text belongs on the dark brown only: on ivory it is 2.7:1.
- **Type.** Playfair Display for headings and the wordmark, Inter for text.
- **What we avoid**, because it makes a site look generated rather than made
  (the `ai-ui-trope-fixer` skill in Hallowed-Gains-LLC/claude-skills lists
  them):
  - small uppercase letter-spaced labels above headings;
  - one gold word in a heading;
  - icons in tinted squares beside every feature;
  - a box around every block;
  - hover lifts and pills.

  Status ("Coming soon", "Free on the web, Google Play and the App Store")
  is a plain line under an app's name.
- **The home page** lists the apps as rows grouped by who they're for (For
  prayer, For expecting families, Games, For churches), then "Work for
  others" for client projects. To add an app, copy a row in its group: icon,
  name, status line, one or two short paragraphs, and the link text.
- **Motion.** One animation on the whole site: on the home page, a pen nib
  draws the gold line under the heading, once (GSAP 3.13 with DrawSVG and
  MotionPath, pinned on jsdelivr, at the bottom of `index.html`). Visitors who
  ask their system for reduced motion, or whose browser doesn't run it, see
  the line already drawn. Add motion only where it explains something.

## Google Analytics

Every page loads [`analytics.js`](analytics.js), which holds the GA4
measurement ID in one place (`MEASUREMENT_ID`). An empty ID turns analytics
off. Games get the same tag added to each of their pages at deploy by
`scripts/fetch-games.sh`, unless their `game.json` says `"analytics": false`.
Lily's games opt out because they're made for young children; COPPA and
Google's terms rule out analytics on child-directed pages.

It's set up for measurement only, matching `privacy.html`:

- Google signals and ad personalization are off, and ad consent is denied.
- The EEA, the UK and Switzerland default to no analytics cookies (Consent Mode).
- Browsers sending Global Privacy Control load nothing.
- Only hallowedgains.com is measured. Local copies and preview channels load
  nothing.

If you add a page, include `<script src="/analytics.js" async></script>` in
its `<head>` (except `/admin`, which is private and not measured). If you change what's collected, update `privacy.html` too.

## Metrics dashboard (`/admin`)

A private page with the apps' numbers from both stores: installs and
downloads, active devices and users, ratings and the newest reviews, crash
and ANR rates, and revenue. It covers the apps in
[`scripts/metrics/apps.json`](scripts/metrics/apps.json): A Simple Way to
Pray, Early Bloom and Idle Bible.

**How it stays private.** This repo and every file in it are public, so
neither holds a number or an email address.

- [`admin.html`](admin.html) is an empty shell. It signs in with Google
  (Firebase Auth on this project), then reads the numbers from Firestore.
- [`firestore.rules`](firestore.rules) let an account read them only if its
  token carries `admin: true`. That flag is given to one account by
  [`scripts/metrics/grant_admin.py`](scripts/metrics/grant_admin.py).
  Nobody writes from a browser; the collector writes with a service account.
- `/admin` is sent with `noindex` and `no-store` (`firebase.json`), isn't
  linked from anywhere, and doesn't load Google Analytics.
- `/admin#demo` shows made-up numbers without signing in, for checking the
  layout.

**Where the numbers come from.** The **Metrics** workflow
(`.github/workflows/metrics.yml`) runs
[`scripts/metrics/collect.py`](scripts/metrics/collect.py) daily. It
re-reads the last 35 days, because the stores revise recent days, and writes
`metricsDaily/{YYYY-MM-DD}` plus a summary, `metrics/latest`.

| What | Android | iOS |
|---|---|---|
| Installs / downloads | Play Console's reports bucket (`stats/installs`) | Sales and Trends (first downloads, not updates) |
| Active devices | the same report ("Active Device Installs") | Analytics Reports, "App Sessions Standard" (unique devices, approximate) |
| Rating | the bucket's `stats/ratings` | iTunes lookup, US store |
| Reviews | Android Publisher API (last week only, with text) | App Store Connect customer reviews |
| Crashes | Play Developer Reporting API: crash and ANR rates | Analytics Reports, "App Crashes" |
| Revenue | the bucket's `sales/` reports (charged orders, before Google's fee) | Sales and Trends, developer proceeds (after Apple's) |

GA4 active users appear for any app with a `ga4Property` in `apps.json`.
Early Bloom and Idle Bible have no Firebase Analytics, so this is only for A
Simple Way to Pray.

Reviewer names and nicknames are never stored. A source that isn't set up
is skipped, and one that fails is listed under "Collector notes" on the
page, so one broken API doesn't blank the rest.

**Expect lag and a few rough edges:**
- The stores report a day or two behind.
- Apple's Analytics Reports begin a day or two after the collector first
  asks for them. Until then, iOS crashes and active devices are blank.
- Apple's report and column names are matched by name. If Apple renames
  one, it reads as blank: check `CRASHES_REPORT` and `SESSIONS_REPORT` in
  `scripts/metrics/sources/apple.py`.
- Google's crash rates stop at the newest day Play has finished.

### One-time setup

Nothing is collected until these are done. A run before then fails at the
write step and says what's missing.

1. **Firebase (project `hallowed-gains-website`).**
   - Create a Firestore database (production mode).
   - Under Authentication, turn on Google sign-in. `hallowedgains.com` must be
     among its authorized domains.
   - Register a web app in Project settings. Hosting then serves its config at
     `/__/firebase/init.json`, which the page reads, so no keys are written into
     it.
2. **The rules.** The **Deploy Firestore rules** workflow publishes
   `firestore.rules` when it changes on `main`, using the Hosting deploy's
   service account. Give that account two more roles in Google Cloud IAM for
   this project: *Firebase Rules Admin* and *Service Usage Consumer*. Then
   run the workflow once by hand.
3. **A service account for the collector,** in this project. Save its JSON key
   as the repository secret `METRICS_SERVICE_ACCOUNT_JSON`, then grant it:
   - *Cloud Datastore User*, to write Firestore;
   - in Play Console → Users and permissions, invite its email, with *View app
     information and download bulk reports* and *View financial data* and
     *Reply to reviews* (needed to read them) for the three apps;
   - with the *Google Play Developer Reporting API* and *Google Play Android
     Developer API* enabled in the project;
   - *Viewer* on A Simple Way to Pray's GA4 property, with the *Google
     Analytics Data API* enabled.
4. **Play's reports bucket.** Play Console → Download reports → Statistics →
   "Copy Cloud Storage URI" gives `gs://pubsite_prod_rev_<number>/…`. Set
   `pubsite_prod_rev_<number>` as the repository *variable*
   `PLAY_REPORTS_BUCKET`.
5. **App Store Connect.** Under Users and Access → Integrations, create a
   team key with the *Sales and Reports* role. Analytics Reports need *Admin*
   the first time, to start the reports. Then save four repository secrets:
   - `ASC_KEY_ID`;
   - `ASC_ISSUER_ID`;
   - `ASC_PRIVATE_KEY`, the `.p8` file's contents;
   - `ASC_VENDOR_NUMBER`, from Payments and Financial Reports, top left.
6. **GA4.** Set A Simple Way to Pray's numeric property ID as `ga4Property` in
   `scripts/metrics/apps.json`. It's under GA4 Admin → Property details, and
   isn't the `G-` measurement ID.
7. **Run the Metrics workflow by hand,** then sign in at
   https://hallowedgains.com/admin once. That creates the account. Then give
   it the flag with a key that may manage Firebase Auth users (the collector's,
   given *Firebase Authentication Admin*, or any owner's):

   ```sh
   pip install -r scripts/metrics/requirements.txt
   python3 scripts/metrics/grant_admin.py <your email> --key <key.json>
   ```

   Sign out and back in at `/admin`. `--revoke` takes the flag away.

**Running it locally:**
- `python3 scripts/metrics/collect.py --dry-run` prints what it would write.
  It uses the same environment variables as the workflow, with the key as a
  file path in `METRICS_SERVICE_ACCOUNT_FILE`.
- To run the tests:
  `python3 -m unittest discover -s scripts/metrics/tests -t scripts/metrics`.
- **Adding an app:** add an entry to `apps.json`, and give the collector
  access to it in Play Console.
