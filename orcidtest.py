import json
import requests
import os
import re
import time
from urllib.parse import urlparse

# Konstante für die ORCID API
ORCID_API_BASE_URL = "https://pub.orcid.org/v3.0/"

# Wenn Links zu bekannten Preprint-Servern gefunden werden, werden diese direkt extrahiert. Die Doi wird umgangen
TRUSTED_PREPRINT_DOMAINS = {
    'arxiv.org',          # General Physics, CS, Math, etc.
    'dl.acm.org',      # Association for Computing Machinery (ACM)
    'biorxiv.org',        # Biology
    'medrxiv.org',        # Medical Sciences
    'chemrxiv.org',       # Chemistry
    'paperswithcode.com', # CS/AI mit Code-Links
    'proceedings.mlr.press', # Machine Learning Proceedings (PMLR)
    'aclanthology.org',   # Computational Linguistics (ACL)
    'openaccess.thecvf.com', # Computer Vision Foundation (CVPR, ICCV)
    'zenodo.org',         # Allzweck-Repositorium
    'figshare.com',       # Allzweck-Repositorium
}


def clean_name_for_filename(full_name):
    name_parts = full_name.strip().split()
    if len(name_parts) > 1:
        first_name = name_parts[0]
        last_name = name_parts[-1]
        safe_first_name = re.sub(r'[^a-zA-Z0-9_]', '', first_name)
        safe_last_name = re.sub(r'[^a-zA-Z0-9_]', '', last_name)
        return f"{safe_first_name}_{safe_last_name}"
    else:
        return re.sub(r'[^a-zA-Z0-9_]', '', full_name)

