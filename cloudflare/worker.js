// MikuQuest on Cloudflare: a Worker in front of one always-on Container running the Python app (Dockerfile).
// Every request goes to that single container. The one-minute cron keeps it awake, because the bot polls Telegram,
// and starts it again if it stopped.
//
// Secrets (wrangler secret put, never in git): DATABASE_URL SESSION_SECRET BOT_TOKEN ANTHROPIC_API_KEY
import { Container } from '@cloudflare/containers';

const PORT = 8080;
const PASS_THROUGH = ['DB_MANAGED', 'BOT_ENABLED', 'WEB_BASE_URL', 'DATABASE_URL', 'SESSION_SECRET', 'BOT_TOKEN', 'ANTHROPIC_API_KEY'];

export class MikuQuestContainer extends Container {
  defaultPort = PORT;
  sleepAfter = '10m';
  enableInternet = true; // Telegram, Postgres and Anthropic

  constructor(ctx, env) {
    super(ctx, env);
    // Durable Object-managed containers must be told the image and size on every start, and
    // @cloudflare/containers 0.3.7 passes neither (same fix as thebooleanjulian-llm). lite = 256 MiB.
    this.container = new Proxy(ctx.container, {
      get(target, key) {
        if (key === 'start') return (opts = {}) => target.start({ image: target.images.mikuquest, instance: 'lite', ...opts });
        const value = target[key];
        return typeof value === 'function' ? value.bind(target) : value;
      },
    });
    this.envVars = Object.fromEntries(PASS_THROUGH.filter((k) => env[k]).map((k) => [k, env[k]]));
  }

  async ensureRunning() {
    const state = await this.state.getState();
    if (!this.container.running || state.status !== 'healthy') {
      await this.startAndWaitForPorts({ ports: PORT, cancellationOptions: { portReadyTimeoutMS: 90_000 } });
    }
    this.renewActivityTimeout();
  }

  async fetch(request) {
    try {
      await this.ensureRunning();
    } catch (err) {
      console.error(JSON.stringify({ mikuquest: 'start failed', error: String(err?.message || err) }));
      return new Response('MikuQuest is starting up. Refresh in a few seconds.', {
        status: 503,
        headers: { 'retry-after': '5', 'content-type': 'text/plain; charset=utf-8' },
      });
    }
    // The app builds links and secure cookies from these, so they always come from the real URL.
    const url = new URL(request.url);
    const headers = new Headers(request.headers);
    headers.set('host', url.host);
    headers.set('x-forwarded-proto', url.protocol.slice(0, -1));
    return this.containerFetch(new Request(request, { headers }), PORT);
  }

  onError(error) {
    console.error(JSON.stringify({ mikuquest: 'container error', error: String(error?.message || error) }));
  }
}

export default {
  fetch: (request, env) => env.APP.getByName('main').fetch(request),
  scheduled: (_event, env) => env.APP.getByName('main').ensureRunning(),
};
