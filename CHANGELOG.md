# Changelog
All notable changes to this project will be documented in this file. For changes to the API, see CHANGELOG_API.md

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## V5.3.0 - 9 december 2026

### Added
- Post Quantum Crypto key exchange support test

### Changed
- Reworked domain uploads with better feedback
- Frontend (ai) rewrite from Bootstrap-Vue-Next to native Vuetify with dark mode and color schemes
- Speed up admin pages by a lot
- Improved compatibility with ADR, removed OperationResponse in favor of another way of sharing status messages

### Removed
- Session status and logout are now only handed via Allauth, /session endpoints have been removed 

## V5.2.0 - 1 september 2026

### Added
- Support for the Extended Master Secret tests
- OIDC authentication options, see settings.py for configuration options. (#578)
- Verify allauth e-mails by default on user creation as mail addresses are pre-verified before they enter the system. 
- A staff-only call that allows requesting current results for specific metrics on specific urls (reports/metrics/now/)
- Extensive usage statistics
- Password resets are now possible due to the use of allauth

### Changed
- Many frontend upgrades make the UI more modern, responsive and advanced
- Allauth headless now handles authentication. Documentation is at /api/v1/allauth/openapi.html - Setup the site config in django to use the right name for e-mails.
- Length of tags on domains is now increased and consistent to 160 characters (#640)
- Default TOTP settings allow one window extra, MFA_TOTP_TOLERANCE = 1 (#676)
- Speedups for large domain lists retrieval and scan monitoring

### Bugfixes
- OpenAPI specifications do not require external dependencies (#637)
- Use consistent naming in urllist name (#621)
- Fixed allauth CSRF token usage inside the 'try it out' methods
- Accounts without an e-mail address can sign in without entering an impossible e-mail verification flow. Passkey login
  remains available, while passkey signup is disabled because allauth requires a verified e-mail address for that flow.
- Pass the Dramatiq `dns` and `storage` queues as separate arguments so both queues are consumed
- Bulk tagging has been fixed (#681)

### Upgrading
- E-mail addresses are optional. Password reset by e-mail is unavailable to users without one.
- Setup the DEFAULT_FROM_EMAIL environment variable in production to the correct mail sender 
- After installation migrate existing totp devices to allauth with: `dashboard migrate_totp_to_allauth` 
- After installation set existing e-mail addresses as verified with: `dashboard verify_allauth_emails`
- Adter installation import the new scanners, policies and so on via `dashboard initialize_internetnl_scanners`
- Change the periodic task `websecmap.scanners_internetnl_web.steps.check_running_internet_nl_scans` to `websecmap.scanners_internet_nl_web.steps.check_running_internet_nl_scans`
- Make sure the environment has set the `WSM_INTERNET_NL_API_URL` variable
- Make sure the environment has set the `WSM_NAMESERVERS` variable
- More inside ticket https://github.com/internetstandards/Internet.nl-dashboard/issues/642


## V5.1.0 - 18 november 2025
Intermediate and bugfix release to add CAA support. Due to a complex dependency upgrade, a few manual steps need to be 
performed when installing this update. Please read the *TWO* upgrade instruction links below. Note that you need to update
the report format; otherwise your machine will go out of memory(!). This release requires postgresql 14, preferably 18.

### Added
- Support for new CAA check #564
- All frontend calls are now documented in /api/v1/docs, do not yet use this API until after the refactor to the Dutch governmental API standard https://gitdocumentatie.logius.nl/publicatie/api/adr/2.0.2/. #616
- Preliminary support for OIDC authentication #578

### Changed
- Upgrade instructions for this version: https://github.com/internetstandards/Internet.nl-dashboard/issues/607
- Improve the user creation form for administrators #551 #367
- Report format changed, perform upgrade instructions as mentioned here: https://github.com/internetstandards/Internet.nl-dashboard/issues/588 #588
- - Updated a series of dependencies, such as Django to 5.2 #563
- - Unique constraints are enforced on scan policies

### Bugfixes
- Fixed a redirecting issue after login #596
- Fixed an issue where a spreadsheet upload creating too many lists would fail #611
- Fixed an issue where scan tracking info was too long so scans would not register #613
- Fixed a missing translation #547
- Extend the result table to show all columns on TLS checks #603
- Fix XSS in scan monitor #618 (note that server headers prevented this from being exploited)


## V5.0.0 - 28 april 2025

### Added
- Subdomain suggestions using the [CTLSSA tool](https://github.com/internetstandards/Internet.nl-ct-log-subdomain-suggestions-api/) (#434)
- Extensive installation guide, [these quick instructions](https://github.com/internetstandards/Internet.nl-dashboard/blob/main/docs/render/markdown/1_installation.md) (#495)
- Added German, French, Portuguese, Czech and Danish translations via DeepL + translations warnings about imperfections

### Changed
- Major javascript front-end rework to remove vulnerabilities and being able to stay up to date
- Various layout fixes to improve experience of the dashboard on mobile (#472)
- Reworked the translations to support AI translations
- Altered configuration to add improvements and regressions in the e-mail subject

A full overview of changes can be seen here: https://github.com/internetstandards/Internet.nl-dashboard/milestone/6?closed=1

## V4.4.0 - 22 july 2024
Maintenance release to reduce the amount of disk space used.

### Changed
- Compression of reports, saving a lot of disk space
- Allow scanning of domains where the DNS server returns servfail
- Limit the number of domains in a GUI upload and redirect to spreadsheets
- Enforce passwords to be at least 16 characters
- Improve API request name (for scan tracking on API backends)
- Add progress bar to spreadsheet uploads

### Bugfixes
- Fixed a transaction issue creating duplicate endpoints

## V4.3.0 - 13 may 2024

Version 4.3.0 targets to support creating lists and viewing reports up to 10.000 domains.

### Added
- Password change functionality

### Changed
- Reduced the amount of memory needed to view reports
- Improved interaction of uploading spreadsheets with domain
- Excel spreadsheets are now formatted > 5000 rows
- Improved a11y
- Some changes on the signup form and e-mail, sending an e-mail to whom signed up
- The results table in the report is now much higher
- Footer links have changed
- API 2.4.0 support

### Bugfixes
- 502 Public share code was not capped in a form and in the backend validation
- 409 Deleting lists also deletes associated reports
- 338 domain was missing in the example sharing url
- 486 password was not set when sharing a report with a password the first time
- 344 label fuction was not working
- 471 Timeline becomes ugly with a lot of reports
- Several other small issues


## V4.2.2 - 6 nov 2023

### Bugfixes
- 487 Spreadsheet uploads without tags crash
- 483 Tags don't overwrite on upload
- Fixed crash INTERNET-NL-DASHBOARD-69: loading translations of a non existing language, template did not exist. Falls back to a supported language if no language is supplied
- Update websecmap and other dependencies to fix vulnerabilities


## V4.2.1 - 19 sept 2023

### Bugfixes
- Add tags to spreadsheet exports
- 463 Shared reports without passwords are not loaded
- 466 Filtering on report removes entire table


## V4.2.0 - 10 July 2023

### Added
- Editing of domain lists via spreadsheets (uploading and downloading spreadsheet files)
- Tag/label support in spreadsheet uploads and downloads
- Be able to automatically share the latest report of a list
- Signup form for easier onboarding
- Support for automatically sharing of sharing specific reports on the front page
- View changes compared to the previous report in a dedicated overview on the report page

### Changed
- Major speedups in report viewing and domain list editing
- All unfinished scans are shown in scan monitor, not just the last 30
- Support for Django 4.2, with psql12
- Minimum python version is now 3.10
- Reports are now stored on disk instead of the database for compression reasons
- Reduced the size of reports by changing data types
- Fix several N+1 issues
- Downloads of domains are in the same order as in the list


## V4.1.0 - 7 February 2023

### Added
- RPKI and Security.txt metrics

### Changed
- Small Changes
 - Added github action for building and testing, removing travis
 - Upgraded dependencies
 - Added tag normalization


- Bugfixes
 - The credential check url of the internet.nl api instance can now be configured (#396)
 - Some labels have been corrected
 - Removed CSRF from public reports
 - Previous report now always selects the same report type



## [Fourth Version] - 2021 Oct 29

### Added
- Home: New homepage with a public report list
- Tour: Updated tour screenshots, added lightbox and translated it to Dutch
- Domains: Tag / label support for domains in a list: allows filtering reports on (multiple) tags
- Domains: A tool to automatically discover and add www subdomains to a domain list
- Domains: Filtering on the domain list
- Domains: Start a web and mail scan from the same list: no need to keep two separate lists

- Reports: Report sharing: share a report under a public url, with optional password  
- Reports: Expert feature: allow report times to be shifted to include newer (rescanned) metrics
- Reports: Doughnut charts with a percentage in the middle
  
- Profile: A new profile page with notification settings and metric settings

### Changed
- Small changes
  - The menu has been re-written to reduce code complexity
  - Icons have been added everywhere
  - The UI has been streamlined in many areas: less clutter, less lines
  - The scan monitor looks nicer, with color inidication when scans are finished
  - Username is now visible in the menu for admins / impersonating users
  - Add SPDX licence info
  - Extra fields now have a calculated category conclusion
  - Option to use EU resolvers for prechecks (#250)
  - Updated javascript + python dependencies
  
- Bugfixes
  - Speed up domain list and scan monitor queries
  - Fix possible CSRF issue, using axios
  - Add stricter QA for python, squashing a few potential bugs
  - Textual issues
  - Bulk uploads in excel with https:// or pages in an url now work
  - Correct graph average when extra fields are disabled
  - Lists that are not planned to scan now don't show a date far in the future
  - Update TLS ciphers on the server
  - Update CSP header
  - E-mail sending domain is now in the excel export, non-sending domain has been removed
  - Report page does not reload every 5 minutes anymore


## [Third Version] - 2020 Nov 20

### Added
- Notification e-mails
    - When a scan is finished, a mail is sent to your account (set up details under Account)
    - A second scan on the same list will create a notification mail which includes a comprehensive change report
    - Management of notification in Account settings, unsubscription via a direct link
- Statistics on how the dashboard is used (for project managers only)

### Changed
- Small changes
    - Domain-list manager will show how many duplicates have been removed when adding domains
    - Scan monitor now has progress bars
    - Report selection is more user friendly
    - Report timeline now shows what report is being viewed (report number is on the timeline)
    - Reports allow to compare scores
    - Overall translations have been improved
    - Overall notifications now come with an additional toast notification
    - Overall notification now contain date and time information
    - Overall nicer UI, better response times
    - Admin features such as changing account and adding users have been slightly improved

- Bugfixes
    - Scans got stuck in a loop under rare situations, both the rare situation and the loop have been fixed
    - Scans can now finish if the API returns no data for certain domain ({'example.com': 'error'})
    - Overall accordions will not alter the navigation state (Command+R or CTRL-F5 now works after clicking them)
    - Overall hamburger menu works on mobile
    - Overall header of website will be hidden when scrolling
    - Report table headers now render correctly in Safari
    - Reports will now not contain the X-XSS-Protection field

- Architecture
    - Separation of the UI and the Django code, UI is now in a separate repository
    - Split complex components in various sub-components for easier understanding, logic and development
    - Application of BootstrapVue components, scoped styling (mostly)
    - Application of NPM builds, BootstrapVue
    - Removal of jQuery, lodash and moment.js (moment is still used by charts.js)
    - Application of tree shaking syntax for BootstrapVue
    - Application of vue-18n translations blocks, translations can be maintained with Babeledit

### Removed
- Support for Python < 3.8

##API 2.0 Version - 2020-05-20

### Added
- Works with API 2.0, which has more direct results, as well as technical details and translation keys which allows new features in the future
- Various bugfixes, mainly in the report table

## [Second Version] - 2020-01-30
Version 2 solves over 40 issues on our GitHub tracker. The most noteworthy are addressed in this log:

### Added
- Comparison of individual metrics between the current report and a second report. An arrow indicates an improved or deteriorated metric.
- The report timeline is now able to show multiple reports.
- Printing support for reports, including a better header and page layout.
- Sorting of columns in the report table.
- Possibility to stop a running scan (see scan progress in the scan monitor).
- Indication of changes between domains in the report and domains in the list.

### Changed
- Major speed improvements in navigation due to using a Vue Single Page Application.
- Major speed improvements in showing reports due to less data in the report, pre-calculations and rendering optimizations.
- Ability to start a scan after the previous one has ended (no 24 hour cooldown anymore).
- Easier, more robust and faster adding of domains.
- Revamped scanning process, which gives better insight into the state of the scan.
- Revamped report settings section.
- New colors and patterns in the report.
- Moved javascript management to NPM.
- Improved navigation in the admin interface.

### Removed
- "Perform scans" in Domain List settings.


## [First Version] - 2020-09-20
This first version was built before issues where logged in GitHub. The first version brought these major features:

### Added
- Ability to manage domains in lists and perform scans on those lists
- Ability to view running scans
- Ability to view reports with the results of the scan
- Ability to import domains using spreadsheets and a web interface
- Report with charts per metric-type and a table per individual metric
- Export findings to Excel
- Ability to filter what metrics are visible in the report
- Power tools for admins (quickly adding existing API accounts and impersonation)
- Ability to use second factor authentication

[Third Version]: https://github.com/internetstandards/Internet.nl-dashboard/milestone/4?closed=1
[Second Version]: https://github.com/internetstandards/Internet.nl-dashboard/milestone/2?closed=1
[First Version]: https://github.com/internetstandards/Internet.nl-dashboard/milestone/1?closed=1
