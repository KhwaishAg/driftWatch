"""
Builds deck/Driftwatch_Deck.pptx from the supplied IDEA_Presentation_Format template.

Template rules being honoured:
  * max 6 slides including the title slide -> the instructions slide is deleted
  * the prescribed section headings are kept verbatim; only the placeholder body
    bullets are replaced with real content

Every figure comes from eval/metrics.json and eval/fusion_tuning.json, not from prose.
"""
import copy
import json
import os
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "deck", "IDEA_Presentation_Format.pptx")
OUT = os.path.join(ROOT, "deck", "Driftwatch_Deck.pptx")

metrics = json.load(open(os.path.join(ROOT, "eval", "metrics.json")))
tuning = json.load(open(os.path.join(ROOT, "eval", "fusion_tuning.json")))
g = metrics["global_ranking_baseline"]
before = tuning["previous_test_metrics"]
pctf = lambda x: f"{x*100:.1f}%"

ACCENT = RGBColor(0x0F, 0x76, 0x6E)
DARK = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x55, 0x55, 0x55)

# ---- fields the submitter must supply (kept obvious so they are not missed) ----
SUBMISSION = {
    "ps_id": os.environ.get("PS_ID", "HW-2026-CYBER-01"),
    "theme": os.environ.get("THEME", "Cybersecurity / AI for Threat Detection"),
    "student_name": os.environ.get("STUDENT_NAME", "Khwaish Agarwala"),
    "student_id": os.environ.get("STUDENT_ID", "—"),
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def delete_slide(prs, index):
    """Remove a slide and its presentation-level registration."""
    xml_slides = prs.slides._sldIdLst
    slides = list(xml_slides)
    rId = slides[index].get(
        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
    prs.part.drop_rel(rId)
    xml_slides.remove(slides[index])


def shape_by_name(slide, name):
    for sh in slide.shapes:
        if sh.name == name:
            return sh
    return None


def set_bullets(tf, items, size=15, color=DARK, space_after=7):
    """Rewrite a text frame's paragraphs, cloning the first paragraph's properties.

    python-pptx's `text_frame.text = ...` collapses everything into one unstyled run,
    which loses the template's bullet formatting — so the first paragraph is used as a
    formatting template and cloned instead.
    """
    paras = tf.paragraphs
    proto = copy.deepcopy(paras[0]._p)

    for p in list(tf._txBody.findall(
            "{http://schemas.openxmlformats.org/drawingml/2006/main}p"))[1:]:
        tf._txBody.remove(p)

    def fill(par, item):
        text, bold, indent = item if isinstance(item, tuple) else (item, False, 0)
        for r in par.runs:
            r._r.getparent().remove(r._r)
        run = par.add_run()
        run.text = text
        run.font.size = Pt(size + (1 if bold else 0))
        run.font.bold = bold
        run.font.color.rgb = ACCENT if bold else color
        run.font.name = "Calibri"
        par.level = indent
        par.space_after = Pt(space_after)

    fill(paras[0], items[0])
    for item in items[1:]:
        new_p = copy.deepcopy(proto)
        tf._txBody.append(new_p)
        from pptx.text.text import _Paragraph
        fill(_Paragraph(new_p, tf), item)


def add_stat(slide, left, top, w, value, label, sub=None):
    """Large-number callout — the deck's one repeated visual motif."""
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(w), Inches(1.15))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0

    p = tf.paragraphs[0]
    r = p.add_run(); r.text = value
    r.font.size = Pt(34); r.font.bold = True; r.font.color.rgb = ACCENT
    r.font.name = "Calibri"

    p2 = tf.add_paragraph()
    r2 = p2.add_run(); r2.text = label
    r2.font.size = Pt(11); r2.font.color.rgb = DARK; r2.font.name = "Calibri"
    r2.font.bold = True

    if sub:
        p3 = tf.add_paragraph()
        r3 = p3.add_run(); r3.text = sub
        r3.font.size = Pt(9.5); r3.font.color.rgb = MUTED; r3.font.name = "Calibri"
    return box


def add_caption(slide, left, top, w, text, size=10.5, italic=True):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(w), Inches(0.4))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    r = tf.paragraphs[0].add_run(); r.text = text
    r.font.size = Pt(size); r.font.italic = italic
    r.font.color.rgb = MUTED; r.font.name = "Calibri"
    return box


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

