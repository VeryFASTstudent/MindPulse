# MindPulse panel walkthrough

MindPulse is a university research prototype for voluntary well-being check-ins and access to support. The browser app uses the existing FastAPI service, MongoDB, and the same baseline, risk, referral, and consent rules as the original project.

## Live walkthrough

1. Open the deployed URL and register a student account. The registration flow explains storage and offers an explicit opt-in to analysis. Sharing starts off.
2. Save a daily check-in. Open Trends and change the time range and signal. A new account immediately sees its observations. The risk indicator waits for five earlier completed check-ins.
3. Open Chat and send a short message. Start the guided check-in, provide the four values, reload, and confirm. The saved daily record and private chat history survive the reload. On the free build the sentiment trace is computed by VADER. A hosted response requires a configured provider and student opt-in.
4. Go to Privacy. Edit the student profile and change analysis or sharing. Create an invitation for an authorized parent account. Sign in as the invited parent and accept the code to establish the link. Parent summaries appear after the student enables parent sharing.
5. Sign in as a provisioned counselor and publish an appointment time. As the student, enable referral sharing and request that time from Support. The counselor can accept the request, and the student can see the confirmed status.
6. Sign in as an admin and show the cohort privacy threshold. On a new database the distribution is suppressed. View account management, risk policy, the support directory, and the audit log.
7. Use a disposable test account to show a deletion request and its receipt. The account is disabled immediately. Removal from active storage is processed after a two-minute grace period while the service is awake.

## Report coverage

| Chapter 4 requirements | What the release demonstrates |
| --- | --- |
| FR-01–FR-05 | Student registration, role-based sign-in, optional university domain enforcement, provider-backed password recovery, editable profile, and email-bound parent invitation acceptance. |
| FR-06–FR-09 | Onboarding and independent sharing controls, a pause for analysis and related sharing, consent checks on stakeholder access, and a durable deletion request with an anonymous receipt. |
| FR-10–FR-14 | Guided and optional hosted chat, account-only history, sentiment processing with consent, local distress-language routing, and configurable browser push when the active host and device support it. |
| FR-15–FR-24 | Dated lifestyle and chat signals, a recency-weighted baseline, weighted deviations, three-observation smoothing, persistent threshold detection, summary-only in-app notices and recipient consent. |
| FR-25–FR-28 | Private student trends, limited linked-parent summaries, counselor notices and referrals, cohort suppression at fewer than five opted-in students, and separate admin controls. |
| FR-29–FR-33 | Support recommendations on elevated observed indicators and independent browsing of university and external directories. Counselors publish appointment times and accept student-confirmed bookings. External ratings require a verified source URL. |

## Rehearse with preloaded accounts

Use this on the presentation laptop with Docker Desktop running. The commands create a dedicated local `mindpulse_panel` database containing labeled demo conversations. Run them from the repository root. If a local MindPulse instance is already using port 3000, stop that instance first.

To add the same panel accounts and chats to the database selected by the current backend `.env` without resetting existing demo data, run this from `backend`:

```powershell
$env:ALLOW_DEMO_SEED = "true"
python -m scripts.seed_panel_demo_data
```

This additive seed refuses account-email conflicts and requires the existing synthetic Bilal, parent, and counselor accounts.

```powershell
docker compose up -d database
docker compose build web
docker compose run --rm `
  -e MONGO_DB_NAME=mindpulse_panel `
  -e ALLOW_DEMO_SEED=true `
  -v "${PWD}/backend/scripts:/opt/mindpulse/backend/scripts:ro" `
  web python -m scripts.seed_demo_data --panel
docker compose run --rm --service-ports -e MONGO_DB_NAME=mindpulse_panel web
```

Open `http://localhost:3000`. The seed command prints the demo credentials in the terminal. Refresh the fixtures close to rehearsal day so the appointment slots and trend dates are current.

| Account | What to show |
| --- | --- |
| `mindpulse-panel-danyal@lhr.nu.edu.pk` | Danyal’s 10 dated English and Roman Urdu chats and **Share with university support** already enabled. This is a local demo login and sends no email. |
| `nimra.panel@example.com` | Nimra’s eight dated conversations in English and Roman Urdu |
| `hassan.panel@example.com` | Hassan’s nine dated conversations in English and Roman Urdu |
| `bilal@mindpulse.com` | Saved demo chat, check-in history, sustained high indicator, and an appointment waiting for a decision |
| `parent@mindpulse.com` | Bilal and Danyal’s consented summaries in Family view |
| `counselor@mindpulse.com` | Sustained-pattern notice in Inbox, appointment in Requests, and available times in Availability |
| `counselor-academic@example.com` and `counselor-wellbeing@example.com` | Fictional university counselor profiles in Support, each with an available appointment |
| `admin@mindpulse.com` | Opted-in cohort aggregate, accounts, risk policy, and audit history |
| `live@mindpulse.com` | A clean student workspace for entering a fresh check-in and asking live questions |

Accept the pending appointment as the counselor, then return to Bilal’s Support page to see the accepted status. Use the live-demo account to ask an English question and follow up in Roman Urdu. For hosted model replies, configure your approved provider on the instance and enable **Allow hosted AI replies** in that student's Privacy settings. The existing demo messages are prewritten fixtures and carry a demo label.

## Evidence and boundaries

- Automated tests use an isolated MongoDB test database. The seeded sustained scenario reaches High for three consecutive days and creates one in-app event per consented recipient. The one-day-spike and sparse-history scenarios do not create an alert. These cases test software behavior.
- A clean internet deployment starts with zero accounts and zero wellness observations. Its cohort and alert views become populated through actual consenting use. Existing test accounts are excluded from the release container.
- The baseline needs five prior completed observations. Recent personal behavior has more weight, and the current score is smoothed against up to two available earlier scores. The consecutive-day gate is checked separately and a missing day breaks the streak.
- Chapter 8’s model and scenario findings describe the experiments reported there. VADER is the selected free-hosting model and has its own behavior. The release does not add clinical ground truth, cross-language validation, or a clinical performance claim.
- Preferred referral resources and identity deployments need authentic institutional configuration. Email recovery, browser push, and hosted chat depend on separate provider settings. Emergency communication, external alert transmission, and clinical care are outside the prototype’s scope.
