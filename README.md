# Strong Reject: Deanonymizing Reviewers in Scientific Peer Review

Code for my second M.Sc. Cyber Security lab at the University of Bonn (Chair of IT Security).
The question: **do individual writing styles survive a domain shift?** Concretely — can a model
trained on a researcher's formal academic papers identify that same person from an informal
peer review they wrote?

Peer review is a useful test bed because many conferences publish their program committee while
keeping the reviews anonymous, so the candidate author pool is known. If cross-domain
attribution worked reliably there, double-blind review would leak.

The lab report (`Lab_IT_Security_Hartkopf.pdf`) has the full write-up; slides are in
`slides_Lab_IT-Security_Hartkopf.pdf`.

**Results**

| Model | Max sequence length | Accuracy (80-way) |
|---|---|---|
| RoBERTa-large + CNN | 512 | **46.25 %** |
| Longformer-large + CNN | up to 4096 | 45.00 % |
| Random baseline | — | 1.25 % |

46.25 % is a 37-fold improvement over chance, so stylometric signal clearly does cross the
domain boundary — but it is far too unreliable to actually deanonymize anyone. FANOVA
hyper-parameter importance puts maximum input sequence length at 70 % of the performance
variance, and all five optimal trials converged on 512 tokens; Longformer's longer context did
not help. Local stylistic patterns, not document-level context, carry the signal.

## Dataset

