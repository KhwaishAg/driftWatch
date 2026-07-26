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
const RULE = "aaaaaa";

const bodySize = 24;   // 12pt  — matches the winner's density
const smallSize = 21;  // 10.5pt
const capSize = 18;    // 9pt
const LINE = 280;      // ~1.17 line spacing

function h1(text) {
  return new Paragraph({
    text, heading: HeadingLevel.HEADING_1,
    spacing: { before: 320, after: 120, line: LINE },
    border: { bottom: { color: RULE, space: 3, style: BorderStyle.SINGLE, size: 6 } },
  });
}
function h2(text) {
  return new Paragraph({
    text, heading: HeadingLevel.HEADING_2,
    spacing: { before: 220, after: 70, line: LINE },
  });
}
function p(text, opts = {}) {
  return new Paragraph({
    spacing: { after: 140, line: LINE, ...(opts.spacing || {}) },
    children: [new TextRun({ text, size: bodySize, italics: !!opts.italics })],
  });
}
function caption(text) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 40, after: 120, line: LINE },
    children: [new TextRun({ text, size: capSize, color: GRAY, italics: true })],
  });
}
function bullet(lead, text) {
  const runs = [];
  if (lead) runs.push(new TextRun({ text: lead, bold: true, size: bodySize }));
  runs.push(new TextRun({ text: text || "", size: bodySize }));
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 100, line: LINE },
    children: runs,
  });
}
function numbered(text) {
  return new Paragraph({
    numbering: { reference: "numbers", level: 0 },
    spacing: { after: 90, line: LINE },
    children: [new TextRun({ text, size: bodySize })],
  });
}
function fieldLine(label, value) {
  return new Paragraph({
    spacing: { after: 60, line: LINE },
    children: [
      new TextRun({ text: label + ":  ", bold: true, size: bodySize }),
      new TextRun({ text: value, size: bodySize }),
    ],
  });
}
function cell(text, opts = {}) {
  const c = {
    width: { size: opts.width, type: WidthType.DXA },
    margins: { top: 70, bottom: 70, left: 110, right: 110 },
    children: [new Paragraph({
      spacing: { line: LINE },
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
function pic(dir, file, type, w, h) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 100, after: 0 },
    children: [new ImageRun({
      type, data: fs.readFileSync(dir + "/" + file),
      transformation: { width: w, height: h },
    })],
  });
}
const figure = (f, w, h) => pic(FIGS, f, "png", w, h);
const shot = (f, w, h) => pic(ASSETS, f, "jpg", w, h);

function apa(text) {
  return new Paragraph({
    spacing: { after: 110, line: LINE },
    indent: { left: 400, hanging: 400 },
    children: [new TextRun({ text, size: bodySize })],
  });
}
function link(label, url) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 100, line: LINE },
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
      new TextRun({ text: "Driftwatch  |  Page ", size: 17, color: GRAY }),
      new TextRun({ children: [PageNumber.CURRENT], size: 17, color: GRAY }),
      new TextRun({ text: " of ", size: 17, color: GRAY }),
      new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 17, color: GRAY }),
    ],
  })],
});

