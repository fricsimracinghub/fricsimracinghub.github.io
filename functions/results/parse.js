// Reads one race report of RacePulseBot. Works for plain text, embeds and components, because only the text counts.
// Values that are not in the report are left out, never estimated.
export function textOf(m) {
  const out = [m.content];
  for (const e of m.embeds ?? []) out.push(e.author?.name, e.title, e.url, e.description, ...(e.fields ?? []).flatMap((f) => [f.name, f.value]), e.footer?.text);
  const walk = (c) => { out.push(c.content, c.url); (c.components ?? []).forEach(walk); if (c.accessory) walk(c.accessory); };
  (m.components ?? []).forEach(walk);
  return out.filter(Boolean).join("\n");
}

export function parse(m) {
  const raw = textOf(m), t = raw.replace(/[−–—]/g, "-").replace(/[*`_]/g, "").replace(/[ \t]+/g, " ");
  const str = (re) => re.exec(t)?.[1].trim(), num = (re) => { const s = str(re); return s === undefined ? undefined : Number(s.replace(/\s/g, "")); };
  const lap = (re) => { const s = str(re); if (!s) return; const [min, sec] = s.split(":"); return Math.round((min * 60 + Number(sec)) * 1e4) / 1e4; };
  const n = num(/^ ?Laps Completed: ?(\d+)/im);
  if (n === undefined) return null;
  const line = /^[^\S\n]*(?:\[)?([^\n@\[\]<>]+?) @ ([^\n\]]+)/m.exec(t), ir = /iRating: ?(\d+) ?(?:→|->) ?(\d+)/i.exec(t), sr = /Safety Rating: ?[A-Z]+ ?(\d+\.\d+) ?(?:→|->) ?[A-Z]+ ?(\d+\.\d+)(?: ?\(([+-]?\d+\.\d+)\))?/i.exec(t);
  const r = {
    m: m.id, u: /<@!?(\d+)>/.exec(raw)?.[1], at: num(/<t:(\d+)/), sub: num(/subsession_?id=?(\d+)/i), ev: line?.[1].trim(), tr: line?.[2].trim(), car: str(/^ ?Car: ?(.+)$/im),
    n, best: lap(/Best Lap: ?(\d+:\d\d\.\d+)/i), avg: lap(/Average Lap: ?(\d+:\d\d\.\d+)/i), ir: ir ? +ir[1] : undefined,
    fi: num(/- ?P(\d+)\b/), st: num(/Quali P(\d+)/i), dir: ir ? ir[2] - ir[1] : undefined, dsr: sr ? Math.round((sr[3] ?? sr[2] - sr[1]) * 100) / 100 : undefined,
    sp: num(/^ ?Split: ?(\d+)/im), spn: num(/^ ?Split: ?\d+ ?\/ ?(\d+)/im), sof: num(/^ ?SoF: ?(\d+)/im), ent: num(/^ ?Entries: ?(\d+)/im),
    led: num(/Laps Led: ?(\d+)/i), inc: num(/Incident points: ?(\d+)/i),
  };
  return Object.fromEntries(Object.entries(r).filter(([, v]) => v !== undefined && v !== ""));
}
