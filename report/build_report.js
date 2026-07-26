const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, Table, TableRow, TableCell,
  WidthType, ShadingType, AlignmentType, BorderStyle, LevelFormat, Footer, PageNumber,
  ImageRun, ExternalHyperlink,
} = require("docx");

const ASSETS = "/sessions/fervent-adoring-ritchie/mnt/HoneyWell/driftwatch/deck/assets";
const FIGS = "/sessions/fervent-adoring-ritchie/mnt/HoneyWell/driftwatch/report/figures";
const GRAY = "555555";
const DARK = "1a1a1a";
const RULE = "999999";

const bodySize = 22;   // 11pt
const smallSize = 19;  // 9.5pt
const capSize = 17;    // 8.5pt

function h1(text) {
  return new Paragraph({
    text, heading: HeadingLevel.HEADING_1,
    spacing: { before: 240, after: 100 },
    border: { bottom: { color: RULE, space: 2, style: BorderStyle.SINGLE, size: 6 } },
  });
}
function h2(text) {
  return new Paragraph({
    text, heading: HeadingLevel.HEADING_2,
    spacing: { before: 160, after: 60 },
  });
}
function p(text, opts = {}) {
  return new Paragraph({
    spacing: { after: 100, ...(opts.spacing || {}) },
    children: [new TextRun({ text, size: bodySize, italics: !!opts.italics, bold: !!opts.bold })],
  });
}
function caption(text) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 40, after: 140 },
    children: [new TextRun({ text, size: capSize, color: GRAY, italics: true })],
  });
}
function bullet(text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 55 },
    children: [new TextRun({ text, size: bodySize })],
  });
}
function leadBullet(lead, text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 55 },
    children: [
      new TextRun({ text: lead, bold: true, size: bodySize }),
      new TextRun({ text, size: bodySize }),
    ],
  });
}
function numbered(text) {
  return new Paragraph({
    numbering: { reference: "numbers", level: 0 },
    spacing: { after: 55 },
    children: [new TextRun({ text, size: bodySize })],
  });
}
function fieldLine(label, value) {
  return new Paragraph({
    spacing: { after: 30 },
    children: [
      new TextRun({ text: label + ":  ", bold: true, size: bodySize }),
      new TextRun({ text: value, size: bodySize }),
    ],
  });
}
function cell(text, opts = {}) {
  const c = {
    width: { size: opts.width, type: WidthType.DXA },
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({
      children: [new TextRun({
        text, size: smallSize, bold: !!opts.header, color: opts.header ? DARK : "000000",
      })],
    })],
  };
  if (opts.header) c.shading = { type: ShadingType.CLEAR, fill: "EDEDED" };
  return new TableCell(c);
}
function table(widths, headers, data) {
  const headerRow = new TableRow({
    children: headers.map((h, i) => cell(h, { width: widths[i], header: true })),
    tableHeader: true,
  });
  const rows = data.map((r) => new TableRow({
    children: r.map((v, i) => cell(v, { width: widths[i] })),
  }));
  return new Table({
    width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA },
    columnWidths: widths,
    rows: [headerRow, ...rows],
  });
}
function image(file, w, h) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 60, after: 0 },
    children: [new ImageRun({
      type: "jpg",
      data: fs.readFileSync(ASSETS + "/" + file),
      transformation: { width: w, height: h },
    })],
  });
}
function figure(file, w, h) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 60, after: 0 },
    children: [new ImageRun({
      type: "png",
      data: fs.readFileSync(FIGS + "/" + file),
      transformation: { width: w, height: h },
    })],
  });
}
function apa(text) {
  return new Paragraph({
    spacing: { after: 70 },
    indent: { left: 360, hanging: 360 },
    children: [new TextRun({ text, size: bodySize })],
  });
}
function link(label, url) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 55 },
    children: [
      new TextRun({ text: label, bold: true, size: bodySize }),
      new ExternalHyperlink({
        link: url,
        children: [new TextRun({ text: url, size: bodySize, color: "1155CC", underline: {} })],
      }),
    ],
  });
}

