import { clujTime, localCalendar } from './time.js'

const normal = hmUI.show_level.ONLY_NORMAL
const axis = { x: 160, y: 181 }
const minuteMs = 60000

function image(src, x, y) {
  return hmUI.createWidget(hmUI.widget.IMG, { src, x, y, show_level: normal })
}

function handOptions(prefix, path, pivotX, pivotY) {
  return {
    [prefix + '_path']: path,
    [prefix + '_centerX']: axis.x,
    [prefix + '_centerY']: axis.y,
    [prefix + '_posX']: pivotX,
    [prefix + '_posY']: pivotY
  }
}

function bitmapField(x, y, count, step, prefix) {
  const slots = []
  for (let i = 0; i < count; i++) {
    slots.push(image(prefix + 'blank.png', x + i * step, y))
  }
  let previous = ''
  return function update(value) {
    if (value === previous) return
    for (let i = 0; i < count; i++) {
      if (value[i] === previous[i]) continue
      const character = value[i] || ' '
      const name = { ' ': 'blank', ':': 'colon', '-': 'dash' }[character] || character
      slots[i].setProperty(hmUI.prop.SRC, prefix + name + '.png')
    }
    previous = value
  }
}

function fillBattery() {
  const x = 123
  const y = 76
  const h = 8
  const fill = hmUI.createWidget(hmUI.widget.FILL_RECT, {
    x, y, w: 1, h, color: 0x00efa7, show_level: normal
  })
  let previous = -1
  return function update(percent) {
    const width = Math.round(percent * 27 / 100)
    if (width === previous) return
    if (width > 0) fill.setProperty(hmUI.prop.MORE, { x, y, w: width, h })
    fill.setProperty(hmUI.prop.VISIBLE, width > 0)
    previous = width
  }
}

WatchFace({
  onInit() {},

  build() {
    const clock = hmSensor.createSensor(hmSensor.id.TIME)
    const battery = hmSensor.createSensor(hmSensor.id.BATTERY)
    image('dial.png', 0, 0)
    hmUI.createWidget(hmUI.widget.TIME_POINTER, {
      ...handOptions('hour', 'hour.png', 12, 106),
      ...handOptions('minute', 'minute.png', 10, 140),
      ...handOptions('second', 'second.png', 7, 143),
      show_level: normal
    })
    image('hub.png', 148, 169)

    // Draw readouts above the hands for contrast when a hand passes behind them.
    image('readouts.png', 0, 0)
    const setBatteryFill = fillBattery()
    const setPercent = bitmapField(159, 69, 3, 13, 'readout/')
    const setClujTime = bitmapField(156, 216, 5, 13, 'readout/')
    const setWeekday = bitmapField(138, 240, 3, 15, 'weekday/')
    const setDate = bitmapField(141, 269, 2, 19, 'date/')
    const setSingleDate = bitmapField(151, 269, 1, 19, 'date/')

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
      setWeekday(calendar.weekday)
      setDate(calendar.date.length === 2 ? calendar.date : '  ')
      setSingleDate(calendar.date.length === 1 ? calendar.date : ' ')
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