def get_orcid_name(orcid_id):
    if not orcid_id:
        return None
    
    person_url = f"{ORCID_API_BASE_URL}{orcid_id}/person"
    headers = {"Accept": "application/vnd.orcid+json"}
    
    try:
        response = requests.get(person_url, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        personal_details = data.get('personal-details', {})
        name_section = personal_details.get('name', {})
        
        if name_section:
            given_names = name_section.get('given-names', {})
            family_name = name_section.get('family-name', {})
            
            given = given_names.get('value', '') if given_names else ''
            family = family_name.get('value', '') if family_name else ''
            
            if given and family:
                return f"{given} {family}"
            elif given:
                return given
            elif family:
                return family
        
        return None
        
    except requests.exceptions.RequestException as e:
        print(f"    [WARNUNG] Konnte Namen für ORCID {orcid_id} nicht abrufen: {e}")
        return None

def normalize_name(name):
    if not name: return ""
    normalized = re.sub(r'[^\w\s]', '', name.lower())
    normalized = re.sub(r'\s+', ' ', normalized).strip()
    return normalized

def names_match(name1, name2):
    """
    Vergleicht zwei Namen auf robustere Weise.
    Behandelt Fälle wie "Jane Doe" vs. "Jane B. Doe".
    Priorität: Genauigkeit vor Vollständigkeit.
    """
    if not name1 or not name2: 
        return False
    
    norm1 = normalize_name(name1)
    norm2 = normalize_name(name2)
    
    # 1. Direkter exakter Match (schnellster und sicherster Fall)
    if norm1 == norm2: 
        return True
        
    parts1 = norm1.split()
    parts2 = norm2.split()
    
    # Stellt sicher, dass wir keine leeren Namen vergleichen
    if not parts1 or not parts2:
        return False

    # 2. Prüfen auf "Nachname, Vorname"-Format
    if len(parts1) >= 2 and len(parts2) >= 2:
        if parts1[0] == parts2[-1] and parts1[-1] == parts2[0]: 
            return True

    # 3. Prüfen auf Übereinstimmung von Vor- und Nachname, was Mittelinitialen/Mittelnamen ignoriert.
    # Dies löst das Problem "Jane Doe" vs. "Jane B. Doe" oder
    # "Jane Mary Doe" vs. "Jane M. Doe".
    # Bedingung: Der jeweils erste und letzte Namensbestandteil muss übereinstimmen.
    if parts1[0] == parts2[0] and parts1[-1] == parts2[-1]:
        # Zusätzliche Sicherheitsprüfung: Verhindert, dass ein einzelner Name wie "Cher"
        # mit sich selbst durch diese Logik matched. Das ist nur für Namen mit >1 Teil relevant.
        if len(parts1) > 1 or len(parts2) > 1:
            return True

    return False

def extract_orcid_id(orcid_url):
    if not orcid_url: return None
    match = re.search(r'(\d{4}-\d{4}-\d{4}-\d{3}[0-9X])', orcid_url)
    if match: return match.group(1)
    return None

def get_work_details(orcid_id, put_code):
    work_url = f"{ORCID_API_BASE_URL}{orcid_id}/work/{put_code}"
    headers = {"Accept": "application/vnd.orcid+json"}
    try:
        response = requests.get(work_url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"    [WARNUNG] Konnte Werkdetails für put-code {put_code} nicht abrufen: {e}")
        return None

def get_all_author_publications(orcid_id, canonical_name):
    if not orcid_id: return [], []
    
    first_author_identifiers, all_identifiers = [], []
    
    works_url = f"{ORCID_API_BASE_URL}{orcid_id}/works"
    headers = {"Accept": "application/vnd.orcid+json"}
    try:
        print(f"  -> Rufe Publikationen für ORCID {orcid_id} ab...")
        response = requests.get(works_url, headers=headers, timeout=30)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"  [FEHLER] Konnte Daten für ORCID {orcid_id} nicht abrufen: {e}")
        return [], []

    try:
        data = response.json()
    except requests.exceptions.JSONDecodeError as e:
        print(f"  [FEHLER] Die API-Antwort für ORCID {orcid_id} war kein gültiges JSON: {e}")
        return [], []

    works = data.get('group', [])
    print(f"  -> Gefundene Werk-Gruppen: {len(works)}")

    for work_group in works:
        work_summaries = work_group.get('work-summary', [])
        if work_summaries:
            summary = work_summaries[0]
            put_code = summary.get('put-code')
            if put_code:
                work_details = get_work_details(orcid_id, put_code)
                if work_details:
                    work_identifier = None

                    # 1. Versuche, eine DOI zu finden (Priorität).
                    external_ids_section = work_details.get('external-ids', {})
                    external_ids = external_ids_section.get('external-id', []) if external_ids_section else []
                    if external_ids is None: external_ids = []
                    for ext_id in external_ids:
                        if ext_id and ext_id.get('external-id-type') == 'doi':
                            doi_value = ext_id.get('external-id-value')
                            if doi_value:
                                work_identifier = doi_value.replace('https://doi.org/', '').replace('http://dx.doi.org/', '').replace('doi:', '')
                                break
                    
                    # 2. Wenn keine DOI, suche nach URL von einer vertrauenswürdigen Quelle.
                    if not work_identifier:
                        url_obj = work_details.get('url')
                        if url_obj and url_obj.get('value'):
                            url_value = url_obj.get('value')
                            try:
                                parsed_url = urlparse(url_value)
                                domain = parsed_url.netloc.replace('www.', '')
                                
                                if domain in TRUSTED_PREPRINT_DOMAINS or parsed_url.path.lower().endswith('.pdf'):
                                    work_identifier = url_value

                            except Exception:
                                pass

                    if work_identifier:
                        if work_identifier not in all_identifiers:
                            all_identifiers.append(work_identifier)
                            
                            contributors_section = work_details.get('contributors', {})
                            contributors = contributors_section.get('contributor', []) if contributors_section else []
                            if contributors is None: contributors = []
                            
                            if contributors:
                                is_first_author = False
                                
                                contributor_to_check = contributors[0]
                                
                                if contributor_to_check: 
                                    contributor_orcid = contributor_to_check.get('contributor-orcid', {})
                                    if contributor_orcid and contributor_orcid.get('path') == orcid_id:
                                        is_first_author = True
                                    else:
                                        credit_name_obj = contributor_to_check.get('credit-name')
                                        credit_name = credit_name_obj.get('value') if credit_name_obj else None
                                        
                                        if canonical_name and names_match(canonical_name, credit_name):
                                            is_first_author = True
                                    
                                    if is_first_author:
                                        if len(contributors) == 1:
                                            print(f"    -> Einzelautor: {work_identifier}")
                                        else:
                                            print(f"    -> Erstautor: {work_identifier}")
                                
                                if is_first_author and work_identifier not in first_author_identifiers:
                                    first_author_identifiers.append(work_identifier)
                            
                            time.sleep(0.1)
    
    print(f"  -> Gesamt gefundene DOIs/Links: {len(all_identifiers)}")
    print(f"  -> DOIs/Links als Erst-/Einzelautor: {len(first_author_identifiers)}")
    return first_author_identifiers, all_identifiers

