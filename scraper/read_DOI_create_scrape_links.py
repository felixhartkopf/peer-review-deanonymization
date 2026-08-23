import os
import json
import time
import re
import argparse
import random
import requests
import cloudscraper
import ssl # Wird von cloudscraper/requests intern verwendet, nicht mehr für create_ssl_context
import certifi # Für die Download-Funktion
import urllib3 # Für die Download-Funktion, um Warnungen zu unterdrücken


# --- Download-Funktionen --- Das Herzstück des Skripts, das PDFs von verschiedenen Quellen herunterlädt.
# Safari User-Agent für cloudscraper


SAFARI_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.4 Safari/605.1.15"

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
        # Akzeptiere auch application/octet-stream, wenn die URL .pdf enthält
        if 'application/pdf' not in content_type and \
           not ('application/octet-stream' in content_type and pdf_url.lower().endswith('.pdf')):
            print(f"    Warnung: Content-Type ist nicht PDF: '{content_type}' für {pdf_url}.")
            # print(f"Antworttext (erste 500 Zeichen): {response.text[:500]}") # Kann bei Bedarf aktiviert werden
            return None 
            
        # Einfache Überprüfung, ob es sich wahrscheinlich um ein PDF handelt (beginnt mit %PDF)
        if not response.content.startswith(b'%PDF'):
            print(f"    Warnung: Der heruntergeladene Inhalt von {pdf_url} scheint kein PDF zu sein (fehlender %PDF-Header).")
            return None

        print(f"    PDF erfolgreich heruntergeladen von {pdf_url} ({len(response.content)} bytes).")
        return response.content
        
    except requests.exceptions.SSLError as e:
        print(f"    SSL-Fehler mit cloudscraper für {pdf_url}: {e}")
        if verify_ssl:
            print("    Fallback: Versuche ohne SSL-Verifikation mit cloudscraper...")
            return download_pdf_with_cloudscraper(pdf_url, verify_ssl=False) # Rekursiver Aufruf mit verify_ssl=False
        # Wenn verify_ssl schon False war, geht es zum nächsten except oder Fallback
        
    except requests.exceptions.HTTPError as e:
        print(f"    HTTP Fehler mit cloudscraper für {pdf_url}: {e.response.status_code} - {e}")
        # if e.response is not None and hasattr(e.response, 'text'):
        #     print(f"Antworttext (erste 200 Zeichen): {e.response.text[:200]}")
    except cloudscraper.exceptions.CloudflareChallengeError as e:
        print(f"    Cloudflare Challenge fehlgeschlagen für {pdf_url}: {e}")
    except requests.exceptions.ConnectionError as e:
        print(f"    Verbindungsfehler mit cloudscraper bei {pdf_url}: {e}")
    except requests.exceptions.Timeout:
        print(f"    Timeout mit cloudscraper beim Versuch, {pdf_url} herunterzuladen.")
    except Exception as e: 
        print(f"    Allgemeiner Fehler mit cloudscraper für {pdf_url}: {type(e).__name__} - {e}")
    
    # Fallback 2: Standard requests mit Session (nur wenn Cloudscraper komplett fehlschlägt oder SSL-Fehler nicht behoben werden konnte)
    print(f"  Fallback zu standard requests für {pdf_url}...")
    return download_pdf_with_requests(pdf_url, verify_ssl=True) # Starte requests-Versuch auch mit verify_ssl=True

def download_pdf_with_requests(pdf_url, verify_ssl=True):
    """Fallback-Methode mit standard requests."""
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
# --- Ende der Download-Funktionen ---




def sanitize_filename(name):
    """Entfernt oder ersetzt ungültige Zeichen für Dateinamen."""
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = name.replace('\n', '_').replace('\r', '')
    return name[:200]

def get_pdf_filename_from_doi(doi):
    """Erstellt einen Dateinamen für das PDF basierend auf der DOI."""
    return sanitize_filename(doi.replace('/', '_')) + ".pdf"

# --- Link-Generierungsfunktionen ---

