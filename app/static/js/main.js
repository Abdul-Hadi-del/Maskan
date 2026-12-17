// Property quick-view popup
const modal = document.getElementById("modal");

function setText(id, value) {
    document.getElementById(id).textContent = value;
}

function openModal(card) {
    const d = card.dataset;
    setText("m-purpose", d.purpose);
    setText("m-price", d.price);
    setText("m-title", d.title);
    setText("m-location", d.location);
    document.getElementById("m-more").href = d.url;
    const mi = document.getElementById("m-img");
    if (mi) mi.src = d.image || "";

    const facts = document.getElementById("m-facts");
    facts.innerHTML = "";
    [
        ["Type", d.type],
        ["Bedrooms", d.beds],
        ["Bathrooms", d.baths],
        ["Area", d.area],
    ].forEach(([label, value]) => {
        const item = document.createElement("div");
        const small = document.createElement("span");
        const strong = document.createElement("strong");
        small.textContent = label;
        strong.textContent = value;
        item.append(small, strong);
        facts.appendChild(item);
    });

    modal.hidden = false;
    document.body.style.overflow = "hidden";
}

function closeModal() {
    modal.hidden = true;
    document.body.style.overflow = "";
}

document.addEventListener("click", (e) => {
    const card = e.target.closest(".card");
    if (card) {
        e.preventDefault();
        openModal(card);
        return;
    }
    if (e.target === modal || e.target.id === "m-close" || e.target.id === "m-cancel") {
        closeModal();
    }
});

document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) {
        closeModal();
    }
});


// Mobile menu and scroll reveal
(function () {
    const header = document.getElementById("navbar");
    const toggle = document.getElementById("nav-toggle");

    function closeMenu() {
        if (!header) return;
        header.classList.remove("nav-open");
        if (toggle) toggle.setAttribute("aria-expanded", "false");
    }

    if (header && toggle) {
        toggle.addEventListener("click", () => {
            const open = header.classList.toggle("nav-open");
            toggle.setAttribute("aria-expanded", open ? "true" : "false");
        });
        header.querySelectorAll(".nav-menu a").forEach((a) => a.addEventListener("click", closeMenu));
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") closeMenu();
        });
    }

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!("IntersectionObserver" in window) || reduce) return;

    const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const el = entry.target;
            io.unobserve(el);
            el.classList.add("in");
            setTimeout(() => {
                el.classList.remove("js-reveal", "in");
                el.style.transitionDelay = "";
            }, 900);
        });
    }, { threshold: 0.12 });

    document.querySelectorAll(".card, .stat, .explore-tile, .city, .step, .stat-card, .panel").forEach((el, i) => {
        if (el.getBoundingClientRect().top < window.innerHeight) return;
        el.style.transitionDelay = (i % 3) * 70 + "ms";
        el.classList.add("js-reveal");
        io.observe(el);
    });
})();

// Header: solid on scroll + account dropdown
(function () {
    const header = document.getElementById("navbar");
    if (header) {
        const onScroll = () => header.classList.toggle("scrolled", window.scrollY > 20);
        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });
    }

    const menu = document.getElementById("user-menu");
    const btn = document.getElementById("user-btn");
    if (menu && btn) {
        const setOpen = (open) => {
            menu.classList.toggle("open", open);
            btn.setAttribute("aria-expanded", open ? "true" : "false");
        };
        btn.addEventListener("click", (e) => {
            e.stopPropagation();
            setOpen(!menu.classList.contains("open"));
        });
        document.addEventListener("click", (e) => {
            if (!menu.contains(e.target)) setOpen(false);
        });
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") setOpen(false);
        });
    }
})();

// ---- City map: tap a pin to theme the whole site ----
(function () {
    const pins = document.querySelectorAll(".pk-pin");
    if (!pins.length) return;

    function setCity(name) {
        document.documentElement.dataset.city = name.toLowerCase();
        try {
            document.cookie = "maskan_city=" + name + ";path=/;max-age=31536000;SameSite=Lax";
        } catch (e) {}
        const sel = document.getElementById("city");
        if (sel) sel.value = name;
        const chip = document.querySelector(".city-chip");
        if (chip) chip.lastChild.textContent = name;
        pins.forEach((p) => p.classList.toggle("is-active", p.dataset.city === name));
        document.dispatchEvent(new CustomEvent("maskan:city", { detail: name.toLowerCase() }));
    }

    pins.forEach((p) => {
        p.addEventListener("click", () => setCity(p.dataset.city));
        p.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setCity(p.dataset.city); }
        });
    });
    const cur = document.documentElement.dataset.city;
    pins.forEach((p) => p.classList.toggle("is-active", cur && p.dataset.city.toLowerCase() === cur));

    const sel = document.getElementById("city");
    if (sel) sel.addEventListener("change", () => setCity(sel.value));
})();


// ---- "Just listed" ticker: rotate real listings
(function () {
    const items = document.querySelectorAll(".ticker-item");
    if (items.length < 2) return;
    let i = 0;
    setInterval(() => {
        items[i].classList.remove("is-on");
        i = (i + 1) % items.length;
        items[i].classList.add("is-on");
    }, 4500);
})();


// ---- back arrow
(function () {
    const b = document.getElementById("back-btn");
    if (!b) return;
    b.addEventListener("click", () => {
        if (history.length > 1) history.back(); else location.href = "/";
    });
})();


// ---- Home: featured homes + "View all" follow the chosen city
(function () {
    const grids = document.querySelectorAll(".featured-grid");
    const link = document.getElementById("view-all");
    if (!grids.length) return;
    function show(city) {
        let key = city && [...grids].some((g) => g.dataset.for === city) ? city : "all";
        if (key !== "all" && !grids.length) key = "all";
        grids.forEach((g) => { g.hidden = g.dataset.for !== key; });
        if (link) {
            link.href = "/properties" + (key === "all" ? "?city=all" : "?city=" + key.charAt(0).toUpperCase() + key.slice(1));
        }
    }
    document.addEventListener("maskan:city", (e) => show(e.detail));
    show(document.documentElement.dataset.city || "all");
})();

// ---- Save (heart) button. Runs first so the card popup does not open.
document.addEventListener("click", (e) => {
    const btn = e.target.closest(".fav-btn");
    if (!btn) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const meta = document.querySelector('meta[name="csrf-token"]');
    fetch("/favorite/" + btn.dataset.id, {
        method: "POST",
        headers: { "X-CSRF-Token": meta ? meta.content : "" },
    }).then((r) => {
        if (r.status === 401) { window.location = "/login"; return null; }
        return r.json();
    }).then((d) => {
        if (!d) return;
        document.querySelectorAll('.fav-btn[data-id="' + btn.dataset.id + '"]').forEach((b) => b.classList.toggle("on", d.saved));
        if (!d.saved && location.pathname === "/favorites") {
            const c = btn.closest(".card"); if (c) c.remove();
        }
    });
}, true);

// ---- Detail page gallery: click a small photo to show it big
document.querySelectorAll(".gallery img").forEach((t) => {
    t.addEventListener("click", () => {
        const big = document.querySelector(".detail-img img");
        if (big) big.src = t.dataset.full;
    });
});
