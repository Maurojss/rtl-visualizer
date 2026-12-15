import { beforeEach, describe, expect, it } from 'vitest'
import { useDeskStore } from './useDeskStore'

beforeEach(() => {
  useDeskStore.setState({
    activeFile: 'a.sv',
    focusLine: null,
  })
})

describe('diagnostic → source navigation', () => {
  it('reveals the requested line in the requested file', () => {
    useDeskStore.getState().setFocusLine({ file: 'a.sv', line: 42 })
    expect(useDeskStore.getState().focusLine).toEqual({ file: 'a.sv', line: 42 })
  })

  it('keeps the highlight when the same file is reopened', () => {
    useDeskStore.getState().setFocusLine({ file: 'a.sv', line: 7 })
    useDeskStore.getState().setActiveFile('a.sv')
    expect(useDeskStore.getState().focusLine?.line).toBe(7)
  })

  it('drops the highlight when the user opens another file', () => {
    useDeskStore.getState().setFocusLine({ file: 'a.sv', line: 7 })
    useDeskStore.getState().setActiveFile('b.sv')
    expect(useDeskStore.getState().focusLine).toBeNull()
  })
})
