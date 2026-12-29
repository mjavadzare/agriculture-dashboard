/* ==========================================================================
   Classic Orchard — Modular UI Interactions (Vanilla JS)
   ========================================================================== */

(function () {
  "use strict";

  const THEME_STORAGE_KEY = "classic_orchard_theme";

  /* 1. Theme Persistence (Day Parchment / Orchard Night) */
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    const toggleBtn = document.getElementById("themeToggleBtn");
    if (toggleBtn) {
      toggleBtn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
      const lightTip = toggleBtn.getAttribute("data-label-light") || "Switch to light mode";
      const darkTip = toggleBtn.getAttribute("data-label-dark") || "Switch to dark mode";
      toggleBtn.setAttribute("title", theme === "dark" ? lightTip : darkTip);
      const sunIcon = toggleBtn.querySelector("[data-icon-sun]");
      const moonIcon = toggleBtn.querySelector("[data-icon-moon]");
      if (sunIcon && moonIcon) {
        sunIcon.style.display = theme === "dark" ? "block" : "none";
        moonIcon.style.display = theme === "dark" ? "none" : "block";
      }
    }
    window.dispatchEvent(new CustomEvent("orchard:theme-change", { detail: { theme } }));
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_STORAGE_KEY) || "light";
    applyTheme(saved);
    const toggleBtn = document.getElementById("themeToggleBtn");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", function () {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        localStorage.setItem(THEME_STORAGE_KEY, next);
        applyTheme(next);
      });
    }
  }

  /* 2. Locale-Aware Today Date in Topbar (Jalali for Persian, native Intl for all 9 languages) */
  function initPersianDate() {
    const el = document.getElementById("persianTodayDate");
    if (!el) return;
    const rawLang = (document.documentElement.lang || "fa").toLowerCase();
    const localeMap = {
      fa: "fa-IR-u-ca-persian",
      en: "en-US",
      ar: "ar-SA",
      de: "de-DE",
      fr: "fr-FR",
      nl: "nl-NL",
      "zh-hans": "zh-CN",
      ja: "ja-JP",
      ko: "ko-KR",
    };
    const locale = localeMap[rawLang] || rawLang;
    try {
      const formatted = new Intl.DateTimeFormat(locale, {
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric",
      }).format(new Date());
      el.textContent = formatted;
    } catch (_err) {
      el.textContent = new Date().toLocaleDateString();
    }
  }

  /* 3. Responsive Mobile Sidebar Drawer */
  function initMobileSidebar() {
    const sidebar = document.getElementById("estateSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const openBtn = document.getElementById("mobileMenuBtn");
    const closeBtn = document.getElementById("sidebarCloseBtn");

    if (!sidebar) return;

    function open() {
      sidebar.classList.add("is-open");
      if (backdrop) backdrop.classList.add("is-open");
      document.body.style.overflow = "hidden";
    }

    function close() {
      sidebar.classList.remove("is-open");
      if (backdrop) backdrop.classList.remove("is-open");
      document.body.style.overflow = "";
    }

    if (openBtn) openBtn.addEventListener("click", open);
    if (closeBtn) closeBtn.addEventListener("click", close);
    if (backdrop) backdrop.addEventListener("click", close);

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") close();
    });
  }

  /* 4. Table Search & Register Filter */
  function initTableFilters() {
    const searchInput = document.getElementById("registerSearchInput");
    const tabButtons = document.querySelectorAll("[data-register-tab]");
    const sections = document.querySelectorAll("[data-register-section]");

    if (tabButtons.length && sections.length) {
      tabButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
          const target = btn.getAttribute("data-register-tab");
          tabButtons.forEach(function (b) {
            b.classList.toggle("is-active", b === btn);
          });
          sections.forEach(function (sec) {
            const name = sec.getAttribute("data-register-section");
            sec.style.display = target === "all" || name === target ? "" : "none";
          });
        });
      });
    }

    if (searchInput) {
      searchInput.addEventListener("input", function () {
        const query = searchInput.value.trim().toLowerCase();
        const rows = document.querySelectorAll("[data-searchable-row]");
        rows.forEach(function (row) {
          const text = (row.textContent || "").toLowerCase();
          row.style.display = !query || text.includes(query) ? "" : "none";
        });
      });
    }
  }

  /* 5. Password Visibility Toggle (Auth Forms) */
  function initPasswordToggles() {
    document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const inputId = btn.getAttribute("data-toggle-password");
        const input = document.getElementById(inputId);
        if (!input) return;
        const isPassword = input.type === "password";
        input.type = isPassword ? "text" : "password";
        btn.setAttribute("aria-label", isPassword ? "مخفی کردن رمز عبور" : "نمایش رمز عبور");
      });
    });
  }

  /* 6. Classic Toast Notifications Helper */
  function showEstateToast(title, body, variant) {
    const stack = document.getElementById("estateToastStack");
    if (!stack) return;

    const toast = document.createElement("div");
    toast.className = "estate-toast" + (variant ? " estate-toast--" + variant : "");
    toast.setAttribute("role", "status");

    const textWrap = document.createElement("div");
    const heading = document.createElement("div");
    heading.style.fontWeight = "700";
    heading.style.fontSize = "0.88rem";
    heading.textContent = title;

    const desc = document.createElement("div");
    desc.style.fontSize = "0.8rem";
    desc.style.color = "var(--text-secondary)";
    desc.style.marginTop = "2px";
    desc.textContent = body;

    textWrap.appendChild(heading);
    textWrap.appendChild(desc);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn-ghost";
    closeBtn.style.padding = "0.15rem 0.45rem";
    closeBtn.setAttribute("aria-label", "بستن اعلان");
    closeBtn.textContent = "×";
    closeBtn.addEventListener("click", function () {
      toast.remove();
    });

    toast.appendChild(textWrap);
    toast.appendChild(closeBtn);
    stack.appendChild(toast);

    window.setTimeout(function () {
      toast.remove();
    }, 4500);
  }

  function initToastTriggers() {
    document.querySelectorAll("[data-toast-trigger]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const title = btn.getAttribute("data-toast-title") || "اعلان سامانه";
        const body = btn.getAttribute("data-toast-body") || "";
        const variant = btn.getAttribute("data-toast-variant") || "success";
        showEstateToast(title, body, variant);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initTheme();
    initPersianDate();
    initMobileSidebar();
    initTableFilters();
    initPasswordToggles();
    initToastTriggers();
  });

  window.OrchardUI = {
    showToast: showEstateToast,
  };
})();

/* 7. Classic Modal Controller (Declarative data-modal-open / data-modal-close) */
(function () {
  "use strict";

  function openModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function closeAllModals() {
    document.querySelectorAll(".estate-modal.is-open").forEach(function (modal) {
      modal.classList.remove("is-open");
      modal.setAttribute("aria-hidden", "true");
    });
    document.body.style.overflow = "";
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-modal-open]").forEach(function (trigger) {
      trigger.addEventListener("click", function () {
        openModal(trigger.getAttribute("data-modal-open"));
      });
    });

    document.querySelectorAll("[data-modal-close]").forEach(function (closer) {
      closer.addEventListener("click", closeAllModals);
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeAllModals();
    });
  });
})();
