# Bison Valuation

Bison Valuation is an appraisal and inspection management platform with separate administrator and inspector React applications, a shared Django API, and persistent records, documents, photos, messages, and notifications.

This README documents the **deploy/digitalocean-droplet** branch. It covers local development and the production Docker stack on this branch. Older branches, subsystem READMEs, and deployment ZIP files can describe different behavior.

## Contents

- [Getting started](#getting-started)
- [Architecture and stack](#architecture-and-stack)
- [Repository map](#repository-map)
- [Feature locations](#feature-locations)
- [Accounts and authorization](#accounts-and-authorization)
- [Business workflow](#business-workflow)
- [Pricing and configuration](#pricing-and-configuration)
- [Items, uploads, and documents](#items-uploads-and-documents)
- [Messaging and live updates](#messaging-and-live-updates)
- [Invitations and registration](#invitations-and-registration)
- [Database and migrations](#database-and-migrations)
- [API guide](#api-guide)
- [Email](#email)
- [Testing and builds](#testing-and-builds)
- [DigitalOcean deployment](#digitalocean-deployment)
- [Backups and releases](#backups-and-releases)
- [Troubleshooting](#troubleshooting)
- [Development guidance](#development-guidance)

## Getting started

### Requirements

- Git and npm.
- Node.js compatible with the installed Vite version; check its package engines when upgrading. The Docker build uses Node 24.
- Python compatible with Django 5.2. The prepared Windows environment uses Python 3.12; production Docker uses Python 3.13.
- Backend dependency: Django >=5.2,<5.3, declared in [requirements.txt](backend/requirements.txt).

### Install locally

Run these PowerShell commands from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci
npm --prefix admin-frontend ci
.\.venv\Scripts\python.exe backend/manage.py migrate
```

Use an installed compatible Python version if 3.12 is unavailable. Install both frontend dependency trees. Do not copy another developer's .venv or node_modules.

Create an administrator on a fresh database:

```powershell
.\.venv\Scripts\python.exe backend/manage.py createsuperuser
```

Choose your own email and password. **Admin access on this branch requires an active Django superuser; it is no longer restricted to admin@email.com.** Never put a real password in project documentation.

### Run all three servers

Open three terminals at the root and keep them running:

```powershell
# Terminal 1: shared Django API
npm run dev:backend
```

```powershell
# Terminal 2: administrator portal
npm run dev:admin
```

```powershell
# Terminal 3: inspector portal
npm run dev:inspector
```

| Service | Address | Source |
| --- | --- | --- |
| Administrator frontend | http://localhost:3000 | admin-frontend/ |
| Inspector frontend | http://localhost:5173 | root src/ |
| Django API | http://127.0.0.1:8000/api/ | backend/ |
| Django management interface | http://127.0.0.1:8000/admin/ | Django admin registrations |

Both Vite servers proxy /api to the backend. Use localhost for both frontend URLs instead of mixing localhost and 127.0.0.1. The scripts are in [package.json](package.json).

Virtual-environment activation is optional when using the explicit Python executable. Manual activation:

```powershell
.\.venv\Scripts\Activate.ps1
```

### First walkthrough

1. Log into admin and configure Settings.
2. Invite an inspector from the directory.
3. Open the invitation from email, or the Django terminal with console email enabled.
4. Register the inspector, accept the supplied terms, and log into the inspector app.
5. Create/accept a bid as admin, then assign the job.
6. Accept as inspector, complete items/photos, and submit for review.
7. Request changes or approve completion as admin; check History.

## Architecture and stack

```mermaid
flowchart TD
    A[Administrator React app] --> API[Django JSON API]
    I[Inspector React app] --> API
    API --> Auth[Sessions and permissions]
    Auth --> Logic[Bids, jobs, pricing, and review]
    Logic --> DB[(SQLite)]
    Logic --> Files[Private uploads]
    Logic --> Mail[Email backend]
    Logic --> SSE[Server-Sent Events]
    SSE --> A
    SSE --> I
```

| Layer | Technology |
| --- | --- |
| Frontends | React, JavaScript/JSX, Vite, custom CSS, local Inter font |
| Admin tables, icons, charts | DataTables, React Icons, Recharts in report code |
| PDF generation | pdf-lib and agreement templates |
| Backend | Python, Django function-based views, forms, ORM, migrations |
| API | JSON and multipart uploads; no Django REST Framework dependency |
| Authentication | Django sessions and CSRF with separate app cookie scopes |
| Data | SQLite and file storage; nested item/section data in JSON fields |
| Live synchronization | Server-Sent Events, not WebSockets |
| Tests | Django, Jest/React Testing Library, Node's test runner |
| Production | Docker Compose, Gunicorn gthread workers, Caddy HTTPS proxy |

See [root package.json](package.json), [admin package.json](admin-frontend/package.json), and backend requirements for dependencies. Vite builds both frontends. The admin still uses React Scripts for its Jest runner.

## Repository map

```text
.
|-- README.md                     Main branch documentation
|-- LOCAL_TESTING.md              Local walkthrough
|-- package.json                  Inspector dependencies and shared dev scripts
|-- vite.config.js                Inspector Vite config/API proxy
|-- src/                          Inspector frontend
|   |-- App.jsx                   Screens, auth, data loading, integration
|   |-- inspectorApi.js           HTTP helper/server data mapping
|   |-- inspectorTerms.json       Published agreement text/version
|   |-- updates.jsx               Unread updates UI/state
|   `-- components/               Inspector screens and shells
|-- public/                       Inspector assets, fonts, terms download
|-- admin-frontend/
|   |-- package.json              Admin dependencies/scripts
|   |-- vite.config.mjs           Admin dev config
|   |-- public/                   Assets and PDF templates
|   `-- src/                      Admin screens, helpers, pricing, tests
|-- backend/
|   |-- manage.py                 Django command entry point
|   |-- requirements.txt          Python dependencies
|   |-- config/settings.py        Development/base settings
|   |-- config/production.py      Production overrides
|   |-- accounts/                 Users, auth, sessions, permissions
|   |-- bids/                     Models, business APIs, pricing, tests
|   |   |-- migrations/           Schema and data migrations
|   |   |-- data/                 Location lookup data
|   |   `-- management/commands/   Optional seed commands
|   |-- media/                    Local uploaded files
|   |-- db.sqlite3                Local database
|   `-- configure_gmail.py        Local SMTP setup helper
|-- deployment/droplet/
|   |-- README.md                 Detailed production runbook
|   |-- compose.yaml              Backend/proxy services and persistent data
|   |-- Dockerfile                Frontend, Django, Caddy build stages
|   |-- Caddyfile                 HTTPS, API routing, static files, media block
|   |-- .env.example              Environment template, no real credentials
|   `-- backup_database.py        Online SQLite daily snapshots
|-- sample-bids.csv               Bid CSV example
|-- sample-jobs.csv               Job CSV example
`-- sample-job-items.csv          Item CSV example
```

Other deployment scripts and ZIPs at the root are historical hosting artifacts. Prefer deployment/droplet for this branch. Database files, media, .venv, node_modules, and generated dist directories are runtime/generated data rather than source code to edit.

## Feature locations

### Administrator frontend: admin-frontend/src/

| Feature | Files |
| --- | --- |
| Authentication and route map | App.jsx, AuthLayout.jsx, authApi.js |
| Bid list and add form | BidsJobsHomepage.jsx, AddBidpage.jsx, AddBidpage.css |
| Form definitions/types | bidSections.js, bidFields.js, appraisalTypes.js |
| Bid details/API | Bidspage.jsx, bidsApi.js |
| Job list/details/API | Jobspagehomepage.jsx, Jobspage.jsx, jobsApi.js |
| Review and corrections | InspectionReview.jsx |
| Job documents/email drafts | JobDocuments.jsx, SendJobToInspector.jsx |
| Gallery/legacy local images | ItemImage.jsx, itemImages.js |
| Inspector directory | inspector.jsx, InspectorDialog.jsx, inspectorApi.js |
| Clients/search | clients.jsx, Clientspage.jsx, ClientTypeahead.jsx |
| Settings | Settings.jsx, useBidSettings.jsx, bidSettingsApi.js |
| Price previews | newBidPricing.js, tierRates.js, bidCalculation.js |
| Agreements and requests | engagementAgreement.js, inspectionRequest.js, bidEmail.js |
| Messaging | messaging.jsx |
| History/reporting | history.jsx, Historyrecorddetails.jsx, reports.jsx, reportData.js |
| CSV | bidCsv.js, jobCsv.js, itemCsv.js |
| Validation/selects | ValidatedForm.jsx, fieldValidation.js, StateTypeahead.jsx, IntendedUseSelect.jsx |
| Live updates | updates.jsx, watchJobUpdates.js |

Admin routes include /Homepage, /AddBid, /Bidspage, /JobHomepage, /Jobspage, /Inspector, /Clients, /Messaging, /Settings, /History, /Reports. Detail pages use query parameters such as jobId. See [App.jsx](admin-frontend/src/App.jsx) for aliases.

### Inspector frontend: src/

| Feature | Files |
| --- | --- |
| State/API integration | App.jsx, inspectorApi.js |
| Invitation/signup | components/InvitationGate.jsx, components/ProfileSetup.jsx |
| Terms | components/InspectorTerms.jsx, inspectorTerms.json |
| Signup scrolling/pinned footer | components/AppShell.jsx |
| Signed-in shell/navigation | components/InspectorShell.jsx |
| Home/status cards | components/InspectorDashboard.jsx |
| Assignment acceptance | components/JobRequest.jsx |
| Items/submission | components/Partanalysis.jsx, components/parts.js |
| Item details/photos | components/Inspectionsheet.jsx |
| Messages/upload feedback | components/Messages.jsx |
| Profile | components/Profile.jsx, components/ProfileEditor.jsx |
| Notifications | updates.jsx |

Inspector screens primarily switch through state in src/App.jsx. The inspector imports the shared watcher from admin-frontend/src/watchJobUpdates.js, which is explicitly copied by its Docker build. Keep this dependency in mind when packaging.

### Backend: backend/

| Responsibility | Files |
| --- | --- |
| Route maps | config/urls.py, accounts/urls.py, bids/urls.py |
| Runtime config | config/settings.py, config/production.py |
| Models | accounts/models.py, bids/models.py |
| Login/reset | accounts/views.py |
| Independent cookies | accounts/app_sessions.py |
| Admin access | accounts/access.py |
| Request actor for notifications | accounts/request_actor.py |
| Admin account transfer | accounts/management/commands/transfer_admin.py |
| Bids/imports/agreements | bids/views.py |
| Validation | bids/forms.py, bids/validation.py |
| Pricing | bids/calculation.py, bids/tier_rates.py |
| Shared default cells | bids/tier_rate_defaults.json |
| Jobs, assignment, review, imports | bids/job_views.py |
| Job PDFs/email drafts | bids/job_documents.py |
| Inspector actions | bids/inspector_jobs.py |
| Item/profile saves | bids/inspector_data.py |
| Item field translation | bids/inspection_items.py |
| Private photos | bids/photo_views.py |
| Inspector directory/invites | bids/inspector_views.py, bids/invitations.py |
| Registration/terms | bids/registration_views.py, bids/terms.py |
| Messages/private files | bids/message_views.py |
| SSE streams | bids/live_updates.py |
| Unread updates/read state | bids/notifications.py, bids/notification_views.py |
| Settings/clients | bids/settings_views.py, bids/client_views.py |
| Location lookup | bids/locations.py, bids/data/README.md |

## Accounts and authorization

- accounts.User extends Django AbstractUser with a unique email login; Django hashes passwords.
- Admin access requires superuser permissions on this branch. Account identity is no longer hard-coded to one email.
- Inspectors require an active Inspector profile linked to a user.
- Admin records are scoped to their owner; inspectors can access their own assigned jobs/conversation.
- Admin and inspector sessions/CSRF cookies are separate, allowing simultaneous logins in one browser. Inspector routes are recognized by /api/inspector/, /api/auth/inspector-*, and registration paths.
- HTTP helpers obtain CSRF tokens before writes and send credentials. Use them when adding API calls.
- Public inspectorNumber starts at 10001 and increments separately from the internal id. Do not substitute display numbers for foreign keys/API identifiers.
- The transfer_admin command is a specific migration utility: it moves the original admin@email.com superuser to the target configured in that command and prompts for a new password. It preserves the user ID and owned data. Read its implementation/runbook before using it; it is not a general user-management command.

## Business workflow

```mermaid
flowchart LR
    B[Pending bid] --> AB[Accepted bid]
    AB --> U[Unassigned job]
    U --> A[Assigned]
    A --> P[In-Progress]
    P --> R[Pending Review]
    R --> N[Needs Changes]
    N --> R
    R --> C[Complete - History]
```

An inspector accepts or declines an assignment. Declining unassigns the job. Inspector completion submits for review; the administrator must approve completion. Requesting changes requires feedback and returns the job to an editable Needs Changes state.

History is a filtered view of retained records rather than a separate archive table. Jobs retain previous status and completion/deletion timestamps.

Job saves use a revision number. Stale writes return HTTP 409 to prevent overwriting newer changes. Important operations use transactions, and notifications/live signals are sent after commit.

Manual job imports retain an external reference and create the required source bid. Nonempty external references are unique per owner. Use the sample CSVs and their parser files when changing import columns.

## Pricing and configuration

### Pricing versions

| Mode | Behavior |
| --- | --- |
| flat-v1 | CV/BV base rate with selected fees/discounts and additional charges |
| tiers-v2 | Current new Onsite M&E calculation |
| tiers-v1 | Retained older Onsite calculation |
| desktop-tiers-v1 | Desktop M&E appraisal tiers; inspection subtotal zero |
| rates-v1 / legacy | Older saved pricing behavior |
| manual-job | Preserves the imported/manual amount |

The server selects pricing modes in BidForm._post_clean. Frontend preview selection is in newBidPricingVersion. Settings/rate-table snapshots on saved bids preserve earlier quotes. Report-type changes may select a different pricing mode; do not blindly recalculate old records with new defaults.

### Onsite M&E

Inspection and appraisal have separate inspectionTier and appraisalTier selections. Each table lookup uses the relevant item quantity and selected tier.

The current tiers-v2 inspection calculation uses the nonAppraisedInspection table lookup as the flat inspection rate when that value is positive; otherwise it uses the appraised inspection table lookup. The effective rate is multiplied by the appraised item count.

Older tiers-v1 sums appraised inspection rate times appraised quantity plus non-appraised inspection rate times non-appraised quantity. This difference is intentional in the current code and is why the pricing version matters.

Appraisal uses its own tier and appraised count, plus the separately entered amount per non-appraised item.

### Desktop M&E

The appraisal table supplies both appraised and non-appraised rates, each using its own quantity bracket. Inspection subtotal is zero and the Inspection Fees section is hidden for Desktop.

Selected OLV and FLV use the saved Settings percentages. Each percentage is calculated on the same nonnegative subtotal after ordinary fees/discounts, rounded separately to cents, and added without compounding.

### CV/BV and Settings

Add Bid has a CV Rate or BV Rate defaulted from its matching Settings value; a bid can override it. CV/BV screens hide unused M&E valuation/rate sections. Settings also contains relevant flat fees and intended-use choices.

Default tier cells are in [tier_rate_defaults.json](backend/bids/tier_rate_defaults.json), loaded by both backend and frontend. Saved Settings can differ from the defaults. Quantity columns 10/20/30/40/50 represent 1-10, 11-20, 21-30, 31-40, and 41 or more; quantities above 50 use the final column.

The backend uses Decimal and the frontend final-price logic uses integer cents. Pricing changes should include matching frontend/backend tests for custom settings, boundaries, saved versions, and rounding.

## Items, uploads, and documents

### Counts and dates on this branch

- bid_item_count returns appraised plus non-appraised quantities. If both quantities are absent, it returns None rather than a known zero.
- This differs from older work that counted only appraised items. Read this branch's models/validation when changing count behavior.
- Empty item views may derive placeholders from the bid. Submission validates required fields, quantities, and serial-number rules on the server.
- Request Date defaults to the local date and completion days to 5. The Add Bid UI derives Value Date using completion business days; see calculateValueDate in AddBidpage.jsx.
- Inspector compensation is calculated in serialize_job for the inspector response. It is separate from the full bid price; inspect that function and its section values before changing it.

Inspector-to-admin item mapping is in inspection_items.py: id -> itemId, serial -> serialNumber, mileage -> hoursMiles. Keep stable IDs and admin metadata during merges. Conditions are Very Good, Good, Fair, Poor, Scrap.

### Item photos

Use Attach photos and save the item. There is no dedicated camera button; the device picker may offer camera capture depending on browser/device.

- Up to ten photos per item, 10 MB each; JPEG, PNG, GIF, WebP.
- Multipart saves contain JSON part, revision, and repeated files fields.
- Retain existing photos by ID; omitting one requests removal from that item.
- Ownership is checked against both job and item.
- Admin sees the same server images, including after submission/completion.

InspectionPhoto stores metadata and the storage reference; actual files live under MEDIA_ROOT. The old admin itemImages.js also supports browser-local IndexedDB images, which are separate from server uploads.

### Agreements and job documents

Bids store an agreement PDF. JobDocument stores generated inspection-request PDFs and their email draft metadata. job_documents.py handles listing, uploading, retrieving, and editing these records. Email draft metadata is a to/subject/body object; storing it is not the same as sending an email.

Job document uploads require PDFs smaller than or equal to the endpoint's 10 MB limit and a PDF header. Complete/Deleted jobs reject document changes. Downloads check record ownership. Caddy blocks direct /media access in production: all private downloads go through authenticated endpoints.

## Messaging and live updates

Admin selects an inspector conversation; inspectors message their administrator. Messages persist in the database. Each message supports up to five attachments, 25 MB per file: image types above plus MP4/WebM video.

A UUID clientId makes delivery retries idempotent. Message history loads in batches with earlier-history retrieval. Inspector previews provide Remove before send, upload progress, loading states, and retry feedback. Protected attachment endpoints check permission before serving files or accepting an ETag cache validation.

SSE streams signal job/message/notification changes; clients fetch current records. Signals wake streams after commit, with periodic database checks to catch other workers' changes. The database remains the durable source of truth. watchJobUpdates.js contains shared client job-stream behavior.

Unread records are scoped per user and app realm. Read acknowledgements target the versions/cutoff actually displayed, leaving newer events unread. Request actor tracking avoids redundant alerts for a user's own save.

## Invitations and registration

Invites are signed, email-bound, expire after seven days, and are consumed by registration. Resending changes the nonce and invalidates the previous link. Registration links the user to the existing inspector record.

| Asset | Location |
| --- | --- |
| Terms reader | [InspectorTerms.jsx](src/components/InspectorTerms.jsx) |
| Published text/version | [inspectorTerms.json](src/inspectorTerms.json) |
| Downloadable original | [Terms document](public/terms/inspection-terms-and-conditions.docx) |
| Backend version | [terms.py](backend/bids/terms.py) |

Registration requires acceptedTerms=true and matching termsVersion. The server records termsAcceptedAt, termsVersion, termsAcceptedName, termsAcceptedEmail. Its timestamp is server-generated. Update the document, extracted text, and both version constants together when terms change. Existing users are not automatically forced through another acceptance flow.

## Database and migrations

| Model | Purpose |
| --- | --- |
| User | Unique email identity and hashed credentials |
| Client | Admin-owned customer/business record |
| Inspector / InspectorNumberSequence | Profile, linked user, public number, invitation/terms metadata |
| BidReferenceSequence | Year-based reference allocation; preserve existing reference codes |
| BidSettings | Owner rules/tables, CV/BV defaults, intended-use options |
| Bid | Quote, dates/counts/rates, pricing snapshots, agreement |
| Job | Source bid, inspector, status/revision, JSON items/sections, notes, external reference |
| JobDocument | Saved PDF and email draft |
| InspectionPhoto | Job/item-linked file metadata |
| Message / MessageAttachment | Persistent conversation and private files |
| Notification | Recipient/realm, record/conversation, version, read timestamp |

Local SQLite: backend/db.sqlite3. Local files: backend/media/. Production: deployment/droplet/data/db.sqlite3 and data/media/ on the host, mounted under /var/lib/inspector in the backend container.

After model changes:

```powershell
.\.venv\Scripts\python.exe backend/manage.py makemigrations
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py makemigrations --check --dry-run
```

Commit migrations with model changes. Data migrations can modify Settings as well as schema; review them before applying to live data.

## API guide

Paths are relative to Django. URL IDs are internal IDs, not public inspector numbers. View files contain the full payload/validation rules.

### Authentication

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/auth/csrf/ | Admin CSRF |
| POST | /api/auth/login/ | Admin login |
| GET | /api/auth/me/ | Current admin |
| POST | /api/auth/logout/ | Logout |
| POST | /api/auth/password-reset/ | Reset request |
| POST | /api/auth/password-reset-confirm/ | Complete reset |
| GET | /api/auth/inspector-csrf/ | Inspector CSRF |
| POST | /api/auth/inspector-login/ | Inspector login |
| POST | /api/auth/inspector-logout/ | Inspector logout |
| POST | /api/auth/inspector-password-reset/ | Inspector reset request |
| POST | /api/auth/inspector-password-reset-confirm/ | Complete inspector reset |
| GET / POST | /api/inspector-registration/ | Validate invite/register |

### Records and documents

| Method | Path | Purpose |
| --- | --- | --- |
| GET / POST | /api/bids/ | List/create bids |
| POST | /api/bids/import/ | Import bid rows |
| GET / PATCH / DELETE | /api/bids/&lt;id&gt;/ | Details, edits/status, deletion |
| GET / POST | /api/bids/&lt;id&gt;/agreement/ | Download/upload PDF |
| GET / POST | /api/jobs/ | List/create/import; ?history=1 for archives |
| GET / PATCH / DELETE | /api/jobs/&lt;id&gt;/ | Assignment, items, review, deletion |
| GET / POST | /api/jobs/&lt;id&gt;/documents/ | List/upload job documents |
| GET | /api/jobs/&lt;id&gt;/documents/agreement/ | Source agreement |
| GET / PATCH | /api/jobs/&lt;id&gt;/documents/&lt;document_id&gt;/ | Download PDF/edit email draft |
| GET / POST | /api/inspectors/ | Directory/invite creation |
| GET / PATCH / DELETE | /api/inspectors/&lt;id&gt;/ | Inspector administration |
| POST | /api/inspectors/&lt;id&gt;/invite/ | Resend invitation |
| GET / POST | /api/clients/ | List/create clients |
| GET / PATCH / DELETE | /api/clients/&lt;id&gt;/ | Client details/edit/delete |
| GET / PUT | /api/bid-settings/ | Read/save Settings |
| GET | /api/item-photos/&lt;id&gt;/ | Admin photo |

### Inspector and live routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/inspector/jobs/ | Inspector's job list/data |
| POST | /api/inspector/jobs/&lt;id&gt;/ | accept/decline/complete action and revision |
| POST | /api/inspector/jobs/&lt;id&gt;/parts/ | Save item/photos |
| GET | /api/inspector/jobs/&lt;id&gt;/agreement/ | Protected agreement |
| GET / POST | /api/inspector/profile/ | Profile read/update |
| GET | /api/inspector/item-photos/&lt;id&gt;/ | Inspector photo |
| GET / POST | /api/messages/ and /api/inspector/messages/ | Conversation read/send |
| GET | /api/messages/attachments/&lt;id&gt;/ and inspector equivalent | Private attachment |
| GET / POST | /api/notifications/ and /api/inspector/notifications/ | Unread summary/read acknowledgements |
| GET | /api/job-events/ and /api/inspector/events/ | SSE jobs |
| GET | /api/message-events/ and /api/inspector/message-events/ | SSE messages |
| GET | /api/notification-events/ and /api/inspector/notification-events/ | SSE unread updates |

Example action body: `{"action":"accept","revision":0}`. Example admin correction request: `{"revision":5,"status":"Needs Changes","reviewNotes":"Verify the serial number."}`.

Typical errors: 400 invalid input, 401 no login, 403 forbidden role/CSRF, 404 unavailable/out-of-scope record, 409 stale revision or invalid workflow transition. Permission denial can intentionally appear as 404.

## Email

Local email configuration can come from environment variables or the private backend/email_config.json file. Explicit environment values take precedence. [email_config.example.json](backend/email_config.example.json) contains placeholders only.

```powershell
Copy-Item backend/email_config.example.json backend/email_config.json
.\.venv\Scripts\python.exe backend/configure_gmail.py
```

The helper prompts for local Gmail SMTP details; it is not the Droplet deployment setup. Never commit real credentials. With the console backend, emails print in the Django terminal rather than reaching an inbox.

| Setting | Purpose |
| --- | --- |
| EMAIL_BACKEND | Django SMTP or console backend |
| EMAIL_HOST / EMAIL_PORT | Relay server and port |
| EMAIL_USE_TLS / EMAIL_USE_SSL | Transport configuration |
| EMAIL_HOST_USER / EMAIL_HOST_PASSWORD | Relay credentials |
| DEFAULT_FROM_EMAIL | Verified sender identity |
| FRONTEND_URL / INSPECTOR_FRONTEND_URL | Local app links; production derives HTTPS links from domains |

The Droplet uses a private deployment/droplet/.env based on [.env.example](deployment/droplet/.env.example). This branch's example configures an SMTP relay on port 2525. Follow the provider/host instructions in the [deployment runbook](deployment/droplet/README.md) rather than assuming the local Gmail helper applies to production. Restart/recreate the backend after environment changes and verify actual invite/reset delivery.

## Testing and builds

From the root in PowerShell:

```powershell
# Django validation
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py showmigrations

# Full backend tests use a separate test database
.\.venv\Scripts\python.exe backend/manage.py test accounts bids --noinput

# Focused backend examples
.\.venv\Scripts\python.exe backend/manage.py test bids.test_frontend_alignment bids.test_tier_settings bids.test_review_workflow bids.test_job_documents --noinput

# Inspector helper tests
node --test src/inspectorApi.test.js src/components/parts.test.js

# Admin Jest tests
Push-Location admin-frontend
$env:CI = 'true'
npm test -- --watchAll=false --runInBand
Pop-Location

# Production frontend builds
npm run build
npm --prefix admin-frontend run build

# Root ESLint
npm run lint
```

Build output is dist/ for inspector and admin-frontend/dist/ for admin. Focus a Jest run with `--runTestsByPath src/Settings.rates.test.jsx src/tierRates.mapping.test.js` after the other arguments. Inspector UI tests also live under admin-frontend/src/Inspector*.test.jsx to reuse the existing test infrastructure; mocks resolve the proper React runtime.

Focused passing tests do not prove every historical test/lint rule passes. Some older expectations describe superseded pricing/layouts. Investigate failures before changing them; this README is not a claim that the full suite is green.

Optional seed commands live in backend/bids/management/commands/. Read `manage.py help seed_bids` or `manage.py help seed_inspectors` before use because they write sample data.

Suggested manual verification: simultaneous admin/inspector login, invitation/terms, CV/BV defaults and overrides, independent Onsite tiers, tiers-v2 flat-rate precedence, Desktop OLV/FLV, item/photos across roles, submit/request changes/resubmit/approve, document downloads, message attachment removal/progress, and unread badges.

## DigitalOcean deployment

The detailed operational guide is [deployment/droplet/README.md](deployment/droplet/README.md). This section explains the files and entry points; do not treat old PythonAnywhere ZIPs as this branch's deployment pipeline.

### Services and storage

| Component | Responsibility |
| --- | --- |
| Dockerfile inspector-build/admin-build | Node 24 builds the two Vite applications |
| Dockerfile backend | Python 3.13, Django, Gunicorn gthread with 32 threads; non-root UID/GID 10001 |
| Compose backend service | Internal port 8000; Django health check; persistent host data mount |
| Compose proxy service | Caddy on public ports 80/443; depends on healthy backend |
| Caddyfile | Separate app hostnames, automatic HTTPS, API forwarding, SPA fallback |
| Caddy static handler | Django admin static assets on administrator hostname |
| Caddy private handler | Blocks direct /media access; downloads use authenticated API views |
| data/ on host | SQLite database and uploaded media, mounted at /var/lib/inspector |
| caddy_data / caddy_config | Certificate/configuration volumes |

Backend entry point is config.wsgi:application. Production selects config.production, which disables debug, requires a dedicated secret, requires distinct admin/inspector hostnames, uses HTTPS origins and secure cookies, trusts the proxy's forwarded scheme, and sets SQLite/media paths under DJANGO_DATA_DIR (default /var/lib/inspector).

### Environment

| Variable | Purpose |
| --- | --- |
| ADMIN_DOMAIN | Bare administrator hostname |
| INSPECTOR_DOMAIN | Different bare inspector hostname |
| DJANGO_SECRET_KEY | Strong stable production signing/session secret |
| DJANGO_DATA_DIR | Optional backend data-directory override |
| EMAIL_* / DEFAULT_FROM_EMAIL | SMTP relay and sender configuration |

Keep .env private. Do not print a resolved Compose configuration with secrets in logs. The checked example contains placeholders; production.py rejects missing/weak required settings.

### Release commands

On the Linux server, after completing DNS, firewall, Docker, private .env, and data permissions from the runbook, run from deployment/droplet:

```sh
docker compose config --quiet
docker compose build
docker compose run --rm --no-deps backend python manage.py check --deploy --fail-level WARNING
docker compose run --rm --no-deps backend python manage.py migrate --noinput
docker compose up -d --wait
docker compose ps
```

Create the initial superuser with `docker compose exec backend python manage.py createsuperuser`. For account transfer, use the runbook's transfer_admin instructions after backing up; the command has a specific original/target account expectation.

The source backend port is not publicly published by Compose. Caddy forwards API requests internally and serves the compiled frontends. SSE requires streaming without buffering and sufficient worker/thread capacity; verify concurrent sessions on the actual host. This stack does not require Redis, Celery, or a separate WebSocket service.

Development uses config.settings with local origins/debug. Production overrides are in config.production; setting an arbitrary DJANGO_DEBUG variable does not replace this explicit settings-module choice.

## Backups and releases

[backup_database.py](deployment/droplet/backup_database.py) uses SQLite's online backup API with locking and staged writes. It retains five successful daily database snapshots; a successful rerun on the same UTC day replaces that day's snapshot. It uses Unix fcntl and is intended for the Linux deployment.

See the runbook for installation and cron scheduling. **These snapshots cover the database, not uploaded media or private environment configuration.** Keep separate protected off-host backups of data/ and .env. For filesystem-level database/media archives, follow the runbook's stopped-write maintenance procedure.

Before a release:

1. Record the current source revision and take consistent database/media/config backups.
2. Review migrations, especially data migrations modifying Settings.
3. Build the new images, run production checks and migrations, start services, and inspect logs.
4. Verify login, private files, document PDFs, invitations/resets, and SSE on both HTTPS hosts.

Restore database and media together with their matching source version. A database-only restore can leave file references pointing to missing uploads. Rolling back after users create new records requires reconciling those writes; follow the runbook rather than overwriting live data blindly.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Cannot find manage.py | Run from root using backend/manage.py, or enter backend first. |
| Venv does not activate | Explicit .venv/Scripts/python.exe works without activation. |
| Admin 403 | Account must be an active superuser; inspect accounts/access.py and auth views. |
| Inspector 401/403 | Inspector login, active linked profile, correct CSRF/session scope. |
| Admin/inspector logins conflict | Current cookie middleware, correct frontend/API URLs, consistent local hostname. |
| Invitation invalid | Expired, consumed, or replaced by a resend; use the current link. |
| Terms acceptance rejected | Match published frontend/backend terms version and explicit acceptance. |
| No invite/reset delivery | Console output versus SMTP, relay credentials/sender, correct app URLs, backend restart. |
| Hosted links point to localhost | Check production settings module and both domain variables. |
| Job save 409 | Reload latest revision and reconcile changes. |
| Missing image/PDF | Ownership, assignment, item ID, database/media backup consistency. |
| Incorrect quote amount | Saved calculationVersion/tier snapshot, tiers-v1 versus tiers-v2, selected tiers, flat override. |
| Live updates stop | Session, SSE connection, proxy behavior, worker/thread capacity. |
| Production backend unhealthy | Inspect compose logs, required env, migrations, data directory ownership (UID 10001). |
| Production settings fail early | Missing/weak secret, identical/missing domains, wrong settings module. |
| HTTPS certificate unavailable | DNS, public 80/443, Caddy logs and certificate volumes. |
| Changes do not appear | Correct checkout/branch, fresh backend process or Docker build, correct frontend bundle. |
| Browser autofill suggestions persist | Browsers/password managers may override hints; app client/state suggestion lists are separate. |

## Development guidance

- Read this branch's code before applying instructions from another branch.
- Keep frontend price previews and server calculations synchronized; test both using identical inputs, custom tables, boundary counts, and rounding.
- Preserve historical calculation versions/snapshots unless an explicit migration is intended.
- Keep schema migrations with model changes; package shared tier JSON and the shared job watcher in builds.
- Preserve internal IDs, public inspector numbers, bid references, item IDs, message clientId values, and revision checks.
- Update UI, validation, serializer, persistence, and download permissions together when features cross layers.
- Protect file downloads and keep /media blocked publicly.
- Keep both Inter font/typography implementations synchronized.
- Do not commit .env, private SMTP settings, credentials, real customer fixtures, or backup archives.
- Separate current source from old hosting scripts, generated bundles, seed data, and historical ZIPs.

See [LOCAL_TESTING.md](LOCAL_TESTING.md) for local walkthrough notes and the [Droplet runbook](deployment/droplet/README.md) for deployment. [Backend README](backend/README.md) and [admin README](admin-frontend/README.md) contain older subsystem material; use this root README for this branch's current overview.