const doc = new Document({
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 400, hanging: 280 } } } }] },
      { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 400, hanging: 280 } } } }] },
    ],
  },
  styles: {
    default: {
      document: { run: { font: "Calibri", size: bodySize } },
      heading1: { run: { size: 32, bold: true, color: DARK, font: "Calibri" } },
      heading2: { run: { size: 25, bold: true, color: DARK, font: "Calibri" } },
    },
  },
  sections: [
    {
      properties: { page: { margin: { top: 900, bottom: 900, left: 1080, right: 1080 } } },
      footers: { default: footer },
      children: [
        new Paragraph({
          alignment: AlignmentType.CENTER, spacing: { after: 60 },
          children: [new TextRun({ text: "HONEYWELL", bold: true, size: 26, color: GRAY,
                                   characterSpacing: 60 })],
        }),
        new Paragraph({
          alignment: AlignmentType.CENTER, spacing: { after: 40 },
          children: [new TextRun({ text: "Driftwatch", bold: true, size: 48, color: DARK })],
        }),
        new Paragraph({
          alignment: AlignmentType.CENTER, spacing: { after: 320 },
          children: [new TextRun({
            text: "AI-Powered Behavioural Anomaly Detection for Cybersecurity",
            size: 26, color: GRAY })],
        }),

        fieldLine("Problem Statement ID", "Question 4 QA"),
        fieldLine("Problem Statement Title", "Q4 - Behavioural Anomaly Detection for Cybersecurity"),
        fieldLine("Theme", "Cybersecurity / AI for Threat Detection"),
        fieldLine("PS Category", "Software"),
        fieldLine("Student Name", "Khwaish Agarwala"),
        fieldLine("Student ID", "23BIT0298"),

        h2("Submission Overview"),
        p(
          "Driftwatch learns what normal access looks like for every user, service account and "
          + "edge device, then flags deviations instead of matching known attack signatures. It "
          + "covers seven attack patterns, attaches a plain-language reason to every alert, and "
          + "is evaluated the way a security team would use it - at a fixed top-1% analyst alert "
          + "budget. The full system is built, deployed publicly, and every number below is "
          + "reproducible from the repository."
        ),

        h1("1. Proposed Solution"),
        h2("1.1 Problem Summary"),
        bullet("", "Signature-based security only catches attacks it already knows - it misses novel intrusions and slow, low-and-slow activity."),
        bullet("", "The naive alternative fails the other way: on this project's data, a single-feature rule fires on 21.7% of benign traffic - 25,332 false positives to catch 521 real events."),
        bullet("", "The real constraint is analyst attention, not detection. The useful question is how many of the limited alerts a team actually sees are real, and whether they span attack types."),
        h2("1.2 High-Level Solution"),
        bullet("", "Profile each entity's behavioural rhythm: login hours, locations, resources, session length, command patterns, device fingerprint."),
        bullet("", "Measure deviation with three uncorrelated detectors - a GRU sequence autoencoder, a per-feature deviation scorer, and an Isolation Forest."),
        bullet("", "Fuse them into one risk score and cut at the analyst budget to form the alert queue."),
        bullet("", "Name the attack type with a gradient-boosted classifier, and explain each alert with SHAP (Section 2.5)."),
        h2("1.3 How It Addresses the Problem"),
        bullet("Zero labelled attacks. ", "Trains on normal traffic only - matching organisations where labelled breach data does not exist."),
        bullet("Budget-aware ranking. ", "Output is a queue a team can work in a shift, not a raw threshold."),
        bullet("Explained alerts. ", "Every entry carries a reason, cutting triage time."),
        bullet("Cross-type coverage. ", "Stratified allocation stops one high-volume pattern dominating the queue."),
        bullet("Entity-agnostic. ", "One model core for users, service accounts and edge devices."),
        h2("1.4 Innovation & Uniqueness"),
        bullet("Hardened data, honest numbers. ", "Noisy normals, partial attacks and attacker dwell periods make benign and malicious distributions overlap, as in production."),
        bullet("Three detectors, not one. ", "Each catches attack shapes the others structurally cannot."),
        bullet("Cold start solved explicitly. ", "Entity-type priors blended by evidence weight - 168 events scored this way, zero entities skipped."),
        bullet("Measured, not asserted. ", "Drift adaptation, latency and streaming feasibility all come from scripts in the repository."),
        h2("1.5 Expected Impact"),
        bullet("", "False positives at budget cut from 50.3% to 31.7% - two in three investigated alerts now genuine, rather than one in two."),
        bullet("", "Macro recall up from 17.6% to 22.3%, and 26.5 ms per event on CPU - no GPU, no specialist infrastructure."),

        h1("2. Technical Approach"),
        h2("2.1 Data Sources & Schema"),
        bullet("", "121,215 synthetic access events, 1,500 entities (60% users, 15% service accounts, 25% edge devices), 90-day window."),
        bullet("", "Split chronologically into train / validation / test so no future information leaks backwards into a score."),
        bullet("Schema: ", "entity_id, entity_type, timestamp, source_ip, geo_location, resource_accessed, auth_method, session_duration, command_sequence, device_fingerprint, label."),
        bullet("", "All 8 required behaviours implemented - normal baseline plus 7 attack and edge-case patterns, injected at 0.5-3% per type. Labels withheld at inference."),
        h2("2.2 Technologies & Tools"),
        bullet("Models: ", "PyTorch (GRU autoencoder), XGBoost, scikit-learn (Isolation Forest, channel scorer)."),
        bullet("Explainability: ", "SHAP, plus per-feature reconstruction-error reason strings."),
        bullet("Data: ", "Python, pandas, NumPy; Neon managed Postgres."),
        bullet("Interface: ", "Streamlit, deployed on Streamlit Cloud."),
        h2("2.3 Data Pipeline"),
        numbered("Synthetic generator - causal, time-ordered events with attacks injected at controlled rates."),
        numbered("Feature engineering - 19 entity-scoped behavioural features, strictly backward-looking."),
        numbered("Baseline profiler - per-entity EWMA profile plus entity-type prior for cold start."),
        numbered("Detectors - GRU reconstruction error, Isolation Forest, channel deviation scorer."),
        numbered("Risk fusion - single score; top 1% becomes the analyst alert queue."),
        numbered("Classifier + SHAP - names the attack type, explains the alert, and writes it to Postgres for the dashboard."),

        h2("2.4 Models and Methods"),
        bullet("Baseline profiler. ", "Per-entity EWMA over 19 features; cold-start entities blend an entity-type population prior by evidence weight w = sessions_seen / threshold."),
        bullet("GRU sequence autoencoder. ", "Reconstruction error over each entity's recent event sequence - catches abnormal ordering of otherwise normal actions."),
        bullet("Isolation Forest + channel scorer. ", "Global rarity and single sharply out-of-profile attributes."),
        bullet("Risk fusion. ", "channel 0.5, sequence 0.2 mean + 0.1 peak, isolation 0.2 - weights from a grid search optimising macro recall and cross-type coverage, not a single aggregate metric."),
        bullet("Attack-type classifier. ", "XGBoost, 7 classes, class-balanced, with a RandomForest fallback."),
        figure("architecture.png", 415, 233),
        caption("Figure 1 - End-to-end architecture, from synthetic log generation through fused detection to the analyst dashboard."),

        h2("2.5 Explainability (SHAP)"),
        bullet("Why it matters. ", "An unexplained score is an unusable alert - the analyst still has to reconstruct why it fired."),
        bullet("SHAP on the classifier. ", "Per-alert Shapley attributions show exactly which features drove the predicted attack type, and by how much."),
        bullet("Reason strings for the detector. ", "Per-feature reconstruction error is turned into plain language, e.g. \"flagged due to impossible travel speed + new device fingerprint.\""),
        bullet("Run where it counts. ", "SHAP is computed only on the ~1% of events that become alerts, adding 5.7 ms there rather than to every event."),
        bullet("Surfaced in the product. ", "The Explain page shows the full attribution for any alert; the Alerts queue shows the short reason inline."),
        h2("2.6 Interface & UX"),
        bullet("Dashboard & Alerts. ", "Fleet-wide risk overview, then the ranked, filterable analyst queue at the top-1% budget."),
        bullet("Investigation. ", "Per-entity history plotted against that entity's learned baseline."),
        bullet("Analytics. ", "Live metrics, confusion matrix, feature importances, drift and latency evidence."),
        bullet("Live Demo & Explain. ", "Generate traffic and watch detection run; full SHAP attribution per alert."),

        h1("3. Feasibility and Viability"),
        h2("3.1 Results at a Top-1% Alert Budget"),
        table([3700, 1700, 1600, 1700],
          ["Metric", "Baseline", "Final", "Change"],
          [
            ["PR-AUC (hard anomalies)", "0.366", "0.438", "+19.7%"],
            ["False-positive rate @ budget", "50.3%", "31.7%", "-37.0%"],
            ["Recall @ budget", "11.9%", "17.3%", "+45.4%"],
            ["Macro recall @ budget", "17.6%", "22.3%", "+26.7%"],
            ["Detection latency / event", "unmeasured", "26.5 ms", "32.2 ms w/ SHAP"],
          ]),
        p("363 alerts from 36,365 validation + test events; 168 scored via cold-start priors. "
          + "PR-AUC is used rather than ROC-AUC, which flatters under this class imbalance. "
          + "Per-attack-type recall is shown in Figure 4.",
          { spacing: { before: 160, after: 100, line: LINE } }),

        h2("3.2 Challenges & Risks"),
        bullet("Exfiltration is per-event undetectable by construction. ", "Its signature only emerges in aggregate across days; this needs entity-level aggregation, not a better per-event model."),
        bullet("Device spoofing is precision-capped at ~56-60%. ", "A genuine OS upgrade is feature-identical to a partial spoofing attempt."),
        bullet("Drift adaptation works but is dormant. ", "Deviation peaks at 0.553 and decays to 0.199 as the profile absorbs the new normal; re-weighting it in cost macro recall, so it is kept informational."),
        bullet("Streaming ingestion is not yet built. ", "Ingestion is timed-batch today; the latency below is the evidence that streaming is a wiring change, not a redesign."),

        h2("3.3 Feasibility Analysis"),
        bullet("Built and deployed, not theoretical. ", "The full pipeline runs end to end on Streamlit Cloud against managed Postgres."),
        bullet("CPU-only, measured. ", "26.5 ms per event across six stages; 32.2 ms including SHAP. Isolation Forest, not the GRU, is the bottleneck at 17.3 ms - the deep model is not what limits throughput."),
        bullet("Streaming is feasible now. ", "100 events arriving 50 ms apart were each scored in a mean 28.9 ms without falling behind."),

        h2("3.4 Mitigation Strategies"),
        bullet("", "Replace timed-batch ingestion with a streaming consumer feeding the same scoring code."),
        bullet("", "Add entity-level aggregation for slow attacks such as exfiltration."),
        bullet("", "Profile and swap the Isolation Forest - the cheapest available throughput win."),
        bullet("", "Re-tune fusion weights against real incident data as it becomes available."),

        h1("4. Research & References"),
        apa("[1] P. Malhotra, A. Ramakrishnan, G. Anand, L. Vig, P. Agarwal, and G. Shroff, \u201cLSTM-based encoder-decoder for multi-sensor anomaly detection,\u201d arXiv:1607.00148, 2016. [Online]. Available: https://arxiv.org/abs/1607.00148"),
        apa("[2] S. M. Lundberg and S.-I. Lee, \u201cA unified approach to interpreting model predictions,\u201d in Proc. 31st Int. Conf. Neural Inf. Process. Syst. (NeurIPS), Long Beach, CA, USA, Dec. 2017, pp. 4765-4774."),
        apa("[3] F. T. Liu, K. M. Ting, and Z.-H. Zhou, \u201cIsolation forest,\u201d in Proc. 8th IEEE Int. Conf. Data Mining (ICDM), Pisa, Italy, Dec. 2008, pp. 413-422, doi: 10.1109/ICDM.2008.17."),
        apa("[4] J. Davis and M. Goadrich, \u201cThe relationship between precision-recall and ROC curves,\u201d in Proc. 23rd Int. Conf. Machine Learning (ICML), Pittsburgh, PA, USA, Jun. 2006, pp. 233-240, doi: 10.1145/1143844.1143874."),
        p("All data is synthetic. No real access logs, production systems or personal data were used.",
          { italics: true, spacing: { before: 100, after: 100, line: LINE } }),

        h1("5. Code Snippets & Results"),
        figure("code_fusion.png", 400, 164),
        caption("Figure 2 - Risk fusion: three detector signals, each a percentile of its entity type's normal distribution, blended into one 0-100 score."),
        figure("code_shap.png", 400, 156),
        caption("Figure 3 - Explainability: SHAP attributions on the classifier and per-feature reconstruction error are normalised, combined and rendered as a reason sentence."),
        figure("results_output.png", 400, 180),
        caption("Figure 4 - Pipeline output: headline metrics, per-attack-type recall, and a sample explained alert."),

        h1("6. Prototype for Proposed Model"),
        link("Live application:  ", "https://drift-soc.streamlit.app"),
        link("Source code:  ", "https://github.com/KhwaishAg/driftWatch"),
        bullet("", "Every figure and metric here regenerates from eval/run_pipeline.py, eval/drift_decay_demo.py and eval/streaming_latency_benchmark.py."),
        shot("dashboard.jpg", 405, 196),
        caption("Figure 5 - Dashboard: fleet-wide risk, attack-type distribution and headline counts."),
        shot("alerts.jpg", 405, 196),
        caption("Figure 6 - Alerts: the ranked queue, each entry carrying its attack type, severity and reason."),

      ],
    },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("/tmp/report/Driftwatch_Report.docx", buf);
  console.log("wrote", buf.length, "bytes");
}).catch((e) => { console.error("BUILD FAILED:", e); process.exit(1); });
