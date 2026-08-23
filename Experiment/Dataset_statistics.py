import pandas as pd
import os

# --- Konfiguration ---
CSV_FILE = "authorship_dataset_cleaned.csv"
REQUIRED_COLUMNS = ["author_name", "published_papers", "review"]

# --- Hilfsfunktion zum Zählen von Wörtern ---
def count_words(text):
    """
    Zählt die Wörter in einem gegebenen Text.
    Behandelt fehlende Werte (NaN) sicher, indem es sie als leeren Text zählt.
    """
    # Sicherstellen, dass der Input ein String ist und NaN-Werte als leer behandelt werden
    if not isinstance(text, str):
        return 0
    # Einfache Methode: am Leerzeichen aufteilen und die Anzahl der Elemente zählen
    return len(text.split())

# --- Hauptlogik ---
def analyze_author_texts(file_path):
    """
    Liest die CSV-Datei, berechnet Wortanzahlen und gibt sortierte Statistiken aus.
    """
    # 1. Überprüfen, ob die Datei existiert
    if not os.path.exists(file_path):
        print(f"Fehler: Die Datei '{file_path}' wurde im aktuellen Verzeichnis nicht gefunden.")
        return

    print(f"Lese Daten aus '{file_path}'...")
    try:
        df = pd.read_csv(file_path)
    except Exception as e:
        print(f"Fehler beim Einlesen der CSV-Datei: {e}")
        return

    # 2. Überprüfen, ob alle notwendigen Spalten vorhanden sind
    if not all(col in df.columns for col in REQUIRED_COLUMNS):
        print(f"Fehler: Die CSV-Datei muss die folgenden Spalten enthalten: {REQUIRED_COLUMNS}")
        return

    print("Berechne Wortanzahlen für Reviews und Paper...")
    
    # 3. Wortanzahl für jede Zeile berechnen und in neuen Spalten speichern
    df['review_word_count'] = df['review'].apply(count_words)
    df['papers_word_count'] = df['published_papers'].apply(count_words)
    
    # 4. separate DataFrames für die Statistiken erstellen
    review_stats = df[['author_name', 'review_word_count']].copy()
    papers_stats = df[['author_name', 'papers_word_count']].copy()

    # 5. Statistiken absteigend sortieren
    review_stats_sorted = review_stats.sort_values(by='review_word_count', ascending=False)
    papers_stats_sorted = papers_stats.sort_values(by='papers_word_count', ascending=False)
    
    # Index zurücksetzen, um eine saubere Rangliste zu erhalten (beginnend bei 1)
    review_stats_sorted.reset_index(drop=True, inplace=True)
    review_stats_sorted.index += 1
    papers_stats_sorted.reset_index(drop=True, inplace=True)
    papers_stats_sorted.index += 1

    # 6. Ergebnisse ausgeben
    print("\n" + "="*60)
    print("      Statistik 1: Länge der Reviews (in Wörtern)")
    print("="*60)
    print("Rangliste der Autoren nach der Wortanzahl ihrer Reviews (absteigend):\n")
    # .to_string() stellt sicher, dass die gesamte Liste ohne Kürzung ausgegeben wird
    print(review_stats_sorted.to_string())

    print("\n\n" + "="*60)
    print("   Statistik 2: Länge der Paper-Korpora (in Wörtern)")
    print("="*60)
    print("Rangliste der Autoren nach der Wortanzahl ihrer gesammelten Paper (absteigend):\n")
    print(papers_stats_sorted.to_string())
    print("\n" + "="*60)
    print("Analyse abgeschlossen.")


# --- Skript ausführen ---
if __name__ == "__main__":
    analyze_author_texts(CSV_FILE)