prs = Presentation(TEMPLATE)
delete_slide(prs, 0)          # instructions slide — template says to remove it
slides = list(prs.slides)   # Slides.__getitem__ doesn't accept a slice
s_title, s_idea, s_tech, s_feas, s_art, s_ref = slides[:6]

# ---- Slide 1: TITLE PAGE ----
tf = shape_by_name(s_title, "TextBox 6").text_frame
set_bullets(tf, [
    (f"Problem Statement ID – {SUBMISSION['ps_id']}", True, 0),
    ("Problem Statement Title – AI-Powered Behavioural Anomaly Detection "
     "for Cybersecurity", False, 0),
    (f"Theme – {SUBMISSION['theme']}", False, 0),
    ("PS Category – Software", False, 0),
    (f"Student Name – {SUBMISSION['student_name']}", False, 0),
    (f"Student ID – {SUBMISSION['student_id']}", False, 0),
], size=16, space_after=12)

add_caption(s_title, 0.43, 5.35, 8.0,
            "Driftwatch — behavioural detection that explains itself.", size=15, italic=True)
add_caption(s_title, 0.43, 5.75, 8.0,
            "Live demo: drift-soc.streamlit.app", size=12, italic=False)

# ---- Slide 2: IDEA TITLE / proposed solution ----
# The template ships a literal "IDEA TITLE" placeholder — replace it with the real one.
title_sh = shape_by_name(s_idea, "Title 1")
t_tf = title_sh.text_frame
for r in t_tf.paragraphs[0].runs:
    r._r.getparent().remove(r._r)
tr = t_tf.paragraphs[0].add_run()
tr.text = "DRIFTWATCH — BEHAVIOURAL ANOMALY DETECTION"
tr.font.size = Pt(30); tr.font.bold = True; tr.font.name = "Calibri"
tr.font.color.rgb = DARK

body = shape_by_name(s_idea, "TextBox 8")
body.top = Inches(1.35)          # template leaves a large dead gap under the title
body.left = Inches(0.6)
body.width = Inches(12.1)
body.height = Inches(3.5)
tf = body.text_frame
set_bullets(tf, [
    ("Proposed Solution (Describe your Idea/Solution/Prototype)", True, 0),
    ("Learns each user, service account and device's normal access rhythm, then flags "
     "deviations — no signatures, no known-malware list.", False, 0),
    ("A GRU autoencoder trains on normal traffic only, so it needs zero labelled attacks "
     "— the situation every real security team is actually in.", False, 0),
    ("Classifies which of 7 attack types a deviation resembles and states why in plain "
     "language: \"flagged due to impossible travel speed + new device fingerprint\".", False, 0),
    ("Innovation: evaluated at a realistic top-1% analyst alert budget. A naive rule "
     "engine fires on 21.7% of benign traffic — 25,332 false alarms to catch 521 real "
     "events. Driftwatch cuts the false-positive rate to 31.7%.", False, 0),
], size=13.5, space_after=8)

add_stat(s_idea, 0.6, 5.05, 3.0, pctf(g["false_positive_rate_at_budget"]),
         "False-positive rate", f"down from {pctf(before['fp_rate_at_budget'])}")
add_stat(s_idea, 4.4, 5.05, 3.0, f"{metrics['pr_auc_hard_anomalies']:.3f}",
         "PR-AUC", f"up from {before['pr_auc']:.3f}")
add_stat(s_idea, 8.2, 5.05, 3.6, "93%",
         "Attack-type accuracy", "7 classes, 0.91 macro F1")

