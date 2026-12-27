(() => {
    const form = document.getElementById("ticket-editor")
    const routes = JSON.parse(document.getElementById("ticket-routes").textContent)
    const { system, section, subsection, destination, assignee } = form.elements
    const choices = new Map([section, subsection, assignee].map(field => [field, [...field.options]]))

    function show(field, visible) {
        field.closest("div").hidden = !visible
        field.disabled = !visible
        field.required = visible
        if (!visible) field.value = ""
    }

    function filter(field, matches) {
        const previous = field.value
        const options = choices.get(field).filter(option => !option.value || matches(option.value))
        field.replaceChildren(...options)
        field.value = options.some(option => option.value === previous) ? previous : ""
        return options.length > 1
    }

    const notice = document.createElement("p")
    notice.setAttribute("role", "status")
    form.querySelector("button[type=submit]").before(notice)

    function refresh() {
        const hasSections = filter(section, id => routes.sections[id] === system.value)
        show(section, Boolean(system.value && hasSections))
        const hasChildren = filter(subsection, id => routes.subsections[id] === section.value)
        show(subsection, hasChildren)
        const current = routes.current
        const unchanged = current && current.section === section.value && current.subsection === subsection.value
        subsection.required = hasChildren && !unchanged
        const ready = section.value && (!hasChildren || subsection.value || unchanged)
        const allowed = unchanged ? current.supporters
            : routes.supporters[subsection.value] || routes.supporters[section.value] || []
        const available = filter(assignee, id => allowed.includes(id))
        show(destination, Boolean(ready && available))
        show(assignee, destination.value === "person")
        notice.textContent = system.value && !hasSections ? "این سامانه بخش فعالی ندارد."
            : ready && !available ? "برای این مسیر تیم فعال دارای پشتیبان تعریف نشده است." : ""
        form.querySelector("button[type=submit]").disabled = Boolean(notice.textContent)
    }

    const steps = [system, section, subsection, destination, assignee]
    steps.slice(0, -1).forEach((field, index) => {
        field.addEventListener("change", () => {
            for (const child of steps.slice(index + 1)) child.value = ""
            refresh()
        })
    })
    refresh()
})()
