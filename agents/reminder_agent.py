"""
reminder_agent.py
Reminder & Notification Agent
--------------------------------
SATU login Google untuk DUA fitur sekaligus:
1. Google Calendar (buat event deadline & H-7)
2. Gmail API (kirim email reminder) -- menggantikan SMTP+App Password manual

Kenapa digabung? Supaya pengguna cukup klik "Login dengan Google" SEKALI di
sidebar; token hasil login (token.json) otomatis dipakai untuk Calendar
MAUPUN kirim email, tidak perlu generate App Password Gmail secara terpisah.

Token disimpan di credentials/token.json dan otomatis dipakai ulang di run
berikutnya (auto-refresh kalau kadaluarsa) -- login browser cuma perlu
sekali selama token masih valid.

SMTP+App Password TETAP didukung sebagai fallback opsional (mis. kalau
pengguna pakai email non-Gmail), tapi bukan lagi jalur utama.
"""
import os
import base64
import smtplib
import uuid
from email.mime.text import MIMEText
from datetime import datetime, timedelta, timezone

import config

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.send",
]


class ReminderAgent:
    name = "ReminderAgent"

    def _log(self, msg: str):
        print(f"[{self.name}] {msg}")

    # ================= GOOGLE LOGIN (Calendar + Gmail, satu token) =================
    def google_login(self, force: bool = False):
        """
        Menjalankan alur OAuth Google SEKALI untuk mendapatkan izin Calendar
        DAN Gmail send sekaligus. Membuka browser untuk konfirmasi login,
        lalu menyimpan token ke credentials/token.json secara otomatis.
        Dipanggil dari tombol "Login dengan Google" di sidebar.

        force=True akan memaksa login ulang meski token lama masih ada
        (mis. untuk ganti akun Google).
        """
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow

        if not os.path.exists(config.GOOGLE_CREDENTIALS_PATH):
            raise RuntimeError(
                f"File credentials.json belum ada di {config.GOOGLE_CREDENTIALS_PATH}. "
                f"Upload dulu lewat sidebar (unduh dari Google Cloud Console -> "
                f"OAuth Client ID -> Desktop App, aktifkan Calendar API & Gmail API)."
            )

        creds = None
        if not force and os.path.exists(config.GOOGLE_TOKEN_PATH):
            creds = Credentials.from_authorized_user_file(config.GOOGLE_TOKEN_PATH, GOOGLE_SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    config.GOOGLE_CREDENTIALS_PATH, GOOGLE_SCOPES
                )
                creds = flow.run_local_server(port=0)

            os.makedirs(os.path.dirname(config.GOOGLE_TOKEN_PATH), exist_ok=True)
            with open(config.GOOGLE_TOKEN_PATH, "w") as f:
                f.write(creds.to_json())
            self._log("Login Google berhasil, token tersimpan (Calendar + Gmail siap dipakai).")

        return creds

    def is_google_logged_in(self) -> bool:
        """True kalau token.json ada -- artinya login sebelumnya sudah dilakukan
        dan TIDAK perlu login ulang setiap run (persisten seperti auto-save API key)."""
        return os.path.exists(config.GOOGLE_TOKEN_PATH)

    def logout_google(self):
        if os.path.exists(config.GOOGLE_TOKEN_PATH):
            os.remove(config.GOOGLE_TOKEN_PATH)
            self._log("Logout -- token Google dihapus.")

    def _get_google_creds(self):
        """Ambil credentials tervalidasi TANPA memicu browser baru kalau token
        sudah ada & valid/bisa di-refresh (dipakai internal saat kirim event/email)."""
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        if not os.path.exists(config.GOOGLE_TOKEN_PATH):
            raise RuntimeError(
                "Belum login Google. Klik 'Login dengan Google' di sidebar terlebih dahulu."
            )
        creds = Credentials.from_authorized_user_file(config.GOOGLE_TOKEN_PATH, GOOGLE_SCOPES)
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                with open(config.GOOGLE_TOKEN_PATH, "w") as f:
                    f.write(creds.to_json())
            else:
                raise RuntimeError("Sesi Google kadaluarsa. Klik 'Login dengan Google' lagi.")
        return creds

    # ================= WEB OAUTH FLOW (untuk deployment publik multi-user) =================
    # Beda dengan google_login() di atas (yang buka browser LOKAL & simpan SATU
    # token bersama -- cocok untuk 1 user di 1 laptop), method di bawah ini
    # dipakai saat aplikasi di-deploy publik: SETIAP pengunjung redirect ke
    # Google, login dengan akunnya sendiri, lalu token-nya disimpan per-session
    # (st.session_state) oleh streamlit_app.py -- bukan file bersama di server.
    @staticmethod
    def _web_client_config():
        return {
            "web": {
                "client_id": config.GOOGLE_CLIENT_ID,
                "client_secret": config.GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [config.GOOGLE_REDIRECT_URI],
            }
        }

    def build_authorization_url(self) -> str:
        """Bangun URL consent Google untuk redirect browser SI PENGUNJUNG
        (bukan browser server). Dipanggil saat render tombol 'Login dengan
        Google' di sidebar."""
        from google_auth_oauthlib.flow import Flow

        if not config.has_google_oauth_web_app():
            raise RuntimeError(
                "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET belum dikonfigurasi. "
                "Developer aplikasi perlu mendaftarkan OAuth Client (tipe Web "
                "application) di Google Cloud Console terlebih dahulu."
            )
        flow = Flow.from_client_config(
            self._web_client_config(), scopes=GOOGLE_SCOPES,
            redirect_uri=config.GOOGLE_REDIRECT_URI,
        )
        auth_url, _state = flow.authorization_url(
            access_type="offline", include_granted_scopes="true", prompt="consent"
        )
        return auth_url

    def exchange_code_for_credentials(self, code: str):
        """Tukar authorization code (dari query param ?code=... setelah Google
        redirect balik) jadi credentials milik user yang login. Credentials
        ini disimpan oleh streamlit_app.py di st.session_state -- PER USER,
        tidak ditulis ke file bersama di server."""
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_config(
            self._web_client_config(), scopes=GOOGLE_SCOPES,
            redirect_uri=config.GOOGLE_REDIRECT_URI,
        )
        flow.fetch_token(code=code)
        return flow.credentials

    @staticmethod
    def refresh_creds_if_needed(creds):
        """Refresh token kalau sudah kadaluarsa (dipanggil sebelum tiap
        pemakaian creds dari session, supaya user tidak perlu login ulang
        selama refresh_token masih berlaku)."""
        from google.auth.transport.requests import Request
        if creds and not creds.valid and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        return creds

    def create_calendar_event_with_creds(self, creds, scholarship_name: str, deadline: str,
                                          days_before_reminder: int = 7):
        """Sama seperti create_calendar_event(), tapi creds diberikan langsung
        (dari session user), bukan diambil dari token.json bersama."""
        from googleapiclient.discovery import build

        creds = self.refresh_creds_if_needed(creds)
        service = build("calendar", "v3", credentials=creds)

        deadline_date = datetime.strptime(deadline, "%Y-%m-%d")
        reminder_date = deadline_date - timedelta(days=days_before_reminder)

        events_created = []
        for label, date_obj in [("Deadline", deadline_date), ("Persiapan Akhir", reminder_date)]:
            event = {
                "summary": f"[{label}] Pendaftaran Beasiswa: {scholarship_name}",
                "description": f"Batas akhir pendaftaran: {deadline}",
                "start": {"date": date_obj.strftime("%Y-%m-%d")},
                "end": {"date": date_obj.strftime("%Y-%m-%d")},
                "reminders": {
                    "useDefault": False,
                    "overrides": [
                        {"method": "popup", "minutes": 24 * 60},
                        {"method": "email", "minutes": 24 * 60},
                    ],
                },
            }
            created = service.events().insert(
                calendarId=config.GOOGLE_CALENDAR_ID, body=event
            ).execute()
            events_created.append(created.get("htmlLink"))
        return events_created

    # ================= FILE .ICS (kalender universal, TANPA API sama sekali) =================
    def generate_ics(self, scholarship_name: str, deadline: str,
                      days_before_reminder: int = 7) -> str:
        """
        Bikin isi file .ics (format kalender standar internasional -- RFC 5545)
        berisi 2 event: deadline & H-7 pengingat. TIDAK butuh Google Calendar API,
        TIDAK butuh login/OAuth apapun -- murni teks yang dihasilkan Python.

        User tinggal download file ini & buka -- otomatis kebaca oleh Google
        Calendar, Outlook, Apple Calendar, dan hampir semua aplikasi kalender
        (karena .ics adalah format standar terbuka, bukan spesifik Google).
        """
        if deadline == "unknown":
            raise ValueError("Deadline beasiswa ini belum diketahui, tidak bisa buat event kalender.")

        deadline_date = datetime.strptime(deadline, "%Y-%m-%d")
        reminder_date = deadline_date - timedelta(days=days_before_reminder)
        now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        def esc(text: str) -> str:
            return text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")

        lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
                  "PRODID:-//MAS Scholarship Assistant//ID", "CALSCALE:GREGORIAN"]

        for label, date_obj in [("Deadline", deadline_date), ("Persiapan Akhir", reminder_date)]:
            uid = f"{uuid.uuid4()}@mas-scholarship-assistant"
            date_str = date_obj.strftime("%Y%m%d")
            next_day_str = (date_obj + timedelta(days=1)).strftime("%Y%m%d")
            lines += [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART;VALUE=DATE:{date_str}",
                f"DTEND;VALUE=DATE:{next_day_str}",
                f"SUMMARY:{esc(f'[{label}] Pendaftaran Beasiswa: {scholarship_name}')}",
                f"DESCRIPTION:{esc(f'Batas akhir pendaftaran: {deadline}')}",
                "BEGIN:VALARM",
                "TRIGGER:-P1D",
                "ACTION:DISPLAY",
                "DESCRIPTION:Reminder",
                "END:VALARM",
                "END:VEVENT",
            ]

        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"

    # ================= EMAIL (via Gmail API session, opsional) =================
    def send_email_via_gmail_with_creds(self, creds, to_email: str, scholarship_name: str,
                                         deadline: str, extra_note: str = ""):
        """Sama seperti send_email_via_gmail(), tapi creds dari session user."""
        from googleapiclient.discovery import build

        creds = self.refresh_creds_if_needed(creds)
        service = build("gmail", "v1", credentials=creds)

        subject = f"[Reminder Beasiswa] {scholarship_name} - Deadline {deadline}"
        body = (
            f"Halo,\n\nIni pengingat bahwa pendaftaran beasiswa berikut akan segera ditutup:\n\n"
            f"Nama Beasiswa : {scholarship_name}\nDeadline      : {deadline}\n{extra_note}\n\n"
            f"Pastikan seluruh dokumen administrasi sudah lengkap.\n\n-- {config.EMAIL_SENDER_NAME}"
        )
        message = MIMEText(body, "plain", "utf-8")
        message["to"] = to_email
        message["subject"] = subject
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        service.users().messages().send(userId="me", body={"raw": raw}).execute()
        self._log(f"Email (Gmail API, sesi web) terkirim ke {to_email} untuk '{scholarship_name}'")

    # ================= EMAIL =================
    def send_email_via_gmail(self, to_email: str, scholarship_name: str, deadline: str,
                              extra_note: str = ""):
        """Kirim email lewat Gmail API memakai token hasil google_login() --
        TIDAK butuh App Password sama sekali."""
        from googleapiclient.discovery import build

        creds = self._get_google_creds()
        service = build("gmail", "v1", credentials=creds)

        subject = f"[Reminder Beasiswa] {scholarship_name} - Deadline {deadline}"
        body = (
            f"Halo,\n\n"
            f"Ini pengingat bahwa pendaftaran beasiswa berikut akan segera ditutup:\n\n"
            f"Nama Beasiswa : {scholarship_name}\n"
            f"Deadline      : {deadline}\n"
            f"{extra_note}\n\n"
            f"Pastikan seluruh dokumen administrasi sudah lengkap.\n\n"
            f"-- {config.EMAIL_SENDER_NAME}"
        )
        message = MIMEText(body, "plain", "utf-8")
        message["to"] = to_email
        message["subject"] = subject
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

        service.users().messages().send(userId="me", body={"raw": raw}).execute()
        self._log(f"Email (Gmail API) terkirim ke {to_email} untuk '{scholarship_name}'")

    def send_email_via_smtp(self, to_email: str, scholarship_name: str, deadline: str,
                             extra_note: str = ""):
        """Fallback opsional: kirim lewat SMTP+App Password (mis. email non-Gmail)."""
        if not config.SMTP_USERNAME or not config.SMTP_PASSWORD:
            raise RuntimeError("SMTP_USERNAME / SMTP_PASSWORD belum diatur.")

        subject = f"[Reminder Beasiswa] {scholarship_name} - Deadline {deadline}"
        body = (
            f"Halo,\n\nIni pengingat bahwa pendaftaran beasiswa berikut akan segera ditutup:\n\n"
            f"Nama Beasiswa : {scholarship_name}\nDeadline      : {deadline}\n{extra_note}\n\n"
            f"-- {config.EMAIL_SENDER_NAME}"
        )
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = config.SMTP_USERNAME
        msg["To"] = to_email

        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.starttls()
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.sendmail(config.SMTP_USERNAME, [to_email], msg.as_string())
        self._log(f"Email (SMTP) terkirim ke {to_email} untuk '{scholarship_name}'")

    def send_email_reminder(self, to_email: str, scholarship_name: str, deadline: str,
                             extra_note: str = ""):
        """Pilih otomatis: Gmail API kalau sudah login Google, kalau belum coba SMTP."""
        if self.is_google_logged_in():
            self.send_email_via_gmail(to_email, scholarship_name, deadline, extra_note)
        elif config.has_smtp():
            self.send_email_via_smtp(to_email, scholarship_name, deadline, extra_note)
        else:
            raise RuntimeError(
                "Belum ada cara mengirim email -- login Google (disarankan) atau isi SMTP di sidebar."
            )

    # ================= GOOGLE CALENDAR =================
    def create_calendar_event(self, scholarship_name: str, deadline: str,
                               days_before_reminder: int = 7):
        from googleapiclient.discovery import build

        creds = self._get_google_creds()
        service = build("calendar", "v3", credentials=creds)

        deadline_date = datetime.strptime(deadline, "%Y-%m-%d")
        reminder_date = deadline_date - timedelta(days=days_before_reminder)

        events_created = []
        for label, date_obj in [("Deadline", deadline_date), ("Persiapan Akhir", reminder_date)]:
            event = {
                "summary": f"[{label}] Pendaftaran Beasiswa: {scholarship_name}",
                "description": f"Batas akhir pendaftaran: {deadline}",
                "start": {"date": date_obj.strftime("%Y-%m-%d")},
                "end": {"date": date_obj.strftime("%Y-%m-%d")},
                "reminders": {
                    "useDefault": False,
                    "overrides": [
                        {"method": "popup", "minutes": 24 * 60},
                        {"method": "email", "minutes": 24 * 60},
                    ],
                },
            }
            created = service.events().insert(
                calendarId=config.GOOGLE_CALENDAR_ID, body=event
            ).execute()
            events_created.append(created.get("htmlLink"))
            self._log(f"Event '{label}' dibuat: {created.get('htmlLink')}")

        return events_created

    # ================= Gabungan =================
    def schedule_all_reminders(self, scholarship_name: str, deadline: str, to_email: str = None,
                                use_calendar: bool = True, use_email: bool = True,
                                google_creds=None):
        """
        google_creds: kalau diisi (Credentials object dari session web user),
        dipakai untuk Calendar & Gmail via jalur Web OAuth (multi-user aman).
        Kalau None, jatuh ke jalur lokal (token.json bersama / SMTP) --
        cocok untuk CLI single-user.
        """
        results = {}
        if use_calendar and deadline != "unknown":
            try:
                if google_creds is not None:
                    results["calendar_events"] = self.create_calendar_event_with_creds(
                        google_creds, scholarship_name, deadline)
                else:
                    results["calendar_events"] = self.create_calendar_event(scholarship_name, deadline)
            except Exception as e:
                self._log(f"Gagal membuat event calendar: {e}")
                results["calendar_error"] = str(e)

        if use_email and to_email:
            try:
                if google_creds is not None:
                    self.send_email_via_gmail_with_creds(google_creds, to_email, scholarship_name, deadline)
                else:
                    self.send_email_reminder(to_email, scholarship_name, deadline)
                results["email_sent"] = True
            except Exception as e:
                self._log(f"Gagal mengirim email: {e}")
                results["email_error"] = str(e)

        return results
