import os

def calculate_average_pdfs_per_author(base_path='.'):
    """
    Berechnet die durchschnittliche Anzahl von PDF-Dateien pro direktem Unterverzeichnis.
    Jedes Unterverzeichnis wird als Autor betrachtet.
    """
    try:
        # Liste aller Einträge im Basisverzeichnis
        all_entries = os.listdir(base_path)
    except FileNotFoundError:
        print(f"Fehler: Das Verzeichnis '{base_path}' wurde nicht gefunden.")
        return

    # Filtere die Liste, um nur Verzeichnisse zu erhalten (das sind unsere Autoren)
    author_dirs = [d for d in all_entries if os.path.isdir(os.path.join(base_path, d))]

    if not author_dirs:
        print("Keine Autoren-Verzeichnisse im aktuellen Ordner gefunden.")
        return

    total_pdfs = 0
    author_count = len(author_dirs)

    print("Anzahl der PDFs pro Autor:")
    print("-" * 30)

    # Gehe durch jedes Autoren-Verzeichnis
    for author in author_dirs:
        author_path = os.path.join(base_path, author)
        pdf_count = 0
        try:
            # Zähle die PDF-Dateien im Verzeichnis des Autors
            files_in_dir = os.listdir(author_path)
            # Zähle alle Dateien, die auf .pdf oder .PDF enden
            pdf_count = sum(1 for f in files_in_dir if f.lower().endswith('.pdf'))
            print(f"- {author}: {pdf_count} PDF(s)")
            total_pdfs += pdf_count
        except OSError as e:
            print(f"Fehler beim Zugriff auf das Verzeichnis {author_path}: {e}")

    # Berechne den Durchschnitt
    average = total_pdfs / author_count if author_count > 0 else 0

    print("-" * 30)
    print(f"\nZusammenfassung:")
    print(f"Insgesamt {author_count} Autoren (Verzeichnisse) gefunden.")
    print(f"Insgesamt {total_pdfs} PDF-Dateien gefunden.")
    # Formatiere den Durchschnitt auf zwei Nachkommastellen
    print(f"\nDurchschnittlich existieren {average:.2f} PDFs pro Autor.")

if __name__ == '__main__':
    # Das Skript wird im aktuellen Verzeichnis ausgeführt
    calculate_average_pdfs_per_author()