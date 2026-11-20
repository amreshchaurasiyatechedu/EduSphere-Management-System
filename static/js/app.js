(() => {
    const root = document.documentElement;
    const sidebar = document.querySelector("#sidebar");
    const scrim = document.querySelector(".sidebar-scrim");
    const openButton = document.querySelector("[data-sidebar-toggle]");
    const closeButton = document.querySelector("[data-sidebar-close]");

    const updateThemeButtons = () => {
        const isLight = root.dataset.theme === "light";
        document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
            button.setAttribute("aria-label", `Switch to ${isLight ? "dark" : "light"} mode`);
            button.innerHTML = `<i class="bi bi-${isLight ? "moon" : "sun"}" aria-hidden="true"></i>`;
        });
    };
    updateThemeButtons();

    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
        button.addEventListener("click", () => {
            const theme = root.dataset.theme === "light" ? "dark" : "light";
            root.dataset.theme = theme;
            localStorage.setItem("edusphere-theme", theme);
            updateThemeButtons();
            document.dispatchEvent(new CustomEvent("edusphere:theme-change", {detail: {theme}}));
        });
    });

    const collapseButton = document.querySelector("[data-sidebar-collapse]");
    const updateCollapseButton = () => {
        const isCollapsed = root.classList.contains("sidebar-collapsed");
        collapseButton?.setAttribute("aria-label", `${isCollapsed ? "Expand" : "Collapse"} sidebar`);
        collapseButton?.setAttribute("title", `${isCollapsed ? "Expand" : "Collapse"} sidebar`);
    };
    updateCollapseButton();
    collapseButton?.addEventListener("click", () => {
        const collapsed = root.classList.toggle("sidebar-collapsed");
        localStorage.setItem("edusphere-sidebar", collapsed ? "collapsed" : "expanded");
        updateCollapseButton();
    });

    if (sidebar && scrim && openButton) {
        const closeSidebar = () => {
            sidebar.classList.remove("is-open");
            scrim.classList.remove("is-visible");
            openButton.setAttribute("aria-expanded", "false");
            document.body.classList.remove("sidebar-mobile-open");
        };

        openButton.setAttribute("aria-expanded", "false");
        openButton.addEventListener("click", () => {
            const isOpen = sidebar.classList.toggle("is-open");
            scrim.classList.toggle("is-visible", isOpen);
            openButton.setAttribute("aria-expanded", String(isOpen));
            openButton.setAttribute("aria-label", `${isOpen ? "Close" : "Open"} navigation`);
            document.body.classList.toggle("sidebar-mobile-open", isOpen);
        });
        closeButton?.addEventListener("click", closeSidebar);
        sidebar.querySelectorAll("a[href]").forEach((link) => {
            link.addEventListener("click", closeSidebar);
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") closeSidebar();
        });
    }

    document.querySelectorAll("[data-toast]").forEach((toast) => {
        const dismiss = () => {
            toast.classList.add("is-dismissed");
            window.setTimeout(() => toast.remove(), 220);
        };
        toast.querySelector("[data-toast-dismiss]")?.addEventListener("click", dismiss);
        window.setTimeout(dismiss, 5000);
    });

    const confirmDialog = document.querySelector("[data-confirm-dialog]");
    const confirmMessage = confirmDialog?.querySelector("[data-confirm-message]");
    let pendingForm = null;
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (form.dataset.confirmed === "true") {
                form.dataset.confirmed = "false";
                return;
            }
            if (!confirmDialog || typeof confirmDialog.showModal !== "function") return;
            event.preventDefault();
            pendingForm = form;
            confirmMessage.textContent = form.dataset.confirm;
            confirmDialog.showModal();
        });
    });
    confirmDialog?.addEventListener("close", () => {
        if (confirmDialog.returnValue !== "confirm" || !pendingForm) {
            pendingForm = null;
            return;
        }
        const form = pendingForm;
        pendingForm = null;
        form.dataset.confirmed = "true";
        form.requestSubmit();
    });

    const profilePhotoModal = document.querySelector("[data-profile-photo-modal]");
    const profilePhotoImage = profilePhotoModal?.querySelector("[data-profile-photo-image]");
    const profilePhotoClose = profilePhotoModal?.querySelector("[data-profile-photo-close]");

    const closeProfilePhoto = () => {
        if (!profilePhotoModal) return;
        profilePhotoModal.hidden = true;
        profilePhotoModal.classList.remove("is-open");
        document.body.classList.remove("profile-photo-open");
        if (profilePhotoImage) {
            profilePhotoImage.removeAttribute("src");
            profilePhotoImage.alt = "";
        }
    };

    document.querySelectorAll("[data-profile-photo-preview]").forEach((button) => {
        button.addEventListener("click", () => {
            if (!profilePhotoModal || !profilePhotoImage) return;
            profilePhotoImage.src = button.dataset.profilePhotoPreview;
            profilePhotoImage.alt = button.getAttribute("aria-label") || "Profile photo preview";
            profilePhotoModal.hidden = false;
            profilePhotoModal.classList.add("is-open");
            document.body.classList.add("profile-photo-open");
            profilePhotoClose?.focus();
        });
    });

    profilePhotoClose?.addEventListener("click", closeProfilePhoto);
    profilePhotoModal?.addEventListener("click", (event) => {
        if (event.target === profilePhotoModal) closeProfilePhoto();
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && profilePhotoModal?.classList.contains("is-open")) {
            closeProfilePhoto();
        }
    });

    document.querySelectorAll("select[data-searchable]").forEach((select, index) => {
        const wrapper = document.createElement("div");
        wrapper.className = "searchable-control";
        const search = document.createElement("input");
        search.type = "search";
        search.autocomplete = "off";
        search.placeholder = "Search options";
        search.setAttribute("aria-label", `Search ${select.labels?.[0]?.textContent || "options"}`);
        search.setAttribute("aria-controls", select.id || `searchable-select-${index}`);
        if (!select.id) select.id = `searchable-select-${index}`;
        select.parentNode.insertBefore(wrapper, select);
        wrapper.append(search, select);
        search.addEventListener("input", () => {
            const query = search.value.trim().toLocaleLowerCase();
            for (const option of select.options) {
                option.hidden = Boolean(option.value) && !option.text.toLocaleLowerCase().includes(query);
            }
            if (select.selectedOptions[0]?.hidden) select.value = "";
        });
    });

    document.querySelectorAll("form[data-loading-form]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!form.checkValidity()) return;
            const submitButton = event.submitter;
            if (!submitButton || submitButton.disabled) return;
            submitButton.disabled = true;
            submitButton.setAttribute("aria-busy", "true");
            submitButton.innerHTML = '<span class="loading-label">Please wait</span>';
        });
    });

    const chartCanvas = document.querySelector("#fee-collection-chart");
    const chartContainer = chartCanvas?.closest("[data-chart-loading]");
    const chartDataElement = document.querySelector("#fee-chart-data");
    if (chartCanvas && chartContainer && chartDataElement && window.Chart) {
        const data = JSON.parse(chartDataElement.textContent);
        const styles = getComputedStyle(root);
        const textColor = styles.getPropertyValue("--beige-muted").trim();
        const gridColor = styles.getPropertyValue("--line").trim();
        const chart = new Chart(chartCanvas, {
            type: "bar",
            data: {
                labels: data.map((item) => item.label),
                datasets: [{
                    label: "Fee payments (INR)",
                    data: data.map((item) => item.total),
                    backgroundColor: data.map((_, index) => index === data.length - 1 ? "#A88462" : "rgba(107, 74, 46, .72)"),
                    borderRadius: 5,
                    maxBarThickness: 30,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: {duration: 350},
                plugins: {
                    legend: {display: false},
                    tooltip: {
                        callbacks: {
                            label: (context) => ` INR ${context.parsed.y.toLocaleString("en-IN")}`,
                        },
                    },
                },
                scales: {
                    x: {grid: {display: false}, ticks: {color: textColor, font: {size: 10}}},
                    y: {
                        beginAtZero: true,
                        grid: {color: gridColor},
                        ticks: {
                            color: textColor,
                            font: {size: 9},
                            callback: (value) => `₹${Number(value).toLocaleString("en-IN")}`,
                        },
                    },
                },
            },
        });
        chartContainer.dataset.chartLoading = "false";
        document.addEventListener("edusphere:theme-change", () => {
            const updatedStyles = getComputedStyle(root);
            chart.options.scales.x.ticks.color = updatedStyles.getPropertyValue("--beige-muted").trim();
            chart.options.scales.y.ticks.color = updatedStyles.getPropertyValue("--beige-muted").trim();
            chart.options.scales.y.grid.color = updatedStyles.getPropertyValue("--line").trim();
            chart.update();
        });
    } else if (chartContainer) {
        chartContainer.dataset.chartLoading = "false";
        chartContainer.innerHTML = '<p class="empty-error">The collection chart could not be loaded. Fee records are still available in the ledger.</p>';
    }
})();