def main(json_input_path):
    if not os.path.exists(json_input_path):
        print(f"[FEHLER] Die Eingabedatei '{json_input_path}' wurde nicht gefunden.")
        return

    try:
        with open(json_input_path, 'r', encoding='utf-8') as f: data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"[FEHLER] Die JSON-Datei '{json_input_path}' ist fehlerhaft und konnte nicht gelesen werden: {e}")
        return

    print(f"Verarbeite Datensatz: {data.get('dataset_name', 'Unbekannt')}")
    print("-" * 50)

    reviews = data.get('reviews', [])
    if not reviews:
        print("Keine Reviews in der JSON-Datei gefunden.")
        return

    output_dir = "author_dois"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"Ausgabeverzeichnis '{output_dir}' wurde erstellt.")

    processed_orcids = set()
    total_first_author_pubs = 0
    total_all_pubs = 0

    for i, review in enumerate(reviews, 1):
        if not review:
            print(f"Review {i}: [WARNUNG] Ungültiger (leerer) Eintrag in der JSON-Datei, wird übersprungen.")
            continue

        reviewer = review.get('reviewer', {})
        name = reviewer.get('name')
        orcid_url = reviewer.get('orcid')

        if not name or not orcid_url:
            print(f"Review {i}: Überspringe - Name oder ORCID fehlt")
            continue

        orcid_id = extract_orcid_id(orcid_url)
        canonical_name = get_orcid_name(orcid_id)
        if not canonical_name:
            print(f"  [WARNUNG] Konnte kanonischen Namen für {orcid_id} nicht abrufen. ")
            canonical_name = name

        if not orcid_id:
            print(f"Review {i}: [WARNUNG] Konnte keine gültige ORCID-ID aus '{orcid_url}' für {name} extrahieren.")
            continue
        
        if orcid_id in processed_orcids:
            print(f"Review {i}: ORCID {orcid_id} bereits verarbeitet, überspringe...")
            continue

        print(f"\nReview {i}/{len(reviews)}: Verarbeite {name} (ORCID: {orcid_id})")

        first_author_pubs, all_pubs = get_all_author_publications(orcid_id, canonical_name)
        processed_orcids.add(orcid_id)
        
        total_first_author_pubs += len(first_author_pubs)
        total_all_pubs += len(all_pubs)

        # Schreibe Erstautor-Publikationen (DOIs oder Links)
        if first_author_pubs:
            filename_base = clean_name_for_filename(name)
            output_filename = f"{filename_base}_first_author_dois.txt"
            output_path = os.path.join(output_dir, output_filename)

            try:
                with open(output_path, 'w', encoding='utf-8') as outfile:
                    for identifier in sorted(first_author_pubs):
                        outfile.write(identifier + '\n')
                print(f"  [ERFOLG] {len(first_author_pubs)} Erstautor-DOI(s)/Link(s) in '{output_path}' geschrieben.")
            except IOError as e:
                print(f"  [FEHLER] Konnte die Datei '{output_path}' nicht schreiben: {e}")
        
        # Schreibe alle Publikationen (DOIs oder Links)
        if all_pubs:
            filename_base = clean_name_for_filename(name)
            output_filename = f"{filename_base}_all_dois.txt"
            output_path = os.path.join(output_dir, output_filename)

            try:
                with open(output_path, 'w', encoding='utf-8') as outfile:
                    for identifier in sorted(all_pubs):
                        outfile.write(identifier + '\n')
                print(f"  [INFO] {len(all_pubs)} Gesamt-DOI(s)/Link(s) in '{output_path}' geschrieben.")
            except IOError as e:
                print(f"  [FEHLER] Konnte die Datei '{output_path}' nicht schreiben: {e}")
        
        if not first_author_pubs and not all_pubs:
            print(f"  [INFO] Keine DOIs oder Links für {name} gefunden.")

    print(f"\n{'='*50}")
    print("ZUSAMMENFASSUNG:")
    print(f"Verarbeitete Personen: {len(processed_orcids)}")
    print(f"Gesamt Erstautor-DOIs/Links: {total_first_author_pubs}")
    print(f"Gesamt alle DOIs/Links: {total_all_pubs}")
    print("Verarbeitung abgeschlossen.")


if __name__ == "__main__":
    input_file = "reviews.json" 
    main(input_file)