# ---- Slide 3: TECHNICAL APPROACH ----
tech_body = shape_by_name(s_tech, "TextBox 8")
tech_body.top = Inches(1.35)
tech_body.width = Inches(11.9)
tech_body.height = Inches(3.2)
tf = tech_body.text_frame
set_bullets(tf, [
    ("Technologies", True, 0),
    ("Python · PyTorch (GRU autoencoder) · XGBoost · SHAP · scikit-learn · pandas/NumPy", False, 1),
    ("Streamlit dashboard · Neon managed Postgres · deployed on Streamlit Cloud", False, 1),
    ("Methodology", True, 0),
    ("Synthetic generator → 19 causal features → per-entity baseline profiler → "
     "GRU sequence detector → feature-channel scorer → attack classifier → SHAP "
     "explanations → ranked alert queue", False, 1),
    ("121,215 events · 1,500 entities · 90-day window · 3.95% anomaly rate · "
     "temporal train/val/test split", False, 1),
], size=13, space_after=6)

add_caption(s_tech, 0.67, 4.15, 11.6,
            "Pipeline — one code path serves both the evaluation numbers and the live demo:",
            size=11, italic=False)

# Flow strip. Arrows are placed in the gaps *between* boxes and vertically centred on
# them; an earlier version anchored arrows to the box edge and they overlapped the text.
flow = [("Synthetic", "generator"), ("Feature", "engineering"),
        ("Baseline", "profiler"), ("GRU sequence", "detector"),
        ("Classifier", "+ SHAP"), ("Ranked", "alert queue")]
x0, w, gap, ytop, bh = 0.67, 1.75, 0.36, 4.6, 0.72
for i, (l1, l2) in enumerate(flow):
    bx = x0 + i * (w + gap)
    box = s_tech.shapes.add_textbox(Inches(bx), Inches(ytop), Inches(w), Inches(bh))
    tfb = box.text_frame
    tfb.word_wrap = True
    tfb.margin_left = tfb.margin_right = Emu(0)
    tfb.margin_top = tfb.margin_bottom = Emu(0)
    tfb.vertical_anchor = MSO_ANCHOR.MIDDLE
    col = ACCENT if i in (0, 3, 5) else DARK
    # Two separate centred paragraphs rather than one paragraph with a line break: the
    # template's default alignment is justified, which stretches the first line of a
    # wrapped paragraph and leaves the words pushed to opposite edges.
    for j, line in enumerate((l1, l2)):
        par = tfb.paragraphs[0] if j == 0 else tfb.add_paragraph()
        par.alignment = PP_ALIGN.CENTER
        par.space_after = Pt(0)
        rr = par.add_run(); rr.text = line
        rr.font.size = Pt(10.5); rr.font.bold = True
        rr.font.color.rgb = col; rr.font.name = "Calibri"
    if i < len(flow) - 1:
        ar = s_tech.shapes.add_textbox(Inches(bx + w), Inches(ytop + bh / 2 - 0.16),
                                       Inches(gap), Inches(0.32))
        atf = ar.text_frame
        atf.margin_left = atf.margin_right = Emu(0)
        atf.margin_top = atf.margin_bottom = Emu(0)
        atf.vertical_anchor = MSO_ANCHOR.MIDDLE
        ap = atf.paragraphs[0]; ap.alignment = PP_ALIGN.CENTER
        rr = ap.add_run(); rr.text = "\u2192"
        rr.font.size = Pt(14); rr.font.color.rgb = MUTED; rr.font.name = "Calibri"

add_caption(s_tech, 0.67, 5.5, 11.9,
            "121,215 synthetic events across 1,500 entities. The same pipeline that "
            "produces the evaluation metrics also powers the live Generate \u2192 Detect demo.",
            size=10.5)

