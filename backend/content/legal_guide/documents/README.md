Add one JSON file per curated legal document. Keep each version in source
control and use a new version when the reviewed content changes. The guide
filters out every document that is not explicitly marked `reviewed`.

Required fields:

- `id`, `title`, `language`, `version`, `status`
- `reviewer_role` set to `qualified_ethiopian_legal_reviewer`, and `reviewed_at`
- `jurisdiction` with `level` (`federal` or `regional`) and `region` for regional law
- `source` with `title`, `issuer`, HTTPS `url`, and `document_date` (ISO date or null)
- `provisions` (exact provision labels from the source)
- `topics` and `sections` containing reviewed plain-language text

Each section must have `kind` (`meaning` or `options`), `heading`, and `body`.
Reviewed documents must contain both section kinds. The application returns
these sections verbatim; it does not ask a language model to paraphrase legal
material.
