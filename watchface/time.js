import { endUtcSeconds, transitions } from './bucharest-data.js'

export function clujTime(utcMilliseconds) {
  const utcSeconds = Math.floor(utcMilliseconds / 1000)
  if (!Number.isFinite(utcMilliseconds) ||
      utcSeconds < transitions[0][0] || utcSeconds >= endUtcSeconds) {
    return '--:--'
  }

  let first = 0
  let last = transitions.length
  while (last - first > 1) {
    const middle = Math.floor((first + last) / 2)
    if (transitions[middle][0] <= utcSeconds) first = middle
    else last = middle
  }

  const utcMinutes = Math.floor(utcSeconds / 60)
  const localMinutes = (utcMinutes + transitions[first][1]) % 1440
  return twoDigits(Math.floor(localMinutes / 60)) + ':' + twoDigits(localMinutes % 60)
}

function twoDigits(number) {
  return number < 10 ? '0' + number : String(number)
}

const weekdays = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']

export function localCalendar(year, month, day) {
  // Construct a UTC date from local calendar fields to avoid host timezone conversions.
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay()
  return { weekday: weekdays[weekday] || '---', date: Number.isInteger(day) && day >= 1 && day <= 31 ? String(day) : '--' }
}
