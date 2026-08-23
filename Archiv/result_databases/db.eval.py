import optuna

#  Name anpassen bzgl. der korrekten Studie und der db
study = optuna.load_study(
    study_name="authorship_attribution_study_final",
    storage="sqlite:///final_optuna_study.db"
)

print(study.trials_dataframe())

# Ausgabe der besten Trial und ihrer Parameter
best_trial = study.best_trial
print(f"Beste Trial: {best_trial.number}, Value: {best_trial.value}, Params: {best_trial.params}")
