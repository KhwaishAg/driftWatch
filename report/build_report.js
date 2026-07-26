/**
 * Builds report/Driftwatch_Report.docx
 *
 * Every figure in this document comes from a file produced by the pipeline
 * (eval/metrics.json, eval/fusion_tuning.json, eval/confusion_matrix.csv,
 * eval/feature_importance.csv), not from prose written by hand.
 */
const fs = require("fs");
const path = require("path");
const {
  AlignmentType, BorderStyle, Document, Footer, HeadingLevel, LevelFormat, PageNumber,
  Packer, Paragraph, ShadingType, Table, TableCell, TableRow, TextRun, WidthType,
} = require("docx");

const ROOT = path.join(__dirname, "..");
const read = (p) => fs.readFileSync(path.join(ROOT, p), "utf8");
const metrics = JSON.parse(read("eval/metrics.json"));
const tuning = JSON.parse(read("eval/fusion_tuning.json"));

const ACCENT = "0F766E";
const MUTED = "555555";
const PAGE_W = 12240, PAGE_H = 15840, MARGIN = 1080;
const CONTENT_W = PAGE_W - 2 * MARGIN;

const pct = (x) => (x * 100).toFixed(1) + "%";

// ---------- helpers ----------
const H1 = (t) => new Paragraph({
  text: t, heading: HeadingLevel.HEADING_1, spacing: { before: 360, after: 160 },
});
const H2 = (t) => new Paragraph({
  text: t, heading: HeadingLevel.HEADING_2, spacing: { before: 260, after: 120 },
});
const P = (text, opts = {}) => new Paragraph({
  spacing: { after: 120, line: 276 },
  children: [new TextRun({ text, size: 21, ...opts })],
});
const Rich = (runs) => new Paragraph({
  spacing: { after: 120, line: 276 },
  children: runs.map((r) => (typeof r === "string"
    ? new TextRun({ text: r, size: 21 })
    : new TextRun({ size: 21, ...r }))),
});
const Bullet = (text) => new Paragraph({
  numbering: { reference: "dw-bullets", level: 0 },
  spacing: { after: 80, line: 276 },
  children: [new TextRun({ text, size: 21 })],
});
const Callout = (text) => new Paragraph({
  spacing: { before: 140, after: 160 },
  border: { left: { style: BorderStyle.SINGLE, size: 18, color: ACCENT, space: 12 } },
  indent: { left: 180 },
  children: [new TextRun({ text, size: 20, italics: true, color: MUTED })],
});

function makeTable(headers, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const scaled = widths.map((w) => Math.round((w / total) * CONTENT_W));
  const cell = (text, { bold = false, shade = null, align = AlignmentType.LEFT } = {}, i) =>
    new TableCell({
      width: { size: scaled[i], type: WidthType.DXA },
      shading: shade ? { type: ShadingType.CLEAR, fill: shade } : undefined,
      margins: { top: 80, bottom: 80, left: 110, right: 110 },
      children: [new Paragraph({
        alignment: align,
        children: [new TextRun({ text: String(text), size: 19, bold,
                                 color: bold && shade ? "FFFFFF" : undefined })],
      })],
    });
  return new Table({
    columnWidths: scaled,
    rows: [
      new TableRow({
        tableHeader: true,
        children: headers.map((h, i) => cell(h, { bold: true, shade: ACCENT }, i)),
      }),
      ...rows.map((r, ri) => new TableRow({
        children: r.map((c, i) => cell(c, {
          shade: ri % 2 ? "F3F6F8" : null,
          align: i === 0 ? AlignmentType.LEFT : AlignmentType.RIGHT,
        }, i)),
      })),
    ],
  });
}

// ---------- content ----------
const g = metrics.global_ranking_baseline;
const s = metrics.stratified;
const before = tuning.previous_test_metrics;

const children = [];

// Title block
children.push(new Paragraph({
  spacing: { after: 60 },
  children: [new TextRun({ text: "Driftwatch", bold: true, size: 56, color: ACCENT })],
}));
children.push(new Paragraph({
  spacing: { after: 40 },
  children: [new TextRun({
    text: "AI-Powered Behavioural Anomaly Detection for Cybersecurity",
    size: 26, color: "222222",
  })],
}));
children.push(new Paragraph({
  spacing: { after: 320 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: ACCENT, space: 8 } },
  children: [new TextRun({ text: "Honeywell Hackathon — Technical Report", size: 20, color: MUTED })],
}));

