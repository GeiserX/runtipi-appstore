A lightweight Docker image based on nginx:alpine that serves static websites and handles contact form submissions via SMTP. Single container combining nginx and a Go-based API. Optional Cloudflare Turnstile CAPTCHA check.

Put your site in the app's data folder, under `data/website/`. Point the contact form at `POST /api/contact`. The image exists for amd64 only.

Form fields and examples: https://github.com/GeiserX/nginx-mailer/blob/main/docs/usage.md
