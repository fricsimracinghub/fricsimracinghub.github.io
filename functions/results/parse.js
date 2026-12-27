// Reads the race reports of RacePulseBot. One message can hold several drivers of the same race.
// Values that are not in the report are left out, never estimated.
export function parse(m) {
  const text = ("\n" + (m.content ?? "")).replace(/[−–—]/g, "-").replace(/→/g, "->"), parts = text.split(/^(?=## [^\n]* - \*\*[^\n]*\(Quali)/m);
  if (!/^Laps Completed:/m.test(text)) return [];
  // Several drivers: the race comes first, then one part per driver. One driver: the race is inside that part.
  // Discord cuts long messages: a part without laps is incomplete.
  return parts.slice(1).map((part) => driver(m, parts[0] + part)).filter((r) => r.n !== undefined);
}

function driver(m, t) {
  const str = (re) => re.exec(t)?.[1].trim(), num = (re) => { const s = str(re); return s === undefined ? undefined : Number(s); };
  const lap = (re) => { const s = str(re); if (!s) return; const [min, sec] = s.split(":"); return Math.round((min * 60 + Number(sec)) * 1e4) / 1e4; };
  const race = /\[([^\]\n]+?) @ ([^\]\n]+)\]\(/.exec(t), ir = /^iRating: (\d+) -> (\d+)/m.exec(t), sr = /^Safety Rating: (\S+ \d+\.\d+) -> (\S+ \d+\.\d+) \(([+-]\d+\.\d+)\)/m.exec(t);
  const who = /^## (?:[^\w<\n]+ )?(?:<@!?(\d+)>|([^\n]+?)) - \*\*/m.exec(t);
  const len = /^Race length: (?:(\d+) hours?)? ?(?:(\d+) minutes?)?/m.exec(t);
  const r = {
    m: m.id, u: who?.[1] ?? who?.[2],
    nm: who?.[1] ? m.mentions?.find((x) => x.id === who[1])?.global_name ?? undefined : who?.[2],
    at: num(/<t:(\d+)/), sub: num(/subsessionid=(\d+)/), ev: race?.[1].trim(), tr: race?.[2].trim(), car: str(/^Car: (.+)$/m),
    n: num(/^Laps Completed: (\d+)/m), best: lap(/^Best Lap: (\d+:\d\d\.\d+)/m), avg: lap(/^Average Lap: (\d+:\d\d\.\d+)/m), ir: ir ? +ir[1] : undefined,
    fi: num(/ - \*\*P(\d+)\*\*/), st: num(/\(Quali P(\d+)\)/), dir: ir ? ir[2] - ir[1] : undefined, dsr: sr ? +sr[3] : undefined, sr0: sr?.[1], sr: sr?.[2], // license and Safety Rating before and after
    sp: num(/^Split: (\d+)/m), spn: num(/^Split: \d+\/(\d+)/m), sof: num(/^SoF: (\d+)/m), ent: num(/^Entries: (\d+)/m),
    len: len?.[1] || len?.[2] ? 60 * (len[1] ?? 0) + +(len[2] ?? 0) : undefined, // minutes
    led: num(/^Laps Led: (\d+)/m), inc: num(/^Incident points: (\d+)/m),
  };
  return Object.fromEntries(Object.entries(r).filter(([, v]) => v !== undefined && v !== ""));
}
