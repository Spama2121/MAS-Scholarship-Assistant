"""
main.py
Command-Line Interface untuk Multi-Agent Scholarship Application Assistant.

Jalankan: python main.py
"""
from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt, FloatPrompt, IntPrompt, Confirm

from orchestrator import MASOrchestrator
from models import UserProfile

console = Console()


def print_header():
    console.print("\n[bold cyan]=== Multi-Agent Scholarship Application Assistant (MAS) ===[/bold cyan]")
    console.print("Agents aktif: [green]SearchAgent, EligibilityAgent, DocumentAgent, ReminderAgent[/green]\n")


def menu():
    console.print("""
[bold]Pilih aksi:[/bold]
  1. Isi / perbarui profil pengguna
  2. Cari beasiswa (Scholarship Search Agent)
  3. Analisis kecocokan profil (Eligibility Analysis Agent)
  4. Buat template dokumen (Document Preparation Agent)
  5. Atur reminder deadline (Reminder & Notification Agent)
  6. Lihat daftar beasiswa tersimpan
  7. Login Google (Calendar + Email, sekali login untuk keduanya)
  0. Keluar
""")
    return Prompt.ask("Masukkan pilihan", choices=["0", "1", "2", "3", "4", "5", "6", "7"])


def input_profile() -> UserProfile:
    console.print("\n[bold]-- Isi Profil Pengguna --[/bold]")
    full_name = Prompt.ask("Nama lengkap")
    nationality = Prompt.ask("Kewarganegaraan", default="Indonesia")
    current_level = Prompt.ask("Pendidikan saat ini (SMA/S1/S2)", default="S1")
    target_level = Prompt.ask("Target jenjang beasiswa (S1/S2/S3)", default="S2")
    field = Prompt.ask("Bidang studi")
    gpa = FloatPrompt.ask("IPK", default=3.5)
    gpa_scale = FloatPrompt.ask("Skala IPK", default=4.0)
    lang_certs = Prompt.ask("Sertifikat bahasa (pisahkan koma)", default="")
    work_exp = FloatPrompt.ask("Pengalaman kerja (tahun)", default=0)
    publications = IntPrompt.ask("Jumlah publikasi ilmiah", default=0)
    countries = Prompt.ask("Preferensi negara (pisahkan koma)", default="")
    funding = Prompt.ask("Preferensi pendanaan (fully_funded/partial)", default="fully_funded")
    notes = Prompt.ask("Catatan tambahan", default="")

    profile = UserProfile(
        full_name=full_name,
        nationality=nationality,
        current_education_level=current_level,
        target_degree_level=target_level,
        field_of_study=field,
        gpa=gpa,
        gpa_scale=gpa_scale,
        language_certificates=[c.strip() for c in lang_certs.split(",") if c.strip()],
        work_experience_years=work_exp,
        publications=publications,
        preferred_countries=[c.strip() for c in countries.split(",") if c.strip()],
        preferred_funding_type=funding,
        notes=notes,
    )
    return profile


def show_scholarships_table(scholarships):
    table = Table(title="Daftar Beasiswa")
    table.add_column("ID")
    table.add_column("Nama")
    table.add_column("Negara")
    table.add_column("Jenjang")
    table.add_column("Deadline")
    for s in scholarships:
        table.add_row(s.id, s.name, s.country, s.degree_level, s.deadline)
    console.print(table)


def show_eligibility_table(results):
    table = Table(title="Hasil Analisis Kecocokan")
    table.add_column("Skor")
    table.add_column("Beasiswa")
    table.add_column("Rekomendasi")
    for r in results:
        table.add_row(str(r.match_score), r.scholarship_name, r.recommendation[:80])
    console.print(table)


def main():
    print_header()
    orch = MASOrchestrator()

    while True:
        choice = menu()

        if choice == "0":
            console.print("Sampai jumpa!")
            break

        elif choice == "1":
            profile = input_profile()
            orch.save_profile(profile)
            console.print("[green]Profil tersimpan.[/green]")

        elif choice == "2":
            field = Prompt.ask("Bidang studi yang dicari")
            level = Prompt.ask("Jenjang (S1/S2/S3)", default="S2")
            countries = Prompt.ask("Preferensi negara (pisahkan koma, kosongkan jika bebas)", default="")
            countries_list = [c.strip() for c in countries.split(",") if c.strip()]
            message, results = orch.run_search(field, level, countries_list)
            if message:
                console.print(f"[yellow]⚠️ {message}[/yellow]")
                console.print("[cyan]Berikut alternatif beasiswa lain yang sedang dibuka:[/cyan]")
            show_scholarships_table(results)

        elif choice == "3":
            profile = orch.load_profile()
            if not profile:
                console.print("[red]Profil belum diisi. Pilih menu 1 dulu.[/red]")
                continue
            scholarships = orch.load_scholarships()
            if not scholarships:
                console.print("[red]Belum ada data beasiswa. Pilih menu 2 dulu.[/red]")
                continue
            results = orch.run_eligibility(profile, scholarships)
            show_eligibility_table(results)

        elif choice == "4":
            profile = orch.load_profile()
            scholarships = orch.load_scholarships()
            if not profile or not scholarships:
                console.print("[red]Pastikan profil & daftar beasiswa sudah ada.[/red]")
                continue
            show_scholarships_table(scholarships)
            sid = Prompt.ask("Masukkan ID beasiswa untuk dibuatkan dokumen")
            sch = orch.find_scholarship_by_id(sid)
            if not sch:
                console.print("[red]ID tidak ditemukan.[/red]")
                continue
            paths = orch.run_document_generation(profile, sch)
            console.print("[green]Dokumen berhasil dibuat:[/green]")
            for k, v in paths.items():
                console.print(f"  - {k}: {v}")

        elif choice == "5":
            scholarships = orch.load_scholarships()
            if not scholarships:
                console.print("[red]Belum ada data beasiswa.[/red]")
                continue
            show_scholarships_table(scholarships)
            sid = Prompt.ask("Masukkan ID beasiswa untuk diatur remindernya")
            sch = orch.find_scholarship_by_id(sid)
            if not sch:
                console.print("[red]ID tidak ditemukan.[/red]")
                continue
            email = Prompt.ask("Email tujuan reminder")
            use_cal = Confirm.ask("Buat event Google Calendar?", default=True)
            use_email = Confirm.ask("Kirim email reminder sekarang?", default=True)
            result = orch.run_reminders(sch, email, use_cal, use_email)
            console.print(f"[green]Hasil:[/green] {result}")

        elif choice == "6":
            scholarships = orch.load_scholarships()
            show_scholarships_table(scholarships)

        elif choice == "7":
            try:
                console.print("[cyan]Membuka browser untuk login Google...[/cyan]")
                orch.google_login()
                console.print("[green]✅ Login berhasil. Token tersimpan, tidak perlu login ulang.[/green]")
            except Exception as e:
                console.print(f"[red]Login gagal: {e}[/red]")


if __name__ == "__main__":
    main()
