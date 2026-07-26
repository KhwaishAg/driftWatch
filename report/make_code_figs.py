"""Render syntax-highlighted code snippets + a results panel for the report."""
import os
import subprocess

from pygments import highlight
from pygments.formatters import ImageFormatter
from pygments.lexers import PythonLexer

ROOT = "/sessions/fervent-adoring-ritchie/mnt/HoneyWell/driftwatch"
OUT = os.path.join(ROOT, "report", "figures")
os.makedirs(OUT, exist_ok=True)

FONT = "DejaVu Sans Mono"

FUSION = '''# explain/shap_layer.py — fuse three uncorrelated detectors into one 0-100 risk score
RISK_WEIGHTS = {"seq_mean": 0.2, "seq_peak": 0.1, "channel": 0.5,
                "baseline": 0.0, "iso": 0.2}

def compute_risk_score(seq_percentile, baseline_score=None, iso_score=None,
                       seq_peak_percentile=None, channel_percentile=None):
    w, parts, used = RISK_WEIGHTS, [], []

    # every signal is a percentile of its entity_type's normal training distribution,
    # so the weights above mean what they appear to mean
    parts.append(np.clip(seq_percentile / 100.0, 0, 1));      used.append(w["seq_mean"])
    parts.append(np.clip(seq_peak_percentile / 100.0, 0, 1)); used.append(w["seq_peak"])
    parts.append(np.clip(channel_percentile / 100.0, 0, 1));  used.append(w["channel"])
    parts.append(np.clip(iso_score, 0, 1));                   used.append(w["iso"])

    weights = np.array(used) / np.sum(used)
    return np.clip(np.tensordot(weights, np.vstack(parts), axes=1) * 100, 0, 100)
'''

SHAP = '''# explain/shap_layer.py — turn model attributions into an analyst-readable reason
def explain_batch(self, X, predicted_idx=None, detector_feature_errors=None, top_k=3):
    """Return ranked contributing factors + a plain-language reason sentence."""
    clf_attr = self.classifier_attributions(X, predicted_idx)      # SHAP on XGBoost
    det_attr = self.detector_attributions(detector_feature_errors) # per-feature recon error

    # normalise each source to 0-1 per row before averaging, so neither
    # dominates purely because of scale
    combined = _row_normalize(np.abs(clf_attr)) + _row_normalize(det_attr)

    results = []
    for i in range(len(X)):
        order  = np.argsort(-combined[i])
        ranked = [(FEATURE_COLUMNS[j], float(combined[i][j])) for j in order[:6]]
        results.append({"top_features": ranked[:top_k],
                        "reason": build_reason(ranked, fvals, max_reasons=top_k)})
    return results
'''

RESULTS = '''$ python eval/run_pipeline.py
Loaded 121,215 events / 1,500 entities   (train 84,850 | val 18,182 | test 18,183)
Scoring 36,365 val+test events ...  cold-start via type prior: 168  (0 entities skipped)

=== Detection @ top-1% analyst alert budget (363 alerts) ===
  PR-AUC (hard anomalies)        0.438
  False-positive rate @ budget   31.7%
  Recall @ budget                17.3%
  Macro recall @ budget          22.3%

=== Recall by attack type ===
  credential_stuffing  64.2%      lateral_movement      9.7%
  brute_force          44.0%      device_spoofing       1.1%
  impossible_travel    15.0%      exfiltration          0.0%   (aggregate-only signal)

=== Sample explained alert ===
  usr_00586  credential_stuffing   risk 99  CRITICAL
    reason: flagged due to source IP with 25 accounts in 1h + session length 3.2x
            this entity's norm
'''


def render(code, name, lexer=PythonLexer(), width=118):
    img = highlight(code, lexer, ImageFormatter(
        style="monokai", font_name=FONT, font_size=19,
        line_numbers=False, line_pad=5,
        image_pad=16,
    ))
    path = os.path.join(OUT, name)
    with open(path, "wb") as f:
        f.write(img)
    return path


from pygments.lexers import BashSessionLexer  # noqa: E402

p1 = render(FUSION, "code_fusion.png")
p2 = render(SHAP, "code_shap.png")
p3 = render(RESULTS, "results_output.png", BashSessionLexer())

for p in (p1, p2, p3):
    out = subprocess.run(["python3", "-c",
                          f"from PIL import Image; im=Image.open('{p}'); print(im.size)"],
                         capture_output=True, text=True)
    print(os.path.basename(p), out.stdout.strip())
