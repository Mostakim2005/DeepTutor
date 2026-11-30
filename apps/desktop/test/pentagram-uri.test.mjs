import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildTargetUrl,
  extractDeepTutorUri,
  resolveDeepTutorRoute,
} from '../src/pentagram-uri.mjs';

test('extractDeepTutorUri finds deeptutor:// argument in argv', () => {
  assert.equal(
    extractDeepTutorUri(['electron.exe', '--flag', 'deeptutor://note/abc-123']),
    'deeptutor://note/abc-123',
  );
  assert.equal(extractDeepTutorUri(['electron.exe', 'https://example.com']), null);
});

test('resolveDeepTutorRoute maps valid routes and rejects traversal', () => {
  assert.equal(resolveDeepTutorRoute('deeptutor://note/em-01'), '/notes/em-01');
  assert.equal(resolveDeepTutorRoute('deeptutor://quiz/q-42'), '/quiz/q-42');
  assert.equal(resolveDeepTutorRoute('deeptutor://notebook/nb-7'), '/notebooks/nb-7');
  assert.equal(resolveDeepTutorRoute('deeptutor://session/s-9'), '/chat/s-9');
  assert.equal(resolveDeepTutorRoute('deeptutor://note/..%2Fetc%2Fpasswd'), null);
  assert.equal(resolveDeepTutorRoute('deeptutor://evil/123'), null);
  assert.equal(resolveDeepTutorRoute('javascript:alert(1)'), null);
});

test('buildTargetUrl joins base URL cleanly', () => {
  assert.equal(
    buildTargetUrl('http://127.0.0.1:3782/', 'deeptutor://quiz/q-42'),
    'http://127.0.0.1:3782/quiz/q-42',
  );
  assert.equal(buildTargetUrl('http://127.0.0.1:3782', 'deeptutor://unknown/x'), null);
});
