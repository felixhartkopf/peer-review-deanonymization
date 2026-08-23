import os
import json
import fitz  # PyMuPDF
import re
from typing import List, Tuple, Optional

INPUT_DIR = "hauptordner"
OUTPUT_DIR = "json_outputs_cleaned"
CITATION_PLACEHOLDER = "[SOURCE]"

# --- SCHLÜSSELWÖRTER UND MUSTER ---

REFERENCE_SECTION_KEYWORDS = [
    # Englisch
    "R E F E R E N C E S", "references", "bibliography", "works cited", "citations", "literature cited",
    "reference list", "sources", "further reading", "bibliography and references",
    "list of references", "cited references", "bibliographic references"
]

# 2. Weitere Abschnitte die das Ende des Hauptinhalts markieren
END_SECTION_KEYWORDS = [
    "appendix", "A P P E N D I X", "appendices", "appendix A", "appendix B",
    "appendices", "supplementary material", "conflicts of interest",
    "ethics statement", "data availability", "code availability"
]

JUST_CUT_KEYWORDS = [
    "Declaration of competing interest", "Supplementary Materials:", 
    "Author Contributions:", "Funding:", "Conflict of Interest Statement", "author contributions:", "Author disclosures:", "Declaration of interest:", 
    "DECLARATION OF COMPETING INTERESTS", "ADDITIONAL INFORMATION AND DECLARATIONS", "CRediT authorship contribution statement", "Declaration of Conflicting Interests"
]

# 3. Muster für Referenz-Formatierung
REFERENCE_PATTERNS = [
    r'^\s*\[\s*\d+\s*\]',  # [1], [2], etc.
    r'^\s*\d+\.\s+[A-Z]',  # 1. Author Name...
    r'^\s*\(\s*\d+\s*\)',  # (1), (2), etc.
    r'^\s*\d+\s+[A-Z][a-z]+,',  # 1 Author, A.
    r'^\s*[A-Z][a-z]+,\s*[A-Z]\..*\(\d{4}\)',  # Author, A. (2020)
    r'^\s*[A-Z][a-z]+\s+et\s+al\..*\(\d{4}\)',  # Author et al. (2020)
    r'^\s*[A-Z][a-z]+,.*\b(19|20)\d{2}\b',  # Author, ... 2020
]

# 4. Phrasen
BOILERPLATE_PHRASES = [
    "permission to make digital or hard copies", "acm isbn", "doi:",
    "conference proceedings", "published by", "copyright", "issn",
    "ieee", "acm", "springer", "elsevier", "wiley", "all rights reserved",
    "this work is licensed", "creative commons", "preprint", "arxiv",
    "manuscript received", "accepted for publication"
]

# 5. Content Quality Filtering Patterns
TABLE_PATTERNS = [
    r'^\s*\|\s*.*\s*\|\s*$',  # Table rows with pipes
    r'^\s*[A-Za-z0-9\s]+\s+\d+(\.\d+)?\s+\d+(\.\d+)?\s*$',  # Data rows with numbers
    r'^\s*\d+(\.\d+)?\s+\d+(\.\d+)?\s+\d+(\.\d+)?\s*$',  # Pure numeric data
    r'^\s*[+-]?\s*\d+(\.\d+)?\s*[±]\s*\d+(\.\d+)?\s*$',  # Statistical data (mean ± std)
    r'^\s*\w+\s+\d+\s+\d+\s+\d+\s*',  # Table data pattern
]

CAPTION_PATTERNS = [
    r'^\s*(Figure|Fig|Table|Tab|Abbildung|Abb|Tabelle|Tab\.)\s*\d+',
    r'^\s*(Figure|Fig|Table|Tab|Abbildung|Abb|Tabelle|Tab\.)\s*[A-Z]',
    r'^\s*\d+\.\s*(Figure|Fig|Table|Tab|Abbildung|Abb|Tabelle|Tab\.)',
]

