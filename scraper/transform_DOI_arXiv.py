import os
import re
import requests
import cloudscraper
import certifi
import urllib3
from pathlib import Path
import time

# --- Konstanten und Downloader (Ihre bestehenden Funktionen, unverändert) ---

SAFARI_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"

COMMON_HEADERS = {
    'User-Agent': SAFARI_USER_AGENT,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'de-DE,de;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
    'Connection': 'keep-alive',
}

def download_pdf_with_cloudscraper(pdf_url, verify_ssl=True):
    print(f"  Versuche PDF von: {pdf_url} (Cloudscraper, SSL verify: {verify_ssl})")
    
    try:
        scraper = cloudscraper.create_scraper(
            browser={ 
                'browser': 'safari',
                'platform': 'darwin',
                'mobile': False,
                'custom': SAFARI_USER_AGENT
            },
            delay=10
        )

        if verify_ssl:
            scraper.verify = certifi.where()
        else:
            scraper.verify = False
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        response = scraper.get(pdf_url, headers=COMMON_HEADERS, timeout=60)
        print(f"    Status Code: {response.status_code}")
        response.raise_for_status()
        
        content_type = response.headers.get('Content-Type', '').lower()
        if 'application/pdf' not in content_type and \
           not ('application/octet-stream' in content_type and pdf_url.lower().endswith('.pdf')):
            print(f"    Warnung: Content-Type ist nicht PDF: '{content_type}' für {pdf_url}.")
            return None 
            
        if not response.content.startswith(b'%PDF'):
            print(f"    Warnung: Der heruntergeladene Inhalt von {pdf_url} scheint kein PDF zu sein (fehlender %PDF-Header).")
            return None

        print(f"    PDF erfolgreich heruntergeladen von {pdf_url} ({len(response.content)} bytes).")
        return response.content
        
    except requests.exceptions.SSLError as e:
        print(f"    SSL-Fehler mit cloudscraper für {pdf_url}: {e}")
        if verify_ssl:
            print("    Fallback: Versuche ohne SSL-Verifikation mit cloudscraper...")
            return download_pdf_with_cloudscraper(pdf_url, verify_ssl=False)
        
    except requests.exceptions.HTTPError as e:
        print(f"    HTTP Fehler mit cloudscraper für {pdf_url}: {e.response.status_code} - {e}")
    except cloudscraper.exceptions.CloudflareChallengeError as e:
        print(f"    Cloudflare Challenge fehlgeschlagen für {pdf_url}: {e}")
    except requests.exceptions.ConnectionError as e:
        print(f"    Verbindungsfehler mit cloudscraper bei {pdf_url}: {e}")
    except requests.exceptions.Timeout:
        print(f"    Timeout mit cloudscraper beim Versuch, {pdf_url} herunterzuladen.")
    except Exception as e: 
        print(f"    Allgemeiner Fehler mit cloudscraper für {pdf_url}: {type(e).__name__} - {e}")
    
    print(f"  Fallback zu standard requests für {pdf_url}...")
    return download_pdf_with_requests(pdf_url, verify_ssl=True)

def download_pdf_with_requests(pdf_url, verify_ssl=True):
    """Fallback-Methode mit standard requests"""
    print(f"    Versuche PDF von: {pdf_url} (Requests, SSL verify: {verify_ssl})")
    try:
        session = requests.Session()
        session.headers.update(COMMON_HEADERS)
        
        if verify_ssl:
            session.verify = certifi.where()
        else:
            session.verify = False
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        response = session.get(pdf_url, timeout=60)
        print(f"      Status Code: {response.status_code}")
        response.raise_for_status()
        
        content_type = response.headers.get('Content-Type', '').lower()
        if 'application/pdf' not in content_type and \
           not ('application/octet-stream' in content_type and pdf_url.lower().endswith('.pdf')):
            print(f"      Warnung: Content-Type ist nicht PDF: '{content_type}'")
            return None
        
        if not response.content.startswith(b'%PDF'):
            print(f"      Warnung: Inhalt von {pdf_url} (requests) scheint kein PDF zu sein.")
            return None
            
        print(f"      PDF erfolgreich via requests heruntergeladen ({len(response.content)} Bytes).")
        return response.content
        
    except requests.exceptions.SSLError as e:
        print(f"      SSL-Fehler auch mit standard requests für {pdf_url}: {e}")
        if verify_ssl:
            print("      Letzter Versuch ohne SSL-Verifikation mit requests...")
            return download_pdf_with_requests(pdf_url, verify_ssl=False)
    except requests.exceptions.HTTPError as e:
        print(f"      HTTP Fehler mit requests für {pdf_url}: {e.response.status_code} - {e}")
    except Exception as e:
        print(f"      Allgemeiner Fehler mit standard requests für {pdf_url}: {type(e).__name__} - {e}")
    
    return None

