(() => {
  const body = document.body;
  const sidebarToggle = document.querySelector("[data-sidebar-toggle]");
  sidebarToggle?.addEventListener("click", () => {
    const isOpen = body.classList.toggle("sidebar-open");
    sidebarToggle.setAttribute("aria-expanded", String(isOpen));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && body.classList.contains("sidebar-open")) {
      body.classList.remove("sidebar-open");
      sidebarToggle?.setAttribute("aria-expanded", "false");
      sidebarToggle?.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (body.classList.contains("sidebar-open") && !event.target.closest(".sidebar") && !event.target.closest("[data-sidebar-toggle]")) {
      body.classList.remove("sidebar-open");
      sidebarToggle?.setAttribute("aria-expanded", "false");
    }
  });

  document.querySelectorAll("[data-dismiss-flash]").forEach((button) => {
    button.addEventListener("click", () => button.closest(".flash-message")?.remove());
  });

  const grid = document.getElementById("productGrid");
  document.querySelectorAll("[data-view]").forEach((button) => {
    button.addEventListener("click", () => {
      if (!grid) return;
      document.querySelectorAll("[data-view]").forEach((item) => {
        const selected = item === button;
        item.classList.toggle("active", selected);
        item.setAttribute("aria-pressed", String(selected));
      });
      grid.classList.toggle("list-view", button.dataset.view === "list");
    });
  });

  const bookSelect = document.getElementById("bookSelect");
  const selectedPreview = document.getElementById("selectedPreview");
  const previewEmpty = document.getElementById("previewEmpty");
  const qty = document.getElementById("quantityInput");
  const updateBookPreview = () => {
    if (!bookSelect || !selectedPreview) return;
    const option = bookSelect.selectedOptions[0];
    if (!option?.value) {
      selectedPreview.hidden = true;
      if (previewEmpty) previewEmpty.hidden = false;
      if (qty) { qty.removeAttribute("max"); qty.value = 1; }
      return;
    }
    selectedPreview.hidden = false;
    if (previewEmpty) previewEmpty.hidden = true;
    const values = { previewImage: option.dataset.image, previewName: option.dataset.name,
      previewCode: option.dataset.code, previewCategory: option.dataset.category };
    Object.entries(values).forEach(([id, value]) => {
      const node = document.getElementById(id);
      if (!node || !value) return;
      if (id === "previewImage") {
        node.src = value;
        node.alt = "Sampul " + option.dataset.name;
      } else node.textContent = value;
    });
    const stock = Number(option.dataset.stock || 0);
    const stockLabel = document.getElementById("previewStock");
    if (stockLabel) stockLabel.textContent = stock + " eksemplar";
    if (qty) {
      qty.max = stock;
      qty.value = Math.min(Math.max(Number(qty.value || 1), 1), stock);
      const help = document.getElementById("quantityHelp");
      if (help) help.textContent = "Maksimal " + stock + " eksemplar tersedia.";
    }
  };
  bookSelect?.addEventListener("change", updateBookPreview);
  document.getElementById("borrowForm")?.addEventListener("reset", () => setTimeout(updateBookPreview, 0));
  updateBookPreview();

  const borrowDate = document.getElementById("borrowDate");
  const returnDate = document.getElementById("returnDate");
  borrowDate?.addEventListener("change", () => {
    if (!returnDate) return;
    returnDate.min = borrowDate.value;
    if (returnDate.value && returnDate.value < borrowDate.value) returnDate.value = borrowDate.value;
  });

  const csrfToken = document.querySelector("meta[name=csrf-token]")?.content || "";
  document.querySelectorAll('form[method="post"]').forEach((form) => { if (!form.querySelector("[name=csrf_token]")) { const input=document.createElement("input"); input.type="hidden"; input.name="csrf_token"; input.value=csrfToken; form.appendChild(input); } });
  let returnAction = "";
  const returnModalElement = document.getElementById("returnModal");
  const returnModal = returnModalElement && window.bootstrap ? bootstrap.Modal.getOrCreateInstance(returnModalElement) : null;
  document.querySelectorAll("[data-return-url]").forEach((button) => {
    button.addEventListener("click", () => {
      returnAction = button.dataset.returnUrl || "";
      const text = document.getElementById("returnModalText");
      if (text) text.textContent = "Konfirmasi bahwa " + button.dataset.book + " telah diterima kembali dari " + button.dataset.borrower + ". Stok buku akan ditambahkan kembali.";
      returnModal?.show();
    });
  });
  document.querySelector("[data-confirm-return]")?.addEventListener("click", () => {
    if (!returnAction) return;
    const form = document.createElement("form");
    form.method = "post";
    form.action = returnAction;
    const csrf=document.createElement("input"); csrf.type="hidden"; csrf.name="csrf_token"; csrf.value=csrfToken; form.appendChild(csrf);
    document.body.appendChild(form);
    form.submit();
  });
})();