MATH_FORMULA_PATTERNS = [
    r'^\s*[A-Za-z]\s*=\s*.*$',  # Simple equations like x = ...
    r'^\s*\w+\s*[=<>≤≥]\s*\w+.*$',  # Mathematical relations
    r'^\s*∑|∫|∏|∆|∇|∂',  # Mathematical symbols
    r'^\s*[a-z]\s*[₀₁₂₃₄₅₆₇₈₉]+\s*[=<>]',  # Subscripted variables
    r'^\s*\([a-z]\)\s*$',  # Single variable definitions
]

AUTHOR_INFO_PATTERNS = [
    r'^\s*Department\s+of\s+',
    r'^\s*University\s+of\s+',
    r'^\s*Institute\s+(of|for)\s+',
    r'^\s*[A-Z][a-z]+\s+University\s*$',
    r'^\s*\w+@\w+\.\w+\s*$',  # Email addresses
]

CONFERENCE_METADATA_PATTERNS = [
    r'^\s*(Proceedings|Conference|Workshop|Symposium)\s+',
    r'^\s*\d{4}\s+(IEEE|ACM|Springer)',
    r'^\s*pp\.\s*\d+-\d+',  # Page numbers
    r'^\s*Vol\.\s*\d+',  # Volume numbers
    r'^\s*Issue\s*\d+',
    r'^\s*ISSN\s*\d{4}-\d{4}',
    r'^\s*ISBN\s*\d{3}-\d{10}',
]

# 6. CCS Concepts and Keywords Patterns
CCS_KEYWORDS_PATTERNS = [
    r'^\s*CCS\s+Concepts?\s*:',  # CCS Concepts:
    r'^\s*Keywords?\s*:',  # Keywords:
    r'^\s*•\s+[A-Z][a-z]+.*→',  # • Computing methodologies →
    r'^\s*•\s+[A-Z][a-z]+.*\w+\s*;',  # • Security and privacy →Software security engineering.
    r'^\s*ACM\s+Reference\s+Format\s*:',  # ACM Reference Format:
    r'^\s*Additional\s+Key\s+Words\s+and\s+Phrases\s*:',  # Additional Key Words and Phrases:
    r'^\s*Categories\s+and\s+Subject\s+Descriptors\s*:',  # Categories and Subject Descriptors:
]

# 7. Academic Header Patterns (conference/journal headers)
ACADEMIC_HEADER_PATTERNS = [
    # General conference/seminar patterns
    r'^\s*(Seminar|Conference|Workshop|Symposium)\s+.*,\s*\d{4}.*$',
    r'^\s*\w+\s+(Seminar|Conference|Workshop|Symposium).*,\s*\d{4}',
    # Date and location patterns
    r'^\s*\w+\s+\d{4}\s*-\s*\w+\s+\d{4},\s*\w+',  # April 2025 - Juli 2025, Bonn
    r'^\s*\d{1,2}\s+\w+\s+\d{4},\s*\w+',  # 15 March 2024, Berlin
    # Proceedings patterns
    r'^\s*Proceedings\s+of.*\d{4}',
    r'^\s*In\s+Proceedings\s+of.*',
    # Journal patterns
    r'^\s*Journal\s+of\s+.*,\s*Vol\.',
    r'^\s*IEEE\s+.*,\s*\d{4}',
    r'^\s*ACM\s+.*,\s*\d{4}',
    # Generic academic event patterns
    r'^\s*[A-Z][a-z]+\s+[A-Z][a-z]+.*,\s*(19|20)\d{2}.*[A-Z][a-z]+$',  # Event Name, Year, Location
]

# 8. Copyright and Permission Patterns (extended)
COPYRIGHT_PERMISSION_PATTERNS = [
    r'^\s*Permission\s+to\s+make\s+digital',
    r'^\s*granted\s+without\s+fee\s+provided',
    r'^\s*copies\s+are\s+not\s+made.*profit',
    r'^\s*commercial\s+advantage',
    r'^\s*components\s+of\s+this\s+work\s+owned',
    r'^\s*Abstracting\s+with\s+credit\s+is\s+permitted',
    r'^\s*To\s+copy\s+otherwise.*requires\s+prior',
    r'^\s*specific\s+permission',
    r'^\s*personal\s+or\s+classroom\s+use\s+is\s+granted',
]