# --- Funktionen für die DOI-Auflösung ---

def doi_to_direct_arxiv_pdf_url(doi):
    """
    SCHNELLER CHECK: Konvertiert eine *direkte* arXiv DOI zu einer PDF-URL.
    Beispiel: 10.48550/arXiv.2201.12345 -> https://arxiv.org/pdf/2201.12345.pdf
    """
    arxiv_pattern = r'10\.48550/arXiv\.([\d\.]+)'
    match = re.search(arxiv_pattern, doi)
    
    if match:
        arxiv_id = match.group(1)
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
        print(f"  DOI ist ein direkter arXiv-Link. PDF: {pdf_url}")
        return pdf_url
    return None

def find_arxiv_url_via_crossref(doi):
    """
    API CHECK: Sucht zu einer beliebigen DOI über die Crossref-API den passenden arXiv-Preprint.
    """
    headers = {
        'User-Agent': 'PaperScraper/1.0 (mailto:ihre.email@beispiel.de; zur Kontaktaufnahme bei Problemen)'
    }
    api_url = f"https://api.crossref.org/works/{doi}"
    
    try:
        response = requests.get(api_url, headers=headers, timeout=20)
        response.raise_for_status() 
        data = response.json()
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            print(f"    DOI in Crossref nicht gefunden (404).")
        else:
            print(f"    HTTP-Fehler bei Crossref-Abfrage: {e}")
        return None
    except requests.exceptions.RequestException as e:
        print(f"    Netzwerkfehler bei Crossref-Abfrage: {e}")
        return None
    
    try:
        message = data.get('message', {})
        links_to_check = []
        if 'link' in message:
            links_to_check.extend(message['link'])
        if 'URL' in message:
            links_to_check.append({'URL': message['URL']})
            
        for link_item in links_to_check:
            url = link_item.get('URL', '')
            if 'arxiv.org/abs/' in url:
                match = re.search(r'arxiv\.org/abs/([\w\.\-]+)', url)
                if match:
                    arxiv_id = match.group(1)
                    pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
                    print(f"    -> ERFOLG: arXiv-Preprint via Crossref gefunden! PDF: {pdf_url}")
                    return pdf_url
    except Exception as e:
        print(f"    Fehler beim Parsen der Crossref-Antwort: {e}")
        return None
        
    print("    Kein arXiv-Preprint-Link in Crossref-Metadaten gefunden.")
    return None

def find_arxiv_pdf_url(doi):
    """
    Orchestriert die Suche nach einer arXiv PDF-URL.
    Erst schneller Check, dann der langsame API-Check als Fallback.
    """
    # 1. Schneller Check auf direkte arXiv DOI
    pdf_url = doi_to_direct_arxiv_pdf_url(doi)
    if pdf_url:
        return pdf_url
    
    # 2. Fallback: Langsamer, aber mächtiger Check via Crossref API
    print(f"  Kein direkter arXiv-Link, versuche Crossref-API...")
    return find_arxiv_url_via_crossref(doi)

# --- Hilfsfunktionen für die Dateiverarbeitung (Ihre bestehenden Funktionen, unverändert) ---

def extract_author_name(filename):
    pattern = r'^(.+)_first_author_dois\.txt$'
    match = re.match(pattern, filename)
    if match:
        return match.group(1)
    return None

def read_dois_from_file(filepath):
    dois = []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                doi = line.strip()
                if doi:
                    dois.append(doi)
        print(f"  {len(dois)} DOIs aus {filepath} gelesen")
        return dois
    except Exception as e:
        print(f"  Fehler beim Lesen von {filepath}: {e}")
        return []

def create_author_directory(output_dir, author_name):
    author_dir = Path(output_dir) / author_name
    author_dir.mkdir(parents=True, exist_ok=True)
    return author_dir

def download_and_save_pdf(pdf_url, output_path, paper_number):
    pdf_content = download_pdf_with_cloudscraper(pdf_url)
    
    if pdf_content:
        filename = f"paper_{paper_number:03d}.pdf"
        full_path = output_path / filename
        try:
            with open(full_path, 'wb') as f:
                f.write(pdf_content)
            print(f"    PDF gespeichert als: {full_path}")
            return True
        except Exception as e:
            print(f"    Fehler beim Speichern von {full_path}: {e}")
            return False
    else:
        print(f"    PDF konnte nicht heruntergeladen werden von {pdf_url}")
        return False

