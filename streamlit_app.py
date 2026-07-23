"""
streamlit_app.py
=================================================================
Multi-Agent Scholarship Application Assistant -- Antarmuka Web
=================================================================
Jalankan:
    streamlit run streamlit_app.py

Semua kredensial (API key, SMTP, Google Calendar) BISA diisi lewat
sidebar aplikasi ini secara langsung -- tidak wajib mengedit file .env
terlebih dahulu, cocok untuk demo/portofolio.
"""
import os
import streamlit as st

import config
import storage
from orchestrator import MASOrchestrator
from models import UserProfile

st.set_page_config(page_title="MAS Scholarship Assistant", page_icon="🎓", layout="wide")

# ============================================================
# 1) TIMPA CONFIG DARI st.secrets (kalau di-deploy ke Streamlit Cloud)
#    Nilai di .streamlit/secrets.toml (dikelola developer lewat dashboard
#    Streamlit Cloud, TIDAK di-commit ke git) otomatis dipakai di sini --
#    pengunjung situs TIDAK PERNAH melihat atau input nilai-nilai ini.
# ============================================================
try:
    if hasattr(st, "secrets") and len(st.secrets) > 0:
        config.load_from_streamlit_secrets(dict(st.secrets))
except Exception:
    pass  # secrets.toml belum ada (mode lokal) -- tidak masalah, fallback ke .env

# ============================================================
# 2) TANGKAP REDIRECT DARI GOOGLE (?code=...) -- WEB OAUTH LOGIN
#    Setelah pengunjung login & konfirmasi di Google, browser MEREKA
#    di-redirect balik ke sini dengan parameter ?code=xxx. Kita tukar kode
#    itu jadi credentials MILIK PENGUNJUNG ITU SENDIRI, simpan di
#    st.session_state (per-session, TIDAK ditulis ke file bersama di server
#    -- jadi aman untuk banyak pengunjung sekaligus).
# ============================================================
if "google_creds" not in st.session_state:
    st.session_state.google_creds = None

_query_code = st.query_params.get("code")
if _query_code and st.session_state.google_creds is None:
    try:
        from orchestrator import MASOrchestrator as _TempOrch
        _temp_orch = st.session_state.get("orch") or _TempOrch()
        st.session_state.google_creds = _temp_orch.exchange_google_code(_query_code)
        st.query_params.clear()
        st.success("✅ Login Google berhasil!")
    except Exception as e:
        st.error(f"Login Google gagal: {e}")
        st.query_params.clear()

# ============================================================
# STATE & SETUP
# ============================================================
if "orch" not in st.session_state:
    st.session_state.orch = MASOrchestrator(session_store=st.session_state)
orch: MASOrchestrator = st.session_state.orch


def run_safely(fn, *args, spinner_text="Memproses...", **kwargs):
    """Menjalankan pemanggilan agent dengan penanganan error yang rapi di UI."""
    try:
        with st.spinner(spinner_text):
            return fn(*args, **kwargs), None
    except RuntimeError as e:
        return None, str(e)
    except Exception as e:
        return None, f"Terjadi kesalahan: {e}"


