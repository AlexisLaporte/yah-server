import { UnicodeGraphemesAddon } from '@xterm/addon-unicode-graphemes'
import { type ITerminalInitOnlyOptions, type ITerminalOptions, Terminal } from '@xterm/xterm'
import type { Frame } from '@/api/direct'

const ESC = '\x1b'

/** Ce qui met un terminal dans l'état d'un écran : chaque ligne changée à sa place, sans retour à la ligne automatique, puis
 * le curseur. */
export function drawn({ whole, cursor, lines }: Frame): string {
  const rows = Object.entries(lines).map(([row, line]) => `${ESC}[${Number(row) + 1};1H${ESC}[0m${ESC}[2K${line}`)
  const at = cursor ? `${ESC}[${cursor[1] + 1};${cursor[0] + 1}H${ESC}[?25h` : `${ESC}[?25l`
  return `${ESC}[?7l${whole ? `${ESC}[0m${ESC}[2J` : ''}${rows.join('')}${ESC}[0m${at}`
}

/** Un terminal qui donne aux emojis la même largeur que tmux : sans cela, la suite de leur ligne se décale. */
export function terminalOf(options: ITerminalOptions & ITerminalInitOnlyOptions): Terminal {
  const terminal = new Terminal({ ...options, scrollback: 0, allowProposedApi: true })
  terminal.loadAddon(new UnicodeGraphemesAddon())
  return terminal
}
