/**
 * Fork-isolated Pentagram deep-link handler for the ``deeptutor://`` protocol.
 *
 * Maps incoming URIs such as:
 *   - deeptutor://note/<id>       -> /notes/<id>
 *   - deeptutor://quiz/<id>       -> /quiz/<id>
 *   - deeptutor://notebook/<id>   -> /notebooks/<id>
 *   - deeptutor://session/<id>    -> /chat/<id>
 *
 * Rejects path traversal, protocol injection, and unknown hosts so external
 * links can never navigate the Electron content view outside the local app.
 */

const SCHEME = 'deeptutor';
const SAFE_SEGMENT_RE = /^[A-Za-z0-9._:@-]{1,128}$/;

const ROUTE_MAP = {
  note: 'notes',
  notes: 'notes',
  quiz: 'quiz',
  notebook: 'notebooks',
  notebooks: 'notebooks',
  session: 'chat',
  chat: 'chat',
};

export function extractDeepTutorUri(argv) {
  if (!Array.isArray(argv)) return null;
  for (const arg of argv) {
    if (typeof arg === 'string' && arg.toLowerCase().startsWith(`${SCHEME}://`)) {
      return arg.trim();
    }
  }
  return null;
}

export function resolveDeepTutorRoute(rawUri) {
  if (typeof rawUri !== 'string' || !rawUri.trim()) return null;
  let parsed;
  try {
    parsed = new URL(rawUri.trim());
  } catch {
    return null;
  }
  if (parsed.protocol !== `${SCHEME}:`) return null;

  const hostKey = (parsed.hostname || '').toLowerCase();
  const mappedRoot = ROUTE_MAP[hostKey];
  if (!mappedRoot) return null;

  const segments = parsed.pathname
    .split('/')
    .map(s => decodeURIComponent(s).trim())
    .filter(Boolean);

  if (segments.length === 0) return `/${mappedRoot}`;
  if (segments.some(s => s === '.' || s === '..' || !SAFE_SEGMENT_RE.test(s))) {
    return null;
  }
  return `/${mappedRoot}/${segments.map(encodeURIComponent).join('/')}`;
}

export function buildTargetUrl(baseUrl, rawUri) {
  if (typeof baseUrl !== 'string' || !baseUrl.trim()) return null;
  const route = resolveDeepTutorRoute(rawUri);
  if (!route) return null;
  return `${baseUrl.replace(/\/+$/, '')}${route}`;
}

export function registerDeepTutorProtocol(app) {
  try {
    if (process.defaultApp && process.argv.length >= 2) {
      app.setAsDefaultProtocolClient(SCHEME, process.execPath, [process.argv[1]]);
    } else {
      app.setAsDefaultProtocolClient(SCHEME);
    }
  } catch {
    // Non-fatal in headless/test environments.
  }
}