# ============================================================
# SIDEBAR — KONFIGURASI & STATUS
# ============================================================
with st.sidebar:

    st.header("⚙️ Konfigurasi")
    st.caption("🔒 Semua key di bawah **otomatis tersimpan permanen** ke file `.env` lokal "
               "saat Anda klik Simpan — tidak perlu diisi ulang tiap kali aplikasi dijalankan.")

    with st.expander("🔑 Groq API (wajib — LLM gratis)", expanded=not config.has_groq_key()):
        st.caption("Buat API key gratis (tanpa kartu kredit) di [console.groq.com/keys](https://console.groq.com/keys)")
        groq_key_input = st.text_input(
            "GROQ_API_KEY", type="password", value=config.GROQ_API_KEY,
        )
        groq_model_input = st.text_input("Model", value=config.GROQ_MODEL,
                                          help="Default: llama-3.3-70b-versatile")
        if st.button("💾 Simpan Groq API Key"):
            if not groq_key_input.strip():
                st.error("Isi API key terlebih dahulu (jangan kosong).")
            else:
                config.set_groq_api_key(groq_key_input, groq_model_input)
                import graph as graph_module
                graph_module.reset_claude_agents()
                st.session_state.orch = MASOrchestrator(session_store=st.session_state)
                st.success("✅ Tersimpan permanen ke .env — tidak perlu diisi ulang lagi.")
                st.rerun()

    with st.expander("🔍 Tavily API (wajib — web search gratis)", expanded=not config.has_tavily_key()):
        st.caption("Buat API key gratis (1.000 kredit/bulan) di [app.tavily.com](https://app.tavily.com)")
        tavily_key_input = st.text_input(
            "TAVILY_API_KEY", type="password", value=config.TAVILY_API_KEY,
        )
        if st.button("💾 Simpan Tavily API Key"):
            if not tavily_key_input.strip():
                st.error("Isi API key terlebih dahulu (jangan kosong).")
            else:
                config.set_tavily_api_key(tavily_key_input)
                import graph as graph_module
                graph_module.reset_claude_agents()
                st.session_state.orch = MASOrchestrator(session_store=st.session_state)
                st.success("✅ Tersimpan permanen ke .env — tidak perlu diisi ulang lagi.")
                st.rerun()

    with st.expander("🔐 Login Google (opsional — cuma untuk Gmail API & Calendar API langsung)",
                      expanded=False):
        st.caption(
            "**Tidak wajib.** Reminder email & kalender sudah bisa jalan lewat "
            "SMTP + file .ics (lihat tab Reminder) tanpa perlu login ini sama "
            "sekali. Login Google di sini cuma kalau Anda mau pakai Gmail API "
            "atau Google Calendar API langsung sebagai alternatif."
        )

        if config.has_google_oauth_web_app():
            # ---- MODE WEB (untuk deployment publik, mis. Streamlit Cloud) ----
            # Client ID/secret sudah dikonfigurasi developer lewat st.secrets --
            # pengunjung TIDAK perlu upload apapun, cukup klik login.
            st.caption(
                "Klik tombol di bawah untuk login dengan akun Google Anda sendiri. "
                "Calendar & pengiriman email reminder akan pakai akun Anda, "
                "bukan akun siapapun yang lain."
            )
            if st.session_state.google_creds is not None:
                st.success("✅ Sudah login Google — Calendar & Email siap dipakai untuk sesi ini.")
                if st.button("🔓 Logout Google"):
                    st.session_state.google_creds = None
                    st.rerun()
                st.caption("Catatan: login ini berlaku selama tab browser ini terbuka. "
                          "Kalau reload/tutup tab, perlu login ulang (session-based, "
                          "supaya akun Anda tidak tercampur dengan pengunjung lain).")
            else:
                try:
                    auth_url = orch.build_google_authorization_url()
                    st.link_button("🔑 Login dengan Google", auth_url, type="primary")
                except Exception as e:
                    st.error(f"Tidak bisa membuat link login: {e}")
        else:
            # ---- MODE LOKAL (dev di laptop sendiri, belum ada Web OAuth Client) ----
            st.caption(
                "Mode developer/lokal: upload OAuth Client (Desktop App), "
                "buka browser lokal untuk login sekali. Untuk deployment publik, "
                "developer perlu daftarkan **Web application** OAuth Client & "
                "isi GOOGLE_CLIENT_ID/SECRET lewat st.secrets."
            )
            uploaded_cred = st.file_uploader("Upload credentials.json", type="json")
            if uploaded_cred is not None:
                os.makedirs(os.path.dirname(config.GOOGLE_CREDENTIALS_PATH), exist_ok=True)
                with open(config.GOOGLE_CREDENTIALS_PATH, "wb") as f:
                    f.write(uploaded_cred.getbuffer())
                st.success("✅ credentials.json tersimpan permanen.")

            if config.has_google_login():
                st.success("✅ Sudah login Google (mode lokal) — tidak perlu login ulang tiap run.")
                if st.button("🔓 Logout Google"):
                    orch.google_logout()
                    st.success("Logout berhasil.")
                    st.rerun()
            else:
                login_disabled = not config.has_google_credentials()
                if st.button("🔑 Login dengan Google (lokal)", disabled=login_disabled, type="primary"):
                    try:
                        with st.spinner("Membuka jendela login Google di browser..."):
                            orch.google_login()
                        st.success("✅ Login berhasil! Token tersimpan otomatis.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Login gagal: {e}")
                if login_disabled:
                    st.caption("Upload credentials.json dulu untuk mengaktifkan tombol login.")

    with st.expander("✉️ SMTP manual (fallback opsional, non-Gmail)"):
        st.caption("Cuma perlu kalau TIDAK memakai Login Google di atas, "
                   "mis. pakai penyedia email lain.")
        smtp_user = st.text_input("SMTP_USERNAME", value=config.SMTP_USERNAME)
        smtp_pass = st.text_input("SMTP_PASSWORD", type="password", value=config.SMTP_PASSWORD)
        if st.button("💾 Simpan SMTP"):
            if not smtp_user.strip() or not smtp_pass.strip():
                st.error("Isi username dan password terlebih dahulu (jangan kosong).")
            else:
                config.set_smtp_credentials(smtp_user, smtp_pass)
                st.success("✅ Tersimpan permanen ke .env — tidak perlu diisi ulang lagi.")
                st.rerun()

    st.divider()
    st.subheader("Status Koneksi")
    st.markdown(f"{'✅' if config.has_groq_key() else '❌'} Groq API (LLM)")
    st.markdown(f"{'✅' if config.has_tavily_key() else '❌'} Tavily API (Web Search)")
    _google_ready = (st.session_state.google_creds is not None) or config.has_google_login()
    st.markdown(f"{'✅' if _google_ready else '⚪'} Login Google (Calendar + Email)")
    st.markdown(f"{'✅' if config.has_smtp() else '⚪'} SMTP manual (fallback)")

    st.divider()
    st.caption(f"📄 Kredensial tersimpan di: `{os.path.relpath(config.ENV_PATH)}`")
    col_reset1, col_reset2 = st.columns(2)
    with col_reset1:
        if st.button("🗑️ Reset data", type="secondary", use_container_width=True):
            for f in [config.SCHOLARSHIPS_FILE, config.PROFILE_FILE,
                      config.ELIGIBILITY_FILE, config.REMINDERS_FILE]:
                if os.path.exists(f):
                    os.remove(f)
            st.session_state.pop("eligibility_results", None)
            st.success("Data direset.")
            st.rerun()
    with col_reset2:
        if st.button("🔑 Lupakan kredensial", type="secondary", use_container_width=True):
            config.clear_all_credentials()
            import graph as graph_module
            graph_module.reset_claude_agents()
            st.session_state.orch = MASOrchestrator(session_store=st.session_state)
            st.success("Kredensial dihapus dari .env.")
            st.rerun()