def generate_arxiv_urls(doi):
    """Generiert ArXiv PDF URLs."""
    urls = []
    # Prüfung, ob DOI ein ArXiv-ID-Format hat (z.B. 2303.10130 oder arxiv.2303.10130)
    arxiv_match = re.match(r'(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)', doi, re.IGNORECASE)
    if arxiv_match:
        arxiv_id = arxiv_match.group(1)
        urls.append(f"https://arxiv.org/pdf/{arxiv_id}.pdf")
        urls.append(f"https://arxiv.org/abs/{arxiv_id}") # Manchmal landet man hier und muss PDF klicken
    # Wenn DOI ein externalId von Arxiv ist (10.48550/arXiv.2303.10130)
    elif 'arxiv' in doi.lower() and doi.startswith("10."): # Typisches Format für DOIs die auf ArXiv verweisen
        try:
            # Extrahiere die ArXiv ID nach dem letzten "/" und entferne "arxiv."
            arxiv_id_part = doi.split('/')[-1].lower().replace('arxiv.','')
            if re.match(r'^\d{4}\.\d{4,5}(?:v\d+)?$', arxiv_id_part):
                 urls.append(f"https://arxiv.org/pdf/{arxiv_id_part}.pdf")
                 urls.append(f"https://arxiv.org/abs/{arxiv_id_part}")
        except Exception:
            pass # Konnte Arxiv ID nicht sicher extrahieren
    return urls

def generate_biorxiv_medrxiv_urls(doi):
    """Generiert bioRxiv/medRxiv PDF URLs."""
    urls = []
    # DOIs für bioRxiv/medRxiv beginnen oft mit 10.1101
    if doi.startswith("10.1101/"):
        doi_suffix = doi.split("10.1101/", 1)[-1]
        # bioRxiv
        urls.append(f"https://www.biorxiv.org/content/10.1101/{doi_suffix}.full.pdf")
        urls.append(f"https://www.biorxiv.org/content/10.1101/{doi_suffix}v1.full.pdf") # explizit Version 1
        urls.append(f"https://www.biorxiv.org/content/{doi}.full-text.pdf") # Anderes Muster
        # medRxiv
        urls.append(f"https://www.medrxiv.org/content/10.1101/{doi_suffix}.full.pdf")
        urls.append(f"https://www.medrxiv.org/content/10.1101/{doi_suffix}v1.full.pdf")
        urls.append(f"https://www.medrxiv.org/content/{doi}.full-text.pdf")
    return urls

def generate_pmc_urls(doi):
    """
    Generiert PubMed Central (PMC) PDF URLs.
    Dies ist vereinfacht. Eine robuste Lösung würde DOI-zu-PMCID-Konvertierung via API nutzen.
    """
    urls = []
    # PMC DOIs sind nicht standardisiert, aber oft sind es Artikel, die auch eine PMCID haben.
    # Wir versuchen hier einen gängigen DOI-Resolver, der zu PMC führen KÖNNTE
    # und hoffen, dass die Seite dann den PDF-Link enthält, den cloudscraper findet.
    # Eine direkte Konvertierung von DOI zu PMCID und dann zum PDF-Link wäre besser.
    # Beispiel: https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/?ids=10.1000/xyz&format=json
    # Fürs Erste versuchen wir, auf die Artikelseite zu gelangen.
    # urls.append(f"https://www.ncbi.nlm.nih.gov/pmc/articles/doi/{doi}/") # Funktioniert nicht direkt
    
    # Wenn die DOI selbst schon eine PMCID zu sein scheint (selten als DOI formatiert, aber man weiß nie)
    pmc_id_match = re.match(r'(?:PMC)?(\d+)', doi, re.IGNORECASE)
    if pmc_id_match:
         pmcid = pmc_id_match.group(1)
         urls.append(f"https://www.ncbi.nlm.nih.gov/pmc/articles/PMC{pmcid}/pdf/")
         urls.append(f"https://www.ncbi.nlm.nih.gov/pmc/articles/PMC{pmcid}/")


    # Für viele Journale, die in PMC sind, ist der DOI-Resolver der beste Weg.
    # Direkte PDF-Links sind schwer ohne die PMCID zu generieren.
    # Wir können aber versuchen, auf die Artikelseite via doi.org zu gelangen und hoffen,
    # dass Cloudscraper den PDF-Link von dort findet.
    # urls.append(f"https://doi.org/{doi}") # Wird später als generischer Fallback hinzugefügt
    return urls


