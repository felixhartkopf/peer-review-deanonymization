import pandas as pd
from transformers import AutoTokenizer
from nltk.tokenize import sent_tokenize
import nltk
from tqdm import tqdm
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

# --- KONFIGURATION ---
CSV_PATH = "authorship_dataset_cleaned.csv"  # Passe dies an deinen Dateipfad an
MODEL_NAME = "roberta-large"  # Tokenizer des verwendeten Modells
MAX_LENGTH = 512  # Die maximale Sequenzlänge deines Modells

# Lade NLTK-Daten für die Satz-Tokenisierung (einmalig notwendig)
try:
    nltk.data.find('tokenizers/punkt')
except nltk.downloader.DownloadError:
    print("NLTK 'punkt' tokenizer data not found. Downloading...")
    nltk.download('punkt')

# --- FUNKTIONEN ---

def analyze_chunk_settings(df, tokenizer, chunk_size, overlap_size):
    """
    Analysiert eine spezifische Chunk-Einstellung und gibt Statistiken zurück.
    """
    all_token_lengths = []
    
    # Iteriere nur durch die 'published_papers' Spalte
    for text in df['published_papers']:
        if not isinstance(text, str) or not text.strip():
            continue
            
        sentences = sent_tokenize(text)
        
        start_index = 0
        while start_index < len(sentences):
            end_index = start_index + chunk_size
            chunk_sentences = sentences[start_index:end_index]
            chunk_text = " ".join(chunk_sentences)
            
            if chunk_text.strip():
                # Tokenisiere den Chunk, um seine Länge zu bekommen
                # Wichtig: NICHT padden oder truncaten, wir wollen die echte Länge
                tokenized_chunk = tokenizer(chunk_text, add_special_tokens=True)
                all_token_lengths.append(len(tokenized_chunk['input_ids']))
            
            # Gehe zum nächsten Chunk
            step = chunk_size - overlap_size
            if step <= 0: # Verhindere eine Endlosschleife
                step = 1
            start_index += step
            
    if not all_token_lengths:
        return {
            "chunk_size": chunk_size,
            "avg_len": 0,
            "median_len": 0,
            "percent_truncated": 0,
            "num_chunks": 0
        }

    token_lengths = np.array(all_token_lengths)
    
    # Berechne Statistiken
    avg_len = np.mean(token_lengths)
    median_len = np.median(token_lengths)
    # Berechne den Prozentsatz der Chunks, die die MAX_LENGTH überschreiten
    percent_truncated = (np.sum(token_lengths > MAX_LENGTH) / len(token_lengths)) * 100
    
    return {
        "chunk_size": chunk_size,
        "avg_len": avg_len,
        "median_len": median_len,
        "percent_truncated": percent_truncated,
        "num_chunks": len(token_lengths),
        "all_lengths": token_lengths # Für das Plotting
    }

# --- HAUPTSKRIPT ---

print(f"Lade Daten aus '{CSV_PATH}'...")
df = pd.read_csv(CSV_PATH)

print(f"Lade Tokenizer '{MODEL_NAME}'...")
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

# Definiere die zu testenden Chunk-Größen
chunk_sizes_to_test = range(8, 26, 2) # Teste 8, 10, 12, ..., 24 Sätze

results = []
best_setting = None
highest_score = -1

print("\n--- Analysiere verschiedene Chunk-Größen ---")
for size in tqdm(chunk_sizes_to_test, desc="Testing Chunk Sizes"):
    # Setze den Overlap auf ca. 40-50% der Chunk-Größe (eine gängige Heuristik)
    overlap = max(1, int(size * 0.4))
    
    stats = analyze_chunk_settings(df, tokenizer, size, overlap)
    results.append(stats)
    
    # Bewertungslogik: Finde eine gute Balance
    # Wir wollen eine hohe durchschnittliche Länge, aber eine niedrige Truncation-Rate.
    # Score = Durchschnittliche Länge * (1 - (Prozent Abgeschnitten / 100))
    # Chunks mit > 20% Truncation werden stark bestraft
    truncation_penalty = stats["percent_truncated"] * 2 if stats["percent_truncated"] > 10 else stats["percent_truncated"]
    score = stats["avg_len"] * (1 - (truncation_penalty / 100))

    print(
        f"Chunk Size: {size:2d} (Overlap: {overlap:2d}) -> "
        f"Avg Tokens: {stats['avg_len']:.1f}, "
        f"Median Tokens: {stats['median_len']:.1f}, "
        f"Truncated: {stats['percent_truncated']:.1f}% "
        f"-> Score: {score:.1f}"
    )

    if score > highest_score:
        highest_score = score
        best_setting = {
            "CHUNK_SIZE_SENTENCES": size,
            "CHUNK_OVERLAP_SENTENCES": overlap,
            "score": score,
            "stats": stats
        }

print("\n--- Analyse abgeschlossen ---")
print(f"Ziel-Token-Länge (MAX_LENGTH): {MAX_LENGTH}")
print("\nBeste gefundene Einstellung:")
if best_setting:
    print(f"  CHUNK_SIZE_SENTENCES   = {best_setting['CHUNK_SIZE_SENTENCES']}")
    print(f"  CHUNK_OVERLAP_SENTENCES  = {best_setting['CHUNK_OVERLAP_SENTENCES']}")
    print(f"  -> Erreichte durchschnittliche Token-Länge: {best_setting['stats']['avg_len']:.1f}")
    print(f"  -> Anteil abgeschnittener Chunks: {best_setting['stats']['percent_truncated']:.1f}%")
else:
    print("Keine gültige Einstellung gefunden.")

# --- VISUALISIERUNG ---
if best_setting:
    plt.figure(figsize=(12, 7))
    sns.histplot(best_setting['stats']['all_lengths'], bins=50, kde=True)
    plt.axvline(MAX_LENGTH, color='r', linestyle='--', linewidth=2, label=f'MAX_LENGTH = {MAX_LENGTH}')
    plt.axvline(best_setting['stats']['avg_len'], color='g', linestyle=':', linewidth=2, label=f'Avg Length = {best_setting["stats"]["avg_len"]:.1f}')
    plt.title(f'Verteilung der Token-Längen für CHUNK_SIZE = {best_setting["CHUNK_SIZE_SENTENCES"]}')
    plt.xlabel('Anzahl der Tokens pro Chunk')
    plt.ylabel('Anzahl der Chunks')
    plt.legend()
    plt.grid(True, which='both', linestyle='--', linewidth=0.5)
    
    # Speichere den Plot als Datei
    plot_filename = "chunk_length_distribution.png"
    plt.savefig(plot_filename)
    print(f"\nVerteilungs-Plot wurde als '{plot_filename}' gespeichert.")
    plt.show()