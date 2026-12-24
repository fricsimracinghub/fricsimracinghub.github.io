// Supabase Edge Function: returns the race reports that RacePulseBot posts in the team's Discord channel.
// Only reads. The bot token is the secret DISCORD_TOKEN. Callers need the hub's log key, which only signed-in members get.
// ?wait=<message id of the newest known report> answers as soon as a newer report is there, or with 204 after 50 seconds.
// ?before=<message id> reads older messages. ?raw returns the messages unparsed, to check the reader when the bot changes its format.
import { parse } from "./parse.js";

const API = "https://discord.com/api/v10", CHANNEL = "neuer-bot-test", POSTER = "RacePulseBot";
const KEY_HASH = "9cb6fee36f4cedd7acf283978dcc38dae5b108e947f98f157bb56f185348ef49";
const CORS = { "Access-Control-Allow-Origin": "https://fricsimracinghub.github.io", "Access-Control-Allow-Headers": "x-key", "Access-Control-Max-Age": "86400" };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json" } });

async function discord(path: string) {
  const r = await fetch(API + path, { headers: { Authorization: "Bot " + Deno.env.get("DISCORD_TOKEN") } });
  if (!r.ok) throw new Error("Discord " + r.status + " for " + path.split("/").pop()!.split("?")[0]);
  return r.json();
}

let channel = "";
async function findChannel() {
  const guilds = await discord("/users/@me/guilds");
  if (!guilds.length) throw new Error("The bot is on no Discord server");
  const seen: string[] = [];
  for (const g of guilds) {
    const list: { id: string; name: string }[] = await discord(`/guilds/${g.id}/channels`);
    const c = list.find((c) => c.name.includes(CHANNEL));
    if (c) return c.id;
    seen.push(g.name + ": " + list.map((c) => c.name).join(", "));
  }
  throw new Error("No channel #" + CHANNEL + ". Visible: " + seen.join(" | "));
}

// Everyone who has the page open shares one request to Discord every 4 seconds.
let cache = { at: 0, messages: Promise.resolve([] as any[]) };
async function messages(before: string) {
  channel ||= await findChannel();
  if (before) return discord(`/channels/${channel}/messages?limit=100&before=${before}`);
  if (Date.now() - cache.at > 4_000) {
    const old = cache.messages;
    // If Discord refuses once (rate limit, short outage), the last list stays valid until the next try.
    cache = { at: Date.now(), messages: discord(`/channels/${channel}/messages?limit=100`).catch(async (e) => { const l = await old; if (l.length) return l; cache.at = 0; throw e; }) };
  }
  return cache.messages;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(req.headers.get("x-key") ?? "")));
  if ([...hash].map((b) => b.toString(16).padStart(2, "0")).join("") !== KEY_HASH) return json({ error: "no access" }, 401);
  try {
    const query = new URL(req.url).searchParams, id = (name: string) => /^\d+$/.exec(query.get(name) ?? "")?.[0] ?? "";
    const reports = (all: any[]) => all.filter((m) => m.author.username === POSTER).flatMap((m) => parse(m));
    if (id("wait")) {
      for (const end = Date.now() + 50_000; Date.now() < end; await new Promise((f) => setTimeout(f, 4_100))) {
        const list = reports(await messages(""));
        if (list.length && list[0].m !== id("wait")) return json(list);
      }
      return new Response(null, { status: 204, headers: CORS });
    }
    const all = await messages(id("before"));
    return json(query.has("raw") ? all : reports(all));
  } catch (e) {
    return json({ error: (e as Error).message }, 502);
  }
});
