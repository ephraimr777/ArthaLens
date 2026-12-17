# ML categorizer: design and honest evaluation

## Goal
Reduce transactions the regex rules leave as **Other**, without silently making things worse.

## Design
- **Model:** char (2-5) + word (1-2) TF-IDF → logistic regression (`class_weight=balanced`). Narrations are normalised
  first (digits, gateway tokens such as `UPI/PHONEPE*/POS`, bank handles removed).
- **Strategy:** *rules first, ML second, human last.* A rule hit is trusted. Otherwise the model suggests its top-3
  with probabilities; only suggestions at or above 0.60 are flagged "confident". Nothing is auto-applied: the
  `/api/ml/review-queue` endpoint lists "Other" debits with suggestions and the user confirms via the existing
  PATCH endpoint, which also feeds `scripts/train_ml.py --db` (corrections weighted 5x).
- **Scope:** debit transactions only. Income, refunds and transfers stay rule-based.

## Evaluation protocol
5-fold `GroupKFold` **by brand**: every test narration belongs to a brand absent from training. This measures
generalisation to unseen merchants, the actual use-case. Rules are scored on the identical narrations.

## Results (synthetic benchmark, 217 brands, 5,425 test narrations)
| System | Accuracy | Macro-F1 | Notes |
|---|---|---|---|
| Existing rules | 50.9% | 57.5% | 42.9% fall through to "Other" |
| ML alone | 42.1% | 43.7% | worse than rules on unseen brands |
| ML, confident only (≥0.60) | 77.5% | n/a | covers 30.1% of narrations |
| **Hybrid (rules → confident ML)** | **56.6%** | **61.0%** | 34.2% left as "Other" (was 42.9%) |

## How to read this
- ML does **not** beat the rules alone. Bare brand names with no descriptive word (e.g. "Zudio") carry no signal
  a text model can learn from 14 examples per category. The gain comes from the hybrid and from abstaining.
- The rules score is partly flattering to them: several benchmark brands are already in the regex list.
- The benchmark is **synthetic** (templated narrations from a brand lexicon). It is a controlled comparison, not
  production accuracy. Real accuracy requires hand-labelled real statements.

## Next steps that would genuinely move the number
1. Collect real labelled narrations via the correction loop; retrain with `--db`.
2. Add merchant-level features (MCC codes, amount bands, time-of-day, recurrence flag).
3. Evaluate on a held-out set of real, hand-labelled statements and report with confidence intervals.
