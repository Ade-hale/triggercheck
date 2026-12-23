/**
 * dsh-triggercheck — Host half.
 *
 * Registers one read-only agent tool, `triggercheck_scan`, that runs the
 * bundled Python scanner (triggercheck.py, zero dependencies) over the
 * installed skill set and returns its verdict plus per-finding
 * recommended actions. The tool never modifies skills; acting on a
 * recommendation is the user's call.
 */

import { spawn } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'dsh-triggercheck'
export const inject = ['tools']

const ROOT = path.dirname(fileURLToPath(import.meta.url))
const MAX_OUTPUT = 200_000

function runScan(paths, explain) {
  return new Promise((resolve) => {
    const args = [path.join(ROOT, 'triggercheck.py'), 'scan']
    if (explain) args.push('--explain')
    for (const p of paths) args.push(p)
    const child = spawn('python3', args, { cwd: ROOT })
    let out = ''
    let err = ''
    child.stdout.on('data', (d) => { if (out.length < MAX_OUTPUT) out += d })
    child.stderr.on('data', (d) => { if (err.length < 10_000) err += d })
    child.on('error', (e) => resolve({ exitCode: 2, report: '', error: String(e) }))
    child.on('close', (code) => resolve({
      exitCode: code ?? 2,
      report: out.slice(0, MAX_OUTPUT),
      error: err.slice(0, 10_000),
    }))
  })
}

export function apply(ctx) {
  ctx.tools.register({
    name: 'triggercheck_scan',
    host: 'independent',
    description:
      'Audit the installed agent skill set for trigger collisions: hard conflicts, ' +
      'suspect pairs, same-name shadowing (with the DSH rank winner), broken ' +
      'references and description-budget overruns. Returns a verdict line and a ' +
      'recommended action per finding (keep which / remove which / split triggers). ' +
      'Read-only and offline; never edits skills. Use when the user asks why a skill ' +
      'triggered instead of another, why one never triggers, or wants a skill-set audit.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        paths: {
          type: 'array',
          items: { type: 'string' },
          description: 'Skill root directories to scan. Omit to auto-discover all host dirs.',
        },
        explain: {
          type: 'boolean',
          description: 'Include boundary explanations. Default true.',
        },
      },
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          exitCode: { type: 'number' },
          report: { type: 'string' },
          error: { type: 'string' },
        },
        required: ['exitCode', 'report', 'error'],
      },
      render(_args, value) {
        return [{ type: 'text', text: value.report || value.error || '(no output)' }]
      },
    },
    async execute(args) {
      const paths = Array.isArray(args?.paths)
        ? args.paths.filter((p) => typeof p === 'string')
        : []
      return runScan(paths, args?.explain !== false)
    },
  })
}