# ============================================================
# HEADER
# ============================================================
st.title("🎓 Multi-Agent Scholarship Application Assistant")
st.caption("Search Agent • Eligibility Agent • Document Agent • Reminder Agent — didukung Claude API")

if not config.has_groq_key() or not config.has_tavily_key():
    st.warning("⚠️ Isi **GROQ_API_KEY** dan **TAVILY_API_KEY** di sidebar terlebih dahulu "
               "(keduanya gratis) untuk mengaktifkan Search, Eligibility, dan Document Agent.")

tab_profile, tab_search, tab_eligibility, tab_docs, tab_reminder, tab_knowledge, tab_summary, tab_eval = st.tabs(
    ["1️⃣ Profil", "2️⃣ Cari Beasiswa", "3️⃣ Analisis Kecocokan",
     "4️⃣ Dokumen", "5️⃣ Reminder", "📚 Knowledge Base (RAG)", "📊 Ringkasan", "🧪 Evaluasi"]
)

# ---------------- TAB 1: PROFIL ----------------
with tab_profile:
    st.subheader("Profil Pengguna")
    existing = orch.load_profile()
    with st.form("profile_form"):
        col1, col2 = st.columns(2)
        with col1:
            full_name = st.text_input("Nama lengkap", value=existing.full_name if existing else "")
            nationality = st.text_input("Kewarganegaraan", value=existing.nationality if existing else "Indonesia")
            current_level = st.selectbox("Pendidikan saat ini", ["SMA", "S1", "S2"],
                                          index=["SMA", "S1", "S2"].index(existing.current_education_level) if existing else 1)
            target_level = st.selectbox("Target jenjang", ["S1", "S2", "S3"],
                                         index=["S1", "S2", "S3"].index(existing.target_degree_level) if existing else 1)
            field = st.text_input("Bidang studi", value=existing.field_of_study if existing else "")
        with col2:
            gpa = st.number_input("IPK", 0.0, 100.0, value=existing.gpa if existing else 3.5)
            gpa_scale = st.number_input("Skala IPK", 4.0, 100.0, value=existing.gpa_scale if existing else 4.0)
            lang_certs = st.text_input("Sertifikat bahasa (pisahkan koma)",
                                        value=", ".join(existing.language_certificates) if existing else "")
            work_exp = st.number_input("Pengalaman kerja (tahun)", 0.0, 40.0,
                                        value=float(existing.work_experience_years) if existing else 0.0)
            publications = st.number_input("Jumlah publikasi", 0, 100,
                                            value=existing.publications if existing else 0)
        countries = st.text_input("Preferensi negara (pisahkan koma)",
                                   value=", ".join(existing.preferred_countries) if existing else "")
        funding = st.selectbox("Preferensi pendanaan", ["fully_funded", "partial"],
                                index=0 if not existing or existing.preferred_funding_type == "fully_funded" else 1)
        notes = st.text_area("Catatan tambahan", value=existing.notes if existing else "")

        submitted = st.form_submit_button("💾 Simpan Profil", type="primary")
        if submitted:
            if not full_name or not field:
                st.error("Nama lengkap dan bidang studi wajib diisi.")
            else:
                profile = UserProfile(
                    full_name=full_name, nationality=nationality,
                    current_education_level=current_level, target_degree_level=target_level,
                    field_of_study=field, gpa=gpa, gpa_scale=gpa_scale,
                    language_certificates=[c.strip() for c in lang_certs.split(",") if c.strip()],
                    work_experience_years=work_exp, publications=publications,
                    preferred_countries=[c.strip() for c in countries.split(",") if c.strip()],
                    preferred_funding_type=funding, notes=notes,
                )
                orch.save_profile(profile)
                st.success("✅ Profil tersimpan.")

