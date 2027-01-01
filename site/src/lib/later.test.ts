import { expect, test } from 'vitest'
import { laterDays } from './later'

const said = (today: string, due: string | null = null) => laterDays(today, due).map(one => [one.said, one.until])

test('demain, lundi, dans une semaine ; le jour prévu d’abord s’il est à venir', () => {
  // Un mercredi.
  expect(said('2027-03-03')).toEqual([['Demain', '2027-03-04'], ['Lundi', '2027-03-08'], ['Dans une semaine', '2027-03-10']])
  expect(said('2027-03-03', '2027-04-01')[0]).toEqual(['Le 1er avril, jour prévu', '2027-04-01'])
  expect(said('2027-03-03', '2027-03-03')).toHaveLength(3)
  expect(said('2027-03-03', '2027-03-01')).toHaveLength(3)
})

test('deux choix du même jour n’en font qu’un, le premier', () => {
  // Un dimanche : lundi, c'est demain.
  expect(said('2027-03-07')).toEqual([['Demain', '2027-03-08'], ['Dans une semaine', '2027-03-14']])
  // Un lundi : le prochain est dans une semaine.
  expect(said('2027-03-08')).toEqual([['Demain', '2027-03-09'], ['Lundi', '2027-03-15']])
  expect(said('2027-03-03', '2027-03-04')).toEqual([['Le 4 mars, jour prévu', '2027-03-04'], ['Lundi', '2027-03-08'], ['Dans une semaine', '2027-03-10']])
})
