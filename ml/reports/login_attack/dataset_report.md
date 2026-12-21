# RBA dataset report

The official synthetic RBA CSV was streamed directly from its ZIP archive. Label is the union of `Is Attack IP` and `Is Account Takeover`; both columns are excluded from features. A stable user-ID hash created disjoint 70/15/15 partitions; a 5,000-per-class reservoir cap was applied per split. See `ml/datasets/account_takeover/processed/rba_streaming_report.json` for archive checksum, observed class counts and overlap checks. Data is synthetic and not production evidence.
