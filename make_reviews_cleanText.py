import json
import re

def clean_review_text(text):
    """
    Bereinigt den Review-Text für RoBERTa Training
    
    Args:
        text (str): Der ursprüngliche Review-Text
        
    Returns:
        str: Der bereinigte Text
    """
    if not text:
        return ""
    
    # URLs durch LINK ersetzen (verschiedene Muster abdecken)
    # Erkennt http://, https://, www. und einfache domain.com Muster
    url_pattern = r'https?://[^\s]+|www\.[^\s]+|[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s]*)?'
    text = re.sub(url_pattern, 'LINK', text)
    
    # Mehrfache Zeilenschaltungen entfernen (\n\n\n, \n\n, \n)
    text = re.sub(r'\n+', ' ', text)
    
    # Mehrfache Leerzeichen durch ein einzelnes ersetzen
    text = re.sub(r'\s+', ' ', text)
    
    # Führende und nachfolgende Leerzeichen entfernen
    text = text.strip()
    
    return text

def process_json_file(input_file, output_file):
    """
    Verarbeitet die JSON-Datei und bereinigt alle review_text Felder
    
    Args:
        input_file (str): Pfad zur Eingabe-JSON-Datei
        output_file (str): Pfad zur Ausgabe-JSON-Datei
    """
    try:
        # JSON-Datei einlesen
        with open(input_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Überprüfen ob reviews vorhanden sind
        if 'reviews' not in data:
            print("Keine 'reviews' im JSON gefunden!")
            return
        
        # Statistiken
        total_reviews = len(data['reviews'])
        processed_reviews = 0
        
        print(f"Verarbeite {total_reviews} Reviews...")
        
        # Jeden Review durchgehen und review_text bereinigen
        for review in data['reviews']:
            if 'review_text' in review:
                original_text = review['review_text']
                cleaned_text = clean_review_text(original_text)
                review['review_text'] = cleaned_text
                processed_reviews += 1
                
                # Fortschritt anzeigen (alle 10 Reviews)
                if processed_reviews % 10 == 0:
                    print(f"Verarbeitet: {processed_reviews}/{total_reviews}")
        
        # Bereinigte Daten speichern
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"\nVerarbeitung abgeschlossen!")
        print(f"- {processed_reviews} Reviews verarbeitet")
        print(f"- Bereinigte Datei gespeichert als: {output_file}")
        
    except FileNotFoundError:
        print(f"Datei '{input_file}' nicht gefunden!")
    except json.JSONDecodeError:
        print(f"Fehler beim Lesen der JSON-Datei '{input_file}'!")
    except Exception as e:
        print(f"Unerwarteter Fehler: {e}")

def preview_cleaning(input_file, num_samples=3):
    """
    Zeigt eine Vorschau der Bereinigung für die ersten paar Reviews
    
    Args:
        input_file (str): Pfad zur JSON-Datei
        num_samples (int): Anzahl der Beispiele zur Vorschau
    """
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if 'reviews' not in data:
            print("Keine 'reviews' im JSON gefunden!")
            return
        
        print("=== VORSCHAU DER BEREINIGUNG ===\n")
        
        for i, review in enumerate(data['reviews'][:num_samples]):
            if 'review_text' in review:
                original = review['review_text']
                cleaned = clean_review_text(original)
                
                print(f"--- Review {i+1} ---")
                print(f"Original ({len(original)} Zeichen):")
                print(f'"{original}"')
                print(f"\nBereinigt ({len(cleaned)} Zeichen):")
                print(f'"{cleaned}"')
                print("\n" + "="*50 + "\n")
        
    except Exception as e:
        print(f"Fehler bei der Vorschau: {e}")

if __name__ == "__main__":
    # Dateinamen definieren
    input_filename = "reviews.json"  # Name der Eingabedatei
    output_filename = "reviews_cleaned.json"  # Name der Ausgabedatei
    
    print("JSON Review Text Cleaner für RoBERTa")
    print("=" * 40)
    
    # Vorschau zeigen
    print("Zeige Vorschau der Bereinigung:")
    preview_cleaning(input_filename)
    
    # Benutzer fragen ob fortfahren
    user_input = input("Möchten Sie mit der Bereinigung fortfahren? (j/n): ").lower()
    
    if user_input in ['j', 'ja', 'y', 'yes']:
        # Bereinigung durchführen
        process_json_file(input_filename, output_filename)
    else:
        print("Bereinigung abgebrochen.")