# ---------------- TAB 2: SEARCH ----------------
with tab_search:
    st.subheader("🔍 Scholarship Search Agent")
    st.caption("Agent akan mencari beasiswa nyata & terkini dari sumber resmi menggunakan web search.")

    c1, c2, c3 = st.columns(3)
    with c1:
        field_q = st.text_input("Bidang studi yang dicari", key="search_field")
    with c2:
        level_q = st.selectbox("Jenjang", ["S1", "S2", "S3"], index=1, key="search_level")
    with c3:
        countries_q = st.text_input("Preferensi negara (opsional)", key="search_countries")

    if st.button("🔍 Cari Beasiswa", type="primary",
                  disabled=not (config.has_groq_key() and config.has_tavily_key())):
        if not field_q:
            st.error("Isi bidang studi terlebih dahulu.")
        else:
            countries_list = [c.strip() for c in countries_q.split(",") if c.strip()]
            search_output, error = run_safely(
                orch.run_search, field_q, level_q, countries_list,
                spinner_text="🔎 Agent sedang menjelajah web untuk mencari beasiswa "
                             "(target minimal 10 hasil)..."
            )
            if error:
                st.error(error)
            else:
                message, results = search_output
                if message:
                    st.warning(f"⚠️ {message}")
                    st.info("Berikut beberapa alternatif beasiswa lain yang sedang dibuka "
                            "(mungkin tidak 100% sesuai kriteria Anda):")
                    st.success(f"Ditemukan {len(results)} beasiswa alternatif.")
                else:
                    st.success(f"✅ Ditemukan {len(results)} beasiswa baru "
                              f"{'(memenuhi target minimal 10)' if len(results) >= 10 else ''}.")

    all_scholarships = orch.load_scholarships()
    if all_scholarships:
        st.write(f"### 📋 Daftar Beasiswa Tersimpan ({len(all_scholarships)})")
        st.dataframe([{
            "ID": s.id, "Nama": s.name, "Negara": s.country,
            "Jenjang": s.degree_level, "Deadline": s.deadline,
            "Provider": s.provider, "Catatan": s.notes, "Sumber": s.source_url,
        } for s in all_scholarships], use_container_width=True)
    else:
        st.info("Belum ada data beasiswa. Gunakan form di atas untuk mencari.")