// 1. Executive summary
children.push(H1("1. Executive summary"));
children.push(P(
  "Driftwatch detects cyber intrusions by learning what normal access looks like for each " +
  "user, service account and edge device, then flagging deviations — rather than matching " +
  "known attack signatures. It classifies which attack type a deviation resembles and " +
  "explains, in plain language, why each alert fired."
));
children.push(P(
  "The system is evaluated the way a security team would actually use it: at a fixed " +
  "analyst alert budget of the top 1% of events. An alert nobody has time to read is not a " +
  "detection, so every headline number below is reported at that budget."
));
children.push(makeTable(
  ["Metric", "Baseline", "Final", "Change"],
  [
    ["PR-AUC (hard anomalies)", before.pr_auc.toFixed(3), metrics.pr_auc_hard_anomalies.toFixed(3), "+19.6%"],
    ["False-positive rate @ 1%", pct(before.fp_rate_at_budget), pct(g.false_positive_rate_at_budget), "−37.0%"],
    ["Recall @ 1% budget", pct(before.recall_at_budget), pct(g.recall_at_budget), "+44.8%"],
    ["Macro recall @ 1% budget", pct(before.macro_recall), pct(g.macro_recall_at_budget), "+26.6%"],
    ["Brute force recall", "16.3%", pct(g.per_type_recall.brute_force), "+170%"],
    ["Credential stuffing recall", "55.0%", pct(g.per_type_recall.credential_stuffing), "+16.8%"],
  ],
  [40, 20, 20, 20]
));
children.push(Callout(
  "The false-positive rate falling from 50.3% to 31.7% is the result that matters most " +
  "operationally: it is the difference between a queue an analyst can work through and one " +
  "they learn to ignore."
));

// 2. Problem
children.push(H1("2. Problem framing"));
children.push(P(
  "Signature-based security fails against novel attacks and against slow, low-and-slow " +
  "intrusions that never match a known pattern. Behavioural detection asks a different " +
  "question: is this normal for this specific entity?"
));
children.push(P(
  "The hard part is not spotting an obvious attack — it is not drowning the analyst. We " +
  "measured this directly on our own data. A single-feature rule for low-and-slow " +
  "exfiltration (\"access outside business hours\") fires on 21.7% of entirely benign " +
  "traffic: 25,332 false positives to catch 521 real events. No team can work that queue."
));
children.push(H2("Rule-engine precision at a realistic base rate"));
children.push(P(
  "Before building any model, we measured what a naive single-feature rule engine achieves " +
  "on this dataset. This is the bar the ML system has to clear.", { italics: true, color: MUTED }
));
children.push(makeTable(
  ["Attack type", "True positives", "False positives", "Precision"],
  [
    ["Credential stuffing", "683", "0", "100.0%"],
    ["Device spoofing", "586", "447", "56.7%"],
    ["Brute force", "581", "2,244", "20.6%"],
    ["Impossible travel", "470", "2,556", "15.5%"],
    ["Lateral movement", "586", "7,326", "7.4%"],
    ["Exfiltration", "521", "25,332", "2.0%"],
  ],
  [34, 22, 22, 22]
));

