const form = document.querySelector("form")
const password = document.querySelector("#password")
const toggle = form.querySelector(".toggle")
const submit = form.querySelector(".submit")
const feedback = form.querySelector(".feedback")

toggle.hidden = false
toggle.addEventListener("click", () => {
    const show = password.type === "password"
    password.type = show ? "text" : "password"
    toggle.textContent = show ? "پنهان" : "نمایش"
    toggle.setAttribute("aria-pressed", String(show))
})

form.addEventListener("submit", (event) => {
    if (submit.disabled) {
        event.preventDefault()
        return
    }
    submit.disabled = true
    form.setAttribute("aria-busy", "true")
    feedback.hidden = false
})

window.addEventListener("pageshow", () => {
    submit.disabled = false
    form.removeAttribute("aria-busy")
    feedback.hidden = true
})
