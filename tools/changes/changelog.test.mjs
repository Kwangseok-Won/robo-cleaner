import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

function fixture(t) {
  const cwd = mkdtempSync(join(tmpdir(), 'robo changes '))
  t.after(() => rmSync(cwd, { recursive: true, force: true }))
  const options = { cwd, encoding: 'utf8', stdio: 'pipe' }
  const git = (...args) => execFileSync('git', args, options).trim()
  const preview = (...args) => execFileSync(process.execPath,
    [join(import.meta.dirname, 'changelog.mjs'), ...args], options)
  const commit = message => git('commit', '--allow-empty', '-m', message)
  git('init', '-b', 'main')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  commit('Before release')
  git('tag', 'docker-lyrical-v2')
  return { git, commit, preview }
}

test('include each change once, across the entire repository and no merge titles', t => {
  const { git, preview, commit } = fixture(t)
  const title = 'Scene ' + '가'.repeat(102)
  commit(title)
  git('switch', '-c', 'camera')
  commit('feat(camera): MuJoCo 입력 사진 보존')
  git('switch', 'main')
  git('merge', '--no-ff', 'camera', '-m', 'Merge camera')
  git('tag', 'docker-lyrical-v3')
  commit('fix: Late change')
  const text = preview('docker-lyrical-v2', 'docker-lyrical-v3')
  assert.ok(text.includes(title))
  assert.equal(text.match(/MuJoCo 입력 사진 보존/g)?.length, 1)
  assert.match(text, /camera/)
  assert.doesNotMatch(text, /Before release|Merge camera|Late change/)
  assert.equal(text, preview('docker-lyrical-v2', 'docker-lyrical-v3'))
  assert.equal(git('status', '--porcelain'), '')
})

test('start after the last numbered Docker tag and retain breaking and custom changes', t => {
  const { commit, git, preview } = fixture(t)
  commit('Previous change')
  git('tag', 'docker-lyrical-v3')
  commit('feat(api)!: Change the episode format')
  git('tag', 'v1.0.0')
  commit('test: Cover the format')
  git('tag', 'docker-lyrical-v4-rc1')
  commit('robot: Keep this too')
  const text = preview()
  assert.match(text, /Change the episode format/)
  assert.match(text, /Cover the format/)
  assert.match(text, /robot: Keep this too/)
  assert.doesNotMatch(text, /Previous change/)
})

test('fail on invalid or reversed ranges and handle an empty release', t => {
  const { commit, preview } = fixture(t)
  assert.doesNotMatch(preview(), /Before release/)
  commit('fix: Another change')
  assert.throws(() => preview('missing-tag'))
  assert.throws(() => preview('HEAD', 'docker-lyrical-v2'))
  assert.throws(() => preview('--all'))
})

test('keep multi-line Git subjects and untyped breaking changes', t => {
  const { preview, commit } = fixture(t)
  commit('첫 줄\n둘째 줄\n\nImplementation details')
  commit('Scene 변경\n\nBREAKING CHANGE: New camera frame')
  commit('fix(camera): Preserve MuJoCo and Scene')
  const text = preview()
  assert.match(text, /첫 줄 둘째 줄/)
  assert.match(text, /## 호환성 변경\s+- Scene 변경/)
  assert.match(text, /## 오류 수정\s+- \*\*camera\*\* · Preserve MuJoCo and Scene/)
  assert.doesNotMatch(text, /Implementation details|undefined/)
})

test('preserve empty subjects and ignore parser-like fields in the body', t => {
  const { git, commit, preview } = fixture(t)
  git('commit', '--allow-empty', '--allow-empty-message', '-m', '')
  const hash = git('rev-parse', '--short=7', 'HEAD')
  commit('docs: Update camera setup\n\n-subject-\nInternal details\n-hash-\nUnused value')
  const text = preview()
  assert.ok(text.includes(hash))
  assert.match(text, /Update camera setup/)
  assert.doesNotMatch(text, /Internal details|Unused value/)
})
