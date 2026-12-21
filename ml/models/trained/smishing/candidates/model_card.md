# smishing model card

Source: UCI SMS Spam Collection. Candidates: word_char_tfidf_logistic, word_tfidf_naive_bayes, char_tfidf_calibrated_svm. Best single model by test F1: char_tfidf_calibrated_svm (F1 0.9741). This is a research dataset evaluation and does not establish production performance or future threat generalization.

Thresholds are selected on validation data. See `evaluation_report.json`, `model_comparison.csv`, and `dataset_report.md` for details.
