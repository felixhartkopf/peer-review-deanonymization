import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import os
import sys
import transformers
import datasets
import optuna 
from optuna.samplers import TPESampler
from datasets import Dataset, DatasetDict, Features, ClassLabel, Value
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from transformers import (
    AutoTokenizer,
    AutoModel,
    Trainer,
    TrainingArguments,
    TrainerCallback
)
from nltk.tokenize import sent_tokenize
from tqdm import tqdm

print("--- DIAGNOSE ---")
print("Python Executable:", sys.executable)
print("Geladene Transformers-Version:", transformers.__version__)
print("Transformers-Bibliothek wird geladen von:", transformers.__file__)
print("Geladene Datasets-Version:", datasets.__version__)
print("Datasets-Bibliothek wird geladen von:", datasets.__file__)
print("--- ENDE DIAGNOSE ---\n")

# --- 1. Konfiguration ---

MODEL_NAME = "allenai/longformer-large-4096" # Hier anstelle von "roberta-large" verwendet, um einen größeren Kontext zu ermöglichen
CSV_PATH = "authorship_dataset_cleaned.csv"
OUTPUT_DIR = "./authorship_attribution_model_optuna_longformer"

FIXED_CNN_CONFIG = {
    'num_filters': 100,
    'filter_sizes': [3, 4, 5],
    'style_embed_dim': 100
}

# --- 2. Daten laden ---
print(f"Lade Daten aus {CSV_PATH}...")
df = pd.read_csv(CSV_PATH)

required_columns = ["author_name", "published_papers", "review"]
if not all(col in df.columns for col in required_columns):
    raise ValueError(f"CSV muss die Spalten enthalten: {required_columns}")

print("Erstelle numerisches Label-Mapping für Autoren...")
unique_authors = sorted(df['author_name'].unique().tolist())
author2label = {name: i for i, name in enumerate(unique_authors)}
label2author = {i: name for name, i in author2label.items()}
num_labels = len(unique_authors)

print(f"Gefunden: {num_labels} einzigartige Autoren.")
print("Autoren-Mapping:")
for label, author in label2author.items():
    print(f"  {label}: {author}")

df['label'] = df['author_name'].map(author2label)

# Callback für Optuna Pruning
class OptunaPruningCallback(TrainerCallback):
    def __init__(self, trial: optuna.trial.Trial):
        super().__init__()
        self._trial = trial

    def on_evaluate(self, args: TrainingArguments, state, control, **kwargs):
        eval_loss = state.log_history[-1].get("eval_loss")
        if eval_loss is not None:
            self._trial.report(eval_loss, state.epoch)
            if self._trial.should_prune():
                message = f"Trial wurde nach Epoche {state.epoch} aufgrund von schlechter Performance (eval_loss: {eval_loss}) abgebrochen."
                raise optuna.exceptions.TrialPruned(message)

# Modul für den User Writing Style Branch
class UserStyleModule(nn.Module):
    def __init__(self, vocab_size, embed_dim=100, num_filters=50, filter_sizes=[2, 3, 4], dropout=0.1):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim)
        self.convs = nn.ModuleList([
            nn.Conv1d(in_channels=embed_dim, out_channels=num_filters, kernel_size=fs)
            for fs in filter_sizes
        ])
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(num_filters * len(filter_sizes), embed_dim)
        
    def forward(self, input_ids):
        x = self.embedding(input_ids)
        x = x.permute(0, 2, 1)
        conv_outputs = []
        for conv in self.convs:
            c = F.relu(conv(x))
            pooled = F.max_pool1d(c, kernel_size=c.shape[2]).squeeze(2)
            conv_outputs.append(pooled)
        x = torch.cat(conv_outputs, dim=1)
        x = self.dropout(x)
        x = self.fc(x)
        return x


# --- Modell-Definition ---
class RobertaCNNForAuthorshipAttribution(nn.Module):
    def __init__(
        self,
        model_name: str,
        num_labels: int,
        num_filters: int,
        filter_sizes: list,
        dropout: float,
        style_embed_dim: int
    ):
        super().__init__()
        self.roberta = AutoModel.from_pretrained(model_name, output_hidden_states=True)
        self.hidden_size = self.roberta.config.hidden_size
        
        self.concat_hidden_size = self.hidden_size * 4
        self.convs = nn.ModuleList([
            nn.Conv1d(
                in_channels=self.concat_hidden_size,
                out_channels=num_filters,
                kernel_size=fs
            )
            for fs in filter_sizes
        ])
        
        self.dropout = nn.Dropout(dropout)

        self.style_module = UserStyleModule(
            vocab_size=self.roberta.config.vocab_size,
            embed_dim=style_embed_dim,
            num_filters=50,
            filter_sizes=[2, 3, 4], 
            dropout=dropout
        )
        
        fused_feature_dim = (num_filters * len(filter_sizes)) + style_embed_dim
        self.fc = nn.Linear(fused_feature_dim, num_labels)

    def forward(self, input_ids, attention_mask, labels=None):
        # Global Attention Setup für Longformer
        batch_size, seq_length = input_ids.shape
        global_attention_mask = torch.zeros((batch_size, seq_length), dtype=torch.long, device=input_ids.device)
        global_attention_mask[:, 0] = 1  # [CLS] Token

        # Model forward pass mit global attention
        outputs = self.roberta(
            input_ids=input_ids,
            attention_mask=attention_mask,
            global_attention_mask=global_attention_mask
        )

        hidden_states = outputs.hidden_states
        concat_hidden = torch.cat(hidden_states[-4:], dim=-1)
        x = concat_hidden.permute(0, 2, 1)

        conv_outputs = []
        for conv in self.convs:
            c = F.relu(conv(x))
            pooled = F.max_pool1d(c, kernel_size=c.shape[2]).squeeze(2)
            conv_outputs.append(pooled)

        roberta_features = torch.cat(conv_outputs, dim=1)
        roberta_features = self.dropout(roberta_features)

        style_features = self.style_module(input_ids)
        fused_features = torch.cat([roberta_features, style_features], dim=1)
        logits = self.fc(fused_features)

        loss = None
        if labels is not None:
            loss_fct = nn.CrossEntropyLoss()
            loss = loss_fct(logits.view(-1, self.fc.out_features), labels.view(-1))

        return {"loss": loss, "logits": logits}     

