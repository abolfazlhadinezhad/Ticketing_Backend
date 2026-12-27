(() => {
    const years = JSON.parse(document.getElementById("jalali-years").textContent)
    const picker = document.getElementById("jalali-picker")
    const [month, year] = picker.querySelectorAll("select")
    const [previous, next] = picker.querySelectorAll(".calendar-controls button")
    const grid = picker.querySelector(".calendar-days")
    const digits = "۰۱۲۳۴۵۶۷۸۹"
    const fa = value => String(value).replace(/[0-9]/g, n => digits[n])
    const months = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split(" ")
    months.forEach((name, index) => month.add(new Option(name, index + 1)))
    Object.keys(years).forEach(y => year.add(new Option(fa(y), y)))

    let input, selected
    function render() {
        const y = Number(year.value)
        const m = Number(month.value)
        const [start, leap] = years[y]
        const offset = (start + Math.min(m - 1, 6) * 31 + Math.max(m - 7, 0) * 30) % 7
        const length = m <= 6 ? 31 : m < 12 || leap ? 30 : 29
        previous.disabled = m === 1 && !years[y - 1]
        next.disabled = m === 12 && !years[y + 1]
        grid.replaceChildren()
        for (const name of ["ش", "ی", "د", "س", "چ", "پ", "ج"]) {
            const label = document.createElement("span")
            label.textContent = name
            grid.append(label)
        }
        for (let d = 1; d <= length; d++) {
            const button = document.createElement("button")
            button.type = "button"
            if (d === 1) button.style.gridColumnStart = offset + 1
            button.textContent = fa(d)
            const value = fa([y, String(m).padStart(2, "0"), String(d).padStart(2, "0")].join("/"))
            button.setAttribute("aria-label", value)
            button.setAttribute("aria-pressed", selected.join("/") === [y, m, d].join("/"))
            button.onclick = () => {
                input.value = value
                picker.close()
                input.focus()
            }
            grid.append(button)
        }
    }
    function step(delta) {
        const index = month.selectedIndex + delta
        if (index < 0 || index > 11) year.selectedIndex += delta
        month.selectedIndex = (index + 12) % 12
        render()
    }
    previous.onclick = () => step(-1)
    next.onclick = () => step(1)
    month.onchange = year.onchange = render
    document.querySelectorAll(".date-control button").forEach(button => {
        button.onclick = () => {
            input = button.previousElementSibling
            selected = input.value.replace(/[۰-۹]/g, n => digits.indexOf(n)).split(/[/-]/).map(Number)
            const [y, m] = selected
            year.value = years[y] ? y : new Intl.DateTimeFormat("en-u-ca-persian", {
                year: "numeric", timeZone: "Asia/Tehran",
            }).formatToParts(new Date()).find(part => part.type === "year").value
            month.value = m >= 1 && m <= 12 ? m : 1
            render()
            picker.showModal()
        }
    })
})()