# --- Haupt-Workflow (leicht angepasst, um die neue Logik zu verwenden) ---

def process_author_dois(doi_dir, output_dir, delay_between_actions=2):
    """
    Hauptfunktion: Verarbeitet alle DOI-Dateien in einem Verzeichnis
    """
    doi_path = Path(doi_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    doi_files = [f for f in doi_path.glob("*_first_author_dois.txt")]
    print(f"Gefundene DOI-Dateien: {len(doi_files)}")
    
    total_stats = {
        'authors_processed': 0,
        'total_dois': 0,
        'arxiv_links_found': 0,
        'pdfs_downloaded': 0,
        'failures': 0,
        'dois_without_arxiv': 0
    }
    
    for doi_file in doi_files:
        print(f"\n{'='*60}")
        print(f"Verarbeite: {doi_file.name}")
        
        author_name = extract_author_name(doi_file.name)
        if not author_name:
            print(f"  Konnte Autorennamen nicht aus {doi_file.name} extrahieren")
            continue
        print(f"  Autor: {author_name}")
        
        dois = read_dois_from_file(doi_file)
        if not dois:
            continue
            
        total_stats['total_dois'] += len(dois)
        author_dir = create_author_directory(output_path, author_name)
        
        paper_counter = 1
        arxiv_count = 0
        success_count = 0
        
        for doi in dois:
            print(f"\n--- Verarbeite DOI {paper_counter}/{len(dois)}: {doi} ---")
            
            # **HIER IST DIE HAUPTÄNDERUNG**
            # Die neue Funktion wird aufgerufen, um die PDF-URL zu finden.
            pdf_url = find_arxiv_pdf_url(doi)
            
            if pdf_url:
                arxiv_count += 1
                total_stats['arxiv_links_found'] += 1
                
                if download_and_save_pdf(pdf_url, author_dir, paper_counter):
                    success_count += 1
                    total_stats['pdfs_downloaded'] += 1
                else:
                    total_stats['failures'] += 1
            else:
                total_stats['dois_without_arxiv'] += 1
                print(f"  Kein arXiv-Pendant für DOI {doi} gefunden.")
            
            paper_counter += 1
            
            # Kurze Pause zwischen den Aktionen (API-Aufrufe / Downloads)
            if delay_between_actions > 0:
                time.sleep(delay_between_actions)
        
        total_stats['authors_processed'] += 1
        
        print(f"\n  Autor {author_name} abgeschlossen:")
        print(f"    Gesamt DOIs: {len(dois)}")
        print(f"    arXiv-Links gefunden: {arxiv_count}")
        print(f"    PDFs erfolgreich heruntergeladen: {success_count}")
    
    print(f"\n{'='*60}")
    print("FINALE STATISTIKEN:")
    print(f"  Verarbeitete Autoren: {total_stats['authors_processed']}")
    print(f"  Gesamt-DOIs verarbeitet: {total_stats['total_dois']}")
    print(f"  arXiv-Links gefunden: {total_stats['arxiv_links_found']}")
    print(f"  PDFs erfolgreich heruntergeladen: {total_stats['pdfs_downloaded']}")
    print(f"  Fehlgeschlagene Downloads: {total_stats['failures']}")
    print(f"  DOIs ohne gefundenes arXiv-Pendant: {total_stats['dois_without_arxiv']}")


def main():
    DOI_DIR = "PATH/author_dois/"
    OUTPUT_DIR = "PATH/downloaded_papers/"
    
    # Diese Verzögerung gilt jetzt sowohl zwischen Downloads als auch zwischen API-Aufrufen.
    # 2 Sekunden sind ein guter, sicherer Wert.
    DELAY_BETWEEN_ACTIONS = 2
    
    print("arXiv Paper Scraper gestartet")
    print(f"DOI-Verzeichnis: {DOI_DIR}")
    print(f"Output-Verzeichnis: {OUTPUT_DIR}")
    print(f"Verzögerung zwischen Aktionen: {DELAY_BETWEEN_ACTIONS}s")
    
    try:
        process_author_dois(DOI_DIR, OUTPUT_DIR, DELAY_BETWEEN_ACTIONS)
        print("\nScraping abgeschlossen!")
    except KeyboardInterrupt:
        print("\n\nScraping durch Benutzer abgebrochen.")
    except Exception as e:
        print(f"\nEin kritischer Fehler ist im Hauptprozess aufgetreten: {e}")

if __name__ == "__main__":
    main()