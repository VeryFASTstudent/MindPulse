# Deploy MindPulse

The browser app and FastAPI share one HTTPS origin. MongoDB Atlas holds application records outside the web container. A new database starts empty and records come from the people using the app.

## Free Render deployment

1. Create a MongoDB Atlas Free cluster and a database user with read and write access to the `mindpulse` database. Copy the Atlas driver connection string into your password manager. Keep the real password and connection string out of Git and chat.
2. Create a **Blueprint** in Render, link the MindPulse repository, and select the branch containing this release. Render reads `render.yaml` at the repository root. The blueprint chooses the Free web plan and generates the signing secret.
3. Enter the Atlas connection string as `MONGO_URI` in Render. When the service is created, use its listed outbound ranges to configure Atlas Network Access. Add your workstation IP temporarily if you will provision staff accounts from it.
4. Deploy. Confirm that the service’s root URL opens the MindPulse sign-in screen and that `/health` returns `"status":"ok"`. Create and sign in with a disposable evaluator account before circulating the URL.
5. Provision only authorized parent, counselor, and admin accounts. Use the interactive command below from a workstation allowed to reach Atlas. A parent account accepts a student invitation after provisioning.

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-web.txt
python -m scripts.provision_stakeholder
```

Set `MONGO_URI` and `MONGO_DB_NAME=mindpulse` in the workstation’s private environment before running the script. The sample `backend/.env.example` documents the variables. In a shared evaluation environment, issue individual credentials to authorized role holders.

## Optional integrations

| Capability | Configuration |
| --- | --- |
| Password recovery | Set `EMAIL_API_KEY` to a Resend key, `EMAIL_FROM` to a sender on a domain verified by that provider, and `PUBLIC_APP_URL` to the deployed HTTPS origin. Verify one real password reset on each environment before advertising recovery. |
| Browser push | Generate a VAPID P-256 key pair. Set `VAPID_PRIVATE_KEY` to the URL-safe base64 DER private key, `VAPID_PUBLIC_KEY` to the uncompressed base64url public key, and `VAPID_SUBJECT` to an operator contact URI. Students choose a reminder time and opt in from a supported browser. Render Free can sleep, so reminders are best effort on that plan. |
| Hosted chatbot replies | Choose `CHAT_PROVIDER` and set the corresponding server-side API key. Students must opt in to hosted replies. Guided chat remains available without a key or when the provider fails. |
| University-only registration | Set `REQUIRE_UNIVERSITY_EMAIL=true` and configure `UNIVERSITY_EMAIL_DOMAINS`. This checks the address domain. It does not verify mailbox ownership. |
| Institutional alert contact | Set `UNIVERSITY_PSYCHOLOGIST_EMAIL` to the verified destination if the institutional workflow requires an email outbox record. Notifications in the current release are in-app or queued, with external email and WhatsApp alert delivery disabled. |
| Transformer sentiment | Use a larger deployment with `backend/requirements.txt` and `SENTIMENT_BACKEND=transformer`. The free Docker build uses VADER locally. |

## Local run

With Docker installed, run `docker compose up --build` and open `http://localhost:3000`. The database is isolated inside the Compose network and uses a named volume. Compose is for development. Use the Render settings for an internet-accessible build.

You can also run FastAPI directly from `backend` with an accessible MongoDB instance. Install `requirements-web.txt`, set `MONGO_URI` and `SENTIMENT_BACKEND=vader`, then run `uvicorn app.main:app --port 3000`. The original Flutter client is retained and can target the same API with its existing `MINDPULSE_API_BASE_URL` build define.

[Render Free documentation](https://render.com/docs/free) · [Atlas Free cluster documentation](https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/)
