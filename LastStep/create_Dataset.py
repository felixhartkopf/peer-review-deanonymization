import os
import json
import pandas as pd

# --- KONFIGURATION ---
REVIEWS_FILE = "reviews_cleaned.json"
PAPERS_DIR = "json_outputs_cleaned"
OUTPUT_CSV_FILE = "authorship_dataset.csv"
OUTPUT_MAPPING_FILE = "author_to_id_mapping.json" 

# --- ZIEL-AUTORENLISTE ---
# Namen der Reviewer, für die Paper gesammelt wurden. Muss nach der Auswahl der
# Reviewer befüllt werden; die Schreibweise muss exakt der in REVIEWS_FILE
# entsprechen, da darüber der Review dem Autor zugeordnet wird.
TARGET_AUTHORS = {
    # "Vorname Nachname",
}

def create_combined_csv_dataset():
    """
    Kombiniert die Daten aus den wissenschaftlichen Papern und den Reviews
    für eine spezifische Autorenliste und speichert das Ergebnis als CSV-Datei
    mit numerischen Labels.
    """
    # Schritt 1: Überprüfen, ob die Eingabedateien und -ordner existieren
    if not os.path.exists(REVIEWS_FILE):
        print(f"Fehler: Die Review-Datei '{REVIEWS_FILE}' wurde nicht gefunden.")
        return
    if not os.path.exists(PAPERS_DIR):
        print(f"Fehler: Der Ordner mit den Paper-Texten '{PAPERS_DIR}' wurde nicht gefunden.")
        return

    sorted_authors = sorted(list(TARGET_AUTHORS))
    author_to_id = {name: i for i, name in enumerate(sorted_authors)}

    # Schritt 2: Die Review-Datei laden
    print(f"Lade Reviews aus '{REVIEWS_FILE}'...")
    with open(REVIEWS_FILE, 'r', encoding='utf-8') as f:
        reviews_data = json.load(f)

    # Schritt 3: Daten für jeden Ziel-Autor sammeln
    final_data_list = []
    
    print(f"Verarbeite die Ziel-Autorenliste ({len(TARGET_AUTHORS)} Autoren)...")
    # Wir iterieren über die sortierte Liste, um sicherzustellen, dass die Reihenfolge konsistent ist
    for author_name in sorted_authors:
        # Finde den passenden Review für den aktuellen Autor
        author_review = None
        for review in reviews_data.get("reviews", []):
            if review.get("reviewer", {}).get("name") == author_name:
                author_review = review
                break
        
        author_papers_path = os.path.join(PAPERS_DIR, f"{author_name}.json")
        
        if author_review and os.path.exists(author_papers_path):
            print(f"  -> Verarbeite: {author_name}")
            
            with open(author_papers_path, 'r', encoding='utf-8') as f:
                papers = json.load(f)
            
            all_papers_text = " ".join([paper.get('cleaned_text', '') for paper in papers])
            review_text = author_review.get("review_text", "")
            expertise = author_review.get("reviewer_expertise", "")
            
            combined_review_text = f"{review_text} {expertise}" if expertise and expertise.strip() else review_text

            author_record = {
                "author_name": author_name,
                "published_papers": all_papers_text,
                "review": combined_review_text,
                "label": author_to_id[author_name]
            }
            final_data_list.append(author_record)
        else:
            if not author_review:
                print(f"  - Warnung: Kein Review für '{author_name}' gefunden.")
            if not os.path.exists(author_papers_path):
                print(f"  - Warnung: Keine Paper-JSON-Datei für '{author_name}' gefunden.")

    # Schritt 4: Die gesammelten Daten in einen Pandas DataFrame umwandeln
    if not final_data_list:
        print("\nKeine passenden Daten gefunden. Es werden keine Dateien erstellt.")
        return
        
    df = pd.DataFrame(final_data_list)
    
    # Schritt 5: Den DataFrame als CSV-Datei speichern
    df.to_csv(OUTPUT_CSV_FILE, index=False, encoding='utf-8')
    print(f"\nDas kombinierte Dataset wurde erfolgreich in '{OUTPUT_CSV_FILE}' gespeichert.")
    print(f"Die Datei enthält {len(df)} Zeilen (Autoren).")

    # Schritt 6: Das Author-ID-Mapping speichern
    with open(OUTPUT_MAPPING_FILE, 'w', encoding='utf-8') as f:
        json.dump(author_to_id, f, indent=2, ensure_ascii=False)
    print(f"Das Mapping von Autor zu ID wurde in '{OUTPUT_MAPPING_FILE}' gespeichert. Diese Datei ist wichtig für das Training!")

if __name__ == "__main__":
    create_combined_csv_dataset()