# Bestehende Ausdrücke
RE_CITATIONS = re.compile(r'\[\s*(?:\d+[,;\s–-]*)+[a-zA-Z\s.,_et al]*\s*\]')
RE_DEHYPHENATE = re.compile(r'-\s*\n\s*')
RE_FORMULA_LINE = re.compile(r'^\s*\(\s*\d+[a-z]?\s*\)\s*$')
RE_HEADER_FOOTER = re.compile(r'^\s*(\d+|Seite \d+|Page \d+)\s*$')
RE_COLLAPSE_PLACEHOLDERS = re.compile(r'(?:' + re.escape(CITATION_PLACEHOLDER) + r'\s*)+')
RE_REFERENCE_PATTERNS = [re.compile(pattern) for pattern in REFERENCE_PATTERNS]
RE_TABLE_PATTERNS = [re.compile(pattern) for pattern in TABLE_PATTERNS]
RE_CAPTION_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in CAPTION_PATTERNS]
RE_MATH_PATTERNS = [re.compile(pattern) for pattern in MATH_FORMULA_PATTERNS]
RE_AUTHOR_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in AUTHOR_INFO_PATTERNS]
RE_METADATA_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in CONFERENCE_METADATA_PATTERNS]
RE_CCS_KEYWORDS_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in CCS_KEYWORDS_PATTERNS]
RE_ACADEMIC_HEADER_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in ACADEMIC_HEADER_PATTERNS]
RE_COPYRIGHT_PATTERNS = [re.compile(pattern, re.IGNORECASE) for pattern in COPYRIGHT_PERMISSION_PATTERNS]


# Regex für eine alleinstehende "ABSTRACT"-Überschrift.
# Findet "ABSTRACT", "A B S T R A C T", "ABSTRACT:", "ABSTRACT." etc., wenn sie allein in einer Zeile stehen.
RE_ABSTRACT_STANDALONE = re.compile(
    r'^\s*(A\s*B\s*S\s*T\s*R\s*A\s*C\s*T)\s*[:.]?\s*$', re.IGNORECASE
)

# Muster für die Abstract-Erkennung. Trifft eines zu, wird sofort geschnitten.
CONFIDENT_ABSTRACT_PATTERNS = [
    # Fall 1: Eine alleinstehende Überschrift (z.B. "ABSTRACT", "A B S T R A C T", "ABSTRACT:")
    re.compile(r'^\s*(A\s*B\s*S\s*T\s*R\s*A\s*C\s*T)\s*[:.]?\s*$', re.IGNORECASE),

    # Fall 2: Das großgeschriebene Wort "ABSTRACT" mitten in einer Zeile.
    # Dieses Muster ist absichtlich case-sensitive.
    re.compile(r'\b(ABSTRACT)\b'),

    # Fall 3: Die Marker "abstract:" oder "abstract -" (in beliebiger Groß/Kleinschreibung).
    re.compile(r'\b(abstract)\s*[:-]', re.IGNORECASE)
]

def extract_text_from_pdf(pdf_path: str) -> List[str]:
    """Extrahiert alle Textzeilen aus einer PDF."""
    lines = []
    try:
        with fitz.open(pdf_path) as doc:
            for page in doc:
                lines.extend(page.get_text("text").splitlines())
    except Exception as e:
        print(f"  [Fehler] Konnte PDF nicht verarbeiten: {os.path.basename(pdf_path)}. Fehler: {e}")
        return []
    return lines

def find_abstract_and_trim_header(lines: List[str]) -> List[str]:
    """
    Sucht nach einem der ABSTRACT-Muster. Wird eines gefunden, wird der
    Header sofort und ohne weitere Prüfung abgeschnitten.
    """
    # Suche ist auf die ersten 300 Zeilen beschränkt.
    SEARCH_LIMIT_LINES = 300
    search_range = min(len(lines), SEARCH_LIMIT_LINES)

    for i in range(search_range):
        line = lines[i]
        
        # Iteriere durch die Liste der Muster.
        for pattern in CONFIDENT_ABSTRACT_PATTERNS:
            match = pattern.search(line)
            
            # Wenn ein Muster passt, schneide sofort und beende die Funktion.
            if match:
                print(f"  [Debug] 'ABSTRACT'-Marker gefunden in Zeile {i}. Muster: '{pattern.pattern}'. Header wird entfernt.")
                
                # Nimm den Text, der NACH dem gefundenen Marker kommt.
                remaining_text = line[match.end():].strip()
                
                # Erstelle die neue Liste: Der Rest der Zeile + alle folgenden Zeilen.
                new_lines = []
                if remaining_text:
                    new_lines.append(remaining_text)
                
                new_lines.extend(lines[i + 1:])
                
                return new_lines

    # Wenn kein Muster gefunden wurde, wird nichts verändert.
    print("  [Debug] Kein 'ABSTRACT'-Marker gefunden. Es wird nichts basierend auf Abstract entfernt.")
    return lines