# ---------------- TAB 3: ELIGIBILITY ----------------
with tab_eligibility:
    st.subheader("⚖️ Eligibility Analysis Agent")
    profile = orch.load_profile()
    scholarships = orch.load_scholarships()

    if not profile:
        st.warning("Isi profil terlebih dahulu di tab **1️⃣ Profil**.")
    elif not scholarships:
        st.warning("Cari beasiswa terlebih dahulu di tab **2️⃣ Cari Beasiswa**.")
    else:
        st.caption(f"Menganalisis kecocokan profil **{profile.full_name}** terhadap "
                   f"{len(scholarships)} beasiswa tersimpan.")
        if st.button("⚖️ Jalankan Analisis Kecocokan", type="primary",
                      disabled=not config.has_groq_key()):
            results, error = run_safely(
                orch.run_eligibility, profile, scholarships,
                spinner_text="🧠 Agent sedang menganalisis kecocokan profil..."
            )
            if error:
                st.error(error)
            else:
                st.session_state["eligibility_results"] = results
                st.success("Analisis selesai.")

        results = st.session_state.get("eligibility_results") or orch.load_eligibility_results()
        if results:
            st.write("### Hasil Analisis (diurutkan dari paling cocok)")
            for r in results:
                color = "🟢" if r.match_score >= 70 else ("🟡" if r.match_score >= 40 else "🔴")
                with st.expander(f"{color} **{r.match_score}/100** — {r.scholarship_name}"):
                    colA, colB = st.columns(2)
                    with colA:
                        st.markdown("**✅ Kriteria terpenuhi:**")
                        for m in r.matched_criteria:
                            st.write(f"- {m}")
                    with colB:
                        st.markdown("**⚠️ Kesenjangan (gaps):**")
                        for g in r.gaps:
                            st.write(f"- {g}")
                    st.markdown(f"**💡 Rekomendasi:** {r.recommendation}")

# ---------------- TAB 4: DOCUMENTS ----------------
with tab_docs:
    st.subheader("📄 Document Preparation Agent")
    st.caption("Agent membuat **template** dokumen (struktur + instruksi per bagian) — "
               "isi tetap Anda tulis sendiri, agar dokumen benar-benar personal.")
    profile = orch.load_profile()
    scholarships = orch.load_scholarships()

    if not profile or not scholarships:
        st.warning("Pastikan profil & daftar beasiswa sudah ada (tab 1 & 2).")
    else:
        options = {f"{s.name} ({s.id})": s for s in scholarships}
        choice = st.selectbox("Pilih beasiswa", list(options.keys()))
        if st.button("📄 Buat Template Dokumen", type="primary",
                      disabled=not config.has_groq_key()):
            paths, error = run_safely(
                orch.run_document_generation, profile, options[choice],
                spinner_text="✍️ Agent sedang menyusun struktur dokumen..."
            )
            if error:
                st.error(error)
            else:
                st.success("Template berhasil dibuat (belum diisi konten pribadi):")
                cols = st.columns(len(paths))
                for col, (label, path) in zip(cols, paths.items()):
                    with col:
                        with open(path, "rb") as f:
                            st.download_button(
                                label=f"⬇️ {label}",
                                data=f.read(),
                                file_name=os.path.basename(path),
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            )

