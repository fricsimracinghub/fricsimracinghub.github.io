// Supabase Edge Function: the next official GT3 and Porsche Cup sessions with iRacing's rain forecast, read from Schedulir (devtrackir.herokuapp.com).
// Schedulir has no documented API, so it is asked as rarely as possible: all visitors share one cached answer (table rain_cache).
// Forecast: at most every 3 minutes. Season plan (tracks, start times): once a day. If Schedulir fails, the last answer stays, with its age in "at".
const SRC = "https://devtrackir.herokuapp.com/api/season_schedule";
// iRacing series ids. They stay the same every season, the season ids do not.
const SERIES: Record<number, [string, string]> = {
  228: ["gt3", "GT Sprint Series"], 444: ["gt3", "GT3 Challenge Fixed"], 596: ["gt3", "GT3 Regional Europe"], 595: ["gt3", "GT3 Regional Americas"],
  594: ["gt3", "GT3 Regional Asia Pacific"], 237: ["gt3", "GT Endurance Series"], 299: ["pcup", "Porsche Cup"], 476: ["pcup", "Porsche Cup Fixed"],
};
const TTL = { live: 180_000, plan: 86_400_000 };
const CORS = { "Access-Control-Allow-Origin": "https://fricsimracinghub.github.io", "Access-Control-Max-Age": "86400" };
const REST = Deno.env.get("SUPABASE_URL") + "/rest/v1/rain_cache", KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const db = async (query: string, init: RequestInit = {}) => {
  const r = await fetch(REST + query, { ...init, headers: { apikey: KEY, Authorization: "Bearer " + KEY, "Content-Type": "application/json", Prefer: "return=representation" } });
  if (!r.ok) throw new Error("Cache " + r.status);
  return r.json();
};
const ago = (ms: number) => encodeURIComponent(new Date(Date.now() - ms).toISOString());
const read = async (path: string) => {
  const r = await fetch(SRC + path, { signal: AbortSignal.timeout(25_000) });
  if (!r.ok) throw new Error("Schedulir " + r.status);
  return r.json();
};

const load = {
  // Season id -> series, and per race week the track, session length and start rhythm
  plan: async () => {
    const out: Record<string, unknown> = {};
    for (const s of await read("")) {
      const id = s.schedules?.[0]?.series_id;
      if (!SERIES[id] || !s.official) continue;
      out[s.season_id] = { id, weeks: Object.fromEntries(s.schedules.map((w: any) => {
        const t = w.race_time_descriptors?.length === 1 ? w.race_time_descriptors[0] : null;
        return [w.race_week_num, { track: w.track.track_name, cfg: w.track.config_name || "", min: w.race_time_descriptors?.[0]?.session_minutes ?? null, race: w.race_time_limit, laps: w.race_lap_limit, every: t?.repeating ? t.repeat_minutes : null }];
      })) };
    }
    if (!Object.keys(out).length) throw new Error("Schedulir plan has no known series");
    return out;
  },
  live: async () => {
    const { summaries = {}, intensities = {}, raceStarts = {} } = await read("/weather/live");
    if (!Object.keys(raceStarts).length) throw new Error("Schedulir has no race starts");
    return { summaries, intensities, raceStarts };
  },
};

async function cached(key: "live" | "plan", keep = (d: any) => d) {
  const [row] = await db("?key=eq." + key);
  if (row.data && Date.now() - +new Date(row.at) < TTL[key]) return row;
  // Only one caller at a time may ask Schedulir, and not again within a minute if it fails.
  const mine = await db(`?key=eq.${key}&at=eq.${encodeURIComponent(row.at)}&claimed=lt.${ago(60_000)}`, { method: "PATCH", body: JSON.stringify({ claimed: new Date().toISOString() }) });
  if (!mine.length) {
    for (let i = 0; !row.data && i < 10; i++) {
      await new Promise((f) => setTimeout(f, 2_000));
      const [r] = await db("?key=eq." + key);
      if (r.data) return r;
    }
    return row;
  }
  try {
    const next = { at: new Date().toISOString(), data: keep(await load[key]()) };
    await db("?key=eq." + key, { method: "PATCH", body: JSON.stringify(next) });
    return next;
  } catch (e) {
    console.error(key, e);
    return row;
  }
}

Deno.serve(async (req) => {
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json", "Cache-Control": "public, max-age=30" } });
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  try {
    const plan = await cached("plan");
    if (!plan.data) throw new Error("no plan");
    // Of the 143 series only ours are stored.
    const mine = (o: any) => Object.fromEntries(Object.entries(o).filter(([k]) => plan.data[k.split(":")[0]]));
    const live = await cached("live", (d) => ({ summaries: mine(d.summaries), intensities: mine(d.intensities), raceStarts: mine(d.raceStarts) }));
    if (!live.data) throw new Error("no forecast");
    const races = Object.entries<string>(live.data.raceStarts).flatMap(([k, start]) => {
      const [season, week] = k.split(":"), s = plan.data[season], w = s?.weeks[week], f = live.data.summaries[k];
      if (!w || +new Date(start) < Date.now() - 4 * 3_600_000) return [];
      const [kind, name] = SERIES[s.id];
      return [{ id: s.id, kind, name, week: +week + 1, start, ...w, chance: f?.precip_chance ?? null, before: f?.precip_chance_before_session ?? null, rate: live.data.intensities[k] ?? null, temp: f && f.temp_units === 1 ? f.temp_high : null, sky: f?.skies_high ?? null }];
    });
    return json({ at: live.at, races: races.sort((a, b) => a.start.localeCompare(b.start)) });
  } catch (e) {
    console.error(e);
    return json({ error: "no data" }, 502);
  }
});
