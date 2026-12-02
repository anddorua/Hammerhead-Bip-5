import { clujTime, localCalendar } from './time.js'
import { layout } from './layout.js'

const normal = hmUI.show_level.ONLY_NORMAL
const axis = layout.axis
const minuteMs = 60000

function image(src, x, y) {
  return hmUI.createWidget(hmUI.widget.IMG, { src, x, y, show_level: normal })
}

function handOptions(prefix, hand) {
  return {
    [prefix + '_path']: hand.path,
    [prefix + '_centerX']: axis.x,
    [prefix + '_centerY']: axis.y,
    [prefix + '_posX']: hand.x,
    [prefix + '_posY']: hand.y
  }
}

// One image slot per character; slot positions come from layout.js (the colon is narrower).
function bitmapField(field, prefix) {
  const slots = field.x.map((x) => image(prefix + 'blank.png', x, field.y))
  let previous = ''
  return function update(value) {
    if (value === previous) return
    for (let i = 0; i < slots.length; i++) {
      if (value[i] === previous[i]) continue
      const character = value[i] || ' '
      const name = { ' ': 'blank', ':': 'colon', '-': 'dash' }[character] || character
      slots[i].setProperty(hmUI.prop.SRC, prefix + name + '.png')
    }
    previous = value
  }
}

function fillBattery() {
  const { x, y, w, h, color, lowColor, lowLevel } = layout.battery
  const fill = hmUI.createWidget(hmUI.widget.FILL_RECT, {
    x, y, w: 1, h, color, show_level: normal
  })
  let previous = ''
  return function update(percent) {
    const width = Math.round(percent * w / 100)
    const fillColor = percent <= lowLevel ? lowColor : color
    const key = width + ':' + fillColor
    if (key === previous) return
    if (width > 0) fill.setProperty(hmUI.prop.MORE, { x, y, w: width, h, color: fillColor })
    fill.setProperty(hmUI.prop.VISIBLE, width > 0)
    previous = key
  }
}

WatchFace({
  onInit() {},

  build() {
    const clock = hmSensor.createSensor(hmSensor.id.TIME)
    const battery = hmSensor.createSensor(hmSensor.id.BATTERY)
    // dial.png also carries the static readouts: calendar window, battery outline, labels.
    image('dial.png', 0, 0)
    hmUI.createWidget(hmUI.widget.TIME_POINTER, {
      ...handOptions('hour', layout.hands.hour),
      ...handOptions('minute', layout.hands.minute),
      ...handOptions('second', layout.hands.second),
      show_level: normal
    })
    image('hub.png', layout.hub.x, layout.hub.y)

    // Status row above the dial and calendar below it, both outside the hand sweep.
    const setBatteryFill = fillBattery()
    const setPercent = bitmapField(layout.percent, 'readout/')
    const setClujTime = bitmapField(layout.time, 'readout/')
    const weekdayImage = image('weekday/none.png', layout.weekday.x, layout.weekday.y)
    const dateImage = image('day/--.png', layout.date.x, layout.date.y)
    let previousWeekday = ''
    let previousDate = ''

    function refreshBattery() {
      const raw = battery.current
      const valid = Number.isFinite(raw) && raw >= 0 && raw <= 100
      const percent = valid ? Math.round(raw) : 0
      setPercent((valid ? String(percent) : '--').padStart(3, ' '))
      setBatteryFill(percent)
    }

    function refreshClock(utc) {
      setClujTime(clujTime(utc))
      const calendar = localCalendar(clock.year, clock.month, clock.day)
      if (calendar.weekday !== previousWeekday) {
        const name = calendar.weekday === '---' ? 'none' : calendar.weekday
        weekdayImage.setProperty(hmUI.prop.SRC, 'weekday/' + name + '.png')
        previousWeekday = calendar.weekday
      }
      if (calendar.date !== previousDate) {
        dateImage.setProperty(hmUI.prop.SRC, 'day/' + calendar.date + '.png')
        previousDate = calendar.date
      }
    }

    let timerId = null
    let visible = false

    function stop() {
      if (timerId === null) return
      timer.stopTimer(timerId)
      timerId = null
    }

    function tick() {
      stop()
      if (!visible) return
      const utc = clock.utc
      refreshClock(utc)
      refreshBattery()
      const phase = Number.isFinite(utc) && utc > 0
        ? utc % minuteMs
        : (Number.isFinite(clock.second) ? clock.second : 0) * 1000
      // Recompute from UTC after each tick, so timer jitter cannot accumulate.
      timerId = timer.createTimer(minuteMs - phase + 100, minuteMs, tick, {})
    }

    function resume() {
      visible = true
      tick()
    }

    function pause() {
      visible = false
      stop()
    }

    const onBatteryChange = () => {
      if (visible) refreshBattery()
    }
    battery.addEventListener(hmSensor.event.CHANGE, onBatteryChange)
    this.cleanup = () => {
      pause()
      if (typeof battery.removeEventListener === 'function') {
        battery.removeEventListener(hmSensor.event.CHANGE, onBatteryChange)
      }
    }
    hmUI.createWidget(hmUI.widget.WIDGET_DELEGATE, {
      resume_call: resume,
      pause_call: pause
    })
    if (!visible) resume()
  },

  onDestroy() {
    if (this.cleanup) this.cleanup()
  }
})