def find_references_section(lines: List[str]) -> Optional[int]:
    """
    Findet den Beginn des Endes des Hauptinhalts.
    Priorisiert explizite "Just-Cut"-Keywords, dann Referenz-Überschriften, dann Muster.
    """
    print(f"  [Debug] Suche nach End-of-Content-Markern in {len(lines)} Zeilen...")
    
    # Schritt 1: Suche nach harten Cut-Keywords im letzten Drittel des Dokuments.
    start_search_hard_cut = int(len(lines) * 2 / 3)

    for i in range(start_search_hard_cut, len(lines)):
        line_clean = lines[i].strip()
        # Vergleiche die bereinigte Zeile mit jedem Keyword in der Liste
        for keyword in JUST_CUT_KEYWORDS:
            # Prüfe, ob die Zeile (case-insensitive) mit dem Keyword beginnt
            if line_clean.lower().startswith(keyword.lower()):
                print(f"  [Debug] Harter Schnitt-Marker gefunden (Priorität 1) bei Zeile {i}: '{line_clean}'")
                # Schneide den Text HIER ab (inklusive der gefundenen Zeile)
                return i

    # Schritt 2: Suche nach regulären Referenz-Überschriften im gesamten Dokument.
    print(f"  [Debug] Kein harter Schnitt-Marker gefunden. Suche nach Referenz-Überschriften...")
    ref_keywords = REFERENCE_SECTION_KEYWORDS + END_SECTION_KEYWORDS
    keyword_pattern = re.compile(r"^\s*(?:\d+\.?\s*)?(" + "|".join(ref_keywords) + r")\s*$", re.IGNORECASE)
    
    for i, line in enumerate(lines):
        line_clean = line.strip()
        if keyword_pattern.match(line_clean):
            print(f"  [Debug] Referenz-Abschnitt gefunden (Priorität 2) bei Zeile {i}: '{line_clean}'")
            return i
    
    # Schritt 3: Suche nach typischen Referenz-Blöcken (Mustererkennung).
    print(f"  [Debug] Keine explizite Referenz-Überschrift gefunden, suche nach Referenz-Mustern...")
    start_search_patterns = len(lines) // 2
    consecutive_threshold = 2
    
    for i in range(start_search_patterns, len(lines) - consecutive_threshold):
        consecutive_refs = 0
        for j in range(i, min(i + 5, len(lines))):
            line = lines[j].strip()
            if not line:
                continue
            is_reference = any(pattern.match(line) for pattern in RE_REFERENCE_PATTERNS)
            if not is_reference:
                if re.search(r'(doi:|http:|www\.)', line, re.IGNORECASE) or \
                   (re.search(r'[A-Z][a-z]+.*\b(19|20)\d{2}\b', line) and len(line.split()) > 3):
                    is_reference = True
            
            if is_reference:
                consecutive_refs += 1
                if consecutive_refs >= consecutive_threshold:
                    print(f"  [Debug] Referenz-Block gefunden (Priorität 3) bei Zeile {i} (Muster-Erkennung)")
                    return i
            else:
                break
    
    # Schritt 4: Fallback, wenn keine der obigen Methoden erfolgreich war.
    fallback_pos = int(len(lines) * 0.85)
    print(f"  [Debug] Fallback: Schneide ab 85% des Dokuments (Zeile {fallback_pos})")
    return fallback_pos