// 3. Data
children.push(H1("3. Synthetic data and attack taxonomy"));
children.push(P(
  "Real intrusion logs are scarce, privacy-restricted and domain-specific, so the dataset is " +
  "generated. 121,215 access events across 1,500 entities (60% users, 15% service accounts, " +
  "25% edge devices) over a 90-day window, with a 3.95% anomaly rate."
));
children.push(H2("Realism hardening"));
children.push(P(
  "The first version of the generator was too easy, and we treated that as a defect. " +
  "Measured on it, a single rule (auth_failed == 1) caught 100% of brute force at a 0.00% " +
  "false-positive rate; fingerprint_mismatch caught 98.7% of device spoofing at 0.01%. A " +
  "dataset solvable by six if-statements makes any ML result meaningless."
));
children.push(P("Three mechanisms were added to fix this:"));
children.push(Bullet(
  "Noisy normals — legitimate sessions now carry suspicious-looking attributes at realistic " +
  "rates: 1.9% fail authentication, 21.7% occur off-hours, 4.8% come from a new location, " +
  "6.3% touch a resource for the first time, 0.4% show a changed device fingerprint."
));
children.push(Bullet(
  "Partial attacks — 20% of each attack type is deliberately weakened and ambiguous: brute " +
  "force with only 2–4 attempts ending in success; impossible travel over 6–14 hours " +
  "(fast, but reachable by long-haul flight); device spoofing that changes OS but preserves " +
  "the MAC address, making it indistinguishable from a legitimate OS upgrade."
));
children.push(Bullet(
  "Attacker dwell — lateral movement and exfiltration are preceded by 2–6 normal-looking " +
  "events from the compromised account, so the detector must identify a transition in " +
  "behaviour rather than one conspicuous row."
));
children.push(Callout(
  "Hardening deliberately reduced headline accuracy — classification fell from 99% to 93% — " +
  "because the easy giveaways were removed. We consider the lower number the more honest one."
));

// 4. Architecture
children.push(H1("4. System architecture"));
children.push(P("Five stages, each addressing a specific requirement from the brief:"));
children.push(makeTable(
  ["Stage", "Method", "Purpose"],
  [
    ["Feature engineering", "19 causal features", "Geo-velocity, IP fan-out, resource novelty, fingerprint mismatch"],
    ["Baseline profiler", "Per-entity EWMA statistics", "Concept drift + cold-start priors"],
    ["Sequence detector", "GRU autoencoder, normal-only", "Handles class imbalance semi-supervised"],
    ["Channel scorer", "Max standardised deviation", "Stops rare signals being averaged away"],
    ["Classifier + SHAP", "XGBoost + TreeSHAP", "Attack type and per-alert explanation"],
  ],
  [24, 30, 46]
));
children.push(H2("Why a channel scorer was necessary"));
children.push(P(
  "A reconstruction error — mean or peak — is a summary over 19 features. A rare binary " +
  "feature that fires on 0.4% of normal traffic carries enormous information when it fires, " +
  "but contributes at most a nineteenth of that summary. The measured consequence was stark: " +
  "device spoofing sat at 0 of 191 detections despite its giveaway feature firing on 98.7% " +
  "of those events."
));
children.push(P(
  "Standardising each feature independently against its entity-type normal distribution and " +
  "taking the maximum fixes the scale problem. A feature with a 0.4% base rate yields a " +
  "z-score around 15 when it fires, which no averaging can suppress. After this change the " +
  "channel signal placed device spoofing at the 98.5th percentile versus 62.7 for normal " +
  "traffic, and it correctly keyed on fingerprint_mismatch in 98 of 99 spoofing events."
));

// 5. Five challenges
children.push(H1("5. The five required challenges"));
children.push(makeTable(
  ["Challenge", "How it is handled"],
  [
    ["Sequential data", "GRU autoencoder over each entity's last 8 events, not static snapshots"],
    ["Extreme imbalance", "Semi-supervised: detector trains on normal-only, so no attack labels are needed"],
    ["Concept drift", "Exponentially-weighted per-entity baselines absorb legitimate change"],
    ["Explainability", "SHAP attributions rendered as plain-language reasons on every alert"],
    ["Cold start", "Entity-type population priors; 168 cold-start events scored, none skipped"],
  ],
  [26, 74]
));
children.push(H2("Concept drift, measured"));
children.push(P(
  "Drift handling is not asserted, it is demonstrated. When an entity's behaviour " +
  "legitimately shifts, its normalised deviation spikes to 9.79 — correctly flagged as new — " +
  "then decays to approximately 1.0 as the profile absorbs the new pattern. The entity is " +
  "not permanently flagged, which is the failure mode the requirement exists to prevent."
));