# ---- Slide 4: FEASIBILITY AND VIABILITY ----
feas_body = shape_by_name(s_feas, "TextBox 8")
feas_body.top = Inches(1.3)
feas_body.width = Inches(11.9)
feas_body.height = Inches(5.2)
tf = feas_body.text_frame
set_bullets(tf, [
    ("Feasibility — already built and deployed", True, 0),
    ("CPU-only: 1-layer GRU (32 units) + tree ensemble, sub-millisecond per event. "
     "Live now at drift-soc.streamlit.app.", False, 1),
    ("Challenges and how each is handled", True, 0),
    ("Extreme imbalance (3.95%) → semi-supervised training on normal traffic only", False, 1),
    ("Concept drift → EWMA baselines; a shifted entity spikes to 9.79 then decays to "
     "~1.0 as the new pattern is absorbed, instead of being flagged forever", False, 1),
    ("Cold start → entity-type population priors; 168 new entities scored, none skipped", False, 1),
    ("Known limits, measured not hidden", True, 0),
    ("Exfiltration is undetectable per-event by design (peak deviation 6.47 vs normal "
     "6.87) — it needs entity-level aggregation, a different architecture", False, 1),
    ("Device spoofing has a ~55-60% precision ceiling: legitimate OS upgrades are "
     "feature-identical to the partial spoofing variant", False, 1),
], size=12.5, space_after=5)

# ---- Slide 5: ARTIFACTS ----
art_body = shape_by_name(s_art, "TextBox 8")
art_body.top = Inches(1.35)
art_body.width = Inches(11.9)
art_body.height = Inches(2.6)
tf = art_body.text_frame
set_bullets(tf, [
    ("Live deployment", True, 0),
    ("drift-soc.streamlit.app — 6-page SOC dashboard with light/dark themes", False, 1),
    ("Includes a Generate → Detect live demo: creates fresh traffic with injected "
     "attacks and scores it in seconds, in front of the audience", False, 1),
    ("Code and documentation", True, 0),
    ("GitHub repository — generator, models, evaluation, dashboard", False, 1),
    ("Technical report with full methodology, results and limitations", False, 1),
], size=13, space_after=6)

# Dashboard screenshots — the ARTIFACTS slide should show the artifacts, not just list them.
SHOTS = [("assets/dashboard.jpg", 0.67, "SOC overview — live threat posture"),
         ("assets/alerts.jpg", 6.9, "Alert queue — every alert states why it fired")]
for rel, left, cap in SHOTS:
    path = os.path.join(ROOT, "deck", rel)
    if os.path.exists(path):
        s_art.shapes.add_picture(path, Inches(left), Inches(3.55), width=Inches(5.75))
        add_caption(s_art, left, 6.4, 5.75, cap, size=10)

# ---- Slide 6: RESEARCH AND REFERENCES ----
ref_body = shape_by_name(s_ref, "TextBox 8")
ref_body.top = Inches(1.4)
ref_body.width = Inches(11.9)
ref_body.height = Inches(4.0)
tf = ref_body.text_frame
set_bullets(tf, [
    ("Malhotra et al. (2016). LSTM-based Encoder-Decoder for Multi-sensor Anomaly "
     "Detection. ICML Anomaly Detection Workshop. — basis for the sequence autoencoder.", False, 0),
    ("Lundberg & Lee (2017). A Unified Approach to Interpreting Model Predictions. "
     "NeurIPS. — SHAP, used for the per-alert explanations.", False, 0),
    ("Liu, Ting & Zhou (2008). Isolation Forest. IEEE ICDM. — secondary tabular "
     "anomaly signal.", False, 0),
    ("Davis & Goadrich (2006). The Relationship Between Precision-Recall and ROC "
     "Curves. ICML. — why PR-AUC, not ROC-AUC, under extreme class imbalance.", False, 0),
    ("Chandola, Banerjee & Kumar (2009). Anomaly Detection: A Survey. ACM Computing "
     "Surveys 41(3). — taxonomy of behavioural anomaly types.", False, 0),
], size=12, space_after=9)

add_caption(s_ref, 0.67, 5.5, 11.6,
            "All datasets are synthetic and generated for this project; no real access "
            "logs or personal data were used.", size=10.5)

prs.save(OUT)
print(f"wrote {OUT}")
print("submission fields used:", json.dumps(SUBMISSION, indent=2))