No existing peer-review corpus links reviews to reviewer identities *and* to their
publications (PeerRead and MOPRD anonymize reviewers), so the dataset was built from scratch
using [F1000Research](https://f1000research.com), an open-access platform that publishes peer
reviews together with reviewer names and ORCID identifiers.

- 95 reviews collected from the Natural Sciences → Computer and Information Sciences →
  Artificial Intelligence category (2020–2025), 80 of which have a usable publication corpus.
- 376 first-authored papers from those 80 reviewers, collected manually via their ORCID
  profiles (an automated scraper was built first — see `scraper/` — but publisher Cloudflare
  protection and terms of service made it impractical).
- Mean paper corpus per author: 25,014 words. Mean review: 411 words. That length asymmetry is
  the core difficulty of the task.

The dataset itself is **not** published. The reviews and reviewer identities are already
public on F1000Research, but this repository does not redistribute them as a packaged corpus,
and the assembled `authorship_dataset.csv` additionally embeds the full text of 376
third-party papers.

To be clear about intent: the goal was to measure whether stylometric signal survives a domain
shift, which requires ground-truth labels linking reviews to their authors. Open peer review
was the only source that provides them. The study is about the method, not about the
individuals who happen to supply the labels — and the result is that attribution is far too
unreliable to identify anyone.

The pipeline below reconstructs the dataset end to end from F1000Research. `reviews.json` is
the curated review set, with one entry per review holding `review_id`, `review_url`,
`review_status`, `review_text`, `reviewer_expertise` and a `reviewer` object of `name`,
`affiliation` and `orcid`.

## Pipeline

The scripts run in the order below; each stage's output feeds the next.

**1 — Reviews**

- `make_reviews_cleanText.py` — `reviews.json` → `reviews_cleaned.json`. Replaces URLs with
  `LINK`, collapses newlines and whitespace. Shows a preview and asks before writing.

**2 — Reviewer publications**

- `orcidtest.py` — reads `reviews.json`, resolves each reviewer's ORCID against the ORCID public
  API, and writes their DOIs to `author_dois/<Name>_first_author_dois.txt`. First authorship is
  determined from the contributor list, matching either the ORCID path or the credit name;
  name matching tolerates middle initials and middle names. Falls back to
  direct URLs for trusted preprint servers (arXiv, ACL, PMLR, …) when a work has no DOI.
- `make_ordner.py` — creates one output folder per reviewer with an ORCID, ready to be filled
  with their PDFs.
- `SecondStep/avergage_paper_per_author.py` — counts PDFs per author folder; used to check
  collection coverage.

**3 — Paper download (evaluated, then abandoned)**

`scraper/` holds the automated download pipeline. It works, but the reviewers' papers were
spread over 76 publishers with heterogeneous site structures, many behind Cloudflare or
explicitly disallowing automated access, so collection was finished manually.

- `read_DOI_create_scrape_links.py` — DOI lists → candidate PDF URLs.
- `read_categorize_DOI_scrape_Links.py` — same, but picks a strategy per DOI prefix
  (ACM, IEEE, Springer, …) instead of trying every URL pattern.
- `transform_DOI_arXiv.py` — resolves DOIs to arXiv PDFs directly, with a Crossref API lookup
  for preprint versions.
- `selenium_cloudscraper.py` — browser-automation fallback: locates download links via XPath
  over direct PDF URLs, button text and ARIA labels, dismisses cookie banners, and uses
  Cloudscraper against anti-bot measures.

**4 — Text extraction and dataset assembly**

- `LastStep/extract_text_from_PDF.py` — the heaviest piece of preprocessing. Per PDF: extract
  text with PyMuPDF, cut everything before the abstract and everything from the references
  section onward, then filter line by line — boilerplate and copyright notices, tables, figure
  captions, isolated formulas, affiliation blocks, conference metadata, CCS/keyword sections.
  Citations, URLs and DOIs are replaced with a `[SOURCE]` placeholder so they cannot act as
  content-specific shortcuts, and hyphenation across line breaks is rejoined. Output is one
  JSON per author.
- `LastStep/create_Dataset.py` — joins the cleaned paper texts with the matching reviews into
  `authorship_dataset.csv` (`author_name`, `published_papers`, `review`, `label`) and writes
  `author_to_id_mapping.json`. `TARGET_AUTHORS` at the top of the file ships empty and has to
  be filled in once the reviewer set is chosen — it is the subset of reviewers for whom a
  publication corpus was actually collected, and the spelling has to match `REVIEWS_FILE`
  exactly, since that is how a review is matched to its author.
- `LastStep/UTF8_cleaner.py` — normalizes to NFKC and strips zero-width, control and
  replacement characters that break RoBERTa tokenization.

**5 — Dataset inspection**

- `Experiment/Dataset_statistics.py` — word counts per author for reviews and papers; the
  aggregate figures are Table 1 of the report.
- `Experiment/check_Chunk_params.py` → `chunk_length_distribution.png` — token-length
  distribution of the chunks, used to bound the chunk-size search space.

**6 — Model and hyper-parameter search**

- `Archiv/model_code/roberta_CNN_AA_PeerReview_optuna.py` — the main experiment.
- `Archiv/model_code/longformer_CNN_AA_PeerReview_optuna.py` — the extended-context variant.

Architecture: RoBERTa's last four hidden layers are concatenated, passed through 1-D
convolutions with filter sizes 3/4/5 (100 filters each), max-pooled, and fused with a separate
user-style embedding branch before the classification layer.

Because each author has one long paper corpus but only one short review, papers are split into
overlapping sentence chunks — turning a one-shot problem into a many-shot one — with chunk size
and overlap themselves treated as hyper-parameters. Chunks are split 90/10 into train and
validation. Reviews are the held-out test set, kept whole where they fit in the context window
(67.5 % do) and chunked otherwise, with predictions aggregated by majority vote.

Optuna drives the search with a multivariate TPE sampler and a MedianPruner; failed trials
return 0.0 instead of crashing the study, and state is persisted to SQLite so an interrupted
run can resume.

- `Archiv/result_databases/final_optuna_study.db` — 169 RoBERTa trials, best 0.4625.
- `Archiv/result_databases/longformer_optuna_study.db` — 24 Longformer trials.
- `Archiv/result_databases/db.eval.py` — loads a study and prints the trial dataframe and the
  best trial's parameters.

## Running it

```bash
pip install torch transformers datasets optuna scikit-learn pandas numpy nltk \
            pymupdf requests selenium webdriver-manager cloudscraper fake-useragent \
            matplotlib seaborn tqdm
python -c "import nltk; nltk.download('punkt')"
```

```bash
python make_reviews_cleanText.py                    # 1
python orcidtest.py && python make_ordner.py        # 2
# 3 — fill the per-reviewer folders with first-authored PDFs
python LastStep/extract_text_from_PDF.py            # 4
python LastStep/create_Dataset.py
python LastStep/UTF8_cleaner.py
python Archiv/model_code/roberta_CNN_AA_PeerReview_optuna.py   # 6
```

Scripts read and write in the current working directory; a few keep their paths in a config
block at the top. Training needs a GPU — it was run on the University of Bonn HPC cluster
MARVIN (<https://www.hpc.uni-bonn.de/en/systems/marvin>).

## Previous work

This lab builds on my first one, which developed the RoBERTa-CNN architecture and studied
dataset-parameter effects for authorship attribution on darknet forums (72.9 % accuracy over
173 users, without a domain shift):
[Authorship Attribution on Darknet Forum Data](https://github.com/felixhartkopf/darknet-authorship-attribution).

## Licence

MIT, see `LICENSE`. This covers the code only — the reports, slides and referenced
datasets are not MIT-licensed.