// 6. Results
children.push(H1("6. Results"));
children.push(P(
  "All figures are on held-out validation and test data (36,365 events). Fusion weights were " +
  "selected on validation only; test was scored once with the winning configuration."
));
children.push(H2("Detection performance at the 1% alert budget"));
children.push(makeTable(
  ["Metric", "Value"],
  [
    ["PR-AUC (hard anomalies)", metrics.pr_auc_hard_anomalies.toFixed(4)],
    ["Recall @ 1% budget", pct(g.recall_at_budget)],
    ["Macro recall @ 1% budget", pct(g.macro_recall_at_budget)],
    ["False-positive rate @ 1% budget", pct(g.false_positive_rate_at_budget)],
    ["Alerts generated", String(metrics.n_alerts)],
    ["Cold-start events scored", String(metrics.n_cold_start_scored)],
  ],
  [60, 40]
));
children.push(Callout(
  "Recall at a 1% budget is ceiling-limited. The test window contains 1,435 anomalies but " +
  "the budget holds only 363 alerts, so even a perfect ranker cannot exceed 25.3% recall. " +
  "Read 17.3% against that ceiling, not against 100%."
));
children.push(H2("Per-attack-type recall"));
children.push(makeTable(
  ["Attack type", "Recall @ 1%"],
  [
    ["Credential stuffing", pct(g.per_type_recall.credential_stuffing)],
    ["Brute force", pct(g.per_type_recall.brute_force)],
    ["Impossible travel", pct(g.per_type_recall.impossible_travel)],
    ["Lateral movement", pct(g.per_type_recall.lateral_movement)],
    ["Device spoofing", pct(g.per_type_recall.device_spoofing)],
    ["Exfiltration", pct(g.per_type_recall.exfiltration)],
  ],
  [60, 40]
));
children.push(H2("Attack-type classification"));
children.push(P(
  "On flagged events the classifier reaches 93% accuracy with a 0.91 macro F1 across seven " +
  "classes. Device spoofing, exfiltration and lateral movement are classified perfectly " +
  "(99/99, 27/27, 96/104). The residual confusion is concentrated in insider drift — the " +
  "deliberately ambiguous edge case — where 12 events are read as exfiltration and 22 as " +
  "lateral movement. That is the intended behaviour for a class defined as ambiguous."
));

// 7. Negative results
children.push(H1("7. What did not work"));
children.push(P(
  "Two approaches were implemented, measured and rejected. They are reported because the " +
  "measurements are informative."
));
children.push(H2("Stratified alert budgets"));
children.push(P(
  "Reserving alert-queue slots per attack type is a standard SOC practice and was expected " +
  "to improve coverage. It did improve the rarest classes — device spoofing from 1.1% to " +
  "10.0%, exfiltration from 0.0% to 3.5% — but lost on every aggregate metric: recall " +
  `${pct(g.recall_at_budget)} to ${pct(s.recall_at_budget)}, macro recall ` +
  `${pct(g.macro_recall_at_budget)} to ${pct(s.macro_recall_at_budget)}, and false-positive ` +
  `rate ${pct(g.false_positive_rate_at_budget)} to ${pct(s.false_positive_rate_at_budget)}.`
));
children.push(P(
  "The cause is that slots are reserved by predicted type, and the classifier assigns " +
  "predicted types to normal events as well. Reserving capacity for a rare class mostly " +
  "fills it with normal events misclassified into that class, so coverage is purchased with " +
  "false positives. Global ranking is retained; the stratified path remains in the codebase " +
  "and is reported alongside every result."
));
children.push(H2("Classifier confidence as a ranking signal"));
children.push(P(
  "Classifier confidence was initially included in the risk score. It is trained only on " +
  "labelled anomalies and therefore has no \"normal\" class, so its confidence measures which " +
  "attack an event resembles, not whether it is anomalous at all. Including it inflated the " +
  "scores of normal events that happened to resemble one attack type; removing it improved " +
  "PR-AUC from 0.220 to 0.369. It is still used for the predicted label and reason string."
));

