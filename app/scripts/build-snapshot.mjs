// Build app/data/snapshot.json from research/kalman_crypto evidence.
// The same JSON is what gets uploaded to the Google Drive "KALMAN App Data" folder;
// the app prefers the Drive copy when Drive credentials are configured.
//
//   node scripts/build-snapshot.mjs                 # fails if research folder missing
//   node scripts/build-snapshot.mjs --if-available  # keeps the committed snapshot if missing
import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.resolve(here, "..");
const research = path.resolve(appDir, "..", "research", "kalman_crypto");
const out = path.join(appDir, "data", "snapshot.json");

if (!fs.existsSync(research)) {
  if (process.argv.includes("--if-available") && fs.existsSync(out)) {
    console.log("research/kalman_crypto not found; keeping committed snapshot");
    process.exit(0);
  }
  console.error("research/kalman_crypto not found at", research);
  process.exit(1);
}

export function parseCsv(text) {
  const rows = [];
  let row = [], field = "", inQ = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQ) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else inQ = false;
      } else field += c;
    } else if (c === '"') inQ = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field); field = "";
      if (row.length > 1 || row[0] !== "") rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  const [head, ...body] = rows;
  return body.map((r) => Object.fromEntries(head.map((h, i) => [h, coerce(r[i])])));
}

function coerce(v) {
  if (v === undefined || v === "") return null;
  if (v === "True") return true;
  if (v === "False") return false;
  const n = Number(v);
  return Number.isFinite(n) && /^-?[\d.eE+-]+$/.test(v) ? n : v;
}

const csv = (f) => parseCsv(fs.readFileSync(path.join(research, "evidence", f), "utf8"));
const json = (f) => JSON.parse(fs.readFileSync(path.join(research, f), "utf8"));
const round = (x, d = 4) => (typeof x === "number" ? Math.round(x * 10 ** d) / 10 ** d : x);
const pick = (o, keys, d) => Object.fromEntries(keys.map((k) => [k, round(o[k], d)]));

const summary = json("docs/summary.json");
const protocol = json("models/grid_g137_protocol.json");

let commit = null;
try {
  commit = execSync("git rev-parse --short HEAD", { cwd: research }).toString().trim();
} catch {}

const RULE_LABEL = {
  target60: "6% 익절", target70: "7% 익절", target80: "8% 익절", target120: "12% 익절",
  target150: "15% 익절", target200: "20% 익절", hold12: "12h 보유", hold24: "24h 보유",
  hold48: "48h 보유", hold72: "72h 보유", hold120: "120h 보유",
  exit_decay: "점수 감쇠 청산", exit_reversal: "반전 청산",
};

const comparison = csv("grid_g137_comparison_results.csv").map((r) =>
  pick(r, ["period", "scenario", "rule", "liq_ret", "profit_krw", "mdd_pct", "annualized_pct", "buys",
    "cycles", "time_sales", "over72_orders", "median_hours", "ending_cost_krw", "peak_cost_krw",
    "average_inventory_pct", "buy_notional_krw", "traded_episodes", "positive_episodes",
    "worst_episode_krw", "top3_share_pct", "ex_top3_contribution_krw", "excess_vs_cash_2pct_krw",
    "excess_vs_cash_3pct_krw", "excess_vs_cash_4pct_krw"], 4));

const g131 = [...csv("grid_g131_core_results.csv"), ...csv("grid_g131_additional_results.csv")].map((r) => ({
  ...pick(r, ["period", "rule", "coins", "liq_ret", "profit", "mdd", "cycles", "buys", "forced",
    "forced_pnl", "episodes", "peak_cost", "ending_cost"], 4),
}));

const fees = Object.fromEntries(
  csv("grid_g146_cash_sensitivity.csv").map((r) => [`${r.period}:${r.rule}`, round(r.fee_krw, 0)]));

const buffer = csv("grid_g153_buffer_results.csv").map((r) =>
  pick(r, ["period", "rule", "scenario", "exchange_cash_krw", "buffer_per_coin_krw", "profit_krw",
    "delta_vs_baseline_krw", "ret_total_pct", "ret_exchange_pct", "mdd_total_pct", "mdd_exchange_pct",
    "buys", "cycles", "cash_rejected_candidates", "cash_blocked_bars", "peak_held_cost_krw",
    "peak_reserved_cash_krw", "same_ledger_as_baseline", "path_required_cash_buffer_0",
    "path_required_cash_buffer_20000", "path_required_cash_buffer_60000",
    "path_required_cash_buffer_120000", "path_required_cash_buffer_240000"], 3));

