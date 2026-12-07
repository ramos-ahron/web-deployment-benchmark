import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';
import { Rate } from 'k6/metrics';

const BASE = (__ENV.BASE_URL || '').replace(/\/+$/, '');
const VUS = Number(__ENV.VUS || 1);
const IDS = (__ENV.POST_IDS || open('./post_ids.txt')).split(',').map((s) => s.trim()).filter(Boolean);
const WRITES = __ENV.WRITES === '1';
const WORKLOAD = WRITES ? 'read-write-90-10-v2' : 'read-only-v2';

// Same format analysis/analyze.py reads: one number and one unit, e.g. 30s, 2m, 1h.
function seconds(name, fallback) {
  const value = __ENV[name] || fallback;
  const m = /^(\d+)([smh])$/.exec(value);
  if (!m) throw new Error(`${name} must look like 30s, 2m or 1h, got "${value}"`);
  return Number(m[1]) * { s: 1, m: 60, h: 3600 }[m[2]];
}
const WARMUP_S = seconds('WARMUP', '2m');
const DURATION_S = seconds('DURATION', '5m');

if (!BASE) throw new Error('set BASE_URL, e.g. http://10.1.3.45');
if (IDS.length === 0 || !IDS.every((id) => /^\d+$/.test(id))) throw new Error('POST_IDS must be comma-separated numbers');

const appFail = new Rate('app_check_failed');

export const options = {
  tags: { workload: WORKLOAD },
  // One scenario, so the same users carry on from warm-up into measurement.
  // Requests are tagged warmup or measure by the time they start.
  scenarios: { browse: { executor: 'constant-vus', vus: VUS, duration: `${WARMUP_S + DURATION_S}s` } },
  setupTimeout: '3m',
  thresholds: {
    'http_req_failed{phase:measure}': ['rate<0.01'],
    'app_check_failed{phase:measure}': ['rate<0.01'],
    // always pass; they make k6 put these measured-only numbers in the summary
    'http_req_duration{phase:measure}': ['p(95)>=0'],
    'http_reqs{phase:measure}': ['count>=0'],
  },
};

function phase() {
  const elapsed = (Date.now() - exec.scenario.startTime) / 1000;
  if (elapsed < WARMUP_S) return 'warmup';
  return elapsed < WARMUP_S + DURATION_S ? 'measure' : 'drain';
}

// WordPress puts these classes on <body>, so a wrong or error page does not match.
const bodyClass = (name) => new RegExp(`<body[^>]*class="[^"]*(?<=["\\s])${name}(?=["\\s])`);
const hasClass = (r, name) => bodyClass(name).test(r.body || '');

// Before any load: turn each post ID into the URL WordPress serves it at, and
// stop the test if the home page or any post is not a direct 200 of the right page.
export function setup() {
  const params = { redirects: 0, tags: { name: 'setup', phase: 'setup' } };
  const verifyPage = (path, cls) => {
    const r = http.get(`${BASE}${path}`, params);
    if (r.status !== 200 || !hasClass(r, cls)) {
      const where = r.headers['Location'] ? `, redirects to ${r.headers['Location']}` : '';
      exec.test.abort(`${BASE}${path}: expected a 200 page with body class "${cls}", got status ${r.status}${where} ${r.error || ''}`);
    }
  };
  verifyPage('/', 'home');
  const posts = IDS.map((id) => {
    let path = `/?p=${id}`;
    const r = http.get(`${BASE}${path}`, params);
    // Keep only the path of the permalink, so requests stay on BASE_URL (web VM or load balancer).
    if (r.status === 301 || r.status === 302) path = r.headers['Location'].replace(/^https?:\/\/[^/]+/, '');
    verifyPage(path, `postid-${id}`);
    return { id, path };
  });
  return { posts };
}

const think = () => sleep(1 + Math.random() * 2);

// status 0 or >= 400 counts in http_req_failed; anything else that is wrong counts in app_check_failed.
function verify(r, checks, tags) {
  appFail.add(r.status > 0 && r.status < 400 && !check(r, checks, tags), tags);
}

function read(path, name, cls) {
  const tags = { phase: phase() };
  const r = http.get(`${BASE}${path}`, { redirects: 0, tags: { name, ...tags } });
  verify(r, { 'status 200': (x) => x.status === 200, 'right page': (x) => hasClass(x, cls) }, tags);
  think();
}

function comment(id) {
  const tags = { phase: phase() };
  const body = { comment_post_ID: id, comment_parent: '0', author: 'k6', email: 'k6@example.com',
                 comment: `k6 ${__VU}-${__ITER}-${Date.now()}`, submit: 'Post Comment' };
  const r = http.post(`${BASE}/wp-comments-post.php`, body, { redirects: 0, tags: { name: 'comment', ...tags } });
  // WordPress answers a saved comment with a 302 to .../#comment-<id>
  verify(r, { 'comment saved': (x) => x.status === 302 && (x.headers['Location'] || '').includes('#comment-') }, tags);
  think();
}

export default function ({ posts }) {
  const pick = () => posts[Math.floor(Math.random() * posts.length)];
  if (WRITES && Math.random() < 0.1) return comment(pick().id);
  read('/', 'home', 'home');
  for (let i = 0; i < 3; i++) {
    const post = pick();
    read(post.path, 'post', `postid-${post.id}`);
  }
}
