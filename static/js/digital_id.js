document.querySelectorAll("[data-id-card-flip]").forEach((button) => {
    const stage = document.getElementById(button.getAttribute("aria-controls"));
    if (!stage) return;

    button.addEventListener("click", () => {
        const flipped = stage.classList.toggle("is-flipped");
        button.setAttribute("aria-pressed", String(flipped));
        button.textContent = flipped ? "Show front" : "Show back";
        button.setAttribute("aria-label", flipped ? "Show front of digital ID card" : "Show back of digital ID card");
    });
});

document.querySelectorAll("form[data-digital-id-post]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
        if (!window.fetch || !window.FormData) return;
        event.preventDefault();

        const tokenInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
        const errorMessage = form.querySelector("[data-digital-id-post-error]");
        const submitButton = event.submitter || form.querySelector('button[type="submit"]');
        const showError = (message) => {
            if (errorMessage) {
                errorMessage.textContent = message;
                errorMessage.hidden = false;
            }
        };
        if (errorMessage) {
            errorMessage.textContent = "";
            errorMessage.hidden = true;
        }

        if (!tokenInput?.value) {
            showError("The security token is missing. Reload this page and try again.");
            return;
        }

        const action = new URL(form.action, window.location.href);
        if (action.origin !== window.location.origin) {
            showError("The Digital ID request must use this EduSphere page's origin.");
            return;
        }

        if (submitButton) submitButton.disabled = true;
        try {
            const response = await fetch(action.href, {
                method: "POST",
                body: new FormData(form),
                credentials: "same-origin",
                mode: "same-origin",
                headers: { "X-CSRFToken": tokenInput.value },
                redirect: "manual",
            });
            if (response.type === "opaqueredirect") {
                const destination = new URL(form.dataset.successUrl || window.location.href, window.location.href);
                if (destination.origin !== window.location.origin) {
                    if (submitButton) submitButton.disabled = false;
                    showError("The ID issue response returned an unexpected destination.");
                    return;
                }
                window.location.assign(destination.href);
                return;
            }
            if (!response.ok) {
                if (submitButton) submitButton.disabled = false;
                showError(
                    response.status === 403
                        ? "EduSphere rejected the request. Reload this page and try again."
                        : `The Digital ID request failed (${response.status}). Please retry.`,
                );
                return;
            }
            if (submitButton) submitButton.disabled = false;
            showError("The Digital ID operation returned an unexpected response. Please retry.");
        } catch (error) {
            if (submitButton) submitButton.disabled = false;
            console.error("Digital ID issuance failed.", error);
            showError("EduSphere could not reach the ID issue service. Please retry.");
        }
    });
});
