import { expect, test } from 'vitest'
import { deviceName, fingerprint } from './Devices'

test("un appareil se reconnaît à l'empreinte de son adresse, et se nomme en clair", async () => {
  expect(await fingerprint('abc')).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
  expect(deviceName('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36')).toBe('Android, Chrome')
  expect(deviceName(null)).toBe('Appareil sans nom')
})