def is_low_quality_content(line: str) -> bool:
    """
    Erkennt und filtert niedrigqualitative Inhalte basierend auf verschiedenen Mustern.
    """
    line_strip = line.strip()
    
    # Table fragments and data rows
    for pattern in RE_TABLE_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Figure and table captions
    for pattern in RE_CAPTION_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Mathematical formulas (isolated)
    for pattern in RE_MATH_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Author information blocks
    for pattern in RE_AUTHOR_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Conference/Journal metadata
    for pattern in RE_METADATA_PATTERNS:
        if pattern.match(line_strip): return True
    
    # CCS Concepts and Keywords sections
    for pattern in RE_CCS_KEYWORDS_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Academic headers (conference/seminar headers)
    for pattern in RE_ACADEMIC_HEADER_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Copyright and permission statements
    for pattern in RE_COPYRIGHT_PATTERNS:
        if pattern.match(line_strip): return True
    
    # Zusätzliche Heuristiken
    word_count = len(line_strip.split())
    if word_count == 0: return False

    # Zeilen mit zu vielen Zahlen
    numbers = re.findall(r'\d+', line_strip)
    if len(numbers) / word_count > 0.5: return True
    
    # Zeilen mit übermäßiger Zeichensetzung
    punct_count = sum(1 for c in line_strip if c in '()[]{}.,;:')
    if punct_count / len(line_strip) > 0.3: return True
    
    # Sehr kurze Zeilen ohne Satzstruktur
    if word_count < 3 and not line_strip.endswith(('.', '!', '?', ':')): return True
    
    return False


def clean_line(line: str) -> Optional[str]:
    """
    Bereinigt eine einzelne Zeile. Gibt None zurück wenn die Zeile entfernt werden soll.
    """
    line_strip = line.strip()
    if not line_strip:
        return None

    if any(phrase in line_strip.lower() for phrase in BOILERPLATE_PHRASES):
        return None
        
    if RE_HEADER_FOOTER.match(line_strip):
        return None
        
    if RE_FORMULA_LINE.search(line_strip):
        return None
    
    if is_low_quality_content(line_strip):
        return None
    
    if len(line_strip) < 3:
        return None
        
    return line_strip


def clean_and_reformat_text(text: str) -> str:
    """Nimmt den Textblock und führt die finale Bereinigung durch."""
    cleaned_text = RE_DEHYPHENATE.sub('', text)
    cleaned_text = RE_CITATIONS.sub(f' {CITATION_PLACEHOLDER} ', cleaned_text)
    cleaned_text = re.sub(r'doi:\s*\S+', '', cleaned_text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'https?://\S+', '', cleaned_text)
    cleaned_text = re.sub(r'www\.\S+', '', cleaned_text)
    cleaned_text = re.sub(r'(?<!\n)\n(?!\n)', ' ', cleaned_text)
    cleaned_text = re.sub(r' +', ' ', cleaned_text)
    cleaned_text = RE_COLLAPSE_PLACEHOLDERS.sub(CITATION_PLACEHOLDER + " ", cleaned_text)

    paragraphs = []
    current_paragraph = []
    
    for line in cleaned_text.split('\n'):
        line = line.strip()
        if not line:
            if current_paragraph:
                paragraphs.append(' '.join(current_paragraph))
                current_paragraph = []
        elif line != CITATION_PLACEHOLDER:
            current_paragraph.append(line)
    
    if current_paragraph:
        paragraphs.append(' '.join(current_paragraph))
    
    filtered_paragraphs = [p for p in paragraphs if len(p.split()) >= 10]
    
    return '\n\n'.join(filtered_paragraphs)