const footer = new Footer({
  children: [new Paragraph({
    alignment: AlignmentType.CENTER,
    children: [
      new TextRun({ text: "Driftwatch  |  Page ", size: 16, color: GRAY }),
      new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GRAY }),
      new TextRun({ text: " of ", size: 16, color: GRAY }),
      new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, color: GRAY }),
    ],
  })],
});

const doc = new Document({
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 260 } } } }] },
      { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360, hanging: 260 } } } }] },
    ],
  },
  styles: {
    default: {
      document: { run: { font: "Calibri", size: bodySize } },
      heading1: { run: { size: 30, bold: true, color: DARK, font: "Calibri" } },
      heading2: { run: { size: 23, bold: true, color: DARK, font: "Calibri" } },
    },
  },
  sections: [
    {
      properties: { page: { margin: { top: 700, bottom: 700, left: 900, right: 900 } } },
      footers: { default: footer },
      children: [
        new Paragraph({
          alignment: AlignmentType.CENTER, spacing: { after: 20 },
          children: [new TextRun({ text: "Driftwatch", bold: true, size: 44, color: DARK })],
        }),
        new Paragraph({
          alignment: AlignmentType.CENTER, spacing: { after: 180 },
          children: [new TextRun({
            text: "AI-Powered Behavioural Anomaly Detection for Cybersecurity",
            size: 24, color: GRAY })],
        }),

        fieldLine("Problem Statement ID", "HW-2026-CYBER-01"),
        fieldLine("Problem Statement Title", "AI-Powered Behavioural Anomaly Detection for Cybersecurity"),
        fieldLine("Theme", "Cybersecurity / AI for Threat Detection"),
        fieldLine("PS Category", "Software"),
        fieldLine("Student Name", "Khwaish Agarwala"),
        fieldLine("Student ID", "[ADD YOUR STUDENT ID]"),
        fieldLine("Live Prototype", "https://drift-soc.streamlit.app"),
        fieldLine("Repository", "https://github.com/KhwaishAg/driftWatch"),

        h2("Submission Overview"),
        p(
          "Driftwatch learns what normal access looks like for every user, service account and "
          + "edge device from access-log data, then flags deviations instead of matching known "
          + "attack signatures. It detects seven attack patterns - brute force, credential "
          + "stuffing, impossible travel, lateral movement, device spoofing, exfiltration and "
          + "insider drift - attaches a plain-language reason to every alert, and is evaluated "
          + "the way a real security team would use it: at a fixed top-1% analyst alert budget, "
          + "against a deliberately hardened synthetic dataset built to defeat trivial "
          + "single-feature rules. The complete system - generator, models, evaluation harness "
          + "and a seven-page analyst dashboard - is built, deployed publicly, and every number "
          + "in this report is reproducible from the repository."
        ),

        h1("1. Proposed Solution"),
        h2("1.1 Problem Summary"),
        p(
          "Signature-based security only catches attacks it already knows. It misses novel "
          + "intrusions, and it misses the slow, low-and-slow activity that never trips a fixed "
          + "rule. The naive alternative - thresholding on a single suspicious feature - fails "
          + "in the opposite direction: on this project's own data, a single-feature rule fires "
          + "on 21.7% of entirely benign traffic, producing 25,332 false positives to catch 521 "
          + "real events. No analyst team can work that queue."
        ),
        p(
          "The real constraint is not detection, it is attention. A security team can "
          + "realistically investigate only a small fraction of daily events, so the useful "
          + "question is not “how many attacks can a model flag” but “of the "
          + "limited alerts an analyst will actually see, how many are real, and are they spread "
          + "across attack types or clustered on one easy pattern.” Driftwatch is designed "
          + "and measured against that question throughout."
        ),
        h2("1.2 High-Level Solution"),
        p(
          "Driftwatch profiles the behavioural rhythm of every entity - login hours, locations, "
          + "resources touched, session length, command patterns, device fingerprint - then "
          + "measures how far new activity deviates from that learned profile using three "
          + "complementary and deliberately uncorrelated signals: a GRU sequence autoencoder "
          + "(catches an abnormal ordering of otherwise normal actions), a per-feature deviation "
          + "scorer (catches a single sharply out-of-profile attribute), and an Isolation Forest "
          + "(catches globally rare combinations no single entity profile would flag)."
        ),
        p(
          "Those three are fused into one risk score, the top slice by budget becomes the alert "
          + "queue, a gradient-boosted classifier names which of seven attack patterns each "
          + "deviation most resembles, and SHAP attributions explain why. The analyst receives a "
          + "ranked queue where every entry carries a named attack type, a confidence, and a "
          + "human-readable reason - not an opaque score."
        ),
        h2("1.3 How It Addresses the Problem"),
        leadBullet("Zero labelled attacks required. ",
          "The detector trains only on normal traffic, which matches how real organisations operate - labelled breach data is scarce, and by the time it exists the attack has already succeeded."),
        leadBullet("Budget-aware ranking. ",
          "Alerts are ranked and cut at a realistic top-1% analyst budget rather than a raw threshold, so the output is a queue a team can genuinely work through in a shift."),
        leadBullet("Explanation attached to every alert. ",
          "For example: “flagged due to impossible travel speed + new device fingerprint.” This cuts triage time and makes the model auditable rather than a black box."),
        leadBullet("Coverage across attack types. ",
          "Stratified allocation prevents one high-volume pattern from crowding rarer, higher-severity ones out of the queue entirely."),
        leadBullet("Entity-agnostic. ",
          "The same core applies to human users, service accounts and edge devices, with entity-type population priors handling entities that have no history yet."),
        h2("1.4 Innovation & Uniqueness"),
        leadBullet("Measured on a hardened dataset, not an easy one. ",
          "The generator deliberately injects noisy normals, partial and ambiguous attacks, and attacker dwell periods, so benign and malicious distributions overlap the way they do in production. Most anomaly-detection demos report high numbers on separable toy data; this reports honest numbers on a hard one."),
        leadBullet("Three uncorrelated detectors instead of one. ",
          "Fusing sequence, per-feature and global-rarity signals catches attack shapes that any single detector structurally cannot see."),
        leadBullet("Cold start solved explicitly. ",
          "New entities are scored against an entity-type prior blended in by evidence weight, so a brand-new device is never scored against an empty profile - 168 events were scored this way with zero entities skipped."),
        leadBullet("Honest, measured self-assessment. ",
          "Concept-drift adaptation, per-event latency and streaming feasibility are all measured by scripts in the repository and reported with their limitations stated (Section 3), rather than asserted."),
        h2("1.5 Expected Impact & Benefits"),
        leadBullet("Analyst time recovered. ",
          "Cutting the false-positive rate at budget from 50.3% to 31.7% means roughly two in three investigated alerts are now genuine rather than one in two - a direct reduction in wasted triage effort on the same alert volume."),
        leadBullet("Coverage instead of tunnel vision. ",
          "Macro recall rose from 17.6% to 22.3%, meaning the queue surfaces a spread of attack types rather than repeatedly re-flagging the single easiest pattern."),
        leadBullet("Faster triage per alert. ",
          "A named attack type plus a plain-language reason removes the initial \"why is this here\" step that dominates manual triage."),
        leadBullet("Deployable on commodity hardware. ",
          "26.5 ms per event on CPU means no GPU budget, no specialist infrastructure, and a clear path to real-time operation."),

        h1("2. Technical Approach"),
        h2("2.1 Data Sources & Schema"),
        p(
          "121,215 synthetic access events across 1,500 entities (60% users, 15% service "
          + "accounts, 25% edge devices) spanning a 90-day window, split chronologically into "
          + "train / validation / test so that no future information can leak backwards into a "
          + "score. Schema: entity_id, entity_type, timestamp, source_ip, geo_location, "
          + "resource_accessed, auth_method, session_duration, command_sequence, "
          + "device_fingerprint, label."
        ),
        p(
          "All eight required behaviours are implemented - a normal baseline plus seven attack "
          + "and edge-case patterns - injected at 0.5-3% per type as specified in the brief. "
          + "Ground-truth labels are withheld entirely at inference time and used only for "
          + "evaluation, so the detector is genuinely semi-supervised."
        ),
        h2("2.2 Technologies & Tools"),
        table([2700, 6566],
          ["Layer", "Technology"],
          [
            ["Data & features", "Python, pandas, NumPy - generator + 19 engineered behavioural features"],
            ["Sequence model", "PyTorch - GRU autoencoder over each entity's recent event sequence"],
            ["Statistical models", "scikit-learn - Isolation Forest, per-feature channel scorer"],
            ["Classification", "XGBoost (RandomForest fallback), 7 classes, class-balanced"],
            ["Explainability", "SHAP + per-feature reconstruction-error reason strings"],
            ["Storage & serving", "Neon managed Postgres; Streamlit dashboard on Streamlit Cloud"],
          ]),
        h2("2.3 Data Pipeline"),
        numbered("Synthetic generator produces causal, time-ordered access events with attacks injected at controlled rates."),
        numbered("Feature engineering derives 19 behavioural features per event, entity-scoped and strictly backward-looking."),
        numbered("Baseline profiler builds a per-entity EWMA profile, with an entity-type population prior covering cold start."),
        numbered("GRU sequence detector computes reconstruction error over each entity's recent sequence (mean and peak)."),
        numbered("Isolation Forest and channel scorer add global-rarity and per-feature deviation signals."),
        numbered("Fusion produces a single risk score; the top 1% by score becomes the analyst alert queue."),
        numbered("Classifier names the attack type, and SHAP generates the per-alert explanation."),
        numbered("Alerts are written to Postgres and served through the Streamlit dashboard."),
        h2("2.4 Behavioural Feature Set"),
        p("The 19 engineered features fall into five behavioural families. The strongest contributors by model importance are listed first within each:"),
        table([2400, 6866],
          ["Family", "Features"],
          [
            ["Device & identity", "fingerprint_mismatch, is_new_ip, is_cold_start"],
            ["Network & location", "ip_entity_fanout_1h, geo_velocity_kmh, ip_failure_rate_1h, is_new_geo"],
            ["Access breadth", "n_resources_in_event, resource_novelty, resource_breadth_7d"],
            ["Authentication", "entity_failure_rate_24h, auth_failed"],
            ["Timing & session", "hour_of_day, is_off_hours, hour_deviation, session_duration_sec, duration_zscore, cmd_seq_len, entity_event_count_so_far"],
          ]),
        h2("2.5 Models, Fusion & Cold Start"),
        p(
          "The fused risk score weights the feature-channel deviation at 0.5, GRU reconstruction "
          + "error at 0.2 (mean) + 0.1 (peak), and the Isolation Forest signal at 0.2. These "
          + "weights were not guessed - they come from a grid search (eval/tune_fusion.py) "
          + "optimising for macro recall and cross-type coverage rather than a single aggregate "
          + "metric."
        ),
        p(
          "Cold-start entities are scored against an entity-type population prior, blended in by "
          + "evidence weight w = sessions_seen / cold_start_threshold, so a profile earns "
          + "influence as it accumulates history instead of switching on abruptly. A separate "
          + "EWMA-updated baseline models concept drift; it is implemented, tested and confirmed "
          + "to adapt correctly (Section 3.3), but is deliberately weighted at zero in the fused "
          + "score because re-weighting it in measurably hurt the coverage-first objective."
        ),
        figure("architecture.png", 500, 281),
        caption("Figure 1 - End-to-end system architecture, from synthetic log generation through fused detection to the analyst dashboard."),
        h2("2.6 Interface & UX"),
        p("A seven-page Streamlit application, deployed publicly and used to produce every figure in this report:"),
        leadBullet("Home / Dashboard - ", "fleet-wide risk overview, alert volume and headline detection counts."),
        leadBullet("Alerts - ", "the ranked, filterable analyst queue at the top-1% budget, with attack type and severity."),
        leadBullet("Investigation - ", "per-entity event history plotted directly against that entity's learned baseline."),
        leadBullet("Analytics - ", "live model metrics, confusion matrix, feature importances, plus the drift-decay and latency evidence in Section 3."),
        leadBullet("Live Demo - ", "generate synthetic traffic and watch the full detection pipeline run in seconds."),
        leadBullet("Explain - ", "full SHAP attribution for any individual alert."),
        p("Light and dark themes throughout; no local setup is required to review any of it.",
          { spacing: { before: 20 } }),

        h1("3. Feasibility and Viability"),
        h2("3.1 Headline Results at a Realistic Top-1% Alert Budget"),
        table([4000, 1800, 1700, 1766],
          ["Metric", "Baseline", "Final", "Change"],
          [
            ["PR-AUC (hard anomalies)", "0.366", "0.438", "+19.7%"],
            ["False-positive rate @ budget", "50.3%", "31.7%", "-37.0%"],
            ["Recall @ budget", "11.9%", "17.3%", "+45.4%"],
            ["Macro recall @ budget", "17.6%", "22.3%", "+26.7%"],
            ["Detection latency / event", "unmeasured", "26.5 ms", "32.2 ms with explanation"],
          ]),
        p(
          "363 alerts drawn from 36,365 validation + test events; 168 of them scored via "
          + "cold-start priors with zero entities skipped. PR-AUC is reported rather than "
          + "ROC-AUC because under this degree of class imbalance ROC-AUC looks flattering and "
          + "means very little.",
          { spacing: { before: 70 } }),
        h2("3.2 Detection Coverage by Attack Type"),
        p("Recall at the same 1% budget, broken out per attack type - the numbers that matter for whether the queue is actually useful:"),
        figure("per_type_recall.png", 470, 184),
        caption("Figure 2 - Per-attack-type recall at the top-1% alert budget. Credential stuffing and brute force dominate; exfiltration is structurally invisible per-event (Section 3.3)."),
        h2("3.3 Challenges & Risks - Measured, Not Hidden"),
        leadBullet("Exfiltration is undetectable per-event by construction. ",
          "Its signature only emerges in aggregate across days of volume, so a per-event scorer structurally cannot see it. This needs entity-level aggregation, not a better per-event model."),
        leadBullet("Device spoofing has a ~56-60% precision ceiling. ",
          "A genuine OS or driver upgrade is feature-identical to a partial spoofing attempt, so beyond that point additional recall costs more false positives than it is worth."),
        leadBullet("Concept-drift adaptation works but is currently dormant. ",
          "On a real drifted entity, the deviation score peaks at 0.553 and decays to a 0.199 average as the profile absorbs the new normal - a 36% decay ratio, exactly the intended behaviour. Re-weighting it into the fused score was tested: it improves PR-AUC slightly but costs macro recall (0.223 to 0.216) and raises the false-positive rate, so it was kept informational and surfaced transparently on the Analytics page."),
        leadBullet("Streaming ingestion is not yet built. ",
          "Current ingestion is timed-batch. The measured per-event latency below is the feasibility evidence that a streaming consumer is a wiring change, not a redesign."),
        figure("drift_decay.png", 460, 165),
        caption("Figure 3 - Concept-drift adaptation on a real drifted entity: the deviation score peaks, then decays as the EWMA baseline absorbs the new normal."),
        h2("3.4 Feasibility Analysis & Latency"),
        p(
          "The system is built and deployed, not theoretical - the full pipeline runs end to end "
          + "on Streamlit Cloud against managed Postgres. Per-event detection is CPU-only and "
          + "measured, not assumed, at a mean 26.5 ms across six pipeline stages (32.2 ms "
          + "including SHAP explanation, which is deliberately run only on the ~1% of events that "
          + "become alerts). Isolation Forest, not the GRU, is the real bottleneck at 17.3 ms of "
          + "that 26.5 ms - a useful and non-obvious finding, since it means the deep model is "
          + "not what limits throughput."
        ),
        p(
          "A streaming simulation feeding 100 events at 50 ms intervals scored every one in a "
          + "mean 28.9 ms without ever falling behind arrival, showing that real-time ingestion "
          + "at that rate requires no GPU and no specialist infrastructure."
        ),
        figure("latency.png", 460, 172),
        caption("Figure 4 - Measured per-stage latency for a single event on CPU (eval/streaming_latency_benchmark.py)."),
        h2("3.5 Mitigation & Path to Production"),
        bullet("Replace timed-batch ingestion with a streaming consumer feeding the same, already-fast scoring code - the latency headroom is measured and sufficient."),
        bullet("Add an entity-level aggregation layer for slow attacks such as exfiltration that leave no per-event trace."),
        bullet("Profile and swap the Isolation Forest implementation, since it dominates per-event cost and is the cheapest available throughput win."),
        bullet("Re-run fusion tuning against real incident data as it becomes available, rather than fixed synthetic injection rates."),
        bullet("Keep insider_drift excluded from headline detection metrics and used for false-positive tuning, as an intentionally ambiguous edge case per the brief."),

        h1("4. Research & References"),
        apa("Chandola, V., Banerjee, A., & Kumar, V. (2009). Anomaly detection: A survey. ACM Computing Surveys, 41(3), 1-58. https://doi.org/10.1145/1541880.1541882"),
        apa("Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, 785-794. https://doi.org/10.1145/2939672.2939785"),
        apa("Cho, K., van Merrienboer, B., Gulcehre, C., Bahdanau, D., Bougares, F., Schwenk, H., & Bengio, Y. (2014). Learning phrase representations using RNN encoder-decoder for statistical machine translation. Proceedings of the 2014 Conference on Empirical Methods in Natural Language Processing, 1724-1734. https://doi.org/10.3115/v1/D14-1179"),
        apa("Davis, J., & Goadrich, M. (2006). The relationship between precision-recall and ROC curves. Proceedings of the 23rd International Conference on Machine Learning, 233-240. https://doi.org/10.1145/1143844.1143874"),
        apa("Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation forest. 2008 Eighth IEEE International Conference on Data Mining, 413-422. https://doi.org/10.1109/ICDM.2008.17"),
        apa("Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. Advances in Neural Information Processing Systems, 30, 4765-4774."),
        apa("Malhotra, P., Ramakrishnan, A., Anand, G., Vig, L., Agarwal, P., & Shroff, G. (2016). LSTM-based encoder-decoder for multi-sensor anomaly detection. arXiv. https://arxiv.org/abs/1607.00148"),
        apa("MITRE Corporation. (2024). MITRE ATT&CK enterprise matrix. https://attack.mitre.org/"),
        p("All data used is synthetic. No real access logs, production systems or personal data were involved at any stage.",
          { italics: true, spacing: { before: 50 } }),

        h1("5. Prototype for Proposed Model"),
        link("Live application:  ", "https://drift-soc.streamlit.app"),
        link("Source code:  ", "https://github.com/KhwaishAg/driftWatch"),
        bullet("Reproducibility: every figure and metric in this report regenerates from eval/run_pipeline.py, eval/drift_decay_demo.py and eval/streaming_latency_benchmark.py in that repository."),
        image("dashboard.jpg", 555, 268),
        caption("Figure 5 - Dashboard: fleet-wide risk overview, attack-type distribution and headline detection counts."),
        image("alerts.jpg", 555, 268),
        caption("Figure 6 - Alerts: the ranked analyst queue at the top-1% budget, each entry carrying its attack type, severity and plain-language reason."),
      ],
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("/tmp/report/Driftwatch_Report.docx", buf);
  console.log("wrote", buf.length, "bytes");
}).catch((e) => { console.error("BUILD FAILED:", e); process.exit(1); });
