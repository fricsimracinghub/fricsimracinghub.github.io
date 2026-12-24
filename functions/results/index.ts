// Supabase Edge Function: returns the race reports that RacePulseBot posts in the team's Discord channel.
// Only reads. The bot token is the secret DISCORD_TOKEN. Callers need the hub's log key, which only signed-in members get.
import { parse } from "./parse.js";

const API = "https://discord.com/api/v10", CHANNEL = "neuer-bot-test", POSTER = "RacePulseBot";
const KEY_HASH = "9cb6fee36f4cedd7acf283978dcc38dae5b108e947f98f157bb56f185348ef49";
const CORS = { "Access-Control-Allow-Origin": "https://fricsimracinghub.github.io", "Access-Control-Allow-Headers": "x-key" };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json" } });

async function discord(path: string) {
  const r = await fetch(API + path, { headers: { Authorization: "Bot " + Deno.env.get("DISCORD_TOKEN") } });
  if (!r.ok) throw new Error("Discord " + r.status);
  return r.json();
}

let channel = "";
async function findChannel() {
  for (const g of await discord("/users/@me/guilds")) {
    const c = (await discord(`/guilds/${g.id}/channels`)).find((c: { name: string }) => c.name === CHANNEL);
    if (c) return c.id;
  }
  throw new Error("The bot does not see #" + CHANNEL);
}

// Everyone who has the page open shares one request to Discord every 20 seconds.
let cache = { at: 0, races: [] as unknown[] };
async function races() {
  if (Date.now() - cache.at > 20_000) {
    channel ||= await findChannel();
    const messages = await discord(`/channels/${channel}/messages?limit=100`);
    cache = { at: Date.now(), races: messages.filter((m: any) => m.author.username === POSTER).map(parse).filter(Boolean) };
  }
  return cache.races;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(req.headers.get("x-key") ?? "")));
  if ([...hash].map((b) => b.toString(16).padStart(2, "0")).join("") !== KEY_HASH) return json({ error: "no access" }, 401);
  try {
    return json(await races());
  } catch (e) {
    return json({ error: (e as Error).message }, 502);
  }
});