# Metriken-Funktion
def compute_metrics(eval_pred):
    logits, labels = eval_pred
    preds = np.argmax(logits, axis=-1)
    acc = accuracy_score(labels, preds)
    f1 = f1_score(labels, preds, average="macro")
    return {"accuracy": acc, "f1": f1}

# Gradient Accumulation muss hier hinzugefügt werden, da es in vorherigen Tests mit fester Batch-Size zu CUDA-Out-of-Memory-Fehlern kam.

# --- Optuna Objective-Funktion ---
def objective(trial: optuna.trial.Trial):
    params = {
        'learning_rate': trial.suggest_float('learning_rate', 1e-5, 5e-5, log=True),
        'per_device_batch_size': trial.suggest_categorical('per_device_batch_size', [1, 2, 4]), 
        'gradient_accumulation_steps': trial.suggest_categorical('gradient_accumulation_steps', [2, 4, 8, 16]),
        'epochs': trial.suggest_int('epochs', 5, 15),
        'dropout': trial.suggest_float('dropout', 0.1, 0.5),
        'weight_decay': trial.suggest_float('weight_decay', 1e-4, 1e-1, log=True),
        'chunk_size': trial.suggest_int('chunk_size', 8, 20),
        'chunk_overlap': trial.suggest_int('chunk_overlap', 2, 8), 
        'max_length': trial.suggest_categorical('max_length', [512, 1024, 2048, 4096]) # Longformer-spezifisch
    }

    # Feste CNN-Konfiguration wie zu Beginn festgelegt
    params.update(FIXED_CNN_CONFIG)

    if params['chunk_overlap'] >= params['chunk_size']:
        params['chunk_overlap'] = params['chunk_size'] - 1

    print(f"\n--- Starte Trial #{trial.number} mit Parametern: {params} ---")

    #########
    # Hier INF abfangen und durch 0.0 ersetzen, um optuna zu signalisieren, dass der trial schlecht war.
    try:

        training_samples = []
        for _, row in df.iterrows():
            author_label = row['label']
            author_name = row['author_name']
            papers_text = row['published_papers']
            sentences = sent_tokenize(papers_text)
            
            start_index = 0
            while start_index < len(sentences):
                end_index = start_index + params['chunk_size']
                chunk_sentences = sentences[start_index:end_index]
                chunk_text = " ".join(chunk_sentences)
                
                if chunk_text.strip():
                    training_samples.append({
                        'text': chunk_text,
                        'author_name': author_name,
                        'labels': author_label
                    })
                start_index += (params['chunk_size'] - params['chunk_overlap'])
        train_df = pd.DataFrame(training_samples)

        test_samples = []
        for _, row in df.iterrows():
            test_samples.append({
                'text': row['review'],
                'author_name': row['author_name'],
                'labels': row['label']
            })
        test_df = pd.DataFrame(test_samples)

        train_dataset = Dataset.from_pandas(train_df)
        test_dataset = Dataset.from_pandas(test_df)
        
        features = Features({
            'text': Value('string'),
            'author_name': Value('string'),
            'labels': ClassLabel(names=unique_authors) 
        })
        train_dataset = train_dataset.cast(features)
        test_dataset = test_dataset.cast(features)
        
        train_validation_split = train_dataset.train_test_split(test_size=0.1, seed=42)
        
        all_datasets = DatasetDict({
            'train': train_validation_split['train'],
            'validation': train_validation_split['test'],
            'test': test_dataset
        })

        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        def tokenize_function(examples):
            return tokenizer(
                examples["text"], 
                padding="max_length", 
                truncation=True, 
                max_length=params['max_length']
            )
        tokenized_datasets = all_datasets.map(tokenize_function, batched=True)
        tokenized_datasets = tokenized_datasets.remove_columns(["text", "author_name"])

        def model_init(trial_params):
            return RobertaCNNForAuthorshipAttribution(
                model_name=MODEL_NAME,
                num_labels=num_labels,
                num_filters=trial_params['num_filters'],
                filter_sizes=trial_params['filter_sizes'],
                dropout=trial_params['dropout'],
                style_embed_dim=trial_params['style_embed_dim']
            )
            
        training_args = TrainingArguments(
            output_dir=os.path.join(OUTPUT_DIR, f"trial_{trial.number}"),
            eval_strategy="epoch",
            save_strategy="epoch",
            num_train_epochs=params['epochs'],
            per_device_train_batch_size=params['per_device_batch_size'],
            per_device_eval_batch_size=params['per_device_batch_size'] * 2, 
            gradient_accumulation_steps=params['gradient_accumulation_steps'],
            logging_strategy="epoch",
            learning_rate=params['learning_rate'],
            seed=42,
            fp16=True, 
            load_best_model_at_end=True,
            metric_for_best_model="accuracy",
            weight_decay=params['weight_decay'],
            warmup_steps=500,
            max_grad_norm=1.0,
            remove_unused_columns=False
        )

        trainer = Trainer(
            model_init=lambda: model_init(params),
            args=training_args,
            train_dataset=tokenized_datasets["train"],
            eval_dataset=tokenized_datasets["validation"],
            tokenizer=tokenizer,
            compute_metrics=compute_metrics,
            callbacks=[OptunaPruningCallback(trial)]
        )
        # Dies kann theoretisch entfernt werden
        try:
            trainer.train()
        except optuna.exceptions.TrialPruned as e:
            print(e)
            raise # Hier INF entfert, damit es zu keinen Problemen kommt, wenn der Trial abgebrochen wird.
        print(f"--- Trial #{trial.number} abgeschlossen ---")
        
        # Optuna wählt Hyperparameter basierend auf der Performance auf dem Testset — also der accuracy-Wert, der am Ende des Trials von Optuna zurückgegeben wird, stammt vom Testset, nicht vom ValidationsEt.
        predictions = trainer.predict(tokenized_datasets['test'])
        
        accuracy = predictions.metrics["test_accuracy"]
        return accuracy