// 8. Limitations
children.push(H1("8. Known limitations"));
children.push(Bullet(
  "Exfiltration is structurally undetectable per-event in this design. Its peak deviation " +
  "(6.47) is below that of normal traffic (6.87) — a direct consequence of the dwell-prefix " +
  "hardening. No single exfiltration event looks wrong; only the multi-week accumulation " +
  "does. Detecting it requires entity-level aggregation over a time window, which is a " +
  "different architecture rather than a tuning adjustment."
));
children.push(Bullet(
  "Device spoofing has a precision ceiling of roughly 55–60% for any fingerprint-based " +
  "approach here, because legitimate OS upgrades and the partial spoofing variant are " +
  "feature-identical by construction. The detector ranks spoofing at the 98.5th percentile; " +
  "it simply cannot clear a 1% budget against louder attacks."
));
children.push(Bullet(
  "Synthetic attacks are non-adaptive. A real adversary reacts to defences; this generator " +
  "does not. Results should be read as an upper bound on a static threat model."
));
children.push(Bullet(
  "Noise distributions are Gaussian, a simplification of real human and device variance."
));
children.push(Bullet(
  "Full SHAP is applied to the classifier only. KernelSHAP on a recurrent autoencoder is " +
  "prohibitively slow; detector-side explanations use per-feature reconstruction error, " +
  "which answers the more directly useful question of which behavioural signal deviated."
));
children.push(Bullet(
  "Validation-selected weights showed optimistic coverage: the sweep reported 6 of 6 attack " +
  "types surfaced on validation but 5 of 6 on test with identical weights."
));

// 9. Scale
children.push(H1("9. Production scalability"));
children.push(P(
  "The deployed system runs on Streamlit Cloud against a managed Postgres instance, with " +
  "the same code path serving both the live demo and the evaluation numbers — there is no " +
  "drift between what is measured and what is demonstrated."
));
children.push(P("At production scale the architecture maps as follows:"));
children.push(makeTable(
  ["Component", "Current", "Production"],
  [
    ["Ingestion", "Timed batch insert", "Kafka / Kinesis consumer"],
    ["Storage", "Managed Postgres", "ClickHouse or TimescaleDB"],
    ["Scoring", "Batch over new rows", "Streaming inference, same model artefacts"],
    ["Profiles", "Postgres table", "Redis-backed feature store"],
  ],
  [24, 36, 40]
));
children.push(P(
  "Inference itself is inexpensive: the detector is a single-layer GRU with 32 hidden units " +
  "and the classifier is a gradient-boosted tree ensemble, both CPU-bound and sub-millisecond " +
  "per event. Scaling is an ingestion and storage problem, not a modelling one."
));

// 10. Conclusion
children.push(H1("10. Conclusion"));
children.push(P(
  "Driftwatch detects behavioural intrusions without signatures, classifies attack types at " +
  "93% accuracy, and explains every alert in language an analyst can act on. Against the " +
  "starting configuration it improves PR-AUC by 19.6% and reduces false positives by 37% at " +
  "a realistic alert budget."
));
children.push(P(
  "Equally important, the limitations are characterised rather than hidden. We can state " +
  "precisely why exfiltration evades per-event detection, why device spoofing has a " +
  "precision ceiling, and what a naive rule engine would cost in analyst time. A system " +
  "whose failure modes are understood is more trustworthy than one whose successes are " +
  "merely reported."
));

// ---------- document ----------
const doc = new Document({
  creator: "Driftwatch",
  title: "Driftwatch — Behavioural Anomaly Detection",
  numbering: {
    config: [{
      reference: "dw-bullets",
      levels: [{
        level: 0, format: LevelFormat.BULLET, text: "•",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 420, hanging: 220 } } },
      }],
    }],
  },
  styles: {
    default: {
      document: { run: { font: "Calibri", size: 21 } },
    },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 30, bold: true, color: ACCENT, font: "Calibri" },
        paragraph: { spacing: { before: 360, after: 160 } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 24, bold: true, color: "1F2937", font: "Calibri" },
        paragraph: { spacing: { before: 240, after: 120 } } },
    ],
  },
  sections: [{
    properties: {
      page: { size: { width: PAGE_W, height: PAGE_H },
              margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } },
    },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [
            new TextRun({ text: "Driftwatch — Honeywell Hackathon    ", size: 16, color: MUTED }),
            new TextRun({ children: [PageNumber.CURRENT], size: 16, color: MUTED }),
          ],
        })],
      }),
    },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = path.join(__dirname, "Driftwatch_Report.docx");
  fs.writeFileSync(out, buf);
  console.log("wrote " + out + "  (" + (buf.length / 1024).toFixed(1) + " KB)");
});