# ---------------- TAB 5: REMINDER ----------------
with tab_reminder:
    st.subheader("⏰ Reminder & Notification Agent")
    scholarships = orch.load_scholarships()
    if not scholarships:
        st.warning("Belum ada data beasiswa.")
    else:
        options = {f"{s.name} ({s.id}) — deadline {s.deadline}": s for s in scholarships}
        choice = st.selectbox("Pilih beasiswa", list(options.keys()), key="reminder_choice")
        sch = options[choice]

        st.divider()
        st.markdown("### 📅 Kalender (file .ics — tanpa API, tanpa login)")
        st.caption(
            "Download file kalender standar (kompatibel Google Calendar, Outlook, "
            "Apple Calendar, dll). Klik file yang terdownload untuk otomatis "
            "menambahkannya ke aplikasi kalender Anda."
        )
        if sch.deadline == "unknown":
            st.warning("Deadline beasiswa ini belum diketahui, file kalender tidak bisa dibuat.")
        else:
            ics_content, ics_error = run_safely(orch.generate_ics, sch,
                                                 spinner_text="Menyiapkan file kalender...")
            if ics_error:
                st.error(ics_error)
            else:
                safe_name = "".join(c if c.isalnum() else "_" for c in sch.name)[:40]
                st.download_button(
                    "⬇️ Download event kalender (.ics)", ics_content,
                    file_name=f"reminder_{safe_name}.ics", mime="text/calendar",
                )

        st.divider()
        st.markdown("### ✉️ Email Reminder")
        email = st.text_input("Email tujuan reminder")

        google_ready = (st.session_state.google_creds is not None) or config.has_google_login()
        email_ready = config.has_smtp() or google_ready
        if not email_ready:
            st.caption("⚪ Isi SMTP di sidebar untuk mengaktifkan (App Password Gmail, ~2 menit).")
        elif google_ready:
            st.caption("✅ Siap kirim lewat Gmail API (login Google aktif).")
        else:
            st.caption("✅ Siap kirim lewat SMTP.")

        if st.button("✉️ Kirim Email Reminder", type="primary", disabled=not email_ready):
            if not email:
                st.error("Isi email tujuan terlebih dahulu.")
            else:
                result, error = run_safely(
                    orch.run_reminders, sch, email,
                    use_calendar=False,  # Calendar API tidak dipakai lagi -- sudah digantikan file .ics
                    use_email=True,
                    google_creds=st.session_state.google_creds,
                    spinner_text="Mengirim email..."
                )
                if error:
                    st.error(error)
                else:
                    st.success("✅ Email reminder terkirim.")
                    st.json(result)

        with st.expander("⚙️ Advanced: pakai Google Calendar API langsung (opsional)"):
            st.caption(
                "Kalau Anda tetap ingin event otomatis masuk ke Google Calendar "
                "(bukan lewat download file .ics), bisa login Google di sidebar "
                "lalu aktifkan opsi ini. Tidak wajib -- file .ics di atas sudah "
                "cukup untuk kebanyakan kebutuhan."
            )
            use_cal_api = st.checkbox("📅 Buat event lewat Google Calendar API",
                                       value=False, disabled=not google_ready)
            if not google_ready:
                st.caption("Login Google di sidebar dulu untuk mengaktifkan opsi ini.")
            if use_cal_api and st.button("Buat Event via Calendar API"):
                result, error = run_safely(
                    orch.run_reminders, sch, "", use_calendar=True, use_email=False,
                    google_creds=st.session_state.google_creds,
                    spinner_text="Membuat event Google Calendar..."
                )
                if error:
                    st.error(error)
                else:
                    st.success("Event Calendar dibuat.")
                    st.json(result)

