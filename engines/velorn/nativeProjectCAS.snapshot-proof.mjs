// SPDX-License-Identifier: GPL-3.0-only
// Out-of-tree exact-pinned native Electron autosave source proof. Only the
// safe OS IPC shim is simulated; all real file-system save/CAS source is
// loaded verbatim from the reproducible locked editor checkout.
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import crypto from 'node:crypto'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
// Sidecar uses exactly the source-locked installed editor; this test is NOT
// copied into the pinned candidate tree and cannot silently move its SHA.
const candidateRoot = process.env.ZX7_PINNED_CROSS_PROCESS_SOURCE
if (!candidateRoot || !path.isAbsolute(candidateRoot)) {
  throw Error('Exact reviewed cross-process source directory required')
}
const { saveNativeProjectCAS, sourceSha256 } = require(
  path.join(candidateRoot, 'electron/nativeProjectCAS.cjs'))
const sourcePath = path.join(candidateRoot, 'src/services/fileSystem.js')

const makeProject = name => ({
  created: '2026-11-14T01:00:00.000Z',
  modified: '2026-11-14T01:00:00.000Z',
  name, timelines: [{ id: 'native-timeline', clips: [] }], assets: [],
})

test('read-only load never adopts another process head for stale GUI save', async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'zx7-cas-hydration-'))
  const previousWindow = globalThis.window
  try {
    const writeFile = async (file, text, options = {}) => {
      try {
        // Actual Electron IPC source-CAS guards only the authoritative
        // project.comfystudio. Autosave snapshots are separate files and
        // must not receive an invented/absent native source-CAS token.
        if (path.basename(file) !== 'project.comfystudio') {
          await fs.writeFile(file, text)
          return { success: true }
        }
        const result = await saveNativeProjectCAS(file, text, options.zx7ExpectedSha256)
        return { success: true, sha256: result.sha256 }
      } catch (error) { return { success: false, error: error.message } }
    }
    globalThis.window = { electronAPI: {
      isElectron: true,
      pathJoin: async (...segments) => path.join(...segments),
      // Mirror the actual pinned electron/preload.js and main.js IPC ABI:
      // the previous fixture silently swallowed missing-autosave errors.
      createDirectory: async (directory, options = {}) => {
        try {
          await fs.mkdir(directory, { recursive: options.recursive !== false })
          return { success: true }
        } catch (error) { return { success: false, error: error.message } }
      },
      listDirectory: async (directory, options = {}) => {
        try {
          const entries = await fs.readdir(directory, { withFileTypes: true })
          const items = await Promise.all(entries.map(async entry => {
            const target = path.join(directory, entry.name)
            const stat = options.includeStats ? await fs.stat(target) : null
            return {
              name: entry.name, path: target,
              isFile: entry.isFile(), isDirectory: entry.isDirectory(),
              modified: stat?.mtime.toISOString(), created: stat?.birthtime.toISOString(),
            }
          }))
          return { success: true, items }
        } catch (error) { return { success: false, items: [], error: error.message } }
      },
      deleteFile: async file => {
        try { await fs.unlink(file); return { success: true } }
        catch (error) { return { success: false, error: error.message } }
      },
      exists: async file => { try { await fs.access(file); return true } catch { return false } },
      readFile: async (file, { encoding } = {}) => {
        const data = await fs.readFile(file)
        return { success: true, data: data.toString(encoding || 'utf8'),
          encoding: encoding || 'utf8', sha256: sourceSha256(data) }
      },
      writeFile,
    } }
    // Node doesn't treat this vendor .js as ESM: load the unchanged, REAL
    // source bytes through an ESM data URL, never a mirrored test reimplementation.
    const code = await fs.readFile(sourcePath)
    const { saveProject, loadProject } =
      await import('data:text/javascript;base64,' + code.toString('base64'))
    const original = makeProject('owner-source')
    const timestamp = await saveProject(root, original)
    assert.match(timestamp, /^2026-/)
    const native = path.join(root, 'project.comfystudio')
    const previous = await fs.readFile(native)
    const head = sourceSha256(previous)
    // The real Electron preload exposes snapshot directory/file operations.
    // A synthetic preload that omits them silently logs autosave failures,
    // giving false confidence in recoverability from a valid main project.
    const firstSnapshots = await fs.readdir(path.join(root, 'autosave'))
    assert.equal(firstSnapshots.length, 1, 'First committed project must have a recoverable autosave snapshot')
    assert.equal(sourceSha256(await fs.readFile(path.join(root, 'autosave', firstSnapshots[0]))), head)

    const changed = JSON.parse(previous.toString('utf8'))
    changed.zx7ExternalEditorMarker = 'independent-process-updated-the-file'
    const externallyWritten = JSON.stringify(changed, null, 2)
    await saveNativeProjectCAS(native, externallyWritten, head)
    const externalHead = sourceSha256(Buffer.from(externallyWritten))
    assert.equal(sourceSha256(await fs.readFile(native)), externalHead)

    // Project listing, preview and duplicate-source reads are not hydration:
    // this MUST NOT silently rebase the still-open old document's save head.
    const observed = await loadProject(root)
    assert.equal(observed.zx7ExternalEditorMarker, changed.zx7ExternalEditorMarker)
    await assert.rejects(saveProject(root, original), /Another editor saved this project/)
    assert.equal(sourceSha256(await fs.readFile(native)), externalHead)
    const afterDenied = await fs.readdir(path.join(root, 'autosave'))
    assert.equal(afterDenied.length, firstSnapshots.length,
      'Denied stale save must not create a counterfeit autosave')

    // Only an intentional new source-open operation may adopt a fresh head.
    const reloaded = await loadProject(root, { bindSourceHead: true })
    await saveProject(root, { ...reloaded, name: 'after-explicit-reopen' })
    const current = JSON.parse(await fs.readFile(native, 'utf8'))
    assert.equal(current.name, 'after-explicit-reopen')
    assert.equal(current.zx7ExternalEditorMarker, changed.zx7ExternalEditorMarker)
    const backups = await fs.readdir(path.join(root, 'autosave'))
    assert.ok(backups.length >= 1 && backups.length <= 10)
    const committed = sourceSha256(await fs.readFile(native))
    const copies = await Promise.all(backups.map(async name =>
      sourceSha256(await fs.readFile(path.join(root, 'autosave', name)))))
    assert.ok(copies.includes(committed),
      'Successful explicit native reopen/save must produce an exact recoverable snapshot')
  } finally {
    globalThis.window = previousWindow
    await fs.rm(root, { recursive: true, force: true })
  }
})
