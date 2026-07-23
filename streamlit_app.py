"""
streamlit_app.py
=================================================================
Multi-Agent Scholarship Application Assistant -- Antarmuka Web
=================================================================
Versi demo: teks polos (tanpa ikon/emoji dekoratif), navigasi wizard
linear (Kembali/Lanjut) untuk 5 proses inti, alat pendukung (Basis
Pengetahuan, Ringkasan, Evaluasi) ditaruh terpisah di "Menu Lainnya".

Jalankan:
    streamlit run streamlit_app.py
"""
import os
import streamlit as st

import config
import storage
from orchestrator import MASOrchestrator
from models import UserProfile

st.set_page_config(page_title="Scholarship Application Assistant", layout="wide")

# ============================================================
# 0) CSS -- tampilan kartu, background gradient, warna aksen
#    (tidak menyentuh logic apapun, murni styling)
# ============================================================
st.markdown(
    """
    <style>
    :root {
        --mas-accent: #3b5bdb;
        --mas-accent-dark: #2f47ad;
        --mas-accent-tint: #eef1fc;
        --mas-text-muted: #8a8f98;
    }

    [data-testid="stAppViewContainer"] {
        background: linear-gradient(180deg, #eef1f8 0%, #ffffff 55%);
    }

    /* Kartu (wizard step & menu lainnya) */
    .st-key-wizard_card,
    .st-key-kb_card,
    .st-key-summary_card {
        background: #ffffff;
        border-radius: 12px;
        box-shadow: 0 2px 16px rgba(30, 41, 82, 0.08);
        padding: 2rem 2.25rem;
        border: 1px solid rgba(30, 41, 82, 0.06);
    }

    /* Form bawaan Streamlit punya border sendiri -- lebur ke dalam kartu */
    [data-testid="stForm"] {
        border: none;
        padding: 0;
    }

    /* Breadcrumb indikator langkah -- teks polos, tanpa ikon */
    .mas-breadcrumb {
        text-align: center;
        font-size: 0.95rem;
        letter-spacing: 0.01em;
        margin-bottom: 0.5rem;
    }
    .mas-step {
        padding: 0 0.15rem;
    }
    .mas-step-active {
        color: var(--mas-accent);
        font-weight: 700;
    }
    .mas-step-done {
        color: var(--mas-text-muted);
    }
    .mas-step-upcoming {
        color: var(--mas-text-muted);
        opacity: 0.6;
    }

    /* Tombol primary/secondary -- warna aksen konsisten */
    button[kind="primary"] {
        background-color: var(--mas-accent);
        border-color: var(--mas-accent);
        border-radius: 8px;
    }
    button[kind="primary"]:hover {
        background-color: var(--mas-accent-dark);
        border-color: var(--mas-accent-dark);
    }
    button[kind="secondary"] {
        border-radius: 8px;
        border-color: var(--mas-accent);
        color: var(--mas-accent);
    }
    button[kind="secondary"]:hover {
        border-color: var(--mas-accent-dark);
        color: var(--mas-accent-dark);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================
# 1) TIMPA CONFIG DARI st.secrets (kalau di-deploy ke Streamlit Cloud)
# ============================================================
try:
    if hasattr(st, "secrets") and len(st.secrets) > 0:
        config.load_from_streamlit_secrets(dict(st.secrets))
except Exception:
    pass

# ============================================================
# 2) TANGKAP REDIRECT DARI GOOGLE (?code=...) -- WEB OAUTH LOGIN
# ============================================================
if "google_creds" not in st.session_state:
    st.session_state.google_creds = None

_query_code = st.query_params.get("code")
if _query_code and st.session_state.google_creds is None:
    try:
        _temp_orch = st.session_state.get("orch") or MASOrchestrator(session_store=st.session_state)
        st.session_state.google_creds = _temp_orch.exchange_google_code(_query_code)
        st.query_params.clear()
        st.success("Login Google berhasil.", icon=None)
    except Exception as e:
        st.error(f"Login Google gagal: {e}", icon=None)
        st.query_params.clear()

# ============================================================
# STATE & SETUP
# ============================================================
if "orch" not in st.session_state:
    st.session_state.orch = MASOrchestrator(session_store=st.session_state)
orch: MASOrchestrator = st.session_state.orch

if "wizard_step" not in st.session_state:
    st.session_state.wizard_step = 1


def run_safely(fn, *args, spinner_text="Memproses...", **kwargs):
    try:
        with st.spinner(spinner_text):
            return fn(*args, **kwargs), None
    except RuntimeError as e:
        return None, str(e)
    except Exception as e:
        return None, f"Terjadi kesalahan: {e}"


# ============================================================
# HEADER
# ============================================================
st.title("Scholarship Application Assistant")
st.caption("Sistem multi-agent: pencarian, analisis kecocokan, dokumen, dan pengingat pendaftaran beasiswa.")

if not config.has_groq_key() or not config.has_tavily_key():
    st.warning("Isi Groq API dan Tavily API di sidebar untuk mengaktifkan seluruh fitur.", icon=None)

STEP_NAMES = ["Profil", "Cari Beasiswa", "Analisis Kecocokan", "Dokumen", "Reminder"]

section = st.radio(
    "Navigasi", ["Proses Pendaftaran", "Menu Lainnya"],
    horizontal=True, label_visibility="collapsed",
)
st.divider()

# ============================================================
# BAGIAN 1: PROSES PENDAFTARAN (WIZARD LINEAR)
# ============================================================
if section == "Proses Pendaftaran":
    step = st.session_state.wizard_step

    _crumbs = []
    for _i, _name in enumerate(STEP_NAMES, start=1):
        if _i == step:
            _css_cls = "mas-step-active"
        elif _i < step:
            _css_cls = "mas-step-done"
        else:
            _css_cls = "mas-step-upcoming"
        _crumbs.append(f'<span class="mas-step {_css_cls}">{_name}</span>')
    st.markdown(
        f'<div class="mas-breadcrumb">{"  &gt;  ".join(_crumbs)}</div>',
        unsafe_allow_html=True,
    )

    st.progress(step / len(STEP_NAMES))
    st.subheader(f"Langkah {step} dari {len(STEP_NAMES)}: {STEP_NAMES[step - 1]}")

    _wiz_left, wiz_mid, _wiz_right = st.columns([1, 3, 1])
    with wiz_mid:
        with st.container(key="wizard_card"):
            # -------- Langkah 1: Profil --------
            if step == 1:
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

                    submitted = st.form_submit_button("Simpan Profil", type="primary")
                    if submitted:
                        if not full_name or not field:
                            st.error("Nama lengkap dan bidang studi wajib diisi.", icon=None)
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
                            st.success("Profil tersimpan.", icon=None)

            # -------- Langkah 2: Cari Beasiswa --------
            elif step == 2:
                st.caption("Agent mencari beasiswa dari sumber resmi dan web search.")
                c1, c2, c3 = st.columns(3)
                with c1:
                    field_q = st.text_input("Bidang studi yang dicari", key="search_field")
                with c2:
                    level_q = st.selectbox("Jenjang", ["S1", "S2", "S3"], index=1, key="search_level")
                with c3:
                    countries_q = st.text_input("Preferensi negara (opsional)", key="search_countries")

                if st.button("Cari Beasiswa", type="primary",
                              disabled=not (config.has_groq_key() and config.has_tavily_key())):
                    if not field_q:
                        st.error("Isi bidang studi terlebih dahulu.", icon=None)
                    else:
                        countries_list = [c.strip() for c in countries_q.split(",") if c.strip()]
                        search_output, error = run_safely(
                            orch.run_search, field_q, level_q, countries_list,
                            spinner_text="Mencari beasiswa (target minimal 10 hasil)..."
                        )
                        if error:
                            st.error(error, icon=None)
                        else:
                            message, results = search_output
                            if message:
                                st.warning(message, icon=None)
                                st.info("Berikut alternatif beasiswa lain yang sedang dibuka.", icon=None)
                                st.success(f"Ditemukan {len(results)} beasiswa alternatif.", icon=None)
                            else:
                                st.success(f"Ditemukan {len(results)} beasiswa baru.", icon=None)

                all_scholarships = orch.load_scholarships()
                if all_scholarships:
                    st.write(f"Daftar Beasiswa Tersimpan ({len(all_scholarships)})")
                    st.dataframe(
                        [{
                            "Nama": s.name, "Negara": s.country, "Jenjang": s.degree_level,
                            "Deadline": s.deadline, "Provider": s.provider,
                            "Link": s.source_url, "Catatan": s.notes,
                        } for s in all_scholarships],
                        column_config={
                            "Link": st.column_config.LinkColumn("Link", display_text="Buka"),
                        },
                        use_container_width=True,
                    )
                else:
                    st.info("Belum ada data beasiswa. Gunakan form di atas untuk mencari.", icon=None)

            # -------- Langkah 3: Analisis Kecocokan --------
            elif step == 3:
                profile = orch.load_profile()
                scholarships = orch.load_scholarships()

                if not profile:
                    st.warning("Isi profil terlebih dahulu di Langkah 1.", icon=None)
                elif not scholarships:
                    st.warning("Cari beasiswa terlebih dahulu di Langkah 2.", icon=None)
                else:
                    st.caption(f"Menganalisis kecocokan profil {profile.full_name} terhadap {len(scholarships)} beasiswa.")
                    if st.button("Jalankan Analisis Kecocokan", type="primary", disabled=not config.has_groq_key()):
                        results, error = run_safely(
                            orch.run_eligibility, profile, scholarships,
                            spinner_text="Menganalisis kecocokan profil..."
                        )
                        if error:
                            st.error(error, icon=None)
                        else:
                            st.session_state["eligibility_results"] = results
                            st.success("Analisis selesai.", icon=None)

                    results = st.session_state.get("eligibility_results") or orch.load_eligibility_results()
                    if results:
                        st.write("Hasil Analisis (diurutkan dari paling cocok)")
                        for r in results:
                            with st.expander(f"{r.match_score}/100 - {r.scholarship_name}"):
                                colA, colB = st.columns(2)
                                with colA:
                                    st.markdown("Kriteria terpenuhi:")
                                    for m in r.matched_criteria:
                                        st.write(f"- {m}")
                                with colB:
                                    st.markdown("Kesenjangan:")
                                    for g in r.gaps:
                                        st.write(f"- {g}")
                                st.markdown(f"Rekomendasi: {r.recommendation}")
                                r_scholarship = orch.find_scholarship_by_id(r.scholarship_id)
                                if r_scholarship and r_scholarship.source_url:
                                    st.markdown(f"Link: {r_scholarship.source_url}")

            # -------- Langkah 4: Dokumen --------
            elif step == 4:
                st.caption("Agent membuat template dokumen (struktur + instruksi) -- isi tetap Anda tulis sendiri.")
                profile = orch.load_profile()
                scholarships = orch.load_scholarships()

                if not profile or not scholarships:
                    st.warning("Pastikan profil & daftar beasiswa sudah ada (Langkah 1 & 2).", icon=None)
                else:
                    options = {f"{s.name} ({s.id})": s for s in scholarships}
                    choice = st.selectbox("Pilih beasiswa", list(options.keys()))
                    if st.button("Buat Template Dokumen", type="primary", disabled=not config.has_groq_key()):
                        paths, error = run_safely(
                            orch.run_document_generation, profile, options[choice],
                            spinner_text="Menyusun struktur dokumen..."
                        )
                        if error:
                            st.error(error, icon=None)
                        else:
                            st.success("Template berhasil dibuat (belum diisi konten pribadi).", icon=None)
                            cols = st.columns(len(paths))
                            for col, (label, path) in zip(cols, paths.items()):
                                with col:
                                    with open(path, "rb") as f:
                                        st.download_button(
                                            label=label, data=f.read(), file_name=os.path.basename(path),
                                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                        )

            # -------- Langkah 5: Reminder --------
            elif step == 5:
                scholarships = orch.load_scholarships()
                if not scholarships:
                    st.warning("Belum ada data beasiswa.", icon=None)
                else:
                    options = {f"{s.name} ({s.id}) - deadline {s.deadline}": s for s in scholarships}
                    choice = st.selectbox("Pilih beasiswa", list(options.keys()), key="reminder_choice")
                    sch = options[choice]

                    st.markdown("Kalender (file .ics)")
                    if sch.deadline == "unknown":
                        st.warning("Deadline beasiswa ini belum diketahui.", icon=None)
                    else:
                        ics_content, ics_error = run_safely(orch.generate_ics, sch, spinner_text="Menyiapkan file kalender...")
                        if ics_error:
                            st.error(ics_error, icon=None)
                        else:
                            safe_name = "".join(c if c.isalnum() else "_" for c in sch.name)[:40]
                            st.download_button("Download event kalender (.ics)", ics_content,
                                                file_name=f"reminder_{safe_name}.ics", mime="text/calendar")

                    st.divider()
                    st.markdown("Email Reminder")
                    email = st.text_input("Email tujuan reminder")

                    google_ready = (st.session_state.google_creds is not None) or config.has_google_login()
                    email_ready = config.has_smtp() or google_ready
                    if not email_ready:
                        st.caption("Isi SMTP di sidebar untuk mengaktifkan.")
                    elif google_ready:
                        st.caption("Siap kirim lewat Gmail API.")
                    else:
                        st.caption("Siap kirim lewat SMTP.")

                    if st.button("Kirim Email Reminder", type="primary", disabled=not email_ready):
                        if not email:
                            st.error("Isi email tujuan terlebih dahulu.", icon=None)
                        else:
                            result, error = run_safely(
                                orch.run_reminders, sch, email, use_calendar=False, use_email=True,
                                google_creds=st.session_state.google_creds,
                                spinner_text="Mengirim email..."
                            )
                            if error:
                                st.error(error, icon=None)
                            else:
                                st.success("Email reminder terkirim.", icon=None)

                    with st.expander("Opsi lanjutan: Google Calendar API"):
                        use_cal_api = st.checkbox("Buat event lewat Google Calendar API",
                                                   value=False, disabled=not google_ready)
                        if not google_ready:
                            st.caption("Login Google di sidebar dulu.")
                        if use_cal_api and st.button("Buat Event via Calendar API"):
                            result, error = run_safely(
                                orch.run_reminders, sch, "", use_calendar=True, use_email=False,
                                google_creds=st.session_state.google_creds,
                                spinner_text="Membuat event Google Calendar..."
                            )
                            if error:
                                st.error(error, icon=None)
                            else:
                                st.success("Event Calendar dibuat.", icon=None)

        # -------- Navigasi Kembali / Lanjut --------
        st.divider()
        col_back, col_next = st.columns(2)
        with col_back:
            if step > 1:
                if st.button("Kembali", use_container_width=True):
                    st.session_state.wizard_step -= 1
                    st.rerun()
        with col_next:
            if step < len(STEP_NAMES):
                if st.button("Lanjut", type="primary", use_container_width=True):
                    st.session_state.wizard_step += 1
                    st.rerun()
            else:
                st.caption("Ini langkah terakhir dari proses pendaftaran.")

# ============================================================
# BAGIAN 2: MENU LAINNYA
# ============================================================
else:
    col_kb, col_summary = st.columns(2)

    with col_kb:
        with st.container(key="kb_card"):
            st.subheader("Knowledge Management Agent")
            st.caption("Menjawab pertanyaan SOP/kebijakan internal berbasis dokumen yang di-embed ke vector DB.")

            vector_store_exists = os.path.isdir("vector_store")
            if not vector_store_exists:
                st.warning(
                    "Vector store belum ada. Jalankan colab_notebooks/01_build_embeddings_ragdb.ipynb "
                    "di Google Colab, lalu extract hasilnya ke folder vector_store/.",
                    icon=None,
                )
            else:
                question = st.text_input("Tanyakan sesuatu tentang SOP/kebijakan internal")
                top_k = 3

                if st.button("Tanya", type="primary", disabled=not config.has_groq_key()):
                    if not question:
                        st.error("Isi pertanyaan terlebih dahulu.", icon=None)
                    else:
                        result, error = run_safely(
                            orch.ask_knowledge, question, top_k,
                            spinner_text="Mencari & membaca dokumen SOP relevan..."
                        )
                        if error:
                            st.error(error, icon=None)
                        else:
                            if result["grounded"]:
                                st.success("Jawaban ditemukan.", icon=None)
                            else:
                                st.warning("Tidak ditemukan informasi relevan di dokumen SOP.", icon=None)
                            st.write(result["answer"])
                            if result["sources"]:
                                st.caption(f"Sumber: {', '.join(result['sources'])}")

    with col_summary:
        with st.container(key="summary_card"):
            st.subheader("Ringkasan Progres")
            profile = orch.load_profile()
            scholarships = orch.load_scholarships()
            eligibility = orch.load_eligibility_results()
            reminders = storage.load_json(config.REMINDERS_FILE, default=[])

            c1, c2 = st.columns(2)
            c1.metric("Profil", "Terisi" if profile else "Kosong")
            c2.metric("Beasiswa Ditemukan", len(scholarships))
            c3, c4 = st.columns(2)
            c3.metric("Sudah Dianalisis", len(eligibility))
            c4.metric("Reminder Aktif", len(reminders))

            if eligibility:
                st.write("Top Rekomendasi")
                top = sorted(eligibility, key=lambda r: r.match_score, reverse=True)[:5]
                for r in top:
                    st.progress(r.match_score / 100, text=f"{r.scholarship_name} - {r.match_score}/100")
