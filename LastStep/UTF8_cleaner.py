#!/usr/bin/env python3
"""
CSV UTF-8 Cleaner Script

Liest die authorship_dataset.csv ein und ersetzt alle nicht-UTF-8 kompatiblen 
Zeichen durch Leerzeichen, um Probleme bei der RoBERTa-Analyse zu vermeiden.
"""

import pandas as pd
import unicodedata
import sys
import os

def clean_text_for_roberta(text):
    """
    Bereinigt Text von Zeichen, die bei RoBERTa-Tokenisierung Probleme verursachen können.
    
    Args:
        text: Zu bereinigender Text (kann auch None/NaN sein)
        
    Returns:
        Bereinigter Text mit nur sicheren UTF-8 Zeichen
    """
    if pd.isna(text) or text is None:
        return text
    
    if not isinstance(text, str):
        text = str(text)
    
    # 1. Encode/Decode für grundlegende UTF-8 Bereinigung
    try:
        text = text.encode('utf-8', errors='replace').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    
    # 2. Unicode-Normalisierung
    try:
        text = unicodedata.normalize('NFKC', text)
    except:
        pass
    
    # 3. Ersetze problematische Zeichen durch Leerzeichen
    problematic_chars = [
        '\u0000',  # Null byte
        '\u200b',  # Zero-width space
        '\u200c',  # Zero-width non-joiner
        '\u200d',  # Zero-width joiner
        '\u2028',  # Line separator
        '\u2029',  # Paragraph separator
        '\ufffd',  # Replacement character
        '\ufeff',  # Byte order mark
    ]
    
    for char in problematic_chars:
        text = text.replace(char, ' ')
    
    # 4. Entferne andere Kontrollzeichen (außer wichtigen Whitespace-Zeichen)
    cleaned_chars = []
    for char in text:
        # Behalte normale Zeichen und wichtige Whitespace-Zeichen
        if (ord(char) >= 32 or char in '\t\n\r') and char != '\x7f':
            cleaned_chars.append(char)
        else:
            cleaned_chars.append(' ')  # Ersetze durch Leerzeichen
    
    text = ''.join(cleaned_chars)
    
    # 5. Bereinige mehrfache Leerzeichen zu einzelnen
    import re
    text = re.sub(r'\s+', ' ', text)
    
    return text.strip()

def clean_csv_file(input_file, output_file=None):
    """
    Bereinigt alle Textfelder in der CSV-Datei von problematischen Zeichen.
    
    Args:
        input_file: Pfad zur Eingabe-CSV-Datei
        output_file: Pfad zur Ausgabe-CSV-Datei (optional, default: input_file mit _cleaned suffix)
    """
    print(f"Lade CSV-Datei: {input_file}")
    
    try:
        # CSV einlesen mit verschiedenen Encoding-Versuchen
        encodings = ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']
        df = None
        
        for encoding in encodings:
            try:
                df = pd.read_csv(input_file, encoding=encoding)
                print(f"CSV erfolgreich geladen mit Encoding: {encoding}")
                break
            except UnicodeDecodeError:
                continue
        
        if df is None:
            raise Exception("Konnte CSV-Datei mit keinem der Standard-Encodings laden")
        
        print(f"CSV-Datei geladen: {df.shape[0]} Zeilen, {df.shape[1]} Spalten")
        
        # Alle Spalten bereinigen
        cleaned_count = 0
        total_cells = 0
        
        for column in df.columns:
            print(f"Bereinige Spalte: {column}")
            for idx in df.index:
                total_cells += 1
                original_value = df.at[idx, column]
                
                if pd.notna(original_value) and isinstance(original_value, str):
                    cleaned_value = clean_text_for_roberta(original_value)
                    if cleaned_value != original_value:
                        cleaned_count += 1
                    df.at[idx, column] = cleaned_value
        
        print(f"Bereinigung abgeschlossen: {cleaned_count} von {total_cells} Zellen wurden bereinigt")
        
        # Ausgabedatei bestimmen
        if output_file is None:
            base, ext = os.path.splitext(input_file)
            output_file = f"{base}_cleaned{ext}"
        
        # Bereinigte CSV speichern
        print(f"Speichere bereinigte CSV: {output_file}")
        df.to_csv(output_file, index=False, encoding='utf-8')
        print("Bereinigung erfolgreich abgeschlossen!")
        
        return output_file
        
    except FileNotFoundError:
        print(f"Fehler: Datei '{input_file}' nicht gefunden!")
        return None
    except Exception as e:
        print(f"Fehler beim Verarbeiten der Datei: {e}")
        return None

def main():
    """Hauptfunktion des Scripts"""
    input_file = "authorship_dataset.csv"
    
    # Überprüfe ob Datei existiert
    if not os.path.exists(input_file):
        print(f"Fehler: Datei '{input_file}' nicht im aktuellen Verzeichnis gefunden!")
        print(f"Aktuelles Verzeichnis: {os.getcwd()}")
        print("Verfügbare CSV-Dateien:")
        csv_files = [f for f in os.listdir('.') if f.endswith('.csv')]
        if csv_files:
            for csv_file in csv_files:
                print(f"  - {csv_file}")
        else:
            print("  Keine CSV-Dateien gefunden")
        return
    
    # CSV bereinigen
    output_file = clean_csv_file(input_file)
    
    if output_file:
        print(f"\nErfolgreich! Bereinigte Datei gespeichert als: {output_file}")
        print("Die bereinigte Datei kann jetzt sicher mit RoBERTa verwendet werden.")
    else:
        print("\nBereinigung fehlgeschlagen!")

if __name__ == "__main__":
    main()