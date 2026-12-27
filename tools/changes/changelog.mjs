import { execFileSync } from 'node:child_process'
import { ConventionalChangelog } from 'conventional-changelog'
import labels from './labels.json' with { type: 'json' }

const git = (...args) => execFileSync('git', args, { encoding: 'utf8' }).trim()

// Docker tags use integer revisions, independent of Python and document versions.
function lastRelease() {
  const tags = git('tag', '--merged', 'HEAD', '--sort=-version:refname', '--list', 'docker-lyrical-v*')
  const tag = tags.split('\n').find(name => /^docker-lyrical-v\d+$/.test(name))
  if (!tag) throw new Error('No Docker release tag found. Fetch tags or specify a starting commit.')
  return tag
}

function resolve(ref) {
  return git('rev-parse', '--verify', '--end-of-options', ref + '^{commit}')
}

function escape(text) {
  return text.replace(/[\\`*_[\]<>~]/g, '\\$&')
}

function render({ commitGroups }) {
  const lines = []
  for (const { title, commits } of commitGroups) {
    lines.push('## ' + labels.sections[title], '')
    for (const { scope, subject, hash } of commits) {
      const area = scope ? '**' + escape(scope) + '** · ' : ''
      lines.push('- ' + area + escape(subject) + ' (`' + hash.slice(0, 7) + '`)')
    }
    lines.push('')
  }
  return lines.join('\n')
}

async function preview(start = lastRelease(), end = 'HEAD') {
  const from = resolve(start)
  const to = resolve(end)
  git('merge-base', '--is-ancestor', from, to)
  const log = new ConventionalChangelog()
    // Prefix Git's folded subject with the hash, even for an empty subject.
    // Only read breaking notes from the body, never metadata such as -hash-.
    .commits({ from, to, merges: false, format: '%H %s%n%n%b' }, {
      fieldPattern: null,
      headerPattern: /^([a-f0-9]+) ?(?:([a-z]+)(?:\(([^)]+)\))?(!)?: )?(.*)$/,
      headerCorrespondence: ['hash', 'type', 'scope', 'breaking', 'subject']
    })
    .writer({
      generateOn: null,
      commitsSort: null,
      ignoreReverted: false,
      transform({ type, header, hash, breaking, notes }) {
        if (breaking || notes.length) return { type: 'breaking' }
        if (!Object.hasOwn(labels.sections, type)) {
          const title = header.slice(hash.length).trim()
          return { type: 'other', subject: title || labels.untitled, scope: null }
        }
        return {}
      },
      template: render
    })
  let text = ''
  for await (const block of log.write()) text += block
  console.log('# ' + labels.title + ' · ' + escape(start) + ' → ' + escape(end) + '\n')
  console.log(text.trim() || labels.empty)
}

try {
  if (process.argv.length > 4) throw new Error('Usage: node changelog.mjs [from [to]]')
  await preview(...process.argv.slice(2))
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