const funding = csv("grid_g150_funding_sensitivity.csv").map((r) =>
  pick(r, ["period", "rule", "trading_profit", "peak_held_cost", "peak_reserved_cash",
    "minimum_historical_exchange_cash", "blocked_bars_at_1000000", "blocked_bars_at_2000000",
    "blocked_bars_at_3000000", "blocked_bars_at_4000000", "blocked_bars_at_5000000", "bars"], 1));

const timeout = csv("grid_g145_timeout_audit.csv").map((r) =>
  pick(r, ["period", "rule", "buys", "due_orders", "over72_orders", "over72_closed", "over72_still_held",
    "median_age_over72", "max_age_hours", "below_minimum_attempts", "standalone_volume_attempts",
    "delayed_attempts"], 2));

const episodeAudit = csv("grid_g129_episode_audit.csv").map((r) =>
  pick(r, ["rule", "events", "positive", "total_pnl", "top3_pnl", "ex_top3", "cluster_bootstrap_low",
    "cluster_bootstrap_high", "cluster_bootstrap_positive"], 2));

const episodePnl = csv("grid_g154_episode_results.csv")
  .filter((r) => r.scenario === "baseline")
  .map((r) => pick(r, ["period", "rule", "episode", "pnl_krw"], 0));

const rebound = csv("grid_crash_episode_rebound.csv").map((r) =>
  pick(r, ["episode", "last_active", "hours", "r24", "r72", "both_positive"], 4));

const forecast = csv("grid_g97_episode_forecast.csv").map((r) =>
  pick(r, ["episode", "t", "split", "age", "breadth", "med3", "med24", "btc_rel", "volratio", "bounce",
    "r24", "r72", "pred24", "pred72"], 4));

// Historical simulated order ledger (12% target, 450d, strict execution).
const orders = csv("grid_g125_events_full450_strict_target120.csv").map((r) => ({
  coin: r.coin, entry: r.entry, episode: r.episode, exit: r.exit, hours: r.hours,
  timeout: r.timeout, prob: round(r.prob, 4), pnl: round(r.pnl, 1), entry_price: r.entry_price,
  target_price: r.target_price, forced: r.forced_units > 0, closed: !!r.closed,
}));

// Target-reach frequency by horizon from fixed-entry audit (ex-post, not tradable returns)
const horizons = csv("grid_g133_fixed_entry_horizons.csv").filter((r) => r.period === "full450");
const horizonStats = ["12", "24", "48", "72"].map((h) => {
  const v = horizons.map((r) => r[`net${h}`]).filter((x) => typeof x === "number");
  const mean = v.reduce((a, b) => a + b, 0) / v.length;
  return {
    hours: Number(h), n: v.length, mean_net: round(mean, 4),
    positive_share: round(v.filter((x) => x > 0).length / v.length, 4),
    ge6: round(v.filter((x) => x >= 0.06).length / v.length, 4),
    ge12: round(v.filter((x) => x >= 0.12).length / v.length, 4),
  };
});

// Post-entry excursions by coin (G123): further drawdown after entry and 4-6% reach rates (ex-post).
const quant = (xs, q) => {
  const v = [...xs].sort((a, b) => a - b);
  return v.length ? v[Math.min(v.length - 1, Math.floor(q * (v.length - 1)))] : null;
};
const exc = csv("grid_g123_conditional_excursion.csv").filter((r) => r.period === "full450");
const excursion = Object.entries(
  exc.reduce((m, r) => ((m[r.coin] ??= []).push(r), m), {}),
).map(([coin, rs]) => ({
  coin,
  n: rs.length,
  median_after_low: round(quant(rs.map((r) => r.after_low), 0.5), 4),
  p10_after_low: round(quant(rs.map((r) => r.after_low), 0.1), 4),
  median_after_peak: round(quant(rs.map((r) => r.after_peak), 0.5), 4),
  reached6: round(rs.filter((r) => r.reached6).length / rs.length, 4),
  back_to_entry: round(rs.filter((r) => r.back_to_entry).length / rs.length, 4),
  median_close72: round(quant(rs.map((r) => r.close_at_72), 0.5), 4),
}));

