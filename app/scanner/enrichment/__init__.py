"""App card enrichment builders (AE track).

Pure/best-effort helpers that turn already-fetched cluster data (and a few extra
guarded reads) into :class:`app.schemas.app_resources.AppEnrichment`. Nothing
here runs unless ``APP_CARD_ENRICHMENT`` is enabled.
"""