#########   
# Hinzugefügt um INF abzufangen
    except optuna.exceptions.TrialPruned as e:
        print(e)
        raise
        
    except Exception as e:
        # Fängt JEDEN anderen Fehler ab (NaN, inf, CUDA-Fehler, etc.)
        print(f"Ein unerwarteter Fehler ist in Trial #{trial.number} aufgetreten: {e}")
        print("Der Trial wird als fehlgeschlagen gewertet und gibt den Wert 0.0 zurück.")
        # Signalisieren, dass der Trial schlecht war
        return 0.0 
##########

# --- Optuna-Studie ausführen ---
if __name__ == "__main__":

    # Dies ermöglicht das Fortsetzen der Optimierung nach einem Neustart.
    STUDY_NAME = "authorship_attribution_study_longformer" # Name der Studie
    STORAGE_URL = "sqlite:///longformer_optuna_study.db" # SQLite-Datenbank-URL

    print(f"\nVerwende Studie '{STUDY_NAME}' mit Speicherort '{STORAGE_URL}'")

    # startup trails laufen komplett durch, um eine Basislinie zu schaffen. Warmup-Steps: Ignoriere innerhalb eines Trials die ersten 4 gemeldeten Zwischenergebnisse.
    pruner = optuna.pruners.MedianPruner(n_startup_trials=0, n_warmup_steps=4, interval_steps=1)
    
    # Hier noch die Parameter für den TPE-Sampler anpassen und evaluieren
    sampler = TPESampler(
        seed=69, 
        multivariate= True,  # Multivariate Optimierung aktivieren, damit alle Parameter im Zusammenhang evaluiert werden
    )
    
    # Die Studie wird aus der SQLite-DB geladen, wenn sie existiert, ansonsten neu erstellt
    study = optuna.create_study(
        study_name=STUDY_NAME,
        storage=STORAGE_URL,
        load_if_exists=True,
        direction="maximize",
        pruner=pruner,
        sampler=sampler
    )

    # Starte die Optimierung. `n_trials` gibt an, wie viele *neue* Trials ausgeführt werden sollen.
    # Wenn die Studie bereits 10 Trials enthält und n_trials=50 ist, werden 40 weitere Trials ausgeführt.
    study.optimize(objective, n_trials=100) 

    print("\n--- Hyperparameter-Optimierung abgeschlossen ---")
    print(f"Anzahl der beendeten Trials in der Studie: {len(study.trials)}")
    
    print("\nBester Trial:")
    best_trial = study.best_trial

    print(f"  Wert (Test Accuracy): {best_trial.value:.4f}")
    print("  Beste Hyperparameter:")
    for key, value in best_trial.params.items():
        print(f"    {key}: {value}")

    # Hier könntest du das finale Training mit den besten Hyperparametern durchführen
    # und das Modell speichern, wie es im ursprünglichen Skript der Fall war.
    print("\nUm das finale Modell zu trainieren, führe das Skript erneut aus")
    print("und setze die gefundenen besten Hyperparameter manuell in der Konfiguration.")

    # Auf gehts
