import "server-only";
import { cache } from "react";
import { buildAlerts, dataGate, marketParams } from "./alerts";
import { loadSnapshot } from "./snapshot";
import { loadMarket } from "./upbit";

export const loadAll = cache(async () => {
  const { snap, source } = await loadSnapshot();
  const market = await loadMarket(snap.protocol.coins, marketParams(snap)).catch((e) => ({
    ok: false, radar: null, errors: [String(e)], fetchedUtc: new Date().toISOString(), latencyMs: 0,
  }));
  const alerts = buildAlerts(snap, market.radar, market.errors, source);
  const gate = dataGate(market.radar, snap.protocol.coins.length);
  return { snap, source, market, alerts, gate };
});