def process_pdf(pdf_path: str) -> str:
    """Orchestriert den gesamten Extraktions- und Reinigungsprozess für eine einzelne PDF."""
    print(f"  [Info] Verarbeite: {os.path.basename(pdf_path)}")
    
    # Schritt 1: Text aus PDF extrahieren
    all_lines = extract_text_from_pdf(pdf_path)
    if not all_lines:
        return ""
    
    # Header vor dem "ABSTRACT" entfernen
    all_lines = find_abstract_and_trim_header(all_lines)
    
    # Schritt 2: Referenz-Abschnitt finden und abschneiden
    ref_start = find_references_section(all_lines)
    if ref_start is not None:
        main_content_lines = all_lines[:ref_start]
        print(f"  [Debug] Hauptinhalt: {len(main_content_lines)} Zeilen (von {len(all_lines)})")
    else:
        main_content_lines = all_lines
        print(f"  [Debug] Keine Referenzen gefunden, verwende gesamten Text: {len(all_lines)} Zeilen")
    
    # Schritt 3: Zeilen-basierte Reinigung
    cleaned_lines = [clean_line(line) for line in main_content_lines]
    cleaned_lines = [line for line in cleaned_lines if line is not None]
    
    print(f"  [Debug] Nach Zeilen-Reinigung: {len(cleaned_lines)} Zeilen")
    
    if not cleaned_lines:
        return ""
    
    # Schritt 4 & 5: Text zusammenfügen und finale Bereinigung
    text = "\n".join(cleaned_lines)
    final_text = clean_and_reformat_text(text)
    
    print(f"  [Debug] Finaler Text: {len(final_text.split())} Wörter")
    
    return final_text


def main():
    """Hauptfunktion: Führt die Extraktion und Reinigung für alle PDFs durch."""
    if not os.path.exists(INPUT_DIR):
        print(f"Fehler: Der Eingabeordner '{INPUT_DIR}' wurde nicht gefunden.")
        return

    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
        print(f"Ausgabeordner '{OUTPUT_DIR}' wurde erstellt.")

    # Sets zum Nachverfolgen aller und erfolgreich verarbeiteter PDFs
    all_encountered_pdfs = set()
    successfully_processed_pdfs = set()

    for author_name in os.listdir(INPUT_DIR):
        author_path = os.path.join(INPUT_DIR, author_name)
        if os.path.isdir(author_path):
            print(f"\n--- Verarbeite Autor: {author_name} ---")
            author_data = []
            
            for filename in os.listdir(author_path):
                if filename.lower().endswith(".pdf"):
                    pdf_path = os.path.join(author_path, filename)
                    all_encountered_pdfs.add(pdf_path)
                    
                    final_text = process_pdf(pdf_path)
                    
                    if final_text and len(final_text.split()) > 50: 
                        author_data.append({
                            "file_name": filename, 
                            "cleaned_text": final_text,
                            "word_count": len(final_text.split())
                        })
                        successfully_processed_pdfs.add(pdf_path)
                        print(f"  Erfolgreich verarbeitet: {len(final_text.split())} Wörter")
                    else:
                        print(f"  Zu wenig Inhalt extrahiert oder gefiltert: {filename}")
            
            if author_data:
                output_json_path = os.path.join(OUTPUT_DIR, f"{author_name}.json")
                with open(output_json_path, 'w', encoding='utf-8') as f:
                    json.dump(author_data, f, indent=2, ensure_ascii=False)
                print(f"  JSON gespeichert: {output_json_path} ({len(author_data)} Dateien)")

    # --- Zusammenfassung ---
    print(f"\n\n=== VERARBEITUNG ABGESCHLOSSEN ===")
    
    total_files = len(all_encountered_pdfs)
    successful_files = len(successfully_processed_pdfs)
    
    print(f"Verarbeitete Dateien: {successful_files} von {total_files} gefundenen PDFs.")
    if total_files > 0:
        print(f"Erfolgsrate: {(successful_files/total_files*100):.1f}%")

    # Liste der nicht verarbeiteten PDFs ausgeben
    unprocessed_pdfs = all_encountered_pdfs - successfully_processed_pdfs
    if unprocessed_pdfs:
        print("\n--- NICHT VERARBEITETE ODER ÜBERSPRUNGENE PDF-DATEIEN ---")
        print("Die folgenden PDFs wurden gefunden, aber nicht in die finale JSON-Ausgabe aufgenommen (z.B. wegen zu wenig Inhalt nach Filterung):")
        # Sortierte Ausgabe für bessere Lesbarkeit
        for pdf_path in sorted(list(unprocessed_pdfs)):
            # Nur den Dateinamen mit Autorenordner ausgeben
            relative_path = os.path.relpath(pdf_path, INPUT_DIR)
            print(f"  - {relative_path}")
    else:
        print("\nAlle gefundenen PDF-Dateien wurden erfolgreich verarbeitet.")


if __name__ == "__main__":
    main()