# ---------------- TAB 6: SUMMARY ----------------
with tab_knowledge:
    st.subheader("📚 Knowledge Management Agent (RAG)")
    st.caption(
        "Representasi Divisi Knowledge Management (lihat STUDI_KASUS.md). "
        "Menjawab pertanyaan SOP/kebijakan internal berdasarkan dokumen yang "
        "sudah di-*embed* & disimpan di vector DB — jawaban selalu bersumber "
        "dari dokumen asli, bukan karangan LLM."
    )

    vector_store_exists = os.path.isdir("vector_store")
    if not vector_store_exists:
        st.warning(
            "⚠️ Vector store belum ada. Jalankan "
            "`colab_notebooks/01_build_embeddings_ragdb.ipynb` di **Google Colab** "
            "terlebih dahulu (butuh download model embedding + generate embedding "
            "dokumen SOP — lebih cepat di Colab daripada laptop biasa), lalu extract "
            "hasil `vector_store.zip` ke folder `vector_store/` di project ini."
        )
    else:
        st.success("✅ Vector store ditemukan.")
        question = st.text_input("Tanyakan sesuatu tentang SOP/kebijakan internal",
                                  placeholder="Contoh: berapa IPK minimum untuk beasiswa S2?")
        top_k = st.slider("Jumlah potongan dokumen yang diambil (top-k)", 1, 5, 3)

        if st.button("🔎 Tanya KnowledgeAgent", type="primary",
                      disabled=not config.has_groq_key()):
            if not question:
                st.error("Isi pertanyaan terlebih dahulu.")
            else:
                result, error = run_safely(
                    orch.ask_knowledge, question, top_k,
                    spinner_text="📖 Mencari & membaca dokumen SOP relevan..."
                )
                if error:
                    st.error(error)
                else:
                    if result["grounded"]:
                        st.success("Jawaban ditemukan (grounded pada dokumen SOP):")
                    else:
                        st.warning("Tidak ditemukan informasi relevan di dokumen SOP.")
                    st.write(result["answer"])
                    if result["sources"]:
                        st.caption(f"📄 Sumber: {', '.join(result['sources'])}")


    st.subheader("📊 Ringkasan Progres")
    profile = orch.load_profile()
    scholarships = orch.load_scholarships()
    eligibility = orch.load_eligibility_results()
    reminders = storage.load_json(config.REMINDERS_FILE, default=[])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Profil", "✅ Terisi" if profile else "❌ Kosong")
    c2.metric("Beasiswa Ditemukan", len(scholarships))
    c3.metric("Sudah Dianalisis", len(eligibility))
    c4.metric("Reminder Aktif", len(reminders))

    if eligibility:
        st.write("### 🏆 Top Rekomendasi")
        top = sorted(eligibility, key=lambda r: r.match_score, reverse=True)[:5]
        for r in top:
            st.progress(r.match_score / 100, text=f"{r.scholarship_name} — {r.match_score}/100")

# ---------------- TAB EVALUASI ----------------
with tab_eval:
    st.subheader("🧪 Laporan Evaluasi Sistem")
    st.caption(
        "Menampilkan hasil terakhir dari `evaluation/run_evaluation.py` -- "
        "script itu menjalankan agent SUNGGUHAN terhadap golden dataset & "
        "query uji, mengukur 5 metrik: Accuracy, Effectiveness, Efficiency, "
        "Explainability, Hallucination. Jalankan lewat terminal:"
    )
    st.code("python evaluation/run_evaluation.py", language="bash")

    report_path = "evaluation/report.md"
    if os.path.exists(report_path):
        with open(report_path, "r", encoding="utf-8") as f:
            report_content = f.read()
        st.markdown(report_content)
        st.download_button("⬇️ Download laporan (.md)", report_content,
                            file_name="evaluation_report.md")
    else:
        st.info("Belum ada laporan evaluasi. Jalankan perintah di atas dari "
                "terminal (butuh GROQ_API_KEY & TAVILY_API_KEY asli) untuk "
                "menghasilkan `evaluation/report.md`.")