// Task registry rows (markdown tables) and model registry
const tasks = [];
let section = "";
for (const line of fs.readFileSync(path.join(research, "docs", "TASK_REGISTRY.md"), "utf8").split(/\r?\n/)) {
  if (line.startsWith("#")) section = line.replace(/^#+\s*/, "");
  const m = line.match(/^\|\s*(G[\d.–-]+[^|]*)\|(.*)\|\s*$/);
  if (m) tasks.push({ section, id: m[1].trim(), cols: m[2].split("|").map((x) => x.trim()) });
}
const models = fs.readdirSync(path.join(research, "models")).filter((f) => f.endsWith(".json")).map((f) => {
  const j = JSON.parse(fs.readFileSync(path.join(research, "models", f), "utf8"));
  return { file: f, version: j.version ?? j.protocol?.version ?? null, n: typeof j.n === "number" ? j.n : null };
});

const docs = fs.readdirSync(path.join(research, "docs")).filter((f) => f.endsWith(".md"));

const snapshot = {
  schema: "kalman-app-snapshot/1",
  generated_utc: new Date().toISOString(),
  source: { repo: "insk1285/KALMAN", path: "research/kalman_crypto", commit },
  status: {
    research_status: summary.research_status,
    historical_cutoff_utc: summary.cutoff_utc,
    actual_exchange_orders: summary.actual_exchange_orders,
    reported_cumulative_executions: summary.reported_cumulative_executions,
    count_note: summary.count_note,
    evidence_csv_files: summary.evidence_csv_files,
    evidence_csv_rows: summary.evidence_csv_rows,
    source_scripts: summary.source_scripts,
    raw_dataset_rows_sum: summary.raw_dataset_rows_sum,
    raw_data_committed: summary.raw_data_committed,
    batches: Object.fromEntries(Object.entries(summary).filter(([k]) => k.startsWith("current_batch_"))),
  },
  protocol: {
    version: protocol.version,
    registered_utc: protocol.registered_utc,
    prospective_start_utc: protocol.prospective_start_utc,
    coins: protocol.coins,
    rules: protocol.rules,
    initial_cash_krw: protocol.initial_cash_krw,
    entry_gap: protocol.entry_gap,
    notional_krw: protocol.notional_krw,
    large_notional_krw: protocol.notional_krw * 2,
    score_floor: protocol.score_floor,
    large_order_score: protocol.large_order_score,
    max_units_per_coin: protocol.max_units_per_coin,
    max_global_units: protocol.max_global_units,
    fee_per_side: protocol.fee_per_side,
    strict_cross: protocol.strict_cross,
    bar_participation: protocol.bar_participation,
    time_exit_hours: protocol.time_exit_hours,
    time_exit_slippage: protocol.time_exit_slippage,
    crash_breadth: protocol.crash_breadth,
    crash_age_hours: protocol.crash_age_hours,
    crash_r24: -0.05,
    crash_r3: -0.02,
    minimum_review_criteria: protocol.minimum_review_criteria,
    historical_omissions: protocol.historical_omissions,
  },
  rule_labels: RULE_LABEL,
  performance: { comparison, g131, fees },
  capital: { buffer, funding, historical_min_cash_krw: 864864 },
  risk: { timeout, episode_audit: episodeAudit, episode_pnl: episodePnl },
  market: { rebound, forecast, horizon_stats: horizonStats, excursion },
  orders: { rule: "target120", period: "full450", rows: orders },
  paper: {
    // Prospective (independent) paper evaluation: filled from the Drive copy once the engine writes it.
    prospective_start_utc: protocol.prospective_start_utc,
    scored_hours: 0,
    accounts: protocol.rules.map((r) => ({ rule: r, cash_krw: protocol.initial_cash_krw, cost_krw: 0,
      realized_krw: 0, open_orders: 0, fills: 0 })),
    open_lots: [],
    updated_utc: null,
  },
  tasks,
  models,
  engine: { file: protocol.engine, engine_sha256: protocol.engine_sha256, model_sha256: protocol.model_sha256 },
  docs: docs.map((f) => ({ name: f, url: `https://github.com/insk1285/KALMAN/blob/main/research/kalman_crypto/docs/${f}` })),
};

fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, JSON.stringify(snapshot));
console.log(`wrote ${path.relative(appDir, out)} (${(fs.statSync(out).size / 1024).toFixed(0)} KB, commit ${commit})`);
