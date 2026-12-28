import type { Terminal } from '@xterm/xterm'
import { expect, test } from 'vitest'
import { drawn, terminalOf } from './frame'

const write = (terminal: Terminal, text: string) => new Promise<void>(done => terminal.write(text, done))
const shown = (terminal: Terminal) => [0, 1, 2].map(row => terminal.buffer.active.getLine(row)!.translateToString(true))

test('un écran entier, puis ses seules lignes changées', async () => {
  const terminal = terminalOf({ cols: 10, rows: 3 })
  await write(terminal, drawn({ whole: true, cols: 10, rows: 3, cursor: [2, 1], lines: { 0: '\x1b[31mrouge', 1: '> ', 2: '1234567890' } }))
  expect(shown(terminal)).toEqual(['rouge', '> ', '1234567890'])
  expect([terminal.buffer.active.cursorX, terminal.buffer.active.cursorY]).toEqual([2, 1])
  await write(terminal, drawn({ whole: false, cols: 10, rows: 3, cursor: null, lines: { 0: 'vu', 1: '12345678901234' } }))
  expect(shown(terminal)).toEqual(['vu', '1234567894', '1234567890'])
})

test.each([['🚀', 2], ['✅', 2], ['⚠️', 2], ['👩‍💻', 2], ['漢', 2], ['é', 1], ['─', 1]])('%s prend %i case(s), comme dans tmux', async (sign, width) => {
  const terminal = terminalOf({ cols: 10, rows: 3 })
  await write(terminal, drawn({ whole: true, cols: 10, rows: 3, cursor: null, lines: { 0: `${sign}|` } }))
  expect(terminal.buffer.active.getLine(0)!.getCell(width)!.getChars()).toBe('|')
})