def generate_acm_urls(doi):
    """Generiert ACM Digital Library PDF URLs."""
    urls = []
    urls.append(f"https://dl.acm.org/doi/pdf/{doi}")
    urls.append(f"https://dl.acm.org/doi/epdf/{doi}") # ePDF als Alternative
    urls.append(f"https://dl.acm.org/doi/{doi}") # Artikelseite
    return urls

def generate_springer_urls(doi):
    """Generiert Springer Nature PDF URLs."""
    urls = []
    # SpringerLink und BMC Artikel (oft 10.1007/ oder 10.1186/)
    if doi.startswith("10.1007/") or doi.startswith("10.1186/"):
        urls.append(f"https://link.springer.com/content/pdf/{doi}.pdf")
        urls.append(f"https://link.springer.com/article/{doi}/download/pdf") # Alternatives Muster
        urls.append(f"https://link.springer.com/article/{doi}") # Artikelseite
    # Nature (oft 10.1038/)
    if doi.startswith("10.1038/"):
        urls.append(f"https://www.nature.com/articles/{doi.split('/')[-1]}.pdf")
        urls.append(f"https://www.nature.com/articles/{doi.split('/')[-1]}")
    return urls

def generate_wiley_urls(doi):
    """Generiert Wiley Online Library PDF URLs."""
    urls = []
    if doi.startswith("10.1002/") or doi.startswith("10.1111/"): # Typische Wiley Prefixe
        urls.append(f"https://onlinelibrary.wiley.com/doi/pdfdirect/{doi}") # Direkter PDF-Versuch
        urls.append(f"https://onlinelibrary.wiley.com/doi/pdf/{doi}")
        urls.append(f"https://onlinelibrary.wiley.com/doi/epdf/{doi}")
        urls.append(f"https://onlinelibrary.wiley.com/doi/full/{doi}") # Artikelseite
        urls.append(f"https://onlinelibrary.wiley.com/doi/10.1002/{doi.split('/')[-1]}") # Älteres Muster
    return urls

def generate_ieee_urls(doi):
    """Generiert IEEE Xplore PDF URLs (experimentell)."""
    urls = []
    if doi.startswith("10.1109/"):
        # IEEE ist knifflig, da es oft arnumber braucht.
        # Manchmal ist ein direkter PDF-Link über die DOI möglich, wenn die Metadaten gut sind.
        # Dies ist ein sehr spekulativer Versuch.
        # urls.append(f"https://ieeexplore.ieee.org/stampPDF/getPDF.jsp?tp=&arnumber={doi_suffix_part_if_available}")
        urls.append(f"https://ieeexplore.ieee.org/document/{doi.split('/')[-1]}/") # Artikelseite
        urls.append(f"https://ieeexplore.ieee.org/ielx7/!{doi.replace('/', '!')}.pdf") # Spekulativ
    return urls

def generate_generic_doi_resolver_url(doi):
    """Generiert die Standard doi.org URL."""
    return [f"https://doi.org/{doi}"]

SCI_HUB_DOMAINS = [
    "https://sci-hub.se/", "https://sci-hub.st/", "https://sci-hub.ru/",
    "https://sci-hub.ee/", "https://sci-hub.cat/" # Weitere Domains
]
def generate_scihub_urls(doi):
    """Generiert Sci-Hub URLs."""
    urls = []
    # Nur aktivieren, wenn explizit gewünscht und rechtliche Implikationen verstanden
    # for domain in SCI_HUB_DOMAINS:
    #     urls.append(f"{domain}{doi}")
    return urls


