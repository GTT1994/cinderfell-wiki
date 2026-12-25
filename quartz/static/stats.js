// Sorting and filters for the Party Stats page. The numbers come from stats.py, which builds the
// page's starting tables the same way: rolls count in every session, everything else only in
// sessions where somebody dealt damage.
;(() => {
  const STATS = ["Dealt", "Taken", "Healed", "Kills", "Friendly fire", "Downed", "Nat 1s", "Nat 20s"]
  const isRoll = (i) => i >= 6

  function setup() {
    const box = document.querySelector("article .stats-controls")
    if (!box || box.dataset.ready) return
    box.dataset.ready = "1"
    const all = JSON.parse(box.dataset.sessions)
    const state = { show: "all", from: all[0].n, to: all.at(-1).n, sort: -1, down: false }

    const select = (label, options, value, onChange) => {
      const wrap = document.createElement("label")
      const el = document.createElement("select")
      for (const [v, text] of options) el.add(new Option(text, v))
      el.value = value
      el.addEventListener("change", () => (onChange(el.value), draw()))
      wrap.append(label, el)
      box.append(wrap)
      return { wrap, el }
    }
    const numbers = all.map((s) => [s.n, `Session ${s.n}`])
    select(
      "Show",
      [
        ["all", "All sessions"],
        ["s5", "Last 5 sessions"],
        ["s10", "Last 10 sessions"],
        ["f5", "Last 5 fights"],
        ["custom", "Choose sessions…"],
      ],
      "all",
      (v) => (state.show = v),
    )
    const from = select("From", numbers, state.from, (v) => {
      state.from = +v
      if (state.to < state.from) to.el.value = state.to = state.from
    })
    const to = select("To", numbers, state.to, (v) => {
      state.to = +v
      if (state.from > state.to) from.el.value = state.from = state.to
    })
    const sort = select("Sort by", [[-1, "Name"], ...STATS.map((s, i) => [i, s])], -1, (v) => {
      state.sort = +v
      state.down = state.sort >= 0
    })
    const summary = document.createElement("p")
    summary.setAttribute("aria-live", "polite")
    box.append(summary)

    const tables = [...document.querySelectorAll("article .stats")].map((div) => {
      const rows = [...div.querySelectorAll("tbody tr")]
      const heads = [...div.querySelectorAll("thead th")]
      heads.forEach((th, i) => {
        const button = document.createElement("button")
        button.type = "button"
        button.dataset.label = i ? STATS[i - 1] : "Name"
        button.addEventListener("click", () => {
          const key = i - 1
          state.down = state.sort === key ? !state.down : key >= 0
          state.sort = key
          sort.el.value = key
          draw()
        })
        th.replaceChildren(button)
      })
      return { kind: div.dataset.kind, heads, body: rows[0].parentNode, party: rows.pop(), rows }
    })

    function chosen() {
      if (state.show === "s5") return all.slice(-5)
      if (state.show === "s10") return all.slice(-10)
      if (state.show === "f5") return all.filter((s) => s.fight).slice(-5)
      if (state.show === "custom") return all.filter((s) => s.n >= state.from && s.n <= state.to)
      return all
    }

    function draw() {
      from.wrap.hidden = to.wrap.hidden = state.show !== "custom"
      const sessions = chosen()
      const counted = STATS.map((_, i) => sessions.filter((s) => s.cols[i] && (s.fight || isRoll(i))))
      const fights = sessions.filter((s) => s.fight).map((s) => s.n)
      const range = sessions.length > 1 ? `Sessions ${sessions[0].n} to ${sessions.at(-1).n}` : `Session ${sessions[0].n}`
      summary.textContent =
        state.show === "f5"
          ? `Showing the fights in Sessions ${fights.join(", ")}.`
          : `Showing ${range}. ` +
            (fights.length ? `Damage was dealt in ${fights.length} of ${sessions.length}.` : "Nobody dealt damage, so only dice are counted.")

      for (const t of tables) {
        const show = (names, i) => {
          const sum = counted[i].reduce((a, s) => a + names.reduce((b, n) => b + s.rows[n][i], 0), 0)
          return t.kind === "total" ? sum : sum / counted[i].length
        }
        const format = (v) => (Number.isNaN(v) ? "–" : t.kind === "total" ? v.toLocaleString("en-GB") : (Math.floor(v * 10 + 0.5) / 10).toFixed(1))
        const fill = (tr, names) => {
          const values = STATS.map((_, i) => show(names, i))
          values.forEach((v, i) => (tr.cells[i + 1].textContent = format(v)))
          return values
        }
        const name = (tr) => tr.cells[0].textContent.trim()
        const ranked = t.rows.map((tr) => ({ tr, name: name(tr), values: fill(tr, [name(tr)]) }))
        fill(t.party, ranked.map((r) => r.name))
        const sign = state.down ? -1 : 1
        ranked.sort((a, b) => {
          const byName = a.name.localeCompare(b.name)
          if (state.sort < 0) return sign * byName
          return sign * ((a.values[state.sort] || 0) - (b.values[state.sort] || 0)) || byName
        })
        t.body.append(...ranked.map((r) => r.tr), t.party)
        t.heads.forEach((th, i) => {
          const on = i - 1 === state.sort
          const button = th.firstChild
          button.textContent = button.dataset.label + (on ? (state.down ? " ▼" : " ▲") : "")
          th.setAttribute("aria-sort", on ? (state.down ? "descending" : "ascending") : "none")
        })
      }
    }
    draw()
  }

  document.addEventListener("nav", setup)
  setup()
})()
