# ML implementation report — current checkpoint

## Completed at this checkpoint

- Shared result contract, registry and error-isolated orchestrator for all eight canonical target module IDs.
- Deterministic rules and safe in-process analysis paths for email, QR, URL, file, SMS, call transcript, login events and deepfake media metadata.
- Local QR decoding and shared URL model reuse in QR/email/SMS workflows.
- User-provided PhiUSIIL and UCI SMS corpora were hashed, validated, deduplicated and split. Three candidates were trained for each URL and SMS module; calibration/threshold selection used validation data and final metrics used test data.
- Existing authenticated backend URL analysis remains compatible through the legacy predictor interface.
- SpamAssassin corpora were safely extracted and parsed; they are documented as generic spam/ham examples, not phishing labels.
- CEAS_08 was validated at 39,154 labelled emails; the stored split uses sender-domain grouping and has zero domain overlap. Three candidates were trained on a deterministic balanced 3,000-row subset of the training split. The untouched test split gave the soft-vote ensemble F1 0.9880, precision 0.9975, recall 0.9787, and PR-AUC 0.9993. These are historical-corpus results, not evidence of current production performance. Reports and artifacts are saved under `ml/reports/phishing_email/` and `ml/models/trained/phishing/candidates/`.
- The official RBA ZIP was validated and streamed without extraction. Its 9.05 GB CSV member contained about 31 million rows. The split uses a stable user-ID group hash with zero overlap; each train/validation/test split has a balanced capped sample of 10,000 rows. Three candidates were trained and calibrated; the ensemble achieved test F1 0.8489, precision 0.7964, recall 0.9088 and PR-AUC 0.8418. Because data is synthetic and the sample is balanced, these metrics are not deployment estimates.
- The focused target module, URL inference, and backend URL detector suite passed: 29 tests.

## Still incomplete

- No target module is marked `COMPLETED` under the prompt's definition of done.
- Phishing email needs broader training beyond the 3,000-row subset, independent external validation, full API integration, and remaining module tests. Current model inference and explanation smoke checks work.
- QR has payload decoding/rules and shared URL inference, but no independently trained XGBoost/CNN/ViT image candidates.
- Malicious file has static rules but no trained models; the EMBER archive is still absent.
- Fraud call has transcript rules but no audio/transcript ML models or suitable balanced data.
- Login attack has RBA candidate training, calibrated ensemble inference, and a streaming dataset path. It still needs API integration, broader tests and evidence beyond synthetic balanced samples.
- Deepfake has safe signature/metadata checks only; no trained image/audio/video models or modality datasets.
- PyTorch, torchvision and transformers are not installed, so the requested CNN, MobileNetV3, ViT, DistilBERT and recurrent architectures are unavailable locally.
- Full backend endpoint coverage for the remaining seven modules, performance/resource benchmarks, module-specific model cards and complete integration tests remain outstanding.

No untrained module is reported as trained, and no module is marked complete.

## EMBER download instructions

The Elastic EMBER repository's download table lists the direct file URL `https://ember.elastic.co/ember_dataset.tar.bz2`, the expected SHA-256 `a5603de2f34f02ab6e21df7a0f97ec4ac84ddc65caee33fb610093dd6f9e1df9`, and identifies it as 2017 feature version 1. The repository page may show source code rather than starting the large dataset download; use its direct URL.

1. Open [the direct EMBER archive URL](https://ember.elastic.co/ember_dataset.tar.bz2) in a browser.
2. If the browser asks, choose **Save file**. If it starts a download automatically, wait for it to finish (the archive is about 1.6 GB; the extracted data is about 9.2 GB).
3. Move or save the downloaded file, keeping its exact filename, to `CyberGuard\\ml\\datasets\\malicious_file\\raw\\ember_dataset.tar.bz2`.
4. Do not extract it. Tell me when it is there; I will verify the checksum and use safe extraction.

The direct link and checksum come from the official [Elastic EMBER repository download table](https://github.com/elastic/ember#download). If that direct file is unavailable on your network, report the browser error; do not substitute a third-party mirror.
