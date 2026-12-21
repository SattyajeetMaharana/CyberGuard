# ML security and privacy notes

- URL analyzers parse input locally and never fetch destinations. Callers must not treat a parsed URL as safe to open.
- File/media analyzers require a local regular file and enforce configurable size caps. They do not execute file contents or decode deepfake media in the current deterministic implementation.
- Archive scanning checks paths and does not extract archive members.
- Email and message findings retain only bounded evidence snippets or indicators; production adapters should apply organization retention and personal-data policies.
- Authentication results are reported only when corresponding email headers are supplied. No SPF, DKIM, or DMARC network verification is performed.
- Model probabilities are absent until trained artifacts are available and validated. Rule scores are heuristic indicators, not calibrated probabilities.
- Dataset source, licence and provenance must be recorded before ingestion. Do not commit restricted datasets or credentials.
