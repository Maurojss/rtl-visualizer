import { describe, expect, it } from 'vitest'
import { mergeLibrary, type SourceDoc } from './useDeskStore'

const a: SourceDoc = { name: 'a.sv', text: 'module a; endmodule' }
const b: SourceDoc = { name: 'b.sv', text: 'module b; endmodule' }

describe('mergeLibrary', () => {
  it('adds new sources without losing the existing ones', () => {
    expect(mergeLibrary([a], [b])).toEqual([a, b])
  })

  it('replaces a source with the same name in place', () => {
    const newer = { name: 'a.sv', text: 'module a; // v2\nendmodule' }
    const merged = mergeLibrary([a, b], [newer])
    expect(merged.map((doc) => doc.name)).toEqual(['a.sv', 'b.sv'])
    expect(merged[0]).toBe(newer)
  })

  it('deduplicates a source sent twice in the same batch', () => {
    expect(mergeLibrary([], [a, a])).toEqual([a])
  })
})
