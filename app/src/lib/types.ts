export type Row = Record<string, number | string | boolean | null>;

export interface PaperAccount {
  rule: string;
  cash_krw: number;
  cost_krw: number;
  realized_krw: number;
  open_orders: number;
  fills: number;
  equity_krw?: number;
  bars?: number;
  mdd_pct?: number;
  liq_ret_pct?: number | null;
  cycles?: number | null;
}

export interface PaperLot {
  rule: string;
  coin: string;
  entry_utc: string;
  entry_price: number;
  qty: number;
  cost_krw: number;
  target_price?: number;
  reason?: string;
  status?: "reserved" | "filled" | "partial" | "cancelled";
  units?: number;
}

/** One paper-engine ledger event (buy admission or exit). */
export interface PaperFill {
  rule: string;
  time: string;
  coin: string;
  side: "buy" | "sell";
  units: number;
  price: number;
  qty: number;
  cash_delta: number;
  pnl: number;
  reason: string;
  entry: string;
  prob?: number;
}

export interface EngineSignal {
  coin: string;
  score: number;
  as_of_utc: string;
  notional_krw?: number;
}

export interface Snapshot {
  schema: string;
  generated_utc: string;
  source: { repo: string; path: string; commit: string | null };
  status: {
    research_status: string;
    historical_cutoff_utc: string;
    actual_exchange_orders: number;
    reported_cumulative_executions: number;
    count_note: string;
    evidence_csv_files: number;
    evidence_csv_rows: number;
    source_scripts: number;
    raw_dataset_rows_sum: number;
    raw_data_committed: boolean;
    batches: Record<string, Row>;
  };
  protocol: {
    version: string;
    registered_utc: string;
    prospective_start_utc: string;
    coins: string[];
    rules: string[];
    initial_cash_krw: number;
    entry_gap: number;
    notional_krw: number;
    large_notional_krw: number;
    score_floor: number;
    large_order_score: number;
    max_units_per_coin: number;
    max_global_units: number;
    fee_per_side: number;
    strict_cross: number;
    bar_participation: number;
    time_exit_hours: number;
    time_exit_slippage: number;
    crash_breadth: number;
    crash_age_hours: number;
    crash_r24: number;
    crash_r3: number;
    minimum_review_criteria: { calendar_days: number; traded_episodes: number; closed_orders: number; note: string };
    historical_omissions: Record<string, string[]>;
  };
  rule_labels: Record<string, string>;
  performance: { comparison: Row[]; g131: Row[]; fees: Record<string, number> };
  capital: { buffer: Row[]; funding: Row[]; historical_min_cash_krw: number };
  risk: { timeout: Row[]; episode_audit: Row[]; episode_pnl: Row[] };
  market: { rebound: Row[]; forecast: Row[]; horizon_stats: Row[]; excursion: Row[] };
  orders: { rule: string; period: string; rows: HistoricalOrder[] };
  paper: {
    prospective_start_utc: string;
    scored_hours: number;
    accounts: PaperAccount[];
    open_lots: PaperLot[];
    signals?: EngineSignal[];
    exchange_cash_krw?: number;
    updated_utc: string | null;
    recent_fills?: PaperFill[];
    capture_end_exclusive_utc?: string;
  };
  tasks: { section: string; id: string; cols: string[] }[];
  models: { file: string; version: string | null; n: number | null }[];
  engine: { file: string; engine_sha256: string; model_sha256: string };
  docs: { name: string; url: string }[];
}

export interface HistoricalOrder {
  coin: string;
  entry: string;
  episode: string;
  exit: string | null;
  hours: number | null;
  timeout: number;
  prob: number;
  pnl: number;
  entry_price: number;
  target_price: number;
  forced: boolean;
  closed: boolean;
}

export interface SlipStats {
  median: number | null;
  p90: number | null;
  max: number | null;
  over_time_exit_share: number | null;
  too_thin: number;
  vs_bid_median: number | null;
}

/** Hourly order-book diagnostics written by research/kalman_forward/books.py. */
export interface BooksSummary {
  schema: string;
  diagnostics_only: true;
  assumptions: { time_exit_slippage_bp: number; strict_cross_bp: number; sizes_krw: number[] };
  snapshots: number;
  first_utc: string | null;
  last_utc: string | null;
  coins: Record<string, {
    n: number;
    spread_bp: { median: number | null; p90: number | null; max: number | null };
    over_strict_share: number | null;
    depth_1pct_krw_median: number | null;
    [k: `sell_slip_${number}`]: SlipStats;
  }>;
}

export interface DataSource {
  kind: "drive" | "bundled";
  detail: string;
  fetched_utc: string;
  error?: string;
  /** Where the paper-engine state came from, and why it fell back if it did. */
  paper?: { kind: "github" | "drive" | "bundled"; detail: string; error?: string };
}
