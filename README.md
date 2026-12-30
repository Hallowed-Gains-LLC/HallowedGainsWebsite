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
  "Nothing is paid until a parish publishes its site" is here, because it is
  how joining works rather than a figure.
- **The mark** is `introit-icon.svg` (and `introit-icon.png`, for the picture
  on a shared link's card, which will not take an SVG). It is the same shape
  and green as Introit's own tab icon (`MARK_PATH` in `src/layout/icons.ts`
  there).

**Introit is taking parishes** (in early access, since December 2026). A
parish asks at [introit.church/join](https://introit.church/join), and both
this page and the home card send it there with "Ask for a website". The page
also links First Trinity (`ft.introit.church`) as a parish that uses it,
because introit.church does. The screenshots in `introit-shots/` are of
introit.church on a phone (home, the styles, what a parish gets); retake them
when its front page changes.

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
- **The home page is a storefront.** "Apps and games" has one category per
  audience (Prayer, Family, Games, Church websites). Each app gets a tile in
  its own colors, taken from its icon and store art and set as CSS variables
  on the tile (`--tile-bg`, `--tile-ink`, `--tile-soft`, `--tile-accent`).
  The tile holds the icon, name, status line, a one-sentence pitch, its store
  badges, and three phone screenshots that link to the app's own page. The
  full description lives on that page, not the home page. "Work for others"
  lists client projects. To add an app, copy a tile, set its four colors
  (check the text contrast), and point it at three screenshots.
- **App pages** have a screenshot gallery ("A Look Inside"), and, where the
  app has Play Store art, that feature graphic as a banner above the closing
  panel, linked to the store listing. It is also the page's `og:image`.
  - The art lives in `features/` and is copied from each app's repo
    (`store_assets/` or `play/listing/`).
  - A Simple Way to Pray's screenshots (`aswtp-shots/`) are its iPhone store
    screenshots, resized.
  - Introit's (`introit-shots/`) are captures of introit.church at phone
    size.
  - Heavy Laden's (`heavy-laden-shots/`) are captures of the app at phone
    size, with made-up names. Until a pastor and a coach have approved them,
    don't show its short prayers or training changes, here or on its page.

  Refresh any of them when the app's own store art changes.
- **The home page's link preview** is `link-preview.jpg` (1200 by 630), set as
  `og:image` in `index.html`. It is the logo over Pieter Bruegel the Elder's
  *The Harvesters* (1565; public domain, from The Met's open access
  collection), the same painting as the Facebook banner. The original is
  `Social/Link preview.png` in the brand kit on Google Drive. Facebook keeps
  an old preview until the page is scraped again in its Sharing Debugger.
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
its `<head>`. If you change what's collected, update `privacy.html` too.
