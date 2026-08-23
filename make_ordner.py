import json
import os
import sys

# --- Konfiguration ---
# Pfad zur JSON-Datei, die die Reviews enthält.
JSON_FILE_PATH = 'PATH/First_Step_Reviews/reviews_cleaned.json'

# Pfad zum Basisverzeichnis, in dem die neuen Ordner erstellt werden sollen.
OUTPUT_BASE_DIR = 'PATH/Reviewer_paper'
# ---------------------

def erstelle_reviewer_ordner():
    """
    Liest eine JSON-Datei mit Reviews ein und erstellt für jeden Reviewer
    mit einer ORCID ID einen eigenen Ordner.
    """
    print("Skript gestartet...")

    # 1. Prüfen, ob die JSON-Datei existiert
    if not os.path.exists(JSON_FILE_PATH):
        print(f"FEHLER: Die Datei '{JSON_FILE_PATH}' wurde nicht gefunden.")
        sys.exit(1) # Beendet das Skript mit einem Fehlercode

    # 2. Haupt-Ausgabeordner erstellen, falls er nicht existiert
    # os.makedirs mit exist_ok=True ist nützlich, da es keinen Fehler wirft,
    # wenn der Ordner bereits vorhanden ist.
    try:
        os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)
        print(f"Haupt-Ausgabeordner '{OUTPUT_BASE_DIR}' ist bereit.")
    except OSError as e:
        print(f"FEHLER: Der Haupt-Ausgabeordner konnte nicht erstellt werden: {e}")
        sys.exit(1)

    # 3. JSON-Datei einlesen
    try:
        with open(JSON_FILE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError:
        print(f"FEHLER: Die Datei '{JSON_FILE_PATH}' ist keine gültige JSON-Datei.")
        sys.exit(1)
    except Exception as e:
        print(f"Ein unerwarteter Fehler beim Lesen der Datei ist aufgetreten: {e}")
        sys.exit(1)

    # 4. Über die Liste der Reviews iterieren
    reviews_list = data.get('reviews', [])
    if not reviews_list:
        print("WARNUNG: Keine Reviews im Schlüssel 'reviews' in der JSON-Datei gefunden.")
        return

    erstellte_ordner = set() # Ein Set, um doppelte Einträge zu vermeiden und die Anzahl zu zählen

    for review in reviews_list:
        reviewer_info = review.get('reviewer', {})

        # 5. Prüfen, ob eine ORCID ID vorhanden ist.
        # Im JSON wird `null` zu `None` in Python. Wir prüfen also, ob der Wert nicht `None` ist.
        # Die `get()` Methode ist sicher, falls der Schlüssel 'orcid' fehlt.
        orcid = reviewer_info.get('orcid')
        
        if orcid: # Diese Bedingung ist wahr für alles außer None, False, leere Strings, 0 etc.
            name = reviewer_info.get('name')
            if not name:
                print("WARNUNG: Reviewer mit ORCID, aber ohne Namen gefunden. Wird übersprungen.")
                continue

            # 6. Ordnerpfad erstellen und Ordner anlegen
            # os.path.join ist der beste Weg, um Pfade plattformunabhängig zu erstellen.
            reviewer_folder_path = os.path.join(OUTPUT_BASE_DIR, name)

            try:
                # 'exist_ok=True' verhindert einen Fehler, wenn der Ordner bereits existiert
                # (z.B. wenn derselbe Reviewer mehrere Reviews hat).
                os.makedirs(reviewer_folder_path, exist_ok=True)
                
                if name not in erstellte_ordner:
                    print(f"-> Ordner erstellt für: {name}")
                    erstellte_ordner.add(name)

            except OSError as e:
                # Fängt Fehler ab, die durch ungültige Zeichen im Namen entstehen könnten (z.B. / : *)
                print(f"FEHLER: Konnte Ordner für '{name}' nicht erstellen. Möglicherweise ungültige Zeichen im Namen. Fehler: {e}")

    print("\n--- Skript beendet ---")
    print(f"Insgesamt wurden Ordner für {len(erstellte_ordner)} eindeutige Reviewer mit ORCID erstellt.")


if __name__ == '__main__':
    erstelle_reviewer_ordner()