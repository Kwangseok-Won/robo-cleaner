import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { join } from 'node:path'
import { test } from 'node:test'

function lint(message) {
  const cli = join(import.meta.dirname, 'node_modules/@commitlint/cli/cli.js')
  return spawnSync(process.execPath, [cli, '--config', 'commitlint.config.mjs', '--no-color'], {
    cwd: import.meta.dirname,
    input: message + '\n',
    encoding: 'utf8'
  })
}

test('preserve mixed-case names in Korean subjects with or without a scope', () => {
  for (const message of ['feat(ros): ROS 2 판정 요청을 기록함', 'docs: Scene 설정을 설명함',
    'feat(api)!: MuJoCo 결과 형식을 바꿈']) {
    const result = lint(message)
    assert.equal(result.status, 0, result.stdout + result.stderr)
  }
})

test('reject untyped or unknown changes and empty subjects', () => {
  for (const [message, rule] of [
    ['수납장 배치도를 추가함', 'type-empty'],
    ['robot: 센서 배치를 변경함', 'type-enum'],
    ['fix(bins):', 'subject-empty']
  ]) {
    const result = lint(message)
    assert.equal(result.status, 1, result.stdout + result.stderr)
    assert.ok((result.stdout + result.stderr).includes(rule), message)
  }
})