def generate_potential_urls(doi, paper_info_from_json=None):
    """
    Generiert eine Liste potenzieller PDF-URLs für eine gegebene DOI in priorisierter Reihenfolge.
    """
    all_urls = []
    processed_urls = set() # Um Duplikate effizienter zu vermeiden

    def add_urls_if_new(url_list):
        for url_to_add in url_list:
            if url_to_add and url_to_add not in processed_urls:
                all_urls.append(url_to_add)
                processed_urls.add(url_to_add)
                # print(f"    Potenzielle URL hinzugefügt: {url_to_add}") # Debugging

    # 1. Priorität: Direkter PDF-Link aus der JSON-Datei (falls vorhanden)
    if paper_info_from_json and paper_info_from_json.get('pdf_url'):
        pdf_link = paper_info_from_json['pdf_url']
        if pdf_link not in processed_urls: # Nur einmal hinzufügen
            all_urls.append(pdf_link)
            processed_urls.add(pdf_link)
            print(f"    URL aus JSON priorisiert: {pdf_link}")

    # 2. Priorität: Open Access Repositories / Preprint Server
    add_urls_if_new(generate_arxiv_urls(doi))
    add_urls_if_new(generate_biorxiv_medrxiv_urls(doi))
    # PMC ist knifflig direkt, aber wichtig. doi.org Resolver hilft hier oft.
    # add_urls_if_new(generate_pmc_urls(doi)) # Eher als Teil von doi.org behandeln oder mit API

    # 3. Wichtige Verlage / Plattformen
    add_urls_if_new(generate_acm_urls(doi))
    add_urls_if_new(generate_springer_urls(doi))
    add_urls_if_new(generate_wiley_urls(doi))
    # Elsevier ist oft schwer direkt, daher eher über doi.org
    add_urls_if_new(generate_ieee_urls(doi))


    # 4. Generischer DOI-Resolver (oft HTML, aber Cloudscraper kann PDFs finden)
    # Dieser sollte relativ spät kommen, da er oft nicht direkt zum PDF führt.
    add_urls_if_new(generate_generic_doi_resolver_url(doi))

    # 5. Sci-Hub (als letzte Option, wenn aktiviert)
    # add_urls_if_new(generate_scihub_urls(doi)) # Einkommentieren bei Bedarf
            
    if not all_urls and not (paper_info_from_json and paper_info_from_json.get('pdf_url')):
        print(f"    Keine spezifischen URL-Muster für DOI {doi} gefunden, verwende nur generischen Resolver (falls nicht schon vorhanden).")
        add_urls_if_new(generate_generic_doi_resolver_url(doi))


    print(f"    Insgesamt {len(all_urls)} einzigartige potenzielle URLs für DOI {doi} generiert.")
    return all_urls

