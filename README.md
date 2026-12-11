# EyeGuard-XAI: Reliable and Explainable Retinal Disease Screening

EyeGuard-XAI screens colour fundus photographs for **diabetic retinopathy, age-related macular
degeneration (AMD), glaucoma, hypertensive retinopathy** and **normal** eyes, and flags images that
show some other condition or that the model is unsure about. Every result comes with a Grad-CAM
heatmap, a calibrated confidence and a plain-language explanation in English or Urdu.

Final-year project, FAST-NUCES Peshawar.
Team: Talha Hanif, Muhammed Usman. Supervisor: Muhammad Zulqarnain.

> Research prototype. Not a medical device and not a diagnosis.

## Features

- **Model:** EfficientNet-B3 classifier with two specialist models (glaucoma, hypertensive
  retinopathy) and an "other condition" gate.
- **Reliability:** temperature-scaled calibration (ECE) and Monte Carlo Dropout uncertainty
  (30 passes); uncertain images are reported as "Uncertain" instead of a guess.
- **Explainability:** Grad-CAM heatmaps over the retina.
- **Web app** (FastAPI + plain JavaScript) with roles for administrators, doctors and patients:
  doctor licence approval by the administrator, email verification codes (OTP), patient records,
  scan history, doctor notes and PDF reports.
- **Assistant chatbot** (Ollama locally, or any OpenAI-compatible API such as Groq) in English and
  Urdu, grounded in the scan result, with safety guardrails and a rule-based fallback.
- **Android app** (Expo / React Native) using the same server.
- **Security and networking:** HTTPS through an encrypted tunnel, strict browser security headers,
  rate limits and account lock-out, session revocation, safe upload checks and a security log.
  See [SECURITY.md](SECURITY.md).

## Results

On a held-out test set of 3,595 images the overall accuracy is about **91%**. Recall is high for
diabetic retinopathy, AMD and normal eyes and lower for glaucoma and hypertensive retinopathy, which
have few examples. Details are in `results_v1/` and `training/reports/`.

## Repository layout

```
EyeGuard-XAI/
├── training/            data pipeline: inspect, de-duplicate, split, validate, export
├── *.ipynb              training notebooks (Kaggle / Colab GPU)
├── backend/             FastAPI server, Grad-CAM, uncertainty, auth, OTP, chatbot, PDF reports
│   └── models/          trained weights (best.pt + specialists) and calibration.json
├── frontend/            web app, served by the backend
├── mobile/              Android app (Expo)
├── results_v1/          validation metrics and confusion matrix
├── tests/               automated security tests
├── SECURITY.md          security and network design
├── deploy/             university server installation (nginx, systemd, Docker)
├── DEPLOY.md            server deployment guide
├── start_lan.bat        runs the server for phones on the same Wi-Fi and shows the address
└── start_public.bat     runs the server and publishes it through a Cloudflare Quick Tunnel
```

## Run the server

Python 3.10+ is required; a CPU is enough.

```
cd backend
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 (web app) or http://127.0.0.1:8000/docs (API).

On the first start the server creates an administrator account and prints its password
(set `EYEGUARD_ADMIN_PASSWORD` to choose it). Data is kept in `backend/data/`.

**Email codes:** copy `backend/.env.example` to `backend/.env` and fill in an SMTP account
(for Gmail, use an App Password). Without it, set `EYEGUARD_OTP_DEV=1` to print codes in the console.

**Chatbot:** install [Ollama](https://ollama.com) and run `ollama pull llama3.2:3b`, or choose the API
provider in the admin settings and set `EYEGUARD_API_KEY`.

**Public address:** install `cloudflared` (`winget install --id Cloudflare.cloudflared`) and run
`start_public.bat`. It prints an `https://….trycloudflare.com` address for the website and the app.

## Deploy on a server

See [DEPLOY.md](DEPLOY.md): `sudo bash deploy/install_linux.sh <domain>` on an Ubuntu server.

## Run the mobile app

```
cd mobile
npm install
npx expo start
```

Scan the QR code with Expo Go, then enter the server address on the sign-in screen. To build an
installable APK: `npm install -g eas-cli`, `eas login`, `eas build -p android --profile preview`.

## Security tests

```
pip install httpx
python tests/security_test.py path/to/fundus_photo.jpg
python tests/security_test_public.py
```

## Data

The main models were trained on public fundus datasets: ODIR-5K, RFMiD, REFUGE, APTOS 2019, AMDNet23,
a Kaggle 13-class fundus set and an AMD fundus/OCT set. The glaucoma and hypertensive-retinopathy
specialists also used EyePACS-AIROGS-light and the HRDC 2023 challenge data. **No dataset images or
per-image lists are included in this repository.** To retrain, download the datasets from their
sources and run the scripts in `training/` (see `training/config.py`).
