# Phishing email training report

Three candidates were trained on the CEAS_08 sender-grouped training partition: word/character TF-IDF logistic regression, engineered email features with XGBoost, and calibrated character TF-IDF linear SVM. A deterministic 3,000-row balanced subset was used for fitting. Thresholds were selected from the grouped validation split; final metrics use the untouched grouped test split. The 2008 dataset and reduced training subset limit generalization.