def main(base_dir):
    print(f"Starte PDF-Download-Prozess im Basisverzeichnis: {base_dir}\n")
    found_author_folders = 0
    total_dois_processed = 0
    total_pdfs_downloaded = 0
    total_pdfs_skipped = 0
    failed_dois = []

    if not os.path.isdir(base_dir):
        print(f"Fehler: Basisverzeichnis '{base_dir}' nicht gefunden.")
        return

    for author_folder_name in os.listdir(base_dir):
        author_folder_path = os.path.join(base_dir, author_folder_name)
        if not os.path.isdir(author_folder_path):
            continue

        found_author_folders += 1
        print(f"Verarbeite Autorenordner: {author_folder_name}")

        doi_file_path = None
        json_file_path = None
        for fname in os.listdir(author_folder_path):
            if fname.endswith("_dois.txt"):
                doi_file_path = os.path.join(author_folder_path, fname)
            elif fname.endswith("_papers.json"):
                json_file_path = os.path.join(author_folder_path, fname)

        if not doi_file_path:
            print(f"  Keine *_dois.txt Datei in {author_folder_name} gefunden. Überspringe.")
            continue
        
        print(f"  DOI-Datei: {os.path.basename(doi_file_path)}")
        if json_file_path:
            print(f"  JSON-Datei: {os.path.basename(json_file_path)}")
        else:
            print(f"  Warnung: Keine *_papers.json Datei in {author_folder_name} gefunden.")

        papers_info_map = {}
        if json_file_path and os.path.exists(json_file_path):
            try:
                with open(json_file_path, 'r', encoding='utf-8') as f:
                    papers_list = json.load(f)
                    for paper_item in papers_list:
                        if paper_item.get('doi'):
                            papers_info_map[paper_item['doi']] = paper_item
            except Exception as e:
                print(f"  Fehler beim Verarbeiten der JSON-Datei {json_file_path}: {e}")
        
        try:
            with open(doi_file_path, 'r', encoding='utf-8') as f:
                dois_to_process = [line.strip() for line in f if line.strip()]
        except Exception as e:
            print(f"  Fehler beim Lesen der DOI-Datei {doi_file_path}: {e}")
            continue

        print(f"  {len(dois_to_process)} DOIs zum Verarbeiten gefunden.")
        dois_in_folder_failed_count = 0

        for idx, doi in enumerate(dois_to_process):
            total_dois_processed += 1
            print(f"\n  Verarbeite DOI {idx+1}/{len(dois_to_process)}: {doi}")
            
            pdf_filename = get_pdf_filename_from_doi(doi)
            pdf_output_path = os.path.join(author_folder_path, pdf_filename)

            if os.path.exists(pdf_output_path) and os.path.getsize(pdf_output_path) > 1000:
                print(f"    PDF '{pdf_filename}' existiert bereits und ist >1KB. Überspringe Download.")
                total_pdfs_skipped +=1
                continue

            paper_info = papers_info_map.get(doi)
            # Hier wird die überarbeitete Funktion aufgerufen
            potential_urls = generate_potential_urls(doi, paper_info) 
            
            if not potential_urls:
                print(f"    Keine potenziellen URLs für DOI {doi} generiert (nach Filterung).")
                failed_dois.append(doi)
                dois_in_folder_failed_count += 1
                continue

            pdf_content = None
            downloaded_from_url = None
            for url_idx, url_attempt in enumerate(potential_urls):
                print(f"    Versuch {url_idx+1}/{len(potential_urls)} mit URL: {url_attempt}")
                pdf_content = download_pdf_with_cloudscraper(url_attempt) 
                
                if pdf_content:
                    downloaded_from_url = url_attempt
                    try:
                        with open(pdf_output_path, 'wb') as pdf_file:
                            pdf_file.write(pdf_content)
                        print(f"    ERFOLGREICH gespeichert: {pdf_output_path} (von {downloaded_from_url})")
                        total_pdfs_downloaded += 1
                        break 
                    except IOError as e:
                        print(f"    Fehler beim Speichern der PDF {pdf_output_path}: {e}")
                        pdf_content = None 
                
                if not pdf_content and url_attempt != potential_urls[-1]:
                     wait_url_retry = random.uniform(2,4) # Kurze Pause zwischen verschiedenen URL-Typen derselben DOI
                     print(f"    URL-Versuch fehlgeschlagen. Nächster URL-Typ in {wait_url_retry:.1f} Sek...")
                     time.sleep(wait_url_retry)

            if not pdf_content:
                print(f"    FEHLGESCHLAGEN: Konnte PDF für DOI {doi} von keiner der URLs herunterladen.")
                failed_dois.append(doi)
                dois_in_folder_failed_count +=1
            
            inter_doi_wait = random.uniform(7,12) # Etwas längere Pause zwischen DOIs
            print(f"    Warte {inter_doi_wait:.1f} Sekunden vor der nächsten DOI...")
            time.sleep(inter_doi_wait)

        print(f"  Verarbeitung für Ordner {author_folder_name} abgeschlossen. {dois_in_folder_failed_count} DOI(s) konnten nicht heruntergeladen werden.")
        time.sleep(random.uniform(3,6)) 

    print("\n--- Zusammenfassung ---")
    print(f"Verarbeitete Autorenordner: {found_author_folders}")
    print(f"Verarbeitete DOIs insgesamt: {total_dois_processed}")
    print(f"Erfolgreich heruntergeladene PDFs: {total_pdfs_downloaded}")
    print(f"Übersprungene PDFs (bereits vorhanden): {total_pdfs_skipped}")
    print(f"Fehlgeschlagene DOI-Downloads: {len(failed_dois)}")
    if failed_dois:
        print("  Fehlgeschlagene DOIs:")
        for fd in failed_dois:
            print(f"    - {fd}")
        with open(os.path.join(base_dir, "_failed_dois.txt"), "w", encoding="utf-8") as f_err:
            for fd in failed_dois:
                f_err.write(f"{fd}\n")
        print(f"  Liste der fehlgeschlagenen DOIs wurde in '{os.path.join(base_dir, '_failed_dois.txt')}' gespeichert.")

    print("PDF-Download-Prozess beendet.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lädt PDFs für DOIs herunter, die in Autorenordnern gespeichert sind.")
    parser.add_argument(
        "base_directory", 
        nargs='?',
        default="autor_dois_ergebnisse", 
        help="Das Basisverzeichnis, das die Autorenordner enthält (Standard: autor_dois_ergebnisse)"
    )
    args = parser.parse_args()
    main(args.base_directory)


